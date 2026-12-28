"""Write command engine for Home-D00. No Home Assistant imports.

Every command:
  1. validates its own arguments (named commands only, no generic write),
  2. opens ONE short OPC UA session,
  3. reads the live machine state and checks the command's interlocks,
  4. for data writes, checks the current value equals the caller's expected value
     and that the node is writable for this user,
  5. records INTENT in an fsync'd journal, sends exactly one write or call,
  6. reads back and records VERIFIED, REFUSED (the machine said no; nothing changed)
     or UNCERTAIN (no clear answer). UNCERTAIN locks out every command until an
     person has checked the machine and cleared it.

This is not a safety system. It does not replace the machine's own interlocks,
e-stop or feed hold.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
import csv
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import re
import time
import uuid
from typing import Any, Protocol

from .write_const import (
    KEYS_IDLE_ONLY,
    MODE_CODE,
    MODES,
    N_ALARM,
    N_MEM,
    N_MEMOP,
    N_MODE,
    N_PANEL,
    N_SELECTED,
    N_START,
    N_START_PALLET,
    N_WKCNTR,
    OFFSET_AXES,
    PANEL_KEYS,
    TOOL_FIELDS,
)


def program_key(name: Any) -> str:
    """Compare program names the way the control shows them: last folder part,
    no case, no leading O on O-numbers, no leading zeros on numbers."""
    n = re.split(r"[\\/:]", str(name or "").strip())[-1].strip().upper()
    if re.fullmatch(r"O\d+", n):
        n = n[1:]
    if n.isdigit():
        n = str(int(n))
    return n


def same_program(a: Any, b: Any) -> bool:
    return program_key(a) == program_key(b) != ""


class Rejected(Exception):
    """Refused before anything was sent to the machine."""


class Refused(Exception):
    """The machine answered with a Bad status: nothing was changed."""


class Uncertain(Exception):
    """Sent, but the outcome is not known. Commands lock out."""


class Transport(Protocol):
    async def read(self, path: str) -> Any: ...
    async def writable(self, path: str) -> str | None: ...  # None = ok, else reason
    async def write(self, path: str, value: Any, kind: str) -> None: ...  # raises Refused/other
    async def call(self, obj: str, method: str, value: Any, kind: str) -> None: ...


# ---------------------------------------------------------------------------
# Machine state
# ---------------------------------------------------------------------------
def _rows(text: Any) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for line in str(text or "").replace("\x00", "").splitlines():
        line = line.strip()
        if not line:
            continue
        fields = next(csv.reader([line], quotechar="'", skipinitialspace=True))
        out[fields[0].strip()] = [f.strip() for f in fields[1:]]
    return out


@dataclass
class MachineState:
    mode: str | None
    mode_code: str | None
    status: str | None  # MEM: 0 reset, 1 operation, 2 temporary stop, 3 block stop
    program: str | None
    keys: dict[str, bool | None]
    doors: dict[str, bool | None]
    estop: bool | None
    data_protection_disabled: bool | None
    alarms: int
    operator_messages: int
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def idle(self) -> bool:
        return self.status == "0"

    def summary(self) -> dict[str, Any]:
        return {"mode": self.mode, "status": {"0": "reset", "1": "operation", "2": "temporary_stop",
                                              "3": "block_stop"}.get(self.status or "", self.status),
                "program": self.program, "keys": self.keys, "doors": self.doors, "estop": self.estop,
                "data_protection_disabled": self.data_protection_disabled,
                "alarms": self.alarms, "operator_messages": self.operator_messages}


def parse_state(panel: Any, mem: Any, alarm: Any, mode: Any) -> MachineState:
    p = _rows(panel)
    k01, d01, s01 = p.get("K01", []), p.get("D01", []), p.get("S01", [])
    bit = lambda f, i: (f[i] == "1") if i < len(f) and f[i] in ("0", "1") else None  # noqa: E731
    keys = {"B.SKIP": bit(k01, 1), "OP.STP": bit(k01, 2), "SINGL": bit(k01, 3), "DRY": bit(k01, 4),
            "M.LCK": bit(k01, 5)}
    doors = {"outer": bit(d01, 0), "inner": bit(d01, 1), "side": bit(d01, 2)}
    m = _rows(mem).get("A01", [])
    alarms = oms = 0
    line = next((ln for ln in str(alarm or "").splitlines() if ln.startswith("E01,")), "")
    for slot in line.split(",")[1:]:
        if slot.strip():
            if slot[:2] == "90":
                oms += 1
            else:
                alarms += 1
    mode_s = str(mode).strip().upper() if mode is not None else None
    return MachineState(
        mode=mode_s, mode_code=k01[0] if k01 else None,
        status=m[2] if len(m) > 2 else None, program=m[1] if len(m) > 1 else None,
        keys=keys, doors=doors, estop=bit(s01, 3), data_protection_disabled=bit(s01, 4),
        alarms=alarms, operator_messages=oms, raw={"panel": panel, "mem": mem})


# ---------------------------------------------------------------------------
# Value helpers
# ---------------------------------------------------------------------------
def dec(value: Any, limit: str, places: int, what: str) -> Decimal:
    text = str(value).strip()
    if not re.fullmatch(r"[+-]?\d{1,7}(\.\d{0,%d})?" % places, text):
        raise Rejected(f"{what}: give a plain number with at most {places} decimals")
    try:
        d = Decimal(text)
    except InvalidOperation as err:
        raise Rejected(f"{what}: not a number") from err
    if abs(d) > Decimal(limit):
        raise Rejected(f"{what}: outside ±{limit}")
    return d


def integer(value: Any, low: int, high: int, what: str) -> int:
    text = str(value).strip()
    if not re.fullmatch(r"[+-]?\d{1,9}", text):
        raise Rejected(f"{what}: give a whole number")
    n = int(text)
    if not low <= n <= high:
        raise Rejected(f"{what}: outside {low}..{high}")
    return n


def same_number(a: Any, b: Any) -> bool:
    try:
        return Decimal(str(a).strip()) == Decimal(str(b).strip())
    except (InvalidOperation, ValueError):
        return False


def fmt_like(template: str, value: Decimal) -> str:
    """Format value with the same number of decimals as the controller's own text.

    A value with more decimals than the control keeps is refused, never rounded."""
    places = len(template.split(".", 1)[1]) if "." in template else 3
    if value != value.quantize(Decimal(1).scaleb(-places)):
        raise Rejected(f"{value} has more decimals than the control keeps here ({places}); nothing written")
    return f"{value:.{places}f}"


def parse_plc_allowlist(text: str) -> set[str]:
    """'M01000-M01010, D0100, D0200-D0205' -> explicit address set."""
    out: set[str] = set()
    for part in re.split(r"[,\s]+", (text or "").strip().upper()):
        if not part:
            continue
        m = re.fullmatch(r"([MD])(\d+)(?:-[MD]?(\d+))?", part)
        if not m:
            raise ValueError(f"Bad PLC address or range: {part}")
        kind, a, b = m.group(1), int(m.group(2)), int(m.group(3) or m.group(2))
        if b < a or b - a > 256:
            raise ValueError(f"Bad PLC range: {part}")
        width, top = (5, 10239) if kind == "M" else (4, 8191)
        if b > top:
            raise ValueError(f"PLC address out of range: {part}")
        out |= {f"{kind}{n:0{width}d}" for n in range(a, b + 1)}
    return out


# ---------------------------------------------------------------------------
# Journal
# ---------------------------------------------------------------------------
class Journal:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def append(self, event: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        row = {"utc": datetime.now(timezone.utc).isoformat(), **event}
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, default=str) + "\n")
            fh.flush()
            os.fsync(fh.fileno())

    def tail(self, n: int = 20) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()[-n:]
        return [json.loads(x) for x in lines if x.strip()]

    def unresolved(self) -> bool:
        if not self.path.exists():
            return False
        latest: dict[str, str] = {}
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("id") == "*":  # lockout cleared after a machine check
                latest = {}
                continue
            latest[row.get("id", "")] = row.get("state", "")
        return any(v in ("INTENT", "UNCERTAIN") for v in latest.values())


# ---------------------------------------------------------------------------
# Controller
# ---------------------------------------------------------------------------
@dataclass
class Plan:
    """What a validated command will do."""

    command: str
    check: Callable[[MachineState], str | None]
    run: Callable[[Transport, MachineState], Awaitable[dict[str, Any]]]
    target: str


def _need_idle(s: MachineState) -> str | None:
    if s.status is None:
        return "Machine run state unknown"
    if not s.idle:
        return "Machine must be in reset (not running, held or block-stopped)"
    return None


def _need_data(s: MachineState) -> str | None:
    if (r := _need_idle(s)):
        return r
    if s.data_protection_disabled is not True:
        return "Data protection key is enabled (or unknown); turn it off at the machine"
    return None


class Controller:
    def __init__(self, connect: Callable[[], Any], journal: Journal, *,
                 plc_allow: set[str] | None = None, allow_om: bool = False,
                 verify_timeout: float = 5.0) -> None:
        """connect() must return an async context manager yielding a Transport."""
        self._connect = connect
        self.journal = journal
        self.plc_allow = plc_allow or set()
        self.allow_om = allow_om
        self.verify_timeout = verify_timeout
        self.lock = asyncio.Lock()
        self.last: dict[str, Any] | None = None
        self.listeners: list[Callable[[], None]] = []
        self._locked = journal.unresolved()  # file read: build the Controller off the event loop

    @property
    def locked_out(self) -> bool:
        return self._locked

    def clear_lockout(self, operator: str, note: str) -> None:
        self.journal.append({"id": "*", "state": "CLEARED", "operator": operator, "note": note})
        self._locked = self.journal.unresolved()

    # ---- public entry ------------------------------------------------------
    async def execute(self, command: str, params: dict[str, Any], operator: str) -> dict[str, Any]:
        plan = self.plan(command, params)
        if self.locked_out:
            raise Rejected("Locked out by an UNCERTAIN command. Check the machine, then clear the lockout.")
        if self.lock.locked():
            raise Rejected("Another command is in progress; nothing queued")
        async with self.lock:
            async with self._connect() as t:
                state = await self.read_state(t)
                reason = plan.check(state)
                if reason:
                    raise Rejected(reason)
                tx = uuid.uuid4().hex[:12]
                base = {"id": tx, "command": command, "target": plan.target, "operator": operator,
                        "params": params, "before": state.summary()}
                await asyncio.to_thread(self.journal.append, {**base, "state": "INTENT"})
                self._locked = True  # until this transaction resolves
                try:
                    result = await plan.run(t, state)
                except Refused as err:
                    await asyncio.to_thread(self.journal.append, {**base, "state": "REFUSED", "error": str(err)})
                    self._locked = await asyncio.to_thread(self.journal.unresolved)
                    self._set_last({**base, "state": "REFUSED", "error": str(err)})
                    raise
                except Rejected as err:  # a late check inside run(), before anything was sent
                    await asyncio.to_thread(self.journal.append, {**base, "state": "REJECTED", "error": str(err)})
                    self._locked = await asyncio.to_thread(self.journal.unresolved)
                    raise
                except BaseException as err:
                    row = {**base, "state": "UNCERTAIN", "error": f"{type(err).__name__}: {err}"}
                    try:
                        await asyncio.to_thread(self.journal.append, row)
                    finally:
                        self._set_last(row)
                    if isinstance(err, asyncio.CancelledError):
                        raise
                    raise Uncertain(f"Outcome unknown ({type(err).__name__}). Check the machine; "
                                    "commands are locked until the lockout is cleared.") from err
                row = {**base, "state": "VERIFIED", **result}
                await asyncio.to_thread(self.journal.append, row)
                self._locked = await asyncio.to_thread(self.journal.unresolved)
                self._set_last(row)
                return row

    async def read_only(self, paths: list[str]) -> dict[str, Any]:
        async with self._connect() as t:
            state = await self.read_state(t)
            values = {p: await t.read(p) for p in paths}
        return {"state": state.summary(), "values": values}

    def _set_last(self, row: dict[str, Any]) -> None:
        self.last = row
        for cb in list(self.listeners):
            cb()

    @staticmethod
    async def read_state(t: Transport) -> MachineState:
        return parse_state(await t.read(N_PANEL), await t.read(N_MEM), await t.read(N_ALARM),
                           await t.read(N_MODE))

    async def _wait_for(self, t: Transport, pred: Callable[[MachineState], bool]) -> MachineState:
        deadline = time.monotonic() + self.verify_timeout
        while True:
            s = await self.read_state(t)
            if pred(s) or time.monotonic() > deadline:
                return s
            await asyncio.sleep(0.25)

    # ---- data write helper -------------------------------------------------
    async def _verified_write(self, t: Transport, path: str, value: Any, kind: str,
                              expected: Any | None, equal: Callable[[Any, Any], bool],
                              noop_ok: bool = False) -> dict[str, Any]:
        before = await t.read(path)
        if expected is not None and not equal(before, expected):
            raise Rejected(f"Current value is {before!r}, not the expected {expected!r}; nothing written")
        if equal(before, value):
            if noop_ok:  # a state request (key, program) that already holds
                return {"node": path, "old": before, "new": before, "unchanged": True}
            raise Rejected("Value is already set; nothing written")
        why = await t.writable(path)
        if why:
            raise Rejected(why)
        await t.write(path, value, kind)
        after = await t.read(path)
        if not equal(after, value):
            raise RuntimeError(f"Readback {after!r} does not match {value!r}")
        return {"node": path, "old": before, "new": after}

    # ---- command catalogue -------------------------------------------------
    def plan(self, command: str, p: dict[str, Any]) -> Plan:
        maker = getattr(self, f"_plan_{command}", None)
        if maker is None:
            raise Rejected(f"Unknown command {command}")
        return maker(p)

    def _plan_set_mode(self, p):
        mode = str(p.get("mode", "")).upper()
        if mode not in MODES:
            raise Rejected(f"Mode must be one of {', '.join(MODES)}")

        async def run(t, s):
            if s.mode == mode:
                return {"node": N_MODE, "old": s.mode, "new": s.mode, "unchanged": True}
            await t.write(N_MODE, mode, "String")
            after = await self._wait_for(t, lambda x: x.mode == mode and MODE_CODE.get(x.mode_code or "") == mode)
            if after.mode != mode or MODE_CODE.get(after.mode_code or "") != mode:
                raise RuntimeError(f"Mode reads {after.mode} after writing {mode}")
            return {"node": N_MODE, "old": s.mode, "new": after.mode}
        return Plan("set_mode", _need_idle, run, N_MODE)

    def _plan_set_panel_key(self, p):
        key = str(p.get("key", "")).upper()
        if key not in PANEL_KEYS:
            raise Rejected(f"Key must be one of {', '.join(PANEL_KEYS)}")
        on = p.get("on")
        if not isinstance(on, bool):
            raise Rejected("on must be true or false")
        path = f"Panel/Keys/{key}"
        check = _need_idle if key in KEYS_IDLE_ONLY else (lambda s: None if s.status is not None else "Run state unknown")

        async def run(t, s):
            res = await self._verified_write(t, path, on, "Boolean", None, lambda a, b: bool(a) == bool(b),
                                             noop_ok=True)
            after = await self._wait_for(t, lambda x: x.keys.get(key) == on)
            res["panel_shows"] = after.keys.get(key)
            return res
        return Plan("set_panel_key", check, run, path)

    def _plan_select_program(self, p):
        prog = str(p.get("program", "")).strip()
        if not re.fullmatch(r"[A-Za-z0-9_.\-/]{1,64}", prog):
            raise Rejected("Program name: 1-64 letters, digits, _ . - / only")

        async def run(t, s):
            try:
                return await self._verified_write(t, N_SELECTED, prog, "String", None, same_program,
                                                  noop_ok=True)
            except RuntimeError:
                # The node may echo the name in another form (folder, O-number, zeros).
                # Trust the selection when the control's own MEM program now matches.
                after = await self._wait_for(t, lambda x: same_program(x.program, prog))
                if not same_program(after.program, prog):
                    raise
                return {"node": N_SELECTED, "old": s.program, "new": after.program}
        return Plan("select_program", _need_idle, run, N_SELECTED)

    def _start_check(self, require_mlock: bool):
        def check(s: MachineState) -> str | None:
            if s.mode != "MEM" or MODE_CODE.get(s.mode_code or "") != "MEM":
                return f"Machine must be in MEM mode (reads {s.mode} / panel {MODE_CODE.get(s.mode_code or '')})"
            if (r := _need_idle(s)):
                return r
            if s.alarms:
                return f"{s.alarms} active alarm(s); clear them at the machine"
            if s.operator_messages and not self.allow_om:
                return "Operator message active; clear it at the machine"
            if s.estop is not False:
                return "Emergency stop is on (or unknown)"
            if s.doors.get("inner") is not False or s.doors.get("side") is not False:
                return "Inner and side doors must read closed"
            if require_mlock and s.keys.get("M.LCK") is not True:
                return "Machine lock required for this start (require_machine_lock is on)"
            return None
        return check

    def _plan_start(self, p, method: str, name: str):
        if str(p.get("confirm", "")) != "START":
            raise Rejected('Type START in confirm to start the program')
        prog = str(p.get("program", "") or "").strip()
        if prog and not re.fullmatch(r"[A-Za-z0-9_.\-/]{1,64}", prog):
            raise Rejected("Program name: 1-64 letters, digits, _ . - / only")

        async def run(t, s):
            steps = []
            check = self._start_check(bool(p.get("require_machine_lock", False)))
            s2 = await self.read_state(t)
            if (r := check(s2)):
                raise Rejected(f"Changed before start: {r}")
            arg = prog or str(await t.read(N_SELECTED) or "").strip()
            await t.call(N_MEMOP, method, arg, "String")
            steps.append(f"{name} sent ({arg or 'blank'})")
            after = await self._wait_for(t, lambda x: x.status in ("1", "2", "3"))
            if after.status not in ("1", "2", "3"):
                raise RuntimeError(f"Start sent but run state still {after.status}")
            return {"node": method, "steps": steps, "program": after.program, "after": after.summary()}
        return Plan(name, self._start_check(bool(p.get("require_machine_lock", False))), run, method)

    def _plan_start_program(self, p):
        return self._plan_start(p, N_START, "start_program")

    def _plan_start_pallet_program(self, p):
        return self._plan_start(p, N_START_PALLET, "start_pallet_program")

    def _plan_write_macro(self, p):
        bank = str(p.get("bank", "MCRN")).upper()
        if bank not in ("MCRN", "MCRS"):
            raise Rejected("bank must be MCRN or MCRS")
        var = integer(p.get("variable"), 500, 999, "variable")
        # Decimals follow the control's own text for this variable (3 metric, 4 inch or
        # with the smallest-unit option), like tool and offset writes.
        value = dec(p.get("value"), "999999.999", 4, "value")
        expected = dec(p.get("expected"), "999999.999", 4, "expected")
        path = f"Resources/DataBank/{bank}/C{var}/Value"

        async def run(t, s):
            current = str(await t.read(path)).strip()
            return await self._verified_write(t, path, fmt_like(current, value), "String", str(expected),
                                              same_number)
        return Plan("write_macro", _need_data, run, path)

    @staticmethod
    def _tool_path(p) -> tuple[int, str]:
        tool = integer(p.get("tool"), 1, 299, "tool")
        if 99 < tool < 201:
            raise Rejected("tool must be 1-99 or 201-299")
        return tool, f"Resources/DataBank/TOLN/T{tool:03d}"

    def _plan_write_tool(self, p):
        tool, base = self._tool_path(p)
        fld = str(p.get("field", ""))
        if fld not in TOOL_FIELDS:
            raise Rejected(f"field must be one of {', '.join(TOOL_FIELDS)}")
        leaf, kind, limit = TOOL_FIELDS[fld]
        path = f"{base}/{leaf}"
        if kind == "dec":
            value = dec(p.get("value"), limit, 4, fld)
            expected = dec(p.get("expected"), limit, 4, "expected")
        else:
            lo, hi = (int(x) for x in limit.split(":"))
            value = integer(p.get("value"), lo, hi, fld)
            expected = integer(p.get("expected"), 0, hi, "expected")

        async def run(t, s):
            current = str(await t.read(path))
            text = fmt_like(current, value) if kind == "dec" else str(value)
            return await self._verified_write(t, path, text, "String", str(expected), same_number)
        return Plan("write_tool", _need_data, run, path)

    def _plan_write_tool_name(self, p):
        tool, path = self._tool_path(p)
        name = str(p.get("name", ""))
        expected = str(p.get("expected", ""))
        if not re.fullmatch(r"[A-Za-z0-9 _.\-+#/]{0,12}", name):
            raise Rejected("name: up to 12 characters, no quotes or commas")

        async def run(t, s):
            row = str(await t.read(path)).strip()
            fields = next(csv.reader([row], quotechar="'", skipinitialspace=False))
            if len(fields) < 10 or fields[0].strip() != f"T{tool:03d}":
                raise Rejected(f"Unexpected tool row format: {row[:60]!r}")
            if fields[9].strip() != expected.strip():
                raise Rejected(f"Current name is {fields[9].strip()!r}, not {expected!r}")
            m = re.search(r"'[^']*'", row)
            if not m:
                raise Rejected("Tool row has no quoted name")
            text = row[:m.start()] + f"'{name.ljust(12)}'" + row[m.end():]

            def eq(a, b):
                fa = next(csv.reader([str(a).strip()], quotechar="'"))
                fb = next(csv.reader([str(b).strip()], quotechar="'"))
                return [x.strip() for x in fa[:10]] == [x.strip() for x in fb[:10]]
            return await self._verified_write(t, path, text, "String", None, eq)
        return Plan("write_tool_name", _need_data, run, path)

    def _plan_write_work_offset(self, p):
        sym = str(p.get("coordinate", "")).upper()
        if not re.fullmatch(r"G05[4-9]|X(00[1-9]|0[1-9]\d|[12]\d\d|300)|H001", sym):
            raise Rejected("coordinate must be G054-G059, X001-X300 or H001")
        axis = str(p.get("axis", "")).upper()
        if axis not in OFFSET_AXES:
            raise Rejected("axis must be X, Y, Z, A, B or C")
        value = dec(p.get("value"), "999999.999", 4, "value")
        expected = dec(p.get("expected"), "999999.999", 4, "expected")
        path = f"Resources/DataBank/POSN/{sym}"
        i = OFFSET_AXES.index(axis)

        async def run(t, s):
            raw = str(await t.read(path)).strip()
            parts = [x.strip() for x in raw.split(",")]
            lead = 1 if parts and parts[0].upper() == sym else 0
            vals = parts[lead:]
            if len(vals) < 6:
                raise Rejected(f"Unexpected offset format: {raw[:80]!r}")
            if not same_number(vals[i], expected):
                raise Rejected(f"{sym} {axis} is {vals[i]}, not the expected {expected}; nothing written")
            vals[i] = fmt_like(vals[i], value)
            text = ",".join(parts[:lead] + vals)

            def eq(a, b):
                pa = [x.strip() for x in str(a).split(",")]
                pb = [x.strip() for x in str(b).split(",")]
                pa, pb = pa[1:] if pa[0].upper() == sym else pa, pb[1:] if pb[0].upper() == sym else pb
                return len(pa) >= 6 and all(same_number(x, y) for x, y in zip(pa[:6], pb[:6]))
            res = await self._verified_write(t, path, text, "String", None, eq)
            res["axis"] = axis
            return res
        return Plan("write_work_offset", _need_data, run, path)

    def _plan_write_counter(self, p):
        n = integer(p.get("counter"), 1, 4, "counter")
        fld = str(p.get("field", ""))
        if fld not in ("current", "target"):
            raise Rejected("field must be current or target")
        value = integer(p.get("value"), 0, 999999, "value")  # 6-digit fields on the control
        expected = integer(p.get("expected"), 0, 999999, "expected")
        col = 2 if fld == "current" else 3  # A0n,count,current,target,signal

        async def run(t, s):
            text = str(await t.read(N_WKCNTR))
            lines = text.splitlines()
            idx = next((j for j, ln in enumerate(lines) if ln.strip().startswith(f"A0{n},")), None)
            if idx is None:
                raise Rejected(f"Counter A0{n} not found")
            parts = lines[idx].rstrip("\r").split(",")
            if len(parts) != 5 or int(parts[col]) != expected:
                raise Rejected(f"Counter {n} {fld} is {parts[col] if len(parts) == 5 else '?'}, not {expected}")
            width = len(parts[col])
            parts[col] = str(value).rjust(width)
            lines[idx] = ",".join(parts)
            # Same text as the control sends, only this one field changed.
            new = "\r\n".join(lines) + ("\r\n" if text.endswith("\n") else "")

            def eq(a, b):
                def row(txt):
                    for ln in str(txt).splitlines():
                        f = [x.strip() for x in ln.split(",")]
                        if f and f[0] == f"A0{n}":
                            return [f[0], *[int(x) if x.lstrip("-").isdigit() else x for x in f[1:]]]
                    return None
                return row(a) is not None and row(a) == row(b)
            return await self._verified_write(t, N_WKCNTR, new, "String", None, eq)
        return Plan("write_counter", _need_idle, run, N_WKCNTR)

    def _plan_write_plc(self, p):
        addr = str(p.get("address", "")).upper().strip()
        m = re.fullmatch(r"([MD])(\d+)", addr)
        if not m:
            raise Rejected("address must look like M01000 or D0100")
        kind, num = m.group(1), int(m.group(2))
        addr = f"M{num:05d}" if kind == "M" else f"D{num:04d}"
        if addr not in self.plc_allow:
            raise Rejected(f"{addr} is not in this machine's PLC allow-list (set it in the integration options)")
        if kind == "M":
            value, expected = p.get("value"), p.get("expected")
            to_b = {"true": True, "false": False, "1": True, "0": False, "on": True, "off": False}
            value = value if isinstance(value, bool) else to_b.get(str(value).lower())
            expected = expected if isinstance(expected, bool) else to_b.get(str(expected).lower())
            if value is None or expected is None:
                raise Rejected("M relays take true/false")
            path, vk, eq = f"PLC/Data/M/{addr}", "Boolean", lambda a, b: bool(a) == bool(b)
        else:
            value = integer(p.get("value"), -32768, 32767, "value")
            expected = integer(p.get("expected"), -32768, 32767, "expected")
            path, vk, eq = f"PLC/Data/D/{addr}", "Int16", lambda a, b: int(a) == int(b)

        async def run(t, s):
            return await self._verified_write(t, path, value, vk, expected, eq)
        # PLC handshakes may be needed while running, so no idle requirement.
        return Plan("write_plc", lambda s: None if s.status is not None else "Run state unknown", run, path)
