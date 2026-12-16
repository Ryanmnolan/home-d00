# Security policy

Development pre-release: there is no stable supported production release yet. Report vulnerabilities privately to the repository owner (use GitHub private vulnerability reporting if enabled). Do not post credentials, exploits or sensitive machine data in public issues.

The current integration is read-only. OPC UA security policy None does not provide transport encryption; credentials and machine data must not be exposed to untrusted networks. Use a restricted industrial network, minimum necessary access, and do not expose OPC UA to the internet.

This integration is not a safety-rated system. Machine interlocks, manufacturer procedures and local controls remain authoritative. A dashboard cannot establish that a machine is safe to approach or operate.
