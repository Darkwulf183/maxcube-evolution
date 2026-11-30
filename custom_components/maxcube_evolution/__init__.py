"""MAX! Cube Evolution – UI-managed local polling integration."""
from datetime import timedelta
import asyncio
import base64
import time
from contextlib import asynccontextmanager
from .discovery import discover, reboot
import logging
from dataclasses import replace
from .protocol import (
    decode_c_line, decode_status_line, encode_boost, encode_config, encode_wakeup,
    RESET_ERROR, STATUS_NO_DATA, classify_status, encode_display,
    encode_set_time, encode_vacation, fetch_config, send_boost, send_config,
    exchange, send_telegram, send_wakeup,
)
from homeassistant.util import dt as dt_util
from .cube import EvolutionCube
from maxcube.device import MAX_DEVICE_MODE_AUTOMATIC
from .weekprogram import decode_program, to_editor
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.components import persistent_notification
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .const import (
    AUTO_REBOOT_DEFAULT_MINUTES, CLOCK_TOLERANCE_MINUTES, DEFAULT_INTERVAL, DOMAIN,
    DUTY_STALE_SECONDS, PENDING_TARGET_SECONDS, ROOM_LOCK_NOTIFY_MINUTES, SILENT_THERMOSTAT_MINUTES,
    SILENT_WINDOW_MINUTES,
    PLATFORMS, RADIO_DUTY_LIMIT,
)
from .migration import (
    async_migrate_core_entities, async_return_entities_to_core, format_result,
    format_return_result,
)
_LOGGER = logging.getLogger(__name__)

# Picture of a window contact for notifications, served from this integration.
WINDOW_CONTACT_IMAGE_URL = f"/{DOMAIN}/fensterkontakt.svg"
_STATIC_DIR = __import__("pathlib").Path(__file__).parent / "www"

class CubeCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, name=f"MAX! Cube {entry.data[CONF_HOST]}", update_interval=timedelta(seconds=entry.options.get("scan_interval", DEFAULT_INTERVAL)))
        self.entry = entry
        self.cube = None
        self.host = entry.data[CONF_HOST]
        self.parameter_cache = {}
        # Options this coordinator was started with; only a change of these
        # reloads the entry (not e.g. a new host remembered after discovery).
        self.loaded_options = dict(entry.options)
        self._io_lock = asyncio.Lock()
        self.duty_cycle = None
        # When duty_cycle was reported (monotonic / local time), from an H: line
        # or the S: answer to an own command.
        self._duty_mono = None
        self.duty_at = None
        self.free_memory_slots = None
        self.command_error = None
        # Details of the last own command and the Cube's answer to it.
        self.last_command = None
        # serial -> (status category, local time since when it has that category)
        self.status_since = {}
        # Stable identifier of the Cube device in the device registry.
        self.cube_device_id = entry.data.get("cube_serial") or entry.entry_id
        # Device registry id of the Cube device (set in async_setup_entry).
        self.cube_registry_id = None
        # Week programs: queue of days to send and days already sent.
        self.program_queue = None
        self.sent_programs = {}
        # Mode/target sent but not yet confirmed by the Cube:
        # serial -> (mode, target temperature or None, monotonic deadline)
        self.pending_targets = {}
        # Backups and the slow restore (restore.BackupManager).
        self.backups = None
        # Maintenance mode: Home Assistant relays the MAX! software to the Cube.
        self.relay = None
        self.relay_active = False
        # Reboot watchdog: last successful contact with the Cube (monotonic).
        self.last_success = time.monotonic()
        self.last_success_at = None
        self.last_auto_reboot = None
        self.auto_reboot_count = 0
        self._last_auto_reboot_mono = None
        self._clock_check_pending = False

    @property
    def core_migrated_at(self):
        """When the core entities were taken over (ISO time), or None."""
        return self.entry.data.get("core_migrated_at")

    # --- reboot watchdog ----------------------------------------------------
    @property
    def auto_reboot_enabled(self):
        return bool(self.entry.data.get("auto_reboot", False))

    @property
    def auto_reboot_minutes(self):
        return int(self.entry.data.get("auto_reboot_minutes", AUTO_REBOOT_DEFAULT_MINUTES))

    def async_configure_auto_reboot(self, enabled=None, minutes=None):
        """Store the watchdog settings in the entry data (no reload)."""
        data = dict(self.entry.data)
        if enabled is not None:
            data["auto_reboot"] = bool(enabled)
        if minutes is not None:
            data["auto_reboot_minutes"] = int(minutes)
        self.hass.config_entries.async_update_entry(self.entry, data=data)
        self.async_update_listeners()

    @property
    def unreachable_minutes(self):
        """Minutes since the last successful contact with the Cube."""
        return int((time.monotonic() - self.last_success) // 60)

    def _note_success(self):
        self.last_success = time.monotonic()
        self.last_success_at = dt_util.now()
        if self._clock_check_pending:
            self._clock_check_pending = False
            offset = self.clock_offset_minutes
            if offset is not None and abs(offset) > CLOCK_TOLERANCE_MINUTES:
                _LOGGER.warning("MAX! Cube: Uhr nach dem automatischen Neustart %s min daneben, wird gesetzt", offset)
                self.hass.async_create_task(self._auto_set_time())

    async def _auto_set_time(self):
        try:
            await self.async_set_time()
        except HomeAssistantError as exc:
            _LOGGER.warning("MAX! Cube: Uhrzeit nach Neustart nicht gesetzt: %s", exc)

    async def _maybe_auto_reboot(self):
        """Reboot the Cube over UDP when it has been unreachable for too long."""
        if not self.auto_reboot_enabled or self.relay_active:
            return False
        limit = self.auto_reboot_minutes * 60
        now = time.monotonic()
        if now - self.last_success < limit:
            return False
        if self._last_auto_reboot_mono is not None and now - self._last_auto_reboot_mono < limit:
            return False
        serial = self.entry.data.get("cube_serial") or getattr(self.cube, "serial", None)
        if not serial:
            return False
        minutes = int((now - self.last_success) // 60)
        _LOGGER.warning("MAX! Cube seit %s min nicht erreichbar, automatischer Neustart", minutes)
        try:
            await self.hass.async_add_executor_job(reboot, serial)
        except OSError as exc:
            _LOGGER.warning("MAX! Cube: automatischer Neustart fehlgeschlagen: %s", exc)
            return False
        self._last_auto_reboot_mono = now
        self.last_auto_reboot = dt_util.now()
        self.auto_reboot_count += 1
        self._clock_check_pending = True
        await self.hass.async_add_executor_job(self._drop_cube)
        persistent_notification.async_create(
            self.hass,
            f"Der MAX! Cube war {minutes} Minuten nicht erreichbar und wurde automatisch neu gestartet. "
            "Falls seine Uhr danach falsch geht, setzt Evolution sie selbst.",
            title="MAX! Cube neu gestartet",
            notification_id=f"{DOMAIN}_auto_reboot_{self.entry.entry_id}",
        )
        self.async_update_listeners()
        return True

    @asynccontextmanager
    async def _cube_io(self):
        """Exclusive Cube access for a command; refused while the software is relayed."""
        self._ensure_no_relay()
        async with self._io_lock:
            self._ensure_no_relay()
            # Commands go over the open connection (see _io_send), like in the
            # core integration and the original MAX! software.
            yield

    def _ensure_no_relay(self):
        if self.relay_active:
            raise HomeAssistantError(
                "Wartungsmodus: Die MAX!-Software ist gerade über Home Assistant mit dem Cube "
                "verbunden. Befehle sind erst nach dem Trennen wieder möglich."
            )

    @property
    def maintenance_on(self):
        return self.relay is not None and self.relay.running

    async def async_set_maintenance(self, on):
        """Switch maintenance mode (HA as relay for the MAX! software) on or off."""
        if on and not self.maintenance_on:
            from .maintenance import MaintenanceRelay
            relay = MaintenanceRelay(self)
            try:
                await relay.start()
            except OSError as exc:
                await relay.stop()
                raise HomeAssistantError(f"Wartungsmodus konnte nicht starten: {exc}") from exc
            self.relay = relay
        elif not on and self.relay is not None:
            relay, self.relay = self.relay, None
            await relay.stop()
        self.async_update_listeners()

    async def async_begin_relay(self):
        """A relayed session starts: finish own Cube I/O and pause it."""
        async with self._io_lock:
            self.relay_active = True
            await self.hass.async_add_executor_job(self._release_connection)

    async def async_end_relay(self):
        self.relay_active = False
        self.async_update_listeners()
        await self.async_request_refresh()

    def read_along(self, line):
        """Apply a line the Cube sent to the relayed MAX! software."""
        if not line or len(line) < 2 or line[1] != ":":
            return
        kind, arg = line[0], line[2:]
        if kind == "S":
            self._apply_command_status(decode_status_line(line), "Befehl der MAX!-Software (Wartungsmodus)")
            return
        cube = self.cube
        if cube is None:
            return
        parser = {"H": cube.parse_h_message, "M": cube.parse_m_message,
                  "C": cube.parse_c_message, "L": cube.parse_l_message}.get(kind)
        if parser is None:
            return
        try:
            parser(arg)
        except Exception:  # noqa: BLE001 - a foreign line must never break the relay
            _LOGGER.debug("Wartungsmodus: Zeile nicht auswertbar: %s", line[:80], exc_info=True)
            return
        if kind in ("H", "L"):
            if getattr(cube, "duty_cycle", None) is not None:
                self.duty_cycle = cube.duty_cycle
                self.free_memory_slots = cube.free_memory_slots
            data = {device.serial: device for device in cube.devices if device.serial}
            self._track_status(data)
            self.last_success = time.monotonic()
            self.async_set_updated_data(data)

    def _take_greeting_duty(self):
        """Duty cycle and free slots from an H: line newer than the last S: answer."""
        cube = self.cube
        received = getattr(cube, "h_received", None)
        if getattr(cube, "duty_cycle", None) is None:
            return
        if received is None:
            if self._duty_mono is not None:
                return  # test doubles / old data: keep the newer S: value
            received = time.monotonic()
        if self._duty_mono is None or received > self._duty_mono:
            self.duty_cycle = cube.duty_cycle
            self.free_memory_slots = cube.free_memory_slots
            self._duty_mono = received
            self.duty_at = dt_util.now()

    def duty_age_seconds(self):
        return None if self._duty_mono is None else time.monotonic() - self._duty_mono

    async def async_refresh_duty_if_stale(self, max_age=DUTY_STALE_SECONDS):
        """One reconnect for a fresh H: line, only when a waiting queue needs it.

        Without own commands the duty cycle is not reported again, so a queue
        waiting for it to drop would wait forever.
        """
        age = self.duty_age_seconds()
        if self.relay_active or self.cube is None or (age is not None and age < max_age):
            return False
        async with self._cube_io():
            await self.hass.async_add_executor_job(self._release_connection)
        await self.async_request_refresh()
        return True

    def _io_send(self, telegram, fallback=None, reply_cmd="S", timeout=5.0):
        """Send one request (executor); returns the S: status or None.

        Uses the open connection. Only without one (or with an old
        maxcube-api) a short connection of its own is used.
        """
        cube = self.cube
        if cube is not None and getattr(cube, "command_supported", False):
            reply = cube.command(telegram, reply_cmd, timeout)
            if reply is None or reply_cmd != "S":
                return None
            return decode_status_line("S:" + reply)
        sender = fallback or send_telegram
        return sender(self.host, self.entry.data[CONF_PORT], telegram)

    def _io_fetch_config(self, address):
        """c: for one device (executor), over the open connection if possible."""
        cube = self.cube
        if cube is not None and getattr(cube, "command_supported", False):
            line = cube.read_config(address)
            if line is not None:
                parsed = decode_c_line(line, address)
                if parsed is not None:
                    return parsed
            raise RuntimeError("No complete thermostat configuration returned by Cube")
        return fetch_config(self.host, self.entry.data[CONF_PORT], address)

    def _io_read_config(self, address):
        """Fresh C: data of one device into cube.config_raw (executor, TCP only)."""
        cube = self.cube
        if cube is None:
            raise HomeAssistantError("Cube nicht verbunden")
        if getattr(cube, "command_supported", False):
            if cube.read_config(address) is None:
                raise HomeAssistantError("Der Cube hat keine Konfiguration geliefert")
            return
        lines = exchange(self.host, self.entry.data[CONF_PORT], f"c:{address:06x}\r\n".encode("ascii"), address)
        line = next((l for l in lines if l.lower().startswith(f"c:{address:06x},")), None)
        if line is None:
            raise HomeAssistantError("Der Cube hat keine Konfiguration geliefert")
        cube.parse_c_message(line[2:])

    def _io_send_config(self, config, family):
        cube = self.cube
        if cube is not None and getattr(cube, "command_supported", False):
            return self._io_send(encode_config(config, family))
        return send_config(self.host, self.entry.data[CONF_PORT], config, family)

    def _release_connection(self):
        """Close the open maxcube-api TCP connection, e.g. before own short-lived
        connections (c:/s:/z: telegrams) or a relayed session."""
        if self.cube is None:
            return
        try:
            self.cube.disconnect()
        except (OSError, TimeoutError, AttributeError):
            pass

    def _sync_update(self):
        try:
            now = time.monotonic()
            if self.cube is None:
                # The constructor connects and reads the full H/M/C/L greeting;
                # the connection then stays open like in the core integration
                # and the original MAX! software.
                self.cube = EvolutionCube(self.host, self.entry.data[CONF_PORT])
                self.cube.use_persistent_connection = True
            else:
                # Only l: over the open connection; no periodic reconnects
                # (frequent reconnects are blamed for "Cube-Alzheimer").
                self.cube.update()
            self._take_greeting_duty()
            return {device.serial: device for device in self.cube.devices if device.serial}
        except (TimeoutError, ConnectionRefusedError) as exc:
            self._drop_cube()
            raise UpdateFailed(
                "Keine Verbindung zum MAX! Cube (%s). Der Cube nimmt nur sehr wenige "
                "Verbindungen gleichzeitig an: Läuft noch ein anderes Programm mit "
                "Verbindung zum Cube, z. B. MAX! Home Automation, die MAX!-Software, "
                "die Core-Integration maxcube oder eine zweite Home-Assistant-Instanz?"
                % ("Zeitüberschreitung" if isinstance(exc, TimeoutError) else "abgelehnt")
            ) from exc
        except (OSError, ConnectionError) as exc:
            if self.cube is not None:
                try:
                    self.cube.disconnect()
                except (OSError, TimeoutError):
                    pass
            self.cube = None
            raise UpdateFailed(f"Cube communication failed: {exc}") from exc

    async def _async_update_data(self):
        if self.relay_active:
            # The MAX! software is relayed; its traffic keeps the data current.
            return self.data or {}
        try:
            result = await self._poll()
        except UpdateFailed:
            await self._maybe_auto_reboot()
            raise
        self._note_success()
        if self.backups is not None:
            try:
                self.backups.check_auto()
            except Exception:  # noqa: BLE001 - a backup must never break the update
                _LOGGER.exception("Automatische Sicherung fehlgeschlagen")
        return result

    async def _poll(self):
        async with self._io_lock:
            try:
                result = await self.hass.async_add_executor_job(self._sync_update)
                self._apply_pending(result)
                self._track_status(result)
                return result
            except UpdateFailed:
                # Discovery is a recovery path for DHCP changes, not every poll.
                serial = self.entry.data.get("cube_serial")
                if serial:
                    try:
                        devices = await self.hass.async_add_executor_job(discover)
                        match = next((d for d in devices if d.serial == serial), None)
                        if match and match.host != self.host:
                            self.host = match.host
                            result = await self.hass.async_add_executor_job(self._sync_update)
                            # Remember the new address beyond the next restart.
                            _LOGGER.info("MAX! Cube %s found at new address %s", serial, match.host)
                            self.hass.config_entries.async_update_entry(
                                self.entry, data={**self.entry.data, CONF_HOST: match.host}
                            )
                            return result
                    except OSError:
                        pass
                raise

    def _drop_cube(self):
        if self.cube is not None:
            try:
                self.cube.disconnect()
            except (OSError, TimeoutError):
                pass
        self.cube = None

    def _apply_pending(self, data):
        """Show a sent mode/temperature until the Cube's L: data confirm it.

        Right after a command the Cube still reports the old state (the
        thermostat has not answered yet), which made the display jump back
        until the next poll.
        """
        now = time.monotonic()
        for serial, (mode, target, deadline) in list(self.pending_targets.items()):
            device = (data or {}).get(serial)
            if device is None or now >= deadline:
                self.pending_targets.pop(serial, None)
                continue
            confirmed = device.mode == mode and (
                target is None or device.target_temperature is None
                or abs(float(device.target_temperature) - target) < 0.01
            )
            if confirmed:
                self.pending_targets.pop(serial, None)
                continue
            device.mode = mode
            if target is not None:
                device.target_temperature = target

    def _track_status(self, data):
        now = dt_util.now()
        for serial in data or {}:
            category = self.status_category(serial, data)
            previous = self.status_since.get(serial)
            if previous is None or previous[0] != category:
                self.status_since[serial] = (category, now)

    def status_category(self, serial, data=None):
        device = (data if data is not None else self.data or {}).get(serial)
        if device is None or self.cube is None or not hasattr(self.cube, "status_of"):
            return STATUS_NO_DATA
        return classify_status(self.cube.status_of(device))

    def radio_overview(self):
        """Central overview of all devices, grouped like MAX! Home Automation."""
        groups = {}
        battery_low = []
        for serial in sorted(self.data or {}):
            label = self.device_label(serial)
            groups.setdefault(self.status_category(serial), []).append(label)
            status = self.device_status(serial)
            if status is not None and status.battery_low:
                battery_low.append(label)
        return groups, battery_low

    @property
    def cube_time(self):
        """Cube clock now: the last H: time plus the time passed since then."""
        value = getattr(self.cube, "cube_time", None)
        received = getattr(self.cube, "cube_time_received", None)
        if value is None or received is None:
            return value
        return value + timedelta(seconds=time.monotonic() - received)

    @property
    def clock_offset_minutes(self):
        cube_time = self.cube_time
        if cube_time is None:
            return None
        local = dt_util.now().replace(tzinfo=None, second=0, microsecond=0)
        return round((cube_time - local).total_seconds() / 60)

    @property
    def unknown_addresses(self):
        return list(getattr(self.cube, "unknown_addresses", []) or [])

    async def async_set_time(self):
        """Set the Cube's clock to Home Assistant's local time (v:, Kazakov's Set_Time)."""
        local_now = dt_util.now().replace(tzinfo=None, microsecond=0)
        telegram = encode_set_time(local_now)
        async with self._cube_io():
            try:
                status = await self.hass.async_add_executor_job(self._io_send, telegram, None, "S", 2.0)
            except OSError as exc:
                raise HomeAssistantError(f"Uhrzeit setzen fehlgeschlagen: {exc}") from exc
            if status is not None and status[1]:
                self._finish_command(status, "Uhrzeit setzen")
            # The Cube reports its clock only when a connection opens and we do
            # not reconnect for that: take over the time just set.
            if self.cube is not None:
                self.cube.cube_time = local_now
                self.cube.cube_time_received = time.monotonic()
        self.async_update_listeners()
        await self.async_request_refresh()

    @property
    def cube_time_read_at(self):
        """Local time when the Cube's clock was last read or set."""
        received = getattr(self.cube, "cube_time_received", None)
        if received is None:
            return None
        return dt_util.now() - timedelta(seconds=time.monotonic() - received)

    def _sync_set(self, serial, temperature, mode):
        if self.cube is None:
            raise HomeAssistantError(
                "MAX! Cube is currently not connected; try again after the next update"
            )
        device = (self.data or {}).get(serial)
        if device is None:
            raise HomeAssistantError(f"MAX! device {serial} is unknown")
        if not getattr(self.cube, "command_supported", False):
            result = self.cube.set_temperature_mode(device, temperature, mode)
            if result is False:
                raise HomeAssistantError("Cube did not confirm the command")
            return None
        # Same telegram as maxcube-api's set_temperature_mode, but sent once:
        # maxcube-api repeats a refused command for up to 30 seconds.
        if mode is None:
            mode = device.mode
        if temperature is None:
            temperature = 0 if mode == MAX_DEVICE_MODE_AUTOMATIC else device.target_temperature
        address = self._rf_address(serial)
        value = int(float(temperature) * 2) + (int(mode) << 6)
        packet = (bytes.fromhex("000440000000") + address.to_bytes(3, "big")
                  + bytes((int(device.room_id), value & 0xFF)))
        status = self._io_send(b"s:" + base64.b64encode(packet) + b"\r\n")
        if status is None or not status[1]:
            device.mode = mode
            target = None
            if temperature and float(temperature) > 0:
                target = device.target_temperature = int(float(temperature) * 2) / 2.0
            self.pending_targets[serial] = (mode, target, time.monotonic() + PENDING_TARGET_SECONDS)
        return status

    def device_status(self, serial):
        """Status bits of the Cube's L: response for one device, or None."""
        device = (self.data or {}).get(serial)
        if device is None or self.cube is None or not hasattr(self.cube, "status_of"):
            return None
        return self.cube.status_of(device)

    def device_label(self, serial):
        device = (self.data or {}).get(serial)
        if device is None:
            return serial
        room = self.cube.room_by_id(device.room_id) if self.cube is not None else None
        return f"{room.name} {device.name}" if room else (device.name or serial)

    def _ensure_radio_budget(self):
        if self.duty_cycle is not None and self.duty_cycle >= RADIO_DUTY_LIMIT:
            raise HomeAssistantError(
                f"Funkauslastung des Cubes liegt bei {self.duty_cycle} %. "
                "Bitte warten, bis sie gesunken ist, und dann erneut versuchen."
            )

    def _rf_address(self, serial):
        dev = self.data[serial]
        address = getattr(dev, "rf_address", None)
        if address is None:
            raise HomeAssistantError("Gerät hat keine Funkadresse")
        return int(address.replace(":", ""), 16) if isinstance(address, str) else int(address)

    async def async_load_parameters(self, serial):
        """One explicit configuration read, requested by the device button."""
        address = self._rf_address(serial)
        async with self._cube_io():
            config = await self.hass.async_add_executor_job(self._io_fetch_config, address)
            self.parameter_cache[serial] = config
        self.async_update_listeners()

    async def async_reconnect(self):
        async with self._cube_io():
            if self.cube:
                await self.hass.async_add_executor_job(self.cube.disconnect)
            self.cube = None
        await self.async_request_refresh()

    async def async_reboot(self):
        serial = self.entry.data.get("cube_serial") or getattr(self.cube, "serial", None)
        if not serial:
            raise HomeAssistantError("Seriennummer des Cubes unbekannt, Neustart nicht möglich")
        async with self._cube_io():
            await self.hass.async_add_executor_job(reboot, serial)
            if self.cube:
                await self.hass.async_add_executor_job(self.cube.disconnect)
            self.cube = None

    def _apply_command_status(self, status, what=None, serial=None):
        if status is None:
            return
        self.duty_cycle, error, self.free_memory_slots = status
        self._duty_mono = time.monotonic()
        self.duty_at = dt_util.now()
        # Keep a reported command error until a later S response confirms success.
        self.command_error = error
        if what is not None:
            self.last_command = {
                "befehl": what,
                "geraet": self.device_label(serial) if serial else None,
                "zeit": dt_util.now().isoformat(timespec="seconds"),
                "ergebnis": "Fehler" if error else "OK",
                "funkauslastung": self.duty_cycle,
                "hinweis": self._command_error_hint(serial) if error else None,
            }
        self.async_update_listeners()

    # --- week programs ------------------------------------------------------
    def room_thermostat(self, room_id):
        """Serial of a thermostat in the room (wall thermostat first), or None."""
        candidates = [
            (0 if device.is_wallthermostat() else 1, serial)
            for serial, device in (self.data or {}).items()
            if getattr(device, "room_id", None) == room_id
            and (device.is_thermostat() or device.is_wallthermostat())
        ]
        return min(candidates)[1] if candidates else None

    def remember_program(self, room_id, day, points):
        """Program just sent; shown until the Cube's own data confirms it."""
        self.sent_programs.setdefault(room_id, {})[day] = list(points)

    def room_program(self, room_id):
        """Week program of a room as {day: [(until, temp), ...]} or None."""
        serial = self.room_thermostat(room_id)
        if serial is None or self.cube is None:
            return None
        address = str(getattr(self.data[serial], "rf_address", "") or "").upper()
        raw = getattr(self.cube, "config_raw", {}).get(address)
        program = decode_program(raw) if raw else None
        sent = self.sent_programs.get(room_id, {})
        if program is not None:
            for day, points in list(sent.items()):
                if program.get(day) == points:
                    sent.pop(day)  # the Cube has it now
                else:
                    program[day] = points
        elif sent:
            program = dict(sent)
        return program

    def rooms_overview(self):
        """Rooms with thermostats for the week program editor."""
        rooms = {}
        for serial, device in (self.data or {}).items():
            room_id = getattr(device, "room_id", None)
            if room_id is None or not (device.is_thermostat() or device.is_wallthermostat()):
                continue
            entry = rooms.setdefault(room_id, {"id": room_id, "devices": []})
            entry["devices"].append(self.device_label(serial))
        result = []
        for room_id, entry in sorted(rooms.items()):
            room = self.cube.room_by_id(room_id) if self.cube is not None else None
            serial = self.room_thermostat(room_id)
            program = self.room_program(room_id)
            result.append({
                **entry,
                "name": room.name if room else f"Raum {room_id}",
                "program": {day: to_editor(points) for day, points in program.items()} if program else None,
                "pending": self.program_queue.pending(room_id) if self.program_queue else {},
                "locked": self.room_lock_reason(serial) if serial else None,
            })
        return result

    def silent_devices(self):
        """Devices without data for too long: (label, minutes, kind).

        Thermostats report every few minutes, so one hour without data means a
        real problem; window contacts only report on change, so 24 hours.
        """
        now = dt_util.now()
        result = []
        for serial, device in (self.data or {}).items():
            entry = self.status_since.get(serial)
            if entry is None or entry[0] != STATUS_NO_DATA:
                continue
            minutes = int((now - entry[1]).total_seconds() // 60)
            is_window = callable(getattr(device, "is_windowshutter", None)) and device.is_windowshutter()
            limit = SILENT_WINDOW_MINUTES if is_window else SILENT_THERMOSTAT_MINUTES
            if minutes >= limit:
                result.append((self.device_label(serial), minutes, "fenster" if is_window else "thermostat"))
        return sorted(result)

    def room_lock_reason(self, serial):
        """Why the room of `serial` is locked for temperature commands, or None.

        Like the eQ-3 MAX! software (roomHasOpenWindows /
        roomHasNotInitializedWindows): while a window of the room is open, or a
        window contact has not reported since the Cube started (unknown whether
        it is open), temperature, mode, boost and vacation commands are not sent.
        """
        device = (self.data or {}).get(serial)
        room_id = getattr(device, "room_id", None)
        if room_id is None or self.cube is None:
            return None
        silent, open_windows = [], []
        for other_serial, other in (self.data or {}).items():
            if getattr(other, "room_id", None) != room_id:
                continue
            if not (callable(getattr(other, "is_windowshutter", None)) and other.is_windowshutter()):
                continue
            if self.status_category(other_serial) == STATUS_NO_DATA:
                silent.append(self.device_label(other_serial))
            elif getattr(other, "is_open", False):
                open_windows.append(self.device_label(other_serial))
        if open_windows:
            return (
                "Fenster offen: " + ", ".join(open_windows)
                + ". Nach dem Schließen ist der Raum wieder frei."
            )
        if silent:
            return (
                "Fensterkontakt ohne Daten seit dem Cube-Neustart: " + ", ".join(silent)
                + ". Fenster einmal öffnen und wieder schließen, dann meldet sich der Kontakt und "
                "der Raum ist wieder frei. Meldet er sich nicht, Batterien prüfen."
            )
        return None

    def _silent_windows_in_room(self, serial):
        """(serial, label, minutes without data) of silent window contacts in the room."""
        device = (self.data or {}).get(serial)
        room_id = getattr(device, "room_id", None)
        if room_id is None or self.cube is None:
            return []
        now = dt_util.now()
        result = []
        for other_serial, other in (self.data or {}).items():
            if getattr(other, "room_id", None) != room_id:
                continue
            if not (callable(getattr(other, "is_windowshutter", None)) and other.is_windowshutter()):
                continue
            if self.status_category(other_serial) != STATUS_NO_DATA:
                continue
            since = (self.status_since.get(other_serial) or (None, now))[1]
            minutes = int((now - since).total_seconds() // 60)
            result.append((other_serial, self.device_label(other_serial), minutes))
        return result

    def _notify_long_room_lock(self, serial, what):
        """Ask for a button press on window contacts silent for hours."""
        long_silent = [
            (label, minutes) for _, label, minutes in self._silent_windows_in_room(serial)
            if minutes >= ROOM_LOCK_NOTIFY_MINUTES
        ]
        if not long_silent:
            return
        device = (self.data or {}).get(serial)
        room = self.cube.room_by_id(device.room_id) if self.cube is not None else None
        room_name = room.name if room else self.device_label(serial)
        contacts = "\n".join(f"- {label} (seit {minutes // 60} h ohne Meldung)" for label, minutes in long_silent)
        persistent_notification.async_create(
            self.hass,
            f"Im Raum **{room_name}** wurde versucht, „{what}“ zu senden, aber der Raum ist gesperrt, "
            f"weil sich ein Fensterkontakt seit über {ROOM_LOCK_NOTIFY_MINUTES // 60} Stunden nicht "
            f"gemeldet hat:\n\n{contacts}\n\n"
            f"![Fensterkontakt]({WINDOW_CONTACT_IMAGE_URL})\n\n"
            "**Bitte das Fenster einmal öffnen und wieder schließen.** Die LED am Fensterkontakt "
            "blinkt dabei einmal, und der Raum ist danach wieder frei.\n\n"
            "Meldet sich der Kontakt auch dann nicht (keine LED, Raum bleibt gesperrt), "
            "**die Batterien prüfen** (2× AAA). Fensterkontakte lassen sich nicht aus der Ferne "
            "aufwecken, sie senden nur beim Öffnen und Schließen.",
            title=f"MAX! Cube: Raum {room_name} gesperrt",
            notification_id=f"{DOMAIN}_room_lock_{self.entry.entry_id}_{device.room_id}",
        )

    def _ensure_room_free(self, serial, what):
        reason = self.room_lock_reason(serial)
        if reason:
            self._notify_long_room_lock(serial, what)
            raise HomeAssistantError(
                f"„{what}“ für {self.device_label(serial)} nicht gesendet: Raum gesperrt wie in der "
                f"MAX!-Software. {reason}"
            )

    def _room_devices_without_data(self, serial):
        """Labels of devices in the room of `serial` that have not reported yet."""
        device = (self.data or {}).get(serial) if serial else None
        room_id = getattr(device, "room_id", None)
        if room_id is None or self.cube is None:
            return []
        return [
            self.device_label(other_serial)
            for other_serial, other in (self.data or {}).items()
            if getattr(other, "room_id", None) == room_id
            and self.status_category(other_serial) == STATUS_NO_DATA
        ]

    def _command_error_hint(self, serial):
        waiting = self._room_devices_without_data(serial)
        if waiting:
            return (
                "Im Raum haben sich seit dem letzten Cube-Neustart noch nicht alle Geräte gemeldet ("
                + ", ".join(waiting)
                + "). Warten, bis ihr Funkstatus „OK“ zeigt, dann erneut versuchen."
            )
        if self.duty_cycle is not None and self.duty_cycle >= 50:
            return f"Die Funkauslastung ist hoch ({self.duty_cycle} %). Etwas warten und erneut versuchen."
        return "Funkverbindung des Geräts prüfen (Funkstatus) oder später erneut versuchen."

    def _finish_command(self, status, what, serial=None):
        """Record the Cube's S: answer for a command and raise on its error flag."""
        self._apply_command_status(status, what, serial)
        if status is not None and status[1]:
            target = f" für {self.device_label(serial)}" if serial else ""
            raise HomeAssistantError(
                f"Der Cube hat „{what}“{target} verworfen. {self.last_command['hinweis']}"
            )

    async def async_write_parameter(self, serial, key, value, family):
        """Read before write to preserve fields; read once after to verify."""
        address = self._rf_address(serial)
        if serial not in self.parameter_cache:
            raise HomeAssistantError("Bitte zuerst „Konfiguration laden“ drücken")
        if self.parameter_cache[serial].is_wall and family != "temperature":
            raise HomeAssistantError("Wandthermostate haben keine Ventil-Einstellungen")
        self._ensure_radio_budget()
        if key == 'boost_duration' and value not in (0, 5, 10, 15, 20, 25, 30, 60):
            raise ValueError('Unsupported boost duration')
        converted = int(value) if key in (
            'max_valve_position', 'valve_offset', 'boost_valve_position',
            'boost_duration', 'window_open_duration') else float(value)
        async with self._cube_io():
            host, port = self.host, self.entry.data[CONF_PORT]
            fresh = await self.hass.async_add_executor_job(self._io_fetch_config, address)
            updated = replace(fresh, **{key: converted})
            status = await self.hass.async_add_executor_job(self._io_send_config, updated, family)
            self._finish_command(status, f"Parameter schreiben ({key})", serial)
            try:
                verified = await self.hass.async_add_executor_job(self._io_fetch_config, address)
            except (OSError, ValueError, RuntimeError) as exc:
                self.parameter_cache.pop(serial, None)
                self.async_update_listeners()
                raise HomeAssistantError("Gesendet, aber die Kontrolle durch erneutes Lesen ist fehlgeschlagen") from exc
            self.parameter_cache[serial] = verified
        self.async_update_listeners()
        actual = getattr(verified, key)
        if abs(float(actual) - float(converted)) > 0.01:
            raise HomeAssistantError(
                f"Cube meldet für {key} einen anderen Wert: gewünscht {converted}, gelesen {actual}"
            )

    async def async_boost(self, serial):
        """Send the dedicated MAX! Boost telegram without a temperature value."""
        dev = self.data[serial]
        address = getattr(dev, "rf_address", None)
        room_id = getattr(dev, "room_id", None)
        if address is None or room_id is None:
            raise HomeAssistantError("Funkadresse oder Raum des Thermostats unbekannt")
        if isinstance(address, str):
            address = int(address.replace(":", ""), 16)
        self._ensure_room_free(serial, "Boost")
        self._ensure_radio_budget()
        # Thermostats ignore a boost telegram without a setpoint, so send the current one.
        temperature = getattr(dev, "target_temperature", None)
        if temperature is None or not 0 < float(temperature) <= 31.5:
            temperature = getattr(dev, "comfort_temperature", None) or 21.0
        async with self._cube_io():
            status = await self.hass.async_add_executor_job(
                self._io_send,
                encode_boost(int(address), int(room_id), float(temperature)),
                lambda host, port, _t: send_boost(host, port, int(address), int(room_id), float(temperature)),
            )
            self._finish_command(status, "Boost", serial)
        await self.async_request_refresh()

    async def async_resend_config(self, serial):
        """Send the configuration stored in the Cube to the thermostat again.

        Brings a thermostat that is out of sync back to the Cube's state, like
        "send to device" in the MAX! software. Reads the stored configuration
        (c:, TCP only) and sends the temperature and the valve telegram (two
        radio commands).
        """
        device = (self.data or {}).get(serial)
        if device is None or not (device.is_thermostat() or device.is_wallthermostat()):
            raise HomeAssistantError("Nur für Heizkörper- und Wandthermostate möglich")
        address = self._rf_address(serial)
        self._ensure_radio_budget()
        host, port = self.host, self.entry.data[CONF_PORT]
        async with self._cube_io():
            try:
                config = await self.hass.async_add_executor_job(self._io_fetch_config, address)
            except (OSError, ValueError, RuntimeError) as exc:
                raise HomeAssistantError(f"Konfiguration konnte nicht vom Cube gelesen werden: {exc}") from exc
            families = ("temperature",) if config.is_wall else ("temperature", "valve")
            for family in families:
                try:
                    status = await self.hass.async_add_executor_job(self._io_send_config, config, family)
                except (OSError, ValueError) as exc:
                    raise HomeAssistantError(f"Senden fehlgeschlagen ({family}): {exc}") from exc
                self._finish_command(status, f"Konfiguration senden ({family})", serial)
            self.parameter_cache[serial] = config
        self.async_update_listeners()
        await self.async_request_refresh()

    async def async_wakeup(self, serial):
        """Ask the Cube to wake one device up (z: command, one radio burst)."""
        address = self._rf_address(serial)
        self._ensure_radio_budget()
        async with self._cube_io():
            try:
                status = await self.hass.async_add_executor_job(
                    self._io_send, encode_wakeup(address),
                    lambda host, port, _t: send_wakeup(host, port, address),
                )
            except (OSError, ValueError) as exc:
                raise HomeAssistantError(f"Aufwecken fehlgeschlagen: {exc}") from exc
            self._finish_command(status, "Aufwecken", serial)
        await self.async_request_refresh()

    async def _async_send(self, telegram, what, serial=None):
        """Send one radio telegram with duty check and S: status handling."""
        self._ensure_radio_budget()
        async with self._cube_io():
            try:
                status = await self.hass.async_add_executor_job(self._io_send, telegram)
            except (OSError, ValueError) as exc:
                raise HomeAssistantError(f"{what} fehlgeschlagen: {exc}") from exc
            self._finish_command(status, what, serial)
        await self.async_request_refresh()

    def _target(self, serial, allowed):
        device = (self.data or {}).get(serial)
        if device is None or not allowed(device):
            raise HomeAssistantError("Für dieses Gerät nicht möglich")
        if getattr(device, "room_id", None) is None:
            raise HomeAssistantError("Raum des Geräts unbekannt")
        return self._rf_address(serial), int(device.room_id)

    async def async_set_display(self, serial, show_actual):
        """Wall thermostat display: actual temperature or set temperature."""
        address, room = self._target(serial, lambda d: d.is_wallthermostat())
        await self._async_send(encode_display(address, room, show_actual), "Anzeige umschalten", serial)

    async def async_set_vacation(self, serial, temperature, until):
        """Vacation mode with end time (Cube local time), via the room's wall thermostat."""
        self._target(serial, lambda d: d.is_thermostat() or d.is_wallthermostat())
        address, room = self._target(self.room_leader(serial), lambda d: d.is_thermostat() or d.is_wallthermostat())
        self._ensure_room_free(serial, "Urlaubsmodus")
        try:
            telegram = encode_vacation(address, room, temperature, until)
        except ValueError as exc:
            raise HomeAssistantError(str(exc)) from exc
        await self._async_send(telegram, "Urlaubsmodus setzen", serial)

    async def async_reset_error(self):
        """Reset the Cube's error state (r:, no radio command)."""
        async with self._cube_io():
            try:
                status = await self.hass.async_add_executor_job(self._io_send, RESET_ERROR, None, "S", 3.0)
            except OSError as exc:
                raise HomeAssistantError(f"Fehler zurücksetzen fehlgeschlagen: {exc}") from exc
        if status is not None:
            self._apply_command_status(status, "Fehler zurücksetzen")
        else:
            self.command_error = None
            self.async_update_listeners()
        await self.async_request_refresh()

    async def async_migrate_core(self):
        """Take over orphaned entities of the core integration "maxcube" (once)."""
        if self.core_migrated_at:
            raise HomeAssistantError(
                f"Die Entitäten der Core-Integration wurden bereits am {self.core_migrated_at[:10]} übernommen."
            )
        result = await async_migrate_core_entities(
            self.hass, self.entry.entry_id, set(self.data or {})
        )
        if result.migrated:
            self.hass.config_entries.async_update_entry(
                self.entry,
                data={**self.entry.data, "core_migrated_at": dt_util.now().isoformat(),
                      "core_migrated_count": len(result.migrated)},
            )
            self.async_update_listeners()
        persistent_notification.async_create(
            self.hass,
            format_result(result),
            title="MAX! Cube Evolution – Übernahme aus der Core-Integration",
            notification_id=f"{DOMAIN}_migration_{self.entry.entry_id}",
        )
        return result

    async def async_return_to_core(self):
        """Give the taken-over entity IDs back to the core integration "maxcube"."""
        result = await async_return_entities_to_core(self.hass, self.entry.entry_id)
        if result.returned:
            data = {k: v for k, v in self.entry.data.items()
                    if k not in ("core_migrated_at", "core_migrated_count")}
            self.hass.config_entries.async_update_entry(self.entry, data=data)
            self.async_update_listeners()
        persistent_notification.async_create(
            self.hass,
            format_return_result(result),
            title="MAX! Cube Evolution – Rückgabe an die Core-Integration",
            notification_id=f"{DOMAIN}_return_{self.entry.entry_id}",
        )
        return result

    def room_members(self, serial):
        """Serials of all thermostats (radiator and wall) in the room of `serial`."""
        device = (self.data or {}).get(serial)
        room_id = getattr(device, "room_id", None)
        if device is None or room_id is None:
            return [serial]
        return [
            other_serial for other_serial, other in (self.data or {}).items()
            if getattr(other, "room_id", None) == room_id
            and (other.is_thermostat() or other.is_wallthermostat())
        ] or [serial]

    def room_leader(self, serial):
        """The wall thermostat of the room, which leads it, otherwise `serial`.

        In a room with a wall thermostat, the wall thermostat brings the
        radiator thermostats back to its own mode and setpoint, so a command
        for a single radiator would not last. Like the original MAX! software
        (which only sets whole rooms), such commands go to the wall thermostat.
        """
        for other in self.room_members(serial):
            device = (self.data or {}).get(other)
            if device is not None and device.is_wallthermostat():
                return other
        return serial

    async def async_set_target(self, serial, temperature=None, mode=None):
        self._ensure_room_free(serial, "Temperatur/Modus")
        leader = self.room_leader(serial)
        lead = (self.data or {}).get(leader)
        led_by_wall = lead is not None and lead.is_wallthermostat()
        members = self.room_members(serial) if led_by_wall else [serial]
        before = {}
        if lead is not None and getattr(self.cube, "command_supported", False):
            # Show the new value at once on every thermostat that follows the
            # command (no gap until the Cube answers); undone if it fails.
            new_mode = lead.mode if mode is None else mode
            target = None
            if temperature is not None and float(temperature) > 0:
                target = int(float(temperature) * 2) / 2.0
            deadline = time.monotonic() + PENDING_TARGET_SECONDS
            for member in members:
                device = self.data.get(member)
                if device is None:
                    continue
                before[member] = (device.mode, device.target_temperature)
                device.mode = new_mode
                if target is not None:
                    device.target_temperature = target
                self.pending_targets[member] = (new_mode, target, deadline)
            self.async_update_listeners()
        what = "Temperatur/Modus" + (" (ganzer Raum über Wandthermostat)" if len(members) > 1 else "")
        try:
            async with self._cube_io():
                status = await self.hass.async_add_executor_job(self._sync_set, leader, temperature, mode)
                self._finish_command(status, what, leader)
        except Exception:
            for member, (old_mode, old_target) in before.items():
                self.pending_targets.pop(member, None)
                device = self.data.get(member)
                if device is not None:
                    device.mode, device.target_temperature = old_mode, old_target
            if before:
                self.async_update_listeners()
            raise
        await self.async_request_refresh()

async def _async_register_static(hass):
    """Serve the window contact picture for notifications (once per HA start)."""
    if hass.data.get(f"{DOMAIN}_static") or getattr(hass, "http", None) is None:
        return
    hass.data[f"{DOMAIN}_static"] = True
    try:
        from homeassistant.components.http import StaticPathConfig
        await hass.http.async_register_static_paths(
            [StaticPathConfig(f"/{DOMAIN}", str(_STATIC_DIR), True)]
        )
    except (ImportError, AttributeError):  # older Home Assistant
        hass.http.register_static_path(f"/{DOMAIN}", str(_STATIC_DIR), True)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = CubeCoordinator(hass, entry)
    try:
        await coordinator.async_config_entry_first_refresh()
    except (UpdateFailed, OSError, TimeoutError) as exc:
        raise ConfigEntryNotReady(str(exc)) from exc
    # Register the Cube itself before any platform references it via via_device.
    if not entry.data.get("cube_serial") and getattr(coordinator.cube, "serial", None):
        coordinator.cube_device_id = coordinator.cube.serial
    cube_device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, coordinator.cube_device_id)},
        name="MAX! Cube",
        manufacturer="eQ-3",
        model="MAX! Cube LAN Gateway",
        **({"sw_version": coordinator.cube.firmware_version}
           if getattr(coordinator.cube, "firmware_version", None) else {}),
    )
    coordinator.cube_registry_id = cube_device.id
    await _async_register_static(hass)
    from .programqueue import ProgramQueue
    coordinator.program_queue = ProgramQueue(coordinator)
    await coordinator.program_queue.async_load()
    coordinator.program_queue.start()
    from .restore import BackupManager
    coordinator.backups = BackupManager(coordinator)
    await coordinator.backups.async_load()
    coordinator.backups.start()
    if getattr(hass, "http", None) is not None:
        from .frontend import async_setup_frontend
        await async_setup_frontend(hass)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Device actions: explicit services, no automatic reboot.
    if not hass.services.has_service(DOMAIN, "reboot"):
        async def _reboot(call):
            for co in hass.data.get(DOMAIN, {}).values():
                if not call.data.get("entry_id") or call.data["entry_id"] == co.entry.entry_id:
                    await co.async_reboot()
        hass.services.async_register(DOMAIN, "reboot", _reboot)
    if not hass.services.has_service(DOMAIN, "reconnect"):
        async def _reconnect(call):
            for co in hass.data.get(DOMAIN, {}).values():
                if not call.data.get("entry_id") or call.data["entry_id"] == co.entry.entry_id:
                    await co.async_reconnect()
        hass.services.async_register(DOMAIN, "reconnect", _reconnect)
    entry.async_on_unload(entry.add_update_listener(_options_updated))
    return True

async def _options_updated(hass, entry):
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if coordinator is not None and dict(entry.options) == coordinator.loaded_options:
        return  # only data changed (e.g. new host after discovery), no reload needed
    await hass.config_entries.async_reload(entry.entry_id)

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        coordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_set_maintenance(False)
        if coordinator.program_queue is not None:
            await coordinator.program_queue.stop()
        if coordinator.backups is not None:
            await coordinator.backups.stop()
        if coordinator.cube:
            await hass.async_add_executor_job(coordinator.cube.disconnect)
        if not hass.data[DOMAIN]:
            hass.services.async_remove(DOMAIN, "reboot")
            hass.services.async_remove(DOMAIN, "reconnect")
    return ok
