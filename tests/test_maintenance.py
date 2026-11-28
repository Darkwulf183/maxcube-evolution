"""Maintenance mode: UDP search answer and TCP relay against a fake Cube."""
import asyncio
import os
import pathlib
import socket
import sys
import types

_HERE = pathlib.Path(__file__).resolve().parent
PKG = str(_HERE.parent)


def mod(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


mod("custom_components").__path__ = [PKG + "/custom_components"]
mod("custom_components.maxcube_evolution").__path__ = [PKG + "/custom_components/maxcube_evolution"]

from custom_components.maxcube_evolution import maintenance as mt  # noqa: E402
from custom_components.maxcube_evolution import discovery  # noqa: E402

SERIAL = "KEQ0000001"
REAL_REPLY = b"eQ3MaxAp" + SERIAL.encode() + b"\x00" * 6 + b"\x01\x13"
assert len(REAL_REPLY) == 26

# --- pure helpers -----------------------------------------------------------
assert mt.marked_serial(SERIAL) == "HAQ0000001"
reply = mt.build_reply(REAL_REPLY, SERIAL, None)
assert reply[:8] == b"eQ3MaxAp" and reply[8:18] == b"HAQ0000001" and reply[24:26] == b"\x01\x13", reply
built = mt.build_reply(None, SERIAL, 0x0113)
assert len(built) == 26 and built[24:26] == b"\x01\x13" and built[8:18] == b"HAQ0000001"
assert mt.parse_firmware("01.13") == 0x0113 and mt.parse_firmware(None) is None
assert mt.is_search(discovery.DISCOVERY)
assert not mt.is_search(REAL_REPLY)
print("ok: search reply carries the marked serial and the Cube's firmware")


def free_port(kind=socket.SOCK_STREAM):
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


H_LINE = b"H:KEQ0000001,0b6475,0113,00000000,74b7b6f7,05,32,0f0c19,1527,03,0000\r\n"
L_LINE = b"L:CwsSlRIYAQ8eAAAA\r\n"


class Coordinator:
    """Just what the relay uses of the real coordinator."""

    def __init__(self, loop, cube_port):
        self.hass = types.SimpleNamespace(loop=loop, async_add_executor_job=self._executor)
        self.host = "127.0.0.1"
        self.entry = types.SimpleNamespace(data={"cube_serial": SERIAL, "port": cube_port})
        self.cube = None
        self.events = []
        self.lines = []

    async def _executor(self, fn, *args):
        return fn(*args)

    async def async_begin_relay(self):
        self.events.append("begin")

    async def async_end_relay(self):
        self.events.append("end")

    def read_along(self, line):
        self.lines.append(line)

    def async_update_listeners(self):
        pass


async def fake_cube(reader, writer):
    writer.write(H_LINE)
    await writer.drain()
    while True:
        line = await reader.readline()
        if not line:
            break
        if line.startswith(b"l:"):
            writer.write(L_LINE)
        elif line.startswith(b"s:"):
            writer.write(b"S:05,0,31\r\n")
        await writer.drain()
    writer.close()


async def main():
    loop = asyncio.get_running_loop()
    cube_port = free_port()
    cube_server = await asyncio.start_server(fake_cube, "127.0.0.1", cube_port)
    mt.TCP_PORT = free_port()
    mt.UDP_PORT = free_port(socket.SOCK_DGRAM)
    mt.fetch_cube_reply = lambda host, serial: REAL_REPLY

    co = Coordinator(loop, cube_port)
    relay = mt.MaintenanceRelay(co)
    await relay.start()
    assert relay.running and "HAQ0000001" in mt.ANNOUNCED_SERIALS

    # UDP search as the MAX! software sends it.
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp.setblocking(False)
    udp.bind(("127.0.0.1", 0))
    udp.sendto(discovery.DISCOVERY, ("127.0.0.1", mt.UDP_PORT))
    data = await asyncio.wait_for(loop.sock_recv(udp, 64), 2)
    udp.close()
    assert data[8:18] == b"HAQ0000001" and data[24:26] == b"\x01\x13", data
    print("ok: UDP search answered with the marked serial")

    # The software connects to Home Assistant and gets the Cube's hello.
    reader, writer = await asyncio.open_connection("127.0.0.1", mt.TCP_PORT)
    assert await asyncio.wait_for(reader.readline(), 2) == H_LINE
    writer.write(b"l:\r\n")
    await writer.drain()
    assert await asyncio.wait_for(reader.readline(), 2) == L_LINE
    writer.write(b"s:AARAAAAACiegA+U=\r\n")
    await writer.drain()
    assert await asyncio.wait_for(reader.readline(), 2) == b"S:05,0,31\r\n"
    assert relay.client == "127.0.0.1"
    print("ok: bytes pass both ways unchanged")

    # A second client is refused while a session runs.
    r2, w2 = await asyncio.open_connection("127.0.0.1", mt.TCP_PORT)
    assert await asyncio.wait_for(r2.read(), 2) == b""
    w2.close()
    print("ok: second client refused during a session")

    writer.close()
    for _ in range(50):
        if co.events == ["begin", "end"]:
            break
        await asyncio.sleep(0.02)
    assert co.events == ["begin", "end"], co.events
    assert co.lines[:3] == [H_LINE.decode().strip(), L_LINE.decode().strip(), "S:05,0,31"], co.lines
    assert relay.client is None
    print("ok: session pauses own I/O, reads along and ends cleanly")

    await relay.stop()
    assert not relay.running and "HAQ0000001" not in mt.ANNOUNCED_SERIALS
    cube_server.close()
    await cube_server.wait_closed()
    print("ok: switching off closes everything")


asyncio.run(main())
print("ALL OK")
