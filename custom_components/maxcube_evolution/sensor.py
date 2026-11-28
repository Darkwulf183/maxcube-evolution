"""Valve opening and Cube diagnostic sensors."""
from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, EntityCategory
from .const import DOMAIN
from .entity import CubeEntity, CubeHubEntity

async def async_setup_entry(hass,entry,async_add_entities):
    co=hass.data[DOMAIN][entry.entry_id]
    async_add_entities([CubeValve(co,serial) for serial,d in co.data.items() if d.is_thermostat()] + [
        CubeDiagnostic(co, "duty_cycle", "Funkauslastung", "%", "mdi:radio-tower"),
        CubeDiagnostic(co, "free_memory_slots", "Freie Speicherplätze", None, "mdi:memory"),
        CubeDiagnostic(co, "command_error", "Befehlsfehler", None, "mdi:alert-circle-outline"),
        CubeRadioProblems(co),
    ])

class CubeValve(CubeEntity,SensorEntity):
    _attr_name='Ventilöffnung'
    _attr_native_unit_of_measurement=PERCENTAGE
    _attr_icon='mdi:valve'
    def __init__(self,co,serial):
        super().__init__(co,serial)
        self._attr_unique_id=f'{serial}_valve'
    @property
    def native_value(self):
        return self.device.valve_position if self.device else None


class CubeDiagnostic(CubeHubEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    def __init__(self, coordinator, key, name, unit, icon):
        super().__init__(coordinator)
        self.key = key
        self._attr_name = name
        self._attr_icon = icon
        self._attr_native_unit_of_measurement = unit
        self._attr_unique_id = f"{coordinator.entry.data.get('cube_serial') or coordinator.entry.entry_id}_{key}"
        if key != "command_error":
            self._attr_state_class = SensorStateClass.MEASUREMENT
    @property
    def native_value(self):
        value = getattr(self.coordinator, self.key)
        if self.key == "command_error" and value is not None:
            return "Fehler" if value else "OK"
        return value


class CubeRadioProblems(CubeHubEntity, SensorEntity):
    """Number of devices the Cube reports with a radio problem.

    A device counts when the Cube reports a link error for it, or when the device
    does not know its gateway any more (it lost its pairing with the Cube).
    The affected devices are listed in the attributes.
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_name = "Geräte mit Funkproblem"
    _attr_icon = "mdi:access-point-network-off"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.data.get('cube_serial') or coordinator.entry.entry_id}_radio_problems"

    def _problems(self):
        link, gateway, unknown = [], [], []
        for serial in sorted(self.coordinator.data or {}):
            status = self.coordinator.device_status(serial)
            label = self.coordinator.device_label(serial)
            if status is None:
                unknown.append(label)
                continue
            if status.link_error:
                link.append(label)
            if not status.gateway_known:
                gateway.append(label)
        return link, gateway, unknown

    @property
    def native_value(self):
        link, gateway, _ = self._problems()
        return len(set(link) | set(gateway))

    @property
    def extra_state_attributes(self):
        link, gateway, unknown = self._problems()
        return {
            "funkverbindung_gestoert": link,
            "cube_nicht_bekannt": gateway,
            "ohne_statusdaten": unknown,
        }
