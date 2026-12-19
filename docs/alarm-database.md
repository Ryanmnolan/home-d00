# Alarm descriptions

The control only sends alarm codes, something like `NC2004`. The message, cause and fix live in the Brother alarm manual, and that text isn't mine to redistribute, so it doesn't ship with Home-D00. Instead, Home-D00 looks for a local file you build from your own copy of the manual. With the file in place, the alarm card and the Active alarms sensor show the description next to each code. Without it you still get every code, just no text.

## Add the file

1. Put `brother_alarm_codes.json` in your Home Assistant config folder, the same folder as `configuration.yaml`. To use a different name, change it under **Configure → Machine settings**.
2. Reload Home-D00, or restart Home Assistant. The file is read once at startup. It doesn't add any OPC UA traffic.
3. Add a card with `layout: alarms`.

Current alarms need only the ALARM tag, which is on by default. For the history list, turn on LOG (records 1–100) and LOGBK (older records) under **Tags on / off**.

## Build the file from the manual

`tools/import_alarm_manual.py` converts the alarm table in the CNC-D00 *Data bank & Alarm* manual into the JSON file. Run it on a PC, not on Home Assistant:

```
python -m pip install pymupdf
python tools/import_alarm_manual.py "your-alarm-manual.pdf" C:\somewhere\brother_alarm_codes.json
```

The converter was written against manual revision 69A789001(20), section 2.13. That revision gives 3,224 rows covering 4,470 codes in 12 categories. If your revision is laid out differently, the script stops instead of guessing. Check its issues report afterwards. A few entries are blank in the manual itself, and some depend on the model or on options.

Keep the PDF and the generated file out of GitHub and out of anything you publish.

## File format

A JSON list. Each entry covers one code or a range:

```json
[
  {
    "category": "NC",
    "start": 2004,
    "end": 2004,
    "message": "Short description from your manual",
    "cause": "Cause from your manual",
    "solution": "Fix from your manual"
  }
]
```

- `category` is the two-letter group: `EX`, `EC`, `SV`, `NC`, `IO`, `SP`, `SM`, `SL`, `CM`, `PN`, `FN` or `OM`.
- `start` and `end` are the code range, both ends included. A single code has the same start and end.
- Optional fields: `stop_level`, `reset_level`, `page`, `page_end` and `source`.

If a code matches an exact entry and a range, the exact entry wins. A code that isn't in the file still shows, with no description.

## What to expect

- **Operator messages** (category OM) count as active alarms, the same way the control lists them. The sensor attributes split them out so you can treat them differently in automations.
- **History** is whatever the control has in its log when Home-D00 reads it, up to 100 entries per tag. An alarm that comes and goes between two reads of LOG can be missed. History doesn't tell you whether an alarm is still active. For that, look at the current alarms.
- **Servo detail codes** from section 2.14 of the manual are a separate list and aren't decoded.
- **Loader alarms** are kept as raw slots, not decoded.

An alarm code tells you where to start looking, not what to replace. Go to the machine's manual and the approved procedure before working on the machine.
