# Contributing

This independent integration is in private development. Obtain authorization before sharing any third-party material. Do not submit proprietary employer code, manuals, credentials, real machine dumps or unredacted diagnostics.

Create a branch for each change and use a pull request. Describe the behavior, affected controller models and tests. Keep changes focused and update documentation. Do not introduce machine writes or calls in this read-only project stage.

From the repository root, use Python 3.14 and Node.js 22:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-test.txt
python tests/test_v040.py
node tests/test_dashboard.cjs
python tests/test_engine.py
```

The last command uses local simulated OPC UA servers; run it only on a development system with ports 48400 and 48401 free. The existing `tests/test_ha.py` suite additionally requires a compatible Home Assistant and pytest-homeassistant-custom-component environment; it is not yet in CI. Report exact versions and results if you run it.

Use synthetic fixtures and preserve the one-request-at-a-time poller, machine isolation and unavailable-state behavior. Never use a production machine to test remote writes.
