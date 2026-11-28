"""Maintenance mode switch: Home Assistant relays the MAX! software to the Cube."""
from datetime import datetime, timezone

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory

from .const import DOMAIN
from .entity import CubeHubEntity
from .maintenance import TCP_PORT


async def async_setup_entry(hass, entry, async_add_entities):
    co = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([MaintenanceSwitch(co), AutoRebootSwitch(co)])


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


class AutoRebootSwitch(CubeHubEntity, SwitchEntity):
    """Reboot the Cube over UDP when it has been unreachable for a while.

    The time is set with the number "Neustart nach". After a reboot the
    watchdog waits at least that long again, so the Cube is never rebooted in a
    loop. Never while the MAX! software is relayed in maintenance mode.
    """

    _attr_entity_category = EntityCategory.CONFIG
    _attr_name = "Automatischer Neustart"
    _attr_icon = "mdi:restart-alert"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.cube_device_id}_auto_reboot"

    @property
    def available(self):
        return True

    @property
    def is_on(self):
        return self.coordinator.auto_reboot_enabled

    @property
    def extra_state_attributes(self):
        co = self.coordinator
        return {
            "neustart_nach_minuten": co.auto_reboot_minutes,
            "nicht_erreichbar_seit_minuten": co.unreachable_minutes,
            "letzter_automatischer_neustart": co.last_auto_reboot.isoformat() if co.last_auto_reboot else None,
            "automatische_neustarts": co.auto_reboot_count,
        }

    async def async_turn_on(self, **kwargs):
        self.coordinator.async_configure_auto_reboot(enabled=True)

    async def async_turn_off(self, **kwargs):
        self.coordinator.async_configure_auto_reboot(enabled=False)
