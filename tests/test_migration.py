"""Migration of orphaned core "maxcube" entities, against a fake entity registry
that enforces the same rules as Home Assistant for entity-ID changes."""
import asyncio
import dataclasses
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


class HomeAssistantError(Exception):
    pass


@dataclasses.dataclass(frozen=True)
class RegistryEntry:
    entity_id: str
    unique_id: str
    platform: str
    config_entry_id: str | None = None
    name: str | None = None
    icon: str | None = None
    area_id: str | None = None
    aliases: frozenset = frozenset()
    labels: frozenset = frozenset()
    hidden_by: str | None = None

    @property
    def domain(self):
        return self.entity_id.split(".")[0]


class FakeStates:
    def __init__(self):
        self.states = {}

    def get(self, entity_id):
        return self.states.get(entity_id)

    def async_remove(self, entity_id):
        self.states.pop(entity_id, None)


class FakeEntityRegistry:
    def __init__(self, hass):
        self.hass = hass
        self.entities = {}

    def add(self, entry):
        self.entities[entry.entity_id] = entry

    def async_get_entity_id(self, domain, platform, unique_id):
        for e in self.entities.values():
            if (e.domain, e.platform, e.unique_id) == (domain, platform, unique_id):
                return e.entity_id
        return None

    def async_remove(self, entity_id):
        self.entities.pop(entity_id, None)

    def async_get_or_create(self, domain, platform, unique_id, *, suggested_object_id=None, **kw):
        existing = self.async_get_entity_id(domain, platform, unique_id)
        if existing:
            return self.entities[existing]
        entity_id = f"{domain}.{suggested_object_id}"
        n = 2
        while entity_id in self.entities or self.hass.states.get(entity_id) is not None:
            entity_id = f"{domain}.{suggested_object_id}_{n}"
            n += 1
        entry = RegistryEntry(entity_id, unique_id, platform)
        self.entities[entity_id] = entry
        return entry

    def async_update_entity(self, entity_id, *, new_entity_id=None, name=None, icon=None,
                            area_id=None, aliases=None, labels=None, hidden_by=None):
        old = self.entities[entity_id]
        changes = {k: v for k, v in dict(name=name, icon=icon, area_id=area_id, aliases=aliases,
                                          labels=labels, hidden_by=hidden_by).items() if v is not None}
        if new_entity_id and new_entity_id != entity_id:
            # Same checks as homeassistant.helpers.entity_registry
            if new_entity_id in self.entities or self.hass.states.get(new_entity_id) is not None:
                raise ValueError("Entity with this ID is already registered")
            changes["entity_id"] = new_entity_id
            del self.entities[entity_id]
        new = dataclasses.replace(old, **changes)
        self.entities[new.entity_id] = new
        return new


hass = types.SimpleNamespace(states=FakeStates(), config=types.SimpleNamespace(components=set()))
REG = FakeEntityRegistry(hass)
LOADED = {}

mod("homeassistant")
mod("homeassistant.core", HomeAssistant=object)
mod("homeassistant.exceptions", HomeAssistantError=HomeAssistantError)
mod("homeassistant.helpers")
mod("homeassistant.helpers.entity_registry", async_get=lambda h: REG,
    RegistryEntry=RegistryEntry, EntityRegistry=FakeEntityRegistry)
mod("homeassistant.helpers.entity", entity_sources=lambda h: LOADED)
mod("custom_components").__path__ = [PKG + "/custom_components"]
mod("custom_components.maxcube_evolution").__path__ = [PKG + "/custom_components/maxcube_evolution"]

import importlib  # noqa: E402

mig = importlib.import_module("custom_components.maxcube_evolution.migration")
D = "maxcube_evolution"

# Core leftovers (orphaned, with restored placeholder states)
REG.add(RegistryEntry("climate.bad_thermostat", "KEQ0000001", "maxcube", name="Bad", area_id="bad",
                      aliases=frozenset({"Badheizung"})))
REG.add(RegistryEntry("binary_sensor.bad_thermostat_battery", "KEQ0000001_battery", "maxcube"))
REG.add(RegistryEntry("binary_sensor.bad_fenster", "KEQ0000002", "maxcube"))
REG.add(RegistryEntry("binary_sensor.bad_fenster_battery", "KEQ0000002_battery", "maxcube"))
REG.add(RegistryEntry("climate.fremder_cube", "KEQ7777777", "maxcube"))  # other cube
for eid in list(REG.entities):
    hass.states.states[eid] = {"restored": True}

# Our entities, created with suffixes because the core IDs were blocked
ours = {
    "climate.bad_thermostat_2": "KEQ0000001",
    "binary_sensor.bad_thermostat_battery_2": "KEQ0000001_battery",
    "binary_sensor.bad_fenster_2": "KEQ0000002",
    "binary_sensor.bad_fenster_battery_2": "KEQ0000002_battery",
}
for eid, uid in ours.items():
    REG.add(RegistryEntry(eid, uid, D, config_entry_id="E1"))
    hass.states.states[eid] = {"state": "on"}
    LOADED[eid] = {}

known = {"KEQ0000001", "KEQ0000002"}

# 1. Refused while the core integration is still loaded
hass.config.components.add("maxcube")
try:
    asyncio.run(mig.async_migrate_core_entities(hass, "E1", known))
except HomeAssistantError as exc:
    print("ok: refused while core loaded ->", str(exc)[:60], "...")
else:
    raise AssertionError("expected refusal")
hass.config.components.discard("maxcube")

# 2. Migration
res = asyncio.run(mig.async_migrate_core_entities(hass, "E1", known))
print(mig.format_result(res))
assert len(res.migrated) == 4, res
assert res.skipped == [("climate.fremder_cube", "Gerät gehört nicht zu diesem Cube")], res.skipped
for old_id, uid in [("climate.bad_thermostat", "KEQ0000001"),
                    ("binary_sensor.bad_thermostat_battery", "KEQ0000001_battery"),
                    ("binary_sensor.bad_fenster", "KEQ0000002"),
                    ("binary_sensor.bad_fenster_battery", "KEQ0000002_battery")]:
    e = REG.entities[old_id]
    assert e.platform == D and e.unique_id == uid and e.config_entry_id == "E1", e
c = REG.entities["climate.bad_thermostat"]
assert c.name == "Bad" and c.area_id == "bad" and c.aliases == frozenset({"Badheizung"}), c
assert not any(e.endswith("_2") for e in REG.entities), REG.entities.keys()
assert REG.entities["climate.fremder_cube"].platform == "maxcube"
print("ok: entity IDs taken over, customisations kept, foreign cube untouched")

# 3. Second press is a no-op apart from the foreign cube
res2 = asyncio.run(mig.async_migrate_core_entities(hass, "E1", known))
assert not res2.migrated and len(res2.skipped) == 1
print("ok: repeated press harmless")

# 4. Nothing found
REG.async_remove("climate.fremder_cube")
res3 = asyncio.run(mig.async_migrate_core_entities(hass, "E1", known))
assert mig.format_result(res3).startswith("Es wurden keine")
print("ok: nothing-found message")
# 5. Give the entities back to the core integration
REG.add(RegistryEntry("binary_sensor.bad_thermostat_link", "KEQ0000001_link", D, config_entry_id="E1"))
hass.config.components.add("maxcube")
try:
    asyncio.run(mig.async_return_entities_to_core(hass, "E1"))
    raise AssertionError("refused while core is loaded")
except HomeAssistantError:
    pass
hass.config.components.discard("maxcube")
# Our entities are loaded and still have states under the old IDs right after the rename.
for eid in ("climate.bad_thermostat", "binary_sensor.bad_thermostat_battery",
            "binary_sensor.bad_fenster", "binary_sensor.bad_fenster_battery"):
    hass.states.states[eid] = {"state": "on"}
back = asyncio.run(mig.async_return_entities_to_core(hass, "E1"))
print(mig.format_return_result(back))
assert len(back.returned) == 4 and not back.skipped, back
core = REG.entities["climate.bad_thermostat"]
assert core.platform == "maxcube" and core.unique_id == "KEQ0000001", core
assert core.name == "Bad" and core.area_id == "bad" and core.aliases == frozenset({"Badheizung"}), core
assert REG.entities["climate.bad_thermostat_evolution"].platform == D
assert REG.entities["binary_sensor.bad_thermostat_link"].platform == D, "own extra sensors untouched"
print("ok: entity IDs handed back to the core integration with customisations")
print("ALL OK")
