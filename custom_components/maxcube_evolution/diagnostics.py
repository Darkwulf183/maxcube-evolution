"""Diagnostics download (Settings → Devices & services → MAX! Cube Evolution → ⋮)."""
from dataclasses import asdict, is_dataclass

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST

from .const import DOMAIN

TO_REDACT = {CONF_HOST, "host", "cube_serial", "serial"}


async def async_get_config_entry_diagnostics(hass, entry):
    co = hass.data[DOMAIN][entry.entry_id]
    devices = []
    for serial, dev in sorted((co.data or {}).items()):
        status = co.device_status(serial)
        config = co.parameter_cache.get(serial)
        devices.append({
            "name": co.device_label(serial),
            "rf_address": getattr(dev, "rf_address", None),
            "type": getattr(dev, "type", None),
            "room_id": getattr(dev, "room_id", None),
            "mode": getattr(dev, "mode", None),
            "target_temperature": getattr(dev, "target_temperature", None),
            "actual_temperature": getattr(dev, "actual_temperature", None),
            "valve_position": getattr(dev, "valve_position", None),
            "battery": getattr(dev, "battery", None),
            "radio_status": co.status_category(serial),
            "status": status.as_dict() if status is not None else None,
            "loaded_configuration": asdict(config) if is_dataclass(config) else None,
        })
    return {
        "entry": async_redact_data({"data": dict(entry.data), "options": dict(entry.options)}, TO_REDACT),
        "cube": {
            "connected": co.cube is not None,
            "firmware": getattr(co.cube, "firmware_version", None),
            "duty_cycle": co.duty_cycle,
            "free_memory_slots": co.free_memory_slots,
            "command_error": co.command_error,
            "last_update_success": co.last_update_success,
            "cube_time": co.cube_time.isoformat() if co.cube_time else None,
            "clock_offset_minutes": co.clock_offset_minutes,
            "unknown_addresses": co.unknown_addresses,
        },
        "devices": devices,
    }
