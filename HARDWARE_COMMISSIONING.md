# Hardware Commissioning Edition

Open **Network Center → Hardware Commissioning** to inventory USB devices and choose **Review signed permit**. Read the reviewed scope before choosing **Arm / start scan**. Reviewing a permit does not open the serial port. The authorized scope is isolated engineering testing. Production acceptance is a later gate. A draft, ordinary fixture profile, or confirmation dialog cannot grant authorization.

## Before Saturday's physical test

An engineering reviewer signs a short-lived permit with an existing Ed25519 key. An authorized Windows administrator provisions its public key as the hex string value `EngineeringReviewPublicKey` under the 64-bit `HKEY_LOCAL_MACHINE\SOFTWARE\PulseLightingPro` key and keeps it administrator-writable only. The signed permit also requires an active Pulse Administrator or Lighting Engineer account. The reviewer should keep their private key off the commissioning computer. The repository tool `python sign_commissioning_permit.py reviewed-scope.json reviewer-key.pem permit.json` validates and signs a review without granting production authority.

The review JSON must contain `kind` (`single-fixture` or `read-only-rdm`), `review_id`, eight-digit `case_serial`, `usb_serial`, `isolation_evidence` and an ISO-8601 `expires` value with timezone within 24 hours. A single-fixture permit also requires `firmware`, `chart_evidence`, `safe_state_evidence`, `attribute_ranges` (named inclusive minimum/maximum pairs), and one `fixture` containing `name`, `universe`, `address`, `group`, the documented `profile`, `safe_slots`, `movement_limits` and `channel_limits`. Use the physical fixture's actual chart and reviewed envelope for these entries. Optional documented `profiles` can be included in an RDM permit for exact matching. Keep the scopes in separate permits.

## Collect evidence in order

1. Record the ENTTEC 70304 case serial, USB serial, firmware and connection. Keep the DMX cable isolated from the installed rig. Verify startup zero, timing, blackout, unplug and reconnect on the dimmer-only bench with an analyzer.
2. Identify one documented moving head while it is isolated. Before arming, check its actual nameplate, fixture menu, personality and address against the signed scope. Review the manufacturer chart, coarse/fine order, conservative movement limits, safe bytes for every slot and closed shutter behavior. Collect the resulting movement and analyzer observations during the engineering test. Completed moving-head or full-rig production acceptance is not a pre-test requirement.
3. Record operator, date and engineering review ID. Use the signed pre-test permit for the exact adapter, fixture patch and safe envelope. Start from blackout, load the permit, confirm the isolated line, and arm at the safe frame. Use **Test one attribute** only within the reviewed range. Each pulse returns to the safe frame, and the independent scheduler faults on heartbeat loss. The general programmer and cue stack have no physical route.
4. Review RDM separately using firmware 2.4 and known responders. The prepared adapter can issue discovery and GET only. Use [the RDM procedure](docs/RDM_COMPATIBILITY.md) to collect evidence. The manual chart path remains available.
5. Review multi-fixture expansion, cue playback, movement effects, strobe and Follow Music as separate gates. Initial commissioning permits one fixture and manual tests only.

## Evidence template

**Test programmer value** sends one explicitly confirmed value from the shared programmer. Select exactly one real patch fixture whose name, address, footprint and channel offsets agree with the signed permit. Fine pan and tilt bytes are combined, and dimmer uses the grand master. Keep preview blackout on. The physical test uses the separate signed safe frame, and its source is recorded in the evidence export. Ordinary fader movements and GO remain preview operations.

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

Black out and disconnect the isolated line. Reopen a backed-up show on the [Sunday rehearsal candidate](docs/archive/SUNDAY_RELEASE_CANDIDATE.md) while disarmed. The approved house controller remains the path for live operation.
