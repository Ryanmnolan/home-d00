"""Constants for Home-D00 writes (off until turned on in the options)."""

from __future__ import annotations

# Options
OPT_WRITING = "writing_enabled"
OPT_PLC_ALLOW = "plc_allowlist"
OPT_ALLOW_OM = "allow_start_with_operator_message"
WRITE_PHRASE = "UNDERSTAND"
CLEAR_PHRASE = "CLEARED"
DEFAULT_NAMESPACE = 3

# Node paths (Operation Manual II 4.2.3; ns index is configurable, default 3).
N_PANEL = "Panel/Data/PANEL"
N_MEM = "NC/MemoryOperation/MEM"
N_ALARM = "NC/Alarm/ALARM"
N_MODE = "NC/System/Mode"
N_SELECTED = "NC/MemoryOperation/SelectedProgram"
N_MEMOP = "NC/MemoryOperation"
N_START = "NC/MemoryOperation/StartProgram"
N_START_PALLET = "NC/MemoryOperation/StartPalletProgram"
N_STOP = "NC/MemoryOperation/StopProgram"
N_WKCNTR = "NC/ProductionMonitor/WKCNTR"

MODES = ("MNL", "MDI", "MEM", "EDIT")
MODE_CODE = {"0": "MNL", "1": "MDI", "2": "MEM", "3": "EDIT", "4": "MDI_MANUAL", "5": "OPERATING_EDIT"}
PANEL_KEYS = ("B.SKIP", "DRY", "M.LCK", "OP.STP", "SINGL")
KEYS_IDLE_ONLY = ("DRY", "M.LCK")  # changing these mid-cycle changes what the machine does

# Tool data leaves: field -> (leaf, kind, limit). kind "len" = mm offsets.
TOOL_FIELDS = {
    "length": ("L90_Z", "dec", "999.999"),
    "length_wear": ("L91_Z", "dec", "99.999"),
    "radius": ("L90_R", "dec", "999.999"),
    "radius_wear": ("L91_R", "dec", "99.999"),
    "position_x": ("L90_X", "dec", "999.999"),
    "position_y": ("L90_Y", "dec", "999.999"),
    "position_x_wear": ("L91_X", "dec", "99.999"),
    "position_y_wear": ("L91_Y", "dec", "99.999"),
    "life_monitoring": ("L97_Q", "int", "1:5"),  # 1 not counted .. 5 seconds
    "life": ("L97_R", "int", "0:9999999"),
    "life_warning": ("L97_W", "int", "0:9999999"),
    "initial_life": ("L97_V", "int", "0:9999999"),
}
OFFSET_AXES = ("X", "Y", "Z", "A", "B", "C")
