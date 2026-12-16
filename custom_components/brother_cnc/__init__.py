"""Brother CNC (OPC UA, READ-ONLY) integration for Home Assistant.

Reads data from a Brother SPEEDIO / CNC-D00 controller over OPC UA.
This integration never writes to the machine.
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

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]

type BrotherConfigEntry = ConfigEntry[BrotherHub]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Serve the bundled dashboard module; never edit dashboard resources."""
    await hass.http.async_register_static_paths([
        StaticPathConfig("/brother_cnc_static/brother-cnc-card.js",
                         str(Path(__file__).parent / "frontend" / "brother-cnc-card.js"), False)
    ])
    return True


async def async_setup_entry(hass: HomeAssistant, entry: BrotherConfigEntry) -> bool:
    """Start polling one machine."""
    pending = hass.data.get(DOMAIN, {}).pop(f"pending_{entry.unique_id}", None)
    if pending:
        await discovered_store(hass, entry.entry_id).async_save(pending)
    table = await hass.async_add_executor_job(
        load_alarm_table, BrotherHub.alarm_path(hass, dict(entry.options)))
    hub = BrotherHub(hass, entry, table)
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
