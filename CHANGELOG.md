# Changelog

## Unreleased
- Reorganize the README and technical guides.
- Add alarm and program finished examples (phone and email) and a list of automation ideas to the README.
- Add issue templates and compatibility records.
- No changes to the integration code.
- Correct repository metadata and owner.
- Add repository validation, CI workflows and synthetic Node-RED test data.
- Add contributor, security and physical testing documentation.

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
