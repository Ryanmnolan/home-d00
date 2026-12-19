# Testing on a real machine

The simulator proves the code. It doesn't prove the machine. Before you call a machine model supported, run through this on the real thing and record what you saw in [Compatibility](compatibility.md).

Get the owner's OK first and follow the shop's rules for working around the machine. Everything here is read-only. You never need to make an alarm, open a door mid-cycle or push an e-stop to test Home-D00. If a step needs a state the machine isn't in, mark it not tested and move on.

Write down at the start: Home-D00 version, Home Assistant version, machine model, control software version (the VER tag shows it), which tags are on and their poll rates.

## 1. Baseline

Before connecting, note how the control behaves: screen response, any existing OPC UA clients, any communication alarms. You want to know what normal looks like so you can tell if anything changes.

## 2. Idle check

Add the machine with the machine idle in MEM mode. All seven base tags should answer. Then check, at the control:

- Mode, folder and program match
- Each panel key you can toggle safely (single block, optional stop, block skip) follows within a second or two
- Part counters 1 to 4 and their targets match the work counter screen
- The spindle tool and next tool match, and the Tool list count matches the tool table
- Tool names, lengths and wear match a few tools you pick at random. Check the units.

## 3. Running

Watch a normal cycle without touching anything:

- Program running turns on and off, and Operation status goes operation → reset
- Spindle speed and feed rate track the screen
- The spindle tool and pot update through a tool change
- Counters step when the program ends
- **OPC UA read time** stays steady and **Paused nodes** stays at 0

Keep an eye on the control itself. The screen shouldn't lag any more than it did at baseline.

## 4. Optional tags

Turn on the optional tags you plan to use, one or two at a time. Check each against its screen on the control, and watch read time after each one.

## 5. Network recovery

Do this while the machine is idle. Unplug the Home Assistant end, or block the route, for a minute. Every sensor should go unavailable, not freeze on old values. Restore it. Home-D00 should reconnect on its own within about a minute and read every tag once.

## 6. Long run

Leave it running for a shift or more with your normal tags. Afterwards check the connection history for drops, the read time for drift, and the control for anything unusual.

## 7. Record it

For each step mark pass, fail or not tested, and add a row to [Compatibility](compatibility.md). Strip IP addresses, logins and customer data from anything you share.
