# Compatibility

| | |
|---|---|
| Control | Brother CNC-D00 |
| Home Assistant | 2026.11 or newer |
| OPC UA | Security policy None, username/password or anonymous |
| Home-D00 | 0.4.45 |

The OPC UA tree comes from the control, but what's inside the tags can change with the machine model and the control software version. A rotary table adds axes, a two-pallet machine adds pallet data, and so on. So I only list a machine as tested once someone has actually run the [machine test](testing.md) on it.

## Test records

| Machine | Control software | Home-D00 | Result | Notes |
|---|---|---|---|---|
| Simulator | — | 0.4.45 | Pass | Development testing only |

No physical machine results are recorded yet. If you run the test on yours, send the results and I'll add a row. Use the model and the control software version from the VER tag, not just the model name.
