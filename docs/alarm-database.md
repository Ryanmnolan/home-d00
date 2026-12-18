# Home-D00 local alarm database

## Install
Copy your authorized `brother_alarm_codes.json` into the Home Assistant configuration directory (the same directory as `configuration.yaml`). On the development Pi this is `/opt/homeassistant/config/`. Reload the Home-D00 integration or restart Home Assistant. The file is loaded at integration setup; no additional OPC UA calls are made. The catalog file path can be overridden in Machine settings.

Add a Home-D00 card with `layout: alarms` and the machine's OPC UA connection entity. Enable LOG and/or LOGBK in Configure → Tags on / off and their corresponding sensors for controller history. Current alarms work with ALARM alone. Controller history is bounded to 100 parsed entries per tag and is not a guaranteed event log; a brief alarm between polls can be missed. Timestamps are controller values. No cleared/active state is inferred from history.

## Catalog schema
A JSON array of objects with `category` (two-letter prefix), `start` and `end` (inclusive numeric codes), `message`, `cause`, `solution`. Optional fields: integer `stop_level`, `reset_level`, `page`, `page_end` (one-based PDF pages), and `source` (manual revision). Exact matches take precedence over broader ranges. Empty descriptions are not fabricated. Unknown codes and malformed slots remain visible. The active sensor state remains the count of reported main slots, including OM; the new attributes break out operator messages. Loader L01 data is retained separately as raw slots, not interpreted.

## Source and local conversion
The supplied manual revision 69A789001(20), chapter 2 section 2.13 (PDF pages 310–898), lists 12 categories. The extraction produces 3,224 rows and 4,470 distinct codes (inclusive ranges). Four entries have blank messages in the source. Some entries are model-dependent, user-defined or auxiliary-dependent. The source table has long entries spanning pages; automated extraction is not a complete human audit. Section 2.14 servo supplementary numbers are a separate namespace and are not automatically decoded. Do not use an alarm code alone to infer the correct repair procedure.

If you are authorized to use a copy of this exact manual, you can generate a local catalog on a desktop using `python -m pip install pymupdf` then `python tools/import_alarm_manual.py "your-manual.pdf" /path/outside/repo/brother_alarm_codes.json`. Review the generated issues report and compare records with the relevant machine manual. The converter is revision-specific, and fails on unexpected row counts/structure. No PDF library is required in Home Assistant.

## Distribution and safety
Manufacturer descriptions and recovery text are not part of the open-source package. Keep your source PDF and generated catalog out of GitHub and public release assets unless you have permission to redistribute them. Machine-specific operator messages can differ from the catalog; maintain an authorized local definition where appropriate. Manual text is a reference for qualified personnel; consult the exact machine model and approved procedures before acting. Home-D00 is not a safety-rated system and cannot reset alarms or issue machine commands.
