"""Home Assistant tests against the fake Brother (the 7 real tags under ns=3)."""

import asyncio
import json
import pathlib
import sys

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import fake_brother as FB  # noqa: E402

DOMAIN = "brother_cnc"
PORT = 48410
FLOWS = pathlib.Path(__file__).resolve().parent / "fixtures" / "synthetic_flows.json"
CONN = {"name": "M300", "host": "127.0.0.1", "port": PORT, "timeout": 3, "max_batch": 100}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture
async def fake_server(socket_enabled):
    server, idx, nodes = await FB.build(PORT)
    await server.start()
    yield server, idx, nodes
    await server.stop()


async def settle(hass, secs=2.5):
    await hass.async_block_till_done()
    await asyncio.sleep(secs)
    await hass.async_block_till_done()


def st(hass, eid):
    s = hass.states.get(eid)
    return s.state if s else None


async def setup_machine(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(CONN))
    assert result["step_id"] == "check", result
    assert "7 of 7 tags answering" in result["description_placeholders"]["summary"]
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await settle(hass)
    return result["result"]


async def test_full(hass, fake_server):
    server, idx, nodes = fake_server
    FB.STATS.update(writes=0, calls=0)

    # wrong port first
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**CONN, "port": 1, "timeout": 1})
    assert result["errors"] == {"base": "cannot_connect"}

    entry = await setup_machine(hass)

    assert st(hass, "sensor.m300_operation_mode") == "MEMORY"
    assert st(hass, "sensor.m300_program") == "O1000"
    assert st(hass, "binary_sensor.m300_program_running") == "on"
    assert st(hass, "binary_sensor.m300_optional_stop") == "on"
    assert st(hass, "binary_sensor.m300_block_skip") == "off"
    assert st(hass, "binary_sensor.m300_coolant_flood_pump") == "on"
    assert st(hass, "binary_sensor.m300_washdown_pump") == "off"
    assert st(hass, "binary_sensor.m300_door") == "off"  # outer stuck at 1 is ignored
    assert st(hass, "sensor.m300_feed_override") == "90"
    assert st(hass, "binary_sensor.m300_emergency_stop") == "off"
    assert st(hass, "sensor.m300_spindle_speed") == "8000"
    assert st(hass, "sensor.m300_spindle_tool") == "12"
    assert st(hass, "sensor.m300_part_count") is None
    assert st(hass, "sensor.m300_part_target") is None
    assert st(hass, "binary_sensor.m300_alarm") == "on"
    assert st(hass, "sensor.m300_active_alarms") == "1"
    alarms = hass.states.get("sensor.m300_active_alarms").attributes
    assert alarms["first_code"] == "NC2004"
    assert st(hass, "sensor.m300_tool_left_of_spindle") is None
    assert st(hass, "sensor.m300_tool_right_of_spindle") is None
    assert st(hass, "sensor.m300_spindle_tool_name") == "ENDMILL 10"
    for n, current, target in [(1,12,50),(2,125,200),(3,42,100),(4,8,25)]:
        assert st(hass, f"sensor.m300_part_counter_{n}") == str(current)
        assert st(hass, f"sensor.m300_part_target_{n}") == str(target)
    assert st(hass, "sensor.m300_tool_list") == "3"
    assert hass.states.get("sensor.m300_tool_list").attributes["tools"][2]["name"] == "TAP M8, FINE"
    assert st(hass, "binary_sensor.m300_opc_ua_connection") == "on"
    assert hass.states.get("binary_sensor.m300_outer_door") is None  # off by default

    # Live change: door opens, alarm clears
    await nodes["Panel/Data/PANEL"].write_value("K01,2,0,1,0,0,0,1,0\r\nD01,1,1,0\r\nS01,100,90,110,0,0,1,1")
    await nodes["NC/Alarm/ALARM"].write_value("E01," + ",".join([FB.BLANK] * 36))
    await settle(hass, 2.5)
    assert st(hass, "binary_sensor.m300_door") == "on"
    assert hass.states.get("binary_sensor.m300_door").attributes["inner_door"] == "OPEN"
    assert st(hass, "binary_sensor.m300_alarm") == "off"

    # Options: machine settings (turret 5 -> right of pot 5 wraps to pot 1)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "machine"})
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {
        "turret_size": 5, "ignore_outer_door": False, "alarm_codes_file": "brother_alarm_codes.json"})
    assert flow["type"] is FlowResultType.CREATE_ENTRY
    await settle(hass, 3)
    assert st(hass, "binary_sensor.m300_door") == "on"
    assert st(hass, "sensor.m300_spindle_tool_name") == "ENDMILL 10"

    # Options: alarm table file in /config gives messages
    pathlib.Path(hass.config.path("brother_alarm_codes.json")).write_text(json.dumps(
        [{"category": "NC", "start": 2004, "end": 2004, "message": "User parameter data error"}]))
    await nodes["NC/Alarm/ALARM"].write_value("E01," + ",".join([FB.ALARM_SLOT] + [FB.BLANK] * 35))
    await hass.config_entries.async_reload(entry.entry_id)
    await settle(hass, 3)
    assert hass.states.get("sensor.m300_active_alarms").attributes["first_message"] == "User parameter data error"

    # Options: rates (running / idle)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "rates"})
    assert flow["step_id"] == "rates"
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {
        "TOLN · running": "60", "TOLN · idle": "600"})
    await settle(hass, 1.5)
    n = entry.runtime_data.poller.nodes["toln"]
    assert (n.interval, n.idle_interval) == (60, 600)

    # Options: tags off -> their sensors disappear
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "tags"})
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {
        "tags": ["panel", "mem", "alarm", "wkcntr"]})
    await settle(hass, 2)
    assert set(entry.runtime_data.poller.nodes) == {"panel", "mem", "alarm", "wkcntr"}
    assert st(hass, "sensor.m300_spindle_speed") in (None, "unavailable")
    assert st(hass, "sensor.m300_part_counter_3") == "12"

    # Options: sensors on/off
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "sensors"})
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {
        "sensors": ["op_mode", "door_outer", "part_count_3"]})
    await settle(hass, 2)
    assert st(hass, "binary_sensor.m300_outer_door") == "on"

    # Options: find nodes from synthetic flows.json, then add one as custom
    if FLOWS.exists():
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "find_nodes"})
        flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "import_flows"})
        flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"flows_json": FLOWS.read_text()})
        assert flow["step_id"] == "review"
        assert "Found 7 read nodes" in flow["description_placeholders"]["summary"]
        flow = await hass.config_entries.options.async_configure(flow["flow_id"], {})
        await settle(hass, 1)

    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "custom_add"})
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {
        "name": "Mode raw", "node_id": "ns=3;s=NC/System/Mode", "kind": "text", "unit": "", "interval": "5"})
    assert flow["errors"] == {"node_id": "write_node"}
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {
        "name": "PDSP raw", "node_id": "ns=3;s=NC/System/PDSP", "kind": "text", "unit": "", "interval": "5"})
    assert flow["type"] is FlowResultType.CREATE_ENTRY
    await settle(hass, 2)
    assert st(hass, "sensor.m300_pdsp_raw").startswith("X01,1200")

    # Options: node IDs refuse write paths
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "node_ids"})
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"PANEL": "ns=3;s=Panel/Keys/B.SKIP"})
    assert flow["errors"] == {"PANEL": "write_node"}

    # Options: test tags now
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "check"})
    assert "answering" in flow["description_placeholders"]["summary"]

    # Machine off -> unavailable
    await server.stop()
    await settle(hass, 3)
    assert st(hass, "sensor.m300_operation_mode") == "unavailable"
    assert st(hass, "binary_sensor.m300_opc_ua_connection") == "off"
    await server.start()

    assert FB.STATS["writes"] == 0 and FB.STATS["calls"] == 0, FB.STATS
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_duplicate_aborts(hass, fake_server):
    MockConfigEntry(domain=DOMAIN, unique_id=f"127.0.0.1:{PORT}", data={"host": "127.0.0.1", "port": PORT}).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(CONN))
    assert result["type"] is FlowResultType.ABORT
