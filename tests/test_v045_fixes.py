"""v0.4.5 regression tests: manual-checked PANEL/MEM codes and poller resilience.

Run: python tests/test_v045_fixes.py   (needs asyncua, no Home Assistant)
"""

import asyncio
import importlib.util
import pathlib
import sys
import types

PKG = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "brother_cnc"
pkg = types.ModuleType("brother_cnc")
pkg.__path__ = [str(PKG)]
sys.modules["brother_cnc"] = pkg
for mod in ("const", "parsers", "presets", "engine"):
    spec = importlib.util.spec_from_file_location(f"brother_cnc.{mod}", PKG / f"{mod}.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[f"brother_cnc.{mod}"] = m
    spec.loader.exec_module(m)

from brother_cnc import parsers as P  # noqa: E402
from brother_cnc.engine import Poller  # noqa: E402


def test_panel_override_codes():
    # Operation Manual II 3.6.5.10: rapid is a code; 999 = override prohibited.
    expected = {"0": "Speed 1", "3": "Speed 4", "4": "100%", "5": "0%", "9": "Prohibited"}
    for code, label in expected.items():
        p = P.parse_panel(f"S01,{code},90,110,0,0,1,1")
        assert p["rapid_ovr"] == label and p["rapid_ovr_code"] == code, (code, p)
    assert P.parse_panel("S01,7,90,110,0,0,1,1")["rapid_ovr"] == "UNKNOWN(7)"
    p = P.parse_panel("S01,4,999,999,0,0,1,1")
    assert p["feed_ovr"] is None and p["feed_ovr_prohibited"] is True
    assert p["spindle_ovr"] is None and p["spindle_ovr_prohibited"] is True
    p = P.parse_panel("S01,4,0,120,0,0,1,1")
    assert p["feed_ovr"] == 0 and p["feed_ovr_prohibited"] is False and p["spindle_ovr"] == 120


def test_mem_operation_status():
    # Operation Manual II 3.6.5.8: 0 reset, 1 operation, 2 temporary stop, 3 block stop.
    for code, status, running in (("0", "reset", False), ("1", "operation", True),
                                  ("2", "temporary_stop", None), ("3", "block_stop", None)):
        m = P.parse_mem(f"A01,'/','O1000',{code},0,0,2,0")
        assert m["operation_status"] == status and m["running"] is running, (code, m)
    assert P.parse_mem("A01,'/','O1000',8")["operation_status"] == "UNKNOWN(8)"
    assert P.parse_mem("")["operation_status"] is None


class FakeClient:
    url = "opc.tcp://fake:1"

    def __init__(self, fail_read_at=None):
        self.connected = False
        self.reads = 0
        self.connects = 0
        self.fail_read_at = fail_read_at

    async def connect(self):
        self.connected = True
        self.connects += 1

    async def disconnect(self):
        self.connected = False

    async def read(self, ids):
        self.reads += 1
        if self.reads == self.fail_read_at:
            raise ConnectionError("simulated link loss")
        return [(True, f"v{self.reads}", "Good") for _ in ids]


async def _run(poller, seconds):
    task = asyncio.create_task(poller.run())
    await asyncio.sleep(seconds)
    alive = not task.done()
    poller.stop()
    await task
    return alive


def test_callback_error_does_not_stop_polling():
    calls = {"n": 0}

    def on_update(changed, read):
        calls["n"] += 1
        if calls["n"] == 2:
            raise ValueError("simulated parser/entity failure")

    client = FakeClient()
    p = Poller(client, {"panel": ("ns=3;s=Panel/Data/PANEL", 1)}, on_update=on_update)
    alive = asyncio.run(_run(p, 3.5))
    assert alive and client.reads >= 3 and p.stats.callback_errors == 1, (alive, client.reads, p.stats)


def test_reconnect_is_counted():
    client = FakeClient(fail_read_at=2)
    p = Poller(client, {"panel": ("ns=3;s=Panel/Data/PANEL", 1)})
    asyncio.run(_run(p, 3.5))
    assert client.connects == 2 and p.stats.reconnects == 1, (client.connects, p.stats)


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("PASS", t.__name__)
    print(f"{len(tests)}/{len(tests)} passed")
