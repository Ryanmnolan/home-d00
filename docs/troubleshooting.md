# Troubleshooting

| Problem | Try |
|---|---|
| "Can't reach the machine" | Check the IP, that port 4840 is reachable from Home Assistant, and that the OPC UA server is on |
| "Username or password rejected" | Use the OPC UA login set on the machine |
| Fewer than 7 tags answering | Run **Configure → Test the tags now**; check the node IDs under **Node IDs** |
| Sensor stays unavailable | Make sure its tag is on in **Tags on / off** |
| Paused nodes is above 0 | Its attributes list the node and the error |

**Device → ⋮ → Download diagnostics** gives each tag's raw text, its parsed values and its poll status in one file. It can contain program, tool and production data, so review it before sharing.

## Alarm descriptions

To show a message, cause and solution for each alarm, put a file named `brother_alarm_codes.json` in your Home Assistant config folder. The file name can be changed in **Machine settings**. Format:

```json
[
  {
    "category": "NC",
    "start": 2004,
    "end": 2004,
    "message": "Example alarm description",
    "cause": "Example cause",
    "solution": "Consult the controller alarm documentation."
  }
]
```

`category` is the two-letter alarm group (`EX`, `EC`, `SV`, `NC`, `IO`, `SP`, `SM`, `SL`, `CM`, `PN`, `FN`, `OM`). `start` and `end` give the alarm number range the entry covers.

The JSON above illustrates the file format; use verified alarm descriptions for your control.
