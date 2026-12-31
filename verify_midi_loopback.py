"""MIDI through the real MIDI system of this computer, with two virtual ports of another process. Loopback: no controller, no other program, no light, no DMX.

  python verify_midi_loopback.py [--seconds 20]

Checks: a cue comes out as its messages; the clock has the right tempo and how even it is; notes come in; an echo stops; ports that go and come back.
Virtual ports exist on macOS and Linux only; on Windows a cable program such as loopMIDI would be needed, and this check says so and stops.
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
import tkinter as tk

from tk_pump import pump

IN, OUT = "Pulse check pads", "Pulse check desk"

CHILD = """
import sys, time, json, threading, mido
pads = mido.open_output(%r, virtual=True)
got = []
desk = mido.open_input(%r, virtual=True, callback=lambda m: got.append((time.monotonic(), m)))
print("ready", flush=True)
for line in sys.stdin:
    word = line.strip()
    if word == "note":
        pads.send(mido.Message("note_on", note=38, velocity=90))
    elif word == "echo":
        for _t, m in list(got):
            if m.type == "note_on": pads.send(m)
    elif word == "read":
        print(json.dumps([(t, m.type, m.frame_type * 16 + m.frame_value if m.type == "quarter_frame" else list(m.data) if m.type == "sysex" else getattr(m, "note", getattr(m, "program", None))) for t, m in got]), flush=True)
        got.clear()
    elif word == "end":
        break
pads.close(); desk.close()
""" % (IN, OUT)


class Other:
    def __init__(self):
        self.process = subprocess.Popen([sys.executable, "-B", "-c", CHILD], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        assert self.process.stdout.readline().strip() == "ready"

    def say(self, word):
        self.process.stdin.write(word + "\n")
        self.process.stdin.flush()

    def read(self):
        self.say("read")
        return json.loads(self.process.stdout.readline())

    def end(self):
        if self.process.poll() is None:
            self.say("end")
            self.process.wait(5)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=20)
    seconds = parser.parse_args().seconds
    if sys.platform == "win32":
        print("Not run: Windows has no virtual MIDI ports of its own")
        return 2
    folder = tempfile.TemporaryDirectory()
    os.environ["XDG_CONFIG_HOME"] = folder.name
    from enterprise_console import EnterpriseConsole
    from patch_engine import Fixture
    root = tk.Tk()
    app = EnterpriseConsole(root)
    failed = []

    def check(words, good, more=""):
        print(("ok      " if good else "FAILED  ") + words + (f": {more}" if more != "" else ""))
        if not good:
            failed.append(words)

    def run(for_seconds, true=lambda: False):
        end = time.monotonic() + for_seconds
        while time.monotonic() < end and not true():
            pump(root, .05)
            time.sleep(.002)
        return true()

    other = Other()
    try:
        app.patch.add(Fixture("One", 1, 1, 4, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}))
        app.cues = {(1, s): {"One": {"Red": 10 * s, "Green": 0, "Blue": 0}} for s in range(4)}
        app.sync.configure("Internal", 128, 0)
        desk = app.sync_desk
        there = [n for n in desk.out.devices() if OUT in n], [n for n in app.midi_input.devices() if IN in n]
        check("the ports of the other process are found", all(there), there)
        desk.out.change(port=there[0][0], channel=1, clock=True)
        app.sync_page["fields"](there[1][0], 0, 9010)
        opened = desk.connect()
        check("both open", len(opened) == 2 and not any(why for _w, why in opened), opened)
        run(2)
        other.read()
        started = time.monotonic()
        app.go_cue((1, 3))
        run(seconds)
        got = other.read()
        notes = [(k, n) for _t, k, n in got if k != "clock"]
        check("a cue comes out as its messages", notes == [("program_change", 0), ("note_on", 39)], notes)
        took = [t for t, k, _n in got if k == "note_on"]
        print(f"        {1000 * (took[0] - started):.0f} ms after GO" if took else "        no note")
        ticks = [t for t, k, _n in got if k == "clock"]
        gaps = [b - a for a, b in zip(ticks, ticks[1:])]
        bpm = 60 * (len(ticks) - 1) / (24 * (ticks[-1] - ticks[0]))
        check("the clock has the tempo of Pulse, 128", abs(bpm - 128) < .1, f"{bpm:.3f}")
        beats = [60 / (b - a) for a, b in zip(ticks[::24], ticks[24::24])]
        print(f"        {len(ticks)} ticks; a tick is off by {1000 * statistics.pstdev(gaps):.2f} ms on average, longest gap {1000 * max(gaps):.1f} ms (exact: {1000 * 60 / 24 / 128:.1f}); beat for beat {min(beats):.2f} to {max(beats):.2f} BPM")
        app.cue_stack = [(1, 0, 2.0), (1, 3, 5.0)]
        desk.out.change(code=True, code_rate=30)
        app.timeline_play()
        run(4)
        place, at = app.timeline_status()["position"], time.monotonic()
        app.timeline_stop()
        run(.5)
        codes = [(t, k, n) for t, k, n in other.read() if k in ("quarter_frame", "sysex")]
        from midi_input import MidiInput
        import mido
        reader, read = MidiInput(app.commands), None
        for t, k, n in codes:
            reader.accept(mido.Message("sysex", data=n) if k == "sysex" else mido.Message("quarter_frame", frame_type=n // 16, frame_value=n % 16), 1, t)
            read = (t, reader.timecode) if reader.timecode is not None and (read is None or read[1] != reader.timecode) else read
        off = read[1].seconds() + 1.75 / 30 - (place - (at - read[0])) if read else 99
        check("the timeline goes out as timecode and is read back at the right place", abs(off) < .07, f"{read[1] if read else 'nothing'}, {1000 * off:.0f} ms off, {len(codes)} messages")
        desk.out.change(code=False)
        app.active_cue = None
        app.transition = None
        other.say("note")
        check("a note comes in and plays its cue", run(3, lambda: app.active_cue == (1, 2)), app.active_cue)
        run(.5)
        other.read()
        count = app.cues_started
        app.go_cue((1, 1))
        run(.12)
        other.say("echo")
        run(1.5)
        check("a program that sends everything back starts no circle", app.cues_started == count + 1 and app.midi_input.echoes >= 1, f"{app.midi_input.echoes} echo left out")
        other.end()
        check("ports that are gone are noticed", run(8, lambda: desk.out.sender is None and desk.midi_lost), desk.out.words)
        other = Other()
        check("and opened again when they are back", run(8, lambda: desk.out.sender is not None and not desk.midi_lost), desk.out.words)
        run(1)
        got = [(k, n) for _t, k, n in other.read() if k != "clock"]
        check("the running cue is shown again", ("note_on", 37) in got, got)
        other.say("note")
        check("and notes come in again", run(3, lambda: app.active_cue == (1, 2)), app.active_cue)
    finally:
        other.end()
        app.quit()
        folder.cleanup()
    print("FAILED: " + "; ".join(failed) if failed else "MIDI loopback check passed (virtual ports on this computer; no controller, program or light)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
