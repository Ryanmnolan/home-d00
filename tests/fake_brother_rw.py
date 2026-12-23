"""Fake Brother CNC-D00 OPC UA server WITH write nodes and program-control methods.

SIMULATOR ONLY. Nothing here talks to a real machine.

It extends the read-only test fixture with the nodes Home-D00 writes:
  NC/System/Mode, NC/MemoryOperation/SelectedProgram,
  NC/MemoryOperation/StartProgram | StopProgram | StartPalletProgram (methods),
  Panel/Keys/{B.SKIP,DRY,M.LCK,OP.STP,SINGL},
  Resources/DataBank/MCRN|MCRS/C500..C999/Value,
  Resources/DataBank/TOLN/Txxx and Txxx/Lxx_y leaves,
  Resources/DataBank/POSN/G054..G059, X001..X010, H001,
  PLC/Data/M/M00000..M00199, PLC/Data/D/D0000..D0199,
  NC/ProductionMonitor/WKCNTR.

Behaviour (kept close to Operation Manual II 4.2.3, simplified):
  * Writes to Mode / panel keys are reflected in PANEL K01 and Mode.
  * StartProgram is refused (BadInvalidState) unless Mode is MEM, status is
    reset, no alarm, doors closed, e-stop off and feed hold is released.
    It then runs a fake cycle for CYCLE_SECONDS and adds 1 to counter A01.
  * StopProgram(True) = feed hold (status 2 temporary stop); False releases it.
  * Data writes (macros, tools, offsets, counters) are refused while running
    or when data protection is enabled (PANEL S01 field 5 = 0).
  * Every Write and Call is appended to AUDIT_PATH as JSON so tests can prove
    exactly what a client sent.

Run:  python3 fake_brother_rw.py [port]      (default 48400)
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time

from asyncua import Server, ua
from asyncua.common.methods import uamethod

AUDIT_PATH = os.environ.get("FAKE_BROTHER_AUDIT", "/tmp/fake_brother_rw_audit.jsonl")
CYCLE_SECONDS = float(os.environ.get("FAKE_BROTHER_CYCLE", "20"))
BLANK = " " * 22
MODE_CODES = {"MNL": "0", "MDI": "1", "MEM": "2", "EDIT": "3"}
KEYS = ("B.SKIP", "OP.STP", "SINGL", "DRY", "M.LCK")  # K01 fields 2..6


class Machine:
    """Plain state; the OPC UA nodes are rendered from it."""

    def __init__(self) -> None:
        self.mode = "MEM"
        self.keys = {k: False for k in KEYS}
        self.keys["OP.STP"] = True
        self.coolant = True
        self.doors = [1, 0, 0]  # outer (often reads open), inner, side
        self.rapid, self.feed, self.spindle = "4", 90, 110
        self.estop = 0
        self.data_protection = 1  # 1 = disabled (writes allowed), 0 = enabled
        self.folder, self.program, self.selected = "/", "O1000", "O1000"
        self.status = 0  # 0 reset, 1 operation, 2 temporary stop, 3 block stop
        self.feed_hold = False
        self.alarm = False
        self.counters = {1: [3, 12, 50, 0], 2: [1, 125, 200, 0], 3: [2, 42, 100, 0], 4: [4, 8, 25, 0]}
        self.macros = {("MCRN", n): "0.000" for n in range(500, 1000)}
        self.macros.update({("MCRS", n): "0.0000" for n in range(500, 1000)})
        self.macros[("MCRN", 500)] = "12.345"
        self.tools = {
            12: ["123.4560", "0.0000", "5.0000", "0.0000", "1", "100", "10", "57", "'ENDMILL 10  '"],
            14: ["98.1000", "0.0000", "3.0000", "0.0000", "1", "100", "10", "80", "'DRILL 6     '"],
            16: ["110.0000", "0.0000", "4.0000", "0.0000", "1", "100", "10", "99", "'TAP M8, FINE'"],
        }
        self.tool_xy = {t: {"L90_X": "0.0000", "L90_Y": "0.0000", "L91_X": "0.0000", "L91_Y": "0.0000"} for t in self.tools}
        self.offsets = {f"G0{n}": ["0.000"] * 6 for n in range(54, 60)}
        self.offsets["G054"] = ["1.250", "2.500", "3.750", "0.000", "0.000", "0.000"]
        self.offsets.update({f"X{n:03d}": ["0.000"] * 6 for n in range(1, 11)})
        self.offsets["H001"] = ["0.000"] * 6
        self.plc_m = {n: False for n in range(200)}
        self.plc_d = {n: 0 for n in range(200)}
        self.cycle_task: asyncio.Task | None = None

    # ---- rendered tags --------------------------------------------------
    def panel(self) -> str:
        k = self.keys
        k01 = ",".join(["K01", MODE_CODES[self.mode], *("1" if k[x] else "0" for x in KEYS),
                        "1" if self.coolant else "0", "0"])
        d01 = "D01," + ",".join(str(d) for d in self.doors)
        s01 = f"S01,{self.rapid},{self.feed},{self.spindle},{self.estop},{self.data_protection},1,1"
        return "\r\n".join([k01, d01, s01]) + "\r\n"

    def mem(self) -> str:
        return f"A01,'{self.folder}','{self.program}',{self.status},0,0,{MODE_CODES[self.mode]},0"

    def alarm_text(self) -> str:
        first = ("04" + "2004" + "0" * 16) if self.alarm else BLANK
        return "E01," + ",".join([first] + [BLANK] * 35)

    def wkcntr(self) -> str:
        # Same padding as a real CNC-D00: "A01,  0,     2,     3,     0"
        def line(name, v):
            return f"{name},{v[0]:>3},{v[1]:>6},{v[2]:>6},{v[3]:>6}"
        rows = [line(f"A0{i}", [int(x) for x in self.counters[i]]) for i in range(1, 5)]
        rows += [line(f"B0{i}", [0, 0, 30, 0]) for i in range(1, 5)]
        return "\r\n".join(rows) + "\r\n"

    def toln(self) -> str:
        return "\r\n".join(f"T{t:03d}," + ",".join(f) for t, f in sorted(self.tools.items()))

    def posn(self) -> str:
        return "\r\n".join(f"{k}," + ",".join(v) for k, v in sorted(self.offsets.items()))

    def mcr(self, bank: str) -> str:
        return "\r\n".join(f"C{n},{self.macros[(bank, n)]}" for n in range(500, 1000))

    def pdsp(self) -> str:
        feed = "1200" if self.status == 1 else "0"
        spindle = "8000" if self.status == 1 else "0"
        return ("L01,0\r\nG01,01,17,22,40,43,50,501,54,64,67,69,80,90,94,97,98,0,321\r\nM01,03,08,97\r\n"
                "P01,-125.450,-210.200,-185.000,90,45,0,0,0,0,0,0,0\r\nP02,25,50,12,90,45,0,0,0,0,0,0,0\r\n"
                "P03,25.400,50.800,-12.700,90,45,0,0,0,0,0,0,0\r\nP04,0,12.5,0,0,0,0,0,0,0,0,0,0\r\n"
                f"X01,{feed},{spindle},1,12,14,5")


def audit(kind: str, **data) -> None:
    try:
        with open(AUDIT_PATH, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": round(time.time(), 3), "kind": kind, **data}, default=str) + "\n")
    except OSError:
        pass


class Sim:
    def __init__(self, port: int) -> None:
        self.port = port
        self.m = Machine()
        self.server = Server()
        self.nodes: dict[str, object] = {}
        self.idx = 3
        self._applying = False

    # ---- build ----------------------------------------------------------
    async def build(self) -> Server:
        s = self.server
        await s.init()
        s.set_endpoint(f"opc.tcp://127.0.0.1:{self.port}")
        await s.register_namespace("http://brother.example/types")
        self.idx = await s.register_namespace("http://brother.example/cnc")
        assert self.idx == 3, self.idx
        root = await s.nodes.objects.add_object(ua.NodeId("Brother", self.idx), "Brother")
        self.root = root
        ro = {
            "Panel/Data/PANEL": self.m.panel(), "NC/MemoryOperation/MEM": self.m.mem(),
            "NC/Alarm/ALARM": self.m.alarm_text(), "NC/System/PDSP": self.m.pdsp(),
            "ATC/Data/ATCTLD": "\r\n".join(f"M{i:02d},{0 if i == 6 else (i - 1) + 10}" for i in range(2, 30)),
            "Resources/DataBank/TOLN": self.m.toln(), "Resources/DataBank/POSN": self.m.posn(),
            "Resources/DataBank/MCRS": self.m.mcr("MCRS"), "Resources/DataBank/MCRN": self.m.mcr("MCRN"),
            "NC/System/VER": "M01,'SIM-D00-RW'\r\nV01,'SIM-RW-1','MAIN','LOCAL'",
            "NC/MemoryOperation/RunningProgram": ["", "", "0"],
        }
        for path, value in ro.items():
            self.nodes[path] = await root.add_variable(ua.NodeId(path, self.idx), path.split("/")[-1], value)
        rw_str = {
            "NC/System/Mode": self.m.mode,
            "NC/MemoryOperation/SelectedProgram": self.m.selected,
            "NC/ProductionMonitor/WKCNTR": self.m.wkcntr(),
            "Resources/DataBank/MCRN/CurrentDataBank": "BANK1",
            "Resources/DataBank/MCRS/CurrentDataBank": "BANK1",
            "Resources/DataBank/TOLN/CurrentDataBank": "BANK1",
            "Resources/DataBank/POSN/CurrentDataBank": "BANK1",
        }
        for (bank, n), v in self.m.macros.items():
            rw_str[f"Resources/DataBank/{bank}/C{n}/Value"] = v
        for t, f in self.m.tools.items():
            rw_str[f"Resources/DataBank/TOLN/T{t:03d}"] = f"T{t:03d}," + ",".join(f)
            leaves = {"L90_Z": f[0], "L91_Z": f[1], "L90_R": f[2], "L91_R": f[3], "L97_Q": f[4],
                      "L97_V": f[5], "L97_W": f[6], "L97_R": f[7], **self.m.tool_xy[t]}
            for leaf, v in leaves.items():
                rw_str[f"Resources/DataBank/TOLN/T{t:03d}/{leaf}"] = v
        for sym, vals in self.m.offsets.items():
            rw_str[f"Resources/DataBank/POSN/{sym}"] = f"{sym}," + ",".join(vals)
        for path, value in rw_str.items():
            node = await root.add_variable(ua.NodeId(path, self.idx), path.split("/")[-1],
                                           ua.Variant(value, ua.VariantType.String))
            await node.set_writable()
            self.nodes[path] = node
        for key in KEYS:
            path = f"Panel/Keys/{key}"
            node = await root.add_variable(ua.NodeId(path, self.idx), key, ua.Variant(self.m.keys[key], ua.VariantType.Boolean))
            await node.set_writable()
            self.nodes[path] = node
        for n in range(200):
            p = f"PLC/Data/M/M{n:05d}"
            node = await root.add_variable(ua.NodeId(p, self.idx), f"M{n:05d}", ua.Variant(False, ua.VariantType.Boolean))
            await node.set_writable()
            self.nodes[p] = node
            p = f"PLC/Data/D/D{n:04d}"
            node = await root.add_variable(ua.NodeId(p, self.idx), f"D{n:04d}", ua.Variant(0, ua.VariantType.Int16))
            await node.set_writable()
            self.nodes[p] = node
        # A node that exists but is NOT writable, to prove access checks work.
        self.nodes["NC/System/PRTCTD"] = await root.add_variable(
            ua.NodeId("NC/System/PRTCTD", self.idx), "PRTCTD", ua.Variant(b"", ua.VariantType.ByteString))

        mo = await root.add_object(ua.NodeId("NC/MemoryOperation", self.idx), "MemoryOperation")
        self.mem_obj = mo
        await mo.add_method(ua.NodeId("NC/MemoryOperation/StartProgram", self.idx), "StartProgram",
                            self._start, [ua.VariantType.String], [])
        await mo.add_method(ua.NodeId("NC/MemoryOperation/StartPalletProgram", self.idx), "StartPalletProgram",
                            self._start_pallet, [ua.VariantType.String], [])
        await mo.add_method(ua.NodeId("NC/MemoryOperation/StopProgram", self.idx), "StopProgram",
                            self._stop, [ua.VariantType.Boolean], [])
        self._hook_writes()
        return s

    def _hook_writes(self) -> None:
        svc = self.server.iserver.attribute_service
        orig = svc.write
        sim = self

        async def write(params, *args, **kwargs):
            results = []
            for wv in params.NodesToWrite:
                nid = wv.NodeId.to_string()
                single = ua.WriteParameters()
                single.NodesToWrite.append(wv)
                if ";s=" not in nid:  # server-internal housekeeping (status, time)
                    results.extend(await orig(single, *args, **kwargs))
                    continue
                path = nid.split(";s=", 1)[1]
                value = wv.Value.Value.Value if wv.Value and wv.Value.Value else None
                verdict = sim._validate_write(path, value)
                if verdict is not None:
                    audit("write", node=path, value=value, accepted=False, status=ua.StatusCode(verdict).name)
                    results.append(ua.StatusCode(verdict))
                    continue
                res = await orig(single, *args, **kwargs)
                good = bool(res) and res[0].is_good()
                audit("write", node=path, value=value, accepted=good, status=res[0].name if res else None)
                results.extend(res)
                if good:
                    sim._pending.append((path, value))
            return results

        self._pending: list[tuple[str, object]] = []
        svc.write = write

    # ---- write rules ------------------------------------------------------
    def _validate_write(self, path: str, value):
        m = self.m
        data_paths = ("Resources/DataBank/", "NC/ProductionMonitor/WKCNTR")
        if path.startswith(data_paths):
            if m.status != 0:
                return ua.StatusCodes.BadInvalidState
            if m.data_protection == 0:
                return ua.StatusCodes.BadUserAccessDenied
        if path == "NC/System/Mode":
            if value not in MODE_CODES:
                return ua.StatusCodes.BadOutOfRange
            if m.status != 0:
                return ua.StatusCodes.BadInvalidState
        if path in ("Panel/Keys/M.LCK", "Panel/Keys/DRY") and m.status != 0:
            return ua.StatusCodes.BadInvalidState
        if path == "NC/MemoryOperation/SelectedProgram" and m.status != 0:
            return ua.StatusCodes.BadInvalidState
        return None

    async def _apply_pending(self) -> None:
        while self._pending:
            path, value = self._pending.pop(0)
            m = self.m
            if path == "NC/System/Mode":
                m.mode = value
            elif path.startswith("Panel/Keys/"):
                m.keys[path.rsplit("/", 1)[1]] = bool(value)
            elif path == "NC/MemoryOperation/SelectedProgram":
                m.program = str(value)
                echo = getattr(self, "echo_selected", None)
                m.selected = echo(value) if echo else str(value)
            elif "/MCRN/C" in path or "/MCRS/C" in path:
                bank = "MCRN" if "/MCRN/" in path else "MCRS"
                m.macros[(bank, int(path.split("/C")[-1].split("/")[0]))] = str(value)
            elif path.startswith("Resources/DataBank/TOLN/T"):
                rest = path.split("TOLN/T", 1)[1]
                tool = int(rest[:3])
                if "/" in rest:
                    leaf = rest.split("/", 1)[1]
                    idx = {"L90_Z": 0, "L91_Z": 1, "L90_R": 2, "L91_R": 3, "L97_Q": 4, "L97_V": 5, "L97_W": 6, "L97_R": 7}.get(leaf)
                    if idx is not None:
                        m.tools[tool][idx] = str(value)
                    else:
                        m.tool_xy[tool][leaf] = str(value)
                    await self._set_str(f"Resources/DataBank/TOLN/T{tool:03d}", f"T{tool:03d}," + ",".join(m.tools[tool]))
                else:
                    parts = str(value).split(",")
                    m.tools[tool] = parts[1:10]
            elif path.startswith("Resources/DataBank/POSN/"):
                sym = path.rsplit("/", 1)[1]
                m.offsets[sym] = str(value).split(",")[1:7]
            elif path == "NC/ProductionMonitor/WKCNTR":
                for line in str(value).splitlines():
                    p = line.strip().split(",")
                    if len(p) == 5 and p[0] in ("A01", "A02", "A03", "A04"):
                        m.counters[int(p[0][2])] = [int(x) for x in p[1:]]
            elif path.startswith("PLC/Data/M/"):
                m.plc_m[int(path[-5:])] = bool(value)
            elif path.startswith("PLC/Data/D/"):
                m.plc_d[int(path[-4:])] = int(value)
        await self.render()

    async def _put(self, path: str, value, vtype=None) -> None:
        variant = ua.Variant(value, vtype) if vtype else ua.Variant(value)
        await self.server.write_attribute_value(self.nodes[path].nodeid, ua.DataValue(variant))

    async def _set_str(self, path: str, value: str) -> None:
        await self._put(path, value, ua.VariantType.String)

    async def render(self) -> None:
        m = self.m
        await self._put("Panel/Data/PANEL", m.panel())
        await self._put("NC/MemoryOperation/MEM", m.mem())
        await self._put("NC/Alarm/ALARM", m.alarm_text())
        await self._put("NC/System/PDSP", m.pdsp())
        await self._put("Resources/DataBank/TOLN", m.toln())
        await self._put("Resources/DataBank/POSN", m.posn())
        await self._put("Resources/DataBank/MCRS", m.mcr("MCRS"))
        await self._put("Resources/DataBank/MCRN", m.mcr("MCRN"))
        await self._set_str("NC/ProductionMonitor/WKCNTR", m.wkcntr())
        await self._set_str("NC/System/Mode", m.mode)
        run = [m.program, m.program, "10"] if m.status else ["", "", "0"]
        await self._put("NC/MemoryOperation/RunningProgram", run)

    # ---- methods ----------------------------------------------------------
    def _start_refusal(self) -> str | None:
        m = self.m
        if m.mode != "MEM":
            return "mode is not MEM"
        if m.status != 0:
            return "not in reset state"
        if m.alarm:
            return "alarm active"
        if m.doors[1] or m.doors[2]:
            return "door open"
        if m.estop:
            return "emergency stop"
        if m.feed_hold:
            return "feed hold lit"
        return None

    async def _do_start(self, kind: str, program: str):
        refusal = self._start_refusal()
        audit("call", method=kind, args=[program], accepted=refusal is None, reason=refusal)
        if refusal:
            raise ua.UaStatusCodeError(ua.StatusCodes.BadInvalidState)
        if program:
            self.m.program = self.m.selected = program
        self.m.status = 1
        await self.render()
        self.m.cycle_task = asyncio.create_task(self._cycle())
        return None

    @uamethod
    async def _start(self, parent, program):
        return await self._do_start("StartProgram", program or "")

    @uamethod
    async def _start_pallet(self, parent, program):
        return await self._do_start("StartPalletProgram", program or "")

    @uamethod
    async def _stop(self, parent, hold):
        audit("call", method="StopProgram", args=[hold], accepted=True)
        m = self.m
        m.feed_hold = bool(hold)
        if hold and m.status == 1:
            m.status = 2
        elif not hold and m.status == 2:
            m.status = 1
        await self.render()
        return None

    async def _cycle(self) -> None:
        elapsed = 0.0
        while elapsed < CYCLE_SECONDS:
            await asyncio.sleep(0.25)
            if self.m.status == 1:
                elapsed += 0.25
            elif self.m.status == 0:
                return
        self.m.status = 0
        self.m.counters[1][1] += 1
        await self.render()
        audit("event", what="cycle complete", counter_1=self.m.counters[1][1])

    async def run_forever(self) -> None:
        async with self.server:
            print(f"fake Brother (read/write) on opc.tcp://127.0.0.1:{self.port}  audit: {AUDIT_PATH}", flush=True)
            while True:
                await self._apply_pending()
                await asyncio.sleep(0.1)


async def start(port: int = 48400) -> Sim:
    """For tests: build and start, returns the Sim (call sim.server.stop())."""
    sim = Sim(port)
    await sim.build()
    await sim.server.start()
    sim._applier = asyncio.create_task(_applier(sim))
    return sim


async def _applier(sim: Sim) -> None:
    while True:
        await sim._apply_pending()
        await asyncio.sleep(0.05)


async def _main(port: int) -> None:
    sim = Sim(port)
    await sim.build()
    await sim.run_forever()


if __name__ == "__main__":
    asyncio.run(_main(int(sys.argv[1]) if len(sys.argv) > 1 else 48400))
