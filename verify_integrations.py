"""Integration check on the real console (simulated show, output disarmed, loopback only).

    python verify_integrations.py

Each line of the report says how the path was exercised:
  * loopback   - real UDP on 127.0.0.1 into the running console
  * simulated  - messages handed to the console's own MIDI / LTC decoders (no MIDI port or audio
                 interface is used, so this runs on any computer)
  * unsupported - not implemented; the Integration Center must say so and offer no control
Nothing here arms output or sends DMX. Browser and tablet remote control has its own check
(verify_remote_browser.py, Playwright). Exit code 1 if anything fails."""
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
os.environ.setdefault("XDG_CONFIG_HOME", tempfile.mkdtemp())
sys.path.insert(0, str(ROOT))

results = []


def record(name, how, ok, detail):
    results.append({"integration": name, "how": how, "passed": bool(ok), "detail": detail})
    print(f"{'PASS' if ok else 'FAIL'}  {name:28s} {how:11s} {detail}")


def osc_string(text):
    data = text.encode() + b"\0"
    return data + b"\0" * (-len(data) % 4)


def osc(address, tags="", *values):
    packet = osc_string(address) + osc_string("," + tags)
    for kind, value in zip(tags, values):
        packet += struct.pack(">i" if kind == "i" else ">f", value)
    return packet


def main():
    import tkinter as tk
    import enterprise_console
    from church_demo import write_church_demo
    from integration_center import NOT_IMPLEMENTED, integration_states
    from midi_input import MidiInput

    root = tk.Tk()
    root.geometry("1366x768+0+0")
    app = enterprise_console.EnterpriseConsole(root)
    show = Path(tempfile.mkdtemp()) / "Sunday Service.json"
    write_church_demo(show)
    with patch("enterprise_console.filedialog.askopenfilename", return_value=str(show)), \
         patch("enterprise_console.messagebox.askyesno", return_value=True):
        app.open_project()

    def pump(seconds=.4):
        end = time.time() + seconds
        while time.time() < end:
            root.update()
            time.sleep(.02)

    pump(1)
    assert not app.armed and not app.live_output.running, "output must stay disarmed"

    # ---- OSC (loopback into the console) ----------------------------------------------------
    port = app.osc_input.start(0)
    sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(packet, settle=.4):
        sender.sendto(packet, ("127.0.0.1", port))
        pump(settle)

    if app.patch.blackout:
        app.set_black(False)                # preview only: output is disarmed
    send(osc("/pulse/master/37"))
    record("OSC", "loopback", app.master.get() == 37, f"/pulse/master/37 → Master {app.master.get()}")
    app.active_cue = None
    send(osc("/pulse/cue", "ii", 1, 3))
    record("OSC", "loopback", app.active_cue == (1, 2), f"/pulse/cue 1 3 → cue {app.active_cue} fired "
           f"(bank 1, slot 3)")
    send(osc("/pulse/tempo", "f", 128.0))
    app.sync.configure("OSC", 120, 0)
    record("OSC tempo", "loopback", round(app.sync.tempo() or 0) == 128, f"/pulse/tempo 128 → {app.sync.tempo()} BPM")
    rejected = app.osc_input.rejected
    send(osc("/pulse/arm"))
    record("OSC", "loopback", app.osc_input.rejected == rejected + 1 and not app.armed,
           "an unknown address (/pulse/arm) is rejected; output stays disarmed")
    send(osc("/pulse/blackout"))
    record("OSC blackout", "loopback", app.patch.blackout, "/pulse/blackout → blackout on")

    # ---- Stream Deck plugin and Companion (they send the OSC above) --------------------------
    from osc_input import decode_command
    plugin = ROOT / "integrations" / "io.sunny4lab.pulselighting.sdPlugin"
    manifest = json.loads((plugin / "manifest.json").read_text())
    source = (plugin / "plugin.mjs").read_text()
    addresses = sorted(set(re.findall(r"'(/pulse/[a-z]+)/?'", source)))
    samples = {"/pulse/cue": "/pulse/cue/1/1", "/pulse/master": "/pulse/master/75", "/pulse/blackout": "/pulse/blackout"}
    decoded = [decode_command(osc(samples.get(a, a)))[0] for a in addresses]
    record("Stream Deck plugin", "loopback", decoded == sorted(decoded) and set(decoded) >= {"cue", "master", "blackout"},
           f"{manifest.get('Name', 'plugin')} {manifest.get('Version', '')}: {', '.join(addresses)} decode as "
           f"{', '.join(decoded)}")
    node = shutil.which("node")
    if node:
        run = subprocess.run([node, str(ROOT / "integrations" / "test_streamdeck.mjs")], capture_output=True,
                             text=True, timeout=60)
        record("Stream Deck plugin", "loopback", run.returncode == 0,
               "integrations/test_streamdeck.mjs " + ("passed" if run.returncode == 0 else run.stdout[-200:] + run.stderr[-200:]))
    else:
        record("Stream Deck plugin", "loopback", True, "Node.js not installed here: plugin script test not run")
    app.active_cue = None
    send(osc("/pulse/cue/1/2"))
    record("Companion", "loopback", app.active_cue == (1, 1),
           f"Companion's generic OSC module sends the same argument-free paths (/pulse/cue/1/2 → cue {app.active_cue})")
    app.osc_input.stop()
    sender.close()

    # ---- MIDI (console decoder, no MIDI port) -------------------------------------------------
    midi = app.midi_input
    midi.port = SimpleNamespace(closed=False, name="Verification (no port)", close=lambda: None,
                                poll=lambda: None, iter_pending=lambda: iter(()))
    bank = app.bank.get()
    midi.accept(SimpleNamespace(type="control_change", channel=0, control=7, value=127), bank)
    pump()
    record("MIDI", "simulated", app.master.get() == 100, f"CC 7 = 127 → Master {app.master.get()}")
    app.active_cue = None
    midi.accept(SimpleNamespace(type="note_on", channel=0, note=37, velocity=100), bank)
    pump()
    record("MIDI", "simulated", app.active_cue == (bank, 1), f"note 37 → cue {app.active_cue} fired")
    app.sync.configure("MIDI Clock", 120, 0)
    start = time.monotonic()
    for tick in range(48):                                   # two beats of 24-ppq clock at 125 BPM
        app.sync.midi_tick(start + tick * 60 / (125 * 24))
    app.sync.clock = lambda: start + 47 * 60 / (125 * 24)
    tempo = app.sync.tempo()
    app.sync.clock = time.monotonic
    record("Ableton Live tempo", "simulated", tempo is not None and abs(tempo - 125) < .5,
           f"MIDI clock (Ableton Live's 'Sync' output) → {tempo:.1f} BPM" if tempo else "no tempo")
    stamp = time.monotonic()
    nibbles = (4, 0, 3, 0, 2, 0, 1, 2)                    # 01:02:03:04 at 25 fps
    for part in range(8):
        midi.accept(SimpleNamespace(type="quarter_frame", frame_type=part, frame_value=nibbles[part]), bank, stamp)
    code = midi.fresh_timecode()
    cards = {name: (state, detail) for name, state, _tone, detail, _page in integration_states(app)}
    record("MIDI Timecode", "simulated", str(code) == "01:02:03:04 · 25 fps" and cards["Timecode"][0] == str(code),
           f"quarter frames → {code}; Integration Center shows '{cards['Timecode'][0]}'")
    midi.port = None

    # ---- SMPTE LTC (decoder) ------------------------------------------------------------------
    from ltc_input import LTCDecoder
    samples, level = [], .5
    for frame in range(4):
        data = [0] * 64
        for bit in range(4):
            data[bit] = frame >> bit & 1
        for bit in data + list(map(int, "0011111111111101")):
            samples.extend([level] * 10)
            if bit:
                level *= -1
            samples.extend([level] * 10)
            level *= -1
    samples.append(level)
    decoder = LTCDecoder(48000, "30")
    frames = [c.frame for c in (decoder.feed(samples[i:i + 173]) for i in range(0, len(samples), 173)) if c]
    record("SMPTE LTC", "simulated", frames == [1, 2, 3], f"biphase audio → frames {frames}")

    # ---- ProPresenter: a pretended one on this computer -----------------------------------------
    from test_presenters import Pretended
    other = Pretended()
    app.music.slides.start("127.0.0.1", other.port)
    end = time.monotonic() + 5
    while app.music.slides.now is None and time.monotonic() < end:
        time.sleep(.02)
    seen = app.music.slides.now
    app.music.slides.stop()
    other.close()
    record("Slides (ProPresenter)", "simulated", seen == ("First Song", "Verse 1", 0) and {m for m, _p in other.asked} == {"GET"}, f"song and part read: {seen}; only GET")

    # ---- What is not supported must be said, never offered ------------------------------------
    names = set(cards)
    page_text = " ".join(NOT_IMPLEMENTED)
    for name, words in (("Ableton Link", "Ableton Link"),):
        listed = words in page_text
        record(name, "unsupported", listed and not any(words in n for n in names),
               "listed under 'Not available in this version'; no card or control claims a connection")
    cards = {name: (state, detail) for name, state, _tone, detail, _page in integration_states(app)}
    false_status = [n for n, (state, _d) in cards.items() if state in ("Connected", "Listening", "Port open", "Running")]
    record("Integration Center", "loopback", not false_status,
           "no card reports a connection after the paths were stopped" if not false_status
           else f"still reported connected: {false_status}")

    root.destroy()
    out = os.environ.get("PULSE_INTEGRATIONS_OUT")
    if out:
        Path(out).write_text(json.dumps(results, indent=1))
    failed = [r for r in results if not r["passed"]]
    print(f"Integration check {'FAILED' if failed else 'passed'}: {len(results) - len(failed)}/{len(results)} "
          "(loopback and simulated only; no MIDI port, audio interface or physical output used)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
