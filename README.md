<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark-mode.png">
    <img src="assets/logo.png" alt="Home-D00" width="740">
  </picture>
</p>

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

In Home Assistant, go to **Settings → Devices & services → Add integration → Brother CNC**. Enter the machine name, IP address and OPC UA login. Repeat for each machine.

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

These examples use the Home-D00 v0.4.5 cards with simulated machine data.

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
