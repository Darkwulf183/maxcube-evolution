"""Week program: decode, validate, encode (round trip) and the gentle queue."""
import asyncio
import base64
import pathlib
import sys
import time
import types

_HERE = pathlib.Path(__file__).resolve().parent
PKG = str(_HERE.parent)


def mod(name, **attrs):
    m = types.ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m


class HomeAssistantError(Exception):
    pass


class FakeStore:
    data = {}

    def __init__(self, hass, version, key):
        self.key = key

    async def async_load(self):
        return FakeStore.data.get(self.key)

    def async_delay_save(self, func, delay=0):
        FakeStore.data[self.key] = func()


mod("homeassistant")
mod("homeassistant.exceptions", HomeAssistantError=HomeAssistantError)
mod("homeassistant.helpers")
mod("homeassistant.helpers.storage", Store=FakeStore)
mod("custom_components").__path__ = [PKG + "/custom_components"]
mod("custom_components.maxcube_evolution").__path__ = [PKG + "/custom_components/maxcube_evolution"]

from custom_components.maxcube_evolution import weekprogram as wp  # noqa: E402
from custom_components.maxcube_evolution import programqueue as pq  # noqa: E402

# --- decode: real C data of a radiator thermostat (eQ-3 default program) -----
C_RADIATOR = ("0gonoAECGP9LRVEwNjgyNzA1KyE9CQcYAzAMQABESFUIRSBFIEUgRSBFIEUgRSBFIEUgRSBFIERIVQhFIEUgRSBFIEUgRSBFIEUgRSBFIEUgREhUbETMVRRFIEUgRSBFIEUgRSBFIEUgRSBESFRsRMxVFEUgRSBFIEUgRSBFIEUgRSBFIERIVGxEzFUURSBFIEUgRSBFIEUgRSBFIEUgREhUbETMVRRFIEUgRSBFIEUgRSBFIEUgRSBESFRsRMxVFEUgRSBFIEUgRSBFIEUgRSBFIA==")
program = wp.decode_program_line(C_RADIATOR)
assert program["mo"] == [(360, 17.0), (540, 21.0), (1020, 17.0), (1380, 21.0), (1440, 17.0)], program["mo"]
assert program["sa"] == [(360, 17.0), (1320, 21.0), (1440, 17.0)], program["sa"]
assert wp.decode_program(b"\x05" * 10) is None
print("ok: decode real program (Mo-Fr 6-9, 17-23; weekend 6-22)")

# --- validate ---------------------------------------------------------------
day = wp.normalize_day([{"until": "06:30", "temp": 17}, {"until": 540, "temp": 21.5},
                        {"until": 600, "temp": 21.5}, {"until": "24:00", "temp": 17}])
assert day == [(390, 17.0), (600, 21.5), (1440, 17.0)], day  # equal neighbours merged
for bad, text in (
    ([(363, 17), (1440, 18)], "5 Minuten"),
    ([(600, 17), (500, 18), (1440, 17)], "aufsteigend"),
    ([(600, 17), (1400, 18)], "24:00"),
    ([(1440, 31)], "nicht möglich"),
    ([(1440, 20.25)], "nicht möglich"),
    ([(i * 60, 17 + (i % 2)) for i in range(1, 25)], "Höchstens 13"),
):
    try:
        wp.normalize_day(bad)
        raise AssertionError(f"accepted {bad}")
    except wp.ProgramError as exc:
        assert text in str(exc), (text, str(exc))
print("ok: validation (5 min, ascending, ends 24:00, 4.5-30.5 in 0.5, 13 points)")

# --- encode: two telegrams, round trip through the C day layout --------------
points = [(390, 17.0), (600, 21.5), (1440, 17.0)]
telegrams = wp.encode_day_telegrams(0x0A27A0, 3, "mo", points)
assert len(telegrams) == 2
first = base64.b64decode(telegrams[0][2:-2])
second = base64.b64decode(telegrams[1][2:-2])
assert first[:6] == bytes.fromhex("000410000000") and first[6:9] == bytes.fromhex("0a27a0")
assert first[9] == 3 and first[10] == 2, "room 3, Monday = 2"
assert second[10] == 2 | 0x10, "second telegram: day | 0x10"
assert len(first) == 11 + 14 and len(second) == 11 + 12
words = first[11:] + second[11:]
assert wp._decode_day(words) == points, wp._decode_day(words)
assert words[-2:] == words[4:6], "padding repeats the last point"
# Saturday and Sunday day numbers
assert base64.b64decode(wp.encode_day_telegrams(1, 1, "sa", points)[0][2:-2])[10] == 0
assert base64.b64decode(wp.encode_day_telegrams(1, 1, "so", points)[0][2:-2])[10] == 1
thirteen = [(i * 100, 17.0 + (i % 2)) for i in range(1, 13)] + [(1440, 17.0 + 1)]
w13 = base64.b64decode(wp.encode_day_telegrams(1, 1, "di", thirteen)[0][2:-2])[11:] + \
    base64.b64decode(wp.encode_day_telegrams(1, 1, "di", thirteen)[1][2:-2])[11:]
assert wp._decode_day(w13) == wp.normalize_day(thirteen)
print("ok: encode 2 telegrams per day, half degrees and 13 points round trip")

# --- changed days -----------------------------------------------------------
assert wp.changed_days(program, {"mo": program["mo"], "di": points}) == ["di"]
assert wp.changed_days(None, {"sa": points}) == ["sa"]
print("ok: only changed days")


# --- queue ------------------------------------------------------------------
class Hass:
    def __init__(self):
        self.tasks = []

    async def async_add_executor_job(self, fn, *args):
        return fn(*args)

    def async_create_background_task(self, coro, name):
        coro.close()


class FakeCoordinator:
    def __init__(self):
        self.hass = Hass()
        self.entry = types.SimpleNamespace(entry_id="E1", data={"port": 62910})
        self.host = "1.2.3.4"
        self.duty_cycle = 0
        self.relay_active = False
        self.locked = {}
        self.remembered = []
        self.last_command = {}

    def room_thermostat(self, room_id):
        return {1: "KEQ1", 2: "KEQ2"}.get(room_id)

    def room_lock_reason(self, serial):
        return self.locked.get(serial)

    def _rf_address(self, serial):
        return {"KEQ1": 0x0A0001, "KEQ2": 0x0A0002}[serial]

    def device_label(self, serial):
        return serial

    def _cube_io(self):
        class _Ctx:
            async def __aenter__(s):
                return None

            async def __aexit__(s, *a):
                return False
        return _Ctx()

    def _apply_command_status(self, status, what=None, serial=None):
        self.duty_cycle = status[0]
        self.last_command = {"hinweis": "verworfen"} if status[1] else {}

    def remember_program(self, room_id, day, points):
        self.remembered.append((room_id, day, points))

    def _io_send(self, telegram, fallback=None, reply_cmd="S", timeout=5.0):
        return fallback("1.2.3.4", 62910, telegram)

    async def async_refresh_duty_if_stale(self, max_age=None):
        self.refreshes = getattr(self, "refreshes", 0) + 1
        return False

    def async_update_listeners(self):
        pass


sent = []
answers = []


def fake_send(host, port, telegram):
    sent.append(telegram)
    return answers.pop(0) if answers else (len(sent) * 3, False, 30)


pq.send_telegram = fake_send
co = FakeCoordinator()
queue = pq.ProgramQueue(co)
asyncio.run(queue.async_load())
queue.enqueue(1, {"mo": points, "di": points})
queue.enqueue(1, {"mo": [(1440, 20.0)]})  # newer version replaces the waiting one
assert len(queue.items) == 2 and queue.items["1:mo"]["points"] == [[1440, 20.0]]
assert queue.eta_seconds() >= 2 * pq.MIN_GAP_SECONDS
assert FakeStore.data[f"maxcube_evolution.programs.E1"]["items"], "persisted"

assert asyncio.run(queue.process_one()) is True and len(sent) == 2
assert asyncio.run(queue.process_one()) is False, "waits MIN_GAP between days"
queue.last_sent -= pq.MIN_GAP_SECONDS + 1
co.duty_cycle = 55
assert asyncio.run(queue.process_one()) is False, "waits while duty >= limit"
co.duty_cycle = 10
co.locked["KEQ1"] = "Fenster offen"
assert asyncio.run(queue.process_one()) is False, "room locked"
co.locked.clear()
co.relay_active = True
assert asyncio.run(queue.process_one()) is False, "MAX! software relayed"
co.relay_active = False
answers[:] = [(12, True, 30)]
assert asyncio.run(queue.process_one()) is False
assert queue.items["1:mo"]["attempts"] == 1 and queue.items["1:mo"]["not_before"] > time.time(), "retry later"
queue.items["1:mo"]["not_before"] = 0
queue.last_sent -= pq.MIN_GAP_SECONDS + 1
assert asyncio.run(queue.process_one()) is True and not queue.items
assert [r[1] for r in co.remembered] == ["di", "mo"], "oldest first; the replaced Monday was queued later"
print("ok: queue sends one day at a time, waits for gap/duty/lock/relay, retries a discarded day")

# Survives a restart
queue2 = pq.ProgramQueue(co)
queue.enqueue(2, {"sa": points})
asyncio.run(queue2.async_load())
assert list(queue2.items) == ["2:sa"]
print("ok: queue restored after restart")
print("ALL OK")
