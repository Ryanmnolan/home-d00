"""On/off values and the machine connection."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BrotherConfigEntry
from .const import KIND_BINARY
from .entity import BrotherCustomEntity, BrotherDiagEntity, BrotherSensorEntity, card_metadata
from .hub import BrotherHub
from .presets import SensorDef

TRUE_TEXT = {"1", "true", "on", "yes", "open", "active"}


async def async_setup_entry(hass: HomeAssistant, entry: BrotherConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data
    entities: list[BinarySensorEntity] = [
        BrotherBinary(hub, s) for s in hub.sensors if s.platform == "binary_sensor"]
    entities += [BrotherCustomBinary(hub, d) for d in hub.custom_defs() if d.kind == KIND_BINARY]
    entities.append(BrotherConnection(hub))
    async_add_entities(entities)


def _to_bool(value) -> bool | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value.replace("\x00", "").strip().lower() in TRUE_TEXT
    if isinstance(value, list):
        return any(bool(v) for v in value)
    return bool(value)


class BrotherBinary(BrotherSensorEntity, BinarySensorEntity):
    def __init__(self, hub: BrotherHub, sdef: SensorDef) -> None:
        super().__init__(hub, sdef)
        try:
            self._attr_device_class = (
                BinarySensorDeviceClass(sdef.device_class) if sdef.device_class else None)
        except ValueError:
            self._attr_device_class = None

    @property
    def is_on(self) -> bool | None:
        return _to_bool(self.raw_value)


class BrotherCustomBinary(BrotherCustomEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool | None:
        return _to_bool(self.raw_value)


class BrotherConnection(BrotherDiagEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hub: BrotherHub) -> None:
        super().__init__(hub, "diag_connection", "OPC UA connection")

    @property
    def is_on(self) -> bool:
        return self.hub.connected

    @property
    def extra_state_attributes(self):
        return {**card_metadata(self.hub, "diag_connection"), "machine_name": self.hub.entry.title,
                "endpoint": self.hub.client.url, "read_only": True,
                "last_error": self.hub.poller.stats.last_error}
