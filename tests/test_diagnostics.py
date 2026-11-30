"""Coordinator, diagnostic entities, buttons and diagnostics download, with the
real maxcube-api (Commander mocked) and real Cube responses."""
import asyncio
import base64
import enum
import sys
import types
from unittest.mock import patch

import os
import pathlib
import sys

_HERE = pathlib.Path(__file__).resolve().parent
PKG = str(_HERE.parent)
sys.path.insert(0, str(_HERE))
if os.environ.get("MAXCUBE_API_PATH"):
    sys.path.insert(0, os.environ["MAXCUBE_API_PATH"])
from cube_samples import INIT_RESPONSE_2  # noqa: E402  real H/M/C/L lines
from maxcube.message import Message  # noqa: E402


def mod(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


class HomeAssistantError(Exception):
    pass


class DataUpdateCoordinator:
    def __init__(self, hass, logger, name, update_interval):
        self.hass, self.data, self.last_update_success = hass, None, True

    def async_update_listeners(self):
        pass

    async def async_request_refresh(self):
        self.data = await self._async_update_data()


class CoordinatorEntity:
    def __init__(self, coordinator):
        self.coordinator = coordinator

    @property
    def available(self):
        return self.coordinator.last_update_success


class DeviceInfo(dict):
    pass


class DeviceRegistry:
    def async_get_or_create(self, *, config_entry_id, via_device_id=None, **kw):
        pass


class Flag(enum.StrEnum):
    BATTERY = "battery"; WINDOW = "window"; CONNECTIVITY = "connectivity"; PROBLEM = "problem"


mod("homeassistant")
mod("homeassistant.config_entries", ConfigEntry=object)
mod("homeassistant.const", CONF_HOST="host", CONF_PORT="port", PERCENTAGE="%",
    EntityCategory=types.SimpleNamespace(CONFIG="config", DIAGNOSTIC="diagnostic"))
mod("homeassistant.core", HomeAssistant=object)
mod("homeassistant.exceptions", ConfigEntryNotReady=Exception, HomeAssistantError=HomeAssistantError)
mod("homeassistant.helpers")
mod("homeassistant.helpers.device_registry", DeviceInfo=DeviceInfo, DeviceRegistry=DeviceRegistry,
    async_get=lambda h: None)
sys.modules["homeassistant.helpers"].device_registry = sys.modules["homeassistant.helpers.device_registry"]
mod("homeassistant.helpers.entity_registry", async_get=lambda h: None, RegistryEntry=object, EntityRegistry=object)
mod("homeassistant.helpers.entity", entity_sources=lambda h: {})
mod("homeassistant.helpers.update_coordinator", DataUpdateCoordinator=DataUpdateCoordinator,
    UpdateFailed=type("UpdateFailed", (Exception,), {}), CoordinatorEntity=CoordinatorEntity)
comps = mod("homeassistant.components")
comps.persistent_notification = mod("homeassistant.components.persistent_notification", async_create=lambda *a, **k: None)
mod("homeassistant.components.binary_sensor", BinarySensorEntity=object, BinarySensorDeviceClass=Flag)
mod("homeassistant.components.sensor", SensorEntity=object,
    SensorStateClass=types.SimpleNamespace(MEASUREMENT="measurement"),
    SensorDeviceClass=types.SimpleNamespace(ENUM="enum", TIMESTAMP="timestamp"))
mod("homeassistant.components.button", ButtonEntity=object, ButtonDeviceClass=types.SimpleNamespace(RESTART="restart"))
mod("homeassistant.components.select", SelectEntity=type("SelectEntity", (), {"options": property(lambda self: self._attr_options)}))
mod("homeassistant.components.number", NumberEntity=object, NumberMode=types.SimpleNamespace(BOX="box"))
mod("homeassistant.components.diagnostics", async_redact_data=lambda d, keys: {
    k: ({kk: ("**REDACTED**" if kk in keys else vv) for kk, vv in v.items()} if isinstance(v, dict) else v)
    for k, v in d.items()})
import datetime as _dtm
import zoneinfo as _zi
_TZ = _zi.ZoneInfo("Europe/Berlin")
FAKE_NOW = {"now": _dtm.datetime(2026, 11, 28, 17, 0, tzinfo=_TZ)}
mod("homeassistant.util")
mod("homeassistant.util.dt", now=lambda: FAKE_NOW["now"], get_default_time_zone=lambda: _TZ,
    as_local=lambda d: d.astimezone(_TZ))
sys.modules["homeassistant.util"].dt = sys.modules["homeassistant.util.dt"]
mod("custom_components").__path__ = [PKG + "/custom_components"]

import importlib  # noqa: E402

integ = importlib.import_module("custom_components.maxcube_evolution")
bs = importlib.import_module("custom_components.maxcube_evolution.binary_sensor")
sensor = importlib.import_module("custom_components.maxcube_evolution.sensor")
button = importlib.import_module("custom_components.maxcube_evolution.button")
select = importlib.import_module("custom_components.maxcube_evolution.select")
number = importlib.import_module("custom_components.maxcube_evolution.number")
diag = importlib.import_module("custom_components.maxcube_evolution.diagnostics")


class Hass:
    data = {}

    async def async_add_executor_job(self, fn, *args):
        return fn(*args)


hass = Hass()
entry = types.SimpleNamespace(data={"host": "192.168.1.50", "port": 62910, "cube_serial": "JEQ0341267"},
                              options={}, entry_id="E1")
co = integ.CubeCoordinator(hass, entry)
hass.data["maxcube_evolution"] = {"E1": co}

# Real response 2, but the L: line replaced: thermostat 0E2EBA with link error and
# unknown gateway, window contact 0CA2B2 with error bit; wall thermostat unchanged.
l_orig = base64.b64decode([m for m in INIT_RESPONSE_2 if m.cmd == "L"][0].arg)
data = bytearray(l_orig)
pos = 0
while pos < len(data):
    addr = data[pos + 1:pos + 4].hex().upper()
    if addr == "0E2EBA":
        data[pos + 6] = (data[pos + 6] | 0x40) & ~0x10  # link error, gateway unknown
    if addr == "0CA2B2":
        data[pos + 5] |= 0x08  # error bit
    pos += data[pos] + 1
messages = [m for m in INIT_RESPONSE_2 if m.cmd != "L"] + [Message("L", base64.b64encode(bytes(data)).decode())]

with patch("maxcube.cube.Commander") as Commander:
    Commander.return_value.update.return_value = messages
    co.data = co._sync_update()
co._track_status(co.data)  # done by _async_update_data in the real flow

print("devices:", {s: (d.rf_address, d.name) for s, d in co.data.items()})
assert (co.duty_cycle, co.free_memory_slots) == (0x4b, 0x29)
print("ok: duty/slots from H: every poll ->", co.duty_cycle, co.free_memory_slots)

ser = {d.rf_address: s for s, d in co.data.items()}
thermo, wall, contact = ser["0E2EBA"], ser["0A0881"], ser["0CA2B2"]


def added(platform):
    out = []

    async def run():
        await platform.async_setup_entry(hass, entry, lambda ents: out.extend(ents))
    asyncio.run(run())
    return out


bins = added(bs)
by = {(type(e).__name__, e.serial): e for e in bins}
link_t = by[("CubeLink", thermo)]
assert link_t.available and link_t.is_on is False
assert link_t.extra_state_attributes["gateway_known"] is False
assert by[("CubeLink", wall)].is_on is True
assert by[("CubeErrorFlag", contact)].is_on is True and by[("CubeErrorFlag", wall)].is_on is False
assert ("CubePanelLock", contact) not in by and by[("CubePanelLock", wall)].is_on is False
print("ok: per-device link/error/panel entities")

sens = added(sensor)
prob = [e for e in sens if type(e).__name__ == "CubeRadioProblems"][0]
# thermostat: link error -> problem; window contact: error bit -> problem
assert prob.native_value == 2, prob.native_value
attrs = prob.extra_state_attributes
assert attrs["verknuepfungsfehler"] == [co.device_label(thermo)], attrs
assert attrs["antwortet_nicht"] == [co.device_label(contact)], attrs
assert attrs["keine_daten"] == [] and attrs["unbekannte_geraete"] == [], attrs
print("ok: summary sensor ->", prob.native_value, attrs)
status_ents = {e.serial: e for e in sens if type(e).__name__ == "CubeRadioStatus"}
assert status_ents[thermo].native_value == "verknuepfungsfehler"
assert status_ents[contact].native_value == "antwortet_nicht"
assert status_ents[wall].native_value == "ok"
a = status_ents[thermo].extra_state_attributes
assert a["link_error"] is True and "Antennensymbol" in a["hinweis"] and "seit" in a, a
print("ok: per-device radio status ->", {co.device_label(k): v.native_value for k, v in status_ents.items()})
dist = [e for e in sens if type(e).__name__ == "CubeDisturbances"][0]
print("ok: Störungen ->", dist.native_value)
assert co.device_label(thermo) in dist.native_value and "Cube-Uhr" in dist.native_value
clock = [e for e in sens if type(e).__name__ == "CubeClock"][0]
# sample H: line has date 11-02-03 17:2a -> 2017-02-03 23:42, far from "now"
assert clock.native_value < -60 * 24 * 365 and clock.extra_state_attributes["cube_uhrzeit"].startswith("2017-02-03")
assert clock._attr_native_unit_of_measurement == "min" and clock.extra_state_attributes["gelesen"]
print("ok: Cube clock offset ->", clock.native_value, clock.extra_state_attributes)

# "Uhrzeit setzen": the new time shows at once, without a reconnect.
saved_send = co._io_send
co._io_send = lambda telegram, fallback=None, reply_cmd="S", timeout=5.0: (telegram.startswith(b"v:") or None) and (3, False, 30)
saved_refresh = co.async_request_refresh
co.async_request_refresh = lambda: asyncio.sleep(0)
asyncio.run(co.async_set_time())
assert clock.native_value == 0, clock.native_value
co._io_send, co.async_request_refresh = saved_send, saved_refresh
print("ok: Uhrzeit setzen -> offset", clock.native_value, "without reconnect")

btns = added(button)
names = sorted((type(b).__name__, co.device_label(getattr(b, "serial", "")) if hasattr(b, "serial") else "cube") for b in btns)
assert ("ResendConfigButton", co.device_label(thermo)) in names
assert ("WakeUpButton", co.device_label(wall)) in names
assert ("ResendConfigButton", co.device_label(wall)) in names
assert names.count(("DisplayButton", co.device_label(wall))) == 2
assert ("ResetErrorButton", "cube") in names and ("MigrateCoreButton", "cube") in names
assert ("RebootButton", "cube") in names and ("SetTimeButton", "cube") in names
reboot_btn = next(b for b in btns if type(b).__name__ == "RebootButton")
assert reboot_btn.available
rebooted = []
with patch.object(integ, "reboot", lambda serial: rebooted.append(serial)):
    asyncio.run(reboot_btn.async_press())
assert rebooted == ["JEQ0341267"] and co.cube is None, rebooted
print("ok: reboot button sends UDP reboot for", rebooted[0])
assert not any(lbl == co.device_label(contact) for _, lbl in names)
print("ok: buttons ->", names)

# --- resend config ---
sent = []
proto = importlib.import_module("custom_components.maxcube_evolution.protocol")
cfg_obj = proto.ThermostatConfig(0x0E2EBA, 1, 21, 17, 30.5, 4.5, 0, 12, 15, 5, 80, 1, 12, 100, 0)
with patch.object(integ, "fetch_config", lambda h, p, a: (sent.append(("c", a)), cfg_obj)[1]), \
     patch.object(integ, "send_config", lambda h, p, c, fam: (sent.append(("s", fam)), (10, False, 40))[1]), \
     patch("maxcube.cube.Commander") as Commander:
    Commander.return_value.update.return_value = messages
    asyncio.run(co.async_resend_config(thermo))
assert sent == [("c", 0x0E2EBA), ("s", "temperature"), ("s", "valve")], sent
assert co.parameter_cache[thermo] is cfg_obj and co.duty_cycle == 0x4b  # refreshed from H after
print("ok: resend sends temperature + valve telegram")

with patch.object(integ, "fetch_config", lambda h, p, a: cfg_obj), \
     patch.object(integ, "send_config", lambda h, p, c, fam: (12, True, 40)):
    try:
        asyncio.run(co.async_resend_config(thermo))
    except HomeAssistantError as exc:
        print("ok: S: error reported ->", exc)
    else:
        raise AssertionError("expected error")
assert co.command_error is True
assert co.last_command["befehl"] == "Konfiguration senden (temperature)" and co.last_command["ergebnis"] == "Fehler"
assert any(l.startswith("Befehl verworfen: Konfiguration senden (temperature)") for l in sensor.disturbance_lines(co)), sensor.disturbance_lines(co)
err_sensor = next(e for e in added(sensor) if getattr(e, "key", None) == "command_error")
assert err_sensor.extra_state_attributes["letzter_befehl"] == "Konfiguration senden (temperature)"
print("ok: command error shows command, device and hint")

co.duty_cycle = 85
try:
    asyncio.run(co.async_resend_config(thermo))
except HomeAssistantError as exc:
    print("ok: refused at high duty ->", str(exc)[:50], "...")
else:
    raise AssertionError("expected duty refusal")
co.duty_cycle = 5
wall_cfg = proto.ThermostatConfig(0x0A0881, 2, 21.5, 16.5, 30.5, 4.5, 0, 12, 0, 0, 0, 0, 0, 0, 0, kind="wall")
sent.clear()
with patch.object(integ, "fetch_config", lambda h, p, a: (sent.append(("c", a)), wall_cfg)[1]), \
     patch.object(integ, "send_config", lambda h, p, c, fam: (sent.append(("s", fam)), None)[1]), \
     patch("maxcube.cube.Commander") as Commander:
    Commander.return_value.update.return_value = messages
    asyncio.run(co.async_resend_config(wall))
assert sent == [("c", 0x0A0881), ("s", "temperature")], sent
print("ok: wall thermostat resend sends only the temperature telegram")

# --- wake-up ---
co.duty_cycle = 5
woken = []
with patch.object(integ, "send_wakeup", lambda h, p, a: (woken.append(a), None)[1]), \
     patch("maxcube.cube.Commander") as Commander:
    Commander.return_value.update.return_value = messages
    asyncio.run(co.async_wakeup(wall))
assert woken == [0x0A0881]
print("ok: wake-up sent to", hex(woken[0]))

# --- display, vacation, reset error (telegram content is tested in test_status_real) ---
import datetime as _dt
telegrams = []
def fake_send(h, p, t):
    telegrams.append(t)
    return (7, False, 40)
with patch.object(integ, "send_telegram", fake_send), patch("maxcube.cube.Commander") as Commander:
    Commander.return_value.update.return_value = messages
    asyncio.run(co.async_set_display(wall, True))
    asyncio.run(co.async_set_vacation(thermo, 12.0, _dt.datetime(2026, 12, 15, 18, 45)))
    asyncio.run(co.async_reset_error())
assert telegrams[0] == proto.encode_display(0x0A0881, 2, True)
assert telegrams[1] == proto.encode_vacation(0x0E2EBA, 1, 12.0, _dt.datetime(2026, 12, 15, 18, 45))
assert telegrams[2] == proto.RESET_ERROR
assert co.command_error is False
for bad in (lambda: co.async_set_display(thermo, True), lambda: co.async_set_vacation(contact, 12.0, _dt.datetime(2027, 1, 1))):
    try:
        asyncio.run(bad())
    except HomeAssistantError:
        pass
    else:
        raise AssertionError("expected refusal")
co.duty_cycle = 90
try:
    asyncio.run(co.async_set_display(wall, False))
except HomeAssistantError:
    print("ok: display/vacation/reset, wrong device types and high duty refused")
co.duty_cycle = 5
with patch.object(integ, "send_telegram", lambda h, p, t: None), patch("maxcube.cube.Commander") as Commander:
    Commander.return_value.update.return_value = messages
    asyncio.run(co.async_reset_error())
assert co.command_error is None  # no S: answer -> unknown, not claimed OK

# --- boost duration select (incl. 60 min) and wall thermostat numbers ---
co.parameter_cache[thermo] = cfg_obj
co.parameter_cache[wall] = wall_cfg
sels = added(select)
assert [s_.serial for s_ in sels] == [thermo], [s_.serial for s_ in sels]
sel = sels[0]
assert "60 min" in sel.options and sel.current_option == "5 min"
writes = []
async def fake_write(serial, key, value, family):
    writes.append((serial, key, value, family))
co.async_write_parameter = fake_write
asyncio.run(sel.async_select_option("60 min"))
assert writes == [(thermo, "boost_duration", 60, "valve")], writes
del co.async_write_parameter
nums = added(number)
wall_keys = sorted(n.key for n in nums if getattr(n, 'serial', None) == wall)
assert sum(isinstance(n, number.AutoRebootMinutes) for n in nums) == 1, 'auto reboot minutes on the Cube'
assert wall_keys == sorted(number.WALL_KEYS), wall_keys
assert not any(getattr(n, "key", None) == "boost_duration" for n in nums)
assert next(n for n in nums if getattr(n, "serial", None) == wall and n.key == "temperature_offset").native_value == 0
print("ok: boost select with 60 min, wall thermostat numbers ->", wall_keys)
try:
    asyncio.run(co.async_write_parameter(wall, "max_valve_position", 50, "valve"))
except HomeAssistantError as exc:
    print("ok: valve setting refused for wall thermostat ->", exc)
else:
    raise AssertionError("expected refusal")

# --- new host after discovery is remembered, without reload ---
updates = []
hass.config_entries = types.SimpleNamespace(
    async_update_entry=lambda e, data: (updates.append(data), setattr(e, "data", data)),
    async_reload=lambda *_: (_ for _ in ()).throw(AssertionError("must not reload")))
UpdateFailed = sys.modules["homeassistant.helpers.update_coordinator"].UpdateFailed
calls = {"n": 0}
real_sync = co._sync_update
def flaky():
    calls["n"] += 1
    if calls["n"] == 1:
        raise UpdateFailed("old address unreachable")
    return real_sync()
co._sync_update = flaky
disc = importlib.import_module("custom_components.maxcube_evolution.discovery")
with patch.object(integ, "discover", lambda: [disc.CubeDescriptor("192.168.1.77", "Cube", "JEQ0341267")]), \
     patch("maxcube.cube.Commander") as Commander:
    Commander.return_value.update.return_value = messages
    asyncio.run(co._async_update_data())
assert co.host == "192.168.1.77" and updates and updates[-1]["host"] == "192.168.1.77", updates
asyncio.run(integ._options_updated(hass, entry))  # same options -> no reload
print("ok: new host persisted, no reload on data-only update")
del co._sync_update

# --- diagnostics download ---
d = asyncio.run(diag.async_get_config_entry_diagnostics(hass, entry))
assert d["entry"]["data"]["host"] == "**REDACTED**" and d["entry"]["data"]["cube_serial"] == "**REDACTED**"
dt = [x for x in d["devices"] if x["rf_address"] == "0E2EBA"][0]
assert dt["status"]["link_error"] is True and dt["loaded_configuration"]["comfort_temperature"] == 21
print("ok: diagnostics ->", d["cube"], "| devices:", len(d["devices"]))
print("ALL OK")
