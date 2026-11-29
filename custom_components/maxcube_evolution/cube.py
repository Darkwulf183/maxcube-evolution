"""maxcube-api MaxCube that also keeps the Cube's diagnostic data.

The Cube sends its H: line when a connection is opened and L: lines on every
update (Evolution keeps the connection open and reconnects now and then for a
fresh H: line). maxcube-api only takes battery, mode and
temperatures from them; this subclass additionally keeps the per-device status
bits (link error, error, initialized, ...) and the Cube's duty cycle and free
memory slots. No extra connection and no radio traffic.
"""
import base64
import logging
import time

from maxcube.cube import MaxCube

from .protocol import parse_h_clock, parse_h_duty_slots, parse_l_addresses, parse_l_status

_LOGGER = logging.getLogger(__name__)


class EvolutionCube(MaxCube):
    def __init__(self, host, port):
        # Must exist before MaxCube.__init__, which already runs the first update.
        self.device_status = {}
        self.duty_cycle = None
        self.free_memory_slots = None
        self.cube_time = None  # Cube local time from the last H: line (naive)
        self.cube_time_received = None  # time.monotonic() when it arrived
        # Devices the Cube reports in L: but does not list in its M: data
        # (MAX! Home Automation calls them orphaned / faulty).
        self.unknown_addresses = []
        # Raw C: data per RF address (upper-case hex), e.g. for week programs.
        self.config_raw = {}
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
        try:
            self.cube_time = parse_h_clock(message)
            self.cube_time_received = time.monotonic()
        except Exception:
            _LOGGER.debug("Could not read clock from H: %s", message, exc_info=True)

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
