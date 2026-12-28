# Contributing

Thanks for helping out. Bug reports, fixes, new sensors, docs and dashboards are all welcome.

## What you can share

- **Machine dumps and backups are fine**, as long as nothing in them is ITAR-controlled. Take out part programs, drawings or anything else that belongs to a customer before you post.
- **Don't post** Brother's manuals, passwords, API keys or anything you don't have the right to share.
- **Screenshots, logs and node lists** help a lot when reporting a bug. Blank out IP addresses if you'd rather not share them.

## Vibe coding is fine

Use whatever tools you like to write code. Just understand what your change does before you open a pull request, and be ready to answer questions about it. If it touches writing to the machine, test it on a real machine first and say how you tested it.

## Making a change

1. Fork the repo and make a branch for your change.
2. Keep each pull request to one thing.
3. In the description, say what changed, which machine and control version you tried it on, and what you tested.
4. Update the docs if the change shows up for users.

## Running the tests

From the repository root, with Python 3.14 and Node.js 22:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-test.txt
python tests/test_v040.py
python tests/test_alarms.py
python tests/test_write_core.py
node tests/test_dashboard.cjs
python tests/test_engine.py
```

`test_engine.py` starts simulated machines on ports 48400 and 48401, so those need to be free.

The Home Assistant tests (`tests/test_ha.py` and `tests/test_writes_ha.py`) need `pytest-homeassistant-custom-component`. GitHub runs them on every push, so you don't have to run them yourself.

## Writing to the machine

Writing is off until someone turns it on for a machine, and it should stay that way. If you work on write commands:

- Keep the checks: the machine state check, the expected value, and the read-back.
- Test on a machine you're allowed to experiment on, with no part or fixture you'd mind losing. Don't test on a machine that's running production.

## Show off your dashboards

Made a cool dashboard with Home-D00? I'd love to see it. Open an issue with a screenshot and your card YAML, or add it to the `dashboards` folder in a pull request. Good ones may end up in the README.
