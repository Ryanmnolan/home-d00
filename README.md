![Home-D00](assets/logo.png)

# Home-D00

[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://github.com/hacs/integration)

Home-D00 connects Brother SPEEDIO machines with the CNC-D00 control to Home Assistant. I wanted a way to use machine data without having to build a separate monitoring system for every machine.

The integration reads directly from the control over OPC UA. You can use the data in dashboards, production tracking, notifications and Home Assistant automations. Each machine gets its own device and entities.

It can also write to the machine: start programs, set panel keys and change tool data, offsets, macros, counters and PLC addresses. That's off until you turn it on for a machine.

## Machine data

- Operation mode, current program and running status
- Spindle speed, feed rate and overrides
- Active alarms, panel status and coolant
- Four part counters and targets
- Tool database, spindle tool and next tool
- Axis positions and modal codes
- Optional cycle times, alarm history, maintenance, work offsets and macro variables

## Getting started

You need Home Assistant 2026.11 or newer, a CNC-D00 with OPC UA enabled, and a network connection to the control. The default OPC UA port is 4840.

Home-D00 is in the HACS store: open HACS, search for **Home-D00**, download it and restart Home Assistant. You can also copy the integration by hand. See [installation](docs/installation.md) for both.

In Home Assistant, go to **Settings → Devices & services → Add integration → Home-D00**. Enter the machine name, IP address and OPC UA login. Repeat for each machine.

## Dashboards

Seven card layouts are included: operator, control panel, production, tools, position, diagnostics and alarms. Each card needs just the machine's OPC UA connection entity. Change the layout, colors, labels and gauge scales to suit your shop.

```yaml
type: custom:brother-cnc-card
entity: binary_sensor.mill_1_opc_ua_connection
layout: operator
name: Mill 1
```

See the [dashboard guide](docs/dashboard-guide.md) to register the card and find your entity ID.

## Dashboard examples

These examples use simulated machine data.

### Operator dashboard

![Operator dashboard](images/screenshots/operator.png)

### Multiple machines

![Dual-machine dashboard](images/screenshots/dual-machine.png)

### Production monitoring

![Production monitoring](images/screenshots/production.png)

### Tool database

![Tool database](images/screenshots/tools.png)

### Alarms

![Alarm monitoring](images/screenshots/alarms.png)

### Card appearance

![Card customization examples](images/screenshots/customization.png)

## Automation examples

These two send a phone message and an email, one when an alarm comes up and one when a program finishes. They only need sensors that are on by default.

**Set up the phone and email**

- **Phone:** install the Home Assistant app and sign in to the same Home Assistant that has your machine.
- **Email:** go to **Settings → Devices & services → Add integration → SMTP** and enter your mail server. Then use **Add recipient** for each person who should get the emails. Each one gets its own notify entity. Gmail needs an app password instead of your normal one. See the [SMTP page](https://www.home-assistant.io/integrations/smtp/) for details.

**Add the automations**

1. Go to **Settings → Automations & scenes → Create automation → Create new automation**.
2. Open **⋮ → Edit in YAML** and paste in one of the examples.
3. Change `mill_1` and "Mill 1" to your machine, `mobile_app_your_phone` to your phone and `notify.your_email` to your email recipient.

The phone message and the email go out side by side, so a problem with one doesn't stop the other. If you only want one of them, delete the other block, from its `- action:` line to the end of that block.

Both have run on a real machine. Try them on yours before you count on them.

### Alarm notification

Sends the code of each new alarm and the program name. If you've added an [alarm descriptions file](docs/alarm-database.md), the description is included. An alarm that's still active after a lost connection is sent again.

<details>
<summary>Show the YAML</summary>

```yaml
alias: CNC alarm notification
description: Sends the new alarm code(s) to a phone and email. Replace mill_1, your_phone and your_email.
mode: queued
max: 10
triggers:
  - trigger: state
    entity_id: sensor.mill_1_active_alarms
variables:
  # Alarms that are in the new reading but were not in the last one.
  # OM (operator messages) are skipped. Delete the rejectattr line to get them too.
  old_codes: >-
    {{ ((trigger.from_state.attributes.get('alarms') or []) if trigger.from_state else [])
       | map(attribute='code') | list }}
  new_alarms: >-
    {{ ((trigger.to_state.attributes.get('alarms') or []) if trigger.to_state else [])
       | rejectattr('category', 'eq', 'OM')
       | rejectattr('code', 'in', old_codes)
       | list }}
conditions:
  - condition: template
    value_template: "{{ new_alarms | count > 0 }}"
actions:
  # Sent side by side, so a problem with one doesn't stop the other.
  - parallel:
      - action: notify.mobile_app_your_phone
        data:
          title: "Mill 1 alarm: {{ new_alarms | map(attribute='code') | join(', ') }}"
          message: |-
            {% for a in new_alarms -%}
            {{ a.code }}{% if a.description_known %} - {{ a.message }}{% endif %}
            {% endfor -%}
            Program: {{ states('sensor.mill_1_program') }}
          data:
            tag: mill_1_alarm
            channel: CNC alarms
            importance: high
            priority: high
            ttl: 0
      - action: notify.send_message
        target:
          entity_id: notify.your_email
        data:
          title: "Mill 1 alarm: {{ new_alarms | map(attribute='code') | join(', ') }}"
          message: |-
            {% for a in new_alarms -%}
            {{ a.code }}{% if a.description_known %} - {{ a.message }}{% endif %}
            {% endfor -%}
            Program: {{ states('sensor.mill_1_program') }}
```

</details>

### Program finished notification

Sends the program name and run time when the control goes from `operation` to `reset`, unless there's an active alarm or the e-stop is pressed. Pressing Reset in the middle of a program looks the same to Home Assistant, so that sends a message too. If the program was paused, the run time only counts from the last restart.

<details>
<summary>Show the YAML</summary>

```yaml
alias: CNC program finished notification
description: Sends a phone message and email when a program ends without an alarm. Replace mill_1, your_phone and your_email.
mode: queued
max: 10
triggers:
  - trigger: state
    entity_id: sensor.mill_1_operation_status
    from: operation
    to: reset
variables:
  # Saved right away, before the wait below.
  program: "{{ states('sensor.mill_1_program') }}"
  run_seconds: >-
    {{ (trigger.to_state.last_changed - trigger.from_state.last_changed).total_seconds() | int }}
conditions:
  # Ignore runs shorter than this many seconds. Set to 0 to get every one.
  - condition: template
    value_template: "{{ run_seconds >= 30 }}"
actions:
  # Give the alarm reading time to catch up, then make sure an alarm didn't end the program.
  - delay:
      seconds: 5
  - condition: state
    entity_id: binary_sensor.mill_1_alarm
    state: "off"
  - condition: state
    entity_id: binary_sensor.mill_1_emergency_stop
    state: "off"
  # Sent side by side, so a problem with one doesn't stop the other.
  - parallel:
      - action: notify.mobile_app_your_phone
        data:
          title: Mill 1 finished
          message: "{{ program }} finished. Run time {{ run_seconds // 60 }} min {{ run_seconds % 60 }} s."
          data:
            tag: mill_1_finished
            channel: CNC finished
      - action: notify.send_message
        target:
          entity_id: notify.your_email
        data:
          title: Mill 1 finished
          message: "{{ program }} finished. Run time {{ run_seconds // 60 }} min {{ run_seconds % 60 }} s."
```

</details>

### More ideas

Here's what else you can build from the data Home-D00 reads. These are ideas, not ready-made automations. An asterisk means you need to turn on an extra tag first, under **Configure → Tags on / off**.

| Area | Automation | What it does |
|---|---|---|
| Production | Machine sitting idle | Message when no program has run for 10 minutes during shift hours |
| Production | Stopped mid-program | Message when a program has been paused for more than 2 minutes |
| Production | Parts almost done | Message at 5 parts left, and again when the target is reached |
| Production | Running slow* | Message when a part takes 20% longer than normal |
| Production | Unattended run ended | Louder alert when the machine stops overnight |
| Tools | Tool life low | Sends the tool number, name and life left at the warning level |
| Tools | Morning tool list | Lists every tool at its warning level |
| Tools | Tool offset changed | Sends the tool number with the old and new values |
| Setup | Something left on | Message when a program runs with dry run, machine lock or single block on |
| Setup | Override turned down | Message when feed or rapid stays below 100% |
| Setup | Wrong program | Message when the program doesn't match the scheduled job |
| Maintenance | Maintenance due* | Passes along the control's own maintenance notices |
| Maintenance | Repeat alarm | Message when the same code comes up three times in a day |
| Maintenance | Machine offline | Message when the connection has been down for 5 minutes |
| Reports | End of shift email | Parts made, run time, idle time and alarms for each machine |
| Reports | Power use* | Daily or weekly summary |
| Reports | Probe results* | Message when a measurement is outside limits you set |
| Shop floor | Stack light | Smart lights turn green, yellow or red with the machine |
| Shop floor | Speaker | Announces which machine needs an operator |
| Shop floor | Shop TV | Switches to the machine that's in alarm |
| Shop floor | Lights, air or mist collector | Turns them off when every machine has been idle for 30 minutes |

Don't use any of these for safety. The readings run a second or more behind, and they stop if the network drops.

## Writing to the machine

Writing is off for every machine. To turn it on, go to **Configure → Writing to the machine** and type `UNDERSTAND`. Then you can:

- Change the mode and panel keys (single block, machine lock, dry run, block skip, optional stop)
- Select and start a program
- Change tool data, work offsets, macro variables and part counters
- Write PLC relays and registers you've put on an allow-list

Every command checks the machine first (mode, reset, alarms, doors, e-stop), refuses to change a value that isn't what you expected it to be, and reads the result back. Reads pause while a command runs. Every write is logged with the name of the person who sent it.

There's no feed hold or stop command. Use the machine's own. See [Writing to the machine](docs/writing.md) for the machine settings it needs and every command.

## Documentation

| Guide | Contents |
|---|---|
| [Installation](docs/installation.md) | Install, connect and configure machines |
| [Machine setup](docs/machine-setup.md) | Network and OPC UA requirements |
| [Dashboard guide](docs/dashboard-guide.md) | Layouts and appearance |
| [Build your own cards](docs/build-your-own-cards.md) | YAML, templates and JavaScript |
| [Entity reference](docs/entity-reference.md) | Sensor keys and attributes |
| [OPC UA reference](docs/opc-ua-nodes.md) | Tags and polling rates |
| [Troubleshooting](docs/troubleshooting.md) | Connection and data problems |
| [Writing to the machine](docs/writing.md) | Turning writes on, machine settings and commands |
| [Compatibility](docs/compatibility.md) | Machines it has run on |

Home-D00 is not a safety system. Use the machine's own controls, interlocks and e-stop for operation and personnel protection.

## Development

See the [changelog](CHANGELOG.md) and [contributing guide](CONTRIBUTING.md). A separate Node-RED integration is planned.

Home-D00 is an independent project and is not affiliated with or endorsed by Brother Industries or Yamazen.
