"""maxcube-api MaxCube that also keeps the Cube's diagnostic data.

The Cube sends its H: line when a connection is opened and L: lines on every
update. maxcube-api only takes battery, mode and temperatures from them; this
subclass additionally keeps the per-device status bits (link error, error,
initialized, ...) and the Cube's duty cycle and free memory slots.

Like the core integration and the original MAX! software, Evolution keeps one
connection open and sends its own commands over it (`command`). Frequent
reconnects are what forum reports blame for the Cube losing its memory
("Cube-Alzheimer"), so there are no extra connections for commands and no
periodic reconnects.
"""
import base64
import logging
import time

from maxcube.cube import MaxCube

try:  # maxcube-api 0.4: one Commander keeps the connection
    from maxcube.commander import Commander
    from maxcube.deadline import Deadline, Timeout
    from maxcube.message import Message
except ImportError:  # pragma: no cover - older maxcube-api
    Commander = Deadline = Timeout = Message = None

from .protocol import parse_h_clock, parse_h_duty_slots, parse_l_addresses, parse_l_status

_LOGGER = logging.getLogger(__name__)

CONNECT_SECONDS = 3.0


class EvolutionCube(MaxCube):
    def __init__(self, host, port):
        # Must exist before MaxCube.__init__, which already runs the first update.
        self.device_status = {}
        self.duty_cycle = None
        self.free_memory_slots = None
        self.h_received = None  # time.monotonic() of the last H: line
        self.cube_time = None  # Cube local time from the last H: line (naive)
        self.cube_time_received = None  # time.monotonic() when it arrived
        # Devices the Cube reports in L: but does not list in its M: data
        # (MAX! Home Automation calls them orphaned / faulty).
        self.unknown_addresses = []
        # Raw C: data per RF address (upper-case hex), e.g. for week programs.
        self.config_raw = {}
        # Raw M: data (rooms, names) of the last greeting, all chunks joined.
        self.metadata_raw = None
        self._m_chunks = {}
        # Number of connections opened by own commands (normally 0).
        self.greetings = 0
        super().__init__(host, port)

    def parse_h_message(self, message):
        super().parse_h_message(message)
        try:
            values = parse_h_duty_slots(message)
        except Exception:  # diagnostics must never break the normal update
            _LOGGER.debug("Could not read duty cycle from H: %s", message, exc_info=True)
            return
        if values is not None:
            self.duty_cycle, self.free_memory_slots = values
            self.h_received = time.monotonic()
        try:
            self.cube_time = parse_h_clock(message)
            self.cube_time_received = time.monotonic()
        except Exception:
            _LOGGER.debug("Could not read clock from H: %s", message, exc_info=True)

    def parse_m_message(self, message):
        try:
            index, count, encoded = message.split(",", 2)
            index, count = int(index, 16), int(count, 16)
            if index == 0:
                self._m_chunks = {}
            self._m_chunks[index] = base64.b64decode(encoded.strip())
            if len(self._m_chunks) < count:
                return  # wait for the remaining chunks
            self.metadata_raw = b"".join(self._m_chunks[i] for i in sorted(self._m_chunks))
        except Exception:  # metadata copy must never break the update
            _LOGGER.debug("Could not keep M: data %s", message[:20], exc_info=True)
            super().parse_m_message(message)
            return
        # maxcube-api only reads single-chunk M: data; give it the joined data.
        super().parse_m_message("00,01," + base64.b64encode(self.metadata_raw).decode())

    def parse_c_message(self, message):
        super().parse_c_message(message)
        try:
            address, encoded = message.split(",", 1)
            self.config_raw[address.strip().upper()] = base64.b64decode(encoded.strip())
        except Exception:  # diagnostics/program data must never break the update
            _LOGGER.debug("Could not keep C: data %s", message[:20], exc_info=True)

    def parse_l_message(self, message):
        super().parse_l_message(message)
        try:
            self.device_status.update(parse_l_status(message))
            known = {str(d.rf_address).upper() for d in self.devices if d.rf_address}
            self.unknown_addresses = sorted(a for a in parse_l_addresses(message) if a not in known)
        except Exception:
            _LOGGER.debug("Could not read status bits from L: %s", message, exc_info=True)

    def status_of(self, device):
        address = getattr(device, "rf_address", None)
        if not address:
            return None
        return self.device_status.get(str(address).upper())

    # --- own commands over the open connection ------------------------------
    def _commander(self):
        return getattr(self, "_MaxCube__commander", None)

    @property
    def command_supported(self):
        """True if commands can use maxcube-api's open connection."""
        commander = self._commander()
        return Message is not None and isinstance(commander, Commander) and all(
            hasattr(commander, name) for name in (
                "_Commander__connection", "_Commander__connect",
                "_Commander__wait_for_reply", "_Commander__close",
            )
        )

    def command(self, request: bytes, reply_cmd: str | None = "S", timeout: float = 5.0):
        """Send one request over the open connection; return the reply argument.

        Opens the connection only if there is none (its greeting is parsed with
        the next update). Returns None if no reply arrived in time; the
        connection is kept, maxcube-api renews it on the next update if it died.
        A request is never sent twice, unless sending itself failed (then
        nothing went out).
        """
        if not self.command_supported:
            raise NotImplementedError("maxcube-api without Commander")
        commander = self._commander()
        cmd, _, arg = request.decode("ascii").strip().partition(":")
        message = Message(cmd, arg)
        deadline = Deadline(Timeout("evolution-command", timeout + CONNECT_SECONDS))
        if commander._Commander__connection is not None:
            try:
                # An answer that came late for an earlier request goes to the
                # unsolicited messages (parsed with the next update).
                commander._Commander__wait_for_reply(None, deadline.subtimeout(Timeout("flush", 0)))
            except OSError:  # the Cube closed the connection meanwhile
                commander._Commander__close()
        if commander._Commander__connection is None:
            commander._Commander__connect(deadline.subtimeout(Timeout("connect", CONNECT_SECONDS)))
            self.greetings += 1
        _LOGGER.debug("Sende an Cube (offene Verbindung): %s", str(message)[:80])
        try:
            commander._Commander__connection.send(message)
        except OSError:
            commander._Commander__close()
            commander._Commander__connect(deadline.subtimeout(Timeout("connect", CONNECT_SECONDS)))
            self.greetings += 1
            commander._Commander__connection.send(message)
        if reply_cmd is None:
            return None
        reply = commander._Commander__wait_for_reply(
            reply_cmd, deadline.subtimeout(Timeout("reply", timeout))
        )
        if reply is None:
            _LOGGER.debug("Keine Antwort %s: auf %s", reply_cmd, cmd)
            return None
        _LOGGER.debug("Antwort vom Cube: %s", str(reply)[:80])
        return reply.arg

    def read_config(self, address: int):
        """c: for one device over the open connection (TCP only, no radio).

        Returns the complete "C:..." line and keeps the data (week program,
        parameters) up to date, or None.
        """
        arg = self.command(f"c:{address:06x}\r\n".encode("ascii"), "C")
        if arg is None:
            return None
        self.parse_c_message(arg)
        return "C:" + arg

    def write_metadata(self, requests):
        """m: requests (TCP only); True if the Cube acknowledged every chunk (A:)."""
        for request in requests:
            if self.command(request, "A", 5.0) is None:
                return False
        return True
