"""A made-up mixed installation to look at and to test with: 8 moving heads, 4 LED bars, RGBA and RGBW PARs, white front lights.

    python mixed_demo.py OUT.json [--one-colour-bars]

The lights and addresses are invented (no real stage), so the show is marked simulation-only: it can never drive lights.
--one-colour-bars: the bars in a mode with one shared colour, as the service version uses them."""
import os
import sys


def bar(segments):
    import fixture_pixels as fp
    channels = {fp.pixel_name(n + 1, c): 3 * n + i + 1 for n in range(segments) for i, c in enumerate(("Red", "Green", "Blue"))}
    return fp.complete(channels), 3 * segments


HEAD = {"Pan": 1, "PanFine": 2, "Tilt": 3, "TiltFine": 4, "Dimmer": 5, "Strobe": 6, "Red": 7, "Green": 8, "Blue": 9, "White": 10, "Zoom": 11, "Reset (ch 12)": 12}
RGBA = {"Red": 1, "Green": 2, "Blue": 3, "Amber": 4, "Dimmer": 0}
RGBW = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4, "White": 5, "Strobe": 6}
FRONT = {"Dimmer": 1}
SCENES = (    # name, colour of heads and bars, wash colour, dimmer %, front light %, fade, effects (shape, on, settings)
    ("Walk in", "#ffb070", "#ff9a30", 40, 30, 4, ()),
    ("Blue gradient on the bars", "#2040ff", "#2040ff", 70, 20, 3, (("Gradient", "bars", dict(rate=0.0, depth=100, spread=180, colors=((0, 40, 255), (0, 220, 255)))),)),
    ("Rainbow through heads and bars", "#ff00ff", "#4020ff", 90, 20, 2, (("Rainbow", "colour", dict(rate=.1, depth=100, spread=360)),)),
    ("Colour wave, mirrored", "#ff008c", "#5a2bd8", 90, 20, 2, (("Color Wave", "colour", dict(rate=.15, depth=100, spread=360, grouping="Mirror", colors=((255, 0, 140), (0, 80, 255)))),)),
    ("Chase, to and fro", "#30a0ff", "#30a0ff", 100, 0, 2, (("Intensity Chase", "bars", dict(rate=.4, depth=100, spread=360, direction="Bounce")), ("Wave", "heads", dict(rate=.15, depth=15, spread=360)))),
    ("Every other segment", "#ff4000", "#ff4000", 90, 0, 2, (("Alternate Colors", "bars", dict(rate=.3, depth=100, colors=((255, 60, 0), (0, 120, 255)))),)),
    ("Breathing violet", "#5a2bd8", "#5a2bd8", 60, 10, 5, (("Pulse", "colour", dict(rate=.07, depth=25, spread=0)),)),
    ("Speaker", "#fff2e0", "#fff2e0", 60, 100, 3, ()),
)


def make(out, segments=True):
    import tkinter as tk
    from enterprise_console import EnterpriseConsole
    from patch_engine import Fixture
    from service_template import _look, look_values, validate_look
    root = tk.Tk()
    root.withdraw()
    app = EnterpriseConsole(root)
    patch = app.patch
    patch.fixtures.clear()
    patch.levels.clear()
    bar_map = bar(8) if segments else ({"Red": 1, "Green": 2, "Blue": 3, "Dimmer": 0}, 3)
    universe, address = 1, 1
    for group, count, (channels, size) in (("Moving heads", 8, (HEAD, 12)), ("LED bars", 4, bar_map), ("RGBA PARs", 4, (RGBA, 4)), ("RGBW PARs", 4, (RGBW, 6)),
                                           ("Front lights", 4, (FRONT, 1))):
        if group == "LED bars":
            universe, address = 2, 1                           # the bars on a line of their own
        for i in range(count):
            patch.add(Fixture(f"{group[:-1]} {i + 1}", universe, address, size, dict(channels), group))
            address += size
    from stage_layout import place_fixture_batch
    app.positions.clear()
    for group in dict.fromkeys(f.group for f in patch.fixtures.values()):
        app.positions.update(place_fixture_batch([n for n, f in patch.fixtures.items() if f.group == group], group, app.positions))
    of = lambda *groups: [n for n, f in patch.fixtures.items() if f.group in groups]
    on = {"bars": of("LED bars"), "heads": of("Moving heads"), "colour": of("Moving heads", "LED bars")}
    base = {n: dict(v) for n, v in patch.levels.items()}
    for held in (app.cues, app.cue_names, app.cue_timing, app.cue_effects):
        held.clear()
    app.cue_stack[:] = []
    for index, (name, colour, wash, level, front, fade, effects) in enumerate(SCENES):
        for n, f in patch.fixtures.items():
            look = validate_look(_look(name, None if f.group == "Front lights" else wash if "PAR" in f.group else colour, front if f.group == "Front lights" else level))
            patch.levels[n] = {**base[n], **look_values(look, base[n])}
        app.effects.load([])
        for shape, where, settings in effects:
            if shape == "Gradient" and not segments:            # the service version has no Gradient: its slow, still neighbour
                shape = "Color Wave"
            extra = {"pixels": True} if segments and where != "heads" else {}
            app.effects.add(shape, on[where], name=f"{name} · {shape}", **settings, **extra)
        key = (1 + index // 10, index % 10)
        app._record_cue(*key)
        app.cue_names[key] = name
        app.cue_timing[key] = {"fade_in": float(fade), "fade_out": float(fade), "delay": 0.0, "follow": None}
    app.effects.load([])
    app.active_cue = None
    app.show_name.set("Mixed demonstration")
    patch.simulation_only = True
    app.set_black(True)
    app.write_project(out, backup=False)
    root.destroy()


if __name__ == "__main__":
    sys.path.insert(0, os.environ.get("PULSE_SOURCE", os.path.dirname(os.path.abspath(__file__))))
    make(os.path.abspath(sys.argv[1]), "--one-colour-bars" not in sys.argv)
