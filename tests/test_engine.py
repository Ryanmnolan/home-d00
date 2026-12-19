"""Engine + parser tests (no Home Assistant). Run: python3 tests/test_engine.py"""

import asyncio
import importlib.util
import pathlib
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components" / "brother_cnc"
FLOWS = pathlib.Path(__file__).resolve().parent / "fixtures" / "synthetic_flows.json"

pkg = types.ModuleType("brother_cnc")
pkg.__path__ = [str(PKG)]
sys.modules["brother_cnc"] = pkg
for mod in ("const", "parsers", "presets", "nodered_import", "engine"):
    spec = importlib.util.spec_from_file_location(f"brother_cnc.{mod}", PKG / f"{mod}.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[f"brother_cnc.{mod}"] = m
    spec.loader.exec_module(m)

from brother_cnc import parsers as P  # noqa: E402
from brother_cnc.const import snap_interval  # noqa: E402
from brother_cnc.engine import BrotherClient, Poller  # noqa: E402
from brother_cnc.nodered_import import parse_flows  # noqa: E402
from brother_cnc.presets import TAGS, is_write_path  # noqa: E402

sys.path.insert(0, str(ROOT / "tests"))
import fake_brother as FB  # noqa: E402

OK = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    OK.append(bool(cond))


def test_snap():
    check(snap_interval(0.2) == 1 and snap_interval(4) == 5 and snap_interval(99999) == 3600,
          "rate snapping")


def test_parsers():
    pan = P.parse_panel(FB.TAG_VALUES["Panel/Data/PANEL"])
    check(pan["mode"] == "MEMORY" and pan["opt_stop"] and pan["coolant_pump"] and not pan["chip_shower"],
          "PANEL K01: mode, keys, coolant")
    check(pan["door_outer"] and not pan["door_inner"] and not pan["door_side"], "PANEL D01 doors")
    check(pan["feed_ovr"] == 90 and pan["spindle_ovr"] == 110 and pan["estop"] is False, "PANEL S01")
    mem = P.parse_mem(FB.TAG_VALUES["NC/MemoryOperation/MEM"])
    check(mem["program"] == "O1000" and mem["running"] is True and mem["display"] == "O1000", "MEM")
    check(P.parse_mem("A01,'PARTS','O2000',0")["display"] == "PARTS / O2000", "MEM folder display")
    pd = P.parse_pdsp(FB.TAG_VALUES["NC/System/PDSP"])
    check(pd["spindle_speed"] == 8000 and pd["spindle_tool"] == 12 and pd["pot_no"] == 5, "PDSP X01")
    wk = P.parse_wkcntr(FB.TAG_VALUES["NC/ProductionMonitor/WKCNTR"])
    check(wk["current"] == 12 and wk["target"] == 50, "WKCNTR A01")
    table = [{"category": "NC", "start": 2004, "end": 2004, "message": "User parameter data error",
              "cause": "Synthetic parameter error", "solution": "Refer to controller manual"}]
    al = P.parse_alarm(FB.TAG_VALUES["NC/Alarm/ALARM"], table)
    check(al["count"] == 1 and al["first"]["code"] == "NC2004" and al["first"]["message"] == "User parameter data error",
          "ALARM E01 22-char slots + table lookup")
    check(P.parse_alarm("E01," + ",".join([" " * 22] * 36))["count"] == 0, "ALARM blank row = 0 alarms")
    pots = P.parse_atctld(FB.TAG_VALUES["ATC/Data/ATCTLD"])
    check(pots[4] == 14 and pots[5] == 0 and pots[6] == 16, "ATCTLD pot -> tool")
    tools = P.parse_toln(FB.TAG_VALUES["Resources/DataBank/TOLN"])
    check(tools[16]["name"] == "TAP M8, FINE" and tools[12]["tool_life"] == 57, "TOLN quoted names with commas")
    lu = P.tool_lineup(pd, pots, tools, 28)
    check(lu["left"]["tool"] == 14 and lu["spindle"]["tool"] == 12 and lu["right"]["tool"] == 16,
          "tool lineup left / spindle / right")
    check(P.tool_lineup({"pot_no": 1, "spindle_tool": 3}, {28: 40}, {}, 28)["left"]["pot"] == 28,
          "lineup wraps at turret size")
    check(P.tool_text(lu["spindle"]).startswith("P05 | T012 | ENDMILL 10"), "tool text like the dashboard")


def test_flows():
    if not FLOWS.exists():
        return
    cands = parse_flows(FLOWS.read_text())
    ids = {c["nodeid"] for c in cands}
    check(ids == {t.nodeid for t in TAGS if t.enabled}, f"synthetic flows.json -> exactly the 7 read tags ({len(ids)})")
    check(not any(is_write_path(i) for i in ids), "no write/method nodes imported")
    check(is_write_path("ns=3;s=Panel/Keys/B.SKIP") and is_write_path("ns=3;s=Resources/DataBank/TOLN/T012/L90_Z")
          and not is_write_path("ns=3;s=Resources/DataBank/TOLN"), "write-path guard")


async def test_live():
    server, idx, nodes = await FB.build(48400)
    async with server:
        plan = {t.key: (t.nodeid, t.interval, t.idle_interval, t.read_with) for t in TAGS if t.enabled}
        plan["bogus"] = (f"ns={idx};s=Does/Not/Exist", 1)
        updates = []
        client = BrotherClient("127.0.0.1", 48400, timeout=3)
        poller = Poller(client, plan, on_update=lambda ch, rd: updates.append((set(ch), set(rd))))
        FB.STATS.update(reads=0, sizes=[], writes=0)
        task = asyncio.create_task(poller.run())
        await asyncio.sleep(6.3)
        sizes = FB.STATS["sizes"]
        print("   running sizes:", sizes)
        check(sizes[0] == 8, "tick 0: all 7 tags + bogus in ONE request")
        check(6 <= FB.STATS["reads"] <= 8, "one request per second")
        odd = [rd for _ch, rd in updates if "atctld" in rd and "pdsp" not in rd]
        check(not odd, "ATCTLD never read without PDSP")
        check(poller.nodes["bogus"].paused, "bad node paused")

        # Machine stops -> idle rates
        poller.set_running(False)
        FB.STATS.update(reads=0, sizes=[])
        await asyncio.sleep(6)
        print("   idle sizes:", FB.STATS["sizes"])
        idle_read = sum(FB.STATS["sizes"])
        check(idle_read < sum(sizes), f"idle polling reads fewer values ({idle_read} vs {sum(sizes)})")
        # Machine starts -> fast nodes read right away
        FB.STATS.update(reads=0, sizes=[])
        poller.set_running(True)
        await asyncio.sleep(1.2)
        check(FB.STATS["sizes"] and FB.STATS["sizes"][0] >= 6, "start running -> idle tags read at once")

        await nodes["NC/ProductionMonitor/WKCNTR"].write_value("A01,3,13,50,0")
        await asyncio.sleep(5.5)
        check(P.parse_wkcntr(poller.nodes["wkcntr"].value)["current"] == 13, "new part count read")
        integration_writes = FB.STATS["writes"]
        poller.stop()
        await asyncio.wait_for(task, 5)
        # Prove the write counter works: an outside client write IS counted.
        from asyncua import Client
        async with Client("opc.tcp://127.0.0.1:48400") as c:
            await c.get_node("ns=3;s=NC/System/Mode").write_value("MDI")
        check(integration_writes == 0 and FB.STATS["calls"] == 0 and FB.STATS["writes"] == 1,
              "integration sent 0 write requests (counter proven with an outside write)")


async def test_no_overlap():
    server, idx, _ = await FB.build(48401)
    async with server:
        client = BrotherClient("127.0.0.1", 48401, timeout=5)
        flight = {"n": 0, "max": 0}
        orig = client.read

        async def slow_read(ids):
            flight["n"] += 1
            flight["max"] = max(flight["max"], flight["n"])
            try:
                await asyncio.sleep(2.3)
                return await orig(ids)
            finally:
                flight["n"] -= 1

        client.read = slow_read
        poller = Poller(client, {"panel": ("ns=3;s=Panel/Data/PANEL", 1)})
        task = asyncio.create_task(poller.run())
        await asyncio.sleep(7.5)
        poller.stop()
        await asyncio.wait_for(task, 6)
        check(flight["max"] == 1, "never more than one read in flight")
        check(poller.stats.skipped_ticks >= 2 and poller.stats.polls <= 4, "slow reads skip ticks, no pile-up")


async def main():
    test_snap()
    test_parsers()
    test_flows()
    await test_live()
    await test_no_overlap()
    print(f"\n{sum(OK)}/{len(OK)} passed")
    sys.exit(0 if all(OK) else 1)


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.ERROR)
    logging.getLogger('asyncua.server.uaprocessor').propagate = False
    asyncio.run(main())
