"""Take over entities left behind by the legacy core integration "maxcube".

The core integration is YAML-only and has no config entry, so once it is removed
from configuration.yaml its entities stay in the entity registry as orphans and
keep their entity IDs blocked. The core integration uses the same unique IDs as
this integration (climate and window contact: device serial, battery:
"<serial>_battery").

For every orphaned core entity that belongs to a device of this Cube, this
integration's own entity is renamed to the old entity ID and the orphaned core
entry is deleted. Entity IDs, automations, dashboards and the recorded history
(stored per entity ID) therefore continue. User customisations of the old entry
(name, icon, area, aliases, labels, categories, hidden) are carried over.

Only the entity registry is touched: no TCP or radio traffic to the Cube.
"""
from dataclasses import dataclass, field
import inspect
import logging

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import entity_sources

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

CORE_DOMAIN = "maxcube"
MIGRATABLE_DOMAINS = ("climate", "binary_sensor")
BATTERY_SUFFIX = "_battery"
# Registry fields copied from the old core entry when the user had set them.
COPIED_FIELDS = ("name", "icon", "area_id", "aliases", "labels", "categories", "hidden_by")


@dataclass
class MigrationResult:
    migrated: list[tuple[str, str]] = field(default_factory=list)  # (old id, our former id)
    skipped: list[tuple[str, str]] = field(default_factory=list)  # (entity id, reason)

    @property
    def found(self) -> int:
        return len(self.migrated) + len(self.skipped)


def serial_from_unique_id(unique_id: str) -> str:
    if unique_id.endswith(BATTERY_SUFFIX):
        return unique_id[: -len(BATTERY_SUFFIX)]
    return unique_id


def find_core_entries(hass: HomeAssistant) -> list[er.RegistryEntry]:
    registry = er.async_get(hass)
    return sorted(
        (
            entry
            for entry in registry.entities.values()
            if entry.platform == CORE_DOMAIN and entry.domain in MIGRATABLE_DOMAINS
        ),
        key=lambda entry: entry.entity_id,
    )


def _copied_fields(registry: er.EntityRegistry, old: er.RegistryEntry) -> dict:
    """User customisations of the old entry that this HA version can store."""
    accepted = inspect.signature(registry.async_update_entity).parameters
    values = {}
    for name in COPIED_FIELDS:
        if name not in accepted or not hasattr(old, name):
            continue
        value = getattr(old, name)
        if value:  # None, empty set/list/dict: nothing customised
            values[name] = value
    return values


async def async_migrate_core_entities(
    hass: HomeAssistant, config_entry_id: str, known_serials: set[str]
) -> MigrationResult:
    if CORE_DOMAIN in hass.config.components:
        raise HomeAssistantError(
            "Die Core-Integration „maxcube“ ist noch aktiv. Bitte den Abschnitt "
            "„maxcube:“ aus der configuration.yaml entfernen, Home Assistant neu "
            "starten und die Übernahme danach erneut auslösen."
        )

    registry = er.async_get(hass)
    loaded = entity_sources(hass)
    result = MigrationResult()

    for old in find_core_entries(hass):
        serial = serial_from_unique_id(old.unique_id)
        if serial not in known_serials:
            result.skipped.append((old.entity_id, "Gerät gehört nicht zu diesem Cube"))
            continue
        if old.entity_id in loaded:
            result.skipped.append((old.entity_id, "Core-Entität ist noch aktiv"))
            continue
        ours = registry.async_get_entity_id(old.domain, DOMAIN, old.unique_id)
        if ours is None:
            result.skipped.append((old.entity_id, "keine passende Entität in MAX! Cube Evolution"))
            continue

        old_entity_id = old.entity_id
        customisations = _copied_fields(registry, old)

        registry.async_remove(old_entity_id)
        # The orphan usually still has a "restored" unavailable placeholder state,
        # which would block the entity ID from being reused.
        state = hass.states.get(old_entity_id)
        if state is not None and old_entity_id not in loaded:
            hass.states.async_remove(old_entity_id)

        try:
            registry.async_update_entity(ours, new_entity_id=old_entity_id, **customisations)
        except ValueError as exc:
            result.skipped.append((old_entity_id, f"Umbenennen fehlgeschlagen: {exc}"))
            _LOGGER.warning("Could not take over %s from %s: %s", old_entity_id, ours, exc)
            continue
        result.migrated.append((old_entity_id, ours))
        _LOGGER.info("Took over core entity %s (was %s)", old_entity_id, ours)

    return result


def format_result(result: MigrationResult) -> str:
    if not result.found:
        return "Es wurden keine Entitäten der Core-Integration „maxcube“ gefunden."
    lines = []
    if result.migrated:
        lines.append(f"**Übernommen: {len(result.migrated)}**")
        lines += [f"- `{old}` (bisher `{ours}`)" for old, ours in result.migrated]
    if result.skipped:
        if lines:
            lines.append("")
        lines.append(f"**Übersprungen: {len(result.skipped)}**")
        lines += [f"- `{entity_id}`: {reason}" for entity_id, reason in result.skipped]
    return "\n".join(lines)


# --- Hand the entities back to the core integration -------------------------

RETURN_SUFFIX = "_evolution"


@dataclass
class ReturnResult:
    returned: list[tuple[str, str]] = field(default_factory=list)  # (entity id, our new id)
    skipped: list[tuple[str, str]] = field(default_factory=list)  # (entity id, reason)


def _core_unique_id(unique_id: str) -> bool:
    """Unique IDs the core integration uses as well: serial, serial_battery."""
    serial = serial_from_unique_id(unique_id)
    return len(serial) == 10 and serial.isalnum()


async def async_return_entities_to_core(hass: HomeAssistant, config_entry_id: str) -> ReturnResult:
    """Undo the takeover: give the entity IDs back to the core integration.

    For every climate entity, window contact and battery sensor of this Cube
    whose unique ID the core integration uses too, this integration's entity is
    renamed to "<entity_id>_evolution" and a registry entry of the core platform
    "maxcube" is created with the old entity ID (and the user's name, icon,
    area, aliases, labels). When the core integration is set up again in YAML
    it finds these entries by unique ID and keeps the entity IDs, so
    automations, dashboards and the history continue. Registry only.
    """
    if CORE_DOMAIN in hass.config.components:
        raise HomeAssistantError(
            "Die Core-Integration „maxcube“ ist schon aktiv. Bitte den Abschnitt „maxcube:“ "
            "wieder aus der configuration.yaml entfernen, Home Assistant neu starten, die "
            "Rückgabe ausführen und erst danach „maxcube:“ wieder eintragen."
        )
    registry = er.async_get(hass)
    result = ReturnResult()
    ours = sorted(
        (
            entry for entry in registry.entities.values()
            if entry.config_entry_id == config_entry_id and entry.platform == DOMAIN
            and entry.domain in MIGRATABLE_DOMAINS and _core_unique_id(entry.unique_id)
        ),
        key=lambda entry: entry.entity_id,
    )
    for entry in ours:
        entity_id = entry.entity_id
        if registry.async_get_entity_id(entry.domain, CORE_DOMAIN, entry.unique_id):
            result.skipped.append((entity_id, "es gibt schon einen Eintrag der Core-Integration"))
            continue
        object_id = entity_id.split(".", 1)[1]
        new_id = f"{entry.domain}.{object_id}{RETURN_SUFFIX}"
        customisations = _copied_fields(registry, entry)
        try:
            registry.async_update_entity(entity_id, new_entity_id=new_id)
        except ValueError as exc:
            result.skipped.append((entity_id, f"Umbenennen fehlgeschlagen: {exc}"))
            continue
        # Home Assistant moves the state to the new ID a moment later; until
        # then the old state would block the ID for the core entry.
        if hass.states.get(entity_id) is not None:
            hass.states.async_remove(entity_id)
        core = registry.async_get_or_create(
            entry.domain, CORE_DOMAIN, entry.unique_id, suggested_object_id=object_id
        )
        if core.entity_id != entity_id:
            # Should not happen (the ID was just freed); undo to stay consistent.
            registry.async_remove(core.entity_id)
            registry.async_update_entity(new_id, new_entity_id=entity_id)
            result.skipped.append((entity_id, "Entitäts-ID ließ sich nicht freigeben"))
            continue
        if customisations:
            registry.async_update_entity(core.entity_id, **customisations)
        result.returned.append((entity_id, new_id))
        _LOGGER.info("Returned %s to the core integration (ours is now %s)", entity_id, new_id)
    return result


def format_return_result(result: ReturnResult) -> str:
    if not result.returned and not result.skipped:
        return "Es wurden keine Entitäten gefunden, die die Core-Integration übernehmen könnte."
    lines = []
    if result.returned:
        lines.append(f"**Zurückgegeben: {len(result.returned)}**")
        lines += [f"- `{old}` (Evolution jetzt `{ours}`)" for old, ours in result.returned]
        lines += [
            "",
            "**Nächste Schritte:** MAX! Cube Evolution unter Einstellungen → Geräte & Dienste "
            "löschen, `maxcube:` wieder in die configuration.yaml eintragen und Home Assistant "
            "neu starten. Die Core-Integration übernimmt dann die alten Entitäts-IDs.",
        ]
    if result.skipped:
        if lines:
            lines.append("")
        lines.append(f"**Übersprungen: {len(result.skipped)}**")
        lines += [f"- `{entity_id}`: {reason}" for entity_id, reason in result.skipped]
    return "\n".join(lines)
