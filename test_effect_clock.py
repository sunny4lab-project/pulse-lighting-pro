import math
import unittest
from types import SimpleNamespace

from lighting_state import (CHASE_COLORS, MOVEMENT_FADE, EffectClock, color_effect, intensity_effect,
                            resolve_app)
from patch_engine import Fixture, Patch


class Var:
    def __init__(self, value): self.value = value
    def get(self): return self.value
    def set(self, value): self.value = value


def rig(count=4):
    patch = Patch()
    for i in range(count):
        patch.add(Fixture(f"H{i + 1}", 1, 1 + i * 19, 6,
                          {"Pan": 1, "Tilt": 2, "Dimmer": 3, "Red": 4, "Green": 5, "Blue": 6}, "Heads"))
    patch.blackout = False
    app = SimpleNamespace(patch=patch, pattern=Var("Static"), effect_rate=Var(.5), effect_depth=Var(64),
                          effect_spread=Var(360), effect_phase=Var(0), preview_effect_name=None)
    return app


class EffectClockTests(unittest.TestCase):
    def test_rate_change_keeps_phase_continuous(self):
        clock = EffectClock()
        clock.step(0, "Circle", .5)
        before, _, _ = clock.step(4.0, "Circle", .5)
        after, _, _ = clock.step(4.0, "Circle", 5.0)       # operator turns the rate up
        self.assertAlmostEqual(before, after)               # old formula jumped from 2 to 20 cycles
        later, _, _ = clock.step(4.1, "Circle", 5.0)
        self.assertAlmostEqual(later - after, .5)

    def test_movement_fades_in_and_out_instead_of_snapping(self):
        app = rig()
        app.pattern.set("Static")
        resolve_app(app, {}, 10.0)
        app.pattern.set("Sweep")
        start = resolve_app(app, {}, 10.0)
        self.assertTrue(all(values["Pan"] == 128 for values, _l, _c in start.values()))   # no jump
        half = resolve_app(app, {}, 10.0 + MOVEMENT_FADE / 2)
        full = resolve_app(app, {}, 10.0 + MOVEMENT_FADE * 3)
        offset = lambda state: max(abs(values["Pan"] - 128) for values, _l, _c in state.values())
        self.assertLess(offset(half), offset(full) + 1)
        self.assertLessEqual(offset(half), 64 * .5 + 1)
        app.pattern.set("Static")
        stopping = resolve_app(app, {}, 10.0 + MOVEMENT_FADE * 3 + .1)
        self.assertGreater(offset(stopping), 0)            # still fading out, not snapped home
        home = resolve_app(app, {}, 10.0 + MOVEMENT_FADE * 5)
        self.assertEqual(offset(home), 0)

    def test_pattern_change_fades_through_centre(self):
        clock = EffectClock()
        clock.step(0, "Circle", 1)
        clock.step(5, "Circle", 1)
        _c, shown, amount = clock.step(5.5, "Figure eight", 1)
        self.assertEqual(shown, "Circle")
        self.assertAlmostEqual(amount, .5)
        _c, shown, amount = clock.step(6.0, "Figure eight", 1)
        _c, shown, amount = clock.step(6.5, "Figure eight", 1)
        self.assertEqual(shown, "Figure eight")
        self.assertAlmostEqual(amount, .5)

    def test_restart_fades_in_from_effect_start(self):
        clock = EffectClock()
        clock.step(9, "Circle", 1)
        _c, _s, amount = clock.step(.4, "Circle", 1)        # effect_start was reset
        self.assertAlmostEqual(amount, .4)

    def test_effect_start_reset_restarts_even_moments_after_the_last_sample(self):
        app = rig()
        app.effect_start = 100.0
        resolve_app(app, {}, .5)                            # sampled at 0.5 s, Static
        app.effect_start = 100.1                            # an effect is started
        app.pattern.set("Circle")
        moved = resolve_app(app, {}, .4)                    # 0.4 s into the new effect
        self.assertTrue(any(values["Pan"] != 128 for values, _l, _c in moved.values()))

    def test_color_chase_steps_through_colours_across_fixtures(self):
        first = [tuple(color_effect("Color Chase", 1, 0, t / 6).values()) for t in range(6)]
        self.assertEqual(first, list(CHASE_COLORS))
        neighbours = {tuple(color_effect("Color Chase", 1, i, 0).values()) for i in range(6)}
        self.assertEqual(len(neighbours), 6)

    def test_intensity_chase_lights_one_fixture_at_a_time(self):
        for step in range(4):
            lit = [i for i in range(4) if intensity_effect("Intensity Chase", 200, (step + .5) / 4, i, 4)]
            self.assertEqual(lit, [step])
        self.assertEqual(intensity_effect("Pulse", 200, 0, 0, 4), 200)
        self.assertEqual(intensity_effect("Pulse", 200, .5, 0, 4), round(200 * .1))

    def test_chase_effects_resolve_for_the_whole_rig(self):
        app = rig()
        app.preview_effect_name = "Intensity Chase"
        state = resolve_app(app, {n: 255 for n in app.patch.fixtures}, 0.3)
        self.assertEqual(sorted(level for _v, level, _c in state.values()), [0, 0, 0, 255])
        app.preview_effect_name = "Color Chase"
        state = resolve_app(app, {}, 0.3)
        self.assertEqual(len({(v["Red"], v["Green"], v["Blue"]) for v, _l, _c in state.values()}), 4)


if __name__ == "__main__":
    unittest.main()
