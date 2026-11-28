"""The climate entity provides native_* temperatures on Home Assistant versions
that have them (2026.11+) and the old names on older versions."""
import enum
import pathlib
import subprocess
import sys
import types

_HERE = pathlib.Path(__file__).resolve().parent
PKG = str(_HERE.parent)

if len(sys.argv) == 1:
    # Run both variants in fresh interpreters (stubs differ per variant).
    for variant in ("new", "old"):
        out = subprocess.run([sys.executable, "-I", __file__, variant], capture_output=True, text=True)
        print(out.stdout.strip() or out.stderr.strip())
        if out.returncode:
            sys.exit(1)
    print("ALL OK")
    sys.exit(0)

NEW = sys.argv[1] == "new"


def mod(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


class ClimateEntity:
    if NEW:
        native_current_temperature = property(lambda self: "BASE")
        native_target_temperature = property(lambda self: "BASE")
        native_temperature_unit = property(lambda self: self._attr_native_temperature_unit)
    else:
        current_temperature = property(lambda self: "BASE")
        target_temperature = property(lambda self: "BASE")
        temperature_unit = property(lambda self: self._attr_temperature_unit)


class CoordinatorEntity:
    def __init__(self, coordinator):
        self.coordinator = coordinator


class _Enum(str, enum.Enum):
    pass


mod("homeassistant")
mod("homeassistant.components")
mod("homeassistant.components.climate", ClimateEntity=ClimateEntity,
    ClimateEntityFeature=enum.IntFlag("F", {"TARGET_TEMPERATURE": 1, "PRESET_MODE": 16, "TURN_OFF": 128, "TURN_ON": 256}),
    HVACMode=_Enum("HVACMode", {"OFF": "off", "AUTO": "auto", "HEAT": "heat"}),
    HVACAction=_Enum("HVACAction", {"OFF": "off", "HEATING": "heating", "IDLE": "idle"}),
    PRESET_NONE="none", PRESET_BOOST="boost", PRESET_COMFORT="comfort", PRESET_ECO="eco", PRESET_AWAY="away")
mod("homeassistant.const", ATTR_TEMPERATURE="temperature", UnitOfTemperature=types.SimpleNamespace(CELSIUS="°C"))
mod("homeassistant.exceptions", HomeAssistantError=Exception)
mod("homeassistant.helpers")
mod("homeassistant.helpers.config_validation", datetime=lambda v: v)
mod("homeassistant.helpers.entity_platform", async_get_current_platform=lambda: None)
mod("homeassistant.helpers.device_registry", DeviceInfo=dict,
    DeviceRegistry=type("DR", (), {"async_get_or_create": lambda self, *, config_entry_id: None}))
mod("homeassistant.helpers.update_coordinator", CoordinatorEntity=CoordinatorEntity)
mod("homeassistant.util")
mod("homeassistant.util.dt", now=None)
mod("voluptuous", Required=lambda k, **kw: k, All=lambda *a: a, Coerce=lambda t: t, Range=lambda **k: k)
mod("maxcube")
mod("maxcube.device", MAX_DEVICE_MODE_AUTOMATIC=0, MAX_DEVICE_MODE_MANUAL=1,
    MAX_DEVICE_MODE_VACATION=2, MAX_DEVICE_MODE_BOOST=3)
mod("custom_components").__path__ = [PKG + "/custom_components"]
mod("custom_components.maxcube_evolution").__path__ = [PKG + "/custom_components/maxcube_evolution"]

import importlib  # noqa: E402

climate = importlib.import_module("custom_components.maxcube_evolution.climate")
dev = types.SimpleNamespace(actual_temperature=20.6, target_temperature=19.5, min_temperature=4.5, max_temperature=30.5)
co = types.SimpleNamespace(data={"S": dev})
ent = climate.CubeClimate(co, "S")
if NEW:
    assert ent.native_current_temperature == 20.6 and ent.native_target_temperature == 19.5
    assert "current_temperature" not in vars(climate.CubeClimate), "must not override the deprecated name"
    assert ent.native_temperature_unit == "°C"
    print("ok: new Home Assistant -> native_* provided, deprecated names untouched")
else:
    assert ent.current_temperature == 20.6 and ent.target_temperature == 19.5
    assert ent.temperature_unit == "°C"
    print("ok: older Home Assistant -> current_/target_temperature provided")
