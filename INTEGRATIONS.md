# Preview integrations

All controls on this page operate the preview. External controls start stopped and cannot run the isolated USB bench. The console displays a connection only after a port opens or a vendor endpoint responds successfully.

## Bitfocus Companion and Stream Deck

Run Companion and Pulse on the same computer. Add the Stream Deck as a Companion surface or use Companion's built-in surface emulator. In Pulse, open **Integrations**, start local OSC, and leave the default port at 9010 or note the selected port. Set the Companion Generic OSC connection to UDP on `127.0.0.1` at that port. Create these no-argument Send Message buttons:

| Button | OSC address |
| --- | --- |
| GO, bank 1 executor 1 | `/pulse/cue/1/1` |
| Master to 75% | `/pulse/master/75` |
| Blackout preview | `/pulse/blackout` |

Executor numbers are 1–10. Create and store the target cue in Pulse before testing GO. An accepted packet increases the OSC counter. The native Elgato plugin is unavailable. A physical Stream Deck uses Companion's supported surface workflow. [Companion](https://bitfocus.io/companion) · [Generic OSC](https://bitfocus.io/connections/generic-osc)

Typed OSC messages remain supported as `/pulse/cue` with two integer arguments and `/pulse/master` with one integer argument. The listener accepts single messages on loopback. Scheduled bundles and network OSC remain unavailable.

## Ableton Live

Create a virtual MIDI bus, enable Track for its output in Live, and open the same bus in Pulse. Send MIDI notes 36–45 for the current executor bank and CC 7 for the preview master. The timeline can also follow incoming MIDI timecode when a source produces it. MIDI clock alone does not provide timecode. Source installs need `mido` and `python-rtmidi` to open a MIDI device. [Ableton virtual MIDI guide](https://help.ableton.com/hc/en-us/articles/209774225-Setting-up-a-virtual-MIDI-bus)

## Dante and Behringer WING

Route a Dante source to Dante Virtual Soundcard through Dante Controller. On the Director page, detect input devices, select the visible Dante capture endpoint, and select the channel carrying the signal. Start input and verify that the energy indicator follows a test source. Capture uses the device's reported sample rate through PortAudio. On Windows, use a host mode visible to the installed PortAudio backend. For WING audio, route a verified mixer bus through the device's USB audio interface or through supported Dante equipment, then select the resulting audio input in Pulse. WING mixer control and native Dante control are unavailable. Physical audio routing is pending verification. [Dante Virtual Soundcard](https://dev.audinate.com/GA/dvs/userguide/webhelp/content/about_the_dante_virtual_soundcard.htm)

## OBS and ProPresenter

For OBS, enable its WebSocket server, choose the port and enter the password in Pulse. Map an exact program scene name to an existing bank and executor. Change the program scene in OBS to trigger the preview cue. The adapter subscribes to program scene changes and does not issue OBS control requests. [OBS WebSocket protocol](https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md)

For ProPresenter, enable the local network API and set its port. Enter the exact presentation name and the human-facing slide number (starting at 1). Map it to an existing bank and executor. Pulse polls the read-only slide index, takes the first valid response as its baseline, and triggers mapped changes thereafter. [ProPresenter API](https://openapi.propresenter.com/)

Blackmagic ATEM and Pulse Studio DAW have no adapter in this release.

The Windows and Ubuntu packages include audio and MIDI adapters. The universal macOS DMG supports simulated audio and local OSC, OBS and ProPresenter. On macOS, run from source with the dependencies above for native audio or MIDI devices.
