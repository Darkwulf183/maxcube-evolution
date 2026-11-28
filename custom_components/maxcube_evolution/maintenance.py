"""Maintenance mode: Home Assistant relays a second client to the Cube.

The Cube accepts hardly more than one TCP client. With maintenance mode on,
Home Assistant pretends to be a Cube for the MAX! software:

* It answers the software's UDP search (port 23272) with the Cube's own reply,
  but with a marked serial number ("HA" + the last eight characters), so the
  software lists it as a second Cube at Home Assistant's address and does not
  drop it as a duplicate of the real one.
* It listens on TCP port 62910. For every connection of the software it opens
  its own connection to the Cube and passes all bytes through unchanged.
* While such a session runs, Evolution sends nothing of its own to the Cube. It
  reads along what the Cube sends to the software (H:, M:, C:, L:, S:) and keeps
  the Home Assistant entities up to date with it.

Nothing on the Cube is changed; switching the mode off closes everything.
"""
from __future__ import annotations

import asyncio
import logging
import socket
import time

from .discovery import DISCOVERY, PORT as UDP_PORT, discover

_LOGGER = logging.getLogger(__name__)

TCP_PORT = 62910
REPLY_LENGTH = 26
FORWARD_WAIT = 2.0
MARKER = "HA"

# Marked serial numbers currently announced by a running relay. discovery.py
# ignores them so Home Assistant never mistakes itself for a Cube.
ANNOUNCED_SERIALS: set[str] = set()


def marked_serial(serial: str) -> str:
    """Serial number Home Assistant announces for the Cube with this serial."""
    return (MARKER + serial[len(MARKER):])[:10]


def build_reply(real_reply: bytes | None, serial: str, firmware: int | None) -> bytes:
    """Search reply of the relay: the Cube's own reply with the marked serial."""
    if real_reply and len(real_reply) >= REPLY_LENGTH:
        reply = bytearray(real_reply[:REPLY_LENGTH])
    else:
        reply = bytearray(b"eQ3MaxAp" + b"\x00" * (REPLY_LENGTH - 8))
        if firmware is not None:
            reply[24:26] = int(firmware).to_bytes(2, "big")
    reply[8:18] = marked_serial(serial).encode("ascii")
    return bytes(reply)


def is_search(data: bytes) -> bool:
    """A request (not a reply) of the MAX! UDP protocol."""
    return len(data) >= 19 and data.startswith(b"eQ3Max") and data[6:8] not in (b"Ap", b"Bl")


def fetch_cube_reply(host: str, serial: str) -> bytes | None:
    """Ask the network for the Cube's own search reply (blocking)."""
    try:
        for found in discover(timeout=2.0, raw=True):
            if found.serial == serial or found.host == host:
                return found.raw
    except OSError as exc:
        _LOGGER.debug("Cube search for maintenance mode failed: %s", exc)
    return None


def parse_firmware(version) -> int | None:
    """maxcube-api firmware '01.13' / 113 -> 0x0113 as the Cube sends it."""
    if version is None:
        return None
    text = str(version).replace(".", "")
    try:
        return int(text, 16)
    except ValueError:
        return None


class _UdpResponder(asyncio.DatagramProtocol):
    def __init__(self, relay: "MaintenanceRelay") -> None:
        self.relay = relay
        self.transport = None

    def connection_made(self, transport) -> None:
        self.transport = transport

    def datagram_received(self, data: bytes, addr) -> None:
        if not is_search(data):
            return
        target = data[8:18]
        if target not in (b"*" * 10, self.relay.marked.encode("ascii")):
            return  # meant for another Cube
        opcode = data[18:19]
        if opcode == b"I":
            self.transport.sendto(self.relay.reply, addr)
            self.relay.searches += 1
            return
        # Everything else (network settings, reboot, ...) goes to the real Cube.
        request = data[:8] + self.relay.serial.encode("ascii") + data[18:]
        self.relay.hass_loop.create_task(self.relay.forward_udp(request, addr, self.transport))


class MaintenanceRelay:
    """UDP search answers and the TCP relay of maintenance mode."""

    def __init__(self, coordinator) -> None:
        self.coordinator = coordinator
        self.hass_loop = coordinator.hass.loop
        self.cube_host = coordinator.host
        self.cube_port = coordinator.entry.data.get("port", TCP_PORT)
        self.serial = coordinator.entry.data.get("cube_serial") or getattr(coordinator.cube, "serial", None)
        self.marked = marked_serial(self.serial) if self.serial else None
        self.reply = b""
        self._udp = None
        self._tcp = None
        self._session = None
        self.client = None
        self.client_since = None
        self.searches = 0
        self.problems: list[str] = []

    @property
    def running(self) -> bool:
        return self._tcp is not None

    async def start(self) -> None:
        if not self.serial:
            raise OSError("Seriennummer des Cubes unbekannt")
        firmware = parse_firmware(getattr(self.coordinator.cube, "firmware_version", None))
        real = await self.coordinator.hass.async_add_executor_job(fetch_cube_reply, self.cube_host, self.serial)
        self.reply = build_reply(real, self.serial, firmware)
        loop = self.hass_loop
        self.problems.clear()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.bind(("", UDP_PORT))
            sock.setblocking(False)
            self._udp, _ = await loop.create_datagram_endpoint(lambda: _UdpResponder(self), sock=sock)
        except OSError as exc:
            self.problems.append(f"UDP {UDP_PORT}: {exc}")
            _LOGGER.warning("Wartungsmodus: Suche auf UDP %s nicht möglich: %s", UDP_PORT, exc)
        self._tcp = await asyncio.start_server(self._handle_client, host="0.0.0.0", port=TCP_PORT)
        ANNOUNCED_SERIALS.add(self.marked)
        _LOGGER.info("Wartungsmodus an: MAX!-Software kann sich mit Home Assistant (Port %s) verbinden", TCP_PORT)

    async def stop(self) -> None:
        ANNOUNCED_SERIALS.discard(self.marked)
        if self._udp is not None:
            self._udp.close()
            self._udp = None
        if self._tcp is not None:
            self._tcp.close()
            self._tcp = None
        if self._session is not None:
            self._session.cancel()
            try:
                await self._session
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        _LOGGER.info("Wartungsmodus aus")

    async def forward_udp(self, request: bytes, addr, transport) -> None:
        """Pass a UDP request of the software to the Cube, the replies back."""
        loop = self.hass_loop
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setblocking(False)
        try:
            sock.sendto(request, (self.cube_host, UDP_PORT))
            deadline = time.monotonic() + FORWARD_WAIT
            while (left := deadline - time.monotonic()) > 0:
                try:
                    data = await asyncio.wait_for(loop.sock_recv(sock, 512), left)
                except asyncio.TimeoutError:
                    break
                if data[8:18] == self.serial.encode("ascii"):
                    data = data[:8] + self.marked.encode("ascii") + data[18:]
                transport.sendto(data, addr)
        except OSError as exc:
            _LOGGER.debug("Wartungsmodus: UDP-Weiterleitung fehlgeschlagen: %s", exc)
        finally:
            sock.close()

    async def _handle_client(self, client_reader, client_writer) -> None:
        peer = client_writer.get_extra_info("peername")
        if self._session is not None:
            _LOGGER.warning("Wartungsmodus: zweite Verbindung von %s abgelehnt", peer)
            client_writer.close()
            return
        self._session = asyncio.current_task()
        try:
            await self._run_session(client_reader, client_writer, peer)
        finally:
            self._session = None

    async def _run_session(self, client_reader, client_writer, peer) -> None:
        co = self.coordinator
        await co.async_begin_relay()
        self.client = peer[0] if peer else "?"
        self.client_since = time.time()
        co.async_update_listeners()
        cube_writer = None
        try:
            try:
                cube_reader, cube_writer = await asyncio.wait_for(
                    asyncio.open_connection(self.cube_host, self.cube_port), 10
                )
            except (OSError, asyncio.TimeoutError) as exc:
                _LOGGER.warning("Wartungsmodus: keine Verbindung zum Cube: %s", exc)
                return
            _LOGGER.info("Wartungsmodus: MAX!-Software %s mit dem Cube verbunden", self.client)
            to_client = asyncio.create_task(self._pipe(cube_reader, client_writer, read_along=True))
            to_cube = asyncio.create_task(self._pipe(client_reader, cube_writer, read_along=False))
            done, pending = await asyncio.wait({to_client, to_cube}, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
        finally:
            for writer in (client_writer, cube_writer):
                if writer is not None:
                    writer.close()
            _LOGGER.info("Wartungsmodus: MAX!-Software %s getrennt", self.client)
            self.client = None
            self.client_since = None
            await co.async_end_relay()

    async def _pipe(self, reader, writer, read_along: bool) -> None:
        pending = b""
        while True:
            chunk = await reader.read(8192)
            if not chunk:
                return
            writer.write(chunk)
            await writer.drain()
            if not read_along:
                continue
            pending += chunk
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                self.coordinator.read_along(line.decode("ascii", "replace").strip())
            if len(pending) > 1_000_000:
                pending = b""
