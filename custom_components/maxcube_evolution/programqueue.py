"""Gentle transfer of week programs to the thermostats.

Every changed day of a room costs two radio telegrams. Many telegrams in a
short time are what forum reports blame for the Cube losing its memory
("Cube-Alzheimer"), and a full house can exceed the Cube's radio budget. So
programs are queued (persisted across restarts) and sent one day at a time:

* only while the Cube's duty cycle is below PROGRAM_DUTY_LIMIT,
* with at least MIN_GAP_SECONDS between two days,
* never while the MAX! software is relayed or the room is locked (open
  window, window contact without data),
* the Cube's S: answer is checked after every telegram; a discarded command
  pauses the item and retries later.

A newer version of a waiting day replaces the older one.
"""
from __future__ import annotations

import asyncio
import logging
import time

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .protocol import send_telegram
from .weekprogram import DAY_KEYS, DAY_NAMES, encode_day_telegrams, normalize_day, to_editor

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
PROGRAM_DUTY_LIMIT = 50
MIN_GAP_SECONDS = 30
RETRY_SECONDS = 300
TICK_SECONDS = 10
MAX_ATTEMPTS = 5
# Observed: one room telegram raises the Cube's duty cycle by about 3 %.
COST_PER_TELEGRAM = 3


def _send_short(host, port, telegram):
    """Fallback without an open connection (looked up at call time for tests)."""
    return send_telegram(host, port, telegram)


class ProgramQueue:
    def __init__(self, coordinator) -> None:
        self.coordinator = coordinator
        self.hass = coordinator.hass
        self._store = Store(self.hass, STORAGE_VERSION, f"{DOMAIN}.programs.{coordinator.entry.entry_id}")
        self.items: dict[str, dict] = {}
        self.sending: str | None = None
        self.last_sent: float | None = None
        self.last_error: str | None = None
        self._task = None

    # --- persistence --------------------------------------------------------
    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.items = {item["key"]: item for item in data.get("items", []) if "key" in item}

    def _save(self) -> None:
        self._store.async_delay_save(lambda: {"items": list(self.items.values())}, 1)

    # --- queue --------------------------------------------------------------
    @staticmethod
    def key(room_id: int, day: str) -> str:
        return f"{room_id}:{day}"

    def enqueue(self, room_id: int, days: dict) -> list[str]:
        """Queue normalised day programs of a room; returns the queued day keys."""
        queued = []
        for day in DAY_KEYS:
            if day not in days:
                continue
            points = normalize_day(days[day])
            key = self.key(room_id, day)
            self.items[key] = {
                "key": key, "room_id": room_id, "day": day,
                "points": [[until, temp] for until, temp in points],
                "added": time.time(), "attempts": 0, "not_before": 0,
            }
            queued.append(day)
        if queued:
            self._save()
            self.coordinator.async_update_listeners()
        return queued

    def cancel(self, room_id: int | None = None) -> int:
        keys = [k for k, item in self.items.items() if room_id is None or item["room_id"] == room_id]
        for key in keys:
            if key != self.sending:
                self.items.pop(key, None)
        self._save()
        self.coordinator.async_update_listeners()
        return len(keys)

    def pending(self, room_id: int) -> dict[str, dict]:
        result = {}
        for key, item in self.items.items():
            if item["room_id"] != room_id:
                continue
            result[item["day"]] = {
                "status": "wird gesendet" if key == self.sending else "wartet",
                "program": to_editor([tuple(p) for p in item["points"]]),
                "attempts": item["attempts"],
            }
        return result

    @property
    def telegrams_left(self) -> int:
        return 2 * len(self.items)

    def eta_seconds(self) -> int:
        """Rough remaining time: pauses between days and the radio budget."""
        days = len(self.items)
        if not days:
            return 0
        by_gap = days * MIN_GAP_SECONDS
        duty = self.coordinator.duty_cycle or 0
        needed = self.telegrams_left * COST_PER_TELEGRAM - max(0, PROGRAM_DUTY_LIMIT - duty)
        # The duty cycle is a rolling one-hour window: about PROGRAM_DUTY_LIMIT
        # percent become free per hour.
        by_budget = max(0, needed) / PROGRAM_DUTY_LIMIT * 3600
        return int(max(by_gap, by_budget))

    # --- worker -------------------------------------------------------------
    def start(self) -> None:
        if self._task is None:
            self._task = self.hass.async_create_background_task(self._run(), f"{DOMAIN}_program_queue")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run(self) -> None:
        while True:
            await asyncio.sleep(TICK_SECONDS)
            try:
                await self.process_one()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - the worker must keep running
                _LOGGER.exception("Wochenprogramm: Fehler in der Warteschlange")

    def _next_item(self) -> dict | None:
        now = time.time()
        for item in sorted(self.items.values(), key=lambda i: i["added"]):
            if item["not_before"] > now:
                continue
            serial = self.coordinator.room_thermostat(item["room_id"])
            if serial is None:
                continue
            if self.coordinator.room_lock_reason(serial):
                continue
            return item
        return None

    async def process_one(self) -> bool:
        """Send one queued day if everything allows it; True if something was sent."""
        co = self.coordinator
        if not self.items or co.relay_active:
            return False
        if getattr(co, "backups", None) is not None and co.backups.running:
            return False  # one sender at a time: the restore has priority
        if self.last_sent is not None and time.monotonic() - self.last_sent < MIN_GAP_SECONDS:
            return False
        if co.duty_cycle is not None and co.duty_cycle >= PROGRAM_DUTY_LIMIT:
            # Without own commands the value is not reported again: get a
            # fresh one now and then (one reconnect), otherwise wait forever.
            await co.async_refresh_duty_if_stale()
            return False
        item = self._next_item()
        if item is None:
            return False
        serial = co.room_thermostat(item["room_id"])
        address = co._rf_address(serial)
        day_name = DAY_NAMES[item["day"]]
        telegrams = encode_day_telegrams(address, item["room_id"], item["day"], item["points"])
        self.sending = item["key"]
        co.async_update_listeners()
        try:
            async with co._cube_io():
                for telegram in telegrams:
                    status = await self.hass.async_add_executor_job(co._io_send, telegram, _send_short)
                    co._apply_command_status(status, f"Wochenprogramm {day_name}", serial)
                    if status is not None and status[1]:
                        raise HomeAssistantError(co.last_command.get("hinweis") or "Cube hat den Befehl verworfen")
        except (HomeAssistantError, OSError) as exc:
            item["attempts"] += 1
            item["not_before"] = time.time() + RETRY_SECONDS
            self.last_error = f"{day_name}, {co.device_label(serial)}: {exc}"
            _LOGGER.warning("Wochenprogramm nicht übertragen (%s), neuer Versuch später", self.last_error)
            if item["attempts"] >= MAX_ATTEMPTS:
                self.items.pop(item["key"], None)
                _LOGGER.error("Wochenprogramm %s aufgegeben nach %s Versuchen", item["key"], MAX_ATTEMPTS)
            return False
        finally:
            self.sending = None
            self.last_sent = time.monotonic()
            self._save()
            co.async_update_listeners()
        self.items.pop(item["key"], None)
        co.remember_program(item["room_id"], item["day"], [tuple(p) for p in item["points"]])
        self._save()
        co.async_update_listeners()
        _LOGGER.info("Wochenprogramm %s für Raum %s übertragen", day_name, item["room_id"])
        return True
