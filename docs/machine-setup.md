# Connecting to the machine

The CNC-D00 has an OPC UA server built in. Home-D00 is just another client on it. Nothing gets installed on the control, and you don't touch the ladder or the NC programs. What you do need is the network set up and the OPC UA login squared away.

This page is everything reading needs. Writing needs a few more settings on the control; see [Writing to the machine](writing.md#machine-settings).

## What the control expects

| Item | Value |
|---|---|
| Endpoint | `opc.tcp://<machine IP>:4840/` |
| Port | 4840. It's fixed on the D00 and can't be changed. |
| Security | Home-D00 connects with security policy **None** |
| Login | Username and password, or anonymous if no server user is set |
| Clients | Up to 10 at once. The 11th is refused with `BadTooManySessions`. |

The OPC UA settings are in the communication parameters, under **Ethernet/FTP**:

- **IP address** (or host name). This is what you type into Home Assistant.
- **Server user name** and **Password as server**. If these are set, the machine wants that login. If they're blank, it accepts anonymous connections.
- **OPC UA security communication**. Leave it at **0: None**. Home-D00 doesn't do certificates. Any other setting needs a server certificate on the machine and a client certificate on the other end, and Home-D00 won't connect.
- **Restrict Ethernet access**. If this is **1: Yes**, the machine only runs the OPC UA server when a server user name and password are set. With no login and the restriction on, the server is off and clients get `BadTcpInternalError`. Most machines have the login set, so get it from whoever owns the machine.

Menu paths move around between control software versions, so I don't list them here. If you can't find a parameter, look it up in the Operation Manual for your version under *Server functions → OPC UA*.

## The network

Home Assistant has to reach the machine on TCP 4840. Keep the machines on their own network or VLAN and route to them from Home Assistant. Don't forward 4840 to the internet. The connection is unencrypted, and the OPC UA server on the control can do a lot more than Home-D00 asks of it.

Before adding a machine, check it with a general OPC UA client like UaExpert from a PC on the same network. If UaExpert connects with the same login and can browse `Objects → MachiningCenter`, Home-D00 will connect too. If it can't, fix that first. It saves a lot of guessing later.

## Count the clients

Ten clients sounds like plenty until you count them. Cell controllers, MES or monitoring packages, a tablet app and an engineer's laptop all use a session. Home-D00 holds **one** session per machine for polling. It opens a second, short one only while you're in the setup screens (adding the machine or changing its connection settings). If a machine is already busy with other clients, talk to the owner before adding another.

## When the machine won't talk

A few states on the control stop OPC UA on purpose:

- **Maintenance screens.** While someone is in the sub-screens under the maintenance menu, the control stops slave communication. Home-D00 shows the machine as disconnected and reconnects on its own when they back out.
- **Master station mode.** Sending or receiving through the *External program I/O* screens can block other communication for a moment.
- **Large exports.** Outputting all data, or the production database, pauses the server until the output is done.

None of these are faults. You'll see them as short gaps in the connection history.

## First connection

Add the machine with the [installation guide](installation.md). The setup screen reads the seven base tags once and tells you how many answered. Then stand at the control and compare a few values: mode, program, a part counter, the spindle tool. Once those line up, turn on the optional tags you actually need, one or two at a time.

Out of the box Home-D00 only reads, and the reads don't need **Remote operation** turned on. Writing (starting programs, changing tool data, offsets and the rest) stays off until you turn it on for a machine. It needs more settings on the control, listed in [Writing to the machine](writing.md#machine-settings). Home-D00 never resets alarms.
