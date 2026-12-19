# Installation

You need:

- Home Assistant **2026.11** or newer
- A CNC-D00 with its OPC UA server on (see [Connecting to the machine](machine-setup.md))
- A network route from Home Assistant to the machine on TCP **4840**
- The machine's OPC UA username and password, if it has one

## Install

### HACS

Home-D00 isn't in the default HACS list yet, so add it as a custom repository.

1. In HACS, open **⋮ → Custom repositories**.
2. Paste `https://github.com/Ryanmnolan/ha-brother-cnc-d00`, pick **Integration** and click **Add**.
3. Search for **Home-D00**, download it and restart Home Assistant.

### By hand

1. Download the latest release zip.
2. Copy the `custom_components/brother_cnc` folder into your Home Assistant `config/custom_components/` folder. When you're done, `config/custom_components/brother_cnc/manifest.json` should exist.
3. Restart Home Assistant.

## Add a machine

Go to **Settings → Devices & services → Add integration** and search for **Home-D00**.

| Field | Example | What it's for |
|---|---|---|
| Name in Home Assistant | `Mill 1` | Every entity ID starts with this, so `Mill 1` gives you `sensor.mill_1_part_counter_1`. Pick it before you build dashboards. |
| Machine IP address | `192.168.1.50` | The IP set in the control's communication parameters |
| OPC UA port | `4840` | Always 4840 on the D00 |
| Username / Password | | The machine's OPC UA login. Leave blank if it allows anonymous. |
| Timeout | `5` s | How long to wait for an answer before calling it a failure |
| Most nodes in one read request | `100` | Leave it unless you have a reason |

Submit. The next screen reads the seven base tags once and shows something like **7 of 7 tags answering**. If you see fewer, the list shows which tag failed and why. You can add the machine anyway and fix it later from **Configure**.

Each machine becomes its own device. Add the integration again for the next machine.

## Configure

**Settings → Devices & services → Home-D00 → Configure** opens a menu. Saving any page reloads that machine only.

| Menu item | Use it to |
|---|---|
| Tags on / off | Pick which tags are read. Turning a tag off removes its sensors. |
| Poll rates (running / idle) | Set how often each tag is read while a program runs and while it doesn't |
| Sensors on / off | Hide sensors you don't want, without changing what's read |
| Machine settings | Turret size (default 28), ignore the outer door (on by default), alarm descriptions file |
| Node IDs | Point a tag at a different node. Blank uses the default. Write nodes are refused. |
| Test the tags now | Read every enabled tag once and show which ones answer |
| Add a custom node | Read any other node as a raw number, on/off or text sensor, at its own rate |
| Remove custom nodes | Remove nodes you added |
| Find more nodes | Browse the machine and pick nodes for custom sensors. Write and method nodes are left out. |
| Connection settings | Change the IP, port, login, timeout or batch size |

**Ignore the outer door** is on by default because some machines report the outer door as open all the time (an M300 did). With it on, the Door sensor goes by the inner and side doors only. If your machine reports the outer door properly, turn it off.

## Remove a machine

**Settings → Devices & services → Home-D00 →** the machine **→ ⋮ → Delete**. The session to the control closes right away.
