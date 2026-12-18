# Dashboard user guide · Home-D00 v0.4.5

## Start here

The integration bundles one JavaScript dashboard resource with seven layouts. It consumes Home Assistant states, not the CNC directly. Adding cards does not open another OPC UA connection, increase poll rates, or send writes. Cards are not safety-rated displays. The connection state is communication status, not proof that the machine is safe to approach.

This release targets Home Assistant 2026.11 or later; runtime compatibility on earlier versions has not been validated. Install the integration first, restart HA, and ensure a Brother device and its OPC UA connection binary sensor appear. If you are upgrading from 0.4.0, do not remove your config entries. Existing entity IDs/unique IDs are retained. New live attributes identify the owning machine and stable sensor key.

## Register the card once

1. On your Home Assistant profile enable **Advanced mode** if the Resources screen is not visible.
2. Go to **Settings → Dashboards → Resources** (the three-dot menu may contain Resources).
3. Add URL `/brother_cnc_static/brother-cnc-card.js?v=0.4.5` with type **JavaScript module**. If upgrading, edit the existing resource URL from `?v=0.4.3` to `?v=0.4.5` rather than adding a second copy. Do not add multiple copies of the resource.
4. Refresh the dashboard/browser. The resource is served by the integration after HA loads it. No external CDN, HACS frontend dependencies, or npm build is required.
5. Edit a dashboard, Add card, search for **Home-D00** in community cards, choose the OPC UA connection entity for your machine, choose a layout, and Save.

If the dashboard uses YAML resource management, put this in your existing Lovelace `resources` list (do not overwrite other entries):

```yaml
resources:
  - url: /brother_cnc_static/brother-cnc-card.js?v=0.4.5
    type: module
```

For deployments where the static route cannot be used, copy the supplied `custom_components/brother_cnc/frontend/brother-cnc-card.js` file to HA's config `www` directory and instead register `/local/brother-cnc-card.js?v=0.4.5`. Creating `www` for the first time may require a restart. Use only one of these resource URLs. Remove the resource manually before uninstalling the integration.

## Choose your layout

| Layout | Contents | Required data |
|---|---|---|
| `operator` | Status, alarms, spindle/feed, counters, tooling, overrides, panel | Core tags |
| `control` | Gauges, status, overrides, panel, tooling, counters | Core tags |
| `production` | Counters, cycle/cutting time, status, tooling and database | Core tags plus optional PRDD2 |
| `tools` | Searchable and sortable TOLN table, compact/full columns | TOLN / Tool list |
| `position` | Machine, absolute, relative and remaining coordinates, modal groups | PDSP / Axis positions and Modal codes |
| `diagnostics` | Read time, reconnects, batch and tag status while connected | Diagnostic entities |
| `alarms` | Current alarm/operator messages and searchable controller history | ALARM; optional LOG/LOGBK; local catalog for descriptions |

The control panel is a visual monitor, not a remote CNC control. Gauge maxima are display scales, not safe operating limits. Defaults are 16000 rpm and 10000 mm/min; configure them for the relevant model. Override gauges use 100% rapid and 200% feed/spindle display scales. Values are displayed even if above the scale; arcs are clamped. The live sensor units are shown, but physical unit validation remains outstanding.

## YAML, one entity only

Find the actual connection entity in Settings → Devices & services → Home-D00 → your machine → OPC UA connection. The examples below use an illustrative ID; copy yours exactly.

```yaml
type: custom:brother-cnc-card
entity: binary_sensor.brother_cnc_opc_ua_connection
layout: control
```

Duplicate the card and change only `entity` to point to another machine. Different machines may have completely different entity names. Do not select a spindle or tool-list entity: the connection entity is the anchor. If you rename the anchor itself, update this one field. Other sensor renames do not change their stable keys.

## Advanced customization

```yaml
type: custom:brother-cnc-card
entity: binary_sensor.brother_cnc_opc_ua_connection
name: U500Xd2 — Cell 2
layout: control
spindle_max: 16000
feed_max: 10000
sections:
  - status
  - machining
  - overrides
  - counters
  - tooling
  - tools
  - panel
  - position
  - cycle
  - diagnostics
```

`sections` controls order and visibility; omit it or leave it empty to use layout defaults. Supported keys are `status`, `machining`, `counters`, `tooling`, `tools`, `overrides`, `panel`, `position`, `cycle`, `diagnostics`. Name and gauge scales are optional. The visual editor offers machine, layout, name, subtitle, sections, theme, colors, font sizes, common labels, headings and gauge scales. Unknown section keys are ignored. An invalid layout is rejected.

## Tool table

The Tool list sensor's state is a record count. Its `tools` attribute contains the database records; the card renders those records in a scrollable table. Search by number or name (e.g. `12`, `ENDMILL`), sort ascending by the selected field, and enable All fields to display extra parsed columns. Tool life is not automatically a percentage: it may be minutes, holes, cycles, seconds or not counted. The separate `groups` and `limits` attributes are available for your own cards. No tool editing is supported.

## Troubleshooting

| Symptom | Action |
|---|---|
| Custom element doesn't exist | Confirm the resource is a module and URL is correct, the integration is loaded, then refresh. Check browser network/console. |
| Machine entity cannot be selected | Confirm v0.4.5 is installed, the connection entity is enabled and visible, and HA has restarted. Try manual YAML using the exact connection ID. |
| Unknown / disconnected | Check the connection entity itself. Live data is hidden when it is not on. Never treat missing data as a safe condition. |
| Cycle times missing | Enable PRDD2 in Tags on/off and corresponding sensors in Sensors on/off. |
| Tool table unavailable | Enable TOLN and Tool list; wait for the configured tag interval. |
| Old version of card | Change the `?v=` resource suffix on upgrades and refresh; clear frontend cache if needed. |
| Some values are unknown | Optional source tags, disabled entities or unsupported controller fields can be absent. Verify in Developer tools → States. |

To report problems, include integration and HA versions, selected layout, sanitized diagnostics, browser console error and whether the issue reproduces with the simulator. Remove credentials, IPs and customer production/tool details before sharing.

For custom layouts, templates and JavaScript examples, see [Build your own cards](build-your-own-cards.md) and [Entity reference](entity-reference.md).

## Appearance editor (v0.4.3)

Open the dashboard, choose Edit dashboard, then edit a Brother CNC card. Select a theme preset, optionally choose individual colors, set font sizes, and enter title, subtitle, labels and section headings. Save the card. Each instance stores its own appearance; duplicating a card copies its settings. The one machine connection remains the only required entity. Clear individual settings (or delete the keys in YAML) to restore the theme defaults. Themes and label changes do not affect sensor state, units, OPC UA traffic, machine control or other cards.

| YAML field | Purpose |
|---|---|
| `theme_preset` | `home_assistant` (default), `industrial_dark`, `light`, `custom` (inherits HA colors until overridden) |
| `background_color` / `tile_color` | Card and tile backgrounds |
| `text_color` / `secondary_text_color` | Main and secondary text |
| `accent_color` | Gauge arcs and counter progress |
| `connected_color` / `alarm_color` | Connection and warning text; explicit status wording is retained |
| `divider_color` | Dividers and empty gauge/progress track |
| `title_size` | 14–40 px (default 21) |
| `heading_size` | 10–28 px (default 14) |
| `label_size` | 10–24 px (default 12) |
| `value_size` | 12–48 px (default 22) |
| `body_size` | 10–26 px (default 14) |
| `name` / `subtitle` | Card title and optional subtitle; leave subtitle blank to hide it |
| `label_*` / `heading_*` | Common labels and all ten section headings shown in visual editor |
| `labels` | YAML-only map of default display strings to custom labels (rows, tiles, headings, counters, table columns) |

Colors accept RGB arrays such as `[96, 165, 250]` (visual picker format) or quoted `#RRGGBB` / `#RGB` strings. Invalid colors fall back to the preset. Font sizes are clamped. Individual color overrides take priority over the theme. Common visual label fields override the corresponding `labels` mapping. This mapping changes display labels, not live values or state messages. Connection and alarm messages remain factual; do not use cosmetic settings as safety indicators. Ensure adequate contrast, particularly for alarms and disconnected indications.

```yaml
type: custom:brother-cnc-card
entity: binary_sensor.brother_cnc_opc_ua_connection
layout: control
name: M300 — Cell 1
subtitle: Production monitoring
theme_preset: industrial_dark
background_color: [17, 24, 39]
accent_color: [0, 200, 255]
value_size: 30
label_spindle_speed: Spindle RPM
label_counter_1: Job A
heading_machining: Live machining
labels:
  Door: Front door
  Length: Tool length
```

If a hex value entered in YAML is not displayed by the RGB picker, use an RGB array instead. The renderer accepts both. Changes to custom labels are confined to the supported display elements; live status wording, units, tool names, and the underlying entity names are not replaced.

## Display limitations and release information (v0.4.5)

The seven layouts no longer display a fixed read-only header or a monitoring/version footer. The title defaults to the configured machine name; an optional `subtitle` is displayed only when supplied. This is a cosmetic change, not a change of permissions. The integration and cards are read-only: they cannot start, stop, reset, or otherwise control the CNC, and do not issue OPC UA writes or method calls.

**Safety:** The cards are informational, not safety-rated. A connected indication confirms communication only; it does not confirm safe machine conditions. Values may be delayed by polling, network latency, or a controller failure. Never rely on the dashboard for personnel protection, interlock verification, or emergency stopping. Use the CNC's local controls, safety systems, and approved operating procedures. Connection, alarm, and unavailable-data warnings remain visible.

The installed integration version is available in its manifest and release package; the resource URL query parameter (`?v=0.4.5`) is used for browser cache invalidation, not machine firmware identification.
