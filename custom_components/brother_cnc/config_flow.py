"""Setup and options screens for Home-D00."""

from __future__ import annotations

import copy
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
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
    DEFAULT_MAX_BATCH,
    DEFAULT_PORT,
    DEFAULT_TIMEOUT,
    DOMAIN,
    KIND_BINARY,
    KIND_NUMBER,
    KIND_TEXT,
    OPT_ENABLED,
    OPT_IDLE,
    OPT_INTERVALS,
    OPT_SENSORS,
    POLL_STEPS,
    interval_label,
    snap_interval,
)
from .engine import AuthFailed, BrotherClient, CannotConnect
from .hub import build_node_defs
from .write_const import CLEAR_PHRASE, OPT_ALLOW_OM, OPT_PLC_ALLOW, OPT_WRITING, WRITE_PHRASE
from .write_core import parse_plc_allowlist
from .presets import SENSORS, TAG_BY_KEY, TAGS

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


class BrotherOptionsFlow(OptionsFlow):
    """Change tags, rates, sensors, writing and connection after setup."""

    _pending: dict[str, Any] = {}
    _summary: str = ""

    def _opts(self) -> dict[str, Any]:
        return copy.deepcopy(dict(self.config_entry.options))

    def _defs(self):
        return build_node_defs(dict(self.config_entry.options))

    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=[
            "tags", "rates", "sensors", "writing", "connection"])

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
    # ---- writing ------------------------------------------------------------------------
    async def async_step_writing(self, user_input=None) -> ConfigFlowResult:
        opts = self._opts()
        enabled = bool(opts.get(OPT_WRITING, False))
        hub = getattr(self.config_entry, "runtime_data", None)
        writer = getattr(hub, "writer", None)
        locked = bool(writer is not None and writer.locked_out)
        errors: dict[str, str] = {}
        if user_input is not None:
            plc = user_input.get(OPT_PLC_ALLOW, "").strip()
            try:
                parse_plc_allowlist(plc)
            except Exception:  # noqa: BLE001 - shown as a form error
                errors[OPT_PLC_ALLOW] = "bad_plc_list"
            if enabled:
                turn_on = bool(user_input.get(OPT_WRITING, True))
            else:
                typed = str(user_input.get("confirm", "")).strip()
                turn_on = typed == WRITE_PHRASE
                if typed and not turn_on:
                    errors["confirm"] = "type_understand"
            note = str(user_input.get("clear_note", "")).strip()
            if locked and note and str(user_input.get("clear_confirm", "")).strip() != CLEAR_PHRASE:
                errors["clear_confirm"] = "type_cleared"
            if not errors:
                if locked and note:
                    from .writes import clear
                    await clear(self.hass, writer, "Configure → Writing", note)
                opts[OPT_WRITING] = turn_on
                opts[OPT_PLC_ALLOW] = plc
                opts[OPT_ALLOW_OM] = bool(user_input.get(OPT_ALLOW_OM, False))
                return self.async_create_entry(data=opts)
        schema: dict[Any, Any] = {}
        if enabled:
            schema[vol.Optional(OPT_WRITING, default=True)] = bool
        else:
            schema[vol.Optional("confirm", default="")] = str
        schema[vol.Optional(OPT_PLC_ALLOW, default=opts.get(OPT_PLC_ALLOW, ""))] = str
        schema[vol.Optional(OPT_ALLOW_OM, default=bool(opts.get(OPT_ALLOW_OM, False)))] = bool
        if locked:
            schema[vol.Optional("clear_note", default="")] = str
            schema[vol.Optional("clear_confirm", default="")] = str
        status = ("ON" if enabled else "OFF") + (" · LOCKED OUT: check the machine, then clear below" if locked else "")
        return self.async_show_form(step_id="writing", data_schema=vol.Schema(schema), errors=errors,
                                    description_placeholders={"status": status, "phrase": WRITE_PHRASE,
                                                              "cleared": CLEAR_PHRASE})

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
