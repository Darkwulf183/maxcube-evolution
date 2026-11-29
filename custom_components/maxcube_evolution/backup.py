"""Backup of the Cube's configuration per device, and the restore plan.

A backup keeps, without any radio traffic, what the Cube reports over TCP:

* per device the raw C: data (parameters and week program of thermostats),
* the Cube's metadata (M: data: rooms, device names, room assignment),
* for reading: serial, type, name and room of every device.

Restore plan: only what differs between a backup and the Cube's current data
becomes a step, each step is one radio command (a program day: two telegrams).
Metadata (names and rooms) is TCP only and written only on an explicit
request.

Pure functions, no Home Assistant imports.
"""
from __future__ import annotations

import base64
import hashlib
from dataclasses import asdict, fields, replace

from .protocol import ThermostatConfig, decode_c_line, encode_config
from .weekprogram import DAY_KEYS, DAY_NAMES, decode_program, encode_day_telegrams

BACKUP_FORMAT = 1
DEVICE_TYPES = {
    0: "Cube", 1: "Heizkörperthermostat", 2: "Heizkörperthermostat+", 3: "Wandthermostat",
    4: "Fensterkontakt", 5: "Eco-Taster",
}
# Raw metadata bytes per m: chunk (1900 base64 characters, as Kazakov and the
# original MAX! software use).
METADATA_CHUNK = 1900 * 3 // 4

TEMPERATURE_FIELDS = (
    "comfort_temperature", "eco_temperature", "max_temperature", "min_temperature",
    "temperature_offset", "window_open_temperature", "window_open_duration",
)
VALVE_FIELDS = (
    "boost_duration", "boost_valve_position", "decalc_day", "decalc_hour",
    "max_valve_position", "valve_offset",
)
FIELD_LABELS = {
    "comfort_temperature": "Komforttemperatur", "eco_temperature": "Eco-Temperatur",
    "max_temperature": "Maximaltemperatur", "min_temperature": "Minimaltemperatur",
    "temperature_offset": "Offset", "window_open_temperature": "Fenster-offen-Temperatur",
    "window_open_duration": "Fenster-offen-Dauer", "boost_duration": "Boost-Dauer",
    "boost_valve_position": "Boost-Ventilöffnung", "decalc_day": "Entkalkung Tag",
    "decalc_hour": "Entkalkung Stunde", "max_valve_position": "Maximale Ventilöffnung",
    "valve_offset": "Ventil-Offset",
}


# --- metadata -------------------------------------------------------------
def parse_metadata(raw: bytes) -> dict:
    """Rooms and devices of the Cube's M: data (all chunks joined)."""
    rooms, devices = [], []
    if not raw or len(raw) < 3:
        return {"rooms": rooms, "devices": devices}
    pos = 3
    for _ in range(raw[2]):
        room_id, length = raw[pos], raw[pos + 1]
        pos += 2
        name = raw[pos:pos + length].decode("utf-8", "replace")
        pos += length
        group = raw[pos:pos + 3].hex()
        pos += 3
        rooms.append({"id": room_id, "name": name, "rf": group})
    count = raw[pos]
    pos += 1
    for _ in range(count):
        kind = raw[pos]
        address = raw[pos + 1:pos + 4].hex().upper()
        serial = raw[pos + 4:pos + 14].decode("ascii", "replace")
        length = raw[pos + 14]
        name = raw[pos + 15:pos + 15 + length].decode("utf-8", "replace")
        room_id = raw[pos + 15 + length]
        pos += 16 + length
        devices.append({"type": kind, "address": address, "serial": serial, "name": name, "room_id": room_id})
    return {"rooms": rooms, "devices": devices}


def encode_metadata(raw: bytes) -> list[bytes]:
    """The m: requests that store `raw` as the Cube's metadata."""
    if not raw or raw[0] != 0x56:
        raise ValueError("Keine gültigen Metadaten")
    chunks = [raw[i:i + METADATA_CHUNK] for i in range(0, len(raw), METADATA_CHUNK)]
    return [f"m:{index:02d},".encode() + base64.b64encode(chunk) + b"\r\n" for index, chunk in enumerate(chunks)]


# --- backup ---------------------------------------------------------------
def _b64(data: bytes | None) -> str | None:
    return base64.b64encode(data).decode() if data else None


def raw_of(device: dict) -> bytes | None:
    data = device.get("c")
    return base64.b64decode(data) if data else None


def config_of(device: dict) -> ThermostatConfig | None:
    raw = raw_of(device)
    if raw is None:
        return None
    try:
        return decode_c_line(f"C:{device['address'].lower()},{device['c']}", int(device["address"], 16))
    except (ValueError, KeyError):
        return None


def program_of(device: dict) -> dict | None:
    raw = raw_of(device)
    return decode_program(raw) if raw else None


def make_backup(metadata_raw: bytes | None, config_raw: dict, cube_info: dict | None = None,
                *, created: str, reason: str) -> dict:
    """Backup from the Cube's metadata and C: data (keyed by upper-case address)."""
    meta = parse_metadata(metadata_raw or b"")
    devices = {}
    for entry in meta["devices"]:
        raw = config_raw.get(entry["address"])
        devices[entry["address"]] = {**entry, "type_name": DEVICE_TYPES.get(entry["type"], "Gerät"), "c": _b64(raw)}
    backup = {
        "format": BACKUP_FORMAT,
        "created": created,
        "reason": reason,
        "cube": dict(cube_info or {}),
        "metadata": _b64(metadata_raw),
        "rooms": meta["rooms"],
        "devices": devices,
    }
    backup["fingerprint"] = fingerprint(backup)
    backup["id"] = f"{created}-{backup['fingerprint'][:6]}"
    return backup


def fingerprint(backup: dict) -> str:
    digest = hashlib.sha256((backup.get("metadata") or "").encode())
    for address in sorted(backup.get("devices", {})):
        digest.update(address.encode())
        digest.update((backup["devices"][address].get("c") or "").encode())
    return digest.hexdigest()


def missing_configs(backup: dict) -> list[str]:
    """Thermostats in the backup without C: data (incomplete backup)."""
    return [
        address for address, device in backup.get("devices", {}).items()
        if device["type"] in (1, 2, 3) and not device.get("c")
    ]


def summary(backup: dict) -> dict:
    devices = backup.get("devices", {})
    return {
        "id": backup["id"], "created": backup["created"], "reason": backup["reason"],
        "rooms": len(backup.get("rooms", [])), "devices": len(devices),
        "thermostats": sum(1 for d in devices.values() if d["type"] in (1, 2, 3)),
        "keep": bool(backup.get("keep")), "confirmed": backup.get("confirmed"),
    }


def device_view(backup: dict) -> list[dict]:
    """Readable content of a backup per device (for the panel)."""
    rooms = {room["id"]: room["name"] for room in backup.get("rooms", [])}
    result = []
    for address, device in sorted(backup.get("devices", {}).items(),
                                  key=lambda item: (item[1]["room_id"], item[1]["name"])):
        config = config_of(device)
        entry = {
            "address": address, "serial": device["serial"], "name": device["name"],
            "type": device.get("type_name"), "room": rooms.get(device["room_id"], f"Raum {device['room_id']}"),
            "room_id": device["room_id"], "parameters": None, "program": None,
        }
        if config is not None:
            keys = TEMPERATURE_FIELDS if config.is_wall else TEMPERATURE_FIELDS + VALVE_FIELDS
            entry["parameters"] = {FIELD_LABELS[key]: _fmt(key, getattr(config, key)) for key in keys
                                   if not (config.is_wall and key == "window_open_duration")}
        program = program_of(device)
        if program:
            entry["program"] = {day: [{"until": u, "temp": t} for u, t in program[day]] for day in DAY_KEYS}
        result.append(entry)
    return result


# --- restore plan ---------------------------------------------------------
_DAYS_SHORT = ("Sa", "So", "Mo", "Di", "Mi", "Do", "Fr")


def _fmt(key, value):
    if key in TEMPERATURE_FIELDS[:6]:
        return f"{value:g} °C".replace(".", ",")
    if key == "decalc_day":
        return _DAYS_SHORT[value] if 0 <= value < 7 else str(value)
    if key == "decalc_hour":
        return f"{value}:00 Uhr"
    if key in ("window_open_duration", "boost_duration"):
        return f"{value} min"
    if key in ("boost_valve_position", "max_valve_position", "valve_offset"):
        return f"{value} %"
    return str(value)


def _fmt_day(points) -> str:
    return ", ".join(f"bis {u // 60:02d}:{u % 60:02d} {t:g} °C".replace(".", ",") for u, t in points)


def config_differences(target: ThermostatConfig, current: ThermostatConfig | None, family: str) -> list[dict]:
    keys = TEMPERATURE_FIELDS if family == "temperature" else VALVE_FIELDS
    diffs = []
    for key in keys:
        if target.is_wall and key == "window_open_duration":
            continue
        wanted = getattr(target, key)
        have = None if current is None else getattr(current, key)
        if have is None or abs(float(have) - float(wanted)) > 0.01:
            diffs.append({"field": FIELD_LABELS[key], "backup": _fmt(key, wanted),
                          "cube": "–" if have is None else _fmt(key, have)})
    return diffs


def _room_reference(backup: dict, room_id: int) -> str | None:
    """Device whose program stands for the room: wall thermostat first."""
    candidates = sorted(
        (0 if device["type"] == 3 else 1, address)
        for address, device in backup["devices"].items()
        if device["room_id"] == room_id and device["type"] in (1, 2, 3) and device.get("c")
    )
    return candidates[0][1] if candidates else None


def plan_restore(backup: dict, current: dict, addresses: list[str] | None = None) -> dict:
    """Steps that bring the Cube from `current` back to `backup`.

    `current` is a backup-shaped snapshot of the Cube now. Returns
    {"steps": [...], "devices": [per device differences and notes],
     "metadata_differs": bool}. Each step is one radio command or one
    program day (two telegrams) and carries what is needed to send it.
    """
    wanted = set(addresses) if addresses is not None else None
    now_devices = current.get("devices", {})
    rooms = {room["id"]: room["name"] for room in backup.get("rooms", [])}
    steps, report = [], []
    program_rooms: dict[int, list[str]] = {}

    for address, device in sorted(backup.get("devices", {}).items(),
                                  key=lambda item: (item[1]["room_id"], item[1]["name"])):
        if wanted is not None and address not in wanted:
            continue
        label = f"{rooms.get(device['room_id'], 'Raum ' + str(device['room_id']))} {device['name']}"
        entry = {"address": address, "label": label, "type": device.get("type_name"),
                 "differences": [], "note": None}
        report.append(entry)
        if device["type"] not in (1, 2, 3):
            entry["note"] = "Keine Einstellungen zum Zurückspielen (nur Name und Raum, siehe Metadaten)."
            continue
        now = now_devices.get(address)
        if now is None:
            entry["note"] = ("Gerät ist im Cube nicht mehr angelernt. Erst neu anlernen (MAX!-Software, "
                             "Wartungsmodus), dann die Sicherung erneut zurückspielen.")
            continue
        target = config_of(device)
        if target is None:
            entry["note"] = "Sicherung enthält keine Konfiguration dieses Geräts."
            continue
        have = config_of(now)
        room_now = have.room_id if have is not None else now["room_id"]
        target = replace(target, room_id=room_now)
        families = ("temperature",) if target.is_wall else ("temperature", "valve")
        for family in families:
            diffs = config_differences(target, have, family)
            if diffs:
                entry["differences"] += diffs
                steps.append({
                    "kind": family, "address": address, "label": label,
                    "title": "Temperaturen" if family == "temperature" else "Ventil und Boost",
                    "config": asdict(target),
                })
        program_rooms.setdefault(room_now, []).append(address)

    # Week programs go to the room (room mode, like the editor): the program
    # of the room's reference thermostat in the backup.
    for room_id, members in sorted(program_rooms.items()):
        backup_room = backup["devices"][members[0]]["room_id"]
        reference = _room_reference(backup, backup_room) or members[0]
        target_program = program_of(backup["devices"][reference])
        if not target_program:
            continue
        reference_address = members[0]
        for address in members:
            if now_devices[address]["type"] == 3:
                reference_address = address
        for day in DAY_KEYS:
            differing = [a for a in members if (program_of(now_devices[a]) or {}).get(day) != target_program[day]]
            if not differing:
                continue
            for address in differing:
                item = next(e for e in report if e["address"] == address)
                old = (program_of(now_devices[address]) or {}).get(day)
                item["differences"].append({"field": f"Wochenprogramm {DAY_NAMES[day]}",
                                            "backup": _fmt_day(target_program[day]),
                                            "cube": _fmt_day(old) if old else "–"})
            steps.append({
                "kind": "program", "address": reference_address, "room_id": room_id, "day": day,
                "label": next(e["label"] for e in report if e["address"] == reference_address),
                "title": f"Wochenprogramm {DAY_NAMES[day]} (ganzer Raum)",
                "points": [[u, t] for u, t in target_program[day]],
                "check": differing,
            })

    metadata_differs = bool(backup.get("metadata")) and backup.get("metadata") != current.get("metadata")
    return {"steps": steps, "devices": report, "metadata_differs": metadata_differs}


def telegrams_of(step: dict) -> list[bytes]:
    """Radio telegrams of one restore step."""
    if step["kind"] == "program":
        return encode_day_telegrams(int(step["address"], 16), step["room_id"], step["day"],
                                    [tuple(p) for p in step["points"]])
    config = config_from_dict(step["config"])
    return [encode_config(config, "valve" if step["kind"] == "valve" else "temperature")]


def config_from_dict(data: dict) -> ThermostatConfig:
    names = {f.name for f in fields(ThermostatConfig)}
    return ThermostatConfig(**{k: v for k, v in data.items() if k in names})


def step_done(step: dict, now_devices: dict) -> bool:
    """Whether the Cube's current data already show what the step wants."""
    if step["kind"] == "program":
        for address in step.get("check", [step["address"]]):
            device = now_devices.get(address)
            program = program_of(device) if device else None
            if not program or program.get(step["day"]) != [tuple(p) for p in step["points"]]:
                return False
        return True
    device = now_devices.get(step["address"])
    have = config_of(device) if device else None
    return have is not None and not config_differences(config_from_dict(step["config"]), have, step["kind"])
