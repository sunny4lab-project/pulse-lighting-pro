# Working with other programs: what was tried, and how (30 December 2026)

Four words, never mixed: **real** (with the real program or device), **loopback** (real packets or this computer's own MIDI system, no other program), **made up**
(messages fed into Pulse by a test), **not tried**. **Nothing in this table is "real" yet.** A line that says a program "can" do something repeats its maker's description.

## Ways in and out
| Way | Into Pulse | Out of Pulse | Tried |
|---|---|---|---|
| MIDI notes, controls, program changes | Cues, faders, master, bank; anything else after "Learn" | Cue started; own messages for a cue | macOS: loopback through the computer's own MIDI system, 20 s, passed (below). Windows, Linux: made up |
| MIDI clock, start, stop, song position | Tempo and beat | Tempo, start, stop. Not the position in a song | As above |
| MIDI Timecode | Yes | The timeline, 24, 25 or 30 frames | macOS: loopback, both ways at once, 2 ms off (below). Otherwise made up |
| LTC (SMPTE sound) | Yes | No | Made up |
| OSC on this computer | Cues, master, blackout, tempo, slide, part of the service, learned addresses | Cue, master, blackout to 127.0.0.1 | Loopback |
| OSC from another computer | No, on purpose: OSC has no password | No | |
| HTTPS and WebSocket, paired | Cue, master, one light, blackout, status | Status when asked | Loopback |
| Keyboard | F2-F10, number block and free letters, each also with Shift | | Real key events in the test window on macOS: no; made-up events only |
| Ableton Link | No | No | |

## Programs and devices
| Program or device | How it would be connected | Tried |
|---|---|---|
| Any music program (Live, Logic, Reaper, Cubase, Pro Tools and others) | MIDI clock and notes over a virtual cable | Not tried with any of them |
| Pulse Studio | MIDI clock and timecode, or OSC `/pulse/pulse-studio/<event>` linked to a cue with "Learn". Whether Pulse Studio sends either was not checked here | Not tried |
| ProPresenter 7, OpenLP 3, FreeShow | Pulse asks which song and part is on | Pretended programs only |
| Any other presentation program | A MIDI note or OSC message it, or Companion, can send | Not tried |
| Bitfocus Companion | Generic OSC to port 9010; state back on port 9011 | OSC loopback; not with Companion |
| Stream Deck | The plug-in in `integrations`, or Companion | Plug-in with a pretended host; not with a Stream Deck |
| MIDI controllers with lit keys | Pulse sends note 36-45 of the running cue. Which note lights which key, and in which colour, differs by device | Not tried |

## What happens when something goes wrong
| Case | What Pulse does |
|---|---|
| MIDI port pulled out | Notices within about 2 s, says so, opens it again when it is back. Only a port a person had opened |
| Clock stops coming | After half a second Pulse goes on with its own tempo and shows it |
| Program sends Pulse's own message back | Left out for a quarter of a second: no circle |
| Pulse was busy and a GO waited longer than 1 s | Left out. A linked blackout is always done |
| The MIDI system itself hangs | Questions to it wait 4 s at most and then say so. During that time the windows, fades and effects stand still (not measured with output on): look for ports before a show, not in it |
| MIDI output hangs | It has a thread of its own: neither the console nor DMX waits. What does not fit is dropped and counted |
| Pulse follows a clock and should send one | It does not send: two programs would follow each other |
| A key is held down | One press is one action |
| Damaged profile | Left out by name; the others stay |

## While real output is on
Other programs can always black out. Everything else from outside (GO, faders, master, tempo) is **not done** until a person who may switch the output on ticks "Let other programs play
my lights", for this session only. Until now this was refused without a word; now it is counted and shown. Even then nobody outside can change single lights, switch the automatic, end a blackout or
switch output on. Signals linked on the Automation page and an incoming MIDI clock worked during output before, and still do.

## Measured: MIDI loopback on macOS, 30 December 2026
`python verify_midi_loopback.py --seconds 20`, two virtual ports of a second process, Mac mini M4. No controller, no other program, no light. One run.
A cue came out 68 ms after GO. Clock asked for 128 BPM: 128.02 BPM on average over 1,025 ticks; one tick is off by 3.9 ms on average, longest gap 29.3 ms (exact would be 19.5); from beat
to beat a listener reads 126.1 to 130.0 BPM. Notes came in, an echo was left out, and ports that disappeared were opened again.

**Again the same night, 10 s, with timecode:** 128.03 BPM, longest gap 24.2 ms, a cue 66 ms after GO. The timeline went out as 30-frame timecode for 4 s, 482 messages; read back by Pulse's receiver, and with the
1.75 frames the standard takes to say a time added, it was 2 ms beside the timeline. One run; no other program has followed it yet.

## A crash found by this check, and corrected
On macOS the list of MIDI ports was asked for on the thread of the windows. The driver (RtMidi) runs waiting window work during that question; when Pulse's own code was part of it, Python ended
the program at once. The crash report of 30 December 18:14 shows this. It can only happen at the moment somebody looks for or opens a MIDI port, and only by chance. **Every earlier version
makes the same call.** From now on one thread without windows asks the MIDI system (`midi_system.py`).
