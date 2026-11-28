"""Maintenance mode switch: Home Assistant relays the MAX! software to the Cube."""
from datetime import datetime, timezone

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory

from .const import DOMAIN
from .entity import CubeHubEntity
from .maintenance import TCP_PORT


async def async_setup_entry(hass, entry, async_add_entities):
    co = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([MaintenanceSwitch(co)])


class MaintenanceSwitch(CubeHubEntity, SwitchEntity):
    """While on, the MAX! software can use the Cube alongside Home Assistant.

    The software finds a second Cube whose serial number starts with "HA" at
    Home Assistant's address; that is the one to select. Off after a restart.
    """

    _attr_entity_category = EntityCategory.CONFIG
    _attr_name = "Wartungsmodus"
    _attr_icon = "mdi:transit-connection-variant"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.cube_device_id}_maintenance"

    @property
    def available(self):
        return True

    @property
    def is_on(self):
        return self.coordinator.maintenance_on

    @property
    def extra_state_attributes(self):
        relay = self.coordinator.relay
        if relay is None:
            return {"port": TCP_PORT}
        return {
            "port": TCP_PORT,
            "kennung_in_der_software": relay.marked,
            "software_verbunden": relay.client is not None,
            "software_adresse": relay.client,
            "verbunden_seit": (
                datetime.fromtimestamp(relay.client_since, timezone.utc).isoformat()
                if relay.client_since else None
            ),
            "suchanfragen_beantwortet": relay.searches,
            "probleme": list(relay.problems),
        }

    async def async_turn_on(self, **kwargs):
        await self.coordinator.async_set_maintenance(True)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.async_set_maintenance(False)
