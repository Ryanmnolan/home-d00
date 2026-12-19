# OPC UA reference

Most of what the D00 publishes over OPC UA is text. A tag like `PANEL` comes back as one comma-separated string holding the mode, the panel keys, the doors and the overrides. Home-D00 reads the string and splits it into separate sensors. All the nodes are in namespace 3 under `Objects → MachiningCenter`.

## Base tags (on by default)

These seven cover what most people want on a dashboard. The rates are the defaults. Change them under **Configure → Poll rates**.

| Tag | Node ID | Running / idle | What comes out of it |
|---|---|---|---|
| PANEL | `ns=3;s=Panel/Data/PANEL` | 1 s / 1 s | Mode, panel keys, coolant, washdown, doors, overrides, e-stop |
| MEM | `ns=3;s=NC/MemoryOperation/MEM` | 1 s / 1 s | Folder, program, running, operation status |
| ALARM | `ns=3;s=NC/Alarm/ALARM` | 1 s / 2 s | Active alarms and operator messages |
| PDSP | `ns=3;s=NC/System/PDSP` | 1 s / 5 s | Feed, spindle speed, spindle and next tool, pot, pallet, positions, modal codes |
| ATCTLD | `ns=3;s=ATC/Data/ATCTLD` | 2 s / 30 s | The tool in every pot |
| WKCNTR | `ns=3;s=NC/ProductionMonitor/WKCNTR` | 5 s / 30 s | The four part counters and targets |
| TOLN | `ns=3;s=Resources/DataBank/TOLN` | 30 s / 5 min | Tool table: names, lengths, wear, life |

## Optional tags (off by default)

Turn these on under **Configure → Tags on / off**. Some of them are big strings. Add one or two, then watch the **OPC UA read time** sensor before adding more.

| Tag | Node ID | Running / idle | What comes out of it |
|---|---|---|---|
| PRDD2 | `ns=3;s=NC/ProductionMonitor/PRDD2` | 5 s / 30 s | Cycle and cutting times |
| RunningProgram | `ns=3;s=NC/MemoryOperation/RunningProgram` | 2 s / 30 s | Executing program, main program, block number |
| PRDD3 | `ns=3;s=NC/ProductionMonitor/PRDD3` | 5 min / 5 min | Status history (large) |
| MONTR | `ns=3;s=NC/ProductionMonitor/MONTR` | 30 s / 1 min | Machine monitor |
| MSRRSD | `ns=3;s=NC/ProductionMonitor/MSRRSD` | 1 min / 5 min | Measurement results |
| MAINTC | `ns=3;s=NC/ProductionMonitor/MAINTC` | 5 min / 5 min | Maintenance notices |
| EPLOG | `ns=3;s=NC/SupportApplication/EPLOG` | 5 min / 10 min | Energy log (large, raw values) |
| LOG | `ns=3;s=NC/Alarm/LOG` | 10 min / 10 min | Alarm history, records 1–100 |
| LOGBK | `ns=3;s=NC/Alarm/LOGBK` | 10 min / 10 min | Alarm history from record 101 |
| POSN | `ns=3;s=Resources/DataBank/POSN` | 5 min / 10 min | Work offsets in the current data bank |
| MCRS | `ns=3;s=Resources/DataBank/MCRS` | 5 min / 10 min | Macro variables 500–999 in the current data bank |
| VER | `ns=3;s=NC/System/VER` | 1 h / 1 h | Control software versions |
| OperationTime | `ns=3;s=NC/System/OperationTime` | 1 min / 5 min | Operating time |

Large histories are trimmed in the entity attributes and kept out of the recorder database, so they won't bloat your Home Assistant history.

## How polling works

These rules are built in. They're there so Home-D00 never becomes the reason a control slows down.

1. **One session per machine.** Reads go out one at a time and never overlap.
2. **Fixed rate steps.** 1, 2, 5, 10, 15 and 30 s, then 1, 2, 5, 10, 15 and 30 min, then 1 h. Every step divides evenly into an hour, so tags that are due together get read together.
3. **One request per tick.** Everything due on the same tick goes out in one Read request, up to the batch size.
4. **PDSP and ATCTLD travel together.** They're always read in the same request, so the spindle tool and the pot table agree during a tool change.
5. **Running and idle rates.** When no program is running, each tag drops to its idle rate. When a program starts, the slow tags are read right away and go back to their running rate.
6. **No pile-up.** If a read takes longer than the tick, the missed ticks are skipped, not queued.
7. **Bad nodes park themselves.** A node that fails three times in a row is paused and retried every 10 minutes. The **Paused nodes** sensor tells you which one and why.
8. **Lost connection.** Polling stops, the sensors go unavailable, and reconnects are tried after 5, 10, 30 and then every 60 s. After a reconnect every tag is read once.
9. **Nothing faster than once a second**, and disabled tags are never read.

Setup, *Test the tags now*, *Find more nodes* and *Connection settings* each open their own short session. Don't run them while you're timing the poller on a machine, or you'll be measuring two clients.

The [node catalog](../custom_components/brother_cnc/node_catalog.json) lists every node the D00 publishes. It's a reference for custom sensors, not a list of things Home-D00 polls.
