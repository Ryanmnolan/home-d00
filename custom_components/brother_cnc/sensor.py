"""Sensors: parsed Brother values, custom nodes and poll diagnostics."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval

from . import BrotherConfigEntry
from .const import KIND_BINARY, KIND_NUMBER, interval_label
from .entity import BrotherCustomEntity, BrotherDiagEntity, BrotherSensorEntity, card_metadata
from .hub import BrotherHub
from .presets import SensorDef

DIAG_EVERY = timedelta(seconds=30)  # diagnostics refresh slowly: no recorder spam


async def async_setup_entry(hass: HomeAssistant, entry: BrotherConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data
    entities: list[SensorEntity] = [
        (BrotherToolListSensor if s.key in {"tool_list", "position_list", "modal_codes", "cycle_history", "status_history", "machine_monitor", "maintenance_notices", "measurement_results", "energy_log", "alarm_history", "older_alarm_history", "work_offsets", "macro_variables"} else BrotherSensor)(hub, s)
        for s in hub.sensors if s.platform == "sensor"]
    entities += [BrotherCustomSensor(hub, d) for d in hub.custom_defs() if d.kind != KIND_BINARY]
    entities += [BrotherReadTimeSensor(hub), BrotherPausedSensor(hub)]
    if hub.writer is not None:
        entities.append(BrotherLastWriteSensor(hub))
    async_add_entities(entities)


def _enum(cls, value):
    try:
        return cls(value) if value else None
    except ValueError:
        return None


class BrotherSensor(BrotherSensorEntity, SensorEntity):
    def __init__(self, hub: BrotherHub, sdef: SensorDef) -> None:
        super().__init__(hub, sdef)
        self._attr_native_unit_of_measurement = sdef.unit
        self._attr_device_class = _enum(SensorDeviceClass, sdef.device_class)
        self._attr_state_class = _enum(SensorStateClass, sdef.state_class)

    @property
    def native_value(self) -> Any:
        value = self.raw_value
        if isinstance(value, str):
            return value[:255]
        return value


class BrotherToolListSensor(BrotherSensor):
    # Keep the full list in live HA attributes but not in recorder history.
    _unrecorded_attributes = frozenset({"tools", "groups", "limits", "entries", "variables", "history", "hourly", "cycles", "totals", "machine", "absolute", "relative", "remaining", "g_codes", "m_codes"})


class BrotherCustomSensor(BrotherCustomEntity, SensorEntity):
    def __init__(self, hub: BrotherHub, node) -> None:
        super().__init__(hub, node)
        self._attr_native_unit_of_measurement = node.unit
        if node.kind == KIND_NUMBER:
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> Any:
        value = self.raw_value
        if value is None:
            return None
        if self.node.kind == KIND_NUMBER:
            if isinstance(value, bool):
                return int(value)
            if isinstance(value, (int, float)):
                return value
            try:
                return float(str(value).replace("\x00", "").strip())
            except ValueError:
                return None
        if isinstance(value, list):
            value = ", ".join(str(v) for v in value)
        return str(value).replace("\x00", "")[:255]


class _SlowDiag(BrotherDiagEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def _tick(_now) -> None:
            self.async_write_ha_state()

        self.async_on_remove(async_track_time_interval(self.hass, _tick, DIAG_EVERY))


class BrotherReadTimeSensor(_SlowDiag):
    _attr_native_unit_of_measurement = "ms"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:timer-sand"

    def __init__(self, hub: BrotherHub) -> None:
        super().__init__(hub, "diag_read_time", "OPC UA read time")

    @property
    def native_value(self) -> float | None:
        return self.hub.poller.stats.last_read_ms if self.hub.connected else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        s = self.hub.poller
        st = s.stats
        tags = {k: f"{n.status} · every {interval_label(s.effective_interval(n))}"
                for k, n in s.nodes.items()}
        return {
            **card_metadata(self.hub, "diag_read_time"),
            "endpoint": self.hub.client.url,
            "machine_running": s.running,
            "tags": tags,
            "read_requests": st.polls,
            "values_read": st.nodes_read,
            "last_batch_size": st.last_batch,
            "skipped_ticks": st.skipped_ticks,
            "reconnects": st.reconnects,
            "callback_errors": st.callback_errors,
            "last_error": st.last_error,
            "alarm_table_entries": len(self.hub.alarm_table),
        }


class BrotherPausedSensor(_SlowDiag):
    _attr_icon = "mdi:pause-circle-outline"

    def __init__(self, hub: BrotherHub) -> None:
        super().__init__(hub, "diag_paused", "Paused nodes")

    @property
    def native_value(self) -> int:
        return len(self.hub.poller.stats.paused_nodes)

    @property
    def available(self) -> bool:
        return True

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        nodes = self.hub.poller.nodes
        return {**card_metadata(self.hub, "diag_paused"), "paused": {k: f"{nodes[k].nodeid} ({nodes[k].status})"
                           for k in self.hub.poller.stats.paused_nodes}}


class BrotherLastWriteSensor(SensorEntity):
    """Result of the last write command, and whether writes are locked out."""

    _attr_has_entity_name = True
    _attr_name = "Last write command"
    _attr_icon = "mdi:clipboard-text-clock"
    _attr_should_poll = False
    _unrecorded_attributes = frozenset({"last"})

    def __init__(self, hub: BrotherHub) -> None:
        self.hub = hub
        self.writer = hub.writer
        self._attr_unique_id = f"{hub.entry.entry_id}_last_write"
        self._attr_device_info = hub.device_info

    async def async_added_to_hass(self) -> None:
        cb = self.async_write_ha_state
        self.writer.listeners.append(cb)
        self.async_on_remove(lambda: self.writer.listeners.remove(cb))
        tail = await self.hass.async_add_executor_job(self.writer.journal.tail, 1)
        if tail and self.writer.last is None:
            self.writer.last = tail[-1]

    @property
    def native_value(self) -> str:
        last = self.writer.last
        if not last:
            return "none"
        return f"{last.get('state')}: {last.get('command', last.get('note', ''))}"[:255]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        last = dict(self.writer.last or {})
        last.pop("before", None)
        return {"last": last, "locked_out": self.writer.locked_out,
                "config_entry_id": self.hub.entry.entry_id}
