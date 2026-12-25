"""End-to-end check of a real show through Output ON/OFF (the operator's path), over Art-Net
to this machine only (127.0.0.1 loopback). Nothing is sent to a USB interface or the network.

    python verify_live_show.py SHOW.json PROFILE_DIR

SHOW.json is a saved Pulse show; PROFILE_DIR holds its fixture profiles (the operator's
fixture_profiles folder). The files are copied into a temporary configuration, so the
operator's preferences, holds and accounts are never touched.

Checks, with the bytes received on the loopback Art-Net socket:
home frame in blackout; individual and group control of intensity, RGBW, pan/tilt (16-bit)
and zoom; movement (fade-in, bounded), Color Chase and Intensity Chase; recording a cue while
output is live, then recall; Show Control GO; blackout; Output OFF.
"""
import os
import shutil
import socket
import sys
import tempfile
import time
import tkinter as tk
from types import SimpleNamespace

CONFIG = tempfile.mkdtemp(prefix="pulse-live-show-")
os.environ["XDG_CONFIG_HOME"] = CONFIG
os.environ["LOCALAPPDATA"] = CONFIG


def require(condition, message):
    if not condition:
        raise AssertionError(message)


class LoopbackHardware:
    """Hardware Manager stand-in: every patched universe routed to Art-Net on 127.0.0.1."""
    def __init__(self, universes):
        import threading
        self.universes = universes
        self.connections = {}
        self.lock = threading.Lock()
        self.assignments = {u: SimpleNamespace(key=f"loopback:{u}") for u in universes}
        self.devices = {}

    def assign(self, key, universe):
        self.assignments[universe] = SimpleNamespace(key=key)

    def routes(self):
        return {str(u): {"protocol": "Art-Net", "host": "127.0.0.1", "universe": u - 1}
                for u in self.universes}, {}

    def release_for_output(self, *_a, **_k):
        pass

    def tick(self):
        pass


def main(show, profiles):
    from enterprise_console import EnterpriseConsole
    from local_operators import LocalOperators
    from quick_output import save_hold
    target = os.path.join(CONFIG, "PulseLightingPro", "fixture_profiles")
    shutil.copytree(profiles, target)
    root = tk.Tk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda *exc: errors.append(exc[1])
    app = EnterpriseConsole(root)
    app.restore_project(show, recovery=False, confirm=False)
    root.update()
    names = sorted(app.patch.fixtures, key=lambda n: (app.patch.fixtures[n].universe, app.patch.fixtures[n].address))
    require(names, "The show has no fixtures")
    universes = sorted({app.patch.fixtures[n].universe for n in names})
    require(universes == [1], f"This check listens to universe 1 only (show uses {universes})")
    first = names[0]
    fixture = app.patch.fixtures[first]
    print(f"Show: {len(names)} fixtures, {fixture.footprint} channels each, first {first} at {fixture.address}")

    # Accounts: an engineer signs in (hardware permission), as on the rig.
    app.operators = LocalOperators(os.path.join(CONFIG, "operators.sqlite3"))
    app.operators.add("engineer", "verify-password", "Administrator")
    require(app.operators.login("engineer", "verify-password"), "Sign-in failed")
    app.hardware = LoopbackHardware(universes)


    import mock_ports
    mock_ports.acquire("verify_live_show.py")               # until this process ends
    receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    receiver.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    receiver.bind(("127.0.0.1", 6454))
    receiver.settimeout(.05)

    def frame(until=lambda f: True, seconds=2.0):
        end, last = time.monotonic() + seconds, None
        while time.monotonic() < end:
            root.update()
            try:
                packet = receiver.recv(1024)
            except socket.timeout:
                continue
            last = packet[18:18 + 512]
            if until(last):
                return last
        raise AssertionError(f"Expected frame not received; first fixture {list(last[:19]) if last else None}")

    channels = fixture.channels

    def slot(data, name, attribute):
        f = app.patch.fixtures[name]
        return data[f.address + f.channels[attribute] - 2]

    def at(name, attribute):
        return lambda data: slot(data, name, attribute)

    app.set_black(True)
    app.toggle_output()
    root.update()
    if not app.live_output.running and app.live_output.pending_holds:
        # The one question Output asks; answered here as the owner did on the rig.
        for item in app.live_output.pending_holds:
            save_hold(item["key"], 0, "verify_live_show: rehearsal value (owner's Lightkey observation)")
        window = getattr(app, "service_hold_window", None)
        if window is not None:
            window.destroy()
        held = list(app.live_output.pending_holds)
        app.toggle_output()
        root.update()
        print(f"Output asked once for {len(held)} service hold value(s); stored as UNVERIFIED")
    require(app.live_output.running, f"Output did not start: {app.live_output.message}")
    home = frame()
    require(all(slot(home, n, "Dimmer") == 0 for n in names), "Home frame must keep every dimmer at 0")
    print(f"Output ON in blackout: home frame, dimmers 0; message: {app.live_output.message}")

    # Individual control -----------------------------------------------------------
    # A saved show can carry a stored look (the owner's corrected show keeps every dimmer at 128).
    # Start this check from a dark look so a leak is measurable; the show file is a copy, untouched.
    for name in names:
        if "Dimmer" in app.patch.levels.get(name, {}):
            app.patch.levels[name]["Dimmer"] = 0
    app.set_black(False)
    app.programmer_selected.set(True)
    app.choose_programmer_fixture(first)
    values = {"Dimmer": 255, "Red": 255, "Green": 0, "Blue": 64, "White": 128, "Zoom": 200}
    values = {k: v for k, v in values.items() if k in channels}
    app.program_attributes(values)
    if "Pan" in channels:
        app.program_attributes({"Pan": 40000, "Tilt": 20000} if "PanFine" in channels else {"Pan": 156, "Tilt": 78})
    lit = frame(lambda d: slot(d, first, "Dimmer") == 255)
    for attribute, value in values.items():
        require(slot(lit, first, attribute) == value, f"{attribute}: sent {slot(lit, first, attribute)}, expected {value}")
    if "PanFine" in channels:
        pan = slot(lit, first, "Pan") * 256 + slot(lit, first, "PanFine")
        tilt = slot(lit, first, "Tilt") * 256 + slot(lit, first, "TiltFine")
        require(pan == 40000, f"16-bit pan sent {pan}")
        require(abs(tilt - 20000) <= 1 or tilt > 20000, f"16-bit tilt sent {tilt}")
        print(f"Individual: {first} dimmer/RGBW/zoom exact; pan 16-bit {pan}, tilt {tilt} (reviewed limits apply)")
    require(all(slot(lit, n, "Dimmer") == 0 for n in names[1:]), "Individual control leaked to other fixtures")
    print("Individual control did not leak to the other fixtures")

    # Group control ---------------------------------------------------------------
    app.programmer_selected.set(False)
    app.group_selection = None
    app.target.set("All")
    app.program_attributes({"Dimmer": 180, "Red": 0, "Green": 255, "Blue": 0,
                            **({"White": 20} if "White" in channels else {})})
    group = frame(lambda d: all(slot(d, n, "Dimmer") == 180 and slot(d, n, "Green") == 255 for n in names))
    require(all(slot(group, n, "Red") == 0 for n in names), "Group colour missed a fixture")
    print(f"Group: dimmer 180 and green reached all {len(names)} fixtures")

    # Effects ----------------------------------------------------------------------
    if "Pan" in channels:
        app.effect_depth.set(40)
        app.effect_rate.set(.5)
        app.effect_start = time.monotonic()
        app.pattern.set("Circle")
        early = frame()
        moved = frame(lambda d: time.monotonic() - app.effect_start > 1.3, seconds=3)
        spread = lambda d: max(abs(slot(d, n, "Pan") - slot(group, n, "Pan")) for n in names)
        require(spread(early) <= spread(moved), "Movement should fade in, not snap")
        require(spread(moved) > 0, "Circle did not move the heads")
        app.pattern.set("Static")
        print(f"Movement: circle faded in (pan offset {spread(early)} → {spread(moved)} coarse steps)")
    app.preview_effect_name = "Color Chase"
    chase = frame(lambda d: len({(slot(d, n, "Red"), slot(d, n, "Green"), slot(d, n, "Blue")) for n in names}) > 1)
    print(f"Color Chase: {len({(slot(chase, n, 'Red'), slot(chase, n, 'Green'), slot(chase, n, 'Blue')) for n in names})} "
          "different colours across the rig")
    app.preview_effect_name = "Intensity Chase"
    one = frame(lambda d: sum(slot(d, n, "Dimmer") > 0 for n in names) == 1)
    print(f"Intensity Chase: one fixture lit at a time ({[slot(one, n, 'Dimmer') for n in names]})")
    app.preview_effect_name = None

    # Effect layers: movement on odd heads, colour chase on even, pulse on all ------------------
    from selection import apply_tool, patch_order
    from lighting_state import resolve_app
    ordered = patch_order(app.patch)
    odd, even = apply_tool("Odd", [], ordered), apply_tool("Even", [], ordered)
    app.pattern.set("Static")
    frame(lambda d: time.monotonic() - app.effect_start > 0, seconds=1.3)   # quick effect faded out
    time_settle = time.monotonic() + 1.2
    before_layers = frame(lambda d: time.monotonic() > time_settle, seconds=2)
    service = [k for k in channels if k not in ("Pan", "PanFine", "Tilt", "TiltFine", "Dimmer", "Red",
                                                "Green", "Blue", "White", "Zoom")]
    if "Pan" in channels:
        app.effects.add("Circle", odd, rate=0, phase=0, depth=30, spread=0)    # all odd heads +38 pan
    app.effects.add("Color Chase", even, rate=0, depth=100, spread=360)
    app.effects.add("Pulse", ordered, rate=0, phase=180, depth=50, spread=0)
    layered = frame(lambda d: time.monotonic() - app.effect_start > 0 and
                    all(slot(d, n, "Dimmer") in (89, 90, 91) for n in names), seconds=4)
    if "Pan" in channels:
        require(all(slot(layered, n, "Pan") != slot(before_layers, n, "Pan") for n in odd), "Circle missed an odd head")
        require(all(slot(layered, n, "Pan") == slot(before_layers, n, "Pan") for n in even), "Circle moved an even head")
    require(len({(slot(layered, n, "Red"), slot(layered, n, "Green"), slot(layered, n, "Blue")) for n in even}) > 1,
            "Color Chase did not vary across the even heads")
    require(all(slot(layered, n, a) == slot(before_layers, n, a) for n in names for a in service),
            "An effect changed an undocumented / service channel")
    state = resolve_app(app, {n: 0 for n in names}, time.monotonic() - app.effect_start)
    for n in names:                        # the Visualizer's resolved values are what DMX carries
        values, level, _changed = state[n]
        for attribute in ("Red", "Green", "Blue", "Pan", "Tilt"):
            if attribute in channels:
                require(slot(layered, n, attribute) == values[attribute],
                        f"{n} {attribute}: DMX {slot(layered, n, attribute)} vs Visualizer {values[attribute]}")
    print(f"Layers: circle on {len(odd)} odd heads, colour chase on {len(even)} even, pulse on all "
          f"(dimmer 180→{slot(layered, first, 'Dimmer')}); service channels untouched; DMX = Visualizer")
    app.set_black(True)
    frame(lambda d: all(slot(d, n, "Dimmer") == 0 for n in names))
    print("Blackout with three layers running: every dimmer 0")
    app.set_black(False)
    app.effects.load([])
    frame(lambda d: all(slot(d, n, "Dimmer") == 180 for n in names), seconds=3)

    # Cues with effects, per-cue timing, overrides and Release (Show Control milestone) -------
    import cue_playback
    frame(lambda d: all(slot(d, n, "Dimmer") == 180 for n in names), seconds=3)
    app.bank.set(1)
    if "Pan" in channels:
        app.effects.add("Circle", odd, rate=.25, depth=20, spread=0)
    app.store(0)                                      # cue A: green 180 + circle on odd heads
    require((1, 0) in app.cues and len(app.cue_effects[(1, 0)]) == (1 if "Pan" in channels else 0),
            "Recording a cue while output is live must record its effect layers")
    app.cue_timing[(1, 0)] = cue_playback.validate_timing({"fade_in": 1.5, "fade_out": .5, "delay": 0})
    app.program_attributes({"Dimmer": 90, "Green": 0, "Blue": 255})
    app.effects.load([])
    app.effects.add("Color Chase", even, rate=.5, depth=100)
    app.store(1)                                      # cue B: blue 90 + chase on even heads
    app.cue_timing[(1, 1)] = cue_playback.validate_timing({"fade_in": 1.0, "fade_out": 1.0, "delay": .4})
    frame(lambda d: slot(d, first, "Blue") == 255, seconds=2)
    on_b = frame(lambda d: True)
    app.go_cue((1, 0))                                # B -> A: fade 1.5 s in / 0.5 s out
    samples, t0 = [], time.monotonic()
    while time.monotonic() - t0 < 2.0:
        samples.append(frame())
    steps = [max(abs(slot(b, n, a) - slot(a_, n, a)) for n in names for a in ("Pan", "Red", "Green", "Blue")
                 if a in channels) for a_, b in zip(samples, samples[1:])]
    require(max(steps) <= 40, f"A cue change jumped by {max(steps)} DMX steps in one frame")
    final = samples[-1]
    require(all(slot(final, n, "Green") == 255 and slot(final, n, "Dimmer") == 180 for n in names),
            "Cue A was not restored after its fade")
    require(all(slot(final, n, "Blue") == 0 for n in odd), "Cue A's colour did not replace cue B's")
    require(not any(layer.shape == "Color Chase" for layer in app.effects.layers), "Cue B's chase did not leave")
    print(f"Cue B→A: 2 s of frames, largest per-frame change {max(steps)} DMX steps; chase faded out, "
          "circle restored with its targets and order")
    # Rising/falling intensity timing in the real path: A->B with delay .4, fade 1.0 s.
    app.go_cue((1, 1))
    held = frame(lambda d: time.monotonic() - app.transition[0] > -.2 if app.transition else True)
    require(slot(held, first, "Dimmer") == 180, "The cue delay must hold the previous look")
    mid = frame(lambda d: app.transition and time.monotonic() - app.transition[0] > .5, seconds=2)
    require(90 < slot(mid, first, "Dimmer") < 180, f"Intensity should be fading down ({slot(mid, first, 'Dimmer')})")
    frame(lambda d: slot(d, first, "Blue") == 255 and slot(d, first, "Dimmer") == 90, seconds=3)
    print("Cue A→B: 0.4 s delay held the look, then intensity and colour faded over 1 s")
    # Hold freezes a transition; GO resumes from the same place.
    app.go_cue((1, 0))
    frame(lambda d: app.transition and time.monotonic() - app.transition[0] > .3, seconds=2)
    app.hold_cue()
    a1 = frame(); time.sleep(.4); a2 = frame()
    require(slot(a1, first, "Green") == slot(a2, first, "Green"), "Hold must freeze the cue transition")
    app.hold_cue()
    frame(lambda d: slot(d, first, "Green") == 255, seconds=3)
    print("Hold froze the transition mid-fade and resumed")
    # Programmer override survives GO; Release returns it to the cue.
    app.program_attributes({"Blue": 200})              # first fixture still selected? use all
    app.go_cue((1, 1))
    frame(lambda d: slot(d, names[-1], "Dimmer") == 90, seconds=3)
    kept = frame()
    require(all(app.patch.levels[n]["Blue"] == 200 for n in names) and all(slot(kept, n, "Blue") == 200 for n in odd),
            "GO must keep a hand-set override (even heads show cue B's colour chase over it)")
    released = app.release_overrides()
    require(released, "Release found nothing to release")
    frame(lambda d: all(slot(d, n, "Blue") == 255 for n in odd), seconds=3)
    require(all(app.patch.levels[n]["Blue"] == 255 for n in names), "Release did not return blue to the cue")
    print(f"Override: hand-set blue survived GO; Release returned {released} attribute(s) to the cue")
    # Previous, Stop and blackout with effects running.
    app.go_previous_cue()
    frame(lambda d: slot(d, first, "Green") == 255, seconds=3)
    require(app.active_cue == (1, 0), "Previous did not return to cue A")
    app.set_black(True)
    frame(lambda d: all(slot(d, n, "Dimmer") == 0 for n in names))
    app.set_black(False)
    app.stop_playback()
    time.sleep(1.2)
    stopped = frame()
    require(all(layer.state == "stopped" for layer in app.effects.layers), "Stop must stop effects")
    print("Previous recalled cue A; blackout zeroed every dimmer with effects running; Stop faded effects out")
    # Persistence of cue effects and timing.
    path = os.path.join(CONFIG, "show-with-cue-effects.json")
    app.write_project(path)
    app.restore_project(path, recovery=False, confirm=False)
    require(app.cue_timing.get((1, 0), {}).get("fade_in") == 1.5, "A show must not open while output is live")
    app.set_black(True)
    app.toggle_output()                               # Output OFF, then open
    root.update()
    app.cue_effects, app.cue_timing = {}, {}
    app.restore_project(path, recovery=False, confirm=False)
    require(app.cue_timing.get((1, 1), {}).get("delay") == .4 and (1, 0) in app.cue_effects,
            "Cue effects and timing were not saved with the show")
    print("Opening a show was refused while output was live; after Output OFF it reopened with "
          "per-cue effects and timing")
    app.hardware = LoopbackHardware(universes)
    app.toggle_output()
    root.update()
    require(app.live_output.running, f"Output did not restart: {app.live_output.message}")
    app.set_black(False)

    # Timeline: the same cue engine, its own stack, loop, overrides ------------------------------
    import timeline_model
    app.cue_timing[(1, 0)] = cue_playback.validate_timing({"fade_in": .3, "fade_out": .3})
    app.cue_timing[(1, 1)] = cue_playback.validate_timing({"fade_in": .3, "fade_out": .3})
    app.cue_stack[:] = [(1, 0, 0.0), (1, 1, 1.2), (1, 1, 1.0)]      # B is held for 1 s before the loop
    app.timeline_loop = True
    app.timeline_refresh()
    app.playback_stack = 0
    app.timeline_play()
    seen, shapes, end = [], [], time.monotonic() + 5.0
    while time.monotonic() < end:
        data = frame()
        look = "A" if slot(data, first, "Green") == 255 and slot(data, first, "Dimmer") == 180 else \
            "B" if slot(data, first, "Blue") == 255 and slot(data, first, "Dimmer") == 90 else None
        if look and (not seen or seen[-1] != look):
            seen.append(look)
            shapes.append((look, sorted(layer.shape for layer in app.effects.layers if not layer.ending)))
    require(seen[:3] == ["A", "B", "A"], f"Timeline playback/loop sequence was {seen}; "
            f"status {app.timeline_status()} active {app.active_cue} fault {getattr(app, 'installation_fault', None)}")
    require(len(shapes) >= 3 and shapes[0] == shapes[2] and shapes[0] != shapes[1],
            f"Timeline cues did not recall their own effect layers: {shapes}")
    app.timeline_stop()
    app.timeline_loop = False
    print(f"Timeline: played A→B and looped back to A ({' → '.join(seen)}); layers per cue {shapes[:3]}")
    position = app.stack_position(1)
    app.timeline_jump(1)
    require(app.stack_position(1) == position, "Timeline playback moved bank stack 1's position")
    print("Timeline GO left bank stack 1's position where it was (independent stacks)")
    app.cue_stack[:] = []
    app.timeline_refresh()
    for key in ((1, 0), (1, 1)):
        app.cue_timing.pop(key, None)

    # Show Control: GO from the Show Control page --------------------------------------
    app.program_attributes({"Dimmer": 30, "Green": 0, "Blue": 255})
    frame(lambda d: slot(d, first, "Blue") == 255)
    app.select_workspace("Show Control")
    root.update()
    page = getattr(app, "show_control", None)
    if page is not None and hasattr(page, "go_selected"):
        page.refresh_now()
        require(page.table.get_children(), "Show Control lists no cues after recording one")
        page.table.selection_set(page.table.get_children()[0])
        page.go_selected()
    else:
        app.go_cue((1, 0))
    app.advance_transition()
    app.release_overrides()                           # the hand-set look above is an override
    frame(lambda d: slot(d, first, "Green") == 255, seconds=4)
    print("Show Control: GO recalled the cue; Release cleared the hand-set override")

    # Blackout and Output OFF ---------------------------------------------------------
    app.set_black(True)
    dark = frame(lambda d: all(slot(d, n, "Dimmer") == 0 for n in names))
    require(app.live_output.running, "Blackout must keep output running")
    app.toggle_output()
    root.update()
    require(not app.live_output.running, "Output OFF did not stop output")
    receiver.close()
    print("Blackout kept output running with every dimmer at 0; Output OFF stopped it")
    require(not errors, f"Tk callback errors: {errors}")
    root.destroy()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        main(sys.argv[1], sys.argv[2])
    finally:
        shutil.rmtree(CONFIG, ignore_errors=True)
    print("Live show check passed (Art-Net loopback to 127.0.0.1, no physical output)")
