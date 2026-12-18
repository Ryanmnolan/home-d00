"""Pre-set Brother CNC-D00 tags and the sensors built from them.

TAGS are the real OPC UA nodes the machine is read from (taken from the
working "YMZ Brother UIbuilder" Node-RED flow). Only READ nodes are listed:
none of the flow's write/method nodes (NC/System/Mode, Panel/Keys/*,
SelectedProgram, StartProgram, StopProgram, TOLN/Txxx writes) are here.

SENSORS are parsed out of those tags, exactly like the flow's "Just One".
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .parsers import tool_text

# ---------------------------------------------------------------------------
# Tags (what gets polled)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Tag:
    key: str
    name: str
    nodeid: str
    interval: int  # while the program is running (or run state unknown)
    idle_interval: int  # while the machine is not running a program
    enabled: bool
    read_with: tuple[str, ...] = ()  # always read these in the same request
    description: str = ""


TAGS: tuple[Tag, ...] = (
    Tag("panel", "PANEL", "ns=3;s=Panel/Data/PANEL", 1, 1, True,
        description="Mode, program keys, coolant, doors, overrides, e-stop"),
    Tag("mem", "MEM", "ns=3;s=NC/MemoryOperation/MEM", 1, 1, True,
        description="Folder, program, running flag"),
    Tag("alarm", "ALARM", "ns=3;s=NC/Alarm/ALARM", 1, 2, True,
        description="Active alarms (E01 row)"),
    Tag("pdsp", "PDSP", "ns=3;s=NC/System/PDSP", 1, 5, True,
        description="Feedrate, spindle speed, pallet, spindle/next tool, spindle pot"),
    Tag("atctld", "ATCTLD", "ns=3;s=ATC/Data/ATCTLD", 2, 30, True, read_with=("pdsp",),
        description="Tool in every pot (always read together with PDSP)"),
    Tag("wkcntr", "WKCNTR", "ns=3;s=NC/ProductionMonitor/WKCNTR", 5, 30, True,
        description="Work counter: current / target"),
    Tag("toln", "TOLN", "ns=3;s=Resources/DataBank/TOLN", 30, 300, True,
        description="Tool data: names, lengths, life (large)"),
)
# New groups are opt-in; avoid heavy traffic on a real CNC by default.
EXTENDED_TAGS = (
    ("prdd2", "PRDD2", "NC/ProductionMonitor/PRDD2", 5, 30, "Cycle and cutting times"),
    ("running_program", "RunningProgram", "NC/MemoryOperation/RunningProgram", 2, 30, "Executing/main program and block"),
    ("prdd3", "PRDD3", "NC/ProductionMonitor/PRDD3", 300, 300, "Large status history"),
    ("montr", "MONTR", "NC/ProductionMonitor/MONTR", 30, 60, "Machine monitor"),
    ("msrrsd", "MSRRSD", "NC/ProductionMonitor/MSRRSD", 60, 300, "Measurement results"),
    ("maintc", "MAINTC", "NC/ProductionMonitor/MAINTC", 300, 300, "Maintenance notices"),
    ("eplog", "EPLOG", "NC/SupportApplication/EPLOG", 300, 600, "Large energy log"),
    ("log", "LOG", "NC/Alarm/LOG", 600, 600, "Alarm history 1–100"),
    ("logbk", "LOGBK", "NC/Alarm/LOGBK", 600, 600, "Older alarm history"),
    ("posn", "POSN", "Resources/DataBank/POSN", 300, 600, "Work offsets, current bank"),
    ("mcrs", "MCRS", "Resources/DataBank/MCRS", 300, 600, "Macro variables, current bank"),
    ("ver", "VER", "NC/System/VER", 3600, 3600, "Controller versions"),
    ("operation_time", "OperationTime", "NC/System/OperationTime", 60, 300, "Operation time"),
)
TAGS += tuple(Tag(k,n,"ns=3;s="+path,r,i,False,description=desc) for k,n,path,r,i,desc in EXTENDED_TAGS)
TAG_BY_KEY = {t.key: t for t in TAGS}

# Rules that refuse ANY node on a write/method path, even as a custom node.
WRITE_PATHS: tuple[str, ...] = (
    "NC/System/Mode", "Panel/Keys/", "NC/MemoryOperation/SelectedProgram",
    "NC/MemoryOperation/StartProgram", "NC/MemoryOperation/StartPalletProgram", "NC/MemoryOperation/StopProgram",
)


def is_write_path(nodeid: str) -> bool:
    if any(p in nodeid for p in WRITE_PATHS):
        return True
    # TOLN/T001, TOLN/T001/L90_Z ... are the tool-editor write leaves
    return "Resources/DataBank/TOLN/" in nodeid


# ---------------------------------------------------------------------------
# Sensors (what Home Assistant shows)
# ---------------------------------------------------------------------------
Data = dict[str, Any]  # {"panel": {...}, "mem": {...}, ..., "lineup": {...}, "opts": {...}}


@dataclass(frozen=True)
class SensorDef:
    key: str
    name: str
    platform: str  # "sensor" | "binary_sensor"
    sources: tuple[str, ...]
    value: Callable[[Data], Any]
    attrs: Callable[[Data], dict[str, Any]] | None = None
    unit: str | None = None
    device_class: str | None = None
    state_class: str | None = None
    icon: str | None = None
    enabled: bool = True


def g(tag: str, field: str) -> Callable[[Data], Any]:
    return lambda d: (d.get(tag) or {}).get(field)


def _door_open(d: Data) -> bool | None:
    p = d.get("panel") or {}
    if "door_inner" not in p:
        return None
    doors = [p["door_inner"], p["door_side"]]
    if not (d.get("opts") or {}).get("ignore_outer_door", True):
        doors.append(p["door_outer"])
    return any(doors)


def _door_attrs(d: Data) -> dict[str, Any]:
    p = d.get("panel") or {}
    st = lambda k: None if k not in p else ("OPEN" if p[k] else "CLOSED")  # noqa: E731
    return {"outer_door": st("door_outer"), "inner_door": st("door_inner"),
            "side_door": st("door_side"),
            "outer_door_ignored": (d.get("opts") or {}).get("ignore_outer_door", True)}


def _lineup(side: str) -> Callable[[Data], Any]:
    def value(d: Data) -> Any:
        lu = d.get("lineup")
        return lu[side]["tool"] if lu else None
    return value


def _lineup_attrs(side: str) -> Callable[[Data], dict[str, Any]]:
    def attrs(d: Data) -> dict[str, Any]:
        lu = d.get("lineup")
        if not lu:
            return {}
        t = dict(lu[side])
        t["text"] = tool_text(lu[side])
        return t
    return attrs


def _alarm_attrs(d: Data) -> dict[str, Any]:
    a = d.get("alarm") or {}
    first = a.get("first") or {}
    return {"alarms": a.get("alarms", []), "first_code": first.get("code"),
            "first_message": first.get("message"),
            "alarm_count": a.get("alarm_count"), "operator_message_count": a.get("operator_message_count"),
            "loading_alarms": a.get("loading_alarms", [])}


def _counter_value(index: int, field: str, bank: str = "nc") -> Callable[[Data], Any]:
    return lambda d: ((d.get("wkcntr") or {}).get(bank, {}).get(index) or {}).get(field)


def _counter_attrs(index: int, bank: str = "nc") -> Callable[[Data], dict[str, Any]]:
    return lambda d: dict((d.get("wkcntr") or {}).get(bank, {}).get(index) or {})


def _tool_count(d: Data) -> int | None:
    tools = d.get("toln")
    return len(tools) if tools is not None else None


def _tool_list_attrs(d: Data) -> dict[str, Any]:
    tools = d.get("toln") or {}
    return {"tools": [dict(tools[n]) for n in sorted(tools)], **(d.get("tool_metadata") or {})}


def _mem_attrs(d: Data) -> dict[str, Any]:
    m = d.get("mem") or {}
    return {"folder": m.get("folder"), "program": m.get("program"),
            "operation_status": m.get("operation_status")}


SENSORS: tuple[SensorDef, ...] = (
    # PANEL ------------------------------------------------------------------
    SensorDef("op_mode", "Operation mode", "sensor", ("panel",), g("panel", "mode"),
              lambda d: {"mode_code": (d.get("panel") or {}).get("mode_code")}, icon="mdi:knob"),
    SensorDef("block_skip", "Block skip", "binary_sensor", ("panel",), g("panel", "block_skip"),
              icon="mdi:skip-next"),
    SensorDef("opt_stop", "Optional stop", "binary_sensor", ("panel",), g("panel", "opt_stop"),
              icon="mdi:stop-circle-outline"),
    SensorDef("single_block", "Single block", "binary_sensor", ("panel",), g("panel", "single_block"),
              icon="mdi:numeric-1-box"),
    SensorDef("dry_run", "Dry run", "binary_sensor", ("panel",), g("panel", "dry_run"),
              icon="mdi:water-off"),
    SensorDef("machine_lock", "Machine lock", "binary_sensor", ("panel",), g("panel", "machine_lock"),
              icon="mdi:lock"),
    SensorDef("coolant", "Coolant flood pump", "binary_sensor", ("panel",), g("panel", "coolant_pump"),
              icon="mdi:water"),
    SensorDef("chip_shower", "Washdown pump", "binary_sensor", ("panel",), g("panel", "chip_shower"),
              icon="mdi:shower-head"),
    SensorDef("door_open", "Door", "binary_sensor", ("panel",), _door_open, _door_attrs,
              device_class="door"),
    SensorDef("door_outer", "Outer door", "binary_sensor", ("panel",), g("panel", "door_outer"),
              device_class="door", enabled=False),
    SensorDef("door_inner", "Inner door", "binary_sensor", ("panel",), g("panel", "door_inner"),
              device_class="door", enabled=False),
    SensorDef("door_side", "Side door", "binary_sensor", ("panel",), g("panel", "door_side"),
              device_class="door", enabled=False),
    SensorDef("rapid_override", "Rapid override", "sensor", ("panel",), g("panel", "rapid_ovr"),
              lambda d: {"code": (d.get("panel") or {}).get("rapid_ovr_code")}, icon="mdi:speedometer"),
    SensorDef("feed_override", "Feed override", "sensor", ("panel",), g("panel", "feed_ovr"),
              lambda d: {"prohibited": (d.get("panel") or {}).get("feed_ovr_prohibited")},
              unit="%", icon="mdi:speedometer-medium"),
    SensorDef("spindle_override", "Spindle override", "sensor", ("panel",), g("panel", "spindle_ovr"),
              lambda d: {"prohibited": (d.get("panel") or {}).get("spindle_ovr_prohibited")},
              unit="%", icon="mdi:speedometer-slow"),
    SensorDef("estop", "Emergency stop", "binary_sensor", ("panel",), g("panel", "estop"),
              device_class="safety"),
    SensorDef("data_protection", "Data protection", "sensor", ("panel",), g("panel", "data_protection"),
              icon="mdi:shield-lock", enabled=False),
    SensorDef("interlock_right", "Door interlock right", "binary_sensor", ("panel",),
              g("panel", "interlock_right"), icon="mdi:lock-check", enabled=False),
    SensorDef("interlock_left", "Door interlock left", "binary_sensor", ("panel",),
              g("panel", "interlock_left"), icon="mdi:lock-check", enabled=False),
    # MEM --------------------------------------------------------------------
    SensorDef("program", "Program", "sensor", ("mem",), g("mem", "display"), _mem_attrs,
              icon="mdi:file-code"),
    SensorDef("running", "Program running", "binary_sensor", ("mem",), g("mem", "running"),
              device_class="running"),
    SensorDef("operation_status", "Operation status", "sensor", ("mem",), g("mem", "operation_status"),
              lambda d: {"code": (d.get("mem") or {}).get("running_flag")}, icon="mdi:state-machine"),
    # PDSP -------------------------------------------------------------------
    SensorDef("feed_rate", "Feed rate", "sensor", ("pdsp",), g("pdsp", "feedrate"),
              unit="mm/min", state_class="measurement", icon="mdi:speedometer"),
    SensorDef("spindle_speed", "Spindle speed", "sensor", ("pdsp",), g("pdsp", "spindle_speed"),
              unit="rpm", state_class="measurement", icon="mdi:rotate-right"),
    SensorDef("spindle_tool", "Spindle tool", "sensor", ("pdsp",), g("pdsp", "spindle_tool"),
              icon="mdi:tools"),
    SensorDef("next_tool", "Next tool", "sensor", ("pdsp",), g("pdsp", "next_tool"),
              icon="mdi:tools"),
    SensorDef("spindle_pot", "Spindle pot", "sensor", ("pdsp",), g("pdsp", "pot_no"),
              icon="mdi:numeric", enabled=False),
    SensorDef("inner_pallet", "Inner pallet", "sensor", ("pdsp",), g("pdsp", "inner_pallet"),
              icon="mdi:tray", enabled=False),
    # WKCNTR -----------------------------------------------------------------
    *(sensor for n in range(1, 5) for sensor in (
        SensorDef(f"part_count_{n}", f"Part counter {n}", "sensor", ("wkcntr",),
                  _counter_value(n, "current"), _counter_attrs(n), icon="mdi:counter"),
        SensorDef(f"part_target_{n}", f"Part target {n}", "sensor", ("wkcntr",),
                  _counter_value(n, "target"), icon="mdi:target"),
    )),
    # ALARM ------------------------------------------------------------------
    SensorDef("alarm_active", "Alarm", "binary_sensor", ("alarm",),
              lambda d: (d.get("alarm") or {}).get("count", 0) > 0 if d.get("alarm") is not None else None,
              device_class="problem"),
    SensorDef("alarms", "Active alarms", "sensor", ("alarm",), g("alarm", "count"), _alarm_attrs,
              icon="mdi:alert-circle"),
    # TOOLS (PDSP + ATCTLD, names/life from TOLN) ----------------------------
    SensorDef("tool_spindle_name", "Spindle tool name", "sensor", ("pdsp", "atctld", "toln"),
              lambda d: (d["lineup"]["spindle"]["name"] or "—") if d.get("lineup") else None,
              _lineup_attrs("spindle"), icon="mdi:tools"),
    SensorDef("tool_list", "Tool list", "sensor", ("toln",), _tool_count,
              _tool_list_attrs, icon="mdi:format-list-bulleted"),
    SensorDef("spindle_tool_life", "Spindle tool life", "sensor", ("pdsp", "atctld", "toln"),
              lambda d: d["lineup"]["spindle"]["tool_life"] if d.get("lineup") else None,
              icon="mdi:timer-sand", enabled=False),
)
def _whole(tag):
    return lambda d: d.get(tag) or {}


def _pos_attrs(d):
    data = d.get("pdsp") or {}
    return {k: data.get(k) for k in ("machine", "relative", "absolute", "remaining", "language")}


def _modal_attrs(d):
    data = d.get("pdsp") or {}
    return {k: data.get(k) for k in ("g_codes", "m_codes")}


SENSORS += (
    SensorDef("position_list", "Axis positions", "sensor", ("pdsp",),
              lambda d: len((d.get("pdsp") or {}).get("machine", {})) if (d.get("pdsp") or {}).get("machine") else None, _pos_attrs, icon="mdi:axis-arrow"),
    SensorDef("modal_codes", "Modal codes", "sensor", ("pdsp",),
              lambda d: "Available" if (d.get("pdsp") or {}).get("g_codes") else None, _modal_attrs, icon="mdi:code-tags"),
    *(SensorDef(f"axis_{kind}_{axis.lower()}", f"{kind.title()} {axis}", "sensor", ("pdsp",),
                lambda d,k=kind,a=axis: ((d.get("pdsp") or {}).get(k) or {}).get(a), icon="mdi:axis-arrow", enabled=False)
      for kind in ("machine", "absolute", "relative", "remaining") for axis in ("X","Y","Z","4","5","6","7","8","P1","P2","P3","P4")),
    *(sensor for n in range(1,5) for sensor in (
        SensorDef(f"conversation_count_{n}", f"Conversation counter {n}", "sensor", ("wkcntr",), _counter_value(n,"current","conversation"), _counter_attrs(n,"conversation"), enabled=False),
        SensorDef(f"conversation_target_{n}", f"Conversation target {n}", "sensor", ("wkcntr",), _counter_value(n,"target","conversation"), enabled=False),
    )),
    *(SensorDef(f"{key}_{n}", f"{label} {n}", "sensor", ("prdd2",), g("prdd2", f"{key}_{n}"), unit="s", device_class="duration", state_class="measurement")
      for n in (1,2) for key,label in (("cycle","Cycle time"),("cutting","Cutting time"),("other","Other time"))),
    SensorDef("cycle_history", "Cycle history", "sensor", ("prdd2",), lambda d: len((d.get("prdd2") or {}).get("history",[])), _whole("prdd2")),
    *(SensorDef(k, label, "sensor", ("running_program",), g("running_program",k)) for k,label in (("executing_program","Executing program"),("main_program","Main program"),("block","Executing block"))),
    SensorDef("status_history", "Machine status history", "sensor", ("prdd3",), g("prdd3","status"), _whole("prdd3")),
    SensorDef("machine_monitor", "Machine monitor", "sensor", ("montr",), g("montr","operation_program"), _whole("montr")),
    SensorDef("operation_time", "Operation time", "sensor", ("operation_time",), g("operation_time","seconds"), unit="s", device_class="duration"),
    SensorDef("controller_version", "Controller version", "sensor", ("ver",), g("ver","overall"), _whole("ver")),
    *(SensorDef(k, label, "sensor", (tag,), g(tag,"count"), _whole(tag), icon=icon) for k,label,tag,icon in (
        ("measurement_results","Measurement results","msrrsd","mdi:ruler"),
        ("maintenance_notices","Maintenance notices","maintc","mdi:wrench-clock"),
        ("energy_log","Power consumption records","eplog","mdi:lightning-bolt"),
        ("alarm_history","Alarm history","log","mdi:alert"),
        ("older_alarm_history","Older alarm history","logbk","mdi:alert"),
        ("work_offsets","Work offsets","posn","mdi:axis-arrow"),
        ("macro_variables","Macro variables","mcrs","mdi:code-braces"),
    )),
)
SENSOR_BY_KEY = {s.key: s for s in SENSORS}
