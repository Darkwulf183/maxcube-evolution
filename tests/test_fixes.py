"""Stub-based checks for the 0.2.4 fixes (no Home Assistant available here)."""
import asyncio
import sys
import types
import enum

import os
import pathlib
import sys

_HERE = pathlib.Path(__file__).resolve().parent
PKG_ROOT = str(_HERE.parent)
sys.path.insert(0, str(_HERE))
if os.environ.get("MAXCUBE_API_PATH"):
    sys.path.insert(0, os.environ["MAXCUBE_API_PATH"])


def mod(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


class HomeAssistantError(Exception):
    pass


class ConfigEntryNotReady(Exception):
    pass


class UpdateFailed(Exception):
    pass


class DataUpdateCoordinator:
    def __init__(self, hass, logger, name, update_interval):
        self.hass = hass
        self.data = None
        self.last_update_success = True

    def async_update_listeners(self):
        pass

    async def async_request_refresh(self):
        pass

    def async_set_updated_data(self, data):
        self.data = data


class CoordinatorEntity:
    def __init__(self, coordinator):
        self.coordinator = coordinator

    @property
    def available(self):
        return self.coordinator.last_update_success


class DeviceInfo(dict):
    def __init__(self, **kw):
        super().__init__(**kw)


registry_calls = []


class StrEnum(str, enum.Enum):
    pass


class HVACMode(StrEnum):
    OFF = "off"; AUTO = "auto"; HEAT = "heat"


class HVACAction(StrEnum):
    OFF = "off"; HEATING = "heating"; IDLE = "idle"


class ClimateEntityFeature(enum.IntFlag):
    TARGET_TEMPERATURE = 1; PRESET_MODE = 16; TURN_OFF = 128; TURN_ON = 256


mod("homeassistant")
mod("homeassistant.config_entries", ConfigEntry=object, ConfigFlow=object, OptionsFlow=object)
mod("homeassistant.const", CONF_HOST="host", CONF_PORT="port", ATTR_TEMPERATURE="temperature",
    UnitOfTemperature=types.SimpleNamespace(CELSIUS="°C"), PERCENTAGE="%",
    EntityCategory=types.SimpleNamespace(CONFIG="config", DIAGNOSTIC="diagnostic"))
mod("homeassistant.core", HomeAssistant=object)
mod("homeassistant.exceptions", ConfigEntryNotReady=ConfigEntryNotReady, HomeAssistantError=HomeAssistantError)
mod("homeassistant.helpers")
class DeviceRegistry:
    def async_get_or_create(self, *, config_entry_id, identifiers=None, via_device_id=None, **kw):
        pass


registry_calls_holder = []


class FakeRegistry:
    def async_get_or_create(self, **kw):
        registry_calls.append(kw)
        return types.SimpleNamespace(id="DEVREG-CUBE")


mod("homeassistant.helpers.device_registry", DeviceInfo=DeviceInfo, DeviceRegistry=DeviceRegistry,
    async_get=lambda hass: FakeRegistry())
mod("homeassistant.helpers.entity_registry", async_get=lambda hass: None, RegistryEntry=object, EntityRegistry=object)
registered_services = []
mod("homeassistant.helpers.config_validation", datetime=lambda v: v)
mod("homeassistant.helpers.entity_platform", async_get_current_platform=lambda: types.SimpleNamespace(
    async_register_entity_service=lambda *a, **k: registered_services.append(a)))
mod("homeassistant.util")
mod("homeassistant.util.dt", now=lambda: __import__("datetime").datetime.now(), as_local=lambda d: d)
mod("voluptuous", Required=lambda k, **kw: k, All=lambda *a: a, Coerce=lambda t: t, Range=lambda **k: k)
mod("homeassistant.helpers.entity", entity_sources=lambda hass: {})
mod("homeassistant.components.persistent_notification", async_create=lambda *a, **k: None)
sys.modules["homeassistant.helpers"].device_registry = sys.modules["homeassistant.helpers.device_registry"]
mod("homeassistant.helpers.update_coordinator", DataUpdateCoordinator=DataUpdateCoordinator,
    UpdateFailed=UpdateFailed, CoordinatorEntity=CoordinatorEntity)
mod("homeassistant.components")
sys.modules["homeassistant.components"].persistent_notification = sys.modules["homeassistant.components.persistent_notification"]
mod("homeassistant.components.switch", SwitchEntity=object)


class FakeStore:
    saved = {}

    def __init__(self, hass, version, key):
        self.key = key

    async def async_load(self):
        return FakeStore.saved.get(self.key)

    def async_delay_save(self, data_func, delay=0):
        FakeStore.saved[self.key] = data_func()


mod("homeassistant.helpers.storage", Store=FakeStore)
mod("homeassistant.components.climate", ClimateEntity=object, ClimateEntityFeature=ClimateEntityFeature,
    HVACMode=HVACMode, HVACAction=HVACAction, PRESET_NONE="none", PRESET_BOOST="boost",
    PRESET_COMFORT="comfort", PRESET_ECO="eco", PRESET_AWAY="away")


class FakeDevice:
    serial = "KEQ0000001"; rf_address = "0a1b2c"; room_id = 1; type = 3; name = "Wand"
    mode = 1; target_temperature = 21.0; valve_position = None

    def is_thermostat(self):
        return False

    def is_wallthermostat(self):
        return True


class FakeCube:
    instances = []

    def __init__(self, host, port):
        self.serial = "KEQ9999999"
        self.devices = [FakeDevice()]
        self.connected = True
        self.use_persistent_connection = True
        FakeCube.instances.append(self)

    def update(self):
        self.connected = True

    def disconnect(self):
        self.connected = False

    def set_temperature_mode(self, device, temperature, mode):
        self.connected = True
        return None  # maxcube-api versions that return nothing must not count as failure

    def room_by_id(self, rid):
        return types.SimpleNamespace(name="Bad")

    def devices_by_room(self, room):
        return self.devices


mod("maxcube")
mod("maxcube.cube", MaxCube=FakeCube)
mod("maxcube.device", MAX_DEVICE_MODE_AUTOMATIC=0, MAX_DEVICE_MODE_MANUAL=1,
    MAX_DEVICE_MODE_VACATION=2, MAX_DEVICE_MODE_BOOST=3)

sys.path.insert(0, PKG_ROOT)
import custom_components.maxcube_evolution as integ  # noqa: E402
from custom_components.maxcube_evolution.climate import CubeClimate  # noqa: E402
from custom_components.maxcube_evolution.entity import CubeEntity  # noqa: E402


class Hass:
    async def async_add_executor_job(self, fn, *args):
        return fn(*args)


entry = types.SimpleNamespace(data={"host": "1.2.3.4", "port": 62910}, options={}, entry_id="E1")
co = integ.CubeCoordinator(Hass(), entry)

# 1. The connection stays open between polls (like core and the MAX! software):
#    no periodic reconnects and no reconnect for own commands.
co.data = co._sync_update()
cube0 = FakeCube.instances[0]
assert cube0.connected is True and cube0.use_persistent_connection is True
disconnects = []
cube0.disconnect = lambda: disconnects.append(1)
for _ in range(5):
    co._sync_update()
assert disconnects == [], "never a periodic reconnect"


async def _command():
    async with co._cube_io():
        pass

asyncio.run(_command())
assert disconnects == [], "own commands keep the open connection"
assert len(FakeCube.instances) == 1
del cube0.disconnect
print("ok: persistent connection, no periodic reconnect, commands over it")

# 1b. The duty cycle of an S: answer is not overwritten by an older H: value.
cube0.duty_cycle, cube0.free_memory_slots = 12, 40
cube0.h_received = integ.time.monotonic()
co._sync_update()
assert co.duty_cycle == 12 and co.duty_at is not None
co._apply_command_status((38, False, 31), "Test")
co._sync_update()
assert co.duty_cycle == 38, "S: value is newer than the greeting"
cube0.h_received = integ.time.monotonic() + 1
co._sync_update()
assert co.duty_cycle == 12, "a fresh greeting wins again"
assert co.duty_age_seconds() < 5
released = []
co._release_connection = lambda: released.append(1)
co.async_request_refresh = lambda: asyncio.sleep(0)
assert asyncio.run(co.async_refresh_duty_if_stale()) is False and not released, "fresh value: no reconnect"
co._duty_mono -= integ.DUTY_STALE_SECONDS + 1
assert asyncio.run(co.async_refresh_duty_if_stale()) is True and released == [1], "stale: one reconnect"
del co._release_connection, co.async_request_refresh
cube0.duty_cycle = None
print("ok: duty cycle from S: answers, refresh only when stale")

# 1c. A sent mode is shown until the Cube confirms it (no jump back to the old mode).
dev = types.SimpleNamespace(mode=1, target_temperature=21.0)
co.pending_targets = {"S1": (0, None, integ.time.monotonic() + integ.PENDING_TARGET_SECONDS)}
co._apply_pending({"S1": dev})
assert dev.mode == 0 and "S1" in co.pending_targets, "stale L: data must not undo the sent mode"
dev.mode = 0
co._apply_pending({"S1": dev})
assert "S1" not in co.pending_targets, "confirmed by the Cube"
co.pending_targets = {"S1": (1, 19.5, integ.time.monotonic() - 1)}
dev.mode, dev.target_temperature = 0, 21.0
co._apply_pending({"S1": dev})
assert dev.mode == 0 and not co.pending_targets, "after the deadline the Cube's state wins"
print("ok: sent mode shown until confirmed, at most PENDING_TARGET_SECONDS")

# 1d. The new value shows at once; a rejected command puts the old one back.
class _Cube:
    command_supported = True

    def room_by_id(self, rid):
        return None
seen = []
dev = types.SimpleNamespace(mode=1, target_temperature=21.0, room_id=1, name="Test",
                            is_thermostat=lambda: True, is_wallthermostat=lambda: False)
saved = (co.cube, co.data, co._sync_set, co.async_update_listeners, co.async_request_refresh, co._ensure_room_free)
co.cube, co.data = _Cube(), {"S2": dev}
co._ensure_room_free = lambda *a: None
co.async_update_listeners = lambda: seen.append((dev.mode, dev.target_temperature))
co.async_request_refresh = lambda: asyncio.sleep(0)
co._sync_set = lambda serial, t, m: (12, False, 30)
asyncio.run(co.async_set_target("S2", None, 0))
assert seen[0] == (0, 21.0) and dev.mode == 0, seen
seen.clear()
co._sync_set = lambda serial, t, m: (12, True, 30)
try:
    asyncio.run(co.async_set_target("S2", 18.5, 1))
except HomeAssistantError:
    pass
else:
    raise AssertionError("rejected command must raise")
assert seen[0] == (1, 18.5) and (dev.mode, dev.target_temperature) == (0, 21.0), (seen, dev)
co.cube, co.data, co._sync_set, co.async_update_listeners, co.async_request_refresh, co._ensure_room_free = saved
co.pending_targets.clear()
print("ok: new value shown at once, undone when the Cube rejects the command")

# 1e. In a room with a wall thermostat, commands go to the wall thermostat
#     (it leads the room, like in the original MAX! software); every
#     thermostat of the room shows the new value at once.
def _dev(kind, room, mode=1, temp=21.0):
    return types.SimpleNamespace(mode=mode, target_temperature=temp, room_id=room, name=kind,
                                 is_thermostat=lambda: kind == "r", is_wallthermostat=lambda: kind == "w")
room = {"R1": _dev("r", 5), "R2": _dev("r", 5), "W": _dev("w", 5), "X": _dev("r", 6)}
sent_to = []
saved = (co.cube, co.data, co._sync_set, co.async_update_listeners, co.async_request_refresh, co._ensure_room_free)
co.cube, co.data = _Cube(), room
co._ensure_room_free = lambda *a: None
co.async_update_listeners = lambda: None
co.async_request_refresh = lambda: asyncio.sleep(0)
co._sync_set = lambda serial, t, m: (sent_to.append(serial), (12, False, 30))[1]
assert co.room_leader("R1") == "W" and co.room_leader("X") == "X"
asyncio.run(co.async_set_target("R1", None, 0))
assert sent_to == ["W"], "one telegram, to the wall thermostat"
assert all(room[k].mode == 0 for k in ("R1", "R2", "W")) and room["X"].mode == 1
assert set(co.pending_targets) >= {"R1", "R2", "W"} and "X" not in co.pending_targets
asyncio.run(co.async_set_target("X", 19.5, None))
assert sent_to[-1] == "X" and room["X"].target_temperature == 19.5 and room["R1"].target_temperature == 21.0
co._sync_set = lambda serial, t, m: (12, True, 30)
try:
    asyncio.run(co.async_set_target("R2", 18.0, 1))
except HomeAssistantError:
    pass
assert all(room[k].mode == 0 and room[k].target_temperature == 21.0 for k in ("R1", "R2", "W")), "rolled back for the whole room"
co.cube, co.data, co._sync_set, co.async_update_listeners, co.async_request_refresh, co._ensure_room_free = saved
co.pending_targets.clear()
print("ok: rooms with a wall thermostat are set via the wall thermostat as a whole")

# 2. Setting a target without a cube raises a clean HA error, not AttributeError.
co.cube = None
try:
    co._sync_set("KEQ0000001", 20.0, None)
except HomeAssistantError as exc:
    print("ok: no cube ->", exc)
else:
    raise AssertionError("expected HomeAssistantError")

# 3. hvac_action and device_info survive cube=None.
ent = CubeClimate(co, "KEQ0000001")
assert ent.hvac_action is None
info = ent.device_info
assert info["via_device"] == ("maxcube_evolution", "E1"), info  # no registry id yet -> fallback
print("ok: hvac_action/device_info with cube=None")

# 4. A None return from set_temperature_mode (old maxcube-api without
#    Commander) is not treated as failure; the connection stays open.
co.cube = FakeCube("1.2.3.4", 62910)
co._sync_set("KEQ0000001", 20.0, None)
assert co.cube.connected is True
print("ok: set_temperature_mode None accepted, connection kept")


# 5. Setup registers the Cube device before platforms, with matching identifier.
class Entries:
    async def async_forward_entry_setups(self, entry, platforms):
        assert registry_calls, "Cube device must exist before platforms are set up"


class Services:
    def has_service(self, *a):
        return True


class SetupHass(Hass):
    data = {}
    config_entries = Entries()
    services = Services()

    def async_create_background_task(self, coro, name):
        coro.close()
        return None


async def fake_first_refresh(self):
    self.data = self._sync_update()


integ.CubeCoordinator.async_config_entry_first_refresh = fake_first_refresh
entry2 = types.SimpleNamespace(data={"host": "1.2.3.4", "port": 62910}, options={}, entry_id="E2",
                               async_on_unload=lambda x: None, add_update_listener=lambda f: None)
asyncio.run(integ.async_setup_entry(SetupHass(), entry2))
assert registry_calls[-1]["identifiers"] == {("maxcube_evolution", "KEQ9999999")}, registry_calls
co2 = SetupHass.data["maxcube_evolution"]["E2"]
assert co2.cube_device_id == "KEQ9999999"
assert co2.cube_registry_id == "DEVREG-CUBE"
ent2 = CubeClimate(co2, "KEQ0000001")
assert ent2.device_info["via_device_id"] == "DEVREG-CUBE", ent2.device_info
print("ok: Cube device registered before platforms, id", co2.cube_device_id, "via_device_id used")
# 6. Vacation service: registered on the climate platform, past end refused, future passed on
import datetime as _dt
climate_mod = sys.modules["custom_components.maxcube_evolution.climate"]
co.data = co._sync_update()
asyncio.run(climate_mod.async_setup_entry(types.SimpleNamespace(data={"maxcube_evolution": {"E1": co}}), entry, lambda ents: None))
assert registered_services and registered_services[-1][0] == "set_vacation", registered_services
vac = []
async def fake_vacation(serial, temperature, until):
    vac.append((serial, temperature, until))
co.async_set_vacation = fake_vacation
ent3 = CubeClimate(co, "KEQ0000001")
try:
    asyncio.run(ent3.async_set_vacation(_dt.datetime(2020, 1, 1, 12, 0), 12.0))
except HomeAssistantError:
    pass
else:
    raise AssertionError("past end must be refused")
future = _dt.datetime.now() + _dt.timedelta(days=3)
asyncio.run(ent3.async_set_vacation(future, 14.5))
assert vac == [("KEQ0000001", 14.5, future)], vac
print("ok: vacation service registered, past end refused, future passed on")
print("ALL OK")


# Boost carries the current setpoint like maxcube-api; 0 °C is ignored by thermostats.
import base64 as _b64  # noqa: E402
from custom_components.maxcube_evolution.protocol import encode_boost  # noqa: E402

_packet = _b64.b64decode(encode_boost(0x123456, 3, 18.5)[2:-2])
assert _packet.hex() == "000440000000123456" + "03" + "e5", _packet.hex()
assert _b64.b64decode(encode_boost(0x123456, 3, 21.0)[2:-2])[-1] == 0xC0 | 42
print("ok: boost telegram carries the setpoint")


# Maintenance mode: commands are refused while the MAX! software is relayed,
# polling does not touch the Cube, and the relayed lines update the data.
class ReadAlongCube:
    def __init__(self):
        self.devices = [FakeDevice()]
        self.seen = []
        self.duty_cycle = 7
        self.free_memory_slots = 30

    def parse_l_message(self, arg):
        self.seen.append(("L", arg))

    def parse_h_message(self, arg):
        self.seen.append(("H", arg))

    parse_m_message = parse_c_message = parse_h_message

    def status_of(self, device):
        return None

    def disconnect(self):
        pass


co_m = integ.CubeCoordinator(Hass(), entry)
co_m.cube = ReadAlongCube()
co_m.data = {"KEQ0000001": FakeDevice()}
asyncio.run(co_m.async_begin_relay())
assert co_m.relay_active
try:
    asyncio.run(co_m.async_boost("KEQ0000001"))
    raise AssertionError("boost must be refused during a relayed session")
except HomeAssistantError as exc:
    assert "Wartungsmodus" in str(exc)
assert asyncio.run(co_m._async_update_data()) is co_m.data, "no own poll during a session"
co_m.read_along("L:CwsSlRIYAQ8eAAAA")
co_m.read_along("S:0a,1,1f")
co_m.read_along("garbage")
assert co_m.cube.seen == [("L", "CwsSlRIYAQ8eAAAA")], co_m.cube.seen
assert co_m.command_error is True and co_m.duty_cycle == 10
assert list(co_m.data) == ["KEQ0000001"]
asyncio.run(co_m.async_end_relay())
assert not co_m.relay_active
print("ok: relayed session blocks commands, skips polling and reads along")

from custom_components.maxcube_evolution.switch import MaintenanceSwitch  # noqa: E402
sw = MaintenanceSwitch(co_m)
assert sw.is_on is False and sw.extra_state_attributes == {"port": 62910}
assert sw.unique_id.endswith("_maintenance") if hasattr(sw, "unique_id") else sw._attr_unique_id.endswith("_maintenance")
print("ok: maintenance switch")
print("ALL OK")


# Reboot watchdog: reboots over UDP after the configured time without contact,
# never in a loop, never during a relayed session, and fixes the clock after.
import time as _time  # noqa: E402

reboots = []
integ.reboot = lambda serial: reboots.append(serial)


class WatchHass(Hass):
    def __init__(self):
        self.tasks = []
        self.config_entries = types.SimpleNamespace(async_update_entry=self._update)

    def _update(self, entry, data):
        entry.data = data

    def async_create_task(self, coro):
        self.tasks.append(coro.__qualname__)
        coro.close()


entry_w = types.SimpleNamespace(data={"host": "1.2.3.4", "port": 62910, "cube_serial": "KEQ0000009"},
                                options={}, entry_id="EW")
co_w = integ.CubeCoordinator(WatchHass(), entry_w)


async def failing_poll():
    raise UpdateFailed("weg")

co_w._poll = failing_poll


def poll():
    try:
        asyncio.run(co_w._async_update_data())
    except UpdateFailed:
        pass


co_w.last_success = _time.monotonic() - 31 * 60
poll()
assert reboots == [], "watchdog is off by default"
co_w.async_configure_auto_reboot(enabled=True)
assert co_w.auto_reboot_enabled and co_w.auto_reboot_minutes == 30
poll()
assert reboots == ["KEQ0000009"] and co_w.auto_reboot_count == 1, reboots
poll()
assert reboots == ["KEQ0000009"], "no second reboot within the waiting time"
co_w._last_auto_reboot_mono -= 31 * 60
co_w.relay_active = True
poll()
assert reboots == ["KEQ0000009"], "never while the MAX! software is relayed"
co_w.relay_active = False
co_w.async_configure_auto_reboot(minutes=60)
poll()
assert reboots == ["KEQ0000009"], "a longer time is respected"
co_w.async_configure_auto_reboot(minutes=5)
co_w.last_success = _time.monotonic() - 2 * 60
poll()
assert reboots == ["KEQ0000009"], "reachable recently: no reboot"
print("ok: watchdog reboots once after the set time, not in a loop, not while relayed")

import datetime as _dt  # noqa: E402
co_w.cube = types.SimpleNamespace(cube_time=_dt.datetime(2011, 1, 1), disconnect=lambda: None)
co_w._clock_check_pending = True
co_w._note_success()
assert co_w.hass.tasks == ["CubeCoordinator._auto_set_time"], co_w.hass.tasks
assert not co_w._clock_check_pending
print("ok: wrong clock after an automatic reboot is set")

from custom_components.maxcube_evolution.switch import AutoRebootSwitch  # noqa: E402
sw_a = AutoRebootSwitch(co_w)
assert sw_a.is_on is True and sw_a.extra_state_attributes["automatische_neustarts"] == 1
print("ok: auto reboot switch")
print("ALL OK")


# Core migration is a one-time action once it has taken something over.
from custom_components.maxcube_evolution.migration import MigrationResult  # noqa: E402
mod("homeassistant.components.button", ButtonEntity=object,
    ButtonDeviceClass=types.SimpleNamespace(RESTART="restart"))
from custom_components.maxcube_evolution.button import MigrateCoreButton  # noqa: E402

runs = []


async def fake_migrate(hass, entry_id, known):
    runs.append(entry_id)
    return MigrationResult(migrated=[("climate.a", "climate.b")]) if len(runs) > 1 else MigrationResult()

integ.async_migrate_core_entities = fake_migrate
entry_c = types.SimpleNamespace(data={"host": "1.2.3.4", "port": 62910}, options={}, entry_id="EC")
co_c = integ.CubeCoordinator(WatchHass(), entry_c)
btn = MigrateCoreButton(co_c)
asyncio.run(co_c.async_migrate_core())
assert btn.available and co_c.core_migrated_at is None, "nothing found: button stays usable"
asyncio.run(co_c.async_migrate_core())
assert co_c.core_migrated_at and entry_c.data["core_migrated_count"] == 1
try:
    asyncio.run(co_c.async_migrate_core())
    raise AssertionError("a second takeover must be refused")
except HomeAssistantError as exc:
    assert "bereits" in str(exc)
assert len(runs) == 2
print("ok: core takeover only once")

# After the takeover the same button gives back, but only after unlocking it.
from custom_components.maxcube_evolution.migration import ReturnResult  # noqa: E402
returns = []


async def fake_return(hass, entry_id):
    returns.append(entry_id)
    return ReturnResult(returned=[("climate.a", "climate.a_evolution")])

integ.async_return_entities_to_core = fake_return
btn.hass = co_c.hass
btn.async_write_ha_state = lambda: None
assert btn.available and btn.name == "Entitäten an Core-Integration zurückgeben"
asyncio.run(btn.async_press())
assert returns == [] and btn.name == "Rückgabe bestätigen: erneut drücken", "first press only unlocks"
btn._armed_until -= 61
assert btn.name == "Entitäten an Core-Integration zurückgeben", "unlock expires"
asyncio.run(btn.async_press())
asyncio.run(btn.async_press())
assert returns == ["EC"], returns
assert co_c.core_migrated_at is None and btn.name == "Entitäten aus Core-Integration übernehmen"
print("ok: give back needs unlock + second press, then the button takes over again")
print("ALL OK")


# Cube clock between greetings: last H: time plus the time passed since then.
_t0 = _dt.datetime(2026, 11, 28, 22, 0)
co_w.cube = types.SimpleNamespace(cube_time=_t0, cube_time_received=_time.monotonic() - 300)
assert abs((co_w.cube_time - _t0).total_seconds() - 300) < 5, co_w.cube_time
print("ok: cube clock extrapolated between greetings")
print("ALL OK")


# A discarded command names the command, the device and why (room not reported yet).
integ.send_boost = lambda *a: (5, True, 30)
co_e = integ.CubeCoordinator(Hass(), entry)
co_e.cube = ReadAlongCube()
co_e.cube.room_by_id = lambda rid: types.SimpleNamespace(name="Wohnzimmer")
co_e.data = {"KEQ0000001": FakeDevice()}
try:
    asyncio.run(co_e.async_boost("KEQ0000001"))
    raise AssertionError("discarded boost must raise")
except HomeAssistantError as exc:
    text = str(exc)
assert "„Boost“" in text and "Wohnzimmer Wand" in text and "noch nicht alle Geräte gemeldet" in text, text
assert co_e.last_command["befehl"] == "Boost" and co_e.last_command["ergebnis"] == "Fehler"
assert co_e.last_command["geraet"] == "Wohnzimmer Wand" and co_e.last_command["funkauslastung"] == 5
integ.send_boost = lambda *a: (6, False, 30)
asyncio.run(co_e.async_boost("KEQ0000001"))
assert co_e.last_command["ergebnis"] == "OK" and co_e.command_error is False
print("ok: discarded command explained with device and reason")
print("ALL OK")


# Room lock like the MAX! software: a window contact without data locks the room.
class FakeWindow:
    serial = "KEQ0000077"; rf_address = "0a0a0a"; room_id = 1; type = 4; name = "Fenster"; is_open = False

    def is_thermostat(self):
        return False

    def is_wallthermostat(self):
        return False

    def is_windowshutter(self):
        return True


sent_targets = []
co_l = integ.CubeCoordinator(Hass(), entry)
co_l.cube = ReadAlongCube()
co_l.cube.room_by_id = lambda rid: types.SimpleNamespace(name="Bad")
co_l.cube.set_temperature_mode = lambda *a: sent_targets.append(a) or True
co_l.data = {"KEQ0000001": FakeDevice(), "KEQ0000077": FakeWindow()}
reason = co_l.room_lock_reason("KEQ0000001")
assert reason and "Bad Fenster" in reason, reason
for call in (lambda: co_l.async_set_target("KEQ0000001", 21.0, 1), lambda: co_l.async_boost("KEQ0000001")):
    try:
        asyncio.run(call())
        raise AssertionError("locked room must refuse")
    except HomeAssistantError as exc:
        assert "Raum gesperrt" in str(exc) and "Fenster einmal öffnen" in str(exc), exc
assert sent_targets == [], "nothing sent to the Cube"
# The window reports -> room free again.
from custom_components.maxcube_evolution.protocol import decode_status_flags as _flags  # noqa: E402
co_l.cube.status_of = lambda d: _flags(0x12, 0x10)
assert co_l.room_lock_reason("KEQ0000001") is None
asyncio.run(co_l.async_set_target("KEQ0000001", 21.0, 1))
assert len(sent_targets) == 1, "sent once the window contact has reported"
print("ok: room with silent window contact is locked, nothing sent")

# Devices silent for too long appear with a hint.
import datetime as _dt2  # noqa: E402
co_l.cube.status_of = lambda d: None
co_l.status_since = {
    "KEQ0000001": ("keine_daten", integ.dt_util.now() - _dt2.timedelta(minutes=90)),
    "KEQ0000077": ("keine_daten", integ.dt_util.now() - _dt2.timedelta(hours=3)),
}
silent = co_l.silent_devices()
assert [s[0] for s in silent] == ["Bad Wand"], silent  # window: 3 h is still normal
co_l.status_since["KEQ0000077"] = ("keine_daten", integ.dt_util.now() - _dt2.timedelta(hours=25))
assert len(co_l.silent_devices()) == 2
print("ok: silent thermostat after 1 h, silent window contact after 24 h")
print("ALL OK")


# An open window locks the room too (MAX! software: roomHasOpenWindows).
co_l.cube.status_of = lambda d: _flags(0x12, 0x10)
co_l.data["KEQ0000077"].is_open = True
reason = co_l.room_lock_reason("KEQ0000001")
assert reason and reason.startswith("Fenster offen: Bad Fenster"), reason
try:
    asyncio.run(co_l.async_boost("KEQ0000001"))
    raise AssertionError("open window must lock the room")
except HomeAssistantError as exc:
    assert "Fenster offen" in str(exc)
co_l.data["KEQ0000077"].is_open = False
assert co_l.room_lock_reason("KEQ0000001") is None
print("ok: open window locks the room until it is closed")
print("ALL OK")


# A room locked by a silent window contact for over 3 hours asks for a button press.
notes = []
_orig_create = integ.persistent_notification.async_create
integ.persistent_notification.async_create = lambda hass, message, **kw: notes.append((message, kw))
co_l.data["KEQ0000077"].is_open = False
co_l.cube.status_of = lambda d: None
co_l.status_since = {"KEQ0000077": ("keine_daten", integ.dt_util.now() - _dt2.timedelta(hours=1))}
try:
    asyncio.run(co_l.async_boost("KEQ0000001"))
except HomeAssistantError:
    pass
assert notes == [], "no notification within the first 3 hours"
co_l.status_since["KEQ0000077"] = ("keine_daten", integ.dt_util.now() - _dt2.timedelta(hours=4))
try:
    asyncio.run(co_l.async_set_target("KEQ0000001", 21.0, 1))
except HomeAssistantError as exc:
    assert "Fenster einmal öffnen und wieder schließen" in str(exc) and "Batterien prüfen" in str(exc), exc
assert len(notes) == 1 and "Bad Fenster (seit 4 h ohne Meldung)" in notes[0][0], notes
assert "Fenster einmal öffnen und wieder schließen" in notes[0][0] and "Batterien prüfen" in notes[0][0]
assert "![Fensterkontakt](/maxcube_evolution/fensterkontakt.svg)" in notes[0][0]
assert "Taste" not in notes[0][0], "no button advice (not in the eQ-3 manual)"
assert notes[0][1]["notification_id"].endswith("_1"), notes[0][1]
integ.persistent_notification.async_create = _orig_create
print("ok: notification after 3 h of room lock: picture, open/close window, check batteries")
print("ALL OK")


# The window contact picture is served once from the integration folder.
_paths = []
_static_hass = types.SimpleNamespace(data={}, http=types.SimpleNamespace(
    register_static_path=lambda url, path, cache: _paths.append((url, path))))
asyncio.run(integ._async_register_static(_static_hass))
asyncio.run(integ._async_register_static(_static_hass))
assert len(_paths) == 1 and _paths[0][0] == "/maxcube_evolution", _paths
assert os.path.isfile(os.path.join(_paths[0][1], "fensterkontakt.svg"))
print("ok: window contact picture served once")
print("ALL OK")
