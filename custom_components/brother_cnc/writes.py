"""Home-D00 write commands: Home Assistant services on top of write_core.

Writing is OFF for every machine until someone types UNDERSTAND under
Configure -> Writing. Then:
  * every command must come from a signed-in Home Assistant user with full access
    (automations and scripts without a user are refused),
  * reads pause while a command runs and everything is read again after it,
  * every command checks its interlocks, the current value (expected) and reads
    back the result; an UNCERTAIN result locks out writes until it is cleared.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import config_validation as cv

from .const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_TIMEOUT, CONF_USERNAME, DEFAULT_PORT, DEFAULT_TIMEOUT, DOMAIN
from .write_const import (
    CLEAR_PHRASE,
    DEFAULT_NAMESPACE,
    MODES,
    OFFSET_AXES,
    OPT_ALLOW_OM,
    OPT_PLC_ALLOW,
    OPT_WRITING,
    PANEL_KEYS,
    TOOL_FIELDS,
)
from .write_core import Controller, Journal, Refused, Rejected, Uncertain, parse_plc_allowlist

if TYPE_CHECKING:
    from .hub import BrotherHub

_LOGGER = logging.getLogger(__name__)
ATTR_ENTRY = "config_entry_id"
CONF_NAMESPACE = "namespace_index"

_entry = vol.Optional(ATTR_ENTRY)
_num = vol.Any(cv.string, vol.Coerce(float), int)
SCHEMAS: dict[str, vol.Schema] = {
    "set_mode": vol.Schema({_entry: cv.string, vol.Required("mode"): vol.In(MODES)}),
    "set_panel_key": vol.Schema({_entry: cv.string, vol.Required("key"): vol.In(PANEL_KEYS),
                                 vol.Required("on"): cv.boolean}),
    "select_program": vol.Schema({_entry: cv.string, vol.Required("program"): cv.string}),
    "start_program": vol.Schema({_entry: cv.string, vol.Optional("program", default=""): cv.string,
                                 vol.Required("confirm"): cv.string,
                                 vol.Optional("require_machine_lock", default=False): cv.boolean}),
    "start_pallet_program": vol.Schema({_entry: cv.string, vol.Optional("program", default=""): cv.string,
                                        vol.Required("confirm"): cv.string,
                                        vol.Optional("require_machine_lock", default=False): cv.boolean}),
    "write_macro": vol.Schema({_entry: cv.string, vol.Optional("bank", default="MCRN"): vol.In(["MCRN", "MCRS"]),
                               vol.Required("variable"): vol.Coerce(int), vol.Required("value"): _num,
                               vol.Required("expected"): _num}),
    "write_tool": vol.Schema({_entry: cv.string, vol.Required("tool"): vol.Coerce(int),
                              vol.Required("field"): vol.In(list(TOOL_FIELDS)),
                              vol.Required("value"): _num, vol.Required("expected"): _num}),
    "write_tool_name": vol.Schema({_entry: cv.string, vol.Required("tool"): vol.Coerce(int),
                                   vol.Required("name"): cv.string, vol.Required("expected"): cv.string}),
    "write_work_offset": vol.Schema({_entry: cv.string, vol.Required("coordinate"): cv.string,
                                     vol.Required("axis"): vol.In(OFFSET_AXES),
                                     vol.Required("value"): _num, vol.Required("expected"): _num}),
    "write_counter": vol.Schema({_entry: cv.string, vol.Required("counter"): vol.Coerce(int),
                                 vol.Required("field"): vol.In(["current", "target"]),
                                 vol.Required("value"): vol.Coerce(int), vol.Required("expected"): vol.Coerce(int)}),
    "write_plc": vol.Schema({_entry: cv.string, vol.Required("address"): cv.string,
                             vol.Required("value"): cv.string, vol.Required("expected"): cv.string}),
}
READ_SCHEMA = vol.Schema({_entry: cv.string,
                          vol.Optional("nodes", default=[]): vol.All(cv.ensure_list, [cv.string])})
CLEAR_SCHEMA = vol.Schema({_entry: cv.string, vol.Required("confirm"): cv.string,
                           vol.Required("note"): cv.string})
SERVICES = [*SCHEMAS, "read_state", "clear_lockout"]


def writing_enabled(entry: ConfigEntry) -> bool:
    return bool(entry.options.get(OPT_WRITING, False))


def journal_path(hass: HomeAssistant, entry_id: str) -> str:
    return hass.config.path(".storage", f"{DOMAIN}_writes_{entry_id}.jsonl")


def make_controller(hass: HomeAssistant, entry: ConfigEntry) -> Controller:
    """Build the write controller (reads the journal file: call in the executor)."""
    from .write_transport import connector  # asyncua import only when writing is on

    d, o = entry.data, entry.options
    connect = connector(d[CONF_HOST], int(d.get(CONF_PORT, DEFAULT_PORT)),
                        int(d.get(CONF_NAMESPACE, DEFAULT_NAMESPACE)), d.get(CONF_USERNAME) or None,
                        d.get(CONF_PASSWORD) or None, float(d.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)))
    journal = Journal(journal_path(hass, entry.entry_id))
    return Controller(connect, journal, plc_allow=parse_plc_allowlist(o.get(OPT_PLC_ALLOW, "")),
                      allow_om=bool(o.get(OPT_ALLOW_OM, False)))


def _pick(hass: HomeAssistant, call: ServiceCall) -> BrotherHub:
    hubs = [e.runtime_data for e in hass.config_entries.async_loaded_entries(DOMAIN)]
    wanted = call.data.get(ATTR_ENTRY)
    if wanted:
        hubs = [h for h in hubs if h.entry.entry_id == wanted]
        if not hubs:
            raise HomeAssistantError("No loaded Home-D00 machine has that config_entry_id")
    else:
        hubs = [h for h in hubs if h.writer is not None]
        if len(hubs) != 1:
            raise HomeAssistantError("Give config_entry_id: zero or several machines have writing turned on")
    hub = hubs[0]
    if hub.writer is None:
        raise HomeAssistantError(
            f"Writing is off for {hub.entry.title}. Turn it on under Configure → Writing.")
    return hub


async def _admin(hass: HomeAssistant, call: ServiceCall) -> str:
    uid = call.context.user_id
    user = await hass.auth.async_get_user(uid) if uid else None
    if user is None or not user.is_admin or user.system_generated:
        raise Unauthorized(context=call.context)
    return f"{user.name} ({user.id[:8]})"


async def _run(hub: BrotherHub, coro_factory):
    """Pause reads while the command runs, then read everything again."""
    async with hub.client.lock:
        try:
            return await coro_factory()
        finally:
            hub.poller.refresh_all()


def register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, "start_program"):
        return

    def command(name: str):
        async def handler(call: ServiceCall) -> dict[str, Any]:
            operator = await _admin(hass, call)
            hub = _pick(hass, call)
            params = {k: v for k, v in call.data.items() if k != ATTR_ENTRY}
            try:
                return await _run(hub, lambda: hub.writer.execute(name, params, operator))
            except (Rejected, Refused, Uncertain) as err:
                raise HomeAssistantError(str(err)) from err
            except OSError as err:
                raise HomeAssistantError(f"Could not reach the machine: {err}") from err
        return handler

    for name, schema in SCHEMAS.items():
        hass.services.async_register(DOMAIN, name, command(name), schema=schema,
                                     supports_response=SupportsResponse.OPTIONAL)

    async def read_state(call: ServiceCall) -> dict[str, Any]:
        await _admin(hass, call)
        hub = _pick(hass, call)
        try:
            return await _run(hub, lambda: hub.writer.read_only(list(call.data.get("nodes", []))))
        except OSError as err:
            raise HomeAssistantError(f"Could not reach the machine: {err}") from err

    async def clear_lockout(call: ServiceCall) -> None:
        operator = await _admin(hass, call)
        if call.data["confirm"] != CLEAR_PHRASE:
            raise HomeAssistantError(f"Type {CLEAR_PHRASE} to confirm you checked the machine")
        hub = _pick(hass, call)
        await clear(hass, hub.writer, operator, call.data["note"])

    hass.services.async_register(DOMAIN, "read_state", read_state, schema=READ_SCHEMA,
                                 supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "clear_lockout", clear_lockout, schema=CLEAR_SCHEMA)


async def clear(hass: HomeAssistant, writer: Controller, operator: str, note: str) -> None:
    await hass.async_add_executor_job(writer.clear_lockout, operator, note)
    writer._set_last({"state": "CLEARED", "operator": operator, "note": note})
