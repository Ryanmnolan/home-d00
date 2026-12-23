"""Home-D00 write commands against the read/write simulator (no Home Assistant).

Run: python tests/test_write_core.py
"""

import asyncio
import importlib.util
import json
import os
import pathlib
import sys
import tempfile
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components" / "brother_cnc"
pkg = types.ModuleType("brother_cnc")
pkg.__path__ = [str(PKG)]
sys.modules["brother_cnc"] = pkg
for mod in ("write_const", "write_core", "write_transport"):
    spec = importlib.util.spec_from_file_location(f"brother_cnc.{mod}", PKG / f"{mod}.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[f"brother_cnc.{mod}"] = m
    spec.loader.exec_module(m)

AUDIT = tempfile.mktemp(suffix=".jsonl")
os.environ["FAKE_BROTHER_AUDIT"] = AUDIT
os.environ["FAKE_BROTHER_CYCLE"] = "3"
sys.path.insert(0, str(ROOT / "tests"))
import fake_brother_rw as FB  # noqa: E402

from brother_cnc.write_core import Controller, Journal, Refused, Rejected, Uncertain, parse_plc_allowlist  # noqa: E402
from brother_cnc.write_transport import connector  # noqa: E402

PORT = 48431
RESULTS = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    RESULTS.append(bool(cond))


async def expect(exc, coro, msg):
    try:
        await coro
    except exc as err:
        check(True, f"{msg} -> {type(err).__name__}: {str(err)[:70]}")
        return err
    except Exception as err:  # noqa: BLE001
        check(False, f"{msg} -> wrong error {type(err).__name__}: {err}")
        return err
    check(False, f"{msg} -> no error")
    return None


def audit_rows():
    if not os.path.exists(AUDIT):
        return []
    return [json.loads(x) for x in open(AUDIT) if x.strip()]


async def main():
    sim = await FB.start(PORT)
    journal = Journal(tempfile.mktemp(suffix=".jsonl"))
    ctl = Controller(connector("127.0.0.1", PORT, 3, None, None, 4.0), journal,
                     plc_allow=parse_plc_allowlist("M00010-M00012, D0010"), verify_timeout=3)
    ex = ctl.execute
    try:

        # --- validation (nothing sent) --------------------------------------
        await expect(Rejected, ex("write_any_node", {}, "ryan"), "no generic write command")
        await expect(Rejected, ex("set_mode", {"mode": "AUTO"}, "ryan"), "bad mode rejected")
        await expect(Rejected, ex("write_macro", {"variable": 100, "value": "1", "expected": "0"}, "ryan"), "macro #100 rejected")
        await expect(Rejected, ex("write_tool", {"tool": 150, "field": "length", "value": "1", "expected": "0"}, "ryan"), "tool 150 rejected")
        await expect(Rejected, ex("write_tool", {"tool": 12, "field": "length", "value": "1000", "expected": "0"}, "ryan"), "tool length over 999.999 rejected")
        await expect(Rejected, ex("write_plc", {"address": "M00500", "value": True, "expected": False}, "ryan"), "PLC address outside allow-list rejected")
        await expect(Rejected, ex("start_program", {"program": "O1000"}, "ryan"), "start without confirm START rejected")
        check(not audit_rows(), "validation failures sent nothing")

        # --- panel keys -------------------------------------------------------
        r = await ex("set_panel_key", {"key": "M.LCK", "on": True}, "ryan")
        check(r["state"] == "VERIFIED" and r["panel_shows"] is True, "machine lock ON verified in PANEL")
        # --- program select + start with machine lock required ---------------
        r = await ex("select_program", {"program": "O2000"}, "ryan")
        check(r["new"] == "O2000", "select program O2000 verified")
        r = await ex("start_program", {"confirm": "START", "require_machine_lock": True}, "ryan")
        check(r["state"] == "VERIFIED" and r["after"]["status"] == "operation", "start program verified running")
        await expect(Rejected, ex("write_macro", {"variable": 501, "value": "1", "expected": "0"}, "ryan"), "macro write refused while running")
        await expect(Rejected, ex("set_panel_key", {"key": "DRY", "on": True}, "ryan"), "dry run change refused while running")
        r = await ex("set_panel_key", {"key": "SINGL", "on": True}, "ryan")
        check(r["state"] == "VERIFIED", "single block allowed while running")
        await ex("set_panel_key", {"key": "SINGL", "on": False}, "ryan")
        check("feed_hold" not in ctl.__class__.__dict__ and not hasattr(ctl, "_plan_feed_hold"),
              "no feed hold command at all")
        await asyncio.sleep(4)
        st = (await ctl.read_only([]))["state"]
        check(st["status"] == "reset", "simulated cycle finished")

        # --- start interlocks ---------------------------------------------------
        sim.m.doors[1] = 1
        await sim.render()
        await expect(Rejected, ex("start_program", {"confirm": "START"}, "ryan"), "start refused with inner door open")
        sim.m.doors[1] = 0
        sim.m.alarm = True
        await sim.render()
        await expect(Rejected, ex("start_program", {"confirm": "START"}, "ryan"), "start refused with active alarm")
        sim.m.alarm = False
        await sim.render()
        r = await ex("set_mode", {"mode": "EDIT"}, "ryan")
        check(r["new"] == "EDIT", "mode EDIT verified")
        await expect(Rejected, ex("start_program", {"confirm": "START"}, "ryan"), "start refused outside MEM")
        await ex("set_mode", {"mode": "MEM"}, "ryan")
        await ex("set_panel_key", {"key": "M.LCK", "on": False}, "ryan")
        await expect(Rejected, ex("start_program", {"confirm": "START", "require_machine_lock": True}, "ryan"),
                     "start refused when machine lock required but off")

        # --- data writes --------------------------------------------------------
        await expect(Rejected, ex("write_macro", {"variable": 500, "value": "20", "expected": "11"}, "ryan"),
                     "macro: wrong expected value refused")
        r = await ex("write_macro", {"variable": 500, "value": "20.5", "expected": "12.345"}, "ryan")
        check(r["old"] == "12.345" and r["new"] == "20.500", "macro #500 12.345 -> 20.500 verified")
        r = await ex("write_tool", {"tool": 12, "field": "length", "value": "123.5", "expected": "123.456"}, "ryan")
        check(r["new"] == "123.5000", "tool 12 length -> 123.5000 verified")
        r = await ex("write_tool", {"tool": 12, "field": "life", "value": "40", "expected": "57"}, "ryan")
        check(r["new"] == "40", "tool 12 life -> 40 verified")
        r = await ex("write_tool_name", {"tool": 14, "name": "DRILL 6.8", "expected": "DRILL 6"}, "ryan")
        check("DRILL 6.8" in r["new"], "tool 14 name rewritten in its row")
        r = await ex("write_work_offset", {"coordinate": "G054", "axis": "Z", "value": "-10.125", "expected": "3.75"}, "ryan")
        check(r["new"].endswith(",-10.125,0.000,0.000,0.000"), "G54 Z -> -10.125 verified, other axes kept")
        r = await ex("write_counter", {"counter": 2, "field": "target", "value": 300, "expected": 200}, "ryan")
        row = next(ln for ln in r["new"].splitlines() if ln.startswith("A02,"))
        check([x.strip() for x in row.split(",")] == ["A02", "1", "125", "300", "0"] and row == "A02,  1,   125,   300,     0",
              "counter 2 target -> 300 verified, control's padding kept")
        r = await ex("write_plc", {"address": "D10", "value": 1234, "expected": 0}, "ryan")
        check(r["new"] == 1234, "PLC D0010 -> 1234 verified")
        r = await ex("write_plc", {"address": "M11", "value": True, "expected": False}, "ryan")
        check(r["new"] is True, "PLC M00011 -> ON verified")
        sim.m.data_protection = 0
        await sim.render()
        await expect(Rejected, ex("write_macro", {"variable": 501, "value": "1", "expected": "0"}, "ryan"),
                     "data write refused with data protection key enabled")
        sim.m.data_protection = 1
        await sim.render()

        # --- machine refuses -> REFUSED, no lockout -------------------------------
        sim.m.status = 1  # sim refuses data writes while running even if we thought idle
        orig = ctl.read_state

        async def stale(t):
            s = await orig(t)
            s.status = "0"
            return s
        ctl.read_state = stale
        await expect(Refused, ex("write_macro", {"variable": 501, "value": "1", "expected": "0"}, "ryan"),
                     "machine Bad status reported as REFUSED")
        ctl.read_state = orig
        sim.m.status = 0
        await sim.render()
        check(not ctl.locked_out, "a clean refusal does not lock out")

        # --- uncertain outcome -> lockout -----------------------------------------
        real_connect = ctl._connect

        def lossy():
            cm = real_connect()

            class Wrap:
                async def __aenter__(self):
                    t = await cm.__aenter__()
                    orig_write = t.write

                    async def write(path, value, kind):
                        await orig_write(path, value, kind)
                        raise ConnectionError("link dropped after send")
                    t.write = write
                    return t

                async def __aexit__(self, *a):
                    return await cm.__aexit__(*a)
            return Wrap()
        ctl._connect = lossy
        await expect(Uncertain, ex("write_macro", {"variable": 502, "value": "2", "expected": "0"}, "ryan"),
                     "lost reply after write -> UNCERTAIN")
        ctl._connect = real_connect
        check(ctl.locked_out, "UNCERTAIN locks out further commands")
        await expect(Rejected, ex("set_mode", {"mode": "EDIT"}, "ryan"), "commands refused while locked out")
        await expect(Rejected, ex("set_panel_key", {"key": "SINGL", "on": False}, "ryan"),
                     "nothing at all runs while locked out")
        ctl.clear_lockout("ryan", "checked machine")
        check(not ctl.locked_out, "admin cleared lockout")

        # --- program names come back in other forms (real machine: select "1") ----
        from brother_cnc.write_core import same_program
        for a, b in [("1", "0001"), ("1", "O0001"), ("crazydrill", "MIKRON / CRAZYDRILL"),
                     ("O1000", "/O1000"), ("1000", "O1000")]:
            check(same_program(a, b), f"program {a!r} matches {b!r}")
        check(not same_program("1", "10") and not same_program("", ""), "different programs stay different")
        sim.echo_selected = lambda v: "O" + str(v).zfill(4)
        r = await ex("select_program", {"program": "1"}, "ryan")
        check(r["state"] == "VERIFIED", "select 1 verified although the node echoes O0001")
        sim.echo_selected = None
        await ex("select_program", {"program": "O1000"}, "ryan")

        # --- limits and decimals follow the manual / the control's own text ---------
        T_LIFE, MAC, POS = "Resources/DataBank/TOLN/T012/L97_R", "Resources/DataBank/MCRN/C500/Value", \
            "Resources/DataBank/POSN/G054"
        cur = await ctl.read_only([T_LIFE, MAC, POS])
        life = cur["values"][T_LIFE]
        r = await ex("write_tool", {"tool": 12, "field": "life", "value": "1234567", "expected": life}, "ryan")
        check(r["state"] == "VERIFIED", "tool life accepts 7 digits (manual 0-9999999)")
        await expect(Rejected, ex("write_tool", {"tool": 12, "field": "life", "value": "10000000",
                                                  "expected": "1234567"}, "ryan"), "tool life over 9999999 refused")
        await expect(Rejected, ex("write_tool", {"tool": 12, "field": "life_monitoring", "value": "0",
                                                  "expected": "1"}, "ryan"), "tool life unit 0 refused (1-5)")
        await expect(Rejected, ex("write_counter", {"counter": 1, "field": "target", "value": 1000000,
                                                     "expected": 50}, "ryan"), "counter over 6 digits refused")
        mac = str(cur["values"][MAC]).strip()
        places = len(mac.split(".")[1]) if "." in mac else 0
        r = await ex("write_macro", {"variable": 500, "value": "7.25", "expected": mac}, "ryan")
        check(r["state"] == "VERIFIED" and len(str(r["new"]).split(".")[1]) == places,
              f"macro written with the control's {places} decimals ({r.get('new')})")
        await expect(Rejected, ex("write_macro", {"variable": 500, "value": "7.2505", "expected": "7.25"}, "ryan"),
                     "macro with more decimals than the control keeps is refused, not rounded")
        await expect(Rejected, ex("write_work_offset", {"coordinate": "G054", "axis": "X", "value": "5.1234",
                                                         "expected": "1.25"}, "ryan"),
                     "offset with more decimals than the control keeps is refused, not rounded")

        # --- audit: everything the machine received was intended ---------------------
        rows = audit_rows()
        nodes = {r.get("node") or r.get("method") for r in rows if r["kind"] in ("write", "call")}
        allowed = {"Panel/Keys/M.LCK", "Panel/Keys/SINGL", "NC/MemoryOperation/SelectedProgram", "StartProgram",
                   "StopProgram", "NC/System/Mode", "Resources/DataBank/MCRN/C500/Value",
                   "Resources/DataBank/MCRN/C501/Value", "Resources/DataBank/MCRN/C502/Value",
                   "Resources/DataBank/TOLN/T012/L90_Z", "Resources/DataBank/TOLN/T012/L97_R",
                   "Resources/DataBank/TOLN/T014", "Resources/DataBank/POSN/G054",
                   "NC/ProductionMonitor/WKCNTR", "PLC/Data/D/D0010", "PLC/Data/M/M00011"}
        check(nodes <= allowed, f"machine received only intended targets ({len(nodes)} distinct)")
        starts = [r for r in rows if r.get("method") == "StartProgram" and r["accepted"]]
        check(len(starts) == 1, "exactly one program start reached the machine")
        states = [j["state"] for j in journal.tail(200)]
        check(states.count("UNCERTAIN") == 1 and "REFUSED" in states, "journal recorded VERIFIED/REFUSED/UNCERTAIN")
    finally:
        await sim.server.stop()
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} passed")
    return all(RESULTS)


if __name__ == "__main__":
    sys.exit(0 if asyncio.run(main()) else 1)
