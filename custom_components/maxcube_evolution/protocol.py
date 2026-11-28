"""MAX! Cube parameter telegrams, derived from Dmitry Kazakov's GPLv2+ Ada source
(used under GPL-3.0-or-later, see LICENSE and NOTICE).

No network I/O in encoding functions. Configuration is only writable when a
complete C response for the exact device was received in the current session.
"""
from __future__ import annotations
import base64
from dataclasses import dataclass, replace
import socket
import time


@dataclass(frozen=True)
class ThermostatConfig:
    address: int
    room_id: int
    comfort_temperature: float
    eco_temperature: float
    max_temperature: float
    min_temperature: float
    temperature_offset: float
    window_open_temperature: float
    window_open_duration: int  # minutes
    boost_duration: int  # minutes
    boost_valve_position: int  # percent
    decalc_day: int  # 0=Saturday, 1=Sunday, 2=Monday ... 6=Friday (as in Kazakov's Encode/Decode)
    decalc_hour: int
    max_valve_position: int  # percent
    valve_offset: int  # percent
    # "radiator" (types 1, 2) or "wall" (type 3). Wall thermostats have no
    # window-open duration, boost, decalcification or valve settings; those
    # fields are 0 for them.
    kind: str = "radiator"

    @property
    def is_wall(self) -> bool:
        return self.kind == "wall"


# Offsets in the decoded C response of a wall thermostat (Kazakov's
# Get_Wall_Thermostat_Data): four temperatures at 18..21, then the weekly
# schedule (7 days x 13 points x 2 bytes), then temperature offset and
# window-open temperature.
_WALL_OFFSET_POS = 18 + 4 + 7 * 13 * 2
_WALL_WINDOW_POS = _WALL_OFFSET_POS + 1


def decode_c_line(line: str, expected_address: int) -> ThermostatConfig | None:
    """Decode a complete C response of a radiator or wall thermostat.

    Radiator: C:HEX_RF_ADDRESS,base64(1 byte length, 3 byte address, 1 type,
    1 room, 2 reserved, 10 serial, 7 thermostat bytes, 4 valve bytes, schedule).
    Wall thermostat: 4 temperature bytes, schedule, offset, window-open temperature.
    Other device types return None.
    """
    if not line.startswith('C:') or ',' not in line:
        return None
    addr, encoded = line[2:].split(',', 1)
    if int(addr, 16) != expected_address:
        return None
    raw = base64.b64decode(encoded.strip(), validate=True)
    if len(raw) < 1 or raw[0] != len(raw) - 1 or len(raw) < 1+3+1+1+2+10+11:
        raise ValueError('Incomplete or malformed MAX! C response')
    if int.from_bytes(raw[1:4], 'big') != expected_address:
        raise ValueError('RF address mismatch in C response')
    if raw[4] == 3:
        if len(raw) <= _WALL_WINDOW_POS:
            raise ValueError('Incomplete MAX! C response for wall thermostat')
        return ThermostatConfig(
            address=expected_address, room_id=raw[5],
            comfort_temperature=raw[18]/2, eco_temperature=raw[19]/2,
            max_temperature=raw[20]/2, min_temperature=raw[21]/2,
            temperature_offset=raw[_WALL_OFFSET_POS]/2-3.5,
            window_open_temperature=raw[_WALL_WINDOW_POS]/2,
            window_open_duration=0, boost_duration=0, boost_valve_position=0,
            decalc_day=0, decalc_hour=0, max_valve_position=0, valve_offset=0,
            kind="wall",
        )
    if raw[4] not in (1, 2):
        return None
    room_id = raw[5]
    pos = 1 + 3 + 1 + 1 + 2 + 10
    vals = raw[pos:pos+11]
    # 7 parameter bytes followed by boost, decalcification, max valve, valve offset.
    boost = vals[7]
    return ThermostatConfig(
        address=expected_address, room_id=room_id,
        comfort_temperature=vals[0]/2, eco_temperature=vals[1]/2,
        max_temperature=vals[2]/2, min_temperature=vals[3]/2,
        temperature_offset=vals[4]/2-3.5,
        window_open_temperature=vals[5]/2,
        window_open_duration=vals[6]*5,
        boost_duration=60 if boost >> 5 == 7 else (boost >> 5)*5,
        boost_valve_position=(boost & 31)*5,
        decalc_day=vals[8] >> 5, decalc_hour=vals[8] & 31,
        max_valve_position=round(vals[9]*100/255),
        valve_offset=round(vals[10]*100/255),
    )


def _half(value: float) -> int:
    v = round(value*2)
    if not 0 <= v <= 255 or abs(v/2-value) > 0.001:
        raise ValueError('Temperature must be a representable half degree')
    return v


def encode_config(config: ThermostatConfig, family: str) -> bytes:
    if not 0 <= config.address <= 0xffffff or not 0 <= config.room_id <= 255:
        raise ValueError('Invalid device address or room')
    common = bytes.fromhex('000412000000' if family == 'valve' else '000011000000')
    prefix = common + config.address.to_bytes(3,'big') + bytes([config.room_id])
    if family == 'valve' and config.is_wall:
        raise ValueError('Wall thermostats have no valve settings')
    if config.is_wall and config.window_open_duration:
        raise ValueError('Wall thermostats have no window-open duration')
    if family == 'valve':
        if config.boost_duration not in (0,5,10,15,20,25,30,60):
            raise ValueError('Unsupported boost duration')
        if not 0 <= config.boost_valve_position <= 100 or config.boost_valve_position % 5:
            raise ValueError('Boost valve must be 0..100 in steps of 5')
        if not 0 <= config.decalc_day <= 6 or not 0 <= config.decalc_hour <= 23:
            raise ValueError('Invalid decalcification time')
        if not 0 <= config.max_valve_position <= 100 or not 0 <= config.valve_offset <= 100:
            raise ValueError('Invalid valve percentage')
        duration_code = 7 if config.boost_duration == 60 else config.boost_duration//5
        data = bytes([duration_code*32+config.boost_valve_position//5,
                      config.decalc_day*32+config.decalc_hour,
                      round(config.max_valve_position*255/100),
                      round(config.valve_offset*255/100)])
    elif family == 'temperature':
        if not -3.5 <= config.temperature_offset <= 3.5 or config.window_open_duration % 5:
            raise ValueError('Invalid temperature offset or window duration')
        if not 0 <= config.window_open_duration <= 1275:
            raise ValueError('Invalid window duration')
        if config.min_temperature > config.max_temperature:
            raise ValueError('Minimum temperature exceeds maximum')
        data = bytes([_half(config.comfort_temperature), _half(config.eco_temperature),
                      _half(config.max_temperature), _half(config.min_temperature),
                      _half(config.temperature_offset+3.5),
                      _half(config.window_open_temperature),
                      config.window_open_duration//5])
    else:
        raise ValueError('Unknown command family')
    return b's:' + base64.b64encode(prefix+data) + b'\r\n'


def exchange(host: str, port: int, request: bytes, address: int | None = None) -> list[str]:
    """Single short-lived connection, collect responses; never pretend an ACK is a readback."""
    lines = []
    with socket.create_connection((host, port), timeout=5) as sock:
        sock.settimeout(1.5)
        # Cube emits an initial H/M/C/L burst; drain briefly before command.
        deadline = time.monotonic()+2.0
        buffer=b''
        while time.monotonic()<deadline:
            try:
                chunk=sock.recv(8192)
                if not chunk: break
                buffer+=chunk
                if len(buffer)>262144: raise ValueError('Cube response too large')
            except socket.timeout:
                break
        sock.sendall(request)
        buffer=b''
        deadline=time.monotonic()+4.0
        while time.monotonic()<deadline:
            try:
                chunk=sock.recv(8192)
                if not chunk: break
                buffer+=chunk
                if len(buffer)>262144: raise ValueError('Cube response too large')
                while b'\n' in buffer:
                    raw,buffer=buffer.split(b'\n',1)
                    line=raw.decode('ascii',errors='replace').strip()
                    lines.append(line)
                    if address is not None and line.startswith(f'C:{address:06x},'):
                        return lines
            except socket.timeout:
                break
    return lines


def fetch_config(host: str, port: int, address: int) -> ThermostatConfig:
    lines = exchange(host,port,f'c:{address:06x}\r\n'.encode('ascii'),address)
    for line in lines:
        if line.startswith('C:'):
            parsed=decode_c_line(line,address)
            if parsed is not None: return parsed
    raise RuntimeError('No complete thermostat configuration returned by Cube')


def send_config(host: str, port: int, config: ThermostatConfig, family: str) -> tuple[int, bool, int] | None:
    lines=exchange(host,port,encode_config(config,family))
    # S: is status, not a positive confirmation of changed device settings.
    status = next((decoded for line in reversed(lines) if (decoded := decode_status_line(line)) is not None), None)
    return status


def _check_target(address: int, room_id: int) -> None:
    if not 0 <= address <= 0xFFFFFF or not 0 <= room_id <= 255:
        raise ValueError("Invalid RF address or room ID")


def _s_command(packet: bytes) -> bytes:
    return b"s:" + base64.b64encode(packet) + b"\r\n"


def send_telegram(host: str, port: int, telegram: bytes) -> tuple[int, bool, int] | None:
    """Send one command; return the Cube's S: status if it sent one.

    A missing S: line or a positive status is transport success, not proof that
    the device received the radio command.
    """
    lines = exchange(host, port, telegram)
    return next((decoded for line in reversed(lines) if (decoded := decode_status_line(line)) is not None), None)


def encode_display(address: int, room_id: int, show_actual: bool) -> bytes:
    """Wall thermostat display: actual or set temperature (Kazakov's
    Set_Thermostat_Display, command 0x82)."""
    _check_target(address, room_id)
    packet = bytes.fromhex("000482000000") + address.to_bytes(3, "big") + bytes((room_id, 4 if show_actual else 0))
    return _s_command(packet)


def encode_vacation(address: int, room_id: int, temperature: float, until) -> bytes:
    """Vacation mode with end time (Kazakov's Set_Thermostat_Temperature with
    Up_Until). ``until`` is the Cube's local time and is rounded down to 30 minutes.
    """
    _check_target(address, room_id)
    temp = _half(temperature)
    if not 0 <= temp <= 0x3F:
        raise ValueError("Vacation temperature must be between 0 and 31.5 °C")
    if not 2000 <= until.year <= 2127:
        raise ValueError("Vacation end year out of range")
    half_hours = (until.hour * 60 + until.minute) // 30
    date = bytes((
        (until.month // 2) * 32 + until.day,
        (until.month % 2) * 128 + until.year - 2000,
        half_hours,
    ))
    packet = (bytes.fromhex("000440000000") + address.to_bytes(3, "big")
              + bytes((room_id, 0x80 + temp)) + date)
    return _s_command(packet)


RESET_ERROR = b"r:\r\n"


def encode_boost(address: int, room_id: int) -> bytes:
    """Boost command from Kazakov's Ada Set_Thermostat_Boost_Unchecked.

    Unlike temperature/mode updates, BOOST has no temperature byte.
    """
    if not 0 <= address <= 0xFFFFFF or not 0 <= room_id <= 255:
        raise ValueError("Invalid RF address or room ID")
    packet = bytes.fromhex("000440000000") + address.to_bytes(3, "big") + bytes((room_id, 0xC0))
    return b"s:" + base64.b64encode(packet) + b"\r\n"


def send_boost(host: str, port: int, address: int, room_id: int) -> tuple[int, bool, int] | None:
    """Send BOOST; transport success is not RF delivery confirmation."""
    lines = exchange(host, port, encode_boost(address, room_id))
    return next((decoded for line in reversed(lines) if (decoded := decode_status_line(line)) is not None), None)


def decode_status_line(line: str) -> tuple[int, bool, int] | None:
    """S: duty(hex), error(decimal), free slots(hex), per Ada Get_S."""
    if not line.startswith("S:"):
        return None
    fields = line[2:].strip().split(",")
    if len(fields) < 3:
        return None
    try:
        duty = int(fields[0], 16)
        error = int(fields[1], 10)
        slots = int(fields[2], 16)
    except ValueError:
        return None
    if duty < 0 or slots < 0:
        return None
    return min(duty, 100), error != 0, slots


@dataclass(frozen=True)
class DeviceStatus:
    """Per-device status bits from the Cube's L: response.

    Bit layout as in Kazakov's Get_L (MAX! Home Automation):
    first flag byte  bit4 valid, bit3 error, bit2 answer, bit1 initialized;
    second flag byte bit7 battery low, bit6 link error, bit5 panel locked,
    bit4 gateway known, bit3 DST, bit0-1 mode.
    """

    valid: bool
    error: bool
    answered: bool
    initialized: bool
    battery_low: bool
    link_error: bool
    panel_locked: bool
    gateway_known: bool
    dst: bool
    raw: str

    def as_dict(self) -> dict:
        return {
            "valid": self.valid,
            "error": self.error,
            "answered": self.answered,
            "initialized": self.initialized,
            "battery_low": self.battery_low,
            "link_error": self.link_error,
            "panel_locked": self.panel_locked,
            "gateway_known": self.gateway_known,
            "dst": self.dst,
            "raw_flags": self.raw,
        }


def decode_status_flags(first: int, second: int) -> DeviceStatus:
    return DeviceStatus(
        valid=bool(first & 0x10),
        error=bool(first & 0x08),
        answered=bool(first & 0x04),
        initialized=bool(first & 0x02),
        battery_low=bool(second & 0x80),
        link_error=bool(second & 0x40),
        panel_locked=bool(second & 0x20),
        gateway_known=bool(second & 0x10),
        dst=bool(second & 0x08),
        raw=f"{first:02x}{second:02x}",
    )


def parse_l_status(message: str) -> dict[str, DeviceStatus]:
    """Status bits of every device in an L: payload (base64, without "L:").

    Keys are RF addresses as upper-case hex, like maxcube-api uses them.
    Malformed trailing data is ignored, never raised.
    """
    try:
        data = base64.b64decode(message.strip())
    except ValueError:
        return {}
    result = {}
    pos = 0
    while pos < len(data):
        length = data[pos]
        # A submessage needs at least: address (3), unknown (1), two flag bytes.
        if length < 6 or pos + 6 >= len(data):
            break
        address = data[pos + 1:pos + 4].hex().upper()
        result[address] = decode_status_flags(data[pos + 5], data[pos + 6])
        pos += length + 1
    return result


def parse_h_duty_slots(message: str) -> tuple[int, int] | None:
    """Duty cycle (percent) and free memory slots from an H: payload."""
    fields = message.strip().split(",")
    if len(fields) < 7:
        return None
    try:
        duty = int(fields[5], 16)
        slots = int(fields[6], 16)
    except ValueError:
        return None
    if duty < 0 or slots < 0:
        return None
    return min(duty, 100), slots


def encode_wakeup(address: int, seconds: int = 30) -> bytes:
    """Wake-up request for one device (z: command, as Kazakov's Wake_Up)."""
    if not 0 <= address <= 0xFFFFFF or not 1 <= seconds <= 255:
        raise ValueError("Invalid RF address or wake-up duration")
    return f"z:{seconds},D,{address:06x}\r\n".encode("ascii")


def send_wakeup(host: str, port: int, address: int) -> tuple[int, bool, int] | None:
    """Send a wake-up; returns the S: status if the Cube sent one."""
    lines = exchange(host, port, encode_wakeup(address))
    return next((decoded for line in reversed(lines) if (decoded := decode_status_line(line)) is not None), None)
