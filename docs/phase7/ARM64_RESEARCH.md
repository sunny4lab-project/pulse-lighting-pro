# Raspberry Pi and other ARM64 computers: what would work

27 December 2026. **Research only: Pulse was not built or run on any of these.** Package facts were read from the Python package index that day
(names of the published files), the rest from the sources at the end.

## In short
| Computer | Pulse today | Judgement |
|---|---|---|
| Mac with Apple chip (ARM64) | Built, tested in simulation, church's Mac | Supported |
| Raspberry Pi 5 or 4, 64-bit system | No installer | **Possible as a DMX player and controller**, without the 3D stage on the graphics chip. Needs a build and a real test |
| Raspberry Pi, 32-bit system | No | Not worthwhile: numpy and others have no ready files |
| Linux on ARM64 servers or laptops | No installer | As the Pi, by the same build |
| Windows on ARM | No installer | The ordinary Windows version may run through Windows' own translation; not tried. MIDI (python-rtmidi) has no ARM file |

## The parts (64-bit ARM Linux)
| Part | Version looked at | Ready file | Meaning |
|---|---|---|---|
| numpy, pillow, cryptography, cffi, jiter, pydantic-core, websockets | 2.5.5, 13.0.0, 51.0.1, 2.1.1, 0.21.0, 2.50.5, 17.4 | yes, Python 3.12 and 3.13 | Large rigs, pictures, sign-in, remote control |
| glcontext | 3.3.0 | yes | see graphics |
| moderngl | 5.13.0 | **none for ARM64 Linux** | Must be compiled, or left out |
| python-rtmidi | 1.5.8 | yes up to 3.12, **none for 3.13** | MIDI: compile on 3.13 |
| sounddevice | 0.5.6 | plain Python; the system's PortAudio is needed (`libportaudio2`) | Sound input |
| pyserial, mido, pypdf, anthropic | | plain Python | USB DMX, MIDI files, manuals, optional AI |
| PyInstaller | 6.22.3 | yes | Makes the program; it must run on an ARM64 computer, not on this Mac |

Raspberry Pi OS now follows Debian 13, whose Python is 3.13; that decides about python-rtmidi. A program made with PyInstaller brings its own Python, so 3.12
could be used for the build.

## The graphics chip is the real limit
Pulse's 3D stage asks for OpenGL 3.3 (`gpu_stage.py`, `gpu_crowd.py`). The Pi's driver (Mesa V3D) offers desktop OpenGL 3.1 and OpenGL ES 3.1. So the 3D stage
would not open and Pulse would draw outlines, as it does today without a graphics card. To change that the drawing programs would have to be written for
OpenGL ES as well. The new 3D room runs in the browser (WebGL), which the Pi's OpenGL ES can carry; how fast is unknown.

## DMX timing
- `output_scheduling.py` raises the output thread's priority on macOS and Windows only. On Linux it stays ordinary, so a busy Pi could send late frames. Raising it
  needs a system permission (`rtprio`), which an installer could ask for. **To be done before any use with lights.**
- Every interface has a sender of its own (`output_lanes`), which suits the Pi's four processors as far as Python's lock lets it.
- Capacity on a Pi: **unknown**. `measure_capacity.py` answers it in some minutes. No figure is promised here.
- Interfaces: ENTTEC-type USB widgets are ordinary serial ports there; the user must belong to the group `dialout`.
- Memory: Pulse with 1,024 simulated lights took about 150 MB on GitHub's Linux computer. `memory_watch.py` works on the Pi's way of telling it.

## What it would take
1. `packaging/linux.sh` writes "amd64" into the package; it must take the computer's own kind. A small change.
2. Building on an ARM64 Linux: a Pi of one's own, or GitHub's ARM64 computers, which count against the plan's minutes. **Not started: hosted builds that may cost
   money need the owner's word.**
3. The tests and `measure_capacity.py` there, then an hour (`measure_endurance.py`), then supervised with one spare light.

**Recommendation:** not now. A Pi 5 is interesting later as a small spare controller that takes over when the main computer fails. That needs a second, tested
way to hand over, not only a build.

## Sources
- Package index: `https://pypi.org/pypi/<name>/json`
- Mesa, V3D driver: https://docs.mesa3d.org/drivers/v3d.html
- Igalia on OpenGL 3.1 for the Pi (2023): https://indico.freedesktop.org/event/4/contributions/197/attachments/141/203/on_going_challenges_in_the_raspberry_pi_driver_stack.pdf
- Debian 13, what is new: https://www.debian.org/releases/trixie/release-notes/whats-new.en.html
- Raspberry Pi OS on Debian 13: https://www.raspberrypi.com/news/trixie-the-new-version-of-raspberry-pi-os/
- GitHub's ARM64 computers for private projects: https://github.blog/changelog/2026-01-29-arm64-standard-runners-are-now-available-in-private-repositories
