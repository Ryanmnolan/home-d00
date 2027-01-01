# Changelog

## Unreleased
- Home-D00 is in the HACS default store. README badge and install steps updated.

## 0.5.3
- `write_macro` writes the type 1 macro bank (`MCRN`) only; the `bank` option is gone. `MCRS` is still read for the macro sensor.

## 0.5.2
- `start_pallet_program` removed until it has been run on a machine with a pallet changer.
- Writing guide names the macro bank that was run (`MCRN`).

## 0.5.1
- Every write except pallet start run on a SPEEDIO W1000 (control 6.001); results in docs/writing.md under What has been run.
- Confirmed on a W1000: tool `radius` is stored as a radius, so the warning against writing it is gone.
- Machine setup guide no longer says Home-D00 only reads.
- Compatibility: the test machine is a SPEEDIO W1000 with control software 6.001.

## 0.5.0
- Writing to the machine, off until turned on per machine under **Configure → Writing to the machine** by typing UNDERSTAND.
- Actions: set mode, panel keys, select program, start program, start pallet program, tool data and name, work offsets, macro variables, part counters, allow-listed PLC addresses, read state, clear lockout.
- Every write checks the machine first, compares the current value with the expected one, reads the result back and is kept in a journal. An unclear result locks out writes until someone checks the machine and clears it.
- Reads pause while a write runs and everything is read again right after.
- No feed hold or stop action: a remote feed hold stays on until it's released remotely.
- Program start sends the selected program's name (the control refused a start without one). Program names 1, 0001 and O0001 count as the same program.
- Part counter writes keep the control's own spacing.
- Settings menu trimmed to tags, poll rates, sensors, writing and connection.
- The connection keeps retrying after any connect error.
- Home-D00 icon and logo ship with the integration (Home Assistant 2026.3 and newer).
- Run on a real CNC-D00: reads, writes and program start.
- Docs: reorganized README and guides, alarm and program-finished automation examples and ideas, writing guide, issue templates, compatibility list, contributor and security notes.

## 0.4.45 — development pre-release
- Polling no longer stops if a parser or entity update raises; the error is counted (`callback_errors`) and logged.
- Reconnects after a lost link are counted.
- Rapid override reports the documented code (Speed 1–4, 100%, 0%, Prohibited) instead of a percentage; feed/spindle override 999 now reads as unknown with a `prohibited` attribute (Operation Manual II 3.6.5.10).
- New `Operation status` sensor from MEM (reset, operation, temporary stop, block stop; Operation Manual II 3.6.5.8). `Program running` is unchanged.
- Diagnostics download now redacts the machine host.
- Home Assistant runtime tests run in CI.
- Home-D00 display branding, approved project artwork.
- Alarm monitor layout, searchable controller history, operator-message breakdown, unknown-code retention and optional local alarm catalog metadata.
- Preserve raw loading system slots without interpreting undocumented category mappings.
- Correct NC2004 simulation description.
- Physical machine and real Home Assistant frontend validation pending.

## 0.4.4 — 2026-12-15 (development pre-release)
- Remove fixed dashboard header and footer wording; retain documentation of monitoring limitations.
- Keep six dashboard layouts and existing customization settings.
- Physical machine validation pending.

## 0.4.3
- Per-card colors, typography, custom labels and headings.

## 0.4.2
- Bundled custom card with six layouts and machine entity discovery.
- Dashboard and developer documentation.

## 0.4.0
- Extended node support, axis positions, expanded tool and counter parsing.

## 0.3.1 / 0.3.0
- Four counters and structured tool list; remove adjacent spindle tool entities and redundant counters.

## 0.2.0
- Initial read-only integration and simulator.
