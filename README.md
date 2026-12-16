<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark-mode.png">
    <img src="assets/logo.png" alt="Home-D00" width="740">
  </picture>
</p>

# Home-D00 for Home Assistant

Home-D00 is an independent Home Assistant custom integration that reads live data from Brother SPEEDIO machines with the **CNC-D00** controller over OPC UA and turns it into Home Assistant sensors, plus a bundled dashboard card.

> **Read-only.** The integration only connects, browses and sends OPC UA *Read* requests. It never writes values or calls methods on the machine. It also refuses write and method nodes (mode, panel keys, program select, program start/stop, tool data writes), even if one is entered as a custom node.

![version](https://img.shields.io/badge/version-0.4.4-blue) ![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.11%2B-41BDF5) ![HACS](https://img.shields.io/badge/HACS-custom-orange) ![Development status](https://img.shields.io/badge/status-pre--release-yellow)

> **Development status:** v0.4.4 is a private development pre-release. Simulator testing and initial GitHub regression, Hassfest and release-build workflows have passed; physical CNC-D00 validation and HACS validation are pending. The current Home Assistant UI still uses the name **Brother CNC**. The Home-D00 branding does not change the `brother_cnc` integration domain, card type, entity IDs or configuration.

[Installation](#installation) · [Configuration](#configuration) · [Dashboard card](#dashboard-card) · [Troubleshooting](#troubleshooting)

---

## Features

- **No node hunting.** The CNC-D00 OPC UA node IDs are built in. Enter the machine's IP and login, and sensors appear.
- **Machine status:** operation mode, program, program running, alarms, e-stop, doors, overrides.
- **Panel keys:** block skip, optional stop, single block, dry run, machine lock, coolant, washdown.
- **Spindle and tools:** spindle speed, feed rate, spindle tool, next tool, spindle tool name and life, and the full tool table.
- **Production:** four part counters with targets.
- **Optional data:** axis positions, cycle times, alarm history, maintenance, measurements, work offsets, macro variables and more.
- **Polling built for a production machine:** one connection, batched reads, slower rates while idle, automatic back-off. See [Polling rules](#polling-rules).
- **Dashboard card:** six ready-made layouts, no extra frontend packages.
- **Configured from the UI.** No YAML needed.

---

## Requirements

- Home Assistant **2026.11** or newer
- A Brother machine with a CNC-D00 controller and its OPC UA server turned on
- A network route from Home Assistant to the machine on TCP port **4840**
- The machine's OPC UA username and password (if login is turned on)

---

## Installation

### HACS (custom repository)

The repository is currently private; these are the intended public custom-repository installation steps. Home-D00 is not yet listed in the HACS or Home Assistant Marketplace catalog.

1. In HACS, open **⋮ → Custom repositories**.
2. Paste `https://github.com/Ryanmnolan/ha-brother-cnc-d00`, choose type **Integration**, then click **Add**.
3. Search for **Brother CNC**, install it, and restart Home Assistant.

### Manual

1. Download the latest release.
2. Copy `custom_components/brother_cnc` into your Home Assistant `config/custom_components/` folder. You should end up with `config/custom_components/brother_cnc/manifest.json`.
3. Restart Home Assistant.

---

## Setup

1. Go to **Settings → Devices & services → Add integration → Brother CNC**.
2. Fill in:

   | Field | Example | Notes |
   |---|---|---|
   | Name | `Mill 1` | Entity IDs start with this, e.g. `sensor.mill_1_part_counter_1` |
   | Host | `192.168.1.50` | The machine's IP address |
   | Port | `4840` | OPC UA default |
   | Username / Password | | Leave blank if the machine allows anonymous access |
   | Timeout | `5` s | |
   | Max batch | `100` | Most nodes in one read request |

3. The next screen reads the seven base tags and shows how many answered, e.g. **7 of 7 tags answering**. Press **Submit**.

Each machine is added as its own device. Add the integration again for more machines.

---

## How it reads the machine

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

---

## Entities

**On by default:** Operation mode, Block skip, Optional stop, Single block, Dry run, Machine lock, Coolant flood pump, Washdown pump, Door, Rapid / Feed / Spindle override, Emergency stop, Program, Program running, Feed rate, Spindle speed, Spindle tool, Next tool, Spindle tool name, Alarm, Active alarms, Part counter 1–4 with targets, Tool list, Axis positions, Modal codes.

**Off by default** (turn on in **Configure → Sensors on / off**): Outer / Inner / Side door, Data protection, Door interlock left / right, Spindle pot, Inner pallet, Spindle tool life, Conversation counters, individual axis positions.

**Diagnostics:** OPC UA connection, OPC UA read time (its attributes show every tag's status and current rate), Paused nodes.

Notes:

- **Door** is on when the inner or side door is open. The outer door is ignored by default because some machines always report it as open. Change this in **Machine settings**.
- **Tool list:** the state is the number of tool records. Every parsed record is in the `tools` attribute. This is the tool table, not the magazine pot list.
- **Active alarms:** the state is the number of active alarms. Each alarm is listed in the attributes with its code (e.g. `NC2004`), slot and auxiliary data.

The full list is in [docs/entity-reference.md](docs/entity-reference.md), with a machine-readable version in [docs/entity-catalog.json](docs/entity-catalog.json).

### Alarm messages (optional)

To show a message, cause and solution for each alarm, put a file named `brother_alarm_codes.json` in your Home Assistant config folder. The file name can be changed in **Machine settings**. Format:

```json
[
  {
    "category": "NC",
    "start": 2004,
    "end": 2004,
    "message": "Tool life end",
    "cause": "The tool life of the tool has run out.",
    "solution": "Replace the tool and reset the tool life."
  }
]
```

`category` is the two-letter alarm group (`EX`, `EC`, `SV`, `NC`, `IO`, `SP`, `SM`, `SL`, `CM`, `PN`, `FN`, `OM`). `start` and `end` give the alarm number range the entry covers.

---

## Configuration

**Settings → Devices & services → Brother CNC → Configure**

| Menu item | What it does |
|---|---|
| Tags on / off | Choose which tags (and custom nodes) are read. Turning a tag off removes its sensors. |
| Poll rates (running / idle) | Set a running rate and an idle rate for each tag |
| Sensors on / off | Choose which sensors are created |
| Machine settings | Turret size, ignore outer door, alarm codes file |
| Node IDs | Override a tag's node ID; blank uses the default. Write nodes are refused. |
| Test the tags now | Reads every enabled tag once and shows which ones answer |
| Add a custom node | Read any other node as a raw value (number, on/off or text) at its own rate |
| Remove custom nodes | |
| Find more nodes | Browse the machine's address space. Results fill the custom node picker; write and method nodes are left out. |
| Connection settings | Host, port, login, timeout, batch size |

Saving reloads only this integration.

---

## Polling rules

These are built in and can't be turned off:

1. **One polling connection per machine.** Reads are sent one at a time and never overlap.
2. **Shared rate steps:** 1, 2, 5, 10, 15, 30 s; 1, 2, 5, 10, 15, 30 min; 1 h. Every step divides one hour, so tags line up.
3. **Read together.** Every tag due in the same second goes in a single Read request.
4. **Linked tags.** ATCTLD is always read in the same request as PDSP, so tool data from different moments is never mixed during a tool change.
5. **Running / idle rates.** When no program is running, each tag drops to its idle rate. When a program starts, idle tags are read immediately and return to their running rate.
6. **No pile-up.** If a read runs long, missed ticks are skipped, not queued.
7. **Bad nodes pause themselves.** After three bad answers in a row a node is paused and retried every 10 minutes.
8. **Lost connection.** Polling stops and entities become unavailable. Reconnect attempts wait 5, 10, 30, then 60 s. After reconnecting, every tag is read once.
9. **Disabled tags are never read.** Nothing is read faster than once per second.

With the defaults, a running machine gets about one request per second containing 4–7 tags. An idle machine gets roughly half that.

Setup, *Test the tags now*, *Find more nodes* and *Connection settings* each open a short separate session. Avoid running them while you are validating the poller on a machine.

---

## Dashboard card

The integration serves its own Lovelace card. There is nothing extra to install.

1. Go to **Settings → Dashboards → ⋮ → Resources → Add resource**.
2. URL: `/brother_cnc_static/brother-cnc-card.js?v=0.4.4`, type **JavaScript module**.
3. Refresh the browser, then add a card and search for **Brother CNC**.
4. Pick the machine's **OPC UA connection** entity and a layout.

Layouts: **Operator overview**, **CNC control panel**, **Production monitor**, **Tool database**, **Position monitor**, **Diagnostics**.

Each card takes one machine connection entity and finds that machine's other entities itself. Colors, theme presets, font sizes, titles, labels and visible sections can all be set in the visual editor. When the connection is down, the card hides live values and shows a warning instead.

```yaml
type: custom:brother-cnc-card
entity: binary_sensor.mill_1_opc_ua_connection
layout: operator
name: Mill 1
```

More:

- [Dashboard guide](docs/dashboard-guide.md)
- [Building your own cards](docs/build-your-own-cards.md)
- [YAML examples](dashboards/single-entity/)

After updating the integration, change `?v=` in the resource URL to the new version and hard-refresh the browser.

---

## Troubleshooting

| Problem | Try |
|---|---|
| "Can't reach the machine" | Check the IP, that port 4840 is reachable from Home Assistant, and that the OPC UA server is on |
| "Username or password rejected" | Use the OPC UA login set on the machine |
| Fewer than 7 tags answering | Run **Configure → Test the tags now**; check the node IDs under **Node IDs** |
| Sensor stays unavailable | Make sure its tag is on in **Tags on / off** |
| Paused nodes is above 0 | Its attributes list the node and the error |

**Device → ⋮ → Download diagnostics** gives each tag's raw text, its parsed values and its poll status in one file. It can contain program, tool and production data, so review it before sharing.

---

## Limitations

- Security mode *None* with optional username/password only. Certificate-based security isn't supported yet. Use a trusted, isolated machine network; do not expose OPC UA to the internet.
- Designed for CNC-D00 controllers and tested against a simulator. Physical CNC-D00 validation is pending; other Brother controllers are untested.
- Some optional tags (energy log, monitor times) are shown as raw values, because their units and formats aren't confirmed yet.

## Safety

This is a monitoring integration, **not a safety-rated system**. Never use its readings to decide whether it is safe to approach, open or operate a machine. The machine's own safety systems and procedures always take priority.

## Project identity

<img src="assets/icon.png" alt="Home-D00 CNC integration icon" width="144">

**Home-D00** is the independent project name. A standalone Node-RED integration is planned; it is not included in this release. See the [development roadmap](ROADMAP.md), [contribution guide](CONTRIBUTING.md), and [security policy](SECURITY.md).

Brand assets: [horizontal logo](assets/logo.png) · [square icon](assets/icon.png).

## Disclaimer

This is an independent project. It is not affiliated with, endorsed by or supported by Brother Industries, Ltd. Brother, SPEEDIO and CNC-D00 are trademarks of their respective owners.
