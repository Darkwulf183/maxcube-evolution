"""Valve opening and Cube diagnostic sensors."""
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.util import dt as dt_util
from .const import DOMAIN, CLOCK_TOLERANCE_MINUTES
from .entity import CubeEntity, CubeHubEntity
from .protocol import (
    PROBLEM_STATES, STATUS_ERROR, STATUS_HINTS, STATUS_LINK, STATUS_LINK_AND_ERROR,
    STATUS_NO_DATA, STATUS_OPTIONS, STATUS_OUTDATED,
)

SHORT_LABELS = {
    STATUS_LINK: "Verknüpfungsfehler",
    STATUS_ERROR: "antwortet nicht",
    STATUS_LINK_AND_ERROR: "antwortet nicht + Verknüpfungsfehler",
    STATUS_OUTDATED: "veraltet",
    STATUS_NO_DATA: "keine Daten",
}

async def async_setup_entry(hass,entry,async_add_entities):
    co=hass.data[DOMAIN][entry.entry_id]
    _remove_old_clock_entity(hass, co)
    async_add_entities([CubeValve(co,serial) for serial,d in co.data.items() if d.is_thermostat()] + [
        CubeDiagnostic(co, "duty_cycle", "Funkauslastung", "%", "mdi:radio-tower"),
        CubeDiagnostic(co, "free_memory_slots", "Freie Speicherplätze", None, "mdi:memory"),
        CubeDiagnostic(co, "command_error", "Befehlsfehler", None, "mdi:alert-circle-outline"),
        CubeRadioProblems(co),
        CubeDisturbances(co),
        CubeClock(co),
        ProgramQueueSensor(co),
    ] + [CubeRadioStatus(co, serial) for serial in co.data])

def _remove_old_clock_entity(hass, co):
    """0.9.3 replaced the "Cube-Uhrzeit" sensor (state changed every minute)."""
    try:
        from homeassistant.helpers import entity_registry as er
        registry = er.async_get(hass)
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{_cube_base(co)}_cube_time")
        if entity_id:
            registry.async_remove(entity_id)
    except Exception:  # noqa: BLE001 - cleanup must never block the setup
        pass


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

    @property
    def extra_state_attributes(self):
        if self.key in ("duty_cycle", "free_memory_slots"):
            at = getattr(self.coordinator, "duty_at", None)
            return {
                "stand": at.isoformat(timespec="seconds") if at else None,
                "hinweis": "Der Cube meldet den Wert bei jedem eigenen Befehl. In ruhigen "
                           "Zeiten bleibt der letzte Wert stehen (der echte Wert sinkt dann).",
            }
        if self.key != "command_error":
            return None
        last = getattr(self.coordinator, "last_command", None) or {}
        return {
            "letzter_befehl": last.get("befehl"),
            "geraet": last.get("geraet"),
            "zeit": last.get("zeit"),
            "ergebnis": last.get("ergebnis"),
            "funkauslastung": last.get("funkauslastung"),
            "hinweis": last.get("hinweis"),
        }


def _cube_base(coordinator):
    return coordinator.entry.data.get('cube_serial') or coordinator.entry.entry_id


class CubeRadioStatus(CubeEntity, SensorEntity):
    """Radio status of one device, in the categories MAX! Home Automation shows
    (ok, link error, error, error + link error) plus "no data". All status bits,
    an explanation and the time of the last change are attributes."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATUS_OPTIONS
    _attr_translation_key = "funk_status"

    def __init__(self, coordinator, serial):
        super().__init__(coordinator, serial)
        self._attr_unique_id = f"{serial}_radio_status"

    @property
    def native_value(self):
        return self.coordinator.status_category(self.serial)

    @property
    def icon(self):
        value = self.native_value
        if value in PROBLEM_STATES:
            return "mdi:access-point-network-off"
        if value == STATUS_NO_DATA:
            return "mdi:help-network-outline"
        return "mdi:access-point-check"

    @property
    def extra_state_attributes(self):
        value = self.native_value
        attrs = {"hinweis": STATUS_HINTS.get(value)}
        since = self.coordinator.status_since.get(self.serial)
        if since is not None and since[0] == value:
            attrs["seit"] = since[1].isoformat()
        status = self.coordinator.device_status(self.serial)
        if status is not None:
            attrs.update(status.as_dict())
        return attrs


class CubeRadioProblems(CubeHubEntity, SensorEntity):
    """Number of devices with a radio problem (link error and/or error state).

    Devices without status data (e.g. window contacts after a Cube restart) are
    listed separately and do not count."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_name = "Geräte mit Funkproblem"
    _attr_icon = "mdi:access-point-network-off"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{_cube_base(coordinator)}_radio_problems"

    @property
    def native_value(self):
        groups, _ = self.coordinator.radio_overview()
        return sum(len(groups.get(state, [])) for state in PROBLEM_STATES) + len(self.coordinator.silent_devices())

    @property
    def extra_state_attributes(self):
        groups, battery_low = self.coordinator.radio_overview()
        return {
            "verknuepfungsfehler": groups.get(STATUS_LINK, []),
            "antwortet_nicht": groups.get(STATUS_ERROR, []),
            "antwortet_nicht_und_verknuepfungsfehler": groups.get(STATUS_LINK_AND_ERROR, []),
            "veraltet": groups.get(STATUS_OUTDATED, []),
            "keine_daten": groups.get(STATUS_NO_DATA, []),
            "meldet_sich_nicht": [name for name, _, _ in self.coordinator.silent_devices()],
            "batterie_schwach": battery_low,
            "unbekannte_geraete": self.coordinator.unknown_addresses,
        }


def disturbance_lines(coordinator):
    """Readable list of everything that needs attention, most important first."""
    groups, battery_low = coordinator.radio_overview()
    lines = []
    for state in (STATUS_LINK_AND_ERROR, STATUS_ERROR, STATUS_LINK, STATUS_OUTDATED):
        lines += [f"{name}: {SHORT_LABELS[state]}" for name in groups.get(state, [])]
    lines += [f"{name}: Batterie schwach" for name in battery_low]
    for name, minutes, kind in coordinator.silent_devices():
        hint = "Batterie leer?" if kind == "fenster" else "Batterie oder Funkweg prüfen"
        lines.append(f"{name}: meldet sich seit {_describe_minutes(minutes)} nicht ({hint})")
    offset = coordinator.clock_offset_minutes
    if offset is not None and abs(offset) > CLOCK_TOLERANCE_MINUTES:
        lines.append(f"Cube-Uhr weicht um {_describe_minutes(offset)} ab")
    if coordinator.unknown_addresses:
        lines.append(f"Unbekannte Geräte im Cube: {', '.join(coordinator.unknown_addresses)}")
    if coordinator.command_error:
        last = getattr(coordinator, "last_command", None) or {}
        if last.get("befehl"):
            target = f" ({last['geraet']})" if last.get("geraet") else ""
            lines.append(f"Befehl verworfen: {last['befehl']}{target}")
        else:
            lines.append("Cube meldet einen Befehlsfehler")
    return lines


def _describe_minutes(minutes):
    minutes = abs(minutes)
    if minutes >= 2 * 24 * 60:
        days = minutes / (24 * 60)
        return f"{days / 365:.1f} Jahre" if days >= 365 else f"{round(days)} Tage"
    if minutes >= 120:
        return f"{round(minutes / 60)} Stunden"
    return f"{minutes} Minuten"


class CubeDisturbances(CubeHubEntity, SensorEntity):
    """Everything that needs attention, as readable text on the Cube device:
    radio problems, low batteries, a wrong Cube clock, unknown devices."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_name = "Störungen"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{_cube_base(coordinator)}_disturbances"

    @property
    def native_value(self):
        lines = disturbance_lines(self.coordinator)
        if not lines:
            return "Keine"
        text = "; ".join(lines)
        return text if len(text) <= 255 else text[:251] + " …"

    @property
    def icon(self):
        return "mdi:alert-circle-outline" if disturbance_lines(self.coordinator) else "mdi:check-circle-outline"

    @property
    def extra_state_attributes(self):
        return {"meldungen": disturbance_lines(self.coordinator)}


class CubeClock(CubeHubEntity, SensorEntity):
    """How far the Cube's own clock is off. After a power cut it can restart in
    the year 2011; thermostats in automatic mode then follow a wrong time.

    The Cube reports its clock only when a connection opens. The value is the
    offset (normally 0), so it changes only when the clock really is wrong
    (the clock itself, counted on, used to change the state every minute).
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_name = "Cube-Uhr Abweichung"
    _attr_icon = "mdi:clock-alert-outline"
    _attr_native_unit_of_measurement = "min"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{_cube_base(coordinator)}_clock_offset"

    @property
    def native_value(self):
        return self.coordinator.clock_offset_minutes

    @property
    def extra_state_attributes(self):
        cube_time = self.coordinator.cube_time
        read_at = getattr(self.coordinator, "cube_time_read_at", None)
        return {
            "cube_uhrzeit": cube_time.replace(microsecond=0).isoformat() if cube_time else None,
            "gelesen": read_at.isoformat(timespec="seconds") if read_at else None,
        }


class ProgramQueueSensor(CubeHubEntity, SensorEntity):
    """Week program days still waiting to be sent, with the estimated time."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_name = "Wochenprogramm ausstehend"
    _attr_icon = "mdi:calendar-sync"
    _attr_native_unit_of_measurement = "Tage"

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{_cube_base(coordinator)}_program_queue"

    @property
    def available(self):
        return True

    @property
    def native_value(self):
        queue = self.coordinator.program_queue
        return len(queue.items) if queue else 0

    @property
    def extra_state_attributes(self):
        queue = self.coordinator.program_queue
        if queue is None:
            return {}
        eta = queue.eta_seconds()
        return {
            "funkbefehle": queue.telegrams_left,
            "restzeit_minuten": round(eta / 60),
            "wird_gesendet": queue.sending,
            "letzter_fehler": queue.last_error,
        }
