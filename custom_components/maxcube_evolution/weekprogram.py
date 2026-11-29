"""MAX! week program: decode from C: data, validate, encode as radio telegrams.

Format (Kazakov's ELV_MAX_Cube_Client Get_C / Set_Thermostat_Schedule):

* A day has 13 switch points of 2 bytes: temperature * 2 in the upper 7 bits,
  "until" time in 5-minute steps in the lower 9 bits (288 = 24:00). Points
  after the one ending at 24:00 repeat it and are ignored.
* The Cube stores 7 days in the order Saturday, Sunday, Monday ... Friday.
  Radiator thermostats keep them at byte 29 of the C: data, wall thermostats
  at byte 22.
* Writing a day takes two radio telegrams (command 0x10, room mode 0x04): the
  first carries points 1-7, the second (day | 0x10) points 8-13. Room mode
  reaches every thermostat of the room.

Unlike maxcube-api (whole degrees, at most 7 points) this keeps half degrees
and all 13 points. Pure functions, no Home Assistant imports.
"""
from __future__ import annotations

import base64

DAY_KEYS = ("mo", "di", "mi", "do", "fr", "sa", "so")
DAY_NAMES = {
    "mo": "Montag", "di": "Dienstag", "mi": "Mittwoch", "do": "Donnerstag",
    "fr": "Freitag", "sa": "Samstag", "so": "Sonntag",
}
# Cube day number (and storage order index): Saturday 0, Sunday 1, Monday 2 ...
CUBE_DAY = {"sa": 0, "so": 1, "mo": 2, "di": 3, "mi": 4, "do": 5, "fr": 6}
_STORAGE_ORDER = ("sa", "so", "mo", "di", "mi", "do", "fr")

MAX_POINTS = 13
DAY_END = 24 * 60
MIN_TEMP = 4.5
MAX_TEMP = 30.5
RADIATOR_PROGRAM_POS = 29
WALL_PROGRAM_POS = 22
DAY_BYTES = MAX_POINTS * 2


class ProgramError(ValueError):
    """A day program the thermostats cannot store."""


def _decode_day(data: bytes) -> list[tuple[int, float]]:
    points: list[tuple[int, float]] = []
    for i in range(0, len(data) - 1, 2):
        word = data[i] << 8 | data[i + 1]
        until = min((word & 0x1FF) * 5, DAY_END)
        temp = (word >> 9) / 2
        if points and until <= points[-1][0]:
            break  # repeated filler after the last point
        points.append((until, temp))
        if until >= DAY_END:
            break
    if not points:
        return [(DAY_END, 17.0)]
    if points[-1][0] != DAY_END:
        # Malformed: let the last temperature run until midnight.
        points[-1] = (DAY_END, points[-1][1])
    return points


def decode_program(raw: bytes) -> dict[str, list[tuple[int, float]]] | None:
    """Week program of a radiator (type 1, 2) or wall thermostat (type 3).

    `raw` is the base64-decoded C: data including its length byte. Returns
    {day key: [(until minutes, temperature), ...]} or None for other devices.
    """
    if len(raw) < 6:
        return None
    kind = raw[4]
    if kind in (1, 2):
        pos = RADIATOR_PROGRAM_POS
    elif kind == 3:
        pos = WALL_PROGRAM_POS
    else:
        return None
    if len(raw) < pos + 7 * DAY_BYTES:
        return None
    program = {}
    for index, key in enumerate(_STORAGE_ORDER):
        start = pos + index * DAY_BYTES
        program[key] = _decode_day(raw[start:start + DAY_BYTES])
    return program


def decode_program_line(encoded: str) -> dict[str, list[tuple[int, float]]] | None:
    """Same as decode_program for the base64 part of a C: line."""
    try:
        raw = base64.b64decode(encoded.strip(), validate=True)
    except ValueError:
        return None
    return decode_program(raw)


def normalize_day(points) -> list[tuple[int, float]]:
    """Validate a day program from the editor and bring it into canonical form.

    Accepts [(until minutes, temperature), ...] or dicts with "until" and
    "temp" (until as minutes or "HH:MM"). Merges neighbouring blocks with the
    same temperature. Raises ProgramError with a German message.
    """
    result: list[tuple[int, float]] = []
    for point in points:
        if isinstance(point, dict):
            until, temp = point.get("until"), point.get("temp")
        else:
            until, temp = point
        if isinstance(until, str):
            hours, _, minutes = until.partition(":")
            until = int(hours) * 60 + int(minutes or 0)
        until, temp = int(until), float(temp)
        if until % 5:
            raise ProgramError("Zeiten müssen auf 5 Minuten genau sein")
        if not 0 < until <= DAY_END:
            raise ProgramError("Zeit außerhalb des Tages")
        if abs(temp * 2 - round(temp * 2)) > 1e-6 or not MIN_TEMP <= temp <= MAX_TEMP:
            raise ProgramError(f"Temperatur {temp} °C nicht möglich (4,5–30,5 °C in 0,5-°C-Schritten)")
        if result and until <= result[-1][0]:
            raise ProgramError("Die Zeiten müssen aufsteigend sein")
        if result and result[-1][1] == temp:
            result[-1] = (until, temp)
        else:
            result.append((until, temp))
    if not result:
        raise ProgramError("Ein Tag braucht mindestens einen Block")
    if result[-1][0] != DAY_END:
        raise ProgramError("Der letzte Block muss bis 24:00 gehen")
    if len(result) > MAX_POINTS:
        raise ProgramError(
            f"Höchstens {MAX_POINTS} Blöcke pro Tag möglich (jetzt {len(result)}): "
            "die Thermostate speichern nicht mehr Schaltpunkte"
        )
    return result


def _words(points: list[tuple[int, float]]) -> bytes:
    words = bytearray()
    for index, (until, temp) in enumerate(points):
        minutes = DAY_END if index == len(points) - 1 else until
        word = (minutes // 5) | (round(temp * 2) << 9)
        words += bytes((word >> 8, word & 0xFF))
    while len(words) < DAY_BYTES:
        words += words[-2:]
    return bytes(words)


def encode_day_telegrams(address: int, room_id: int, day: str, points) -> list[bytes]:
    """The two s: telegrams that store one day for every thermostat of the room."""
    if not 0 <= address <= 0xFFFFFF or not 0 <= room_id <= 255:
        raise ValueError("Invalid RF address or room ID")
    if day not in CUBE_DAY:
        raise ValueError(f"Unknown day {day!r}")
    words = _words(normalize_day(points))
    head = bytes.fromhex("000410000000") + address.to_bytes(3, "big") + bytes((room_id,))
    first = head + bytes((CUBE_DAY[day],)) + words[:14]
    second = head + bytes((CUBE_DAY[day] | 0x10,)) + words[14:]
    return [b"s:" + base64.b64encode(packet) + b"\r\n" for packet in (first, second)]


def to_editor(points: list[tuple[int, float]]) -> list[dict]:
    """[(until, temp)] -> [{"until": minutes, "temp": temp}] for the frontend."""
    return [{"until": until, "temp": temp} for until, temp in points]


def changed_days(current: dict | None, wanted: dict) -> list[str]:
    """Day keys whose program differs (after normalising both)."""
    days = []
    for key in DAY_KEYS:
        if key not in wanted:
            continue
        new = normalize_day(wanted[key])
        old = None
        if current and key in current:
            try:
                old = normalize_day(current[key])
            except ProgramError:
                old = None
        if old != new:
            days.append(key)
    return days
