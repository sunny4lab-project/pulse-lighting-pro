"""Plays a real service show through a mock ENTTEC and reads every DMX byte it would have sent.

    python verify_service_show.py SHOW.json [PROFILE_DIR]

The show is copied; the transport is the mock widget of verify_hardware_output.py (no serial port, no network, no RDM).
Checks, on the bytes of every frame from Output ON to Output OFF:
  * blackout first: Output ON sends no light;
  * each cue arrives at exactly its stored values (cues with effects: at them while the effects are held off), its fade
    never jumps, and blackout in the middle of its fade is dark in the next frame;
  * channels no control drives (reset, built-in programs, speed, unassigned) keep one value for the whole run, and slots
    outside the patch stay 0;
  * one fixture, one group, grand master, override and Release, palettes, a stored position used by one cue only;
  * the interface unplugged and plugged in again: it comes back in blackout.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify_hardware_output as vho
from verify_service_rehearsal import load_real_show

DRIVEN = {"Dimmer", "Red", "Green", "Blue", "White", "Pan", "PanFine", "Tilt", "TiltFine", "Zoom"}


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def main(show, profiles=None):
    if profiles:
        import shutil
        shutil.copytree(profiles, os.path.join(vho.CONFIG, "PulseLightingPro", "fixture_profiles"), dirs_exist_ok=True)
    rig = vho.Rig(8)
    app, root = rig.app, rig.root
    frames = []
    original = vho.MockWidget.write

    def write(widget, data):
        done = original(widget, data)
        if data[1] == 6:
            frames.append((time.monotonic(), bytes(data[5:517])))
        return done
    vho.MockWidget.write = write
    load_real_show(rig, show)
    patch = app.patch
    names = sorted(patch.fixtures, key=lambda n: patch.fixtures[n].address)
    slot = lambda n, a: patch.fixtures[n].address + patch.fixtures[n].channels[a] - 2
    order = sorted(app.cues)
    held = {slot(n, a): (n, a) for n in names for a in patch.fixtures[n].channels if a not in DRIVEN}
    used = {patch.fixtures[n].address - 1 + i for n in names for i in range(patch.fixtures[n].footprint)}

    def now(seconds=.12):
        rig.run(seconds)
        return frames[-1][1]

    def light(data):
        return {n: data[slot(n, "Dimmer")] for n in names}

    def expect(key, data, skip=()):
        for n in names:
            for attribute, value in app.cues[key][n].items():
                if attribute in patch.fixtures[n].channels and attribute not in skip:
                    sent = data[slot(n, attribute)]
                    require(sent == value, f"cue {app.cue_names.get(key, key)}: {n} {attribute} sent {sent}, stored {value}")

    # Output ON, still dark ------------------------------------------------------------------------------------
    app.set_black(True)
    release = app.set_black
    app.set_black = lambda value, **kw: release(True) if value is False else release(value, **kw)
    rig.start()                                              # opens in blackout; its own release is held back here
    app.set_black = release
    require(app.live_output.running and frames, "Output did not start")
    require(not any(any(light(data).values()) for _t, data in frames), "Light was sent before blackout was released")
    print(f"Output ON in blackout: {len(frames)} frames, no light ({len(names)} fixtures, addresses "
          f"{', '.join(str(patch.fixtures[n].address) for n in names)})")
    app.set_black(False)
    now(.3)                                                  # releasing blackout shows the stored look at once: not a fade

    # Every cue: fade, arrival, blackout in mid-fade --------------------------------------------------------------
    for key in order:
        fade = float(app.cue_timing.get(key, {}).get("fade_in") or 0)
        layers = app.cue_effects.get(key) or []
        first = len(frames)
        app.go_cue(key)
        rig.run(fade + .3)
        steps = [max(abs(b[slot(n, a)] - c[slot(n, a)]) for n in names for a in ("Dimmer", "Red", "Green", "Blue", "White"))
                 for (_t, b), (_u, c) in zip(frames[first:], frames[first + 1:])]
        if layers:
            saved = [dict(state=layer.state, bypass=layer.bypass) for layer in app.effects.layers]
            for layer in app.effects.layers:
                layer.bypass = True
            waited = time.monotonic() + max(layer.fade_out for layer in app.effects.layers) + 2
            while any(layer.amount > 0 for layer in app.effects.layers):
                require(time.monotonic() < waited, f"{app.cue_names.get(key)}: effects did not leave")
                rig.run(.1)
            expect(key, now())
            for layer, old in zip(app.effects.layers, saved):
                layer.bypass = old["bypass"]
        else:
            waited = time.monotonic() + 10                   # effects of the cue before it fade out with that cue
            while any(layer.amount > 0 for layer in app.effects.layers):
                require(time.monotonic() < waited, f"{app.cue_names.get(key)}: the last cue's effects did not leave")
                rig.run(.1)
            expect(key, now())
            limit = 255 / max(1, fade * 25) * 2.5 + 14
            require(max(steps) <= limit or order.index(key) and app.cue_effects.get(order[order.index(key) - 1]),
                    f"{app.cue_names.get(key)} jumped by {max(steps)} in one frame (fade {fade} s)")
        # Blackout half way through the next change
        following = order[(order.index(key) + 1) % len(order)]
        app.go_cue(following)
        rig.run(min(.8, float(app.cue_timing.get(following, {}).get("fade_in") or 1) / 2))
        at = time.monotonic()
        app.set_black(True)
        rig.run(.4)
        after = [(t - at, data) for t, data in frames if t > at + .045]
        lit = [(round(dt * 1000), n) for dt, data in after for n, value in light(data).items() if value]
        require(after and not lit, f"Light after blackout in the fade to {app.cue_names.get(following)}: {lit[:3]}")
        app.set_black(False)
        app.go_cue(key)
        rig.run(fade + .2)
        print(f"  {app.cue_names.get(key, key):<20} fade {fade:g} s, exact on {len(names)} fixtures"
              + (f", {len(layers)} effect layer(s)" if layers else "") + "; blackout in the next fade: dark")

    def released():
        """Release fades back over the cue's own fade time."""
        app.release_overrides()
        rig.run(max(float(app.cue_timing[steady][k]) for k in ("fade_in", "fade_out")) + .3)
        return now()

    # One fixture, a group, the master -------------------------------------------------------------------------
    steady = next(k for k in order if not app.cue_effects.get(k) and app.cues[k][names[0]]["Dimmer"] > 100)
    app.go_cue(steady)
    rig.run(float(app.cue_timing[steady]["fade_in"]) + 1.4)
    before = now()
    app.programmer_selected.set(True)
    app.choose_programmer_fixture(names[2])
    wanted = {"Red": 10, "Green": 20, "Blue": 30, "White": 40, "Dimmer": 200}
    app.program_attributes(wanted)
    data = now(.3)
    require(all(data[slot(names[2], a)] == v for a, v in wanted.items()), "RGBW on one fixture is not exact")
    require(all(data[slot(n, a)] == before[slot(n, a)] for n in names if n != names[2]
                for a in patch.fixtures[n].channels), "Changing one fixture changed another")
    app.go_cue(steady)
    rig.run(float(app.cue_timing[steady]["fade_in"]) + .3)
    require(now()[slot(names[2], "Red")] == 10, "GO dropped a value set by hand")
    require(released()[slot(names[2], "Red")] == app.cues[steady][names[2]]["Red"], "Release did not return the cue's value")
    print("One fixture: RGBW and dimmer exact, no other changed; the hand-set value survived GO, Release gave the cue back")
    groups = sorted({patch.fixtures[n].group for n in names})
    app.group_masters[groups[0]] = 0
    lights = light(now(.3))
    require(all((lights[n] == 0) == (patch.fixtures[n].group == groups[0]) for n in names), "Group master reached the wrong heads")
    app.group_masters[groups[0]] = 100
    app.master.set(50)
    lights = light(now(.3))
    require(all(abs(lights[n] - app.cues[steady][n]["Dimmer"] / 2) <= 1 for n in names), f"Grand master 50 %: {lights}")
    app.master.set(100)
    print(f"Group master '{groups[0]}' darkened only its heads; grand master 50 % halved all")

    # A slider touched while a cue fades: it holds, and everything else finishes the fade --------------------------
    other = next(k for k in order if k != steady and not app.cue_effects.get(k) and app.cues[k] != app.cues[steady])
    app.go_cue(other)
    rig.run(float(app.cue_timing[other]["fade_in"]) / 3)
    app.program_attributes({"Red": 77}, names=[names[0]])
    rig.run(float(app.cue_timing[other]["fade_in"]) + .4)
    data = now()
    require(data[slot(names[0], "Red")] == 77, "The touched value did not hold")
    for n in names:
        for a in ("Dimmer", "Green", "Blue", "White") + (("Red",) if n != names[0] else ()):
            require(data[slot(n, a)] == app.cues[other][n][a], f"{n} {a} stopped part way when a slider was touched")
    app.go_cue(steady)
    released()
    print("A slider touched during a fade held its value; every other value finished the fade")

    # Palettes, and a position stored for one cue ---------------------------------------------------------------
    for category, palettes in app.palettes.items():
        if category == "Position":
            continue
        for name in palettes:
            app.program_palette(category, name)
            data = now(.1)
            for n in names:
                for a, v in palettes[name][n].items():
                    require(data[slot(n, a)] == v, f"palette {name}: {n} {a}")
    released()
    print(f"Palettes: {', '.join(f'{len(p)} {c.lower()}' for c, p in app.palettes.items()) or 'none'}, exact on every head")
    if "Pan" in patch.fixtures[names[0]].channels:
        from programmer import capture_palette
        app.set_selection(names)
        app.program_attributes({"Pan": 40000, "Tilt": 30000})
        app.palettes.setdefault("Position", {})["Check"] = capture_palette("Position", patch, names)
        released()
        require(app.program_palette("Position", "Check"), "A stored position could not be recalled")
        data = now(.4)
        aim = data[slot(names[0], "Pan")] * 256 + (data[slot(names[0], "PanFine")] if "PanFine" in patch.fixtures[names[0]].channels else 0)
        require(abs(aim - 40000) <= 256, f"Recalled aim {aim}")
        others = {k: {n: dict(v) for n, v in cue.items()} for k, cue in app.cues.items() if k != steady}
        app.bank.set(steady[0])
        app.store(steady[1])
        require(app.cues[steady][names[0]]["Pan"] == data[slot(names[0], "Pan")], "The cue did not take the position")
        require(all(app.cues[k] == v for k, v in others.items()), "Storing a position in one cue changed another")
        print("A position palette stored, recalled (16 bit) and recorded into one cue; the other cues did not change")

    # USB unplugged and back --------------------------------------------------------------------------------------
    widget = rig.hardware.widgets["mock-enttec"]
    widget.unplugged, rig.hardware.plugged = True, False
    rig.run(2.0)
    require(app.patch.blackout, "Unplugging must hold blackout")
    count = len(frames)
    widget.unplugged, rig.hardware.plugged = False, True
    rig.run(4.0)
    require(app.live_output.running and len(frames) > count, "Output did not come back after replugging")
    require(app.patch.blackout and not any(any(light(d).values()) for _t, d in frames[count:]), "Light came back by itself")
    print("USB unplugged and replugged: output returned by itself, dark until the operator releases blackout")
    app.set_black(True)
    rig.run(.3)
    app.live_output.stop()

    # The whole run ---------------------------------------------------------------------------------------------
    moved = {held[i]: sorted({data[i] for _t, data in frames}) for i in held if len({data[i] for _t, data in frames}) > 1}
    require(not moved, f"A channel nothing should drive changed: {dict(list(moved.items())[:4])}")
    stray = [i + 1 for i in range(512) if i not in used and any(data[i] for _t, data in frames)]
    require(not stray, f"Values outside the patch: {stray[:6]}")
    values = {a: sorted({frames[0][1][slot(n, a)] for n in names}) for a in patch.fixtures[names[0]].channels if a not in DRIVEN}
    print(f"All {len(frames)} frames: {len(held)} undriven channels never changed {values}; "
          f"{512 - len(used)} slots outside the patch stayed 0")
    print("Service show check passed (simulated: mock ENTTEC, no physical output)")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    try:
        main(*sys.argv[1:3])
    except AssertionError:
        import traceback
        traceback.print_exc()
        sys.stdout.flush()
        os._exit(1)
