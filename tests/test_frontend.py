"""Week program websocket commands and panel/card registration."""
import asyncio
import pathlib
import sys
import types

_HERE = pathlib.Path(__file__).resolve().parent
PKG = str(_HERE.parent)


def mod(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


registered, panels, extra_js = [], [], []


def websocket_command(schema):
    def wrap(func):
        func.schema = schema
        return func
    return wrap


def async_response(func):
    def run(hass, connection, msg):
        return asyncio.run(func(hass, connection, msg))
    run.schema = getattr(func, "schema", None)
    return run


mod("homeassistant")
mod("homeassistant.core", HomeAssistant=object, callback=lambda f: f)


class HomeAssistantError(Exception):
    pass


mod("homeassistant.exceptions", HomeAssistantError=HomeAssistantError)
ws = mod("homeassistant.components.websocket_api", websocket_command=websocket_command,
         async_response=async_response,
         async_register_command=lambda hass, cmd: registered.append(cmd))
comps = mod("homeassistant.components")
comps.websocket_api = ws


async def register_panel(hass, **kw):
    panels.append(kw)

comps.panel_custom = mod("homeassistant.components.panel_custom", async_register_panel=register_panel)
mod("homeassistant.components.frontend", add_extra_js_url=lambda hass, url: extra_js.append(url))
mod("voluptuous", Required=lambda k: k, Optional=lambda k: k)
mod("custom_components").__path__ = [PKG + "/custom_components"]
mod("custom_components.maxcube_evolution").__path__ = [PKG + "/custom_components/maxcube_evolution"]
sys.modules.pop("probatio", None)

from custom_components.maxcube_evolution import frontend  # noqa: E402


class Queue:
    def __init__(self):
        self.items = {}
        self.sending = None
        self.last_error = None
        self.telegrams_left = 0

    def enqueue(self, room_id, days):
        for day in days:
            self.items[f"{room_id}:{day}"] = days[day]
        return list(days)

    def cancel(self, room_id=None):
        n = len(self.items)
        self.items.clear()
        return n

    def eta_seconds(self):
        return 30 * len(self.items)


WD = [(360, 17.0), (540, 21.0), (1440, 17.0)]


class Backups:
    job = None
    suspicious = None
    backups = []

    def status(self):
        return None

    def backup_now(self):
        raise HomeAssistantError("Noch keine vollständigen Daten vom Cube. Bitte kurz warten.")

    def get(self, backup_id):
        raise HomeAssistantError("Sicherung nicht gefunden")

    def pause(self):
        self.paused = True

    async def async_write_metadata(self, backup_id):
        self.written = backup_id


class Co:
    def __init__(self):
        self.entry = types.SimpleNamespace(entry_id="E1", title="MAX! Cube")
        self.program_queue = Queue()
        self.duty_cycle = 4
        self.relay_active = False
        self.backups = Backups()

    def rooms_overview(self):
        return [{"id": 3, "name": "Küche", "program": {}, "pending": {}, "locked": None}]

    def room_program(self, room_id):
        return {d: WD for d in ("mo", "di", "mi", "do", "fr", "sa", "so")}


class Conn:
    def __init__(self):
        self.results, self.errors = [], []

    def send_result(self, msg_id, result):
        self.results.append(result)

    def send_error(self, msg_id, code, message):
        self.errors.append((code, message))


hass = types.SimpleNamespace(data={"maxcube_evolution": {"E1": Co()}})
asyncio.run(frontend.async_setup_frontend(hass))
asyncio.run(frontend.async_setup_frontend(hass))
assert len(registered) == 3 + len(frontend.BACKUP_COMMANDS) and len(panels) == 1 and len(extra_js) == 1, (registered, panels, extra_js)
assert panels[0]["frontend_url_path"] == "maxcube-wochenprogramm" and panels[0]["webcomponent_name"] == "maxcube-week-panel"
assert extra_js[0].startswith("/maxcube_evolution/maxcube-week.js?v=")
assert (pathlib.Path(PKG) / "custom_components/maxcube_evolution/www/maxcube-week.js").is_file()
print("ok: websocket commands, sidebar panel and card script registered once")

c = Conn()
frontend.ws_get(hass, c, {"id": 1})
assert c.results[0]["cubes"][0]["rooms"][0]["name"] == "Küche"

c = Conn()
same = [{"until": 360, "temp": 17}, {"until": 540, "temp": 21}, {"until": 1440, "temp": 17}]
new = [{"until": 390, "temp": 17}, {"until": 540, "temp": 21.5}, {"until": 1440, "temp": 17}]
frontend.ws_set(hass, c, {"id": 2, "room_id": 3, "days": {"mo": same, "di": new, "xx": new}})
assert c.results[0]["queued"] == ["di"], c.results  # unchanged Monday and unknown key skipped

c = Conn()
frontend.ws_set(hass, c, {"id": 3, "room_id": 3, "days": {"mi": [{"until": 600, "temp": 21}]}})
assert c.errors and c.errors[0][0] == "invalid_program" and "24:00" in c.errors[0][1], c.errors

c = Conn()
frontend.ws_cancel(hass, c, {"id": 4, "room_id": 3})
assert c.results[0]["removed"] == 1
print("ok: get, set (only changed days, validation error), cancel")
print("ALL OK")

# Backup commands: state with every answer, HA errors as readable messages.
cmds = {cmd.schema["type"]: cmd for cmd in frontend.BACKUP_COMMANDS}
assert {"maxcube_evolution/backup/list", "maxcube_evolution/restore/start",
        "maxcube_evolution/backup/write_metadata", "maxcube_evolution/backup/import"} <= set(cmds)
c = Conn()
cmds["maxcube_evolution/backup/list"](hass, c, {"id": 5})
assert c.results[0]["state"]["backups"] == [] and c.results[0]["state"]["restore"] is None
cmds["maxcube_evolution/backup/create"](hass, c, {"id": 6})
assert c.errors[-1] == ("failed", "Noch keine vollständigen Daten vom Cube. Bitte kurz warten.")
cmds["maxcube_evolution/restore/pause"](hass, c, {"id": 7})
assert hass.data["maxcube_evolution"]["E1"].backups.paused and "state" in c.results[-1]
cmds["maxcube_evolution/backup/write_metadata"](hass, c, {"id": 8, "backup_id": "B1"})
assert hass.data["maxcube_evolution"]["E1"].backups.written == "B1"
assert panels[0]["sidebar_title"] == "MAX! Cube"
print("ok: backup websocket commands")
