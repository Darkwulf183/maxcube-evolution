"""On-demand thermostat configuration reads and Cube maintenance actions."""
import time

from homeassistant.components import persistent_notification
from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import EntityCategory
from .const import DOMAIN, RETURN_CONFIRM_SECONDS
from .entity import CubeEntity, CubeHubEntity

async def async_setup_entry(hass, entry, async_add_entities):
    co = hass.data[DOMAIN][entry.entry_id]
    entities = [MigrateCoreButton(co), ResetErrorButton(co), SetTimeButton(co), RebootButton(co)]
    for serial, dev in co.data.items():
        if getattr(dev, "rf_address", None) is None:
            continue
        if dev.is_thermostat() or dev.is_wallthermostat():
            entities += [LoadConfigButton(co, serial), ResendConfigButton(co, serial), WakeUpButton(co, serial)]
        if dev.is_wallthermostat():
            entities += [DisplayButton(co, serial, True), DisplayButton(co, serial, False)]
    async_add_entities(entities)

class LoadConfigButton(CubeEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_name = "Konfiguration laden"
    _attr_icon = "mdi:download"

    def __init__(self, coordinator, serial):
        super().__init__(coordinator, serial)
        self._attr_unique_id = f"{serial}_load_config"

    async def async_press(self):
        await self.coordinator.async_load_parameters(self.serial)


class ResendConfigButton(CubeEntity, ButtonEntity):
    """Send the configuration stored in the Cube to the thermostat again.

    Two radio commands for radiator thermostats, one for wall thermostats.
    Meant for a thermostat that is out of sync with the Cube.
    """

    _attr_entity_category = EntityCategory.CONFIG
    _attr_name = "Konfiguration erneut senden"
    _attr_icon = "mdi:sync"

    def __init__(self, coordinator, serial):
        super().__init__(coordinator, serial)
        self._attr_unique_id = f"{serial}_resend_config"

    async def async_press(self):
        await self.coordinator.async_resend_config(self.serial)


class WakeUpButton(CubeEntity, ButtonEntity):
    """Ask the Cube to wake the device up (one radio burst)."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_name = "Aufwecken"
    _attr_icon = "mdi:access-point"

    def __init__(self, coordinator, serial):
        super().__init__(coordinator, serial)
        self._attr_unique_id = f"{serial}_wakeup"

    async def async_press(self):
        await self.coordinator.async_wakeup(self.serial)


class DisplayButton(CubeEntity, ButtonEntity):
    """Wall thermostat display: show actual or set temperature (one radio command).

    The Cube does not report the current display setting, so this is a pair of
    buttons instead of a switch.
    """

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, serial, show_actual):
        super().__init__(coordinator, serial)
        self.show_actual = show_actual
        key = "actual" if show_actual else "setpoint"
        self._attr_unique_id = f"{serial}_display_{key}"
        self._attr_name = "Anzeige: Isttemperatur" if show_actual else "Anzeige: Solltemperatur"
        self._attr_icon = "mdi:thermometer" if show_actual else "mdi:thermometer-check"

    async def async_press(self):
        await self.coordinator.async_set_display(self.serial, self.show_actual)


class ResetErrorButton(CubeHubEntity, ButtonEntity):
    """Reset the Cube's error state (r:, no radio command)."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_name = "Fehler zurücksetzen"
    _attr_icon = "mdi:alert-remove-outline"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.cube_device_id}_reset_error"

    async def async_press(self):
        await self.coordinator.async_reset_error()


class SetTimeButton(CubeHubEntity, ButtonEntity):
    """Set the Cube's clock to Home Assistant's local time (v:, as MAX! Home
    Automation does). Needed after a power cut, when the Cube restarts in 2011."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_name = "Uhrzeit setzen"
    _attr_icon = "mdi:clock-edit-outline"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.cube_device_id}_set_time"

    @property
    def available(self):
        return self.coordinator.cube is not None

    async def async_press(self):
        await self.coordinator.async_set_time()


class RebootButton(CubeHubEntity, ButtonEntity):
    """Restart the Cube over UDP (same as the action maxcube_evolution.reboot).

    Not a factory reset: rooms, devices and their settings stay. Afterwards the
    Cube clock is usually wrong (press "Uhrzeit setzen") and devices show
    "Keine Daten" until they report again.
    """

    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_name = "Neustart"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.cube_device_id}_reboot"

    @property
    def available(self):
        # The UDP reboot needs the Cube's serial number, not a TCP connection.
        return bool(self.coordinator.entry.data.get("cube_serial")
                    or getattr(self.coordinator.cube, "serial", None))

    async def async_press(self):
        await self.coordinator.async_reboot()


class MigrateCoreButton(CubeHubEntity, ButtonEntity):
    """Take over entity IDs of the legacy core integration "maxcube", or give
    them back.

    Before a takeover the button takes the orphaned core entities over (once).
    After a takeover it becomes "give back": the first press only unlocks it
    (name changes, a notification explains what will happen), a second press
    within RETURN_CONFIRM_SECONDS hands the entity IDs back to the core
    integration. Only edits the entity registry; nothing is sent to the Cube.
    """

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.cube_device_id}_migrate_core"
        self._armed_until = None

    @property
    def _armed(self):
        return self._armed_until is not None and time.monotonic() < self._armed_until

    @property
    def name(self):
        if not self.coordinator.core_migrated_at:
            return "Entitäten aus Core-Integration übernehmen"
        if self._armed:
            return "Rückgabe bestätigen: erneut drücken"
        return "Entitäten an Core-Integration zurückgeben"

    @property
    def icon(self):
        if not self.coordinator.core_migrated_at:
            return "mdi:database-import"
        return "mdi:alert-circle" if self._armed else "mdi:database-export"

    @property
    def available(self):
        # Registry-only action: usable even while the Cube is unreachable.
        return True

    @property
    def extra_state_attributes(self):
        co = self.coordinator
        return {
            "uebernommen_am": co.core_migrated_at,
            "uebernommene_entitaeten": co.entry.data.get("core_migrated_count"),
            "naechster_druck": (
                "übernehmen" if not co.core_migrated_at
                else "zurückgeben (bestätigt)" if self._armed else "Rückgabe freischalten"
            ),
        }

    async def async_press(self):
        co = self.coordinator
        if not co.core_migrated_at:
            await co.async_migrate_core()
            return
        if not self._armed:
            self._armed_until = time.monotonic() + RETURN_CONFIRM_SECONDS
            persistent_notification.async_create(
                self.hass,
                "Die Taste ist für die **Rückgabe an die Core-Integration** freigeschaltet. "
                f"Innerhalb von {RETURN_CONFIRM_SECONDS} Sekunden **erneut drücken**, um sie auszuführen.\n\n"
                "Dabei werden die Entitäten von MAX! Cube Evolution in `…_evolution` umbenannt und "
                "die bisherigen Entitäts-IDs für die Core-Integration `maxcube` reserviert. Danach "
                "MAX! Cube Evolution löschen, `maxcube:` in die configuration.yaml eintragen und neu "
                "starten.",
                title="MAX! Cube Evolution – Rückgabe freigeschaltet",
                notification_id=f"{DOMAIN}_return_{co.entry.entry_id}",
            )
            self.async_write_ha_state()
            return
        self._armed_until = None
        await co.async_return_to_core()
        self.async_write_ha_state()
