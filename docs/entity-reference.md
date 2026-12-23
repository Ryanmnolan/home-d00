# Entity reference

Every sensor Home-D00 can create, with the tag it comes from. A sensor only works if its tags are turned on under **Configure → Tags on / off**. "Enabled by default" means the sensor is on as soon as its tag is. Sensors marked No are there but switched off. Turn them on under **Sensors on / off**.

The key in the first column is the `brother_key` attribute. It doesn't change when you rename the entity, so use it in your own cards and automations (see [Build your own cards](build-your-own-cards.md)). Units are the ones Home-D00 assigns to the control's numbers. They haven't all been checked against a real machine yet, so confirm the ones you rely on.

| Stable key | Display name | Domain | Sources | Unit | Enabled by default | Extra data attributes |
|---|---|---|---|---|---|---|
| `op_mode` | Operation mode | sensor | panel | — | Yes | Yes |
| `block_skip` | Block skip | binary_sensor | panel | — | Yes | No |
| `opt_stop` | Optional stop | binary_sensor | panel | — | Yes | No |
| `single_block` | Single block | binary_sensor | panel | — | Yes | No |
| `dry_run` | Dry run | binary_sensor | panel | — | Yes | No |
| `machine_lock` | Machine lock | binary_sensor | panel | — | Yes | No |
| `coolant` | Coolant flood pump | binary_sensor | panel | — | Yes | No |
| `chip_shower` | Washdown pump | binary_sensor | panel | — | Yes | No |
| `door_open` | Door | binary_sensor | panel | — | Yes | Yes |
| `door_outer` | Outer door | binary_sensor | panel | — | No | No |
| `door_inner` | Inner door | binary_sensor | panel | — | No | No |
| `door_side` | Side door | binary_sensor | panel | — | No | No |
| `rapid_override` | Rapid override | sensor | panel | — (Speed 1–4, 100%, 0%, Prohibited) | Yes | Yes |
| `feed_override` | Feed override | sensor | panel | % (unknown when prohibited) | Yes | Yes |
| `spindle_override` | Spindle override | sensor | panel | % (unknown when prohibited) | Yes | Yes |
| `estop` | Emergency stop | binary_sensor | panel | — | Yes | No |
| `data_protection` | Data protection | sensor | panel | — | No | No |
| `interlock_right` | Door interlock right | binary_sensor | panel | — | No | No |
| `interlock_left` | Door interlock left | binary_sensor | panel | — | No | No |
| `program` | Program | sensor | mem | — | Yes | Yes |
| `running` | Program running | binary_sensor | mem | — | Yes | No |
| `operation_status` | Operation status | sensor | mem | reset / operation / temporary_stop / block_stop | Yes | Yes |
| `feed_rate` | Feed rate | sensor | pdsp | mm/min | Yes | No |
| `spindle_speed` | Spindle speed | sensor | pdsp | rpm | Yes | No |
| `spindle_tool` | Spindle tool | sensor | pdsp | — | Yes | No |
| `next_tool` | Next tool | sensor | pdsp | — | Yes | No |
| `spindle_pot` | Spindle pot | sensor | pdsp | — | No | No |
| `inner_pallet` | Inner pallet | sensor | pdsp | — | No | No |
| `part_count_1` | Part counter 1 | sensor | wkcntr | — | Yes | Yes |
| `part_target_1` | Part target 1 | sensor | wkcntr | — | Yes | No |
| `part_count_2` | Part counter 2 | sensor | wkcntr | — | Yes | Yes |
| `part_target_2` | Part target 2 | sensor | wkcntr | — | Yes | No |
| `part_count_3` | Part counter 3 | sensor | wkcntr | — | Yes | Yes |
| `part_target_3` | Part target 3 | sensor | wkcntr | — | Yes | No |
| `part_count_4` | Part counter 4 | sensor | wkcntr | — | Yes | Yes |
| `part_target_4` | Part target 4 | sensor | wkcntr | — | Yes | No |
| `alarm_active` | Alarm | binary_sensor | alarm | — | Yes | No |
| `alarms` | Active alarms | sensor | alarm | — | Yes | Yes |
| `tool_spindle_name` | Spindle tool name | sensor | pdsp, atctld, toln | — | Yes | Yes |
| `tool_list` | Tool list | sensor | toln | — | Yes | Yes |
| `spindle_tool_life` | Spindle tool life | sensor | pdsp, atctld, toln | — | No | No |
| `position_list` | Axis positions | sensor | pdsp | — | Yes | Yes |
| `modal_codes` | Modal codes | sensor | pdsp | — | Yes | Yes |
| `axis_machine_x` | Machine X | sensor | pdsp | — | No | No |
| `axis_machine_y` | Machine Y | sensor | pdsp | — | No | No |
| `axis_machine_z` | Machine Z | sensor | pdsp | — | No | No |
| `axis_machine_4` | Machine 4 | sensor | pdsp | — | No | No |
| `axis_machine_5` | Machine 5 | sensor | pdsp | — | No | No |
| `axis_machine_6` | Machine 6 | sensor | pdsp | — | No | No |
| `axis_machine_7` | Machine 7 | sensor | pdsp | — | No | No |
| `axis_machine_8` | Machine 8 | sensor | pdsp | — | No | No |
| `axis_machine_p1` | Machine P1 | sensor | pdsp | — | No | No |
| `axis_machine_p2` | Machine P2 | sensor | pdsp | — | No | No |
| `axis_machine_p3` | Machine P3 | sensor | pdsp | — | No | No |
| `axis_machine_p4` | Machine P4 | sensor | pdsp | — | No | No |
| `axis_absolute_x` | Absolute X | sensor | pdsp | — | No | No |
| `axis_absolute_y` | Absolute Y | sensor | pdsp | — | No | No |
| `axis_absolute_z` | Absolute Z | sensor | pdsp | — | No | No |
| `axis_absolute_4` | Absolute 4 | sensor | pdsp | — | No | No |
| `axis_absolute_5` | Absolute 5 | sensor | pdsp | — | No | No |
| `axis_absolute_6` | Absolute 6 | sensor | pdsp | — | No | No |
| `axis_absolute_7` | Absolute 7 | sensor | pdsp | — | No | No |
| `axis_absolute_8` | Absolute 8 | sensor | pdsp | — | No | No |
| `axis_absolute_p1` | Absolute P1 | sensor | pdsp | — | No | No |
| `axis_absolute_p2` | Absolute P2 | sensor | pdsp | — | No | No |
| `axis_absolute_p3` | Absolute P3 | sensor | pdsp | — | No | No |
| `axis_absolute_p4` | Absolute P4 | sensor | pdsp | — | No | No |
| `axis_relative_x` | Relative X | sensor | pdsp | — | No | No |
| `axis_relative_y` | Relative Y | sensor | pdsp | — | No | No |
| `axis_relative_z` | Relative Z | sensor | pdsp | — | No | No |
| `axis_relative_4` | Relative 4 | sensor | pdsp | — | No | No |
| `axis_relative_5` | Relative 5 | sensor | pdsp | — | No | No |
| `axis_relative_6` | Relative 6 | sensor | pdsp | — | No | No |
| `axis_relative_7` | Relative 7 | sensor | pdsp | — | No | No |
| `axis_relative_8` | Relative 8 | sensor | pdsp | — | No | No |
| `axis_relative_p1` | Relative P1 | sensor | pdsp | — | No | No |
| `axis_relative_p2` | Relative P2 | sensor | pdsp | — | No | No |
| `axis_relative_p3` | Relative P3 | sensor | pdsp | — | No | No |
| `axis_relative_p4` | Relative P4 | sensor | pdsp | — | No | No |
| `axis_remaining_x` | Remaining X | sensor | pdsp | — | No | No |
| `axis_remaining_y` | Remaining Y | sensor | pdsp | — | No | No |
| `axis_remaining_z` | Remaining Z | sensor | pdsp | — | No | No |
| `axis_remaining_4` | Remaining 4 | sensor | pdsp | — | No | No |
| `axis_remaining_5` | Remaining 5 | sensor | pdsp | — | No | No |
| `axis_remaining_6` | Remaining 6 | sensor | pdsp | — | No | No |
| `axis_remaining_7` | Remaining 7 | sensor | pdsp | — | No | No |
| `axis_remaining_8` | Remaining 8 | sensor | pdsp | — | No | No |
| `axis_remaining_p1` | Remaining P1 | sensor | pdsp | — | No | No |
| `axis_remaining_p2` | Remaining P2 | sensor | pdsp | — | No | No |
| `axis_remaining_p3` | Remaining P3 | sensor | pdsp | — | No | No |
| `axis_remaining_p4` | Remaining P4 | sensor | pdsp | — | No | No |
| `conversation_count_1` | Conversation counter 1 | sensor | wkcntr | — | No | Yes |
| `conversation_target_1` | Conversation target 1 | sensor | wkcntr | — | No | No |
| `conversation_count_2` | Conversation counter 2 | sensor | wkcntr | — | No | Yes |
| `conversation_target_2` | Conversation target 2 | sensor | wkcntr | — | No | No |
| `conversation_count_3` | Conversation counter 3 | sensor | wkcntr | — | No | Yes |
| `conversation_target_3` | Conversation target 3 | sensor | wkcntr | — | No | No |
| `conversation_count_4` | Conversation counter 4 | sensor | wkcntr | — | No | Yes |
| `conversation_target_4` | Conversation target 4 | sensor | wkcntr | — | No | No |
| `cycle_1` | Cycle time 1 | sensor | prdd2 | s | Yes | No |
| `cutting_1` | Cutting time 1 | sensor | prdd2 | s | Yes | No |
| `other_1` | Other time 1 | sensor | prdd2 | s | Yes | No |
| `cycle_2` | Cycle time 2 | sensor | prdd2 | s | Yes | No |
| `cutting_2` | Cutting time 2 | sensor | prdd2 | s | Yes | No |
| `other_2` | Other time 2 | sensor | prdd2 | s | Yes | No |
| `cycle_history` | Cycle history | sensor | prdd2 | — | Yes | Yes |
| `executing_program` | Executing program | sensor | running_program | — | Yes | No |
| `main_program` | Main program | sensor | running_program | — | Yes | No |
| `block` | Executing block | sensor | running_program | — | Yes | No |
| `status_history` | Machine status history | sensor | prdd3 | — | Yes | Yes |
| `machine_monitor` | Machine monitor | sensor | montr | — | Yes | Yes |
| `operation_time` | Operation time | sensor | operation_time | s | Yes | No |
| `controller_version` | Controller version | sensor | ver | — | Yes | Yes |
| `measurement_results` | Measurement results | sensor | msrrsd | — | Yes | Yes |
| `maintenance_notices` | Maintenance notices | sensor | maintc | — | Yes | Yes |
| `energy_log` | Power consumption records | sensor | eplog | — | Yes | Yes |
| `alarm_history` | Alarm history | sensor | log | — | Yes | Yes |
| `older_alarm_history` | Older alarm history | sensor | logbk | — | Yes | Yes |
| `work_offsets` | Work offsets | sensor | posn | — | Yes | Yes |
| `macro_variables` | Macro variables | sensor | mcrs | — | Yes | Yes |
| `diag_connection` | OPC UA connection | binary_sensor | Diagnostics | — | Yes | Yes |
| `diag_read_time` | OPC UA read time | sensor | Diagnostics | ms | Yes | Yes |
| `diag_paused` | Paused nodes | sensor | Diagnostics | — | Yes | Yes |
| `last_write` | Last write command | sensor | Writing on only | — | Yes | Yes |

`last_write` only exists while writing is on for that machine, and has no `brother_key` attribute. Its state is the last result and command, like `VERIFIED: write_macro`. Attributes: `last` (the full result), `locked_out` and `config_entry_id`.

### Alarm attributes

The `alarms` sensor's state is the number of active alarm slots, operator messages included, the same way the control counts them. Its attributes split that into `alarm_count` and `operator_message_count`. Each alarm has its raw slot, code, category and auxiliary data, plus `description_known`. If you've added an [alarm descriptions file](alarm-database.md), each matched alarm also gets its message, stop and reset levels and manual page. `loading_alarms` holds loader slots as raw text. History rows carry the message but not the full cause and fix, to keep the attributes small.
