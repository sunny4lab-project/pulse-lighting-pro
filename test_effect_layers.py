import json
import unittest
from types import SimpleNamespace

from effect_layers import (FADE, LIBRARY, SHAPES, EffectEngine, EffectLayer, fixture_slots, preset_settings)
from lighting_state import resolve_app
from patch_engine import Fixture, Patch

HEAD = {"Pan": 1, "PanFine": 2, "Tilt": 3, "TiltFine": 4, "Dimmer": 5, "Red": 6, "Green": 7, "Blue": 8, "Reset": 9}


class Var:
    def __init__(self, value): self.value = value
    def get(self): return self.value
    def set(self, value): self.value = value


def rig(count=8, group="Heads"):
    patch = Patch()
    for i in range(count):
        patch.add(Fixture(f"H{i + 1}", 1, 1 + i * 9, 9, dict(HEAD), group))
    patch.blackout = False
    app = SimpleNamespace(patch=patch, pattern=Var("Static"), effect_rate=Var(.5), effect_depth=Var(32),
                          effect_spread=Var(360), effect_phase=Var(0), preview_effect_name=None,
                          effect_start=1000.0, effects=EffectEngine())
    return app


def run(app, seconds, names=None, step=.05, start=0.0):
    """Resolve at increasing times (effects fade in over FADE); return the last state."""
    t, state = start, None
    seconds += start
    while t <= seconds + 1e-9:
        state = resolve_app(app, {n: 200 for n in app.patch.fixtures}, t, names=names)
        t += step
    return state


class LayerTests(unittest.TestCase):
    def test_library_covers_every_shape_and_presets_validate(self):
        shapes = {s for group in SHAPES.values() for s in group}
        self.assertEqual(set(LIBRARY), shapes)
        for shape, settings in LIBRARY.items():
            EffectLayer(id=1, shape=shape, **settings).validate()
        self.assertEqual(len(shapes), 17)

    def test_movement_colour_and_intensity_run_together(self):
        app = rig()
        names = sorted(app.patch.fixtures)
        app.effects.add("Circle", names, depth=40, rate=.5)
        app.effects.add("Rainbow", names, rate=.25, spread=360)
        app.effects.add("Pulse", names, rate=1, depth=50, phase=90)
        state = run(app, FADE + .5)
        moved = {v["Pan"] for v, _l, _c in state.values()}
        colours = {(v["Red"], v["Green"], v["Blue"]) for v, _l, _c in state.values()}
        levels = {level for _v, level, _c in state.values()}
        self.assertGreater(len(moved), 1)
        self.assertGreater(len(colours), 4)                  # rainbow spread across 8 heads
        self.assertTrue(all(100 <= level <= 200 for level in levels))
        self.assertTrue(all(v["Reset"] == 0 for v, _l, _c in state.values()))   # untouched channel

    def test_separate_groups_and_overlap_rules(self):
        app = rig()
        names = sorted(app.patch.fixtures, key=lambda n: int(n[1:]))
        left, right = names[:4], names[4:]
        a = app.effects.add("Alternate Colors", left, colors=((255, 0, 0), (0, 0, 255)), rate=0, depth=100,
                            grouping="Odd/Even", offset=180)
        b = app.effects.add("Color Chase", right, rate=0, depth=100)
        c = app.effects.add("Rainbow", names[3:5], rate=0, depth=100, spread=0)   # overlaps both
        state = run(app, FADE + .1)
        self.assertEqual(state["H1"][0]["Red"], 255)          # left only: alternate colours
        self.assertEqual(state["H2"][0]["Blue"], 255)         # odd/even offset 180: second colour
        rainbow = (state["H4"][0]["Red"], state["H4"][0]["Green"], state["H4"][0]["Blue"])
        self.assertEqual(rainbow, (state["H5"][0]["Red"], state["H5"][0]["Green"], state["H5"][0]["Blue"]))
        overlaps = app.effects.overlaps(app.patch)
        self.assertEqual({(x, y) for x, y, _k, _n in overlaps}, {(a.id, c.id), (b.id, c.id)})
        # movement offsets add instead of replacing
        one = rig(); n1 = sorted(one.patch.fixtures)[:1]
        one.effects.add("Sweep", n1, rate=0, phase=90, depth=20, spread=0)
        single = run(one, FADE + .1, names=n1)["H1"][0]["Pan"]
        one.effects.add("Sweep", n1, rate=0, phase=90, depth=20, spread=0)
        double = run(one, FADE + .1, names=n1, start=2)["H1"][0]["Pan"]
        self.assertAlmostEqual(double - 128, 2 * (single - 128), delta=1)
        # intensity factors multiply
        dim = rig(); first = sorted(dim.patch.fixtures)[:1]
        dim.effects.add("Pulse", first, rate=0, phase=180, depth=50, spread=0)    # trough: x0.5
        dim.effects.add("Pulse", first, rate=0, phase=180, depth=50, spread=0)
        self.assertEqual(run(dim, FADE + .1, names=first)["H1"][1], 50)            # 200 x .5 x .5            # 200 * .5 * .5

    def test_selection_order_direction_grouping_drive_the_chase(self):
        def lit_sequence(order, **settings):
            app = rig(4)
            app.effects.add("Intensity Chase", order, rate=1, spread=360, **settings)
            run(app, FADE + .1)                                     # faded in
            seen = []
            for k in range(40):
                t = FADE + .125 + k * .05                           # sample between step edges
                state = resolve_app(app, {n: 200 for n in app.patch.fixtures}, t)
                lit = tuple(sorted(n for n, (_v, level, _c) in state.items() if level > 150))
                if lit and (not seen or seen[-1] != lit):
                    seen.append(lit)
            return seen
        forward = lit_sequence(["H1", "H2", "H3", "H4"])
        picked = lit_sequence(["H3", "H1", "H4", "H2"])          # selection order changes the chase
        reverse = lit_sequence(["H1", "H2", "H3", "H4"], direction="Reverse")
        self.assertEqual([s[0] for s in forward[:4]], self.rotate(["H1", "H2", "H3", "H4"], forward[0][0]))
        self.assertEqual([s[0] for s in picked[:4]], self.rotate(["H3", "H1", "H4", "H2"], picked[0][0]))
        self.assertEqual([s[0] for s in reverse[:4]], self.rotate(["H4", "H3", "H2", "H1"], reverse[0][0]))
        mirror = lit_sequence(["H1", "H2", "H3", "H4"], grouping="Mirror")
        self.assertIn(("H1", "H4"), mirror)                       # symmetrical pairs light together
        self.assertIn(("H2", "H3"), mirror)
        self.assertEqual(fixture_slots(5, "Odd/Even"), [(0, 3, 0), (0, 3, 1), (1, 3, 0), (1, 3, 1), (2, 3, 0)])

    @staticmethod
    def rotate(order, first):
        i = order.index(first)
        return order[i:] + order[:i]

    def test_fades_live_edits_pause_and_bypass_never_jump(self):
        app = rig(1)
        layer = app.effects.add("Sweep", ["H1"], rate=0, phase=90, depth=40, spread=0)
        pan = lambda t: resolve_app(app, {"H1": 200}, t)["H1"][0]["Pan"]
        values = [pan(t / 20) for t in range(0, 41)]           # 0 .. 2 s
        self.assertEqual(values[0], 128)
        self.assertTrue(all(abs(b - a) <= 6 for a, b in zip(values, values[1:])))   # smooth fade-in
        full = values[-1]
        app.effects.update(layer.id, depth=100)                 # live edit: glides, no jump
        after = [pan(2 + t / 20) for t in range(1, 41)]
        self.assertTrue(all(abs(b - a) <= 10 for a, b in zip([full] + after, after)))
        self.assertGreater(after[-1], full)
        app.effects.update(layer.id, rate=0)
        app.effects.pause(layer.id)
        held = pan(5)
        self.assertEqual(pan(5.5), held)                        # paused: look held
        app.effects.pause(layer.id)                             # resume
        app.effects.toggle_bypass(layer.id)
        fading = [pan(5.5 + t / 20) for t in range(1, 41)]
        self.assertEqual(fading[-1], 128)                       # bypass faded out, not snapped
        self.assertTrue(all(abs(b - a) <= 10 for a, b in zip([held] + fading, fading)))
        app.effects.toggle_bypass(layer.id)
        app.effects.stop(layer.id)
        self.assertEqual(app.effects.get(layer.id).state, "stopped")
        with self.assertRaises(ValueError):
            app.effects.update(layer.id, depth=500)
        self.assertEqual(app.effects.get(layer.id).depth, 100)  # rejected edit left it unchanged

    def test_rate_change_keeps_phase(self):
        app = rig(1)
        layer = app.effects.add("Circle", ["H1"], rate=.5, depth=50)
        run(app, 3)
        before = app.effects.get(layer.id).cycles
        app.effects.update(layer.id, rate=5)
        resolve_app(app, {"H1": 200}, 3.0)                      # same instant: no jump
        self.assertAlmostEqual(app.effects.get(layer.id).cycles, before, places=6)

    def test_blackout_wins_and_timing_runs_on(self):
        app = rig(2)
        app.effects.add("Pulse", list(app.patch.fixtures), rate=1, depth=100)
        app.effects.add("Rainbow", list(app.patch.fixtures), rate=1)
        run(app, 2)
        app.patch.blackout = True
        state = resolve_app(app, {n: 0 for n in app.patch.fixtures}, 2.5)
        self.assertTrue(all(level == 0 for _v, level, _c in state.values()))
        self.assertTrue(all(v["Red"] == 0 and v["Green"] == 0 for v, _l, _c in state.values()))
        self.assertGreater(app.effects.layers[0].cycles, 2)

    def test_persistence_round_trip_presets_and_old_shows(self):
        app = rig()
        app.effects.add("Wave", ["H2", "H1"], name="Chorus waves", rate=.3, direction="Bounce",
                        grouping="Mirror", spread=180)
        app.effects.add("Color Wave", group="Heads", colors=((1, 2, 3), (4, 5, 6)))
        data = json.loads(json.dumps(app.effects.to_data()))
        engine = EffectEngine()
        engine.load(data)
        self.assertEqual(engine.to_data(), data)
        self.assertEqual(engine.layers[0].targets, ("H2", "H1"))
        self.assertEqual(engine.add("Pulse").id, 3)             # ids continue after loading
        preset = preset_settings(engine.layers[0])
        self.assertNotIn("targets", preset)
        self.assertEqual(preset["direction"], "Bounce")
        engine.load([])                                         # a show saved before layers
        self.assertEqual(engine.layers, [])
        self.assertEqual(engine.add("Pulse").id, 4)             # ids are never reused (cues refer to them)
        with self.assertRaises(ValueError):
            engine.load([{"id": 1, "shape": "Teleport"}])


if __name__ == "__main__":
    unittest.main()


class PresetLibraryTests(unittest.TestCase):
    def test_save_recall_and_reject(self):
        import tempfile
        from pathlib import Path
        from effect_layers import delete_preset, load_presets, preset_layer_settings, save_preset
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "effect-presets.json"
            layer = EffectLayer(id=4, shape="Color Wave", targets=("H1",), rate=.7, depth=80,
                                colors=((10, 20, 30), (40, 50, 60))).validate()
            self.assertEqual(save_preset("  Warm   waves ", layer, path), "Warm waves")
            with self.assertRaises(ValueError):
                save_preset("Rainbow", layer, path)
            presets = load_presets(path)
            settings = preset_layer_settings("Warm waves", presets)
            self.assertEqual((settings["shape"], settings["rate"], settings["name"]), ("Color Wave", .7, "Warm waves"))
            engine = EffectEngine()
            recalled = engine.add(targets=("H2", "H3"), **settings)
            self.assertEqual(recalled.colors, ((10, 20, 30), (40, 50, 60)))
            self.assertEqual(preset_layer_settings("Pulse")["shape"], "Pulse")
            path.write_text('{"Broken": {"shape": "Teleport"}, "Ok": {"shape": "Pulse"}}')
            self.assertEqual(list(load_presets(path)), ["Ok"])
            delete_preset("Ok", path)
            self.assertEqual(load_presets(path), {})


class ShapeConsistencyTests(unittest.TestCase):
    def test_layer_movement_matches_the_programmer_effect_shapes(self):
        from effect_layers import movement
        from show_engine import movement_positions
        for shape in ("Circle", "Figure eight", "Wave", "Sweep"):
            layer = EffectLayer(id=1, shape=shape)
            for u in (0, .13, .5, .77):
                (x, y), = movement_positions(1, u, shape, 1, 127, 0, 0)
                dx, dy = movement(layer, u, 0, 1)
                self.assertAlmostEqual(dx * 127, x - 128, delta=.51)
                self.assertAlmostEqual(dy * 127, y - 128, delta=.51)
        fan = EffectLayer(id=1, shape="Fan")
        for position in range(4):
            (x, _y), = movement_positions(1, 0, "Fan", 1, 127, 360, 0, start=position, total=4)
            self.assertAlmostEqual(movement(fan, 0, position, 4)[0] * 127, x - 128, delta=.51)


class AnimatingTests(unittest.TestCase):
    def test_animating_follows_running_and_fading_layers(self):
        engine = EffectEngine()
        self.assertFalse(engine.animating)
        layer = engine.add("Pulse", ["H1"])
        self.assertTrue(engine.animating)
        engine.stop(layer.id)
        engine.step(0); engine.step(.5)
        self.assertFalse(engine.animating)          # never faded in, stopped
        engine.start(layer.id)
        engine.step(1.0)
        engine.toggle_bypass(layer.id)
        self.assertTrue(engine.animating)           # bypassed but still fading out
        engine.step(3.0)
        self.assertFalse(engine.animating)


class RecallTests(unittest.TestCase):
    def test_cue_recall_crossfades_between_effect_sets(self):
        engine = EffectEngine()
        circle = engine.add("Circle", ["H1"], rate=1)
        chase = engine.add("Color Chase", ["H1", "H2"])
        engine.step(0); engine.step(2)                          # both running at full
        cue_a = engine.to_data()
        engine.update(circle.id, rate=.25, depth=10)            # cue B: slower circle, pulse, no chase
        pulse = engine.add("Pulse", ["H2"])
        cue_b = [item for item in engine.to_data() if item["id"] != chase.id]
        engine.load(cue_a, keep_runtime=True)
        engine.step(3)
        phase = engine.get(circle.id).cycles
        engine.recall(cue_b, fade_in=2.0, fade_out=.5)
        self.assertEqual([l.id for l in engine.layers], [circle.id, pulse.id, chase.id])
        self.assertEqual(engine.get(circle.id).cycles, phase)  # same layer: phase kept
        self.assertEqual(engine.get(pulse.id).amount, 0)        # new layer starts dark
        self.assertTrue(engine.get(chase.id).ending)
        self.assertEqual([item["id"] for item in engine.to_data()], [circle.id, pulse.id])
        engine.step(3.25)
        self.assertAlmostEqual(engine.get(chase.id).amount, .5) # 0.25 of 0.5 s fade-out
        self.assertAlmostEqual(engine.get(pulse.id).amount, .125)
        self.assertGreater(engine.get(circle.id).shown["depth"], 10)   # depth gliding down
        engine.step(3.6)
        self.assertIsNone(engine.get(chase.id))                 # faded out, removed
        engine.step(4.5); engine.step(5.5)                      # steps are capped at 1 s each
        self.assertEqual(engine.get(pulse.id).amount, 1.0)
        self.assertEqual(engine.get(circle.id).shown["depth"], 10)
        engine.recall([], fade_in=0, fade_out=0)                # a cue with no effects, instant
        engine.step(5.6)
        self.assertEqual(engine.layers, [])

    def test_programmer_source_targets_capable_fixtures(self):
        patch = Patch()
        patch.add(Fixture("Head", 1, 1, 9, dict(HEAD)))
        patch.add(Fixture("Par", 1, 20, 4, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}))
        engine = EffectEngine()
        move = engine.add("Circle", source="programmer")
        tint = engine.add("Random", source="programmer")
        self.assertEqual(engine.targets_of(move, patch), ["Head"])
        self.assertEqual(engine.targets_of(tint, patch), ["Head", "Par"])
        with self.assertRaises(ValueError):
            engine.add("Pulse", source="osc")
