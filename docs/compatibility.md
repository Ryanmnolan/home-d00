# Compatibility

| | |
|---|---|
| Control | Brother CNC-D00 |
| Home Assistant | 2026.11 or newer |
| OPC UA | Security policy None, username/password or anonymous |
| Home-D00 | 0.5.0 |

The OPC UA tree comes from the control, but what's inside the tags can change with the machine model and the control software version. A rotary table adds axes, a two-pallet machine adds pallet data, and so on. This list only has machines Home-D00 has actually run on.

## Machines

| Machine | Control software | Home-D00 | What works | Notes |
|---|---|---|---|---|
| SPEEDIO with CNC-D00 (model to be added) | To be added | 0.4.45 reads, 0.5.0 writes | All 7 base tags, 30 minutes of steady polling, alarm and program-finished automations. Writes: panel keys, mode, program select and start, tool wear, work offset, macro variable, part counter, PLC relay | Optional tags (cycle times, alarm history, offsets, macros) not tried yet |

If Home-D00 runs on your machine, send the model and the control software version from the VER tag, and I'll add a row.
