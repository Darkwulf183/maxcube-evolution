"""Backup and slow restore against a simulated Cube (real C:/M: data)."""
import asyncio
import base64
import os
import pathlib
import sys
import types

_HERE = pathlib.Path(__file__).resolve().parent
PKG = str(_HERE.parent)
if os.environ.get("MAXCUBE_API_PATH"):
    sys.path.insert(0, os.environ["MAXCUBE_API_PATH"])
sys.path.insert(0, str(_HERE))


def mod(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


class HomeAssistantError(Exception):
    pass


notifications = []


class FakeStore:
    data = {}

    def __init__(self, hass, version, key):
        self.key = key

    async def async_load(self):
        return FakeStore.data.get(self.key)

    def async_delay_save(self, func, delay):
        FakeStore.data[self.key] = func()


class _Now:
    def isoformat(self, timespec="seconds"):
        return f"2026-11-29T{int(clock.t)}"

    def strftime(self, fmt):
        return "15:00:00"


mod("homeassistant")
mod("homeassistant.exceptions", HomeAssistantError=HomeAssistantError)
mod("homeassistant.helpers")
mod("homeassistant.helpers.storage", Store=FakeStore)
mod("homeassistant.util")
mod("homeassistant.util.dt", now=lambda: _Now())
pn = mod("homeassistant.components.persistent_notification",
         async_create=lambda hass, msg, title=None, notification_id=None: notifications.append((title, msg)),
         async_dismiss=lambda hass, nid: None)
mod("homeassistant.components", persistent_notification=pn)
mod("custom_components").__path__ = [PKG + "/custom_components"]
mod("custom_components.maxcube_evolution").__path__ = [PKG + "/custom_components/maxcube_evolution"]

from cube_samples import INIT_RESPONSE_1  # noqa: E402
from custom_components.maxcube_evolution import backup as bk  # noqa: E402
from custom_components.maxcube_evolution import restore as rs  # noqa: E402
from custom_components.maxcube_evolution.protocol import decode_status_line  # noqa: E402
from custom_components.maxcube_evolution.weekprogram import CUBE_DAY, decode_program  # noqa: E402

M_ARG = next(m.arg for m in INIT_RESPONSE_1 if m.cmd == "M")
METADATA = base64.b64decode(M_ARG.split(",")[2])
C_RAW = {m.arg.split(",")[0].upper(): base64.b64decode(m.arg.split(",")[1]) for m in INIT_RESPONSE_1 if m.cmd == "C"}

# --- metadata -----------------------------------------------------------------
meta = bk.parse_metadata(METADATA)
assert [r["name"] for r in meta["rooms"]] == ["Kitchen", "Living", "Sleeping", "Work"], meta["rooms"]
assert {d["address"] for d in meta["devices"]} == {"06BC53", "06BC5A", "08AB82", "06BC5C"}
assert next(d for d in meta["devices"] if d["address"] == "08AB82")["type"] == 1
requests = bk.encode_metadata(METADATA)
assert requests[0].startswith(b"m:00,") and requests[0].endswith(b"\r\n")
assert b"".join(base64.b64decode(r[5:-2]) for r in requests) == METADATA
big = METADATA + bytes(3000)
chunks = bk.encode_metadata(big)
assert len(chunks) == 3 and chunks[1].startswith(b"m:01,") and all(len(c) <= 1900 + 7 for c in chunks)
assert b"".join(base64.b64decode(c[5:-2]) for c in chunks) == big
print("ok: metadata parsed and split into m: chunks like Kazakov / MAX! software")

# --- backup -------------------------------------------------------------------
good = bk.make_backup(METADATA, C_RAW, {"serial": "KEQ0566338"}, created="2026-11-29T15:00:00", reason="manuell")
assert bk.missing_configs(good) == []
view = bk.device_view(good)
kitchen = next(d for d in view if d["address"] == "06BC53")
assert kitchen["room"] == "Kitchen" and kitchen["parameters"]["Komforttemperatur"] == "20 °C", kitchen["parameters"]
assert set(kitchen["program"]) == {"mo", "di", "mi", "do", "fr", "sa", "so"}
assert bk.plan_restore(good, good)["steps"] == []
print("ok: backup per device with parameters and week program")


# --- simulated Cube -------------------------------------------------------------
class SimCube:
    """Applies config and program telegrams to its C: data like a real Cube."""

    def __init__(self, raw):
        self.config_raw = {k: bytearray(v) for k, v in raw.items()}
        self.metadata_raw = METADATA
        self.serial = "KEQ0566338"
        self.firmware_version = "01.13"
        self.command_supported = True
        self.telegrams = []
        self.reject = 0
        self.ignore = set()  # addresses whose device "does not take" settings

    def apply(self, packet):
        cmd, address, room = packet[2], packet[6:9].hex().upper(), packet[9]
        payload = packet[10:]
        targets = [address]
        if cmd == 0x10:
            targets = [a for a, r in self.config_raw.items() if r[4] in (1, 2, 3) and r[5] == room]
        for target in targets:
            if target in self.ignore:
                continue
            raw = self.config_raw[target]
            if cmd == 0x11:
                raw[18:25] = payload
            elif cmd == 0x12:
                raw[25:29] = payload
            elif cmd == 0x10:
                day = payload[0]
                pos = 29 + (day & 0x0F) * 26
                if day & 0x10:
                    raw[pos + 14:pos + 26] = payload[1:13]
                else:
                    raw[pos:pos + 14] = payload[1:15]

    def send(self, telegram):
        self.telegrams.append((clock.t, telegram))
        if self.reject:
            self.reject -= 1
            return (10, True, 31)
        self.apply(base64.b64decode(telegram[2:].strip()))
        return (len(self.telegrams) % 20, False, 31)


class Clock:
    t = 1_000_000.0

    def time(self):
        return self.t

    def monotonic(self):
        return self.t


clock = Clock()
rs.time = clock
rs.random = types.SimpleNamespace(uniform=lambda a, b: 45.0)


class Lock:
    async def __aenter__(self):
        return None

    async def __aexit__(self, *a):
        return False


class Coordinator:
    def __init__(self, cube):
        self.cube = cube
        self.hass = types.SimpleNamespace(async_add_executor_job=self._run, async_create_background_task=None)
        self.entry = types.SimpleNamespace(entry_id="E1")
        self.duty_cycle = 5
        self.free_memory_slots = 31
        self.relay_active = False
        self.last_update_success = True
        self.last_command = {}
        self.locked = None
        self.reads = 0
        self.refreshes = 0
        self.data = {
            f"SER{a}": types.SimpleNamespace(rf_address=a.lower()) for a in cube.config_raw
        }

    async def _run(self, fn, *args):
        return fn(*args)

    def async_update_listeners(self):
        pass

    def _cube_io(self):
        return Lock()

    def _io_send(self, telegram, fallback=None):
        return self.cube.send(telegram)

    def _io_read_config(self, address):
        self.reads += 1

    def _apply_command_status(self, status, what=None, serial=None):
        self.duty_cycle = status[0]
        self.last_command = {"hinweis": "verworfen" if status[1] else None}

    def status_category(self, serial):
        return "ok"

    def room_lock_reason(self, serial):
        return self.locked

    async def async_refresh_duty_if_stale(self):
        self.refreshes += 1
        return False


def changed_cube():
    """The Cube after a "change": comfort, valve offset and Monday program differ."""
    cube = SimCube(C_RAW)
    cube.config_raw["06BC53"][18] = 44  # comfort 22 °C instead of 20
    cube.config_raw["06BC53"][27] = 128  # max valve position
    pos = 29 + CUBE_DAY["mo"] * 26
    cube.config_raw["06BC5A"][pos:pos + 2] = bytes((0x40, 0x48))  # Monday different
    return cube


def run(manager, limit=400):
    """Process ticks of 10 simulated seconds until the job stops."""
    for _ in range(limit):
        asyncio.run(manager.process_one())
        clock.t += 10
        if not manager.running:
            return


# --- plan -----------------------------------------------------------------------
cube = changed_cube()
co = Coordinator(cube)
manager = rs.BackupManager(co)
current = manager.current()
plan = bk.plan_restore(good, current)
kinds = sorted((s["kind"], s["address"], s.get("day")) for s in plan["steps"])
assert kinds == [("program", "06BC5A", "mo"), ("temperature", "06BC53", None), ("valve", "06BC53", None)], kinds
kitchen = next(d for d in plan["devices"] if d["address"] == "06BC53")
assert {"field": "Komforttemperatur", "backup": "20 °C", "cube": "22 °C"} in kitchen["differences"]
living = next(d for d in plan["devices"] if d["address"] == "06BC5A")
assert any(x["field"] == "Wochenprogramm Montag" for x in living["differences"])
assert not plan["metadata_differs"]
only = bk.plan_restore(good, current, ["06BC5A"])
assert [s["kind"] for s in only["steps"]] == ["program"]
print("ok: plan has only the differences (2 parameter commands, 1 program day)")

# --- slow restore ------------------------------------------------------------------
manager.backups = [good]
job = manager.start_restore(good["id"])
assert manager.backups[0]["reason"] == "vor Wiederherstellung", "state before restore kept"
status = manager.status()
assert status["total"] == 3 and status["eta_seconds"] > 0 and "Cube-Alzheimer" in status["reason"]
try:
    manager.start_restore(good["id"])
except HomeAssistantError:
    pass
else:
    raise AssertionError("only one restore at a time")

# Duty cycle too high: nothing is sent, a stale value would be refreshed.
co.duty_cycle = 35
asyncio.run(manager.process_one())
assert cube.telegrams == [] and co.refreshes == 1 and "Funkauslastung" in manager.job["waiting"]
co.duty_cycle = 5
# Maintenance mode: wait.
co.relay_active = True
asyncio.run(manager.process_one())
assert cube.telegrams == [] and "Wartungsmodus" in manager.job["waiting"]
co.relay_active = False

run(manager)
assert manager.job["state"] == rs.STATE_DONE, manager.status()
sends = [t for t, _ in cube.telegrams]
assert len(sends) == 4, len(sends)  # temperature, valve, program day = 2 telegrams
gaps = [b - a for a, b in zip(sends, sends[1:])]
assert all(g >= rs.RESTORE_GAP_MIN for g in gaps[:2]), gaps
assert gaps[2] == 0, "the two telegrams of one day go together"
assert all(bytes(cube.config_raw[a]) == C_RAW[a] for a in C_RAW), "Cube back at the backup"
assert co.reads >= 3, "every step read back (c:) before it counts as done"
assert notifications[-1][0] == "MAX! Cube: Wiederherstellung abgeschlossen"
print("ok: restore one command at a time, 30-60 s apart, under 30 % duty, read back, done")

# --- warning signs ------------------------------------------------------------------
# Repeatedly rejected commands stop the restore; it continues where it stopped.
cube = changed_cube()
co = Coordinator(cube)
manager = rs.BackupManager(co)
manager.backups = [good]
manager.start_restore(good["id"])
cube.reject = 3
run(manager)
assert manager.job["state"] == rs.STATE_PAUSED and "verworfen" in manager.job["pause_reason"], manager.job["pause_reason"]
assert manager.status()["eta_seconds"] is None
manager.resume()
run(manager, 1000)
assert manager.job["state"] == rs.STATE_DONE
assert all(bytes(cube.config_raw[a]) == C_RAW[a] for a in C_RAW)
print("ok: rejected commands pause the restore, resume continues and finishes")

# A device that does not take the setting: repeated, then paused with a clear reason.
cube = changed_cube()
cube.ignore = {"06BC53"}
co = Coordinator(cube)
manager = rs.BackupManager(co)
manager.backups = [good]
manager.start_restore(good["id"], ["06BC53"])
run(manager, 2000)
assert manager.job["state"] == rs.STATE_PAUSED and "kam nach" in manager.job["pause_reason"], manager.job["pause_reason"]
print("ok: a device that ignores the setting stops the restore after", rs.MAX_ATTEMPTS, "tries")

# The Cube suddenly reports fewer devices (Cube-Alzheimer): stop at once.
cube = changed_cube()
co = Coordinator(cube)
manager = rs.BackupManager(co)
manager.backups = [good]
manager.start_restore(good["id"])
manager.snapshot = lambda reason: {"devices": {"A": {}}, "metadata": None}
asyncio.run(manager.process_one())
assert manager.job["state"] == rs.STATE_PAUSED and "Cube-Alzheimer" in manager.job["pause_reason"]
assert cube.telegrams == []
print("ok: fewer devices stop the restore before anything is sent")

# Restart: the job is stored and goes on.
stored = FakeStore.data["maxcube_evolution.backups.E1"]
assert stored["job"]["state"] == rs.STATE_PAUSED
again = rs.BackupManager(co)
asyncio.run(again.async_load())
assert again.job["state"] == rs.STATE_PAUSED and again.backups
print("ok: restore state survives a restart")

# --- automatic backups --------------------------------------------------------------
FakeStore.data.clear()
cube = SimCube(C_RAW)
co = Coordinator(cube)
manager = rs.BackupManager(co)
manager.check_auto()
assert len(manager.backups) == 1 and manager.backups[0]["reason"] == "erste Sicherung"
manager.check_auto()
assert len(manager.backups) == 1, "unchanged: no new backup"
cube.config_raw["06BC53"][18] = 42
manager.check_auto()
assert len(manager.backups) == 1, "a change right after the last backup waits for calm"
clock.t += rs.AUTO_BACKUP_MIN_GAP + 1
manager.check_auto()
assert len(manager.backups) == 2 and manager.backups[0]["reason"] == "Änderung"
clock.t += rs.CONFIRM_EVERY + 1
manager.check_auto()
assert len(manager.backups) == 2 and manager.backups[0]["confirmed_ts"] == clock.t, "unchanged: confirmed daily"
# Fewer devices: never back that up.
manager.snapshot = lambda reason: {**bk.make_backup(METADATA, C_RAW, created="y", reason=reason),
                                   "devices": {"06BC53": manager.backups[0]["devices"]["06BC53"]},
                                   "fingerprint": "other"}
clock.t += rs.AUTO_BACKUP_MIN_GAP + 1
manager.check_auto()
assert len(manager.backups) == 2 and manager.suspicious and "1 statt 4" in manager.suspicious
del manager.snapshot
manager.backup_now()
assert manager.suspicious is None and manager.backups[0]["keep"]
print("ok: automatic backup on change, daily confirmation, nothing from a Cube with fewer devices")

# Retention, download/import, metadata check
for i in range(40):
    cube.config_raw["06BC53"][18] = 30 + i
    clock.t += rs.AUTO_BACKUP_MIN_GAP + 1
    manager.check_auto()
assert len([b for b in manager.backups if not b.get("keep")]) == rs.KEEP_AUTOMATIC
exported = dict(manager.backups[-1])
manager.delete(exported["id"])
imported = manager.import_backup(exported)
assert imported["reason"] == "hochgeladen" and imported["keep"]
try:
    manager.import_backup({"format": 99})
except HomeAssistantError:
    pass
else:
    raise AssertionError("invalid file accepted")
ok, note = manager._metadata_check(good)
assert not ok and "bereits" in note
other = dict(good, metadata=base64.b64encode(METADATA[:-1] + b"\x02").decode())
assert manager._metadata_check(other)[0] is True
foreign = dict(other, devices={"ABCDEF": good["devices"]["06BC53"]})
assert manager._metadata_check(foreign)[0] is False
print("ok: retention, download/import, names only with the same devices")
