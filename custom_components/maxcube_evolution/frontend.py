"""Week program editor: websocket API, sidebar panel and dashboard card."""
from __future__ import annotations

import json
import logging
from pathlib import Path

try:  # newer Home Assistant versions replaced voluptuous with probatio
    import probatio as schema
except ImportError:  # older Home Assistant versions
    import voluptuous as schema

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN
from .weekprogram import DAY_KEYS, ProgramError, changed_days

_LOGGER = logging.getLogger(__name__)

PANEL_URL_PATH = "maxcube-wochenprogramm"
SCRIPT_NAME = "maxcube-week.js"
_VERSION = json.loads((Path(__file__).parent / "manifest.json").read_text())["version"]
SCRIPT_URL = f"/{DOMAIN}/{SCRIPT_NAME}?v={_VERSION}"


def _coordinators(hass):
    return list((hass.data.get(DOMAIN) or {}).values())


def _coordinator(hass, entry_id):
    coordinators = _coordinators(hass)
    if entry_id:
        coordinators = [co for co in coordinators if co.entry.entry_id == entry_id]
    return coordinators[0] if coordinators else None


def _snapshot(co) -> dict:
    queue = co.program_queue
    return {
        "entry_id": co.entry.entry_id,
        "title": co.entry.title,
        "rooms": co.rooms_overview(),
        "queue": {
            "days": len(queue.items) if queue else 0,
            "telegrams": queue.telegrams_left if queue else 0,
            "eta_seconds": queue.eta_seconds() if queue else 0,
            "sending": queue.sending if queue else None,
            "last_error": queue.last_error if queue else None,
        },
        "duty_cycle": co.duty_cycle,
        "maintenance_active": co.relay_active,
    }


@websocket_api.websocket_command({
    schema.Required("type"): f"{DOMAIN}/week/get",
    schema.Optional("entry_id"): str,
})
@callback
def ws_get(hass, connection, msg):
    connection.send_result(msg["id"], {"cubes": [_snapshot(co) for co in _coordinators(hass)]})


@websocket_api.websocket_command({
    schema.Required("type"): f"{DOMAIN}/week/set",
    schema.Optional("entry_id"): str,
    schema.Required("room_id"): int,
    schema.Required("days"): dict,
})
@websocket_api.async_response
async def ws_set(hass, connection, msg):
    co = _coordinator(hass, msg.get("entry_id"))
    if co is None or co.program_queue is None:
        connection.send_error(msg["id"], "not_found", "MAX! Cube nicht gefunden")
        return
    days = {day: points for day, points in msg["days"].items() if day in DAY_KEYS}
    try:
        current = co.room_program(msg["room_id"])
        changed = changed_days(current, days)
        queued = co.program_queue.enqueue(msg["room_id"], {day: days[day] for day in changed})
    except ProgramError as exc:
        connection.send_error(msg["id"], "invalid_program", str(exc))
        return
    connection.send_result(msg["id"], {"queued": queued, "snapshot": _snapshot(co)})


@websocket_api.websocket_command({
    schema.Required("type"): f"{DOMAIN}/week/cancel",
    schema.Optional("entry_id"): str,
    schema.Optional("room_id"): int,
})
@callback
def ws_cancel(hass, connection, msg):
    co = _coordinator(hass, msg.get("entry_id"))
    if co is None or co.program_queue is None:
        connection.send_error(msg["id"], "not_found", "MAX! Cube nicht gefunden")
        return
    removed = co.program_queue.cancel(msg.get("room_id"))
    connection.send_result(msg["id"], {"removed": removed, "snapshot": _snapshot(co)})


async def async_setup_frontend(hass: HomeAssistant) -> None:
    """Websocket commands, sidebar panel and card script (once per HA start)."""
    if hass.data.get(f"{DOMAIN}_frontend"):
        return
    hass.data[f"{DOMAIN}_frontend"] = True
    for command in (ws_get, ws_set, ws_cancel):
        websocket_api.async_register_command(hass, command)
    try:
        from homeassistant.components import panel_custom
        await panel_custom.async_register_panel(
            hass,
            webcomponent_name="maxcube-week-panel",
            frontend_url_path=PANEL_URL_PATH,
            module_url=SCRIPT_URL,
            sidebar_title="MAX! Wochenprogramm",
            sidebar_icon="mdi:calendar-clock",
            require_admin=True,
            config={},
        )
    except (ImportError, ValueError) as exc:  # e.g. already registered after a reload
        _LOGGER.debug("Panel not registered: %s", exc)
    try:
        from homeassistant.components.frontend import add_extra_js_url
        add_extra_js_url(hass, SCRIPT_URL)
    except ImportError:
        pass
