# Troubleshooting

Start with the diagnostics. **Device → ⋮ → Download diagnostics** gives you every tag's raw text, what Home-D00 parsed out of it, and the poll status, all in one file. Most questions are answered by comparing the raw text with what's on the control's screen. The file can hold program names, tool data and production counts, so read it before you send it to anyone.

## Can't connect

| What you see | Usually means | What to do |
|---|---|---|
| "Can't reach the machine" | No route to TCP 4840, wrong IP, or OPC UA is off | Ping the machine from the Home Assistant host. Check the IP in the control's communication parameters. Try UaExpert from a PC on the same network. |
| "Username or password rejected" | Login doesn't match the control | Use the **Server user name** and **Password as server** from the Ethernet/FTP communication parameters |
| `BadTcpInternalError` in the log | **Restrict Ethernet access** is Yes and no server login is set, so the control has the OPC UA server off | Set a server user name and password on the control, then use them in Home-D00 |
| `BadTooManySessions` | Ten clients are already connected | Find out what else is connected. Cell controllers, MES packages and laptops left running all count. |
| Certificate errors | **OPC UA security communication** isn't 0: None | Set it to 0: None. Home-D00 doesn't use certificates. |
| "Can't reach the machine" with a cable straight from the Home Assistant host to the machine | The host's wired port has no address on the machine's network. With no router on that cable, nothing hands one out. | Give the host's wired port a fixed address on the machine's subnet, with no gateway. Example: machine 192.168.0.101/24, host 192.168.0.217/24. Then ping the machine. |
| Drops out for a few minutes, then comes back | Someone is in the maintenance menu sub-screens, or a large data export is running | Normal. The control pauses slave communication for both. |

## Connected, but some data is missing

| What you see | What to do |
|---|---|
| Fewer than 7 base tags answering | The tag check when you add a machine lists which tag failed and the status code. Check that tag's group is turned on at the controller; you can also turn the tag off under **Configure → Tags on / off**. |
| A sensor stays unavailable | Its tag is probably off. Check **Tags on / off**, then **Sensors on / off**. |
| **Paused nodes** is above 0 | A node failed three times in a row. The sensor's attributes name the node and the error. It retries every 10 minutes on its own. |
| Cycle times missing | Turn on PRDD2 |
| Tool table empty | TOLN is read every 30 s while running and every 5 min while idle. Give it a minute after setup. |

## Values that look wrong

| What you see | Why |
|---|---|
| Door shows closed with the outer door open | By design: the Door sensor ignores the outer door, because some machines report it open all the time. The Outer door sensor still shows it. |
| Rapid override shows "Speed 1"–"Speed 4" | That's how the control reports it. Rapid is a setting, not a percentage. 100% and 0% show as percentages. |
| Feed or spindle override is unknown | The control reports 999 when that override is prohibited. The sensor's `prohibited` attribute is true. |
| Program running never turned on for a short program | A program that starts and ends between two reads can be missed. The MEM tag is read every second, so test with programs that run at least 30 seconds. |
| Tool life doesn't look like a percent | It isn't one. Depending on the tool's settings it's minutes, holes, cycles or not counted. |
| Spindle tool name shows "—" | The tool has no name in the tool table, or there is no tool in the spindle |

## Writing

| What you see | What to do |
|---|---|
| "Writing is off for …" | Turn it on under **Configure → Writing to the machine**. |
| `Unauthorized` | The action didn't come from a signed-in person with full access. Automations and scripts that don't run as a person can't write. |
| "Machine refused StartProgram" | Set **Remote operation** to 1: Valid at the control. |
| "Machine refused write to …" for tool, offset, macro or counter data | Set **Data overwrite (slave)** to 1: Yes, and turn the DATA PROTECTION key off. |
| "Operator message active" | Clear the message at the machine, or allow it under **Configure → Writing to the machine**. |
| "Locked out by an UNCERTAIN command" | Check the machine, then clear it under **Configure → Writing to the machine**. See [Lockout](writing.md#lockout). |
| "…has more decimals than the control keeps" | Use no more decimals than the control shows for that value. |

## Alarm descriptions

Alarm codes come straight from the control. To show a message, cause and fix next to each code, Home-D00 needs a local alarm descriptions file. See the [alarm database guide](alarm-database.md).

## Before you report a problem

Note the Home-D00 version, Home Assistant version, machine model and control software version (the VER tag has it), and attach the diagnostics file with the IP addresses and login removed.
