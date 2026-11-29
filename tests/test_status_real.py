"""EvolutionCube and protocol parsers against the real maxcube-api 0.4.3 code
and real Cube responses taken from maxcube-api's own test suite."""
import base64
import sys
import types

import os
import pathlib
import sys

_HERE = pathlib.Path(__file__).resolve().parent
PKG = str(_HERE.parent)
sys.path.insert(0, str(_HERE))
if os.environ.get("MAXCUBE_API_PATH"):
    sys.path.insert(0, os.environ["MAXCUBE_API_PATH"])


def mod(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


mod("custom_components").__path__ = [PKG + "/custom_components"]
mod("custom_components.maxcube_evolution").__path__ = [PKG + "/custom_components/maxcube_evolution"]

import importlib  # noqa: E402
from unittest.mock import patch  # noqa: E402

from cube_samples import INIT_RESPONSE_1, INIT_RESPONSE_2  # noqa: E402  (real data)

proto = importlib.import_module("custom_components.maxcube_evolution.protocol")
cubemod = importlib.import_module("custom_components.maxcube_evolution.cube")


def make_cube(messages):
    with patch("maxcube.cube.Commander") as Commander:
        Commander.return_value.update.return_value = messages
        return cubemod.EvolutionCube("host", 62910)


# --- 1: real init response 1 (4 radiator thermostats) ---
c1 = make_cube(INIT_RESPONSE_1)
assert c1.serial == "KEQ0566338", c1.serial
assert (c1.duty_cycle, c1.free_memory_slots) == (0, 0x32), (c1.duty_cycle, c1.free_memory_slots)
assert len(c1.devices) == 4
for dev in c1.devices:
    st = c1.status_of(dev)
    assert st is not None, dev.rf_address
    assert bool(dev.battery) == st.battery_low, (dev.rf_address, dev.battery, st)
print("ok: response 1 ->", {d.rf_address: c1.status_of(d).raw for d in c1.devices},
      "duty", c1.duty_cycle, "slots", c1.free_memory_slots)
print("   flags 06BC53:", c1.status_of(c1.device_by_rf("06BC53")).as_dict())

# --- 2: real init response 2 (thermostat, wall thermostat, window contact; duty 0x4b) ---
c2 = make_cube(INIT_RESPONSE_2)
assert c2.duty_cycle == 0x4b and c2.free_memory_slots == 0x29
names = {d.rf_address: (d.name, c2.status_of(d)) for d in c2.devices}
assert all(st is not None for _, st in names.values()), names
print("ok: response 2 ->", {a: (n, s.raw, "link_err" if s.link_error else "link_ok") for a, (n, s) in names.items()})

# --- 3: synthetic L with link error / error / panel lock / gateway unknown ---
sub = bytes([11]) + bytes.fromhex("0a1b2c") + b"\x00" + bytes([0x08 | 0x02, 0x40 | 0x20 | 0x01]) + bytes(5)
ok = bytes([11]) + bytes.fromhex("0a1b2d") + b"\x00" + bytes([0x12, 0x18]) + bytes(5)
st = proto.parse_l_status(base64.b64encode(sub + ok).decode())
a, b = st["0A1B2C"], st["0A1B2D"]
assert a.link_error and a.error and a.panel_locked and not a.gateway_known and a.initialized and not a.valid
assert not b.link_error and not b.error and b.gateway_known and b.valid and b.dst
print("ok: synthetic flags decode")

# --- 4: robustness ---
assert proto.parse_l_status("!!!") == {}
assert proto.parse_l_status(base64.b64encode(bytes([11, 1, 2])).decode()) == {}
assert proto.parse_h_duty_slots("KEQ,1,2") is None
assert proto.parse_h_duty_slots("a,b,c,d,e,zz,01") is None
print("ok: malformed input ignored")

# --- 5: real C response decodes with our parameter decoder ---
craw = [m for m in INIT_RESPONSE_1 if m.cmd == "C" and m.arg.lower().startswith("06bc53")][0]
cfg = proto.decode_c_line("C:" + craw.arg, 0x06BC53)
print("ok: real C decode ->", cfg)
assert 4.5 <= cfg.eco_temperature <= cfg.comfort_temperature <= 30.5
assert cfg.room_id == 1

# --- 6: wake-up telegram ---
assert proto.encode_wakeup(0x0A1B2C) == b"z:30,D,0a1b2c\r\n"
print("ALL OK")

# --- 7: real C configs survive decode -> encode unchanged (used by resend) ---
for resp in (INIT_RESPONSE_1, INIT_RESPONSE_2):
    for m in resp:
        if m.cmd != "C":
            continue
        addr = int(m.arg.split(",")[0], 16)
        try:
            cfg = proto.decode_c_line("C:" + m.arg, addr)
        except ValueError as exc:
            print("   skip", hex(addr), exc)
            continue
        if cfg is None:
            continue
        raw = base64.b64decode(m.arg.split(",")[1])
        if cfg.is_wall:
            # 4 temperatures, offset (byte 204), window-open temperature (205), no duration
            enc = base64.b64decode(proto.encode_config(cfg, "temperature")[2:-2])
            assert enc[10:] == raw[18:22] + raw[204:206] + b"\x00", (hex(addr), enc[10:].hex())
            try:
                proto.encode_config(cfg, "valve")
            except ValueError:
                pass
            else:
                raise AssertionError("valve family must be refused for wall thermostats")
            print("ok: real wall thermostat", hex(addr), cfg)
            continue
        for fam, sl in (("temperature", slice(18, 25)), ("valve", slice(25, 29))):
            enc = base64.b64decode(proto.encode_config(cfg, fam)[2:-2])
            assert enc[10:] == raw[sl], (hex(addr), fam, enc[10:].hex(), raw[sl].hex())
        print("ok: real config", hex(addr), "re-encodes byte-identical")

# --- 8: new telegrams, checked against Kazakov's encoding ---
import datetime as _dt
pkt = base64.b64decode(proto.encode_display(0x0A0881, 2, True)[2:-2])
assert pkt.hex() == "000482000000" + "0a0881" + "02" + "04", pkt.hex()
pkt = base64.b64decode(proto.encode_display(0x0A0881, 2, False)[2:-2])
assert pkt.hex().endswith("0200"), pkt.hex()
# 15 Dec 2026 18:45, 12 °C -> mode bits 10 + 24 ; (12//2)*32+15 ; (12%2)*128+26 ; 37 half hours
pkt = base64.b64decode(proto.encode_vacation(0x0E2EBA, 1, 12.0, _dt.datetime(2026, 12, 15, 18, 45))[2:-2])
assert pkt.hex() == "000440000000" + "0e2eba" + "01" + f"{0x80 + 24:02x}" + f"{6*32+15:02x}" + f"{0*128+26:02x}" + f"{37:02x}", pkt.hex()
# odd month: 3 March 2027 00:10 -> (3//2)*32+3, 128+27, 0
pkt = base64.b64decode(proto.encode_vacation(0x0E2EBA, 1, 4.5, _dt.datetime(2027, 3, 3, 0, 10))[2:-2])
assert pkt[-3:] == bytes((1*32+3, 128+27, 0)) and pkt[-4] == 0x80 + 9, pkt.hex()
for bad in ((40.0, _dt.datetime(2027, 1, 1)), (12.3, _dt.datetime(2027, 1, 1))):
    try:
        proto.encode_vacation(0x0E2EBA, 1, *bad)
    except ValueError:
        pass
    else:
        raise AssertionError(bad)
assert proto.RESET_ERROR == b"r:\r\n"
print("ok: display, vacation and reset telegrams")
# --- 9: Cube clock and set-time telegram, checked against the zone a real Cube stores ---
cube_c = [m for m in INIT_RESPONSE_1 if m.cmd == "C" and m.arg.lower().startswith("0b6475")][0]
stored_zone = base64.b64decode(cube_c.arg.split(",")[1])[-24:]
assert proto.encode_zone() == stored_zone, (proto.encode_zone().hex(), stored_zone.hex())
t = proto.encode_set_time(_dt.datetime(2026, 11, 28, 17, 0))
zone_b64, secs = t[2:-2].split(b",")
assert base64.b64decode(zone_b64) == stored_zone
assert _dt.datetime(2000, 1, 1) + _dt.timedelta(seconds=int(secs, 16)) == _dt.datetime(2026, 11, 28, 17, 0)
h = [m for m in INIT_RESPONSE_1 if m.cmd == "H"][0].arg
assert proto.parse_h_clock(h) == _dt.datetime(2015, 12, 25, 21, 39), proto.parse_h_clock(h)
for raw, expected in (("1219", "ok"), ("1259", "verknuepfungsfehler"), ("1a19", "antwortet_nicht"),
                      ("1a59", "verknuepfung_und_fehler"), ("0000", "keine_daten"), ("1200", "ok")):
    assert proto.classify_status(proto.decode_status_flags(int(raw[:2], 16), int(raw[2:], 16))) == expected, raw
print("ok: clock, set-time telegram and status classification")
print("ALL OK 2")


# Classification like the eQ-3 MAX! software (valid 0x10, initialized 0x02).
from custom_components.maxcube_evolution.protocol import (  # noqa: E402
    STATUS_NO_DATA as _ND, STATUS_OK as _OK, STATUS_OUTDATED as _OUT, STATUS_LINK as _LK,
    classify_status as _cls, decode_status_flags as _dec,
)
assert _cls(_dec(0x12, 0x19)) == _OK
assert _cls(_dec(0x10, 0x10)) == _OUT, "valid but not initialized -> outdated"
assert _cls(_dec(0x08, 0x40)) == _ND, "not valid -> no data, whatever else is set"
assert _cls(_dec(0x00, 0x00)) == _ND
assert _cls(_dec(0x12, 0x59)) == _LK
print("ok: classification like the MAX! software")
print("ALL OK")
