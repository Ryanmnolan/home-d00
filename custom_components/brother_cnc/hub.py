"""Glue between the read-only engine and Home Assistant entities."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
import json
import logging
import os
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.storage import Store

from .const import (
    CONF_HOST,
    CONF_MAX_BATCH,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_TIMEOUT,
    CONF_USERNAME,
    DEFAULT_ALARM_FILE,
    DEFAULT_MAX_BATCH,
    DEFAULT_PORT,
    DEFAULT_TIMEOUT,
    DEFAULT_TURRET,
    DOMAIN,
    KIND_TEXT,
    OPT_ALARM_FILE,
    OPT_CUSTOM,
    OPT_ENABLED,
    OPT_IDLE,
    OPT_IGNORE_OUTER,
    OPT_INTERVALS,
    OPT_NODE_IDS,
    OPT_SENSORS,
    OPT_TURRET,
    snap_interval,
)
from .engine import BrotherClient, Poller
from .parsers import (
    parse_alarm,
    parse_atctld,
    parse_mem,
    parse_panel,
    parse_pdsp,
    parse_toln,
    parse_tool_metadata,
    parse_wkcntr,
    tool_lineup,
)
from .extended import PARSERS as EXTENDED_PARSERS
from .presets import SENSORS, TAGS, SensorDef

_LOGGER = logging.getLogger(__name__)
CONNECTION_KEY = "__connection__"
LINEUP_KEY = "lineup"
OPTIONAL_SOURCES = {"toln"}  # names/life only; lineup works without it


def required_sources(s: SensorDef) -> set[str]:
    sources = set(s.sources)
    return sources - OPTIONAL_SOURCES if {"pdsp", "atctld"} <= sources else sources


@dataclass
class NodeDef:
    """A polled node: one of the 7 Brother tags, or a custom node."""

    key: str
    name: str
    nodeid: str
    interval: int
    idle_interval: int
    enabled: bool
    read_with: tuple[str, ...] = ()
    custom: bool = False
    kind: str = KIND_TEXT
    unit: str | None = None
    description: str = ""


def build_node_defs(options: dict[str, Any]) -> dict[str, NodeDef]:
    ids: dict[str, str] = options.get(OPT_NODE_IDS, {})
    rates: dict[str, int] = options.get(OPT_INTERVALS, {})
    idles: dict[str, int] = options.get(OPT_IDLE, {})
    enabled_opt = options.get(OPT_ENABLED)
    defs: dict[str, NodeDef] = {}
    for t in TAGS:
        defs[t.key] = NodeDef(
            key=t.key, name=t.name, nodeid=(ids.get(t.key) or t.nodeid).strip(),
            interval=snap_interval(rates.get(t.key, t.interval)),
            idle_interval=snap_interval(idles.get(t.key, t.idle_interval)),
            enabled=t.enabled if enabled_opt is None else t.key in enabled_opt,
            read_with=t.read_with, description=t.description)
    for key, c in options.get(OPT_CUSTOM, {}).items():
        iv = snap_interval(rates.get(key, 5))
        defs[key] = NodeDef(
            key=key, name=c.get("name", key), nodeid=(ids.get(key) or "").strip(),
            interval=iv, idle_interval=snap_interval(idles.get(key, iv)),
            enabled=True if enabled_opt is None else key in enabled_opt,
            custom=True, kind=c.get("kind", KIND_TEXT), unit=c.get("unit") or None)
    return defs


def enabled_sensors(options: dict[str, Any], defs: dict[str, NodeDef]) -> list[SensorDef]:
    """Sensors that are switched on AND whose source tags are polled."""
    chosen = options.get(OPT_SENSORS)
    active_tags = {k for k, d in defs.items() if d.enabled and d.nodeid}
    out = []
    for s in SENSORS:
        on = s.enabled if chosen is None else s.key in chosen
        needed = required_sources(s)
        if on and needed <= active_tags:
            out.append(s)
    return out


def discovered_store(hass: HomeAssistant, entry_id: str) -> Store:
    """Where browse/import results are kept (for the custom-node picker)."""
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.discovered")


def load_alarm_table(path: str) -> list[dict]:
    """Optional brother_alarm_codes.json in the config folder (message / cause / solution)."""
    if not path or not os.path.isfile(path):
        return []
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as err:
        _LOGGER.warning("Could not read alarm table %s: %s", path, err)
        return []
    return data if isinstance(data, list) else []


PARSERS: dict[str, Callable[[Any], Any]] = {
    "panel": parse_panel, "mem": parse_mem, "pdsp": parse_pdsp, "wkcntr": parse_wkcntr,
    "atctld": parse_atctld, "toln": parse_toln, **EXTENDED_PARSERS,
}


class BrotherHub:
    """Owns the client + poller for one machine and fans updates out to entities."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, alarm_table: list[dict]) -> None:
        self.hass = hass
        self.entry = entry
        opts = dict(entry.options)
        data = entry.data
        self.defs = build_node_defs(opts)
        self.sensors = enabled_sensors(opts, self.defs)
        self.turret = int(opts.get(OPT_TURRET, DEFAULT_TURRET))
        self.alarm_table = alarm_table
        self.data: dict[str, Any] = {"opts": {"ignore_outer_door": opts.get(OPT_IGNORE_OUTER, True)}}
        self.client = BrotherClient(
            data[CONF_HOST], int(data.get(CONF_PORT, DEFAULT_PORT)),
            data.get(CONF_USERNAME), data.get(CONF_PASSWORD),
            float(data.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)))
        active = {k: (d.nodeid, d.interval, d.idle_interval, d.read_with)
                  for k, d in self.defs.items() if d.enabled and d.nodeid}
        self.poller = Poller(self.client, active, on_update=self._on_update,
                             max_batch=int(data.get(CONF_MAX_BATCH, DEFAULT_MAX_BATCH)))
        self._listeners: dict[str, list[Callable[[], None]]] = {}
        self._task: asyncio.Task | None = None
        self.writer = None  # write_core.Controller when writing is turned on

    @staticmethod
    def alarm_path(hass: HomeAssistant, options: dict[str, Any]) -> str:
        name = (options.get(OPT_ALARM_FILE) or DEFAULT_ALARM_FILE).strip()
        return name if os.path.isabs(name) else hass.config.path(name)

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(identifiers={(DOMAIN, self.entry.entry_id)}, name=self.entry.title,
                          manufacturer="Brother", model="SPEEDIO (CNC-D00)")

    @property
    def connected(self) -> bool:
        return self.poller.stats.connected

    def tag_ok(self, key: str) -> bool:
        node = self.poller.nodes.get(key)
        return bool(node and node.ok)

    def custom_defs(self) -> list[NodeDef]:
        return [d for d in self.defs.values() if d.custom and d.enabled and d.nodeid]

    # ---- parsing ----------------------------------------------------------------
    def _parse(self, key: str) -> None:
        node = self.poller.nodes.get(key)
        if node is None or not node.ok:
            self.data[key] = None
            if key == "toln": self.data["tool_metadata"] = None
            return
        if key == "alarm":
            self.data[key] = parse_alarm(node.value, self.alarm_table)
        elif key in PARSERS:
            try:
                if key in ("log", "logbk"):
                    self.data[key] = PARSERS[key](node.value, self.alarm_table)
                    return
                self.data[key] = PARSERS[key](node.value)
                if key == "toln": self.data["tool_metadata"] = parse_tool_metadata(node.value)
            except Exception:  # noqa: BLE001 - odd text must not kill polling
                _LOGGER.debug("Could not parse %s", key, exc_info=True)
                self.data[key] = None

    def _update_lineup(self, read: set[str]) -> bool:
        """Tool lineup is only rebuilt from PDSP + ATCTLD read in the SAME request,
        so a tool change can never mix a new spindle pot with an old pot table.
        A fresh TOLN only refreshes names / life of the pots already matched."""
        old = self.data.get(LINEUP_KEY)
        if not self.tag_ok("pdsp") or not self.tag_ok("atctld"):
            self.data[LINEUP_KEY] = None
            return old is not None
        toolmap = self.data.get("toln") or {}
        if {"pdsp", "atctld"} <= read:
            lineup = tool_lineup(self.data.get("pdsp") or {}, self.data.get("atctld") or {},
                                 toolmap, self.turret)
        elif "toln" in read and old:
            pots = {old["left"]["pot"]: old["left"]["tool"], old["right"]["pot"]: old["right"]["tool"]}
            lineup = tool_lineup({"pot_no": old["pot"], "spindle_tool": old["spindle"]["tool"]},
                                 pots, toolmap, self.turret)
        else:
            return False
        if lineup is None or lineup == old:
            return False
        self.data[LINEUP_KEY] = lineup
        return True

    # ---- listeners ----------------------------------------------------------------
    @callback
    def add_listener(self, key: str, cb: Callable[[], None]) -> Callable[[], None]:
        self._listeners.setdefault(key, []).append(cb)

        def remove() -> None:
            self._listeners.get(key, []).remove(cb)

        return remove

    @callback
    def _on_update(self, changed: set[str], read: set[str]) -> None:
        keys = set(changed)
        for key in changed:
            if key != CONNECTION_KEY:
                self._parse(key)
        if CONNECTION_KEY in changed:
            for key in self.poller.nodes:
                self._parse(key)
        if self._update_lineup(read | (changed & {"toln"})):
            keys.add(LINEUP_KEY)
        if "mem" in changed:
            mem = self.data.get("mem") or {}
            self.poller.set_running(mem.get("running"))
        if CONNECTION_KEY in keys:
            keys |= set(self._listeners)
        for key in keys:
            for cb in list(self._listeners.get(key, [])):
                cb()

    # ---- life cycle ----------------------------------------------------------------
    async def async_start(self) -> None:
        self._task = self.entry.async_create_background_task(
            self.hass, self.poller.run(), f"{DOMAIN} poller {self.entry.title}")

    async def async_stop(self) -> None:
        self.poller.stop()
        if self._task is not None:
            try:
                await asyncio.wait_for(asyncio.shield(self._task), 8)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self._task.cancel()
            except Exception:  # noqa: BLE001
                _LOGGER.debug("Poller ended with an error", exc_info=True)
