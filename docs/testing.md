# Physical CNC validation

Use an authorized machine and follow the site's safety and change-management procedures. Do not use the integration to determine whether it is safe to approach or operate the machine. No machine writes or method calls are part of this test.

Record integration version, Home Assistant version, machine model, firmware, enabled tags and configured polling intervals. Keep identifiers and production data private.

1. Establish normal controller behavior and communication baseline without the integration.
2. Connect read-only while the machine is idle; verify the seven base tags against the CNC display.
3. Verify counters 1–4, tool names/offset units, axis units and alarm indications. Do not change safety states to generate test data.
4. With site approval, observe normal machining and tool changes without interfering with operations. Compare live readings and request latency; check controller responsiveness.
5. Enable optional tags one at a time, verify values and observe communication load.
6. Test network recovery during an approved idle test period, not during an active machining operation. Verify stale values are hidden and reconnect succeeds.
7. Run extended read-only monitoring. Record errors, latency, paused tags and any controller performance issues. Stop if unexpected behavior occurs.
8. Review diagnostics for secrets and proprietary data before sharing. Record pass/fail/not tested for each item and machine model.

Simulation results are not physical machine validation.
