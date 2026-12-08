# Hardware diagnostics guide

Open **Network Center → Open Hardware Diagnostics Center** with Pulse disarmed. Choose a universe, then read the source labels before interpreting the numbers.

- **Preview** lists patch conflicts, occupied slots and current mixed dimmer and programmed attribute values. These are simulation values. JSON export includes all 512 slots.
- **Scan USB interfaces** lists ports and candidate identities from the operating system. A name or vendor chip match alone does not establish that a port is the intended ENTTEC.
- **USB bench** reports successful full writes, failed writes, the last successfully submitted slots and recent host write rate when an isolated session exists. Its status survives disconnect until another bench is connected. Host write rate measures software submission. Use the analyzer for wire timing and receiver behavior.
- **Audio** reports the configured input, connection state and negotiated sample rate when available. **Process** reports sampled CPU as a percentage of one logical core and OS-specific working-set or resident-memory data.
- **Safety** reports preview blackout, the simulation-only flag, and isolated bench connection. Production output remains unavailable.
- **Export report** writes a local JSON snapshot. The report can include USB serials and audio-device names. Review it before sharing.

[Saturday acceptance procedure](archive/SATURDAY_HARDWARE_ACCEPTANCE.md)
