# Installation and configuration

- Home Assistant **2026.11** or newer
- A Brother machine with a CNC-D00 controller and its OPC UA server turned on
- A network route from Home Assistant to the machine on TCP port **4840**
- The machine's OPC UA username and password (if login is turned on)


## Installation

### HACS (custom repository)

The repository must be accessible to HACS. Home-D00 is not listed in the default HACS catalog.

1. In HACS, open **⋮ → Custom repositories**.
2. Paste `https://github.com/Ryanmnolan/ha-brother-cnc-d00`, choose type **Integration**, then click **Add**.
3. Search for **Brother CNC**, install it, and restart Home Assistant.

### Manual

1. Download the latest release.
2. Copy `custom_components/brother_cnc` into your Home Assistant `config/custom_components/` folder. You should end up with `config/custom_components/brother_cnc/manifest.json`.
3. Restart Home Assistant.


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
