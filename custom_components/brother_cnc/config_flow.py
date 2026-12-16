"""Setup and options screens for Brother CNC (read-only)."""

from __future__ import annotations

import copy
import logging
import os
import re
from typing import Any

from asyncua import ua
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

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
    KIND_BINARY,
    KIND_NUMBER,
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
    POLL_STEPS,
    interval_label,
    snap_interval,
)
from .engine import AuthFailed, BrotherClient, CannotConnect
from .hub import build_node_defs, discovered_store
from .nodered_import import parse_flows
from .presets import SENSORS, TAG_BY_KEY, TAGS, is_write_path

_LOGGER = logging.getLogger(__name__)
CONF_NAME = "name"

RATE_OPTIONS = [SelectOptionDict(value=str(s), label=interval_label(s)) for s in POLL_STEPS]
KIND_OPTIONS = [
    SelectOptionDict(value=KIND_NUMBER, label="Number"),
    SelectOptionDict(value=KIND_BINARY, label="On / off"),
    SelectOptionDict(value=KIND_TEXT, label="Text"),
]


def _rate_select() -> SelectSelector:
    return SelectSelector(SelectSelectorConfig(options=RATE_OPTIONS, mode=SelectSelectorMode.DROPDOWN))


def _conn_schema(defaults: dict[str, Any], with_name: bool) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if with_name:
        fields[vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, "Brother CNC"))] = str
    fields.update({
        vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
        vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=65535)),
        vol.Optional(CONF_USERNAME, default=defaults.get(CONF_USERNAME, "")): str,
        vol.Optional(CONF_PASSWORD, default=defaults.get(CONF_PASSWORD, "")): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)),
        vol.Required(CONF_TIMEOUT, default=defaults.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)): NumberSelector(
            NumberSelectorConfig(min=1, max=30, step=0.5, unit_of_measurement="s",
                                 mode=NumberSelectorMode.BOX)),
        vol.Required(CONF_MAX_BATCH, default=defaults.get(CONF_MAX_BATCH, DEFAULT_MAX_BATCH)): NumberSelector(
            NumberSelectorConfig(min=10, max=500, step=10, mode=NumberSelectorMode.BOX)),
    })
    return vol.Schema(fields)


def _client(data: dict[str, Any]) -> BrotherClient:
    return BrotherClient(data[CONF_HOST], int(data[CONF_PORT]), data.get(CONF_USERNAME),
                         data.get(CONF_PASSWORD), float(data.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)))


async def _check_tags(data: dict[str, Any], tag_ids: dict[str, str]) -> tuple[str | None, dict[str, str]]:
    """Connect and read every tag once (one request). Returns (error, {tag: status})."""
    client = _client(data)
    try:
        await client.connect()
        keys = list(tag_ids)
        results = await client.read([tag_ids[k] for k in keys])
        return None, {k: status for k, (_ok, _v, status) in zip(keys, results)}
    except AuthFailed:
        return "invalid_auth", {}
    except CannotConnect:
        return "cannot_connect", {}
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Unexpected error testing %s", client.url)
        return "unknown", {}
    finally:
        await client.disconnect()


def _tag_summary(statuses: dict[str, str]) -> str:
    good = sum(1 for s in statuses.values() if s == "Good")
    lines = [f"{'✅' if st == 'Good' else '⚠️'} {TAG_BY_KEY[k].name if k in TAG_BY_KEY else k}: "
             f"{'answering' if st == 'Good' else st}" for k, st in statuses.items()]
    return f"{good} of {len(statuses)} tags answering:\n" + "\n".join(lines)


async def _browse(data: dict[str, Any]) -> list[dict]:
    client = _client(data)
    try:
        await client.connect()
        found = await client.browse()
    finally:
        await client.disconnect()
    return [c for c in found if not is_write_path(c["nodeid"])]


def _read_flows(hass, text: str, path: str) -> list[dict]:
    if path:
        full = path if os.path.isabs(path) else hass.config.path(path)
        if not os.path.realpath(full).startswith(os.path.realpath(hass.config.config_dir)):
            raise ValueError("File must be inside the Home Assistant config folder")
        with open(full, encoding="utf-8") as fh:
            text = fh.read()
    if not text.strip():
        raise ValueError("Paste flows.json or give a file path")
    return parse_flows(text)


def _nodeid_error(text: str) -> str | None:
    try:
        ua.NodeId.from_string(text.strip())
    except Exception:  # noqa: BLE001
        return "bad_nodeid"
    if is_write_path(text):
        return "write_node"
    return None


class BrotherCncConfigFlow(ConfigFlow, domain=DOMAIN):
    """First-time setup: connect, check the 7 tags, done."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._name = "Brother CNC"
        self._summary = ""

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> BrotherOptionsFlow:
        return BrotherOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._name = user_input.pop(CONF_NAME)
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            await self.async_set_unique_id(f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}")
            self._abort_if_unique_id_configured()
            error, statuses = await _check_tags(user_input, {t.key: t.nodeid for t in TAGS if t.enabled})
            if error:
                errors["base"] = error
                user_input[CONF_NAME] = self._name
            else:
                self._data = user_input
                self._summary = _tag_summary(statuses)
                return await self.async_step_check()
        return self.async_show_form(step_id="user", errors=errors,
                                    data_schema=_conn_schema(user_input or {}, with_name=True))

    async def async_step_check(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title=self._name, data=self._data, options={})
        return self.async_show_form(step_id="check", data_schema=vol.Schema({}),
                                    description_placeholders={"summary": self._summary})


def _flows_schema() -> vol.Schema:
    return vol.Schema({
        vol.Optional("flows_json", default=""): TextSelector(TextSelectorConfig(multiline=True)),
        vol.Optional("file_path", default=""): str,
    })


class BrotherOptionsFlow(OptionsFlow):
    """Change tags, rates, sensors, node IDs and connection after setup."""

    _pending: dict[str, Any] = {}
    _summary: str = ""

    def _opts(self) -> dict[str, Any]:
        return copy.deepcopy(dict(self.config_entry.options))

    def _defs(self):
        return build_node_defs(dict(self.config_entry.options))

    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=[
            "tags", "rates", "sensors", "machine", "node_ids", "check",
            "custom_add", "custom_remove", "find_nodes", "connection"])

    # ---- tags on / off ------------------------------------------------------------
    async def async_step_tags(self, user_input=None) -> ConfigFlowResult:
        defs = self._defs()
        if user_input is not None:
            opts = self._opts()
            opts[OPT_ENABLED] = list(user_input["tags"])
            return self.async_create_entry(data=opts)
        options = [SelectOptionDict(value=d.key, label=(f"{d.name} — {d.description}" if d.description
                                                        else f"Custom · {d.name}"))
                   for d in defs.values()]
        return self.async_show_form(step_id="tags", data_schema=vol.Schema({
            vol.Optional("tags", default=[k for k, d in defs.items() if d.enabled]): SelectSelector(
                SelectSelectorConfig(options=options, multiple=True, mode=SelectSelectorMode.LIST)),
        }))

    # ---- poll rates --------------------------------------------------------------------
    async def async_step_rates(self, user_input=None) -> ConfigFlowResult:
        defs = [d for d in self._defs().values() if d.enabled]
        if not defs:
            return self.async_abort(reason="nothing_enabled")
        if user_input is not None:
            opts = self._opts()
            rates = opts.setdefault(OPT_INTERVALS, {})
            idles = opts.setdefault(OPT_IDLE, {})
            for d in defs:
                if f"{d.name} · running" in user_input:
                    rates[d.key] = snap_interval(int(user_input[f"{d.name} · running"]))
                if f"{d.name} · idle" in user_input:
                    idles[d.key] = snap_interval(int(user_input[f"{d.name} · idle"]))
            return self.async_create_entry(data=opts)
        schema: dict[Any, Any] = {}
        for d in defs:
            schema[vol.Required(f"{d.name} · running", default=str(d.interval))] = _rate_select()
            schema[vol.Required(f"{d.name} · idle", default=str(d.idle_interval))] = _rate_select()
        return self.async_show_form(step_id="rates", data_schema=vol.Schema(schema))

    # ---- sensors on / off -----------------------------------------------------------------
    async def async_step_sensors(self, user_input=None) -> ConfigFlowResult:
        chosen = self.config_entry.options.get(OPT_SENSORS)
        if user_input is not None:
            opts = self._opts()
            opts[OPT_SENSORS] = list(user_input["sensors"])
            return self.async_create_entry(data=opts)
        options = [SelectOptionDict(value=s.key, label=f"{'+'.join(t.upper() for t in s.sources)} · {s.name}")
                   for s in SENSORS]
        default = [s.key for s in SENSORS if (s.enabled if chosen is None else s.key in chosen)]
        return self.async_show_form(step_id="sensors", data_schema=vol.Schema({
            vol.Optional("sensors", default=default): SelectSelector(
                SelectSelectorConfig(options=options, multiple=True, mode=SelectSelectorMode.LIST)),
        }))

    # ---- machine settings ------------------------------------------------------------------
    async def async_step_machine(self, user_input=None) -> ConfigFlowResult:
        o = self.config_entry.options
        if user_input is not None:
            opts = self._opts()
            opts[OPT_TURRET] = int(user_input[OPT_TURRET])
            opts[OPT_IGNORE_OUTER] = bool(user_input[OPT_IGNORE_OUTER])
            opts[OPT_ALARM_FILE] = (user_input.get(OPT_ALARM_FILE) or DEFAULT_ALARM_FILE).strip()
            return self.async_create_entry(data=opts)
        return self.async_show_form(step_id="machine", data_schema=vol.Schema({
            vol.Required(OPT_TURRET, default=o.get(OPT_TURRET, DEFAULT_TURRET)): NumberSelector(
                NumberSelectorConfig(min=1, max=120, step=1, mode=NumberSelectorMode.BOX)),
            vol.Required(OPT_IGNORE_OUTER, default=o.get(OPT_IGNORE_OUTER, True)): BooleanSelector(),
            vol.Optional(OPT_ALARM_FILE, default=o.get(OPT_ALARM_FILE, DEFAULT_ALARM_FILE)): str,
        }))

    # ---- node IDs by hand ------------------------------------------------------------------
    async def async_step_node_ids(self, user_input=None) -> ConfigFlowResult:
        defs = self._defs()
        errors: dict[str, str] = {}
        if user_input is not None:
            ids: dict[str, str] = {}
            for d in defs.values():
                text = (user_input.get(d.name) or "").strip()
                if not text:
                    continue  # blank = preset default (tags) / no ID (custom)
                err = _nodeid_error(text)
                if err:
                    errors[d.name] = err
                elif d.custom or text != TAG_BY_KEY[d.key].nodeid:
                    ids[d.key] = text
            if not errors:
                opts = self._opts()
                opts[OPT_NODE_IDS] = ids
                return self.async_create_entry(data=opts)
        schema = {vol.Optional(d.name, description={"suggested_value": d.nodeid}): str
                  for d in defs.values()}
        return self.async_show_form(step_id="node_ids", data_schema=vol.Schema(schema), errors=errors)

    # ---- test the tags now -------------------------------------------------------------------
    async def async_step_check(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_abort(reason="checked")
        defs = {k: d.nodeid for k, d in self._defs().items() if d.enabled and d.nodeid}
        error, statuses = await _check_tags(dict(self.config_entry.data), defs)
        summary = _tag_summary(statuses) if not error else f"Could not connect ({error})."
        return self.async_show_form(step_id="check", data_schema=vol.Schema({}),
                                    description_placeholders={"summary": summary})

    # ---- custom nodes -----------------------------------------------------------------------
    async def async_step_custom_add(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            nodeid = (user_input.get("node_id") or "").strip()
            name = user_input["name"].strip()
            key = "c_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
            opts = self._opts()
            custom = opts.setdefault(OPT_CUSTOM, {})
            taken = {s.name.lower() for s in SENSORS} | {t.name.lower() for t in TAGS}
            err = _nodeid_error(nodeid)
            if err:
                errors["node_id"] = err
            elif key in custom or key == "c_" or name.lower() in taken:
                errors["name"] = "name_taken"
            else:
                custom[key] = {"name": name, "kind": user_input["kind"],
                               "unit": (user_input.get("unit") or "").strip()}
                opts.setdefault(OPT_NODE_IDS, {})[key] = nodeid
                opts.setdefault(OPT_INTERVALS, {})[key] = snap_interval(int(user_input["interval"]))
                if OPT_ENABLED in opts:
                    opts[OPT_ENABLED].append(key)
                return self.async_create_entry(data=opts)
        found = await discovered_store(self.hass, self.config_entry.entry_id).async_load() or []
        pick = [SelectOptionDict(value=c["nodeid"], label=f"{c.get('path') or c.get('name')}  ({c['nodeid']})")
                for c in found[:2000] if not is_write_path(c["nodeid"])]
        node_field: Any = (SelectSelector(SelectSelectorConfig(options=pick, custom_value=True,
                                                               mode=SelectSelectorMode.DROPDOWN))
                           if pick else str)
        return self.async_show_form(step_id="custom_add", errors=errors, data_schema=vol.Schema({
            vol.Required("name"): str,
            vol.Required("node_id"): node_field,
            vol.Required("kind", default=KIND_TEXT): SelectSelector(
                SelectSelectorConfig(options=KIND_OPTIONS, mode=SelectSelectorMode.DROPDOWN)),
            vol.Optional("unit", default=""): str,
            vol.Required("interval", default="5"): _rate_select(),
        }))

    async def async_step_custom_remove(self, user_input=None) -> ConfigFlowResult:
        custom = self.config_entry.options.get(OPT_CUSTOM, {})
        if not custom:
            return self.async_abort(reason="no_custom")
        if user_input is not None:
            opts = self._opts()
            for key in user_input["remove"]:
                opts[OPT_CUSTOM].pop(key, None)
                for sect in (OPT_NODE_IDS, OPT_INTERVALS, OPT_IDLE):
                    opts.get(sect, {}).pop(key, None)
                if key in opts.get(OPT_ENABLED, []):
                    opts[OPT_ENABLED].remove(key)
            return self.async_create_entry(data=opts)
        options = [SelectOptionDict(value=k, label=v.get("name", k)) for k, v in custom.items()]
        return self.async_show_form(step_id="custom_remove", data_schema=vol.Schema({
            vol.Required("remove", default=[]): SelectSelector(
                SelectSelectorConfig(options=options, multiple=True, mode=SelectSelectorMode.LIST)),
        }))

    # ---- find nodes for the custom picker ---------------------------------------------------
    async def async_step_find_nodes(self, user_input=None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="find_nodes", menu_options=["import_flows", "browse"])

    async def async_step_import_flows(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                cands = await self.hass.async_add_executor_job(
                    _read_flows, self.hass, user_input.get("flows_json", ""),
                    user_input.get("file_path", "").strip())
            except (ValueError, OSError) as err:
                _LOGGER.warning("flows.json import failed: %s", err)
                errors["base"] = "bad_flows"
            else:
                return await self._store_found(cands)
        return self.async_show_form(step_id="import_flows", data_schema=_flows_schema(), errors=errors)

    async def async_step_browse(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                cands = await _browse(dict(self.config_entry.data))
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Browse failed: %s", err)
                errors["base"] = "cannot_connect"
            else:
                return await self._store_found(cands)
        return self.async_show_form(step_id="browse", data_schema=vol.Schema({}), errors=errors)

    async def _store_found(self, cands: list[dict]) -> ConfigFlowResult:
        store = discovered_store(self.hass, self.config_entry.entry_id)
        merged = {c["nodeid"]: c for c in (await store.async_load() or [])}
        merged.update({c["nodeid"]: c for c in cands})
        await store.async_save(list(merged.values())[:5000])
        preview = "\n".join(f"• {c.get('name') or c.get('path')} ({c['nodeid']})" for c in cands[:25])
        more = f"\n…and {len(cands) - 25} more" if len(cands) > 25 else ""
        self._pending = self._opts()
        self._summary = (f"Found {len(cands)} read nodes (write and method nodes are left out). "
                         f"They are now in the list under Add a custom node.\n\n{preview}{more}")
        return await self.async_step_review()

    async def async_step_review(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=self._pending)
        return self.async_show_form(step_id="review", data_schema=vol.Schema({}),
                                    description_placeholders={"summary": self._summary})

    # ---- connection -------------------------------------------------------------------------
    async def async_step_connection(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            error, _ = await _check_tags(user_input, {"panel": TAG_BY_KEY["panel"].nodeid})
            if error:
                errors["base"] = error
            else:
                self.hass.config_entries.async_update_entry(self.config_entry, data=user_input)
                return self.async_create_entry(data=self._opts())
        return self.async_show_form(
            step_id="connection", errors=errors,
            data_schema=_conn_schema(user_input or dict(self.config_entry.data), with_name=False))
