# OPC UA reference

The CNC-D00 publishes its data as text tags. The integration reads those tags and parses them into individual sensors.

### Base tags (on by default)

| Tag | Node ID | Running / idle rate | Provides |
|---|---|---|---|
| PANEL | `ns=3;s=Panel/Data/PANEL` | 1 s / 1 s | Mode, panel keys, coolant, washdown, doors, overrides, e-stop |
| MEM | `ns=3;s=NC/MemoryOperation/MEM` | 1 s / 1 s | Folder, program, program running |
| ALARM | `ns=3;s=NC/Alarm/ALARM` | 1 s / 2 s | Active alarms |
| PDSP | `ns=3;s=NC/System/PDSP` | 1 s / 5 s | Feed rate, spindle speed, spindle and next tool, spindle pot, pallet, axis positions, modal codes |
| ATCTLD | `ns=3;s=ATC/Data/ATCTLD` | 2 s / 30 s | Tool in every pot (always read together with PDSP) |
| WKCNTR | `ns=3;s=NC/ProductionMonitor/WKCNTR` | 5 s / 30 s | Part counters and targets |
| TOLN | `ns=3;s=Resources/DataBank/TOLN` | 30 s / 5 min | Tool table: names, lengths, wear, life |

### Optional tags (off by default)

Turn these on in **Configure → Tags on / off**. Enable them a few at a time and watch the diagnostics sensors.

| Tag | Node ID | Running / idle rate | Provides |
|---|---|---|---|
| PRDD2 | `ns=3;s=NC/ProductionMonitor/PRDD2` | 5 s / 30 s | Cycle and cutting times |
| RunningProgram | `ns=3;s=NC/MemoryOperation/RunningProgram` | 2 s / 30 s | Executing program, main program, block |
| PRDD3 | `ns=3;s=NC/ProductionMonitor/PRDD3` | 5 min / 5 min | Status history (large) |
| MONTR | `ns=3;s=NC/ProductionMonitor/MONTR` | 30 s / 1 min | Machine monitor |
| MSRRSD | `ns=3;s=NC/ProductionMonitor/MSRRSD` | 1 min / 5 min | Measurement results |
| MAINTC | `ns=3;s=NC/ProductionMonitor/MAINTC` | 5 min / 5 min | Maintenance notices |
| EPLOG | `ns=3;s=NC/SupportApplication/EPLOG` | 5 min / 10 min | Energy log (large, raw values) |
| LOG | `ns=3;s=NC/Alarm/LOG` | 10 min / 10 min | Alarm history 1–100 |
| LOGBK | `ns=3;s=NC/Alarm/LOGBK` | 10 min / 10 min | Older alarm history |
| POSN | `ns=3;s=Resources/DataBank/POSN` | 5 min / 10 min | Work offsets (current data bank) |
| MCRS | `ns=3;s=Resources/DataBank/MCRS` | 5 min / 10 min | Macro variables 500–999 (current data bank) |
| VER | `ns=3;s=NC/System/VER` | 1 h / 1 h | Controller versions |
| OperationTime | `ns=3;s=NC/System/OperationTime` | 1 min / 5 min | Operating time |

Large histories are capped in entity attributes and kept out of the recorder database.

## Polling

These are built in and can't be turned off:

1. **One polling connection per machine.** Reads are sent one at a time and never overlap.
2. **Shared rate steps:** 1, 2, 5, 10, 15, 30 s; 1, 2, 5, 10, 15, 30 min; 1 h. Every step divides one hour, so tags line up.
3. **Read together.** Due tags are grouped into Read requests subject to the configured batch limit.
4. **Linked tags.** ATCTLD is always read in the same request as PDSP, to reduce timing differences during a tool change.
5. **Running / idle rates.** When no program is running, each tag drops to its idle rate. When a program starts, idle tags are read immediately and return to their running rate.
6. **No pile-up.** If a read runs long, missed ticks are skipped, not queued.
7. **Bad nodes pause themselves.** After three bad answers in a row a node is paused and retried every 10 minutes.
8. **Lost connection.** Polling stops and entities become unavailable. Reconnect attempts wait 5, 10, 30, then 60 s. After reconnecting, every tag is read once.
9. **Disabled tags are never read.** Nothing is read faster than once per second.

Request size and frequency depend on enabled tags and their configured rates.

Setup, *Test the tags now*, *Find more nodes* and *Connection settings* each open a short separate session. Avoid running them while you are validating the poller on a machine.

The [node catalog](../custom_components/brother_cnc/node_catalog.json) is a reference, not a list of nodes to poll automatically.
