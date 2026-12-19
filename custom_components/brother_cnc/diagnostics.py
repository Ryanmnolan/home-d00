"""Download diagnostics: settings, poll stats and every node's last status."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import BrotherConfigEntry
from .const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: BrotherConfigEntry) -> dict[str, Any]:
    hub = entry.runtime_data
    s = hub.poller.stats
    return {
        "connection": async_redact_data(dict(entry.data), {CONF_HOST, CONF_PASSWORD, CONF_USERNAME}),
        "options": dict(entry.options),
        "stats": {
            "connected": s.connected, "read_requests": s.polls, "values_read": s.nodes_read,
            "last_batch": s.last_batch, "last_read_ms": s.last_read_ms,
            "skipped_ticks": s.skipped_ticks, "reconnects": s.reconnects,
            "callback_errors": s.callback_errors,
            "last_error": s.last_error, "paused": s.paused_nodes,
            "machine_running": hub.poller.running,
        },
        "parsed": {k: v for k, v in hub.data.items() if k not in ("toln", "tool_metadata")},
        "nodes": {
            k: {"node_id": n.nodeid, "every_s": n.interval, "ok": n.ok, "status": n.status,
                "value": (str(n.value)[:2000] if n.value is not None else None),
                "paused": n.paused}
            for k, n in hub.poller.nodes.items()
        },
    }
