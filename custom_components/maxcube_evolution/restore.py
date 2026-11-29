"""Backups of the Cube's configuration and a very slow, careful restore.

Why so slow: a restore that sends many commands in a short time is exactly
what forum reports blame for the Cube losing its memory again
("Cube-Alzheimer"). So the restore

* sends only what differs from the backup, one command at a time, and waits
  for the Cube's OK before anything else,
* waits RESTORE_GAP_MIN..MAX seconds between two commands,
* only sends while the duty cycle is below RESTORE_DUTY_LIMIT percent,
* checks every device afterwards (c:, TCP only, no radio) and repeats only
  what did not arrive,
* stops by itself at warning signs (Cube reports fewer devices, rejects
  commands repeatedly, memory full, unreachable) and continues where it
  stopped when the user presses "Fortsetzen", also after a restart,
* writes room and device names (metadata) only on an explicit request.

Backups are made without any radio traffic from the data the Cube sends
anyway: after a change and confirmed daily, never from a Cube that suddenly
reports fewer devices.
"""
from __future__ import annotations

import asyncio
import logging
import random
import time

from homeassistant.components import persistent_notification
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .backup import (
    BACKUP_FORMAT, encode_metadata, make_backup, missing_configs, plan_restore, step_done,
    telegrams_of,
)
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
TICK_SECONDS = 10
RESTORE_DUTY_LIMIT = 30
RESTORE_GAP_MIN = 30
RESTORE_GAP_MAX = 60
RETRY_SECONDS = 300
VERIFY_AFTER_SECONDS = 60
MAX_ATTEMPTS = 3
MAX_REJECTED_IN_A_ROW = 3
UNREACHABLE_PAUSE_SECONDS = 10 * 60
# Observed: one telegram raises the Cube's duty cycle by about 3 %; the duty
# cycle is a rolling one-hour window.
COST_PER_TELEGRAM = 3
AUTO_BACKUP_MIN_GAP = 10 * 60
CONFIRM_EVERY = 24 * 3600
KEEP_AUTOMATIC = 30
KEEP_MANUAL = 20

STATE_RUNNING = "läuft"
STATE_PAUSED = "pausiert"
STATE_DONE = "fertig"
STATE_CANCELLED = "abgebrochen"

SLOW_REASON = (
    "Warum so langsam? Viele Funkbefehle kurz hintereinander gelten im Forum als Auslöser für "
    "„Cube-Alzheimer“: Der Cube verliert dann alle Einstellungen und Anlernungen. Eine schnelle "
    "Wiederherstellung kann den Cube direkt wieder zum Absturz bringen. Deshalb sendet Home "
    "Assistant nur die Unterschiede, immer nur einen Befehl, wartet auf das OK des Cubes, macht "
    "30–60 Sekunden Pause und hält die Funkauslastung unter 30 %. Home Assistant darf "
    "währenddessen neu starten, die Wiederherstellung läuft danach weiter."
)


def _now_iso():
    return dt_util.now().isoformat(timespec="seconds")


class BackupManager:
    def __init__(self, coordinator) -> None:
        self.coordinator = coordinator
        self.hass = coordinator.hass
        entry_id = coordinator.entry.entry_id
        self._store = Store(self.hass, STORAGE_VERSION, f"{DOMAIN}.backups.{entry_id}")
        self.backups: list[dict] = []  # newest first
        self.job: dict | None = None
        self.suspicious: str | None = None
        self._task = None
        self._last_auto = None
        self._unreachable_since = None
        self._rejected_in_a_row = 0
        self.metadata_busy = False

    # --- persistence --------------------------------------------------------
    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.backups = [b for b in data.get("backups", []) if b.get("format") == BACKUP_FORMAT]
        self.job = data.get("job")

    def _save(self) -> None:
        self._store.async_delay_save(lambda: {"backups": self.backups, "job": self.job}, 1)

    def _changed(self) -> None:
        self._save()
        self.coordinator.async_update_listeners()

    # --- backups ------------------------------------------------------------
    def snapshot(self, reason: str) -> dict | None:
        cube = self.coordinator.cube
        if cube is None or not getattr(cube, "metadata_raw", None):
            return None
        info = {"serial": getattr(cube, "serial", None), "firmware": getattr(cube, "firmware_version", None)}
        return make_backup(cube.metadata_raw, dict(getattr(cube, "config_raw", {})), info,
                           created=_now_iso(), reason=reason)

    def get(self, backup_id: str) -> dict:
        for backup in self.backups:
            if backup["id"] == backup_id:
                return backup
        raise HomeAssistantError("Sicherung nicht gefunden")

    def _add(self, backup: dict) -> dict:
        self.backups.insert(0, backup)
        automatic = [b for b in self.backups if not b.get("keep")]
        manual = [b for b in self.backups if b.get("keep")]
        drop = {b["id"] for b in automatic[KEEP_AUTOMATIC:]} | {b["id"] for b in manual[KEEP_MANUAL:]}
        self.backups = [b for b in self.backups if b["id"] not in drop]
        self._changed()
        return backup

    def backup_now(self, reason: str = "manuell", keep: bool = True) -> dict:
        backup = self.snapshot(reason)
        if backup is None:
            raise HomeAssistantError("Noch keine vollständigen Daten vom Cube. Bitte kurz warten.")
        missing = missing_configs(backup)
        if missing:
            raise HomeAssistantError(
                "Vom Cube fehlen noch Konfigurationsdaten für " + ", ".join(missing)
                + ". Bitte kurz warten und erneut versuchen."
            )
        backup["keep"] = keep
        self.suspicious = None
        persistent_notification.async_dismiss(self.hass, self._suspicious_id)
        return self._add(backup)

    @property
    def _suspicious_id(self):
        return f"{DOMAIN}_backup_suspicious_{self.coordinator.entry.entry_id}"

    def check_auto(self) -> None:
        """After a poll: back up a changed configuration, confirm an unchanged one."""
        if self.running or self.metadata_busy or self.coordinator.relay_active:
            return
        backup = self.snapshot("Änderung")
        if backup is None or missing_configs(backup):
            return
        latest = self.backups[0] if self.backups else None
        now = time.time()
        if latest is not None and latest["fingerprint"] == backup["fingerprint"]:
            confirmed = latest.get("confirmed_ts", 0)
            if now - confirmed >= CONFIRM_EVERY:
                latest["confirmed"], latest["confirmed_ts"] = backup["created"], now
                self._save()
            return
        if latest is not None and len(backup["devices"]) < len(latest["devices"]):
            # Possibly Cube-Alzheimer: never replace good backups by this.
            if self.suspicious is None:
                self.suspicious = (
                    f"Der Cube meldet nur noch {len(backup['devices'])} statt {len(latest['devices'])} "
                    "Geräte. Automatische Sicherungen sind angehalten, damit die letzte gute Sicherung "
                    "erhalten bleibt."
                )
                persistent_notification.async_create(
                    self.hass,
                    self.suspicious + " Hat der Cube Einstellungen verloren (Cube-Alzheimer), hilft die "
                    "Seite „MAX! Cube“ → Sicherung. Wurden Geräte absichtlich entfernt, dort „Jetzt "
                    "sichern“ drücken.",
                    title="MAX! Cube: weniger Geräte als in der Sicherung",
                    notification_id=self._suspicious_id,
                )
                self.coordinator.async_update_listeners()
            return
        if self._last_auto is not None and now - self._last_auto < AUTO_BACKUP_MIN_GAP:
            return  # several changes in a row: one backup once it is calm
        self._last_auto = now
        backup["reason"] = "erste Sicherung" if latest is None else "Änderung"
        backup["confirmed"], backup["confirmed_ts"] = backup["created"], now
        self._add(backup)

    def delete(self, backup_id: str) -> None:
        if self.job and self.job.get("backup_id") == backup_id and self.running:
            raise HomeAssistantError("Diese Sicherung wird gerade zurückgespielt")
        self.backups = [b for b in self.backups if b["id"] != backup_id]
        self._changed()

    def set_keep(self, backup_id: str, keep: bool) -> None:
        self.get(backup_id)["keep"] = bool(keep)
        self._changed()

    def import_backup(self, data: dict) -> dict:
        if not isinstance(data, dict) or data.get("format") != BACKUP_FORMAT or not isinstance(data.get("devices"), dict):
            raise HomeAssistantError("Keine gültige Sicherungsdatei von MAX! Cube Evolution")
        for device in data["devices"].values():
            if not {"address", "serial", "type", "room_id", "name"} <= set(device):
                raise HomeAssistantError("Sicherungsdatei unvollständig")
        backup = dict(data)
        backup["reason"] = "hochgeladen"
        backup["keep"] = True
        backup.setdefault("created", _now_iso())
        backup["id"] = f"{backup['created']}-{backup.get('fingerprint', 'import')[:6]}-import"
        if any(b["id"] == backup["id"] for b in self.backups):
            raise HomeAssistantError("Diese Sicherung ist schon vorhanden")
        return self._add(backup)

    # --- restore: plan --------------------------------------------------------
    def current(self) -> dict:
        snap = self.snapshot("aktuell")
        if snap is None:
            raise HomeAssistantError("Noch keine Daten vom Cube. Bitte kurz warten.")
        return snap

    def preview(self, backup_id: str, addresses=None) -> dict:
        plan = plan_restore(self.get(backup_id), self.current(), addresses)
        telegrams = sum(len(telegrams_of(step)) for step in plan["steps"])
        plan["telegrams"] = telegrams
        plan["eta_seconds"] = self._eta(len(plan["steps"]), telegrams)
        plan["metadata_writable"] = self._metadata_check(self.get(backup_id))[0]
        plan["metadata_note"] = self._metadata_check(self.get(backup_id))[1]
        return plan

    # --- restore: job ---------------------------------------------------------
    @property
    def running(self) -> bool:
        return bool(self.job) and self.job["state"] == STATE_RUNNING

    @property
    def active(self) -> bool:
        return bool(self.job) and self.job["state"] in (STATE_RUNNING, STATE_PAUSED)

    def start_restore(self, backup_id: str, addresses=None) -> dict:
        if self.active:
            raise HomeAssistantError("Es läuft bereits eine Wiederherstellung")
        backup = self.get(backup_id)
        current = self.current()
        if not missing_configs(current):
            # The state before the restore, in case something goes wrong.
            try:
                self.backup_now("vor Wiederherstellung", keep=True)
            except HomeAssistantError:
                pass
        plan = plan_restore(backup, current, addresses)
        if not plan["steps"]:
            raise HomeAssistantError("Nichts zu tun: der Cube hat bereits den Stand der Sicherung")
        steps = []
        for index, step in enumerate(plan["steps"]):
            steps.append({**step, "id": index, "status": "wartet", "attempts": 0, "sent_ts": None, "error": None})
        self.job = {
            "backup_id": backup_id, "backup_created": backup["created"], "started": _now_iso(),
            "state": STATE_RUNNING, "pause_reason": None, "waiting": None, "steps": steps,
            "devices_at_start": len(current["devices"]), "next_ts": 0, "finished": None, "log": [],
        }
        self._rejected_in_a_row = 0
        self._log("Wiederherstellung gestartet: %d Schritte" % len(steps))
        self._changed()
        return self.job

    def pause(self, reason: str = "von Hand angehalten") -> None:
        if not self.running:
            return
        self.job["state"], self.job["pause_reason"] = STATE_PAUSED, reason
        self._log("Angehalten: " + reason)
        self._changed()

    def resume(self) -> None:
        if not self.job or self.job["state"] != STATE_PAUSED:
            return
        for step in self.job["steps"]:
            if step["status"] == "fehler":
                step["status"], step["attempts"], step["error"] = "wartet", 0, None
        self.job["state"], self.job["pause_reason"] = STATE_RUNNING, None
        self.job["devices_at_start"] = len((self.snapshot("aktuell") or {"devices": {}})["devices"]) or self.job["devices_at_start"]
        self._rejected_in_a_row = 0
        self._unreachable_since = None
        self._log("Fortgesetzt")
        self._changed()

    def cancel(self) -> None:
        if not self.job:
            return
        if self.active:
            self.job["state"], self.job["finished"] = STATE_CANCELLED, _now_iso()
            self._log("Abgebrochen")
        else:
            self.job = None
        self._changed()

    def _log(self, text: str) -> None:
        if self.job is not None:
            self.job["log"] = (self.job.get("log", []) + [f"{dt_util.now().strftime('%H:%M:%S')} {text}"])[-30:]

    def _eta(self, steps_left: int, telegrams_left: int) -> int:
        if not steps_left:
            return 0
        gap = (RESTORE_GAP_MIN + RESTORE_GAP_MAX) / 2
        by_gap = steps_left * gap + steps_left * VERIFY_AFTER_SECONDS / 4
        duty = self.coordinator.duty_cycle or 0
        needed = telegrams_left * COST_PER_TELEGRAM - max(0, RESTORE_DUTY_LIMIT - duty)
        by_budget = max(0, needed) / RESTORE_DUTY_LIMIT * 3600
        return int(max(by_gap, by_budget))

    def status(self) -> dict | None:
        job = self.job
        if not job:
            return None
        left = [s for s in job["steps"] if s["status"] in ("wartet", "gesendet")]
        unsent = [s for s in left if s["status"] == "wartet"]
        telegrams = sum(len(telegrams_of(s)) for s in unsent)
        done = sum(1 for s in job["steps"] if s["status"] == "fertig")
        return {
            "state": job["state"], "pause_reason": job["pause_reason"], "waiting": job.get("waiting"),
            "backup_created": job["backup_created"], "started": job["started"], "finished": job["finished"],
            "total": len(job["steps"]), "done": done,
            "failed": sum(1 for s in job["steps"] if s["status"] == "fehler"),
            "eta_seconds": self._eta(len(unsent), telegrams) if job["state"] == STATE_RUNNING else None,
            "steps": [{k: s.get(k) for k in ("id", "label", "title", "status", "attempts", "error")} for s in job["steps"]],
            "log": job.get("log", [])[-10:],
            "reason": SLOW_REASON,
        }

    # --- worker ---------------------------------------------------------------
    def start(self) -> None:
        if self._task is None:
            self._task = self.hass.async_create_background_task(self._run(), f"{DOMAIN}_restore")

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
                _LOGGER.exception("Wiederherstellung: unerwarteter Fehler")

    def _wait(self, reason: str | None) -> bool:
        if self.job.get("waiting") != reason:
            self.job["waiting"] = reason
            self.coordinator.async_update_listeners()
        return False

    def _warning_sign(self) -> str | None:
        co = self.coordinator
        if co.relay_active:
            return None
        if not co.last_update_success:
            if self._unreachable_since is None:
                self._unreachable_since = time.monotonic()
            elif time.monotonic() - self._unreachable_since >= UNREACHABLE_PAUSE_SECONDS:
                return "Der Cube ist seit über 10 Minuten nicht erreichbar."
            return None
        self._unreachable_since = None
        snap = self.snapshot("aktuell")
        if snap is not None and len(snap["devices"]) < self.job["devices_at_start"]:
            return (f"Der Cube meldet nur noch {len(snap['devices'])} statt {self.job['devices_at_start']} "
                    "Geräte (mögliche Cube-Alzheimer). Nichts mehr gesendet.")
        if co.free_memory_slots == 0:
            return "Der Cube meldet keinen freien Speicher mehr."
        if self._rejected_in_a_row >= MAX_REJECTED_IN_A_ROW:
            return f"Der Cube hat {MAX_REJECTED_IN_A_ROW} Befehle hintereinander verworfen."
        return None

    def _serial_of(self, address: str):
        for serial, device in (self.coordinator.data or {}).items():
            if str(getattr(device, "rf_address", "") or "").upper() == address:
                return serial
        return None

    async def process_one(self) -> bool:
        """One action of the restore if everything allows it; True if one happened."""
        if not self.running:
            return False
        co = self.coordinator
        warning = self._warning_sign()
        if warning:
            self.pause(warning)
            persistent_notification.async_create(
                self.hass, warning + " Die Wiederherstellung ist angehalten und kann auf der Seite "
                "„MAX! Cube“ → Sicherung fortgesetzt werden.",
                title="MAX! Cube: Wiederherstellung angehalten",
                notification_id=f"{DOMAIN}_restore_{co.entry.entry_id}",
            )
            return False
        if co.relay_active:
            return self._wait("Wartungsmodus aktiv: wartet, bis die MAX!-Software getrennt ist")
        if not co.last_update_success or co.cube is None:
            return self._wait("Cube gerade nicht erreichbar")
        if await self._verify_one():
            return True
        if time.time() < self.job.get("next_ts", 0):
            return self._wait("Pause zwischen zwei Befehlen")
        if co.duty_cycle is not None and co.duty_cycle >= RESTORE_DUTY_LIMIT:
            await co.async_refresh_duty_if_stale()
            return self._wait(f"Funkauslastung {co.duty_cycle} %: wartet, bis sie unter {RESTORE_DUTY_LIMIT} % liegt")
        step, reason = self._next_step()
        if step is None:
            if not any(s["status"] in ("wartet", "gesendet") for s in self.job["steps"]):
                self._finish()
                return True
            return self._wait(reason)
        await self._send(step)
        return True

    def _next_step(self):
        co = self.coordinator
        now = time.time()
        reason = "wartet auf die Prüfung der gesendeten Einstellungen"
        for step in self.job["steps"]:
            if step["status"] != "wartet" or step.get("not_before", 0) > now:
                continue
            serial = self._serial_of(step["address"])
            if serial is None:
                reason = f"{step['label']}: Gerät gerade nicht bekannt"
                continue
            category = co.status_category(serial)
            if category not in ("ok", "veraltet"):
                reason = f"{step['label']}: wartet, bis das Gerät sich meldet (Funkstatus {category})"
                continue
            if step["kind"] == "program" and co.room_lock_reason(serial):
                reason = f"{step['label']}: Raum gesperrt ({co.room_lock_reason(serial)})"
                continue
            return step, None
        return None, reason

    async def _send(self, step) -> None:
        co = self.coordinator
        serial = self._serial_of(step["address"])
        step["status"] = "wird gesendet"
        self.job["waiting"] = None
        co.async_update_listeners()
        rejected = None
        try:
            async with co._cube_io():
                for telegram in telegrams_of(step):
                    status = await self.hass.async_add_executor_job(co._io_send, telegram)
                    co._apply_command_status(status, f"Wiederherstellung: {step['title']}", serial)
                    if status is not None and status[1]:
                        rejected = co.last_command.get("hinweis") or "Cube hat den Befehl verworfen"
                        break
        except (HomeAssistantError, OSError) as exc:
            rejected = str(exc)
        self.job["next_ts"] = time.time() + random.uniform(RESTORE_GAP_MIN, RESTORE_GAP_MAX)
        if rejected:
            self._rejected_in_a_row += 1
            step["attempts"] += 1
            step["error"] = rejected
            step["not_before"] = time.time() + RETRY_SECONDS
            step["status"] = "fehler" if step["attempts"] >= MAX_ATTEMPTS else "wartet"
            self._log(f"{step['label']}, {step['title']}: verworfen ({rejected})")
            if step["status"] == "fehler":
                self.pause(f"{step['label']}: {step['title']} wurde {MAX_ATTEMPTS}-mal nicht angenommen.")
        else:
            self._rejected_in_a_row = 0
            step["status"], step["sent_ts"], step["error"] = "gesendet", time.time(), None
            self._log(f"{step['label']}, {step['title']}: gesendet, Cube OK")
        self._changed()

    async def _verify_one(self) -> bool:
        """Read back (c:, TCP only) one sent step whose wait time is over."""
        now = time.time()
        step = next((s for s in self.job["steps"] if s["status"] == "gesendet"
                     and now - (s["sent_ts"] or 0) >= VERIFY_AFTER_SECONDS), None)
        if step is None:
            return False
        co = self.coordinator
        addresses = step.get("check") or [step["address"]]
        try:
            async with co._cube_io():
                for address in addresses:
                    await self.hass.async_add_executor_job(co._io_read_config, int(address, 16))
        except (HomeAssistantError, OSError, RuntimeError, ValueError) as exc:
            step["sent_ts"] = now  # try reading again later
            self._log(f"{step['label']}: Prüfen nicht möglich ({exc}), später erneut")
            self._changed()
            return True
        current = self.snapshot("aktuell") or {"devices": {}}
        if step_done(step, current["devices"]):
            step["status"] = "fertig"
            self._log(f"{step['label']}, {step['title']}: geprüft, stimmt")
        else:
            step["attempts"] += 1
            if step["attempts"] >= MAX_ATTEMPTS:
                step["status"], step["error"] = "fehler", "Gerät hat die Einstellung nicht übernommen"
                self.pause(f"{step['label']}: {step['title']} kam nach {MAX_ATTEMPTS} Versuchen nicht an.")
            else:
                step["status"], step["not_before"] = "wartet", now + RETRY_SECONDS
                self._log(f"{step['label']}, {step['title']}: noch nicht übernommen, wird wiederholt")
        self._changed()
        return True

    def _finish(self) -> None:
        job = self.job
        job["state"], job["finished"], job["waiting"] = STATE_DONE, _now_iso(), None
        self._log("Wiederherstellung abgeschlossen")
        self._changed()
        persistent_notification.async_create(
            self.hass,
            f"Die Sicherung vom {job['backup_created'][:16].replace('T', ' ')} ist zurückgespielt "
            f"und geprüft ({len(job['steps'])} Schritte).",
            title="MAX! Cube: Wiederherstellung abgeschlossen",
            notification_id=f"{DOMAIN}_restore_{self.coordinator.entry.entry_id}",
        )

    # --- metadata (names, rooms): only on explicit request -----------------------
    def _metadata_check(self, backup: dict):
        if not backup.get("metadata"):
            return False, "Die Sicherung enthält keine Raum- und Gerätenamen."
        cube = self.coordinator.cube
        current_raw = getattr(cube, "metadata_raw", None) if cube is not None else None
        if current_raw is None:
            return False, "Noch keine Daten vom Cube."
        current = self.current()
        if set(current["devices"]) != set(backup["devices"]):
            return False, ("Im Cube sind andere Geräte angelernt als in der Sicherung. Namen und Räume "
                           "lassen sich nur zurückschreiben, wenn dieselben Geräte angelernt sind "
                           "(sonst Geräte zuerst mit der MAX!-Software neu anlernen).")
        if current.get("metadata") == backup["metadata"]:
            return False, "Namen und Räume stimmen bereits mit der Sicherung überein."
        return True, ("Schreibt Raum- und Gerätenamen der Sicherung in den Cube (nur Netzwerk, kein Funk). "
                      "Die Raumzuordnung per Funk ändert sich dadurch nicht.")

    async def async_write_metadata(self, backup_id: str) -> None:
        backup = self.get(backup_id)
        ok, note = self._metadata_check(backup)
        if not ok:
            raise HomeAssistantError(note)
        if self.running:
            raise HomeAssistantError("Bitte warten, bis die Wiederherstellung fertig ist")
        import base64
        requests = encode_metadata(base64.b64decode(backup["metadata"]))
        co = self.coordinator
        if not getattr(co.cube, "command_supported", False):
            raise HomeAssistantError("Mit dieser maxcube-api-Version nicht möglich")
        self.metadata_busy = True
        try:
            async with co._cube_io():
                acknowledged = await self.hass.async_add_executor_job(co.cube.write_metadata, requests)
                # M: data only comes with a new connection: one reconnect to check.
                await self.hass.async_add_executor_job(co._release_connection)
        finally:
            self.metadata_busy = False
        if not acknowledged:
            raise HomeAssistantError("Der Cube hat die Namen nicht bestätigt")
        await co.async_request_refresh()

