"""MAX! window, battery and radio diagnostic status."""
from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorDeviceClass
from homeassistant.const import EntityCategory
from .const import DOMAIN
from .entity import CubeEntity


async def async_setup_entry(hass, entry, async_add_entities):
    co = hass.data[DOMAIN][entry.entry_id]
    entities = []
    for serial, dev in co.data.items():
        entities.append(CubeBattery(co, serial))
        if dev.is_windowshutter():
            entities.append(CubeWindow(co, serial))
        entities.append(CubeLink(co, serial))
        entities.append(CubeErrorFlag(co, serial))
        if dev.is_thermostat() or dev.is_wallthermostat():
            entities.append(CubePanelLock(co, serial))
    async_add_entities(entities)


class CubeBattery(CubeEntity, BinarySensorEntity):
    _attr_name = "Battery low"
    _attr_device_class = BinarySensorDeviceClass.BATTERY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, co, serial):
        super().__init__(co, serial)
        self._attr_unique_id = f"{serial}_battery"

    @property
    def is_on(self):
        return self.device.battery == 1


class CubeWindow(CubeEntity, BinarySensorEntity):
    _attr_name = None
    _attr_device_class = BinarySensorDeviceClass.WINDOW

    def __init__(self, co, serial):
        super().__init__(co, serial)
        self._attr_unique_id = serial

    @property
    def is_on(self):
        return self.device.is_open


class _StatusEntity(CubeEntity, BinarySensorEntity):
    """Based on the status bits the Cube reports for the device (L: response)."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def status(self):
        return self.coordinator.device_status(self.serial)

    @property
    def available(self):
        return super().available and self.status is not None


class CubeLink(_StatusEntity):
    """On = the Cube has a working radio link to the device."""

    _attr_name = "Funkverbindung"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, co, serial):
        super().__init__(co, serial)
        self._attr_unique_id = f"{serial}_link"

    @property
    def is_on(self):
        return not self.status.link_error

    @property
    def extra_state_attributes(self):
        status = self.status
        return status.as_dict() if status is not None else None


class CubeErrorFlag(_StatusEntity):
    """On = the Cube reports its general error bit for the device."""

    _attr_name = "Fehler gemeldet"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, co, serial):
        super().__init__(co, serial)
        self._attr_unique_id = f"{serial}_error_flag"

    @property
    def is_on(self):
        return self.status.error


class CubePanelLock(_StatusEntity):
    """On = the buttons on the device are locked."""

    _attr_name = "Bediensperre"

    def __init__(self, co, serial):
        super().__init__(co, serial)
        self._attr_unique_id = f"{serial}_panel_locked"

    @property
    def is_on(self):
        return self.status.panel_locked

    @property
    def icon(self):
        status = self.status
        return "mdi:lock" if status is not None and status.panel_locked else "mdi:lock-open-variant"
