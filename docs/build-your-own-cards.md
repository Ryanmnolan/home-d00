# Build your own Brother CNC cards

## 1. Data model and stable discovery

Every configured machine is represented by a Home Assistant device. Each enabled sensor is an HA entity and its entity ID is user-editable. Do not derive entity IDs from a machine name, assume a shared prefix, or assume a fixed machine model.

In v0.4.2 each integration entity exposes `brother_machine_id` (opaque config-entry ID) and `brother_key` (stable role within that machine). The connection binary sensor has `brother_key: diag_connection`, `machine_name`, `read_only`, and diagnostic attributes. These metadata fields contain no OPC UA passwords. They do not grant access to a machine.

Use one connection entity ID as the anchor. Resolve its machine ID and find the entity whose machine ID and key both match. If zero or multiple entities match, treat the value as unavailable. A disabled entity might not be present in the HA state machine at all. An unavailable entity may not expose its usual attributes. Do not rely on a previous cached value when connection is not confirmed.

The [entity reference](entity-reference.md) lists every preset sensor key, tag, domain and unit. [entity-catalog.json](entity-catalog.json) provides the same information in a machine-readable form. Optional tags and individually disabled sensors must be enabled by the user; cards never change the poll configuration.

## 2. First card using native YAML

No custom resource is required for this example. Add a Manual card, paste this YAML, and change the first entity ID to your machine's spindle speed entity:

```yaml
type: gauge
entity: sensor.brother_cnc_spindle_speed
name: Spindle speed
min: 0
max: 16000
needle: true
```

The maximum is just a visual scale. Find exact entity IDs in Developer tools → States. Native gauge cards require an individual entity ID and do not automatically resolve other sensors. A native entities card can show a collection of IDs but must be configured with each. Use the next pattern for reusable cards with one anchor.

## 3. Single-anchor Markdown template

In Developer tools → Template, prototype your Jinja logic. `device_id()` resolves a connection entity to its device and `device_entities()` returns that device's registered entities. Match stable keys in their state attributes, not entity name suffixes. The following card works without the bundled JS module:

```yaml
type: markdown
content: |
  {% set machine = 'binary_sensor.brother_cnc_opc_ua_connection' %}
  {% set dev = device_id(machine) %}
  {% set members = device_entities(dev) if dev else [] %}
  {% set mid = state_attr(machine, 'brother_machine_id') %}
  {% macro read(key) -%}
    {%- set ns = namespace(ids=[]) -%}
    {%- for e in members if mid and state_attr(e, 'brother_machine_id') == mid and state_attr(e, 'brother_key') == key -%}
      {%- set ns.ids = ns.ids + [e] -%}
    {%- endfor -%}
    {%- if ns.ids | length == 1 and states(ns.ids[0]) not in ['unknown','unavailable'] -%}
      {{- states(ns.ids[0]) | e | replace('|', '&#124;') | replace('\n',' ') -}}
    {%- else -%}—{%- endif -%}
  {%- endmacro %}
  {% if not mid or state_attr(machine,'brother_key') != 'diag_connection' %}
  Select a valid Brother connection entity.
  {% elif not is_state(machine,'on') %}
  Connection not confirmed. Live values hidden.
  {% else %}
  ## {{ state_attr(machine, 'machine_name') | e }}

  | Metric | Value |
  |---|---:|
  | Spindle (rpm) | {{ read('spindle_speed') }} |
  | Feed (mm/min) | {{ read('feed_rate') }} |
  | Program | {{ read('program') }} |
  | Counter 1 | {{ read('part_count_1') }} / {{ read('part_target_1') }} |

  {% endif %}
```

Extend the table with `read('feed_override')`, `read('op_mode')`, `read('part_count_2')`, etc. The macro returns a display string; do not use it for numerical calculations. For numerical calculations, resolve the actual state, verify `is_number(value)`, and then convert. A target of zero or an unavailable target has no defined completion percentage. Keep missing values distinct from legitimate zero readings. Binary sensors are `on`, `off`, `unknown`, or `unavailable`; for example `running` on means the reported program running bit, not a safety clearance.

## 4. Structured data attributes

Inspect the live attributes in Developer tools → States. These are the important structured sensors:

| Key | State | Attributes |
|---|---|---|
| `tool_list` | Tool record count | `tools` array of records; `groups`, `limits` when parsed |
| `position_list` | Number of machine axes | `machine`, `absolute`, `relative`, `remaining` maps keyed by axis; `language` |
| `modal_codes` | Availability text | `g_codes`, `m_codes` |
| `alarms` | Active alarm count | `alarms`, `first_code`, `first_message` |
| `part_count_1` through `_4` | Current NC count | `count`, `current`, `target`, `signal` and other parsed fields if present |
| `conversation_count_1` through `_4` | Conversation count | Same structure; optional sensors |
| `diag_read_time` | Last read latency in ms | `tags`, `read_requests`, `values_read`, `last_batch_size`, `skipped_ticks`, `reconnects`, `last_error` |
| `diag_paused` | Paused node count | `paused` map |

TOLN records use keys `tool`, `name`, `length`, `length_wear`, `cutter_comp`, `cutter_wear`, `life_type`, `life_unit`, `initial_life`, `life_warning`, `tool_life`, `peripheral_speed`, `rotation_feed`, `s_command`, `f_command`, `maximum_speed`, `tool_wash_code`, `cts_code`, `tool_type_number`, `x_offset`, `x_wear`, `y_offset`, `y_wear`, `virtual_teeth_direction`, `maximum_angular_acceleration`. Missing fields are null. The numeric meaning and scaling must be checked against the actual controller; do not label tool life as percent or assume rotary axes use linear units.

Example tool template (replace the first line with the actual Tool list entity ID):

```jinja2
{% set e = 'sensor.brother_cnc_tool_list' %}
{% if states(e) not in ['unknown','unavailable'] %}
  {% set tools = state_attr(e,'tools') %}
  {% if tools is not none %}
    {% for t in tools %}
      {{ t.tool }} — {{ t.name | e }} ({{ t.tool_life }})
    {% endfor %}
  {% endif %}
{% endif %}
```

This direct-ID example deliberately uses one tool-list entity; for a whole-machine card use the stable anchor lookup above. Escape controller-provided names when rendering HTML/Markdown. Large list attributes are excluded from recorder history by the integration where configured. Use separate numeric sensors for HA history graphs rather than expecting historic tool tables.

## 5. Your own JavaScript custom card

Use a unique custom-element tag, not `brother-cnc-card`, to avoid conflicts. Create `config/www/my-brother-card.js`. Add the `/local/my-brother-card.js` JavaScript module resource and refresh. Paste the code below into the file. This simple card renders text via `textContent`, avoiding HTML injection. It automatically refreshes when HA supplies a new `hass` object.

```javascript
class MyBrotherCard extends HTMLElement {
  setConfig(config) {
    this.config = config;
    this.render();
  }
  set hass(hass) {
    this._hass = hass;
    this.render();
  }
  render() {
    if (!this.config || !this._hass) return;
    const states = this._hass.states;
    const anchor = states[this.config.entity];
    const mid = anchor?.attributes?.brother_machine_id;
    const ok = mid && anchor.attributes.brother_key === 'diag_connection'
      && anchor.state === 'on';
    const find = key => {
      if (!ok) return null;
      const matches = Object.values(states).filter(e =>
        e.attributes?.brother_machine_id === mid && e.attributes?.brother_key === key);
      return matches.length === 1 ? matches[0] : null;
    };
    const speed = find('spindle_speed');
    const card = document.createElement('ha-card');
    const body = document.createElement('div');
    body.style.padding = '16px';
    body.textContent = !ok ? 'Connection not confirmed' :
      !speed || ['unknown','unavailable'].includes(speed.state) ? 'Spindle speed unavailable' :
      `Spindle: ${speed.state} ${speed.attributes.unit_of_measurement ?? ''}`;
    card.append(body);
    this.replaceChildren(card);
  }
  getCardSize() { return 1; }
  static getConfigForm() {
    return {schema:[{name:'entity',required:true,selector:{entity:{domain:'binary_sensor'}}}]};
  }
}
if (!customElements.get('my-brother-card')) {
  customElements.define('my-brother-card', MyBrotherCard);
}
```

Add as a manual card:

```yaml
type: custom:my-brother-card
entity: binary_sensor.brother_cnc_opc_ua_connection
```

To put it in the card picker, register metadata in `window.customCards` and optionally implement `getStubConfig(hass)` to return a sensible initial entity. See the bundled frontend source for a more complete example. Use HA theme CSS variables (`--primary-text-color`, `--card-background-color`, `--primary-color`) instead of fixed dark colors. Use flexible grids and horizontal scrolling for wide tables. Use `textContent` or escape all controller/user-derived text. Never evaluate tool names or data as code. No card should call CNC services or access OPC UA directly.

## 6. Developing and validating changes

- Test with the included loopback simulator before connecting to physical equipment. Enable optional tags only as needed.
- Create a second simulated/configured machine and confirm that cards do not mix machine data. Use a distinct simulator endpoint for the second machine.
- Rename a spindle sensor, verify discovery is still correct, then rename the anchor and update the card's `entity` once.
- Disable optional sensors, stop the simulator, and verify unknown data and disconnection. Do not show missing alarms as zero or missing E-stop as inactive.
- Test mobile, tablet, narrow columns, light/dark themes, long tool names, zero target, unusually large values, quoted names and no tool data.
- Verify native templates in Developer tools; verify JS syntax with `node --check` and frontend behavior in the actual dashboard. Test before publication.
- For new data groups, modify sensor definitions and parsers in the integration, update the entity catalog and documentation, and add simulator fixtures and tests. A frontend card is not a new OPC UA client.

## 7. Upstream references

- [Home Assistant custom cards](https://contributors.home-assistant.io/frontend/custom-ui/card/)
- [Visual editor and picker](https://contributors.home-assistant.io/frontend/custom-ui/card-editor/)
- [Resource registration](https://contributors.home-assistant.io/frontend/custom-ui/resources/)
- [Markdown card](https://www.home-assistant.io/dashboards/markdown/)
- [Templating](https://www.home-assistant.io/docs/configuration/templating/)

The integration and these examples are independent community tooling. Monitoring status cannot substitute for the CNC's physical interlocks, local controls or authorized safety procedures.

## Styling and labels in the bundled card (v0.4.3)

If the built-in layouts meet your needs, you do not need to write JavaScript. The [dashboard guide](dashboard-guide.md#appearance-editor-v043) documents per-card RGB colors, theme presets, typography, labels and section headings. The `labels` map is intended for additional row/table labels; it uses exact default display strings as keys. Common `label_*` and `heading_*` fields take precedence. The bundled card defines scoped `--bc-*` CSS properties on its host. For your own card, define your own CSS properties and validate all values before interpolating them into styles; escape user labels or use `textContent`. Never use arbitrary HTML/CSS configuration to render untrusted values. Preserve explicit disconnected, alarm and unknown states independently of styling.

## Clean presentation and safety documentation (v0.4.5)

The bundled layouts omit the fixed read-only header and version/disclaimer footer. Custom card authors may use a machine name and optional subtitle, while documenting that monitoring is read-only and not safety-rated in their accompanying documentation. Cosmetic settings never grant write access. Keep actual alarms, connection failures and unknown/unavailable states visible; do not interpret a reported door or emergency stop state as safety clearance. No custom card should replace native CNC interlocks or controls. See the [dashboard user guide](dashboard-guide.md#display-limitations-and-release-information-v044).

## Alarm monitor (v0.4.5)

Use `layout: alarms`, or add `alarms` to `sections`. The `alarms` sensor key publishes `alarms`, `alarm_count`, `operator_message_count` and `loading_alarms` attributes. The state retains the total number of main slots. History entity keys `alarm_history` and `older_alarm_history` publish `entries` with controller timestamps and catalog-enriched messages. Do not infer that historical alarms are cleared or currently active. All values are monitoring only. See [alarm database guide](alarm-database.md).
