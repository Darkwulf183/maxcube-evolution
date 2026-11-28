"""Writable MAX! radiator and wall thermostat parameters."""
from dataclasses import replace
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory
from .const import AUTO_REBOOT_MAX_MINUTES, AUTO_REBOOT_MIN_MINUTES, DOMAIN
from homeassistant.helpers import entity_registry as er
from .entity import CubeEntity, CubeHubEntity

# key, label, min, max, step, unit, command family
PARAMS = (
    ('max_valve_position','Maximale Ventilöffnung',0,100,1,'%', 'valve'),
    ('valve_offset','Ventil-Offset',0,100,1,'%', 'valve'),
    ('boost_valve_position','Boost-Ventilöffnung',0,100,5,'%', 'valve'),
    ('comfort_temperature','Komforttemperatur',5,30,0.5,'°C', 'temperature'),
    ('eco_temperature','Eco-Temperatur',5,30,0.5,'°C', 'temperature'),
    ('max_temperature','Maximale Solltemperatur',5,30.5,0.5,'°C', 'temperature'),
    ('min_temperature','Minimale Solltemperatur',4.5,30,0.5,'°C', 'temperature'),
    ('temperature_offset','Temperatur-Offset',-3.5,3.5,0.5,'°C', 'temperature'),
    ('window_open_temperature','Fenster-offen-Temperatur',4.5,30.5,0.5,'°C', 'temperature'),
    ('window_open_duration','Fenster-offen-Dauer',0,255,5,'min', 'temperature'),
)

# Wall thermostats only have the temperature settings (no window-open duration).
WALL_KEYS = {
    'comfort_temperature', 'eco_temperature', 'max_temperature', 'min_temperature',
    'temperature_offset', 'window_open_temperature',
}

async def async_setup_entry(hass,entry,async_add_entities):
    co=hass.data[DOMAIN][entry.entry_id]
    entities=[AutoRebootMinutes(co)]
    for serial,dev in co.data.items():
        if dev.is_thermostat():
            entities += [CubeNumber(co,serial,*param) for param in PARAMS]
        elif dev.is_wallthermostat():
            entities += [CubeNumber(co,serial,*param) for param in PARAMS if param[0] in WALL_KEYS]
    async_add_entities(entities)
    # Up to 0.5.0 the boost duration was a number entity; it is a select now.
    registry = er.async_get(hass)
    if registry is not None:
        for serial in co.data:
            old = registry.async_get_entity_id('number', DOMAIN, f'{serial}_config_boost_duration')
            if old:
                registry.async_remove(old)

class CubeNumber(CubeEntity, NumberEntity):
    _attr_entity_category=EntityCategory.CONFIG
    _attr_mode=NumberMode.BOX
    def __init__(self,co,serial,key,label,minimum,maximum,step,unit,family):
        super().__init__(co,serial)
        self.key=key
        self.family=family
        self._attr_name=label
        self._attr_unique_id=f'{serial}_config_{key}'
        self._attr_native_min_value=minimum
        self._attr_native_max_value=maximum
        self._attr_native_step=step
        self._attr_native_unit_of_measurement=unit
    @property
    def available(self):
        return super().available and self.serial in self.coordinator.parameter_cache
    @property
    def native_value(self):
        config=self.coordinator.parameter_cache.get(self.serial)
        return getattr(config,self.key) if config else None
    async def async_set_native_value(self,value):
        await self.coordinator.async_write_parameter(self.serial,self.key,value,self.family)



class AutoRebootMinutes(CubeHubEntity, NumberEntity):
    """How long the Cube may be unreachable before the watchdog reboots it."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_name = "Neustart nach"
    _attr_icon = "mdi:timer-refresh-outline"
    _attr_native_min_value = AUTO_REBOOT_MIN_MINUTES
    _attr_native_max_value = AUTO_REBOOT_MAX_MINUTES
    _attr_native_step = 5
    _attr_native_unit_of_measurement = "min"
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.cube_device_id}_auto_reboot_minutes"

    @property
    def available(self):
        return True

    @property
    def native_value(self):
        return self.coordinator.auto_reboot_minutes

    async def async_set_native_value(self, value):
        self.coordinator.async_configure_auto_reboot(minutes=int(value))
