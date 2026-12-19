# Build your own cards

The bundled card covers the common screens. When you want something else, like a cell overview, a counter on a TV or a tool life list, you can build it with the standard Home Assistant cards, a Markdown template, or your own JavaScript. This page shows all three.

## How to find a machine's sensors

Every machine is a device, and every sensor is an entity on it. Entity IDs can be renamed, so don't build cards that guess IDs from the machine name.

Instead, every Home-D00 entity carries two attributes that never change:

- `brother_machine_id`, the same on every entity of one machine
- `brother_key`, which says what the entity is (`spindle_speed`, `part_count_1`, `tool_list` and so on)

The OPC UA connection entity has `brother_key: diag_connection`, plus `machine_name`. Use it as the anchor: read its `brother_machine_id`, then look for the entity with that machine ID and the `brother_key` you want. If you find none, or more than one, treat the value as unavailable. A disabled entity won't be in the state list at all.

The [entity reference](entity-reference.md) lists every key with its tag and unit. [entity-catalog.json](entity-catalog.json) has the same list in a form scripts can read.

## A gauge with the built-in card

No extra resource needed. Add a manual card, paste this, and change the entity to your machine's spindle speed sensor (find it under **Developer tools → States**):

```yaml
type: gauge
entity: sensor.brother_cnc_spindle_speed
name: Spindle speed
min: 0
max: 16000
needle: true
```

`max` is just the scale. The built-in cards need one entity ID each, so they're quick but they don't follow renames. For cards you'll reuse, use the next pattern.

## A Markdown card from one anchor

This one needs only the connection entity. It finds the rest by key. Try the template in **Developer tools → Template** first, then paste it into a Markdown card:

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

Add rows with `read('feed_override')`, `read('op_mode')`, `read('part_count_2')` and so on. The macro returns display text, so don't do math with it. For numbers, get the state, check it with `is_number()` and convert it. Keep "missing" apart from a real zero, and remember a target of 0 has no percent complete. Binary sensors are `on`, `off`, `unknown` or `unavailable`. `running` on means the control says a program is running, nothing more.

## The structured sensors

Some sensors carry tables in their attributes. Look at them live in **Developer tools → States**.

| Key | State | Attributes |
|---|---|---|
| `tool_list` | Number of tools | `tools` list, plus `groups` and `limits` when the control sends them |
| `position_list` | Number of axes | `machine`, `absolute`, `relative`, `remaining`, each by axis, plus `language` |
| `modal_codes` | Availability text | `g_codes`, `m_codes` |
| `alarms` | Active alarm count | `alarms`, `first_code`, `first_message`, `alarm_count`, `operator_message_count`, `loading_alarms` |
| `part_count_1` to `_4` | Current count | `count`, `current`, `target`, `signal` and any other parsed fields |
| `conversation_count_1` to `_4` | Conversation count | Same as the part counters. Off by default. |
| `diag_read_time` | Last read in ms | `tags`, `read_requests`, `values_read`, `last_batch_size`, `skipped_ticks`, `reconnects`, `last_error` |
| `diag_paused` | Paused node count | `paused`, a map of node to error |

Each tool record in `tools` has these keys: `tool`, `name`, `length`, `length_wear`, `cutter_comp`, `cutter_wear`, `life_type`, `life_unit`, `initial_life`, `life_warning`, `tool_life`, `peripheral_speed`, `rotation_feed`, `s_command`, `f_command`, `maximum_speed`, `tool_wash_code`, `cts_code`, `tool_type_number`, `x_offset`, `x_wear`, `y_offset`, `y_wear`, `virtual_teeth_direction` and `maximum_angular_acceleration`. A field the control didn't send is null. Tool life is in whatever unit the tool is set up for, not percent. Rotary axes aren't in mm.

A quick tool list (change the first line to your Tool list entity):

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

Tool names come from the control, so escape them before putting them in HTML or Markdown. The big list attributes aren't recorded in history. If you want a graph, make a template sensor for the one number you care about.

## Your own JavaScript card

Give it its own tag name, not `brother-cnc-card`. Save this as `config/www/my-brother-card.js`, add `/local/my-brother-card.js` as a JavaScript module resource, and refresh.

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

Then use it:

```yaml
type: custom:my-brother-card
entity: binary_sensor.brother_cnc_opc_ua_connection
```

It writes text with `textContent`, so a tool name can't inject HTML. Keep it that way in anything you add. To show it in the card picker, push an entry onto `window.customCards`. The bundled card's source is a fuller example. Use Home Assistant's theme variables (`--primary-text-color`, `--card-background-color`, `--primary-color`) so it works in light and dark themes.

A card is only a view. It should never call services on the machine or open its own OPC UA connection.

## Test it before you rely on it

- Run it against the simulator first.
- Add a second machine and make sure the card never mixes their data.
- Rename a sensor and check the card still finds it. Then rename the anchor and update the one `entity` line.
- Stop the simulator. The card should show disconnected, not zeros. A missing alarm isn't the same as no alarm, and a missing e-stop isn't the same as released.
- Try it on a phone, a tablet and a narrow column, in light and dark, with long tool names, a zero target and no tool data.

If you need data Home-D00 doesn't read yet, that's a change to the integration (parser, sensor, catalog, tests), not to a card.

## Further reading

- [Home Assistant custom cards](https://contributors.home-assistant.io/frontend/custom-ui/card/)
- [Card editor and picker](https://contributors.home-assistant.io/frontend/custom-ui/card-editor/)
- [Registering resources](https://contributors.home-assistant.io/frontend/custom-ui/resources/)
- [Markdown card](https://www.home-assistant.io/dashboards/markdown/)
- [Templating](https://www.home-assistant.io/docs/configuration/templating/)
