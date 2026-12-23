"""Home-D00 writing inside Home Assistant, on the read/write simulator.

Run: python -m pytest tests/test_writes_ha.py -q
"""

import asyncio
import os
import pathlib
import sys
import tempfile

import pytest
from homeassistant import config_entries
from homeassistant.core import Context
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import entity_registry as er

os.environ["FAKE_BROTHER_AUDIT"] = tempfile.mktemp(suffix=".jsonl")
os.environ["FAKE_BROTHER_CYCLE"] = "2"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import fake_brother_rw as FB  # noqa: E402

PORT = 48433
D = "brother_cnc"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
async def sim(socket_enabled):
    s = await FB.start(PORT)
    yield s
    s._applier.cancel()
    await s.server.stop()


async def call(hass, svc, data, ctx, response=True):
    return await hass.services.async_call(D, svc, data, blocking=True, context=ctx, return_response=response)


async def writing_form(hass, entry, data):
    f = await hass.config_entries.options.async_init(entry.entry_id)
    f = await hass.config_entries.options.async_configure(f["flow_id"], {"next_step_id": "writing"})
    assert f["step_id"] == "writing"
    f = await hass.config_entries.options.async_configure(f["flow_id"], data)
    await hass.async_block_till_done()
    return f


def entity(hass, entry, key, domain="sensor"):
    return er.async_get(hass).async_get_entity_id(domain, D, f"{entry.entry_id}_{key}")


async def test_writing(hass, sim, hass_admin_user, hass_read_only_user):
    r = await hass.config_entries.flow.async_init(D, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {
        "name": "M1", "host": "127.0.0.1", "port": PORT, "timeout": 3, "max_batch": 100})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {})
    assert r["type"] is FlowResultType.CREATE_ENTRY, r
    entry = r["result"]
    await hass.async_block_till_done()
    await asyncio.sleep(2)

    admin = Context(user_id=hass_admin_user.id)
    user = Context(user_id=hass_read_only_user.id)

    # Writing is off by default: services exist but refuse, nothing reaches the machine.
    assert entry.runtime_data.writer is None
    assert entity(hass, entry, "last_write") is None
    with pytest.raises(HomeAssistantError, match="Writing is off"):
        await call(hass, "set_panel_key", {"config_entry_id": entry.entry_id, "key": "M.LCK", "on": True}, admin)

    # Wrong phrase keeps it off; UNDERSTAND turns it on.
    f = await writing_form(hass, entry, {"confirm": "understand", "plc_allowlist": "",
                                         "allow_start_with_operator_message": False})
    assert f["errors"] == {"confirm": "type_understand"}
    f = await writing_form(hass, entry, {"confirm": "UNDERSTAND", "plc_allowlist": "M00010-M00012, D0010",
                                         "allow_start_with_operator_message": False})
    assert f["type"] is FlowResultType.CREATE_ENTRY
    await asyncio.sleep(1)
    assert entry.runtime_data.writer is not None
    last = entity(hass, entry, "last_write")
    assert last and hass.states.get(last).state == "none"

    # Admin only: read-only users and calls without a user are refused.
    with pytest.raises(Unauthorized):
        await call(hass, "set_panel_key", {"key": "M.LCK", "on": True}, user)
    with pytest.raises(Unauthorized):
        await call(hass, "set_panel_key", {"key": "M.LCK", "on": True}, Context())

    # A key write: verified, and the reader sees it right away (reads resume with a full read).
    r = await call(hass, "set_panel_key", {"key": "M.LCK", "on": True}, admin)
    assert r["state"] == "VERIFIED"
    await asyncio.sleep(2)
    assert hass.states.get(entity(hass, entry, "machine_lock", "binary_sensor")).state == "on"
    assert hass.states.get(last).state.startswith("VERIFIED")

    # Data write with the expected value, then put back.
    cur = (await call(hass, "read_state", {"nodes": ["Resources/DataBank/MCRN/C500/Value"]}, admin))
    old = cur["values"]["Resources/DataBank/MCRN/C500/Value"]
    r = await call(hass, "write_macro", {"variable": 500, "value": "12.5", "expected": old}, admin)
    assert r["state"] == "VERIFIED"
    with pytest.raises(HomeAssistantError, match="not the expected"):
        await call(hass, "write_macro", {"variable": 500, "value": "1", "expected": old}, admin)
    await call(hass, "write_macro", {"variable": 500, "value": old, "expected": "12.5"}, admin)

    # Program start (machine lock on): runs, then the simulated cycle ends.
    await call(hass, "select_program", {"program": "O1000"}, admin)
    r = await call(hass, "start_program", {"confirm": "START", "require_machine_lock": True}, admin)
    assert r["state"] == "VERIFIED" and r["after"]["status"] == "operation"
    await asyncio.sleep(3)

    # Lockout: commands refused until cleared under Configure -> Writing.
    writer = entry.runtime_data.writer
    writer._locked = True
    with pytest.raises(HomeAssistantError, match="Locked out"):
        await call(hass, "set_panel_key", {"key": "SINGL", "on": True}, admin)
    f = await writing_form(hass, entry, {"writing_enabled": True, "plc_allowlist": "M00010-M00012, D0010",
                                         "allow_start_with_operator_message": False,
                                         "clear_note": "checked keys and offsets", "clear_confirm": "nope"})
    assert f["errors"] == {"clear_confirm": "type_cleared"}
    f = await writing_form(hass, entry, {"writing_enabled": True, "plc_allowlist": "M00010-M00012, D0010",
                                         "allow_start_with_operator_message": False,
                                         "clear_note": "checked keys and offsets", "clear_confirm": "CLEARED"})
    assert f["type"] is FlowResultType.CREATE_ENTRY
    await asyncio.sleep(1)
    assert not entry.runtime_data.writer.locked_out
    r = await call(hass, "set_panel_key", {"key": "M.LCK", "on": False}, admin)
    assert r["state"] == "VERIFIED"

    # Turning writing off removes the write sensor and refuses commands again.
    f = await writing_form(hass, entry, {"writing_enabled": False, "plc_allowlist": "",
                                         "allow_start_with_operator_message": False})
    assert f["type"] is FlowResultType.CREATE_ENTRY
    await asyncio.sleep(1)
    assert entry.runtime_data.writer is None
    with pytest.raises(HomeAssistantError, match="Writing is off"):
        await call(hass, "set_panel_key", {"config_entry_id": entry.entry_id, "key": "M.LCK", "on": True}, admin)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
