"""Phase 7: the look worked out for all lights of a kind at once gives the very bytes of the way light by light. Nothing is sent."""
import os
import random
import tempfile
import tkinter as tk
import unittest
import unittest.mock

import effect_layers
import measure_capacity as mc
import vector_look
from enterprise_pool import EnterprisePatch
from patch_engine import Fixture

PLAIN = {"Pan": 1, "Tilt": 2, "Dimmer": 3, "Red": 4, "Green": 5, "Blue": 6, "Amber": 7, "Emitter Warm white": 8}
PIXEL_DIMMER = {**{f"Pixel {n + 1} {c}": 5 * n + i + 1 for n in range(4) for i, c in enumerate(("Dimmer", "Red", "Green", "Blue", "White"))},
                "Dimmer": 21, "DimmerFine": 22, "Red": 0, "Green": 0, "Blue": 0, "White": 0}
WARM = {"Emitter Warm white": 1, "Amber": 2, "Dimmer": 0}


@unittest.skipIf(vector_look.np is None, "numpy is not installed")
class SameBytes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = tempfile.TemporaryDirectory()
        cls.environment = unittest.mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": cls.config.name, "LOCALAPPDATA": cls.config.name})
        cls.environment.start()
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            cls.environment.stop()
            raise unittest.SkipTest(f"No display: {exc}")
        cls.root.withdraw()
        from enterprise_console import EnterpriseConsole
        cls.app = EnterpriseConsole(cls.root)

    @classmethod
    def tearDownClass(cls):
        for step in (cls.app.quit, cls.root.destroy):
            try:
                step()
            except Exception:
                pass
        cls.environment.stop()
        cls.config.cleanup()

    def setUp(self):
        app = self.app
        app.patch = EnterprisePatch()
        app.effects.layers = []
        app.pixel_layer, app.highlight = None, set()
        app.group_masters.clear()
        app.faders.clear()
        app.flashes.clear()
        app.cues.clear()
        mc.build(app.patch, 160)
        app.patch.add_many([Fixture(f"Plain {n}", 30, n * 8 + 1, 8, dict(PLAIN), "Extra > Left") for n in range(20)]
                           + [Fixture(f"Strip {n}", 31, n * 22 + 1, 22, dict(PIXEL_DIMMER), "Extra > Right") for n in range(20)]
                           + [Fixture(f"Warm {n}", 32, n * 2 + 1, 2, dict(WARM), "Extra") for n in range(20)])
        patcher = unittest.mock.patch.object(vector_look, "FROM", 1)
        patcher.start()
        self.addCleanup(patcher.stop)

    def installation(self, narrow=False):
        from installation_output import Installation
        from quick_output import auto_config
        universes = sorted({f.universe for f in self.app.patch.fixtures.values()})
        config = auto_config(self.app.patch, {str(u): {"protocol": "ENTTEC", "port": f"P{u}", "case_serial": f"{u:08x}", "firmware": "2.4"} for u in universes}, {}, [], holds={})
        for record in config["fixtures"][::3] if narrow else ():
            for key, bounds in (("Pan", [9000, 50000]), ("White", [10, 90]), ("Dimmer", [0, 200])):
                if key in record["ranges"] and (key != "Pan" or record["ranges"][key][1] > 255):
                    record["ranges"][key] = bounds
                    if key == "Pan":
                        record["entry"]["movement_limits"]["Pan"] = bounds
        return Installation(self.app.patch, config)

    def compare(self, installation, moment, words=""):
        app = self.app
        app.effect_start = 1000.0
        with unittest.mock.patch("time.monotonic", lambda: 1000.0 + moment):
            many = installation.frames(app)
            single = installation.frames_one_by_one(app, moment)
        self.assertIsNotNone(installation._many)
        if many != single:
            u = next(u for u in single if single[u] != many[u])
            at = next(i for i in range(512) if single[u][i] != many[u][i])
            who = next((f"{f.name} {[k for k, o in f.channels.items() if o == at + 2 - f.address]}" for f in app.patch.fixtures.values()
                        if f.universe == u and f.address <= at + 1 < f.address + f.footprint), "nobody")
            self.fail(f"{words}: universe {u} channel {at + 1} ({who}): {single[u][at]} one by one, {many[u][at]} together")

    def shuffle(self, draw):
        for values in self.app.patch.levels.values():
            for key in values:
                values[key] = draw.choice((0, 255, draw.randrange(256)))

    def test_every_effect_shape_in_every_arrangement(self):
        app, draw = self.app, random.Random(3)
        installation = self.installation()
        names = list(app.patch.fixtures)
        for shape in effect_layers.LIBRARY:
            for grouping in effect_layers.GROUPINGS:
                for direction in effect_layers.DIRECTIONS:
                    for pixels in (False, True):
                        self.shuffle(draw)
                        try:
                            layer = effect_layers.EffectLayer(id=1, shape=shape, targets=tuple(names), grouping=grouping, direction=direction, pixels=pixels, rate=.7,
                                                              depth=draw.randrange(10, 101), spread=draw.randrange(0, 361), phase=draw.randrange(361), offset=90).validate()
                        except ValueError as error:
                            self.fail(f"{shape} {grouping} {direction}: {error}")
                        app.effects.layers = [layer]
                        for moment in (.3, 1.7, 2.9):
                            self.compare(installation, draw.random() + moment, f"{shape}, {grouping}, {direction}, segments {pixels}")

    def test_a_fade_between_pixel_looks_gives_the_same_bytes(self):
        import pixel_looks
        app, draw, now = self.app, random.Random(11), [0.0]
        installation, names = self.installation(), list(app.patch.fixtures)
        app.patch.blackout = False
        looks = [pixel_looks.check({"name": effect, "effect": effect, "speed": .3, "brightness": .9, "size": .7, "lights": lights}, app.patch.fixtures)
                 for effect, lights in (("Ripple", names), ("Rainbow", names[::2]), ("Gradient", names[1::3]))]
        self.addCleanup(setattr, app, "pixel_layer", None)
        self.addCleanup(setattr, app, "pixel_player", None)
        clock = lambda: now[0]
        app.effects.add("Rainbow", names[:60], rate=.4, depth=50)
        for look in [*looks, None, looks[0]]:
            target = None if look is None else pixel_looks.Player(app, look, clock)
            fade = pixel_looks.Fade(app, target, 2.0, now[0], clock)
            app.pixel_player, app.pixel_layer = target, fade.layer
            for _step in range(3):
                self.shuffle(draw)
                now[0] += .37
                self.compare(installation, now[0], f"{look and look['name']}, {fade.progress():.2f}")
                self.assertIs(app.pixel_layer.__self__, fade)

    def test_palettes_that_fade_give_the_same_bytes(self):
        import pixel_looks
        app, draw, now = self.app, random.Random(8), [0.0]
        installation, clock = self.installation(), lambda: now[0]
        app.patch.blackout = False
        self.addCleanup(setattr, app, "pixel_layer", None)
        lights = list(app.patch.fixtures)
        for turn in range(4):
            rows = {n: {k: draw.randrange(256) for k in app.patch.levels[n]} for n in draw.sample(lights, 120)}
            colours = pixel_looks.Colours(f"P{turn}", {**rows, "nobody": {"Red": 5}}) if turn != 2 else None
            app.pixel_layer = pixel_looks.Fade(app, colours, 1.0, now[0], clock).layer
            for step in range(4):
                self.shuffle(draw)
                now[0] += .37
                self.compare(installation, now[0], f"{turn}/{step}")
                if colours is not None:
                    self.assertFalse(any({"Dimmer", "Pan", "Tilt", "Zoom", "ColorWheel"} & set(row) for row in colours.rows.values()))

    def test_light_with_the_music_gives_the_same_bytes(self):
        app, draw = self.app, random.Random(5)
        installation, groups = self.installation(), sorted({f.group for f in app.patch.fixtures.values()})
        app.patch.blackout = False
        app.effects.add("Pulse", list(app.patch.fixtures)[:90], rate=.4, depth=60)
        deck, real = app.music, app.music.share
        self.addCleanup(setattr, deck, "share", real)
        self.addCleanup(app.highlight.clear)
        from group_paths import inside
        for turn in range(20):
            self.shuffle(draw)
            chosen = draw.sample(groups, 2)
            parts = tuple((frozenset(n for n, f in app.patch.fixtures.items() if inside(f.group, g)), draw.random(), draw.choice((0, 20, 128, 255))) for g in chosen)
            deck.share = lambda parts=parts: parts
            app.highlight = set(draw.sample(sorted(app.patch.fixtures), 5)) if turn % 3 == 0 else set()
            self.compare(installation, turn * .11, f"turn {turn}")

    def test_layers_on_layers_with_masters_faders_highlight_pixel_map_and_limits(self):
        app, draw = self.app, random.Random(11)
        plans = self.installation(), self.installation(narrow=True)
        names, shapes = list(app.patch.fixtures), list(effect_layers.LIBRARY)
        from pixel_engine import PixelMap
        dots = PixelMap(app.patch, names[::2])
        app.effects.next_id = 10
        for turn in range(150):
            self.shuffle(draw)
            if turn % 5 == 0:
                app.effects.layers = []
                for _ in range(draw.randrange(5)):
                    app.effects.add(draw.choice(shapes), draw.sample(names, draw.randrange(1, len(names))), rate=draw.random() * 2, depth=draw.randrange(101),
                                    grouping=draw.choice(effect_layers.GROUPINGS), direction=draw.choice(effect_layers.DIRECTIONS), pixels=draw.random() < .5)
            app.group_masters.clear()
            app.group_masters.update({g: draw.randrange(101) for g in ("Heads", "Extra", "Extra > Left") if draw.random() < .6})
            app.master.set(draw.choice((0, 100, draw.randrange(101))))
            app.patch.blackout = turn % 10 == 9
            app.highlight = set(draw.sample(names, 5)) if turn % 4 == 0 else set()
            app.pixel_layer = (lambda t=turn: dots.values("Rainbow", t / 7, 0, .8)) if turn % 3 == 0 else None
            app.cues[1, 0] = {n: {"Dimmer": draw.randrange(256)} for n in names[::2]}
            app.faders.clear()
            app.faders.update({(1, 0): draw.randrange(101)} if turn % 6 == 0 else {})
            for plan in plans:
                self.compare(plan, turn * .04 + .5, f"turn {turn}")

    def test_a_small_rig_keeps_the_old_way(self):
        installation = self.installation()
        with unittest.mock.patch.object(vector_look, "FROM", 1000):
            installation.frames(self.app)
        self.assertIsNone(installation._many)

    def test_a_wrong_value_is_a_fault_as_before(self):
        installation = self.installation()
        self.app.patch.levels["Plain 0"]["Red"] = 256
        with self.assertRaises(ValueError):
            installation.frames(self.app)


if __name__ == "__main__":
    unittest.main()
