"""maxcube-api MaxCube that also keeps the Cube's diagnostic data.

maxcube-api reconnects on every update (non-persistent mode), and the Cube then
sends its H: and L: lines anyway. maxcube-api only takes battery, mode and
temperatures from them; this subclass additionally keeps the per-device status
bits (link error, error, initialized, ...) and the Cube's duty cycle and free
memory slots. No extra connection and no radio traffic.
"""
import logging

from maxcube.cube import MaxCube

from .protocol import parse_h_duty_slots, parse_l_status

_LOGGER = logging.getLogger(__name__)


class EvolutionCube(MaxCube):
    def __init__(self, host, port):
        # Must exist before MaxCube.__init__, which already runs the first update.
        self.device_status = {}
        self.duty_cycle = None
        self.free_memory_slots = None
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

    def parse_l_message(self, message):
        super().parse_l_message(message)
        try:
            self.device_status.update(parse_l_status(message))
        except Exception:
            _LOGGER.debug("Could not read status bits from L: %s", message, exc_info=True)

    def status_of(self, device):
        address = getattr(device, "rf_address", None)
        if not address:
            return None
        return self.device_status.get(str(address).upper())
