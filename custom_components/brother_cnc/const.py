"""Constants for the Brother CNC (OPC UA, read-only) integration."""

from __future__ import annotations

DOMAIN = "brother_cnc"

# Connection
CONF_HOST = "host"
CONF_PORT = "port"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_TIMEOUT = "timeout"
CONF_MAX_BATCH = "max_batch"

DEFAULT_PORT = 4840
DEFAULT_TIMEOUT = 5.0
DEFAULT_MAX_BATCH = 100

# Options keys
OPT_NODE_IDS = "node_ids"  # {tag or custom key: "ns=3;s=..."} (overrides)
OPT_ENABLED = "enabled"  # [tag and custom keys that are polled]
OPT_INTERVALS = "intervals"  # {key: seconds} running rate
OPT_IDLE = "idle_intervals"  # {tag key: seconds} idle rate
OPT_SENSORS = "sensors"  # [sensor keys shown]
OPT_CUSTOM = "custom"  # {key: {"name":..., "kind":..., "unit":...}}
OPT_TURRET = "turret_size"
OPT_IGNORE_OUTER = "ignore_outer_door"
OPT_ALARM_FILE = "alarm_codes_file"

DEFAULT_TURRET = 28
DEFAULT_ALARM_FILE = "brother_alarm_codes.json"

# ---------------------------------------------------------------------------
# Polling rules
# ---------------------------------------------------------------------------
# Every poll rate is snapped to one of these steps. Every step divides 3600,
# so all nodes line up on shared ticks: anything due on the same second is
# read in ONE OPC UA Read request ("always poll together").
POLL_STEPS: tuple[int, ...] = (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600)
MIN_INTERVAL = 1  # never faster than once a second

# A node that returns a bad status this many times in a row is paused...
BAD_LIMIT = 3
# ...and retried this often while paused (seconds).
BAD_RETRY = 600

# Reconnect back-off after a lost connection (seconds).
BACKOFF_STEPS: tuple[int, ...] = (5, 10, 30, 60)

KIND_BINARY = "binary"
KIND_NUMBER = "number"
KIND_TEXT = "text"
KINDS = (KIND_NUMBER, KIND_BINARY, KIND_TEXT)


def snap_interval(seconds: float | int | None) -> int:
    """Snap any requested poll rate to the nearest allowed step."""
    if seconds is None:
        return 5
    try:
        s = float(seconds)
    except (TypeError, ValueError):
        return 5
    if s <= MIN_INTERVAL:
        return MIN_INTERVAL
    return min(POLL_STEPS, key=lambda step: (abs(step - s), step))


def interval_label(seconds: int) -> str:
    """Human label for a poll step."""
    if seconds < 60:
        return f"{seconds} s"
    if seconds < 3600:
        return f"{seconds // 60} min"
    return "1 h"
