"""Home-D00: Brother SPEEDIO / CNC-D00 over OPC UA for Home Assistant.

Reads machine data. Writing (program start, keys, tool / offset / macro /
counter / PLC data) stays off for each machine until an admin types
UNDERSTAND under Configure -> Writing.
"""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .hub import BrotherHub, discovered_store, load_alarm_table
from .writes import make_controller, register_services, writing_enabled

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]

type BrotherConfigEntry = ConfigEntry[BrotherHub]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Serve the bundled dashboard module; never edit dashboard resources."""
    await hass.http.async_register_static_paths([
        StaticPathConfig("/brother_cnc_static/brother-cnc-card.js",
                         str(Path(__file__).parent / "frontend" / "brother-cnc-card.js"), False)
    ])
    register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: BrotherConfigEntry) -> bool:
    """Start polling one machine."""
    pending = hass.data.get(DOMAIN, {}).pop(f"pending_{entry.unique_id}", None)
    if pending:
        await discovered_store(hass, entry.entry_id).async_save(pending)
    table = await hass.async_add_executor_job(
        load_alarm_table, BrotherHub.alarm_path(hass, dict(entry.options)))
    hub = BrotherHub(hass, entry, table)
    if writing_enabled(entry):
        hub.writer = await hass.async_add_executor_job(make_controller, hass, entry)
    entry.runtime_data = hub
    await hub.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Retire legacy entities for this config entry; preserve all other IDs.
    registry = er.async_get(hass)
    for key in ("tool_left", "tool_right", "part_count", "part_target"):
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}")
        if entity_id:
            registry.async_remove(entity_id)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BrotherConfigEntry) -> bool:
    """Stop polling and close the OPC UA session."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded


async def _async_reload(hass: HomeAssistant, entry: BrotherConfigEntry) -> None:
    """Options changed: rebuild the node and sensor list."""
    await hass.config_entries.async_reload(entry.entry_id)
