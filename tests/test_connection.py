"""Own commands over the one open connection (real maxcube-api, fake Cube).

Frequent reconnects are blamed for "Cube-Alzheimer": polls, s: telegrams and
c: reads must all use the same TCP connection.
"""
import os
import pathlib
import socket
import sys
import threading
import types

_HERE = pathlib.Path(__file__).resolve().parent
PKG = str(_HERE.parent)
if os.environ.get("MAXCUBE_API_PATH"):
    sys.path.insert(0, os.environ["MAXCUBE_API_PATH"])
sys.path.insert(0, str(_HERE))


def mod(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


mod("custom_components").__path__ = [PKG + "/custom_components"]
mod("custom_components.maxcube_evolution").__path__ = [PKG + "/custom_components/maxcube_evolution"]

from cube_samples import INIT_RESPONSE_1  # noqa: E402
from custom_components.maxcube_evolution.cube import EvolutionCube  # noqa: E402

GREETING = b"".join(str(m).encode() + b"\r\n" for m in INIT_RESPONSE_1)
C_LINE = next(str(m) for m in INIT_RESPONSE_1 if str(m).startswith("C:06bc53")).encode()
L_LINE = next(str(m) for m in INIT_RESPONSE_1 if str(m).startswith("L:")).encode()


class FakeCube:
    def __init__(self):
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(5)
        self.port = self.server.getsockname()[1]
        self.connections = 0
        self.requests = []
        self.duty = 0x0A
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                client, _ = self.server.accept()
            except OSError:
                return
            self.connections += 1
            threading.Thread(target=self._serve, args=(client,), daemon=True).start()

    def _serve(self, client):
        client.sendall(GREETING)
        buffer = b""
        with client:
            while True:
                chunk = client.recv(4096)
                if not chunk:
                    return
                buffer += chunk
                while b"\r\n" in buffer:
                    line, buffer = buffer.split(b"\r\n", 1)
                    self.requests.append(line)
                    if line.startswith(b"l:"):
                        client.sendall(L_LINE + b"\r\n")
                    elif line.startswith(b"s:"):
                        self.duty += 3
                        client.sendall(b"S:%02x,0,31\r\n" % self.duty)
                    elif line.startswith(b"c:"):
                        client.sendall(C_LINE + b"\r\n")
                    elif line.startswith(b"q:"):
                        return


fake = FakeCube()
cube = EvolutionCube("127.0.0.1", fake.port)
cube.use_persistent_connection = True
assert cube.command_supported, "maxcube-api 0.4 Commander expected"
assert fake.connections == 1 and cube.duty_cycle is not None and cube.h_received is not None

for _ in range(3):
    cube.update()
assert fake.connections == 1, "polls use the open connection"

reply = cube.command(b"s:AARAAAAABrxTAQo=\r\n")
assert reply == "0d,0,31", reply
line = cube.read_config(0x06BC53)
assert line.startswith("C:06bc53,") and "06BC53" in cube.config_raw
cube.update()
reply = cube.command(b"s:AARAAAAABrxTAQo=\r\n")
assert reply == "10,0,31", reply
assert fake.connections == 1, "commands and c: reads use the open connection"
assert cube.greetings == 0
assert sum(r.startswith(b"s:") for r in fake.requests) == 2, "every telegram sent exactly once"
print("ok: polls, s: telegrams and c: reads over one connection")

# After a release (e.g. maintenance mode) the next command opens one new connection.
cube.disconnect()
reply = cube.command(b"s:AARAAAAABrxTAQo=\r\n")
assert reply is not None and fake.connections == 2 and cube.greetings == 1
cube.update()
assert fake.connections == 2
print("ok: reconnect only when the connection was released")
cube.disconnect()

# The Cube dropped the connection: the next command reconnects once and is sent once.
cube.update()
conns, sent_before = fake.connections, sum(r.startswith(b"s:") for r in fake.requests)
cube._MaxCube__commander._Commander__connection._Connection__socket.close()
reply = cube.command(b"s:AARAAAAABrxTAQo=\r\n")
assert reply is not None and fake.connections == conns + 1
assert sum(r.startswith(b"s:") for r in fake.requests) == sent_before + 1
print("ok: dropped connection renewed once, telegram sent once")
cube.disconnect()
