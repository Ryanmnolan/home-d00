# Connecting to the CNC

Enable the OPC UA server on the CNC-D00 using the controller manual for your software version. Record the machine IP address, port (normally 4840) and OPC UA login if required. Menu locations vary with control software; consult the machine documentation rather than changing unfamiliar parameters.

Home Assistant must be able to reach the machine over TCP. Keep the machine network restricted and do not forward the OPC UA port to the internet. This integration uses security mode None with optional login, not certificate-based encryption.

Add the machine using the [installation guide](installation.md). Start with the default tags. Compare the readings against the control before enabling additional tags. If another OPC UA client is already connected, coordinate access with the machine owner.

The integration is for monitoring, not safety or machine control.
