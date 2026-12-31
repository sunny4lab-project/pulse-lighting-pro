# Working with other programs

What was tried, and how: `phase8/COMPATIBILITY.md`. By default the controls on this page operate the preview; while real output is on only blackout works, until a person ticks "Let other programs play my lights" (Connect, Keys and signals out). External controls start stopped and cannot run the isolated USB bench. The console displays a connection only after a port opens or a vendor endpoint responds successfully.

## Bitfocus Companion and Stream Deck

Run Companion and Pulse on the same computer. Add the Stream Deck as a Companion surface or use Companion's built-in surface emulator. In Pulse, open **Integrations**, start local OSC, and leave the default port at 9010 or note the selected port. Set the Companion Generic OSC connection to UDP on `127.0.0.1` at that port. Create these no-argument Send Message buttons:

| Button | OSC address |
| --- | --- |
| GO, bank 1 executor 1 | `/pulse/cue/1/1` |
| Master to 75% | `/pulse/master/75` |
| Blackout preview | `/pulse/blackout` |

Executor numbers are 1–10. Create and store the target cue in Pulse before testing GO. An accepted packet increases the OSC counter. For native use, open the built `.streamDeckPlugin` with Stream Deck 7.6 or later, add **Pulse Lighting Pro → Preview Control** to a key, and choose GO, master, or blackout in its property inspector. Match the local OSC port in Pulse. CLI packaging and simulated host events are tested. Verification with the real Stream Deck application and hardware remains pending. [Companion](https://bitfocus.io/companion) · [Generic OSC](https://bitfocus.io/connections/generic-osc) · [Elgato plugin protocol](https://docs.elgato.com/streamdeck/sdk/references/websocket/plugin/)

Typed OSC messages remain supported as `/pulse/cue` with two integer arguments and `/pulse/master` with one integer argument. The listener accepts single messages on loopback. Scheduled bundles and network OSC remain unavailable.

## Ableton Live

Create a virtual MIDI bus, enable Track for its output in Live, and open the same bus in Pulse. Use Omni or select a MIDI channel. Notes 36–45 trigger the current bank's executors, CC 7 controls the preview master, CC 20–29 set the ten executor faders, and Program Change 0–127 selects banks 1–128. The timeline can follow incoming MIDI timecode when a source produces it. MIDI clock alone does not provide timecode. Source installs need `mido` and `python-rtmidi`. [Ableton virtual MIDI guide](https://help.ableton.com/hc/en-us/articles/209774225-Setting-up-a-virtual-MIDI-bus)

## Dante and Behringer WING

Route a Dante source to Dante Virtual Soundcard through Dante Controller. On the Director page, detect input devices, select the visible Dante capture endpoint, and select the channel carrying the signal. Start input and verify that the energy indicator follows a test source. Capture uses the device's reported sample rate through PortAudio. On Windows, use a host mode visible to the installed PortAudio backend. For WING audio, route a verified mixer bus through the device's USB audio interface or through supported Dante equipment, then select the resulting audio input in Pulse. WING mixer control and native Dante control are unavailable. Physical audio routing is pending verification. [Dante Virtual Soundcard](https://dev.audinate.com/GA/dvs/userguide/webhelp/content/about_the_dante_virtual_soundcard.htm)

## ATEM, WING and Pulse Studio

- For ATEM, configure Companion's Blackmagic ATEM connection and a local Generic OSC action. On the intended program-input trigger, send a no-argument path such as `/pulse/atem/program/4`. In Pulse, press Learn for a mapping (Integrations, Mappings) and send it once; the link then stands in the list. Pulse listens to the local bridge, with direct ATEM SDK support still pending. [Companion ATEM connection](https://bitfocus.io/connections/bmd-atem)
- For WING, use a configured MIDI output or a local bridge that sends an explicit no-argument event such as `/pulse/wing/cue/5`. Link it with Learn in the same way. WING audio can also feed the Director. Direct mixer control remains unavailable. [Behringer WING documentation](https://www.behringer.com/en/wing/wing-black)
- In Pulse Studio DAW, export the arrangement as PCM WAV. In Pulse Lighting, use **Director → Analyze Pulse Studio WAV** and select the input channel. The exported audio is analyzed offline for the 2D preview. Direct transport and cue synchronization require a published DAW event interface. An external bridge may send `/pulse/pulse-studio/<event>`, linked with Learn. [Pulse Studio DAW export workflow](https://github.com/sunny4lab-project/pulse-studio-daw/blob/97167524548b9811aadd7f07d00b34267a8a9cef/README.md)

## Presentation programs (Phase 8)

Automation, **Programs…**. Pulse reads which song and which part of it is on, and may propose a scene linked to that name. It cannot change a slide, and it does not keep the words. The connection is never made by itself.

| Program | Port, unless changed there | What must be on there |
|---|---|---|
| ProPresenter 7 | shown in its settings | Settings, Network, Enable Network. [Description](https://openapi.propresenter.com) |
| OpenLP 3 | 4316 | Its remote control |
| FreeShow | 5506 | Connections, WebSocket/REST. Without a password. [Description](https://freeshow.app/api) |

**Any other program** (Proclaim, for example, can send MIDI with a slide): press **Learn a signal**, let the program or a pedal send it once, choose the scene. MIDI notes, controls and program changes and OSC addresses can be learned. A program or Companion that knows the names can send `/pulse/slide` with one or two texts, song and part; an empty song means nothing is on. OSC is heard from this computer only.

## Music programs (Phase 8)

Any program that sends MIDI clock gives tempo and beat; with start, stop, continue and song position also the place in the bar. Open its MIDI port on Integrations and tick "Take the beat from the MIDI clock" under Programs.

## Parts of the service from another program (Phase 8)

`/pulse/part/3` begins part 3 of the order of service, `/pulse/part/next` the next one, for example from a Max for Live device or Companion. Nothing happens while the automatic is off; its rules hold.

OBS, the former ProPresenter and the Ableton Link adapters were removed as out of scope for a DMX-only product. Mappings saved under those sources in older shows still load but have no live input. Cue mappings save with shows. Credentials and device connections are entered separately each session. External inputs cannot restore blackout or arm an output.

The Windows and Ubuntu packages include audio and MIDI adapters. The universal macOS DMG supports simulated audio and local OSC. On macOS, run from source with the dependencies above for native audio or MIDI devices.
