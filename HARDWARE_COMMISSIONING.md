# Hardware Commissioning Edition

Open **Network Center → Hardware Commissioning** to inventory USB devices and export an evidence draft. A draft has no authorization effect. This build has empty engineering allowlists. Both physical moving-head output and physical RDM remain locked. Use the separate isolated dimmer/analyzer bench and the approved house controller to collect the required evidence.

## Collect evidence in order

1. Record the ENTTEC 70304 case serial, USB serial, firmware and connection. Keep the DMX cable isolated from the installed rig. Verify startup zero, timing, blackout, unplug and reconnect on the dimmer-only bench with an analyzer.
2. Use the approved service controller for one documented moving head. Record the fixture model, serial, firmware, personality, universe and start address, complete footprint, exact chart revision and analyzer trace. Record a safe byte for every slot, including fixed values for service slots and the verified closed shutter state. Record measured movement limits and coarse/fine order with a clear travel area.
3. Record operator, date and engineering review ID. Obtain a reviewed build that binds approval to the exact adapter, fixture patch and safe envelope. The existing serial scheduler starts in the fixture-specific safe frame, requires explicit per-attribute authorization and times out after a short heartbeat gap. The current desktop does not provide a physical programmer route.
4. Review RDM separately using firmware 2.4 and known responders. The prepared adapter can issue discovery and GET only. Use [the RDM procedure](RDM_COMPATIBILITY.md) to collect evidence. The manual chart path remains available.
5. Review multi-fixture expansion, cue playback, movement effects, strobe and Follow Music as separate gates. Initial commissioning permits one fixture and manual tests only.

## Evidence template

| Field | Record |
|---|---|
| Build SHA / date / operator / reviewer | |
| Adapter case model / case serial / USB serial / firmware | |
| Analyzer identification / capture paths | |
| Dimmer-bench startup zero / blackout / loss / explicit rearm | |
| Fixture model / serial / firmware / manufacturer chart revision | |
| Personality / universe / start / footprint / conflict review | |
| Safe bytes by slot / inactive service ranges / shutter behavior | |
| Movement limits / supported attributes / observed outcomes | |
| Separate RDM review ID / GET-only capture | |
| Engineering disposition and authorized scope | |

## Rollback

Black out and disconnect the isolated line. Reopen a backed-up show on the [Sunday rehearsal candidate](SUNDAY_RELEASE_CANDIDATE.md) while disarmed. The approved house controller remains the path for live operation.
