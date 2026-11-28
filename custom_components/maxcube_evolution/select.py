"""Boost duration of MAX! radiator thermostats as a choice (the device only
accepts 0-30 minutes in steps of 5, or 60 minutes)."""
from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from .const import DOMAIN
from .entity import CubeEntity

BOOST_DURATIONS = (0, 5, 10, 15, 20, 25, 30, 60)
OPTIONS = [f"{minutes} min" for minutes in BOOST_DURATIONS]


async def async_setup_entry(hass, entry, async_add_entities):
    co = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        BoostDurationSelect(co, serial) for serial, dev in co.data.items() if dev.is_thermostat()
    ])


class BoostDurationSelect(CubeEntity, SelectEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_name = "Boost-Dauer"
    _attr_icon = "mdi:timer-outline"
    _attr_options = OPTIONS

    def __init__(self, coordinator, serial):
        super().__init__(coordinator, serial)
        self._attr_unique_id = f"{serial}_config_boost_duration"

    @property
    def available(self):
        return super().available and self.serial in self.coordinator.parameter_cache

    @property
    def current_option(self):
        config = self.coordinator.parameter_cache.get(self.serial)
        if config is None or config.boost_duration not in BOOST_DURATIONS:
            return None
        return f"{config.boost_duration} min"

    async def async_select_option(self, option):
        minutes = int(option.split()[0])
        await self.coordinator.async_write_parameter(self.serial, "boost_duration", minutes, "valve")
