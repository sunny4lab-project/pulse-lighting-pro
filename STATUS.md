# Project status

The single source of truth for where Pulse Lighting Pro stands. Update this page instead of adding new dated readiness documents. Event-specific documents from earlier rehearsals are kept in [docs/archive](docs/archive/README.md).

## Summary

| Area | State |
| --- | --- |
| Release candidate | **0.1.0 RC1** = the tip of `initial-v0.1-prototype` after PRs #11, #12, #13 (effects to physical DMX) and #14 (supervised acceptance session). Not a stable release; not tagged (a tag push would start CI). |
| Release-candidate packages | GitHub Actions artifacts of the runs on the branch tip (see [Release candidate packages](#release-candidate-packages)). Not published. |
| Software regression suite | Passing on Python 3.12 (Tk) and 3.13 (no Tk). |
| Packaged startup and GUI acceptance | Installed apps exercised in CI on Windows, Ubuntu and macOS (arm64 and universal). |
| Physical DMX output | **Not verified.** 2026-12-16, owner-authorised single-fixture test (MH-001): Output ON in blackout sent the home frame through the ENTTEC (≈22 Hz, 00:43–09:06). No fixture response was reported, and an RDM scan at 00:27 found no responders, so the signal path to the fixture is unconfirmed. Output stays disarmed during automated testing. |
| Effect layers | `effect_layers.py`: any number of movement, colour and intensity layers, each with its own ordered fixtures or group, speed, depth, phase, spread, direction, grouping and offset; movement adds, colour blends, intensity multiplies (layer order). Saved in shows, undoable, operator presets. Simulated and loopback (`verify_live_show.py`: DMX = Visualizer values, service channels untouched, blackout wins). `benchmark_effects.py`: three layers on 512 fixtures ≈ 3–5 ms per frame. |
| Show Control playback | Cues record effect layers (targets, settings, state, order) and per-cue fade-in/out, delay and follow (`cue_playback.py`). Recall crossfades effects: shared layers keep phase and glide, new ones fade in, removed ones fade out. Intensity rises with fade-in and falls with fade-out; every other attribute uses fade-in both ways. Programmer edits survive GO until Release. The Programmer quick effect is an engine layer (one movement generator). Simulated and loopback (`verify_live_show.py`). |
| Live show path (Output ON/OFF) | `verify_live_show.py SHOW PROFILES` over Art-Net loopback (127.0.0.1): with the owner's 8-head show, individual and group intensity, RGBW, 16-bit pan/tilt and zoom; Circle fade-in, Color Chase, Intensity Chase; cue recorded while live and recalled; Show Control GO; blackout; Output OFF. Loopback only. |
| Code signing | **Deferred** until authorised credentials exist. The signed macOS path (hardened runtime, entitlements) is prepared but has not run. |
| Default branch | `main` holds only the initial commit. Merging to `main` requires the owner's explicit approval. |

## Release candidate packages

Built by the push runs on the tip of `initial-v0.1-prototype`: **Pulse Lighting build** (Windows x64 installer and commissioning edition, Ubuntu x64 `.deb`, Apple Silicon DMG) and **macOS distribution** (universal DMG, arm64 + x86_64). Each artifact contains `SHA256SUMS.txt` and the documents in [docs/release](docs/release/). Archive the packages you deploy before the artifacts expire (90 days).

## Output routes

| Route | Software evidence | Physical evidence |
| --- | --- | --- |
| ENTTEC DMX USB Pro and Widget Pro compatibles (firmware 1.x/2.x) | Protocol tests, emulated widget, identity checks | Pending |
| ENTTEC DMX USB Pro, firmware 2.4: RDM discovery + GET | Simulated widget and RDM bus; serial-timing regression test | **Passed 2026-12-08**: 8 Jiawei LED WASH responders discovered on macOS ([record](HARDWARE_VERIFICATION.md#physical-verification-record)) |
| ENTTEC DMX USB Pro Mk2, port 1 | Emulated widget | Pending |
| DMXking ultraDMX Micro | Emulated identity and frame tests | Pending |
| Open DMX USB / raw FTDI (host-timed) | Frame-sequence unit tests | Pending |
| Art-Net (unicast) with ArtPoll node discovery | UDP loopback, ArtPollReply parsing, fake-socket discovery | Pending |
| sACN (unicast) receivers by IP | UDP loopback, route tests | Pending |
| Mk2 port 2, Mk2 RDM, DMXking RDM, uDMX, DMX4ALL | Recognised and shown as unsupported | — |

Full matrix: [docs/release/DRIVER_COMPATIBILITY.md](docs/release/DRIVER_COMPATIBILITY.md). Record physical results in [HARDWARE_VERIFICATION.md](HARDWARE_VERIFICATION.md) using a supervised acceptance session (Hardware → Engineering tools → Supervised acceptance session…). Keep simulated, loopback and physical evidence separate.

## Outstanding requirements

This checklist is authoritative. Tick an item only with evidence.

**Physical acceptance** (supervised; output disarmed until the supervisor authorises armed steps in the session; procedure in [docs/release/HARDWARE_ACCEPTANCE_CHECKLIST.md](docs/release/HARDWARE_ACCEPTANCE_CHECKLIST.md)):

- [ ] ENTTEC DMX USB Pro (or Widget Pro compatible) with one documented fixture: detection, identity, driver, connect/disconnect, unplug/replug. *Detection, identity (firmware 2.4, case serial 02309643), automatic driver, connect with 17 ms heartbeat and universe assignment passed on macOS on 2026-12-08; disconnect and unplug/replug not yet recorded.*
- [ ] Same interface armed: actual DMX transmission, universe and address, dimmer, shutter, pan/tilt, colour, gobo/prism where fitted, cue playback, emergency blackout
- [ ] Signal loss: fault shown, GO paused; recovery requires explicit re-arm
- [ ] Device disconnection and recovery on the interface (unplug while armed, replug, explicit re-arm)
- [ ] Effects on real fixtures: movement, intensity (Pulse) and colour effects, and Pixel Map playback, seen on the fixtures and matching the Visualizer
- [ ] Strobe on a fixture whose review lists it, staying inside the reviewed strobe limit; an unreviewed fixture's strobe stays at its safe value
- [ ] Emergency blackout with effects and strobe running
- [x] Live RDM discovery on ENTTEC firmware 2.4 with an RDM-capable fixture: passed on 2026-12-08 with 8 Jiawei LED WASH fixtures after the read-timing fix (#15). A comparison against a reference controller and repeated discovery with collisions and disconnects are still open
- [x] *Read channels from fixture (RDM)* on a rig fixture: no SLOT_INFO (functions not declared), SLOT_DESCRIPTION listed (recorded in HARDWARE_VERIFICATION.md)
- [x] Rig fixtures' channel names over RDM: SLOT_DESCRIPTION answered for all 19 channels without usable names (physically verified)
- [x] Source for the rig's channel layout: the operator's Lightkey project patches the eight fixtures (same addresses) with a 19-channel layout; imported with the new Lightkey importer
- [x] Eight rig fixtures imported and patched (universe 1, no conflicts); channel mappings confirmed by the operator (2026-12-09)
- [ ] Supervised output test of the rig (checklist section R). *Armed at safe frames, dimmer and light output seen on fixture 1 (2026-12-09). Colour test: the Lightkey chart's colour channels are one channel off on the fixture (channels 9/10/11 light red/green/blue; channel 8 and white not established). Correct with Patch → Review RDM channel mapping → Correct channel mapping…, then confirm again. Movement, groups, effects, scenes, blackout and USB loss still to test.*
- [ ] Eight-fixture RDM acceptance rig (checklist section R): profile from the manufacturer's 19-channel chart, import, mapping confirmed on the fixtures, then individual and group control, effects, scenes and blackout on real output. Rehearsed in software by `verify_rdm_rig.py`; blocked on the fixture's channel chart
- [ ] ENTTEC DMX USB Pro Mk2, port 1
- [ ] DMXking ultraDMX Micro
- [ ] Open DMX USB or a raw FTDI DMX adapter (break and timing on an analyzer)
- [ ] One Art-Net node: ArtPoll discovery and unicast output on an isolated network with packet capture
- [ ] One sACN receiver: unicast output with packet capture
- [ ] Several interfaces at once on different universes

**Platform and release:**

- [ ] Real GPU 3D view on a Windows PC with a hardware GPU: works, and CPU/GPU use measured
- [ ] macOS: confirm on a real Mac that a Finder launch shows no unexpected prompts and that the local-network prompt appears with the app name on first Art-Net/sACN use
- [ ] Watch the intermittent macOS installed self-test timeout (one CI run of `4d129cc` hung for 90 s; the self-test now prints stage timings, dumps every thread's stack after 60 s instead of hanging, and the CI limit is 240 s)
- [ ] Code signing and notarisation (deferred until credentials are authorised)
- [ ] Owner approval to merge to `main` and tag a release

**Product work still open:**

- [ ] Shows, Settings and Hardware have no Figma designs; designs are needed before any restyling
- [ ] Fold the stage editing tools (positioning, mounting, backdrop, render quality) into the native workspaces
- [ ] Real 3D on macOS (the universal bundle uses the vector renderer; separate arm64/x86_64 builds would allow the GPU renderer)

**Done in this release candidate** (software and CI evidence only):

- [x] Figma enterprise UI: Dashboard, Fixtures, Patch, Effects, Timeline, Show Control, Visualizer, platform bar, status bar
- [x] Realistic 3D stage with GPU renderer and vector fallback; adaptive rendering; low CPU and memory use
- [x] Patch conflict fixes, live preflight, GO paused on output faults with explicit re-arm
- [x] Hardware Manager: discovery, identification by protocol family, automatic driver selection, universe assignment for several interfaces, connect/disconnect, communication status, RDM discovery where supported, Art-Net/sACN nodes, hardware report
- [x] No mandatory JSON for hardware setup; Installation Output takes routes from Hardware Manager
- [x] Universal macOS DMG: all binaries carry arm64 and x86_64; runs natively and under Rosetta; Finder-style launch without harness prompts; local-network reason in signed and unsigned builds
- [x] Release documents: install guide, driver matrix, acceptance checklist, rollback, release notes
- [x] Interactive supervised acceptance session with output interlock (prepared; not yet used on hardware)
- [x] Effects and Pixel Map in the physical output path: one resolved lighting state for the Visualizer and USB / Art-Net / sACN output, effect values kept in reviewed ranges, blackout overriding effects, strobe only where reviewed (software and loopback evidence only)

## Recent changes

- Redesign stage 1 on branch ui/workstation-redesign (simulated and loopback only): design system with the Figma type scale, 100–200 % scaling and five themes applied live; Live / Program / Setup shell with a persistent control bar and collapsible sidebar; Trusted Workstation Mode (remembered operator, configurable idle lock, Administrator step-up, Lock console / Switch operator); playback keeps running through a lock. Details, gaps and benchmarks: docs/REDESIGN_STAGE1.md.
- Redesign phases 3–8 on ui/workstation-redesign (simulated and loopback only): Live Performance Deck (Figma 80:1358), Program Studio Workbench shell and Hardware & Diagnostics (80:1036), Setup Guided Setup (80:1485), workspace layout settings and persistence, Integration Center, text-size change 0.8–1.4 s → 0.2–0.5 s locally. Missing Figma frames for the other Program pages are listed in docs/REDESIGN_PHASE3.md with benchmarks, regression results and limitations.
- Redesign corrective round on ui/workstation-redesign (simulated and loopback only): measured, non-overlapping stage labels; Live keys and quick looks fit 1280×720 and 1366×768; Inter 4.1 bundled (SIL OFL 1.1); 1 024-fixture output pacing fixed (GC freeze while output runs: 0 late/0 dropped in the 15 s benchmark); Integration Center controls tested end to end; show-file and settings compatibility with 3696035 checked; Playwright browser remote passed. Windows timing and local macOS/Windows builds not run (no build machine). Details: docs/REDESIGN_CORRECTIVE.md.
- Redesign completion round on ui/workstation-redesign (simulated and loopback only, code 86af27d): no clipped controls at 1280×720 and 1366×768 at 100 % text (verify_small_screens.py); idle lock waits while a show runs; integrations verified end to end (verify_integrations.py), ProPresenter API and Ableton Link listed as not available; packages record their source revision. Workspaces without approved Studio Workbench frames keep their earlier layouts; the frames needed are in docs/FIGMA_FRAMES_REQUIRED.md. Windows/macOS builds and timing not run (no machine). Details: docs/REDESIGN_COMPLETION.md.

- Hardware & Diagnostics milestone (Figma 68:3; mock USB widgets and 127.0.0.1 loopback only, nothing on physical output, no RDM sent):
  - Interfaces: known interfaces without a driver (uDMX, Eurolite USB-DMX512 non-PRO, DMX4ALL, Sunlite/SIUDI, Chauvet) are listed as Unsupported with the reason and never opened; non-serial ones come from a read-only USB listing (pyusb, Linux sysfs, macOS IOUSB). Widget Pro compatibles such as the Eurolite USB-DMX512 PRO are still identified normally.
  - Network: ArtPoll plus sACN universe discovery (listen only, shows other consoles and warns when one sends a universe this console sends by sACN); assigned Art-Net nodes get a unicast ArtPoll every 10 s while assigned; sACN source ID kept across restarts; sequence numbers per universe.
  - Reliability: frames paced on a fixed schedule; rate, jitter, late, dropped and write errors per route recorded. A failing route stops output with blackout latched and reopens automatically once every patched universe has its route again, still in blackout. Output OFF ends the wait. Limitation: one failed interface stops every universe until it returns.
  - Page: summary cards, Interfaces and universe routes (USB, network nodes, other sACN sources), Fixture diagnostics (patch conflicts, duplicate addresses, not responding, address and personality mismatches, unpatched responders with RDM profile matches, missing routes, conflicting sACN sources; plain guidance), DMX output monitor (512 slots per universe, fixture and attribute per slot, transmitted frames or a labelled preview, presence only from RDM), Output and Blackout on the page, Advanced settings collapsed.
  - Results: docs/release/HARDWARE_DIAGNOSTICS_RESULTS.md.

- Timeline milestone (Figma 53:1191; simulated and Art-Net loopback only, nothing on physical output):
  - The Timeline drives the Show Control cue engine (`go_cue`): no second playback path. Each cue's own fade in/out, delay and follow are drawn on a Fades track and edited in the Cue inspector (start, wait, fades, delay, follow; Apply timing, Update cue, GO this cue, Earlier/Later, Remove).
  - Recorded effect layers appear as editable bars on the Movement, Colour and Intensity tracks. Click a bar to change its rate/depth (applied live when that cue is on stage) or remove it from the cue.
  - Drag a cue to move it (snaps 0.1/0.5/1/5 s; dragging past a neighbour reorders it), drag a fade's edge to resize it, zoom −/+ and Fit, Loop (restarts after the last cue's transition). Markers and the inspector are collapsible.
  - Stacks are independent: the Timeline sequence is its own stack, so its GO does not move a bank stack's position and the reverse; Show Control can select it. Follow is applied within bank stacks; when the Timeline fires a cue, the Timeline's own waits set the pace.
  - Undo/redo covers recording, updating and deleting cues, cue timing, reordering and every Timeline edit (cues, timing, effects, sequence).
  - Overrides survive Timeline GO and Release returns them to the cue. Blackout, protected channels and output safeguards are unchanged. Loop and snap are saved in the show (`timeline_settings`); older shows open with Loop off and Snap 1 s.
  - Verified: 453 unit tests; loopback playback A→B→loop to A with each cue's layers; CPU 11.6 % and 62 MB RSS (Linux/Xvfb) with a 4-cue looping sequence, effect layers and a quick effect.

- Simplified output (Lightkey-style). Header **Output: ON/OFF** starts every assigned interface with an automatic setup: no prompts, home frame per fixture (intensity 0, colour dark, pan/tilt centre, profile defaults, service channels outside documented commands), full-range live control of the usual attributes, unassigned identified interfaces assigned to patched universes. **BLACKOUT** toggles and keeps output running; Esc blacks out. A configuration reviewed in Advanced (Installation Output) is used while it matches the patch and is never overwritten; reviewed ranges are soft limits in live control. Patch edits rebuild the output without stopping. *Test fixtures…* on the Fixtures page runs the step-by-step test on the live output or in the Visualizer. Service and custom channels are never transmitted from the programmer. Heads left at pan/tilt 0/0 start centred. New fixtures start centred. Loopback (Art-Net to this machine) verified; not yet run on physical hardware.

- Channel 19 investigation and readiness (no output armed; see `docs/release/COMMISSIONING_READINESS.md`). Pulse's Lightkey import matches the archive on every slot (signed-byte range decoding checked; multi-capability channels merged). The rig profile's slot 19 (0–244 "Reset Zoom", 245–255 "Reset") is the only one of 17 command capabilities in the supplied projects that leaves no idle value. The safe-frame review now flags such a profile anomaly for any manufacturer and keeps the slot unresolved. Esc blackout verified in simulation across focus states (main window, table, modal dialog entry, open combobox list). A failing disarm no longer prevents the console blackout: it shows COMMUNICATION FAULT and pauses GO. A loopback test confirms the output watchdog sends the safe frame within about 0.5 s when the GUI freezes. The limits of a keyboard blackout (app frozen or not in front, system dialogs, USB failure, fixtures holding their last state) are documented.

- Commissioning readiness (all results simulated; nothing here was observed on physical output):
  - *Installation Output → Commission fixtures (guided)…* walks one fixture, then a group: safe frame, intensity 25/50/100 %, each colour, pan and tilt to ¼ and ¾ of the reviewed range, zoom/focus/iris ends, emergency blackout, back to safe frame; group address check one head at a time, all together, group colour, movement and blackout. Every value comes from the installation review (transmitted attributes, ranges, safe frames); other fixtures stay at their safe frames. The guide never arms and never releases blackout on armed output; each Pass/Fail is the operator's and records whether it was seen on physical output (armed, levels enabled) or in simulation. Effects without a documented range and protected service channels (reset, lamp) are listed as held and cannot be passed or failed. Records export to Markdown or JSON. Plan for the Mac Mini rig: `docs/release/PHYSICAL_ACCEPTANCE_TESTS.md`.
  - Safe-frame review shows an evidence class for each slot (Verified, Suggested, Missing, Operator-entered) and a Source field. A value inside a documented command range on a protected slot (the rig's slot 19 is labelled Reset Zoom 0–244 / Reset 245–255) is refused without a cited source, and Installation Output re-checks the citation before arming. Configurations saved before the evidence review still load, with a note that their values were typed without sources.
  - Lightkey import reads the project's Defaults Preset and records, per profile, whether any defaults were stored for its patched fixtures (the original rig project stores none for MH25–MH32). Its values are angles and normalized colour, never converted to DMX.
  - RDM discovery: the broadcast un-mute is sent three times (a lost one left fixtures muted), a line that is completely silent on the first branch is un-muted and scanned again up to twice, and a scan that finds fewer fixtures than the line answered before is repeated once within the same approved discovery. Discovery and GET only.
  - Fixes: on a narrow window (Mac Mini at 1120 px) the Fixtures page no longer scrolls sideways and the Patch inspector keeps its full width; on macOS each scrolling page is nudged by one pixel after a tab switch so Tk repaints it (blank Shows/Fixtures pages; to be confirmed on the Mac).

- Safe frame evidence (Installation Output): *Configure installation* no longer asks for every safe slot value as typed text. A review table proposes each slot from documented evidence only — intensity 0 (Installation Output rule), a default value the definition declares (OFL defaultValue, GDTF Default, QLC+ Default, Lightkey default when present), or a range the chart labels as inactive (no function, closed, off; on protected command channels such as reset, lamp, fans or control only "no function"). Colour-intensity zeros and any documented pan/tilt value are prefilled but must be confirmed; every other slot is Missing until the operator enters it from the chart. Nothing is assumed to be safe at 0. Importers now record defaults and protected command channels for all four formats; the review is stored with the configuration (`safe_review`) and Installation Output refuses to arm while any slot is unconfirmed. Configurations saved before this change (every value typed) still load.

- Installed Windows test fixes (Fixtures): *Profile library…* beside *+ Add fixture* opens the offline fixture profile library without needing a discovered RDM fixture — search every mode, view its channel chart, import Open Fixture Library, GDTF, QLC+ and Lightkey files and save an imported mode to your profiles (it previously opened the legacy identification page). On short windows (for example 1920 × 1080 at 125% scaling) the page tightens its spacing so the inventory stays on screen instead of below the fold; every card and control stays, and the inventory fills any spare height. The Patch Inspector tag shows the fixture ID (MH-001) instead of a truncated name; "1 TYPE" grammar; the library total wraps instead of being cut off.

- Fixtures frame items: derived fixture IDs (MH-001, WASH-001 …), inventory paging and CSV export of every page, a Stage layer per fixture (saved with the show, follows renames), Test and Identify (brief intensity/colour flashes that never move fixtures and restore the levels afterwards), Reset (undoable programmer defaults), a Macros tab (programmer macros; fixture channels Pulse never sends, with their documented ranges) and an Advanced tab (mounting and pan/tilt calibration for the selection).

- Fixtures workspace (Figma 48:906): the Patch Inspector renames a fixture everywhere the show refers to it (patch levels, cues, palettes, dynamic cue targets, RDM records, stage placement, mounting, calibration, optics, movement limits, the remembered output review, selection and undo) in one step; duplicates are refused and edits need the patch permission, BLACKOUT, disarmed output and no running fade. The centre panel has profile-aware Control cards (intensity, pan/tilt with calibrated degrees, colour wheel and swatches, beam, focus, zoom, gobo slots from documented ranges, prism, frost, iris, shutter), plus Attributes, DMX Map and Limits tabs, all through the shared programmer. Position presets aim at stage targets (set with + Target, stored with the show) using each fixture's placement, mounting and calibration, respect movement limits and the reviewed output ranges, and say what setup is missing.

- Profiles keep the DMX value ranges their source documents (Lightkey, QLC+, Open Fixture Library); the channel-mapping review lists every channel with its slot, whether Pulse controls it or holds it at its safe value (effects, macros, reset), and its documented values. *Correct channel mapping…* in the review applies a corrected chart to every fixture with the same RDM model and personality, keeps universes and addresses, engages blackout, resets the confirmations and saves the chart for future imports; refused while output is armed.
- Hardware Manager: a universe assignment stays with its interface while the interface is listed by USB serial (port held by another program at start-up, before identification). Previously the import window could report "no universe assigned".
- `verify_rdm_rig.py --profile FILE` rehearses the rig with an operator's own chart (simulated hardware).

- Lightkey import: projects (.lightkeyproj) and profiles (.lightkeyfxt), binary or XML; channel functions only from Lightkey's declared capability classes; a mode patched in the imported show at a discovered fixture's address ranks first.
- RDM fixture channel report: read-only GETs of SUPPORTED_PARAMETERS, DEVICE_MODEL_DESCRIPTION, PRODUCT_DETAIL_ID_LIST, DMX_PERSONALITY_DESCRIPTION, SLOT_INFO, SLOT_DESCRIPTION and DEFAULT_SLOT_VALUE; a profile is offered only when the fixture describes every channel, otherwise the unsupported parameters are listed.
- Fixture profiles for RDM import: about 5,000 offline profiles (Open Fixture Library, MIT; QLC+, Apache 2.0) with ranked matching on RDM manufacturer, model, personality, names and channel count; import of Open Fixture Library, GDTF and QLC+ files; Create custom profile and Edit profile in the import window; a chosen profile applies to all identical fixtures. Channel functions only where a definition declares them.
- Installation Output review: one review can be applied to every fixture with an identical channel layout (8 identical fixtures: 15 answers instead of about 120); manufacturer, model and chart are prefilled from RDM imports.
- RDM fixture import (Hardware → Import into patch…, Patch → Import RDM fixtures, Fixtures → Import discovered RDM fixtures): bulk selection, automatic profile matching on RDM manufacturer, model, personality and footprint, conflict detection against the patch and between discovered fixtures, universe taken from the interface's assignment. A profile chosen once can be saved for that RDM model. Imported fixtures stay out of physical control until an engineer confirms their channel mapping (Patch → Review RDM channel mapping); the confirmation is stored in the show and lapses if the fixture's universe, address or channels change. Software and simulated-rig evidence only.
- Fixed physical RDM discovery on Widget Pro interfaces (#15): the reply deadline equalled the serial read timeout, so real replies were discarded. Found and verified on a real ENTTEC DMX USB Pro.

- Effects and Pixel Map drive physical DMX through `lighting_state.py`, the same state the Visualizer draws. Strobe is transmitted only when a fixture's review lists it.

- Supervised acceptance session (Hardware → Engineering tools): guided checklist for any identified interface or node, detection evidence captured from Hardware Manager, operator Pass/Fail/N/A with observations, supervisor authorisation for armed steps, JSON and Markdown record export. While a session is open and not authorised, Installation Output refuses to arm.
- Release candidate RC1 integrated (#11, #12): interface protocol families, Mk2 port 1, Open DMX/raw FTDI, Art-Net discovery and sACN receivers, hardware report, universal macOS verification, release documents.

- Real 3D stage (gpu_stage.py, OpenGL 3.3 via moderngl): lit floor, riser, back wall and LED screen, truss bars where fixtures are flown, fixture heads that turn with pan and tilt, volumetric beams and per-pixel spotlight pools. Used in the Visualizer, the Dashboard preview and saved-view thumbnails, with clickable markers, labels and selection drawn on top. Settings → 3D renderer: Auto (default: GPU only on real graphics hardware, decided by a short background check so software-only systems never load OpenGL), GPU, or Vector. Half resolution while moving, one full-resolution frame when still, nothing when nothing changes. Any GPU error falls back to the vector renderer.
- 3D interface look: bevelled buttons (pressed buttons sink), raised cards with drop shadows, inset fields with an accent focus rim, gradient table headings, rounded progress bars and scrollbar thumbs. Drawn once at start-up as small images (about 124 KB in total), so they cost nothing per frame.
- Adaptive stage preview (new default): up to 15 FPS while the stage changes, 5 checks a second when it is still, no drawing while minimised. Fade and cue timing are unchanged. 3D beams reuse canvas items instead of being recreated each frame. Measured: memory unchanged (about 60 MB); CPU equal or lower on every page, with animation now at 15 FPS for the CPU that 10 FPS used before.
- Timeline workspace (Figma 53:1191) built on the real cue sequence: transport, playhead, cue and console-fade tracks, zoom, cue inspector (edit wait, reorder, remove, GO) and cue markers. Timeline no longer opens the Scenes page.
- Show Control workspace (Figma 53:1262): current and next cue, grand master and output state, BLACKOUT, cue stack with states, GO NEXT CUE / Previous / Hold / Stop, output monitor. Dashboard's Open show control now opens it.
- Visualizer side panels from Figma: Stage layers (room, beams, one toggle per fixture group), Fixture inspector (patch, pan/tilt, live intensity, mounting, Open fixture controls) and Saved views (up to 12 cameras with live thumbnails, saved with the show under `stage.views`; older app versions ignore them).
- Visualizer: added a 3D perspective view, with orbit, pan and zoom, and beams traced from live pan/tilt. Added Figma view controls (Perspective / Top / Front, Grid, Fit stage, zoom bar). Labels are now unique and never overlap.
- Fixed the Visualizer staying blank when opened before the Dashboard: the hidden Dashboard canvas was taking every render frame.
- Dashboard: 3D stage preview, metric cards with details, transmitting/patched universes, universe fill bars and a numbered cue queue with the next cue marked, following Figma frame 53:907.
- Theme: dropdown and number-box arrows, and slider handles, now draw correctly on the dark theme.
- Restored operator access to the stage editing tools, which the native Dashboard change had left reachable only from tests.
- Installation Output remembers the last reviewed configuration and can export it. A remembered configuration is offered only if it still matches the patch and never arms output.
- Removed OBS, ProPresenter and Ableton Link adapters, which were outside the DMX-only scope. Removed the `websocket-client` dependency they required.
- Moved Tk-free preview math into `preview_math.py`, so the show loader and engine no longer import the GUI toolkit.
- Consolidated documentation: core documents in the repository root, reference guides in `docs/`, dated rehearsal documents in `docs/archive/`.
