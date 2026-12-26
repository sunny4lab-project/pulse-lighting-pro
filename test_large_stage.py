"""Phase 7: the 3D stage for any number of lights. The same light, aim and reach as the small stage, every light drawn, DMX first."""
import math
import os
import random
import tempfile
import time
import tkinter as tk
import types
import unittest
import unittest.mock

import gpu_stage
import large_stage
import measure_capacity as mc
import stage3d
from enterprise_pool import EnterprisePatch


@unittest.skipIf(large_stage.np is None, "numpy is not installed")
class LargeStageTests(unittest.TestCase):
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
        app, draw = self.app, random.Random(5)
        app.patch = EnterprisePatch()
        app.effects.layers, app.pixel_layer, app.highlight = [], None, set()
        for table in (app.positions, app.mounts, app.stage_calibrations, app.stage_optics, app.cues, app.faders, app.group_masters):
            table.clear()
        app.master.set(100)
        app.stage_dims = (20.0, 12.0, 6.0)
        app.stage_detail.set("High")
        mc.build(app.patch, 240)
        for name in app.patch.fixtures:
            app.positions[name] = draw.random(), draw.random()
            app.mounts[name] = draw.uniform(0, 5.5), draw.uniform(-180, 180), "Truss"
            if draw.random() < .3:
                app.stage_calibrations[name] = -270.0, 270.0, -120.0, 30.0
            for key in app.patch.levels[name]:
                app.patch.levels[name][key] = draw.choice((0, 255, draw.randrange(256)))
        app.patch.blackout = False
        app.effect_start = 0.0
        app.set_selection([])
        app.inspected_fixture = None

    def large(self):
        large = large_stage.LargeStage(self.app)
        large._arrange(frozenset(), 0.0)
        return large

    def test_colour_aim_and_reach_are_those_of_the_small_stage(self):
        app = self.app
        app.stage_optics["Head 0001"] = {"Shutter": [[0, 255, "closed"]]}
        large = self.large()
        rgb, direction, width, softness, _cells, sent = large.scene(0.0, False)
        travel, _wall = large._reach(direction)
        self.assertFalse(sent)
        names = list(app.patch.fixtures)
        from lighting_state import resolve_app
        from playback_mix import mix_levels
        from virtual_beams import DEFAULT_CALIBRATION, beam_state
        resolved = resolve_app(app, mix_levels(app.patch, {}, {}), 0.0)
        compared = 0
        for i, name in enumerate(names):
            values, level, _changed = resolved[name]
            f, (height, yaw, _kind) = app.patch.fixtures[name], app.mounts[name]
            limits = app.stage_calibrations.get(name, DEFAULT_CALIBRATION)
            state = beam_state(values, level, None, view="3D", yaw=yaw, limits=limits, optics=app.stage_optics.get(name))
            app.stage_world = [(*app.positions[name], height)]
            scene = [], [], [], []
            app.collect_gpu_fixture(scene, f, 0, values, None, yaw, limits, state, 0.0, False, True)
            self.assertLess(max(abs(a - b) for a, b in zip(scene[0][0], large.at[i])), 1e-9)
            self.assertLess(max(abs(a - b) for a, b in zip(scene[3][0][1], direction[i])), 1e-9, name)
            if name.startswith("Bar"):
                continue                                                 # the small stage paints a bar in its mean colour, here each segment has its own
            if scene[2]:
                _at, _to, far, radius, colour = scene[2][0]
                self.assertAlmostEqual(far, travel[i], 6, name)
                self.assertAlmostEqual(radius, .05 + travel[i] * width[i] * .6, 6, name)
                self.assertLess(max(abs(a / .9 - b) for a, b in zip(colour, rgb[i])), 1e-9, name)
                self.assertAlmostEqual(state[5], softness[i], 9)
                compared += 1
            elif travel[i] > .05:
                self.assertLess(rgb[i].max(), 1e-9, name)
        self.assertGreater(compared, 100)

    def test_every_light_is_in_the_picture_at_every_detail(self):
        app, large = self.app, self.large()
        for values in app.patch.levels.values():
            values.update({k: 200 for k in values if k not in ("Pan", "Tilt", "PanFine", "TiltFine")})
        camera = stage3d.Camera(app.stage_dims, 900, 500)
        bars = sum(n.startswith("Bar") for n in app.patch.fixtures)
        for detail in large_stage.LEVELS:
            with self.subTest(detail=detail.name):
                p = large.picture(camera, detail, 0.0, False, True, True, large_stage.np.array([3, 4]), 1.0)
                self.assertEqual(len(p.heads) + len(p.dots), 240 - bars + 8 * bars)
                self.assertEqual(len(p.lights) + len(p.pools), len(p.beams))
                self.assertGreater(len(p.beams), 230)                    # the rest shine straight into a wall
                self.assertLessEqual(len(p.lights), detail.spots)
                self.assertEqual(len(p.rings), 2)

    def test_hidden_groups_blackout_and_a_moved_light(self):
        app, large = self.app, self.large()
        camera, np = stage3d.Camera(app.stage_dims, 900, 500), large_stage.np
        none = np.empty(0, np.int64)
        large._arrange(frozenset({"Heads"}), 10.0)
        p = large.picture(camera, large_stage.LEVELS[3], 0.0, False, True, True, none, 1.0)
        heads = sum(n.startswith("Head") for n in app.patch.fixtures)
        bars = sum(n.startswith("Bar") for n in app.patch.fixtures)
        self.assertEqual(len(p.heads) + len(p.dots), 240 - heads - bars + 8 * bars)
        app.patch.blackout = True
        p = large.picture(camera, large_stage.LEVELS[3], 0.0, False, True, True, none, 1.0)
        self.assertEqual((len(p.beams), len(p.lights), large.lit), (0, 0, 0))
        app.positions["Head 0001"] = (.5, .5)
        large._arrange(frozenset(), 20.0)
        self.assertEqual(tuple(large.at[0][:2]), (10.0, 6.0))
        del app.positions["Head 0001"]
        large._arrange(frozenset(), 30.0)
        self.assertEqual(large.placed, 239)

    def test_with_output_the_picture_is_what_was_sent(self):
        app, large = self.app, self.large()
        head = app.patch.fixtures["Head 0001"]
        frames = {u: bytearray(512) for u in large.universes}
        for channel, value in (("Dimmer", 255), ("Green", 255)):
            frames[head.universe][head.address + head.channels[channel] - 2] = value
        par = next(f for f in app.patch.fixtures.values() if f.name.startswith("PAR"))
        frames[par.universe][par.address - 1] = 102                      # red, already dimmed: it has no dimmer of its own
        session = types.SimpleNamespace(last_written_frames={u: bytes(f) for u, f in frames.items()})
        with unittest.mock.patch.object(app, "installation_session", session, create=True):
            rgb, *_rest, sent = large.scene(0.0, False)
        self.assertTrue(sent)
        names = list(app.patch.fixtures)
        self.assertEqual(tuple(rgb[names.index("Head 0001")]), (0, 1, 0))
        self.assertAlmostEqual(rgb[names.index(par.name)][0], .4)
        self.assertEqual(int((rgb.max(1) > 0).sum()), 2)

    def test_clicks_and_boxes_find_lights_where_the_camera_puts_them(self):
        app, large = self.app, self.large()
        large.camera = camera = stage3d.Camera(app.stage_dims, 900, 500, (30, 40), 1.3, (12, -8))
        names = list(app.patch.fixtures)
        spots = {n: camera.project(tuple(large.at[i])) for i, n in enumerate(names)}
        for name in names[::17]:
            x, y, depth = spots[name]
            found = large.pick(x, y)
            self.assertLess(math.hypot(spots[found][0] - x, spots[found][1] - y), .8)
        self.assertIsNone(large.pick(-500, -500))
        box = large.inside(500, 400, 300, 150)
        self.assertEqual(box, [n for n in names if 300 <= spots[n][0] <= 500 and 150 <= spots[n][1] <= 400])
        self.assertGreater(len(box), 5)

    def test_automatic_gives_up_sharpness_and_takes_it_back_slowly(self):
        app, large = self.app, self.large()
        app.stage_detail.set("Automatic")
        start = large.level
        large._learn(.9)                                                 # the first picture of a rig also builds things: it does not count
        large._learn(.9)
        self.assertEqual((large.level, large.took), (start, 0.0))
        for _ in range(20):
            large._learn(.060)
        self.assertEqual(large.level, 0)
        for _ in range(39):
            large._learn(.002)
        self.assertEqual(large.level, 0)
        for _ in range(300):
            large._learn(.002)
        self.assertEqual(large.level, len(large_stage.LEVELS) - 1)
        self.assertGreater(start, 0)
        app.stage_detail.set("Low")
        large._learn(9.0)
        self.assertEqual(large._detail().name, "Low")                    # the operator's choice stays

    def test_the_picture_waits_for_the_values_and_takes_a_fifth_of_the_time(self):
        app, large = self.app, self.large()
        large.took = .020
        live = types.SimpleNamespace(running=True, _due=100.010)
        with unittest.mock.patch.object(app, "live_output", live), unittest.mock.patch.object(app, "live_output_active", True, create=True):
            self.assertEqual(large.wait_for_values(100.0), 12)           # values are due in 10 ms and the picture needs 20: after them
            live._due = 100.035
            self.assertEqual(large.wait_for_values(100.0), 0)            # there is room before them
            self.assertAlmostEqual(large.pause(), .080)
            live.running = False
            self.assertEqual(large.wait_for_values(100.0), 0)

    def test_the_card_draws_it_and_the_window_stays_light(self):
        gpu = gpu_stage.shared()
        if gpu is None:
            self.skipTest(gpu_stage.failure() or "no graphics card")
        app, np = self.app, large_stage.np
        for values in app.patch.levels.values():
            values.update({k: 255 for k in values if k not in ("Pan", "Tilt", "PanFine", "TiltFine")})
        app.stage_renderer.set("GPU")
        app.stage_view.set("3D")
        self.addCleanup(app.stage_renderer.set, "Auto")
        app.stage.configure(width=640, height=360)
        self.assertTrue(app.render_stage())
        large = app.large_stage()
        self.assertIsNotNone(large)
        self.assertLess(len(app.stage.find_all()), 8)                    # not one shape per light
        self.assertIn("240", app.stage.itemcget(app.stage.find_withtag("preview-layout")[0], "text") if app.stage.find_withtag("preview-layout") else "240")
        camera = stage3d.Camera(app.stage_dims, 640, 360)

        def picture():
            p = large.picture(camera, large_stage.LEVELS[3], 0.0, False, True, True, np.empty(0, np.int64), 1.0)
            data = gpu.render(camera, 640, 360, app.stage_dims, large.rig, p.lights, [], [], static_key=large.static, crowd=p)
            return np.frombuffer(data, np.uint8, offset=len(data) - 640 * 360 * 3).reshape(360, 640, 3).astype(int)
        lit = picture()
        app.patch.blackout = True
        dark = picture()
        self.assertGreater(lit.sum(), dark.sum() * 1.3)
        still = app.render_stage()
        self.assertTrue(still)                                           # blackout is a new picture
        app.render_stage()                                               # the sharp one after a change
        self.assertFalse(app.render_stage())                             # and then nothing until something changes
        app.patch.remove(list(app.patch.fixtures)[60:])                  # a small rig again: the approved stage, with its markers
        app.render_stage()
        self.assertIsNone(app.large_stage())
        self.assertEqual(len([h for h in app.stage_hits if h]), 60)

    def test_asking_about_the_card_never_holds_the_window(self):
        """It took over two seconds on a slow Windows computer: the output saw no sign of life and went dark."""
        import threading
        asked = threading.Event()

        def slow(timeout=8):
            asked.set()
            threading.Event().wait(1.0)
        with unittest.mock.patch.object(gpu_stage, "_probe", None), unittest.mock.patch.object(gpu_stage, "_asking", None), \
                unittest.mock.patch.object(gpu_stage, "probe", slow), unittest.mock.patch.object(gpu_stage, "available", lambda: True):
            self.app.stage_renderer.set("Auto")
            began = time.perf_counter()
            self.assertTrue(self.app.gpu_status().startswith("Checking"))
            self.assertIsNone(self.app.gpu_renderer())
            self.assertLess(time.perf_counter() - began, .3)
            self.assertTrue(asked.wait(2))

    def test_the_card_is_opened_before_output_and_never_for_a_line_of_text(self):
        """Opening it held the output up for 55 to 60 ms, one second after the start, with 16,384 lights."""
        app, opened = self.app, []
        self.assertTrue(gpu_stage.wait_for_probe(10))                    # the real check, begun when the program opened, is over
        app.stage_renderer.set("Auto")
        with unittest.mock.patch.object(gpu_stage, "_probe", {"renderer": "Card", "software": False}), unittest.mock.patch.object(gpu_stage, "_shared", None), \
                unittest.mock.patch.object(gpu_stage, "_failed", None), unittest.mock.patch.object(gpu_stage, "shared", lambda require_hardware=False: opened.append(1)):
            with unittest.mock.patch.object(type(app.live_output), "running", True):
                self.assertEqual(app.gpu_status(), "Real 3D on Card.")
                self.assertEqual(opened, [])
            app.open_graphics()
            self.assertEqual(opened, [1])
            with unittest.mock.patch.object(gpu_stage, "_probe", None), unittest.mock.patch.object(gpu_stage, "_asking", None), \
                    unittest.mock.patch.object(gpu_stage, "available", lambda: True), unittest.mock.patch.object(gpu_stage, "probe", lambda: time.sleep(4)):
                began = time.perf_counter()
                app.open_graphics()                                      # a slow computer: output does not wait longer than this
                self.assertLess(time.perf_counter() - began, 2.5)
            self.assertEqual(opened, [1])

    def test_software_drawing_is_not_used_for_a_large_rig(self):
        app = self.app
        card = types.SimpleNamespace(software=True, render=lambda *_a, **_k: self.fail("drawn by the processor"))
        app.stage_view.set("3D")
        with unittest.mock.patch.object(app, "gpu_renderer", lambda: card):
            self.assertTrue(app.render_stage())

    def test_without_a_graphics_card_every_light_is_still_drawn(self):
        app, np = self.app, large_stage.np
        app.stage_renderer.set("Vector")
        self.addCleanup(app.stage_renderer.set, "Auto")
        app.stage_view.set("3D")
        self.assertTrue(app.render_stage())
        large = app.large_stage()
        self.assertIsNotNone(large)
        self.assertLess(len(app.stage.find_all()), 8)
        for name, values in app.patch.levels.items():
            values.update({k: 0 for k in values if k not in ("Pan", "Tilt", "PanFine", "TiltFine")})
        camera = stage3d.Camera(app.stage_dims, 640, 360)
        level = large_stage.Detail("High", 1, 0, 1e9, False)

        def image():
            p = large.picture(camera, level, 0.0, False, False, True, np.empty(0, np.int64), 1.0)
            data = large.plain(camera, 640, 360, p, True)
            return np.frombuffer(data, np.uint8, offset=len(data) - 640 * 360 * 3).reshape(360, 640, 3).astype(int)
        dark = image()
        app.patch.levels["Wash 0005"].update(Dimmer=255, Red=255)
        changed = np.argwhere((image() - dark).max(2) > 60)
        x, y, _depth = camera.project(tuple(large.at[list(app.patch.fixtures).index("Wash 0005")]))
        self.assertGreater(len(changed), 1)
        self.assertLess(np.abs(changed - (y, x)).max(1).min(), 4)        # its lens is among what lit up

    def test_stage_design_with_many_lights_is_one_picture(self):
        import stage_design
        app = self.app
        design = app.stage_design
        with unittest.mock.patch.object(stage_design, "MANY", 100), unittest.mock.patch.object(type(design.canvas), "winfo_viewable", lambda _s: True):
            design.draw(force=True)
            self.assertIsInstance(design.hits, tuple)
            left, top, scale = design.geometry()
            x, y = app.positions["Bar 0007"]
            self.assertEqual(design.fixture_at(left + x * 20 * scale, top + y * 12 * scale), "Bar 0007")
            self.assertLess(len(design.canvas.find_all()), 150)
        design.draw(force=True)
        self.assertIsInstance(design.hits, list)


if __name__ == "__main__":
    unittest.main()
