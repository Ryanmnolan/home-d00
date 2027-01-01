# Installation

You need:

- Home Assistant **2026.11** or newer
- A CNC-D00 with its OPC UA server on (see [Connecting to the machine](machine-setup.md))
- A network route from Home Assistant to the machine on TCP **4840**
- The machine's OPC UA username and password, if it has one

## Install

### HACS

Home-D00 is in the HACS store.

1. Open **HACS** and search for **Home-D00**.
2. Open it, click **Download** and restart Home Assistant.

If it doesn't show up, HACS may not have refreshed its list yet: open **⋮ → Reload data**. Or add it as a custom repository: **⋮ → Custom repositories**, paste `https://github.com/Ryanmnolan/home-d00`, pick **Integration** and click **Add**.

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
| Writing to the machine | Turn writing on (type `UNDERSTAND`) or off, set the PLC allow-list, clear a lockout. See [Writing to the machine](writing.md). |
| Connection settings | Change the IP, port, login, timeout or batch size |

The Door sensor goes by the inner and side doors only, because some machines report the outer door as open all the time (an M300 did).

## Remove a machine

**Settings → Devices & services → Home-D00 →** the machine **→ ⋮ → Delete**. The session to the control closes right away.
