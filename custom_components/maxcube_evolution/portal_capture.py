"""Listen for requests meant for the shut-down MAX! portal and log them.

Point the portal host names (www.max-portal.eq-3.de, www.max-portal.elv.de,
max.eq-3.de) at Home Assistant in the local DNS. This listener then records
what the MAX! software or the Cube sends to the portal: peer, port, the HTTP
request line, headers and body, or for TLS the requested server name. It never
answers with portal data, so nothing changes on the Cube.
"""
from __future__ import annotations

import asyncio
import base64
import logging

_LOGGER = logging.getLogger(__name__)

DEFAULT_PORTS = (80, 443, 8080)
MAX_BYTES = 16384
READ_TIMEOUT = 10


def tls_server_name(data: bytes) -> str | None:
    """Return the SNI host name from a TLS ClientHello, if present."""
    try:
        if len(data) < 43 or data[0] != 0x16 or data[5] != 0x01:
            return None
        pos = 43
        pos += 1 + data[pos]  # session id
        pos += 2 + int.from_bytes(data[pos:pos + 2], "big")  # cipher suites
        pos += 1 + data[pos]  # compression methods
        end = pos + 2 + int.from_bytes(data[pos:pos + 2], "big")
        pos += 2
        while pos + 4 <= end:
            ext_type = int.from_bytes(data[pos:pos + 2], "big")
            ext_len = int.from_bytes(data[pos + 2:pos + 4], "big")
            if ext_type == 0:
                name_len = int.from_bytes(data[pos + 7:pos + 9], "big")
                return data[pos + 9:pos + 9 + name_len].decode("ascii", "replace")
            pos += 4 + ext_len
    except (IndexError, ValueError):
        return None
    return None


def describe(data: bytes) -> str:
    """Readable summary of what a client sent."""
    if not data:
        return "keine Daten"
    if data[0] == 0x16:
        name = tls_server_name(data)
        return f"TLS-Verbindung (verschlüsselt), angefragter Name: {name or 'unbekannt'}"
    head, _, body = data.partition(b"\r\n\r\n")
    text = head.decode("latin1", "replace")
    summary = f"Anfrage:\n{text}"
    if body:
        summary += f"\nInhalt ({len(body)} Byte): {body[:4000].decode('latin1', 'replace')!r}"
        try:
            raw = base64.b64decode(body.strip(), validate=True)
            summary += f"\nInhalt Base64-dekodiert (hex): {raw[:2000].hex()}"
        except ValueError:
            pass
    return summary


async def _read_request(reader: asyncio.StreamReader) -> bytes:
    data = b""
    while len(data) < MAX_BYTES:
        try:
            chunk = await asyncio.wait_for(reader.read(4096), READ_TIMEOUT)
        except asyncio.TimeoutError:
            break
        if not chunk:
            break
        data += chunk
        if data[:1] == b"\x16":
            break
        head, sep, body = data.partition(b"\r\n\r\n")
        if sep:
            length = 0
            for line in head.split(b"\r\n")[1:]:
                key, _, value = line.partition(b":")
                if key.strip().lower() == b"content-length":
                    try:
                        length = int(value.strip())
                    except ValueError:
                        length = 0
            if len(body) >= length:
                break
    return data


class PortalCapture:
    """Temporary listeners on the portal ports."""

    def __init__(self) -> None:
        self.servers: list[asyncio.base_events.Server] = []
        self.requests = 0

    async def start(self, ports=DEFAULT_PORTS) -> list[str]:
        """Open the listeners; return a status line per port."""
        status = []
        for port in ports:
            try:
                server = await asyncio.start_server(
                    lambda r, w, p=port: self._handle(r, w, p), host="0.0.0.0", port=port
                )
            except OSError as exc:
                status.append(f"Port {port}: belegt ({exc.strerror or exc})")
                continue
            self.servers.append(server)
            status.append(f"Port {port}: lauscht")
        return status

    async def stop(self) -> None:
        for server in self.servers:
            server.close()
            await server.wait_closed()
        self.servers.clear()

    async def _handle(self, reader, writer, port) -> None:
        peer = writer.get_extra_info("peername")
        try:
            data = await _read_request(reader)
            self.requests += 1
            _LOGGER.warning(
                "Portal-Mitschnitt: Verbindung von %s auf Port %s (%s Byte)\n%s",
                peer[0] if peer else "?", port, len(data), describe(data),
            )
        except Exception:  # noqa: BLE001 - diagnostics must never break HA
            _LOGGER.exception("Portal-Mitschnitt: Fehler beim Lesen von %s", peer)
        finally:
            writer.close()
