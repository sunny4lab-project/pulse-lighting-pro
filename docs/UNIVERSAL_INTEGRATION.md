# Universal integration requirements and compatibility

Pulse Lighting Pro must interoperate through supported protocols, independently of DAW, audio-interface, mixer, or production-system manufacturer. The same integration, timing, profile, and validation rules apply to every source. A Stream Deck, Companion, or ATEM adapter remains useful for protocol-specific behavior. A vendor name never establishes compatibility by itself.

## Product requirements

- Capture from compatible ASIO and WASAPI hosts on Windows, Core Audio on macOS, and ALSA, JACK, or PipeWire on Linux. Support OS-exposed loopback, USB, virtual audio devices, and Dante Virtual Soundcard where the host exposes an input. Discover endpoints and host APIs. Allow stereo and multichannel selection, native-rate negotiation, buffer configuration, metering, connection diagnostics, and safe reconnection. Avoid implicit resampling and keep the callback short.
- Provide selectable synchronization from MIDI Clock and MIDI Timecode, OSC, SMPTE LTC, an internal clock, tap tempo, and audio BPM. Support source-specific timing calibration, loss detection, and safe recovery. Separate absolute timecode from beat clocks.
- Map recognized control messages to scenes and cues, cue stacks, executor faders, groups, intensity, color and position palettes, movement effects, automation modes, and explicitly authorized preview blackout. Allow MIDI Learn, OSC Learn, profile editing, import, export, and reuse. Profile import must never grant permission or arm equipment.
- Keep the Director's core offline and support Manual, Auto, and Hybrid modes. Analyze RMS and peaks, BPM, onsets and beats, energy bands, kick/bass activity, vocal activity, transients, section changes, and silence. Assign selected input channels to distinct behaviors. Classifiers must be documented and tested without overstating their accuracy.
- Integrations must expose audio, MIDI, OSC, timecode, networking, adapter status, mappings, reusable profiles, diagnostics, permissions, reconnection, event monitoring, and bounded logs. Document supported authenticated REST and WebSocket interfaces.
- Maintain a modular device backend, timestamped synchronization boundary, and command queue. Keep hardware disarmed by default; preserve the existing USB bench/physical interlock, the remote role model, and blackout across external automation changes. Sustain bounded queues and perform analysis independently of GUI rendering.

## Compatibility matrix

The production-shaped multi-attribute worker can exercise ENTTEC USB Pro framing, Art-Net and sACN against in-memory receivers. This verifies software encoding, fixture-safe slot values and failure handling. It grants no permission to transmit on physical hardware. The separately gated real USB bench continues to accept only a verified single-channel dimmer patch. See [Saturday hardware acceptance](archive/SATURDAY_HARDWARE_ACCEPTANCE.md).

The virtual church demonstration uses a simulated audio pulse and the existing Director. Starting its training control opens no audio interface. External DAWs and mixing consoles continue to use the audio, MIDI, OSC and synchronization backends below.

The bundled offline Virtual Head profile, project recovery, effects and diagnostics run locally. Exported receiver data, simulated slots and success counts describe different tests. [Hardware diagnostics guide](HARDWARE_DIAGNOSTICS_GUIDE.md)

No physical input or output hardware was verified in this implementation. OS rows below describe the capabilities of a configured host, not a promise that a particular packaged driver or device is available.

| Protocol or path | Operating systems | Software-verified scope | External dependency or remaining work |
| --- | --- | --- | --- |
| PortAudio capture | Windows, macOS, Linux with suitable host | Injected stereo capture, independent channel meters, RMS/peak/silence, low/mid/high band estimates, rate/buffer selection, loss and identity-checked manual reconnect | `sounddevice`, PortAudio and drivers. Device-native rate by default; an explicit rate must pass the backend's settings check. ASIO availability depends on the PortAudio build and device driver. Core Audio, WASAPI, ALSA/JACK and PipeWire endpoint discovery needs OS/device trials. |
| WASAPI render loopback | Windows | Injected endpoint detection, format setup, stereo deinterleaving and cleanup | `PyAudioWPatch` for Windows source installs; included by the Windows installer workflow. Real Windows render capture still needs verification. [Backend documentation](https://github.com/s0d3s/PyAudioWPatch) |
| USB, virtual routing, Dante Virtual Soundcard | Where an OS input endpoint is exposed | Same capture backend and channel-selection path | Interface drivers; Dante licensure and routing where required. No vendor-specific entitlement is bundled. |
| MIDI and MIDI Clock | Windows/macOS/Linux with supported MIDI backend | Simulated notes, CC, Program Change, MIDI Learn, timestamped clock at 24 pulses per quarter note, loss and reacquisition | Mido and python-rtmidi for real input; host callback timestamp is not wire-time certification. |
| MIDI Timecode | Same hosts as MIDI | Existing full-frame and quarter-frame tests, drop-frame conversion, and timecode-controlled preview timeline | Live source, cabling and calibration remain pending. |
| OSC | Windows/macOS/Linux | UDP loopback commands, single address-only OSC Learn and fixed-value mappings, typed `/pulse/tempo` float with expiry | External app must run locally or use a supported local bridge. OSC bundles, continuous learned payload forwarding, and LAN OSC are pending. |
| Internal tempo, tap and audio BPM | Windows/macOS/Linux | Selectable Director tempo input, offset setting, synthesized audio tempo and onset, clock expiry, per-channel peak/RMS/bands, and independent channel assignment for energy, BPM and onset | Clock offset currently adjusts Director phase. Dedicated kick/vocal/section classifiers, beat grid and stronger transient classification remain pending. |
| SMPTE LTC | Pending | Adapter requirements only | Requires a tested LTC decoder. Not exposed as available yet. |
| HTTPS REST and loopback WSS | Windows/macOS/Linux with trusted TLS | Existing REST pairing plus a loopback TLS WebSocket verified with bearer authorization, role-scoped commands and revocation | Operator configures a trusted certificate. WSS needs the optional `websockets` source dependency. LAN WebSocket and the consolidated outgoing transport monitor remain pending. [Current API](PREVIEW_API.md) |
| Stream Deck, Companion, ATEM | Stream Deck on supported Windows/macOS; local Companion bridge on compatible hosts | Previous native plugin mock and loopback; existing local bridge consumes mapped ATEM events | Elgato host 7.6 or newer for the native plugin; direct ATEM SDK and real switcher remain pending. |

Capture backends implement `devices()`, `describe(device)`, and `open(settings, callback)`, returning a stream and selected rate. Local MIDI and OSC adapters can submit normalized trigger identities to the integration profile dispatcher. Command validation and blackout/physical interlocks remain in the shared queue and preview controller. Connections and permissions are runtime state; mapping profiles store only action definitions. Vendor credentials are never saved in these files.


## Synchronization and continuous control

- In Integrations, select the tempo source, internal fallback BPM and timing offset. The status displays the active source and phase error where a beat reference is available. OSC tempo messages carry tempo only. Clock loss preserves the running phase and falls back to the internal tempo.
- For forward SMPTE LTC, open a multichannel audio input in AI Director and include the LTC channel among the captured channels. Apply the same LTC rate as the source (24, 25, 29.97 drop or 30) and keep the LTC channel out of the energy/beat inputs. For absolute timeline playback, choose SMPTE LTC or MIDI Timecode and start playback. Stale timecode pauses cue progression. Recovery re-anchors the timeline to the fresh frame without catching up on missed cues. Confirm alignment from the source before a show.
- Continuous profile mappings accept MIDI CC values and note-on velocity, or a one-based numeric OSC argument from a loopback message with up to eight int32/float32 arguments. Set the input and destination ranges. Values clamp to the range, and reversed output ranges invert a control. Select the destination, then save to confirm Learn. Replacing a mapping requires confirmation. Version 2 profile files preserve ranges and are backward compatible with version 1 imports. Authorization is session-only. Continuous targets include executor level, grand master, group master, fixture intensity or supported attributes, and movement depth.
- Sensitivity adjusts onset, low-frequency onset and section detection thresholds. Bass, vocal activity and musical section changes are signal estimates. Route tempo and energy to suitable capture channels.
- The Integration Monitor provides status and a bounded log of preview command ingress, engine dispatch and mapping decisions. Filter the view before exporting CSV. It omits device credentials and remote tokens.

## Packaged dependencies

Windows and Ubuntu packages include sounddevice, MIDI support via mido and python-rtmidi, and WebSocket libraries. Windows also includes PyAudioWPatch for supported WASAPI loopback. Linux requires OS audio/MIDI libraries and user access to the corresponding services or devices. The macOS universal installer includes WebSocket support. For live audio and MIDI on macOS, use the source build with the appropriate native Python dependencies and allow microphone access in System Settings.
Local operator sessions now gate queued integration playback when accounts have been configured. Emergency blackout remains available. USB bench access requires an authenticated engineer or administrator, and no production transport or physical RDM route has been approved. See [RDM interface capabilities](RDM_COMPATIBILITY.md).
