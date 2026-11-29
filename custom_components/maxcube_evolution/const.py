DOMAIN = "maxcube_evolution"
DEFAULT_PORT = 62910
DEFAULT_INTERVAL = 60
PLATFORMS = ["climate", "binary_sensor", "sensor", "number", "select", "button", "switch"]
# Radio commands from buttons are refused at or above this duty cycle (percent).
RADIO_DUTY_LIMIT = 80
# A Cube clock that is off by more than this is reported under "Störungen".
CLOCK_TOLERANCE_MINUTES = 10
AUTO_REBOOT_DEFAULT_MINUTES = 30
AUTO_REBOOT_MIN_MINUTES = 5
AUTO_REBOOT_MAX_MINUTES = 240
# The open connection only brings L: answers. The duty cycle comes with the
# S: answer of every own command; only a queue waiting for it to drop may
# reconnect once for a fresh H: line when the value is older than this.
DUTY_STALE_SECONDS = 15 * 60
# Devices without data for this long appear under "Störungen".
SILENT_THERMOSTAT_MINUTES = 60
SILENT_WINDOW_MINUTES = 24 * 60
# Pressing "zurückgeben" twice within this time hands the entities back.
RETURN_CONFIRM_SECONDS = 60
# A room locked by a silent window contact for this long triggers a notification.
ROOM_LOCK_NOTIFY_MINUTES = 3 * 60
# A sent mode/temperature is shown until the Cube confirms it, at most this long.
PENDING_TARGET_SECONDS = 90
