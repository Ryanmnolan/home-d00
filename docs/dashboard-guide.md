# Dashboard guide

Home-D00 comes with one dashboard card that has seven layouts. The card only reads what's already in Home Assistant. Adding more cards doesn't open more connections to the machine or speed up polling, so put as many on as many screens as you like.

Each card needs one thing: the machine's **OPC UA connection** entity. The card finds the rest of that machine's sensors on its own, so renaming a sensor won't break it.

## Register the card (once)

The integration serves the card file itself. You just have to tell the dashboards about it.

1. If you don't see **Resources**, turn on **Advanced mode** in your user profile.
2. Go to **Settings → Dashboards → ⋮ → Resources → Add resource**.
3. URL: `/brother_cnc_static/brother-cnc-card.js?v=0.4.45`. Type: **JavaScript module**.
4. Refresh the browser.

If you're upgrading, edit the existing resource and change the number after `?v=` instead of adding a second one. The number is only there so browsers pick up the new file.

If you manage dashboards in YAML, add it to your `resources` list:

```yaml
resources:
  - url: /brother_cnc_static/brother-cnc-card.js?v=0.4.45
    type: module
```

If you can't use that URL, copy `custom_components/brother_cnc/frontend/brother-cnc-card.js` into your config `www` folder and register `/local/brother-cnc-card.js?v=0.4.45` instead. Use one URL or the other, not both. If you ever uninstall Home-D00, delete the resource too.

## Add a card

Edit a dashboard, **Add card**, search **Home-D00**, pick the machine's OPC UA connection entity and a layout, and save.

Or paste YAML into a manual card. Find your connection entity under **Settings → Devices & services → Home-D00 →** the machine **→ OPC UA connection**.

```yaml
type: custom:brother-cnc-card
entity: binary_sensor.mill_1_opc_ua_connection
layout: operator
```

For a second machine, duplicate the card and change `entity`. That's the only line that changes.

## Layouts

| Layout | Shows | Needs |
|---|---|---|
| `operator` | Status, alarms, spindle and feed, counters, tooling, overrides, panel keys | Base tags |
| `control` | Gauges, status, overrides, panel, tooling, counters | Base tags |
| `production` | Counters, cycle and cutting time, status, tooling | Base tags, plus PRDD2 for times |
| `tools` | The tool table, searchable and sortable | TOLN |
| `position` | Machine, absolute, relative and distance-to-go coordinates, modal codes | PDSP |
| `diagnostics` | Read time, reconnects, batch size, tag status | Diagnostics sensors |
| `alarms` | Current alarms and operator messages, plus searchable history | ALARM, optionally LOG and LOGBK |

The gauges are display scales only. Spindle defaults to 16000 rpm and feed to 10000 mm/min. Set them to suit the machine:

```yaml
spindle_max: 27000
feed_max: 50000
```

## Pick your own sections

`sections` sets which blocks show and in what order. Leave it out to use the layout's default.

```yaml
type: custom:brother-cnc-card
entity: binary_sensor.mill_1_opc_ua_connection
layout: control
name: Mill 1 — Cell 2
sections:
  - status
  - machining
  - overrides
  - counters
  - tooling
```

The section names are `status`, `machining`, `counters`, `tooling`, `tools`, `overrides`, `panel`, `position`, `cycle` and `diagnostics`.

## Look and labels

Everything below is in the card's visual editor too. Each card keeps its own settings.

| Setting | What it does |
|---|---|
| `theme_preset` | `home_assistant` (default), `industrial_dark`, `light` or `custom` |
| `background_color`, `tile_color` | Card and tile backgrounds |
| `text_color`, `secondary_text_color` | Main and secondary text |
| `accent_color` | Gauge arcs and counter bars |
| `connected_color`, `alarm_color` | Connection and alarm text |
| `divider_color` | Dividers and empty gauge track |
| `title_size`, `heading_size`, `label_size`, `value_size`, `body_size` | Font sizes in px |
| `name`, `subtitle` | Card title (defaults to the machine name) and an optional second line |
| `label_*`, `heading_*` | Rename common labels and section headings |
| `labels` | YAML only. Rename any other label by its default text. |

Colors take an RGB list like `[96, 165, 250]` or a quoted hex string like `"#60a5fa"`. A color set on its own overrides the theme.

```yaml
type: custom:brother-cnc-card
entity: binary_sensor.mill_1_opc_ua_connection
layout: control
name: Mill 1
subtitle: Bracket job
theme_preset: industrial_dark
accent_color: [0, 200, 255]
value_size: 30
label_spindle_speed: Spindle RPM
label_counter_1: Brackets
labels:
  Door: Front door
```

Labels change what the card says, not the data. Alarm and connection wording stays factual no matter what theme you pick. On a shop-floor screen, make sure the alarm color still stands out against the background.

## The tool table

The **Tool list** sensor's state is the number of tools. The tools themselves are in its `tools` attribute. The `tools` layout shows them in a table you can search by number or name and sort by any column. **All fields** shows the extra columns.

Tool life is shown as the control stores it. Depending on how the tool is set up, that's minutes, holes, cycles, or not counted. It's not a percentage.

## When the card misbehaves

| Problem | Fix |
|---|---|
| "Custom element doesn't exist" | The resource is missing, has the wrong URL, or isn't set to JavaScript module. Fix it and refresh. |
| Old card after an upgrade | Change the `?v=` number on the resource and refresh. Clear the browser cache if it's stubborn. |
| Can't pick the machine | Pick the **OPC UA connection** entity, not a sensor. Make sure it's enabled. |
| Everything shows disconnected | Look at the connection entity itself. The card hides live values when the machine isn't connected, so you never see stale numbers. |
| No cycle times | Turn on PRDD2 |
| No tool table | Turn on TOLN and give it a minute |
| Some values blank | That tag or sensor is off, or the machine doesn't report it. Check **Developer tools → States**. |

The card shows what the machine reported at the last read. Use the machine's own controls and safety systems for anything to do with operating it.

For your own cards, templates and JavaScript, see [Build your own cards](build-your-own-cards.md).
