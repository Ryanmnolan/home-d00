"""Parsers for the Brother CNC-D00 OPC UA text tags.

Ported from the "Just One" function in the YMZ Brother UIbuilder Node-RED flow.
Every tag is a block of CSV-like lines:

  PANEL   K01 mode + keys + coolant, D01 doors, S01 overrides / e-stop
  MEM     ?, 'folder', 'program', run flag
  PDSP    X01 feedrate, spindle speed, inner pallet, spindle tool, next tool, pot no
  WKCNTR  A01 counter, current, target, signal
  ALARM   E01 one row, every slot is a 22-char field: 2 cat + 4 number + 16 aux
  ATCTLD  M02..M51 rows: tool number in each pot (pot = row - 1)
  TOLN    Txxx rows: length, length wear, cutter comp, cutter wear, life type,
          initial life, life warning, tool life, 'name'
No Home Assistant imports here.
"""

from __future__ import annotations

import re
import math
from typing import Any

MODE_MAP = {
    "0": "MANUAL",
    "1": "MDI",
    "2": "MEMORY",
    "3": "EDIT",
    "4": "MDI_MANUAL",
    "5": "OPERATING_EDIT",
}

# Operation Manual II 3.6.5.10 (PANEL S01): rapid override is a code, not a percent.
RAPID_OVERRIDE = {"0": "Speed 1", "1": "Speed 2", "2": "Speed 3", "3": "Speed 4",
                  "4": "100%", "5": "0%", "9": "Prohibited"}
OVERRIDE_PROHIBITED = 999  # feed / spindle override: 999 = override prohibited

# Operation Manual II 3.6.5.8 (MEM A01): operation status.
OPERATION_STATUS = {"0": "reset", "1": "operation", "2": "temporary_stop", "3": "block_stop"}

ALARM_CATEGORY = {
    "01": "EX", "02": "EC", "03": "SV", "04": "NC",
    "05": "IO", "06": "SP", "07": "SM", "08": "SL",
    "09": "CM", "10": "PN", "11": "FN", "90": "OM",
}


def clean(value: Any) -> str:
    """Unwrap a tag value to text and drop NUL characters."""
    for _ in range(6):
        if isinstance(value, dict) and "value" in value:
            value = value["value"]
        if isinstance(value, (list, tuple)):
            value = value[0] if value else ""
    if isinstance(value, (bytes, bytearray)):
        value = value.decode("utf-8", "replace")
    return ("" if value is None else str(value)).replace("\x00", "")


def find_line(text: str, prefix: str) -> str | None:
    m = re.search(re.escape(prefix) + r"[^\r\n]*", text)
    return m.group(0) if m else None


def _fields(line: str) -> list[str]:
    return [p.strip() for p in line.split(",")][1:]


def _num(value: Any) -> float | None:
    try:
        n = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return (int(n) if n.is_integer() else n) if math.isfinite(n) else None


def _int(value: Any, default: int | None = None) -> int | None:
    m = re.match(r"\s*-?\d+", str(value if value is not None else ""))
    return int(m.group(0)) if m else default


# ---------------------------------------------------------------------------
def parse_panel(raw: Any) -> dict[str, Any]:
    text = clean(raw)
    out: dict[str, Any] = {}
    k01 = find_line(text, "K01,")
    if k01:
        f = _fields(k01)
        code = f[0] if f else None
        out.update(
            mode_code=code,
            mode=MODE_MAP.get(code or "", f"UNKNOWN({code})"),
            block_skip=_at(f, 1) == "1",
            opt_stop=_at(f, 2) == "1",
            single_block=_at(f, 3) == "1",
            dry_run=_at(f, 4) == "1",
            machine_lock=_at(f, 5) == "1",
            coolant_pump=_at(f, 6) == "1",
            chip_shower=_at(f, 7) == "1",
        )
    d01 = re.search(r"D01,([^,]+),([^,]+),([^,\r\n\s]+)", text)
    if d01:  # 0 = closed, 1 = open
        out.update(
            door_outer=d01.group(1).strip() == "1",
            door_inner=d01.group(2).strip() == "1",
            door_side=d01.group(3).strip() == "1",
        )
    s01 = find_line(text, "S01,")
    if s01:
        f = _fields(s01)
        dp = _at(f, 4)
        rapid = _at(f, 0)
        feed, spindle = _num(_at(f, 1)), _num(_at(f, 2))
        out.update(
            rapid_ovr=RAPID_OVERRIDE.get(rapid, f"UNKNOWN({rapid})") if rapid else None,
            rapid_ovr_code=rapid,
            feed_ovr=None if feed == OVERRIDE_PROHIBITED else feed,
            feed_ovr_prohibited=feed == OVERRIDE_PROHIBITED,
            spindle_ovr=None if spindle == OVERRIDE_PROHIBITED else spindle,
            spindle_ovr_prohibited=spindle == OVERRIDE_PROHIBITED,
            estop=_at(f, 3) == "1" if _at(f, 3) in ("0", "1") else None,
            data_protection="ENABLED" if dp == "0" else "DISABLED" if dp == "1" else None,
            interlock_right=_at(f, 5) == "1" if _at(f, 5) in ("0", "1") else None,
            interlock_left=_at(f, 6) == "1" if _at(f, 6) in ("0", "1") else None,
        )
    return out


def _at(f: list[str], i: int) -> str | None:
    return f[i] if i < len(f) else None


def parse_mem(raw: Any) -> dict[str, Any]:
    text = clean(raw)
    folder = re.match(r"^(?:[^,]*,){1}\s*'([^']+)'", text)
    program = re.match(r"^(?:[^,]*,){2}\s*'([^']+)'", text)
    runflag = re.match(r"^(?:[^,]*,){3}\s*([^,]+)", text)
    rf = runflag.group(1).strip() if runflag else None
    folder_s = folder.group(1).strip() if folder else None
    program_s = program.group(1).strip() if program else None
    display = None
    if program_s:
        display = f"{folder_s} / {program_s}" if folder_s and folder_s != "/" else program_s
    return {
        "folder": folder_s,
        "program": program_s,
        "display": display,
        "running_flag": rf,
        "operation_status": OPERATION_STATUS.get(rf, f"UNKNOWN({rf})") if rf else None,
        "running": True if rf == "1" else False if rf == "0" else None,
    }


def parse_pdsp(raw: Any) -> dict[str, Any]:
    line = find_line(clean(raw), "X01,")
    f = _fields(line) if line else []
    out = {
        "feedrate": _num(_at(f, 0)),
        "spindle_speed": _num(_at(f, 1)),
        "inner_pallet": _at(f, 2),
        "spindle_tool": _int(_at(f, 3)),
        "next_tool": _int(_at(f, 4)),
        "pot_no": _int(_at(f, 5)),
    }

    axes = ("X", "Y", "Z", "4", "5", "6", "7", "8", "P1", "P2", "P3", "P4")
    for symbol, key in (("P01", "machine"), ("P02", "relative"), ("P03", "absolute"), ("P04", "remaining")):
        row = find_line(clean(raw), symbol + ",")
        if row:
            out[key] = dict(zip(axes, map(_num, _fields(row))))
    for symbol, key in (("G01", "g_codes"), ("M01", "m_codes")):
        row = find_line(clean(raw), symbol + ",")
        if row:
            out[key] = _fields(row)  # raw group codes; not all are literal G/M codes
    row = find_line(clean(raw), "L01,")
    out["language"] = {"0": "NC", "1": "Conversation"}.get(_fields(row)[0]) if row else None
    out["high_accuracy"] = _int(_at(f, 13))
    out["load_monitor_parameter"] = _int(_at(f, 15))
    return out


def parse_wkcntr(raw: Any) -> dict[str, Any]:
    """Manual 3.6.5.1: row suffix identifies counter, not Count field."""
    banks = {"A": {}, "B": {}}
    invalid = set()
    for line in clean(raw).splitlines():
        parts = _split_quoted(line.strip())
        m = re.fullmatch(r"([AB])0([1-4])", parts[0])
        if not m or len(parts) != 5:
            continue
        bank, index = m[1], int(m[2])
        if not all(re.fullmatch(r"[+-]?\d+", v) for v in parts[1:]):
            continue
        count, current, target, signal = map(int, parts[1:])
        row = dict(counter=index, count=count, current=current, target=target, signal=signal)
        if index in banks[bank] and banks[bank][index] != row:
            invalid.add((bank, index))
        banks[bank][index] = row
    for bank, index in invalid:
        banks[bank].pop(index, None)
    return {"nc": banks["A"], "conversation": banks["B"], "counters": banks["A"], **banks["A"].get(1, {})}


def alarm_details(table: list[dict], category: str, number: int) -> dict:
    """A missing definition is never treated as a cleared alarm."""
    code = f"{category}{number:04d}"
    details = _lookup_alarm(table, category, number)
    result = {"message": f"No description available ({code})", "description_known": False}
    if details:
        message = details.get("message")
        if isinstance(message, str) and message.strip():
            result.update(message=message, description_known=True)
        for key in ("cause", "solution", "stop_level", "reset_level", "source", "page", "page_end"):
            if key in details:
                result[key] = details[key]
    return result


def parse_alarm(raw: Any, table: list[dict] | None = None) -> dict[str, Any]:
    """E01 holds 36 main slots; retain raw L01 loader slots separately."""
    text = clean(raw)
    alarms: list[dict[str, Any]] = []
    line = find_line(text, "E01,")
    if line:
        for i, field in enumerate(line.split(",")[1:]):
            if not field.strip():
                continue
            cat_id, num_s, aux = field[0:2], field[2:6], field[6:]
            category = ALARM_CATEGORY.get(cat_id)
            if not re.fullmatch(r"[0-9]{4}", num_s) or len(field) != 22:
                alarms.append({"slot": i+1, "code": "Unparsed", "category": "unknown", "raw": field,
                               "message": "Unrecognized alarm slot", "description_known": False})
                continue
            category = category or cat_id
            number = int(num_s)
            code = category + num_s
            entry = {"slot": i+1, "code": code, "category": category, "number": number,
                     "auxiliary": aux.strip(), "raw": field}
            entry.update(alarm_details(table or [], category, number))
            alarms.append(entry)
    loader = find_line(text, "L01,")
    loading = [{"slot": i+1, "raw": field} for i, field in enumerate(loader.split(",")[1:]) if field.strip()] if loader else []
    return {"alarms": alarms, "count": len(alarms), "first": alarms[0] if alarms else None,
            "operator_message_count": sum(a["category"] == "OM" for a in alarms),
            "alarm_count": sum(a["category"] != "OM" for a in alarms), "loading_alarms": loading}


def _lookup_alarm(table: list[dict], category: str, number: int) -> dict | None:
    # An exact definition takes priority over a range, then the narrowest range.
    matches = []
    for e in table:
        try:
            if e.get("category") == category and int(e["start"]) <= number <= int(e["end"]):
                matches.append(e)
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    return min(matches, key=lambda e: int(e["end"])-int(e["start"])) if matches else None


def parse_atctld(raw: Any) -> dict[int, int]:
    """pot number -> tool number (0 = empty)."""
    pots: dict[int, int] = {}
    for line in re.split(r"\r?\n", clean(raw)):
        m = re.match(r"^M(\d{2}),", line)
        if not m:
            continue
        idx = int(m.group(1))
        if idx < 2 or idx > 51:
            continue
        parts = [p.strip() for p in line.split(",")]
        pots[idx - 1] = _int(_at(parts, 1), 0) or 0
    return pots


def _split_quoted(line: str) -> list[str]:
    out, cur, in_q = [], "", False
    for ch in line:
        if ch == "'":
            in_q = not in_q
            cur += ch
        elif ch == "," and not in_q:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    out.append(cur.strip())
    return out


def parse_toln(raw: Any) -> dict[int, dict[str, Any]]:
    """tool number -> tool data."""
    tools: dict[int, dict[str, Any]] = {}
    for line in re.split(r"\r?\n", clean(raw)):
        if not line.startswith("T"):
            continue
        p = _split_quoted(line)
        if len(p) < 10:
            continue
        num = _int(p[0][1:])
        if num is None:
            continue
        name = p[9]
        if len(name) >= 2 and name.startswith("'") and name.endswith("'"):
            name = name[1:-1]
        if not 1 <= num <= 299:
            continue
        fields = ("length", "length_wear", "cutter_comp", "cutter_wear", "life_type",
                  "initial_life", "life_warning", "tool_life", "name", "peripheral_speed",
                  "rotation_feed", "s_command", "f_command", "maximum_speed", "tool_wash_code",
                  "cts_code", "tool_type_number", "x_offset", "x_wear", "y_offset", "y_wear",
                  "virtual_teeth_direction", "maximum_angular_acceleration")
        ints = {"life_type", "initial_life", "life_warning", "tool_life", "s_command", "maximum_speed",
                "tool_wash_code", "cts_code", "tool_type_number", "virtual_teeth_direction"}
        tool = {"tool": num}
        for i, key in enumerate(fields, 1):
            v = _at(p, i)
            tool[key] = name.strip() if key == "name" else (_int(v) if key in ints else _num(v))
        tool["life_unit"] = {1: "not counted", 2: "min", 3: "holes", 4: "cycles", 5: "s"}.get(tool["life_type"])
        tools[num] = tool
    return tools


def _tool_info(tool: int, pot: int, toolmap: dict[int, dict]) -> dict[str, Any]:
    base = toolmap.get(tool, {}) if tool else {}
    return {"pot": pot, "tool": tool or 0, "name": base.get("name", ""),
            "length": base.get("length", 0), "tool_life": base.get("tool_life", 0),
            "initial_life": base.get("initial_life", 0), "life_warning": base.get("life_warning", 0),
            "length_wear": base.get("length_wear", 0), "cutter_comp": base.get("cutter_comp", 0)}


def tool_lineup(pdsp: dict, pots: dict[int, int], toolmap: dict[int, dict],
                turret_size: int) -> dict[str, Any] | None:
    """Left / spindle / right tools. PDSP gives the spindle POT directly."""
    pot = pdsp.get("pot_no") or 0
    if not pot:
        return None
    turret = max(1, int(turret_size or 28))
    left_pot = turret if pot == 1 else pot - 1
    right_pot = 1 if pot == turret else pot + 1
    spindle_tool = pdsp.get("spindle_tool") or pots.get(pot, 0)
    return {
        "pot": pot,
        "left": _tool_info(pots.get(left_pot, 0), left_pot, toolmap),
        "spindle": _tool_info(spindle_tool, pot, toolmap),
        "right": _tool_info(pots.get(right_pot, 0), right_pot, toolmap),
    }


def tool_text(t: dict | None) -> str:
    """Same format as the dashboard: P05 | T012 | NAME | L=123.4 | Life=10."""
    if not t:
        return ""
    if not t.get("tool"):
        return f"P{t.get('pot', 0):02d} | EMPTY"
    length = round(float(t.get("length") or 0), 2)
    return (f"P{t['pot']:02d} | T{t['tool']:03d} | {t.get('name', '')} | "
            f"L={length:g} | Life={t.get('tool_life', 0)}")


def parse_tool_metadata(raw: Any) -> dict[str, Any]:
    groups, limits = {}, {}
    names = tuple(f"{field}_{bound}" for field in ("length", "length_wear", "cutter_comp", "cutter_wear", "x_offset", "x_wear", "y_offset", "y_wear") for bound in ("min", "max"))
    for line in clean(raw).splitlines():
        p = _split_quoted(line.strip())
        if re.fullmatch(r"V0[0-9]{2}", p[0]):
            groups[p[0]] = [_int(v) for v in p[1:31] if v.strip()]
        elif re.fullmatch(r"M[0-2][0-9]{2}", p[0]):
            limits[p[0]] = dict(zip(names, map(_num, p[1:])))
    return {"groups": groups, "limits": limits}
