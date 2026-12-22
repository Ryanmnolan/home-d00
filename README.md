![Home-D00](assets/logo.png)

# Home-D00

Home-D00 connects Brother SPEEDIO machines with the CNC-D00 control to Home Assistant. I wanted a way to use machine data without having to build a separate monitoring system for every machine.

The integration reads directly from the control over OPC UA. You can use the data in dashboards, production tracking, notifications and Home Assistant automations. Each machine gets its own device and entities.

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

Install using HACS as a custom repository once repository access is available, or copy the integration manually. See [installation](docs/installation.md) for both methods.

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

These examples use the Home-D00 v0.4.45 cards with simulated machine data.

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

These two send a message to your phone, one when an alarm comes up and one when a program finishes. They only need sensors that are on by default, plus the Home Assistant app on your phone.

1. Go to **Settings → Automations & scenes → Create automation → Create new automation**.
2. Open **⋮ → Edit in YAML** and paste in one of the examples.
3. Change `mill_1` and "Mill 1" to your machine, and `mobile_app_your_phone` to your phone.

Both were tested in Home Assistant with simulated values, not on a real machine yet. Try them on yours before you count on them.

### Alarm notification

Sends the code of each new alarm and the program name. If you've added an [alarm descriptions file](docs/alarm-database.md), the description is included. An alarm that's still active after a lost connection is sent again.

<details>
<summary>Show the YAML</summary>

```yaml
alias: CNC alarm notification
description: Sends the new alarm code(s) to a phone. Replace mill_1 and your_phone.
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
```

</details>

### Program finished notification

Sends the program name and run time when the control goes from `operation` to `reset`, unless there's an active alarm or the e-stop is pressed. Pressing Reset in the middle of a program looks the same to Home Assistant, so that sends a message too. If the program was paused, the run time only counts from the last restart.

<details>
<summary>Show the YAML</summary>

```yaml
alias: CNC program finished notification
description: Tells a phone when a program ends without an alarm. Replace mill_1 and your_phone.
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
  - action: notify.mobile_app_your_phone
    data:
      title: Mill 1 finished
      message: "{{ program }} finished. Run time {{ run_seconds // 60 }} min {{ run_seconds % 60 }} s."
      data:
        tag: mill_1_finished
        channel: CNC finished
```

</details>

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
| [Compatibility](docs/compatibility.md) | Controller and test records |

Home-D00 is read-only. It does not start programs or change machine data. Use the machine's local controls and safety systems for operation and personnel protection.

## Development

See the [changelog](CHANGELOG.md), [roadmap](ROADMAP.md) and [contributing guide](CONTRIBUTING.md). A separate Node-RED integration is planned.

Home-D00 is an independent project and is not affiliated with or endorsed by Brother Industries or Yamazen.
