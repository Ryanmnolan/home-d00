"""Base entities for Brother CNC."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.entity import Entity

from .const import interval_label
from .hub import CONNECTION_KEY, LINEUP_KEY, BrotherHub, NodeDef, required_sources
from .presets import SensorDef


def card_metadata(hub: BrotherHub, key: str) -> dict[str, Any]:
    """Stable, non-secret identifiers for dashboard discovery."""
    return {"brother_machine_id": hub.entry.entry_id, "brother_key": key}


class BrotherSensorEntity(Entity):
    """A value parsed out of one or more Brother tags (pushed, no HA polling)."""

    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, hub: BrotherHub, sdef: SensorDef) -> None:
        self.hub = hub
        self.sdef = sdef
        self._attr_unique_id = f"{hub.entry.entry_id}_{sdef.key}"
        self._attr_name = sdef.name
        self._attr_device_info = hub.device_info
        if sdef.icon:
            self._attr_icon = sdef.icon

    @property
    def _needed(self) -> set[str]:
        return required_sources(self.sdef)

    @property
    def available(self) -> bool:
        if not self.hub.connected or not all(self.hub.tag_ok(t) for t in self._needed):
            return False
        if {"pdsp", "atctld"} <= self._needed:
            return self.hub.data.get(LINEUP_KEY) is not None
        return True

    @property
    def raw_value(self) -> Any:
        try:
            return self.sdef.value(self.hub.data)
        except (KeyError, TypeError, IndexError):
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        attrs = card_metadata(self.hub, self.sdef.key)
        if self.sdef.attrs is not None and self.available:
            try:
                attrs.update(self.sdef.attrs(self.hub.data) or {})
            except (KeyError, TypeError, IndexError):
                pass
        return attrs

    async def async_added_to_hass(self) -> None:
        keys = set(self.sdef.sources)
        if {"pdsp", "atctld"} <= keys:  # tool lineup sensors
            keys = {LINEUP_KEY}
        for key in keys:
            self.async_on_remove(self.hub.add_listener(key, self.async_write_ha_state))


class BrotherCustomEntity(Entity):
    """A custom node: raw value, its own poll rate."""

    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, hub: BrotherHub, node: NodeDef) -> None:
        self.hub = hub
        self.node = node
        self._attr_unique_id = f"{hub.entry.entry_id}_{node.key}"
        self._attr_name = node.name
        self._attr_device_info = hub.device_info
        self._attr_icon = "mdi:tag"

    @property
    def available(self) -> bool:
        return self.hub.connected and self.hub.tag_ok(self.node.key)

    @property
    def raw_value(self) -> Any:
        n = self.hub.poller.nodes.get(self.node.key)
        return n.value if n else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        n = self.hub.poller.nodes.get(self.node.key)
        return {**card_metadata(self.hub, self.node.key), "node_id": self.node.nodeid, "poll_every": interval_label(self.node.interval),
                "opc_status": n.status if n else "not polled"}

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.hub.add_listener(self.node.key, self.async_write_ha_state))


class BrotherDiagEntity(Entity):
    """Base for connection/diagnostic entities."""

    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, hub: BrotherHub, key: str, name: str) -> None:
        self.hub = hub
        self._attr_unique_id = f"{hub.entry.entry_id}_{key}"
        self._attr_name = name
        self._attr_device_info = hub.device_info

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.hub.add_listener(CONNECTION_KEY, self.async_write_ha_state))
