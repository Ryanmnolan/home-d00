# Writing to the machine

Home-D00 can also send commands to the control: change the mode and panel keys, select and start a program, and change tool data, work offsets, macro variables, part counters and PLC addresses. It's off for every machine until you turn it on.

Everything here has been run on a real CNC-D00: panel keys, mode, program select and start, a tool wear value, a work offset, a macro variable, a part counter target and a PLC relay, each written, read back and put back.

## Turning it on

1. **Settings → Devices & services → Home-D00 → Configure → Writing to the machine.**
2. Type `UNDERSTAND` in capital letters and press Submit.

The machine reloads and gets a **Last write command** sensor. To turn writing off again, open the same page and untick **Writing on**.

The same page has two more settings:

- **PLC addresses that may be written.** Empty means no PLC writes at all. List only addresses you know are safe to change, like `M01000-M01010, D0100`.
- **Allow program start with an operator message showing.** Off by default, so a start waits until the message is cleared at the machine.

## Who can write

A person signed in to Home Assistant with full access. Read-only users are refused, and so are automations and scripts that don't run as a person. That's on purpose: a write should always have a name in the log.

## Machine settings

Reading only needs the OPC UA login. Writing runs into four more settings on the control. Change them only with the machine owner's OK.

| Setting | Needed for | Set to |
|---|---|---|
| **Remote operation** | Program start | `1: Valid` |
| **Data overwrite (slave)** | Tool data, offsets, macros, counters | `1: Yes` |
| **DATA PROTECTION** key | Any data write | Off |
| **Restrict Ethernet access** | Everything | Must let the Home Assistant host in |

With Remote operation on, every client that can reach the machine with the login can start it. Keep the machine behind a firewall that only lets Home Assistant (and whatever else you trust) reach port 4840.

## What every command does

1. Reads the machine first: mode, run state, alarms, doors, e-stop, data protection.
2. Refuses if the command's checks fail. Nothing is sent.
3. For data, compares the value on the machine with the `expected` value you gave. If they differ, nothing is written, so you never overwrite a number someone just changed at the control.
4. Writes it to the journal, sends one write, then reads it back.

Home-D00's own reading pauses while a command runs and reads everything again right after, so the dashboard shows the result straight away.

A command comes back as one of these:

| Result | Meaning |
|---|---|
| **VERIFIED** | Sent, and the read-back shows the new value. |
| Error: a check failed | Stopped before sending: wrong mode, machine running, alarm, expected value didn't match, bad input. Nothing changed. |
| Error: *Machine refused …* | Sent, and the control said no, usually one of the machine settings above. Nothing changed. |
| Error: *Outcome unknown* | Sent, but the answer didn't confirm it, for example the network dropped mid-write. Writing locks out (see below). |

Commands don't queue. If one is still running on that machine, the next is refused.

## Lockout

After an *Outcome unknown*, every write on that machine is refused until someone checks the machine. Go and look: did the last command happen? Fix anything it left half done. Then open **Configure → Writing to the machine**, write what you checked, type `CLEARED` and press Submit. The note goes in the journal (`.storage/brother_cnc_writes_<entry>.jsonl` in the config folder).

## Commands

All of them are Home Assistant actions under `brother_cnc`. Try them from **Developer tools → Actions**. With more than one machine writing, add `config_entry_id` to pick one.

### Mode and panel keys

`brother_cnc.set_mode`: `mode` is `MNL`, `MDI`, `MEM` or `EDIT`. The machine must be in reset.

`brother_cnc.set_panel_key`: `key` is `B.SKIP`, `OP.STP`, `SINGL`, `DRY` or `M.LCK`, and `on` is true or false. Dry run and machine lock only change in reset, the others any time.

```yaml
action: brother_cnc.set_panel_key
data:
  key: M.LCK
  "on": true
```

Quote `"on"` in YAML, or it turns into `true`.

### Programs

`brother_cnc.select_program`: `program` as the control shows it. `1`, `0001` and `O0001` are the same program. The machine must be in reset.

`brother_cnc.start_program` needs `confirm: START`. Leave `program` blank to start the selected one. Before it sends anything it needs MEM mode, the machine in reset, no alarms, no operator message, e-stop released, and the inner and side doors closed. With `require_machine_lock: true` it also needs machine lock on, which is the way to do a first start on any machine: no axis moves.

```yaml
action: brother_cnc.start_program
data:
  confirm: START
  require_machine_lock: true
```

The control refused a start sent without a program name, so Home-D00 always sends the selected program's name.

`brother_cnc.start_pallet_program` works the same way. The control cancels any pallet start that's already scheduled.

There is no feed hold or stop command. A feed hold sent over OPC UA stays on at the control until it's released over OPC UA, so a dropped connection could leave the machine held. Use the machine's own feed hold and e-stop.

### Data

All data writes need the machine in reset, and each one needs `expected`, the value it has now. Tool, offset and macro writes also need the DATA PROTECTION key off. `brother_cnc.read_state` with a list of `nodes` returns the current values.

| Action | Fields | Range |
|---|---|---|
| `write_tool` | `tool` (1–99, 201–299), `field`, `value`, `expected` | Lengths ±999.999, wear ±99.999, life 0–9999999, life unit 1–5 |
| `write_tool_name` | `tool`, `name` (12 characters), `expected` | |
| `write_work_offset` | `coordinate` (`G054`–`G059`, `X001`–`X300`, `H001`), `axis` (X Y Z A B C), `value`, `expected` | |
| `write_macro` | `bank` (`MCRN`/`MCRS`), `variable` (500–999), `value`, `expected` | ±999999.999 |
| `write_counter` | `counter` (1–4), `field` (`current`/`target`), `value`, `expected` | 0–999999 |
| `write_plc` | `address` (`M00000`–`M10239`, `D0000`–`D8191`), `value`, `expected` | M true/false, D −32768 to 32767 |

Tool `field` is one of `length`, `length_wear`, `radius`, `radius_wear`, `position_x`, `position_y`, `position_x_wear`, `position_y_wear`, `life_monitoring`, `life`, `life_warning` or `initial_life`.

Decimals follow what the control shows for that value. A value with more decimals than the control keeps is refused, not rounded. Write `10.`, `10.0` or `10.000`, they're all fine.

`radius` and `radius_wear` are the cutter compensation as a radius, not a diameter: a 1/2 in end mill is 0.2500 (checked on a W1000 with control 6.001).

```yaml
action: brother_cnc.write_tool
data:
  tool: 12
  field: length_wear
  value: "-0.005"
  expected: "0.0000"
```

### PLC addresses

Only addresses in the allow-list are accepted. PLC writes don't need the machine in reset, because handshakes with the ladder often happen mid-cycle.

`write_plc` sets a value and leaves it. Most Brother ladder commands act on a rising edge, so a pulse is two writes: ON, check the ladder saw it, then OFF. Read the result back before you trust it. If the ladder is busy (loading a program, for example) it can ignore a request without saying so.

## Not a safety system

Home-D00 checks the machine before every command, but those checks are only as good as the last reading, and the network can drop. The machine's own interlocks, e-stop and feed hold stay in charge. Don't use it to protect people.
