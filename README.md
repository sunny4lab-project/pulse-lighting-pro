# Pulse Lighting Pro

An early engineering prototype for moving-head stage lighting control. **Version 0.1 is not production-ready or hardware-verified.**

## Features implemented

- Basic 8-bit pan, tilt, dimmer, RGBW control with a 2D simulated preview
- Custom channel-offset mapping for identical fixtures
- Sequential multi-universe patching (fixtures do not cross universe boundaries)
- Save/recall scenes and export/import JSON projects
- Static, slow sweep and circle effects
- Experimental Art-Net unicast and ENTTEC DMX USB Pro outputs
- Blackout button (software-only; not a guaranteed emergency stop)

## Run

The Enterprise Console is the current development entry point. It opens in a window and starts with physical output disarmed.

The [universal integration requirements and compatibility matrix](UNIVERSAL_INTEGRATION.md) define manufacturer-independent capture, clock, control and API support, including pending protocols and real-device verification.

In **Programmer**, choose a group or click a fixture tile. Ctrl-click adds or removes individual targets. Drag the position pad or an attribute dial and release to apply the change. Dials and faders support arrow keys. Use **Exact DMX values** for numeric programming. The Programmer and Live decks share the same executor bank and levels. Double-click a stored executor label to name it, or select a cue in the output monitor and press Enter to play it.

### Dashboard stage

Use **Front**, **3D**, and **Top** to switch between elevation, perspective and plan views. The expand button opens the stage fullscreen. Press Esc to return to the console. Right-click the stage to select **2D**, **Performance**, **Realistic**, or **Off**. Lighting programming and playback continue with the stage off.

Choose **Edit fixture positions** from the stage menu, then drag a fixture. Top view edits its footprint on stage. Front and perspective views edit lateral position and mounting height. Right-click after selecting a fixture to enter its exact mounting height and yaw. Positions and mounts are saved with the show. For large patches, **Next group of stage fixtures** cycles the displayed fixtures while the lighting engine retains the full patch.

The default environment is unlit artwork. The app renders beams and projections from the preview engine every frame. Choose a local church-stage photograph without baked lighting if you want to use your own backdrop. The backdrop applies to the current dashboard session. Installing Pillow enables PNG/JPEG backdrop import and transparent haze compositing. Without Pillow, Tk provides PNG import and a layered-beam renderer.

```bash
python enterprise_console.py
python -m unittest discover -v
```

The Director supports simulated audio without additional dependencies. Source users can install `sounddevice` to select an available PortAudio input. MIDI input uses the optional `mido` and `python-rtmidi` packages. Platform audio and MIDI drivers must be available for those inputs.

Use **Integrations** to start local OSC on loopback, open a MIDI input, or map local OBS scene changes and ProPresenter slide changes to stored preview cues. Source users need the optional `websocket-client` package for OBS. For ProPresenter, enable its local network API and enter the configured port. Open **Remote** to enable the browser preview controller. Provide a TLS certificate and private key trusted by the browser, bind to the console's private LAN address, and generate a pairing code for the intended role. Preview integrations and the isolated USB bench cannot run together.

See the [integration guide](INTEGRATIONS.md) for Companion and Stream Deck controls, Ableton MIDI, and Dante and WING audio routing.

Use the **Fixtures** workspace to run simulated RDM discovery or compare manually observed labels, channel counts and mode names against local OFL profiles imported through **Legacy → Fixture intelligence**. The **Network** workspace can decode the current preview slots through simulated Art-Net and sACN receivers. See [physical verification procedures](HARDWARE_VERIFICATION.md) and [measured preview performance](PERFORMANCE.md).

For existing users of the legacy prototype:

Install Python 3.10 or newer with Tkinter support. From the repository directory:

```bash
python app.py
```

On macOS/Linux use `python3 app.py`. Linux may need its distribution's `python3-tk` package.

ENTTEC serial output additionally requires:

```bash
python -m pip install pyserial
```

Start in **Simulation** mode. For any real fixture, verify its manufacturer-provided channel mapping, fixture footprint, and starting address before setting channel offsets. Apply the patch while disarmed; hardware output requires a separate arm action and initially starts in blackout state. Art-Net targets UDP port 6454 with a zero-based universe number. ENTTEC output supports one universe in this prototype.

## Hardware safety

**Do not use during a live event.** Begin with simulation, then test with a single isolated fixture in a clear movement area and an independent physical disconnect/blackout. The software does not discover fixtures automatically; never guess a DMX channel assignment. The blackout only zeros mapped dimmer channels, which is not safe for every fixture. A crash or disconnection can leave fixtures at the last transmitted state. There is no watchdog, fail-safe guarantee, hardware test evidence, shutter mapping, or RDM discovery.

## Roadmap

- Verified fixture profiles, RDM discovery and guided identification for non-RDM devices
- 16-bit movement, per-fixture control, groups, bounded motion and robust safety interlocks
- sACN, OSC, MIDI, Companion, ProPresenter, OBS and DAW integrations
- Audio-responsive effects, timeline control and optional intelligent scene suggestions
- Native, efficient desktop engine and cross-platform installers

This first prototype uses Python/Tkinter; CPU/RAM consumption has not been benchmarked. Features in the roadmap are not implemented yet.
