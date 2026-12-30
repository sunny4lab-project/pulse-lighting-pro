"""Aiming and colours by dragging, and the lesson with the corners of the stage. The heads of the lesson are made up here, so their truth is known."""
import math
import os
import random
import tempfile
import tkinter as tk
import tkinter.ttk  # noqa: F401
import unittest
from types import SimpleNamespace
from unittest import mock

import aim_colour
import live_hand
import stage_teach
from patch_engine import Fixture
from position_presets import aim
from test_stage_studio import the_console

DIMS = (12.0, 8.0, 5.0)


def limits(pan=540, tilt=270, way=1):
    return -way * pan / 2, way * pan / 2, -90 - tilt / 2, -90 + tilt / 2


def shown(origin, yaw, how, off=0.0, corners=stage_teach.CORNERS, dice=random.Random(1)):
    """What a person teaches: the head aimed at the corners, up to so many metres beside them."""
    return {c: list(aim(origin, yaw, how, (x * DIMS[0] + dice.uniform(-off, off), y * DIMS[1] + dice.uniform(-off, off), 0))) for c, (x, y) in corners.items()}


def lands(origin, yaw, how, pan, tilt):
    """Where the light of the real head comes down."""
    heading = math.radians(yaw + how[0] + (how[1] - how[0]) * pan / 65535)
    pitch = math.radians(how[2] + (how[3] - how[2]) * tilt / 65535)
    reach = origin[2] * math.cos(pitch) / -math.sin(pitch)
    return origin[0] + reach * math.sin(heading), origin[1] + reach * math.cos(heading)


class LessonTests(unittest.TestCase):
    def test_a_taught_head_finds_every_spot(self):
        dice = random.Random(5)
        for how in (limits(), limits(way=-1), limits(630, 270), limits(540, 180), limits(360, 220)):
            for origin in ((6, 4, 4.5), (1, 7, 4), (11, -2, 6), (5, 3, 3)):
                if origin[:2] == (6, 4) and how[3] - how[2] != 270:
                    continue                                     # right above the middle every corner needs the same tilt: its range cannot be known
                yaw = dice.uniform(0, 360)
                head = stage_teach.solve(shown(origin, yaw, how), DIMS)
                self.assertLess(head["error"], .02)
                for spot in ((6, 1, 0), (2, 5, 0), (10, 7, 0)):
                    at = aim(head["origin"], head["yaw"], head["limits"], spot)
                    self.assertLess(math.dist(lands(origin, yaw, how, *at), spot[:2]), .05, (how, origin))

    def test_three_corners_aimed_by_hand_are_near_enough(self):
        dice, off = random.Random(7), []
        three = {c: stage_teach.CORNERS[c] for c in ("front left", "front right", "back left")}
        for _ in range(100):
            origin, yaw = (dice.uniform(0, 12), dice.uniform(0, 8), dice.uniform(3, 6)), dice.uniform(0, 360)
            head = stage_teach.solve(shown(origin, yaw, limits(), .1, three, dice), DIMS)
            at = aim(head["origin"], head["yaw"], head["limits"], (6, 3, 0))
            off.append(math.dist(lands(origin, yaw, limits(), *at), (6, 3)))
        self.assertLess(sorted(off)[94], .4)

    def test_what_cannot_be_is_refused_in_words(self):
        good = shown((6, 4, 4), 20, limits())
        with self.assertRaisesRegex(ValueError, "at least 3"):
            stage_teach.solve({"front left": good["front left"]}, DIMS)
        with self.assertRaisesRegex(ValueError, "same direction"):
            stage_teach.solve({**good, "back left": good["front left"]}, DIMS)
        swapped = {**good, "front left": good["front right"], "front right": good["front left"]}      # two corners mixed up
        with self.assertRaisesRegex(ValueError, "does not fit"):
            stage_teach.solve(swapped, DIMS)
        level = {c: [i * 9000, 0] for i, c in enumerate(stage_teach.CORNERS)}                           # points over the heads of the people
        with self.assertRaises(ValueError):
            stage_teach.solve(level, DIMS)

    def test_damaged_lessons_are_left_out(self):
        self.assertEqual(stage_teach.check({"A": {"front left": [1, 2], "moon": [1, 2], "back left": [1, 70000], "back right": "x"}, "B": {"front left": [1, 2]}, "C": 3}, {"A", "C"}), {"A": {"front left": [1, 2]}})
        self.assertEqual(stage_teach.check([1], {"A"}), {})


class ConsoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root, cls.app = the_console()

    def setUp(self):
        import studio_layout
        app = self.app
        saved = {n: dict(v) for n, v in app.patch.levels.items()}
        self.addCleanup(lambda: ([app.patch.levels[n].update(v) for n, v in saved.items()], app.set_selection([]), app.manual_overrides.clear()))
        app.studio_layout, app.stage_dims, app.recent_colours, app.aim_way = studio_layout.empty(), DIMS, [], "Together"
        app.color_mixing.set("Automatic")
        app.joystick.change(turn_pan=False, turn_tilt=False)
        app.cues.clear()
        app.transition = None
        app.movement_limits = {}
        self.addCleanup(setattr, app, "movement_limits", {})
        app.patch.blackout = False
        self.box = tk.Toplevel(self.root, width=420, height=420)
        self.box.geometry("420x420+30+30")
        self.addCleanup(self.box.destroy)
        for index, name in enumerate(app.patch.fixtures):
            app.patch.levels[name].update(Pan=100 + 10 * index, Tilt=120, Red=0, Green=0, Blue=0, White=255, Dimmer=200)
        self.names = list(app.patch.fixtures)
        app.set_selection(self.names)
        self.steps = len(app.history.undo_stack)

    def pad(self, make):
        pad = make(self.box, self.app, 300)
        pad.pack(fill="both", expand=True)
        self.box.update()
        return pad

    def finger(self, pad, *path, let_go=True):
        event = lambda p: SimpleNamespace(x=p[0], y=p[1], state=0)
        pad.press(event(path[0]))
        for point in path[1:]:
            pad.drag(event(point))
            pad.flush()
        if let_go:
            pad.release(event(path[-1]))

    def pans(self):
        return [self.app.patch.levels[n]["Pan"] for n in self.names]

    def test_together_keeps_the_fan_and_is_live_and_one_step(self):
        app, pad = self.app, self.pad(aim_colour.AimPad)
        w, _h = pad.area()
        self.finger(pad, (50, 50), (50 + w // 10, 50), let_go=False)
        live = self.pans()
        self.assertGreater(live[0], 120, "the lights move before the finger lets go")
        self.assertEqual([b - a for a, b in zip(live, live[1:])], [10, 10, 10])
        self.assertEqual({v["Tilt"] for v in app.patch.levels.values()}, {120})
        pad.drag(SimpleNamespace(x=50, y=50, state=0))
        pad.flush()
        self.assertEqual(self.pans(), [100, 110, 120, 130], "back where the drag began: every light is back")
        self.finger(pad, (50, 50), (50 + w // 10, 60), (50 + w // 5, 80))
        self.assertEqual(len(app.history.undo_stack), self.steps + 1)
        app.undo_programming()
        self.assertEqual(self.pans(), [100, 110, 120, 130])

    def test_a_light_at_its_limit_waits_there_and_comes_back_to_the_fan(self):
        app, pad = self.app, self.pad(aim_colour.AimPad)
        app.movement_limits = {self.names[3]: {"Pan": (0, 131 * 257), "Tilt": (0, 65535)}}
        w, _h = pad.area()
        self.finger(pad, (50, 50), (50 + w // 5, 50), let_go=False)
        self.assertEqual(self.pans()[3], 131)
        self.finger(pad, (50, 50), (50 + w // 5, 50), (50, 50))
        pad.hand.finish()

    def test_all_the_same_fine_and_the_arrow_keys(self):
        pad = self.pad(aim_colour.AimPad)
        pad.way = "All the same"
        self.finger(pad, pad.spot(40000, 20000), pad.spot(50000, 30000))
        self.assertEqual(len(set(self.pans())), 1)
        self.assertAlmostEqual(self.pans()[0], 50000 / 257, delta=1.5)
        pad.way, pad.fine = "Together", True
        before, (w, _h) = self.pans()[0], pad.area()
        self.finger(pad, (50, 50), (50 + w // 5, 50))
        self.assertAlmostEqual(self.pans()[0] - before, 255 / 5 * .15, delta=1.5)
        pad.fine, before = False, self.app.patch.levels[self.names[0]]["Tilt"]
        for _ in range(3):
            pad.nudge((0, 1))
        self.assertGreater(self.app.patch.levels[self.names[0]]["Tilt"], before)

    def test_one_light_goes_where_the_finger_is_and_swapped_sides_follow_it_too(self):
        app, pad = self.app, self.pad(aim_colour.AimPad)
        app.set_selection(self.names[:1])
        self.finger(pad, pad.spot(20000, 45000))
        self.assertAlmostEqual(self.pans()[0], 20000 / 257, delta=1.5)
        app.joystick.change(turn_pan=True, turn_tilt=True)
        app.set_selection(self.names)
        first, (w, h) = self.pans()[0], pad.area()
        x, y = pad.spot(first * 257, 120 * 257)
        self.finger(pad, (50, 50), (50 + w // 10, 50 + h // 10))
        x2, y2 = pad.spot(self.pans()[0] * 257, app.patch.levels[self.names[0]]["Tilt"] * 257)
        self.assertTrue(x2 > x and y2 > y or self.pans()[0] == 0, "the dot goes the way the finger goes")
        self.assertLess(self.pans()[0], first + 1)

    def test_on_the_stage_the_light_comes_down_under_the_finger(self):
        app, pad = self.app, self.pad(aim_colour.AimPad)
        for name in self.names:                              # exact heads: with fine channels
            app.patch.levels[name].update(PanFine=0, TiltFine=0)
        self.addCleanup(lambda: [app.patch.levels[n].pop(k, None) for n in self.names for k in ("PanFine", "TiltFine")])
        truth = {n: ((2.0 + 3 * i, 6.0, 4.0), 30.0 * i, limits(way=(1, -1)[i % 2])) for i, n in enumerate(self.names)}
        for name in self.names[:3]:
            app.studio_layout["taught"][name] = shown(*truth[name])
        said = []
        pad.told = said.append
        pad.way = "On stage"
        left, top, metre = pad.floor()
        goal = (4.0, 2.0)
        self.finger(pad, (left + 6 * metre, top + 4 * metre), (left + goal[0] * metre, top + (DIMS[1] - goal[1]) * metre))
        for name in self.names[:3]:
            pan, tilt = (app.patch.levels[name][a] * 256 + app.patch.levels[name][a + "Fine"] for a in ("Pan", "Tilt"))
            self.assertLess(math.dist(lands(*truth[name], pan, tilt), goal), .1, name)
            self.assertLess(math.dist(stage_teach.lands(app, name), goal), .1)
        self.assertEqual(self.pans()[3], 130, "a head that was not taught stays, and is named")
        self.assertIn("3 lights there", said[-1])
        self.assertIn("has not been shown the corners", said[-1])

    def test_the_lesson_in_the_window_from_corners_to_aiming_and_saved_with_the_show(self):
        import studio_layout
        app = self.app
        window = aim_colour.open_window(app, teach=True)
        self.addCleanup(lambda: app.aim_window and app.aim_window.window.destroy())
        window.aim.choose("On stage")
        self.assertEqual(window.aim.pad.way, "Together")
        self.assertIn("corners", str(window.aim.words.cget("text")))
        truth = {n: ((1.5 + 3 * i, 5.0, 4.0), 40.0 * i, limits()) for i, n in enumerate(self.names)}
        lessons = {n: shown(*t) for n, t in truth.items()}
        for corner in list(stage_teach.CORNERS)[:3]:
            for name in self.names:
                pan, tilt = lessons[name][corner]
                app.patch.levels[name].update(Pan=round(pan / 257), Tilt=round(tilt / 257))
            window.teach(corner)
        self.assertIn("4 of 4 know the stage", str(window.lesson_words.cget("text")))
        window.aim.choose("On stage")
        self.assertEqual(window.aim.pad.way, "On stage")
        path = os.path.join(tempfile.mkdtemp(prefix="pulse-aim-"), "show.json")
        app.write_project(path)
        self.assertEqual(studio_layout.load(path, DIMS, app.patch.fixtures)["taught"], app.studio_layout["taught"])
        studio_layout.rename(app.studio_layout, self.names[0], "Other")
        self.assertIn("Other", app.studio_layout["taught"])
        window.forget()
        self.assertEqual(set(app.studio_layout["taught"]), {"Other"})
        self.assertEqual(window.aim.pad.way, "Together")

    def test_blue_is_blue_although_the_white_lamp_was_on(self):
        """Found with the owner's shows: the white stayed on full, so every colour came out pale."""
        app, pad = self.app, self.pad(aim_colour.ColourPad)
        w, high, _top, _white = pad.parts()
        self.finger(pad, (10, high // 2), (round(w * 2 / 3), high - 2), let_go=False)
        level = app.patch.levels[self.names[1]]
        self.assertEqual((level["White"], level["Blue"]), (0, 255))
        self.assertLess(level["Red"] + level["Green"], 12)
        pad.release()
        self.assertEqual(len(app.history.undo_stack), self.steps + 1)
        self.assertEqual(app.recent_colours[0], pad.colour_at(round(w * 2 / 3) / w, 1))
        app.undo_programming()
        self.assertEqual((level["White"], level["Blue"]) if level is app.patch.levels[self.names[1]] else (app.patch.levels[self.names[1]]["White"], app.patch.levels[self.names[1]]["Blue"]), (255, 0))
        app.color_mixing.set("Red, green and blue only")
        self.assertTrue(pad.set((255, 0, 0)))
        self.assertEqual(app.patch.levels[self.names[1]]["White"], 255, "the setting that leaves the white alone still does")

    def test_the_whites_and_the_mark(self):
        app, pad = self.app, self.pad(aim_colour.ColourPad)
        w, _high, top, white = pad.parts()
        self.finger(pad, (2, top + white // 2))
        level = app.patch.levels[self.names[0]]
        self.assertGreater(level["Red"] + level["White"], level["Blue"] + level["White"] + 60)
        for name, colour in aim_colour.COLOURS:
            rgb = aim_colour.rgb_of(colour)
            self.assertTrue(pad.set(rgb))
            at = pad.colour_of(pad.where(rgb))
            self.assertLess(max(abs(a - b) for a, b in zip(at, rgb)), 90, name)
        self.assertEqual((aim_colour.called((0, 0, 255)), aim_colour.called((255, 255, 255)), aim_colour.called((255, 210, 160)), aim_colour.called(None)), ("blue", "white", "warm white", "no colour"))

    def test_nothing_without_permission_and_nothing_for_lights_that_cannot(self):
        app = self.app
        before = {n: dict(v) for n, v in app.patch.levels.items()}
        pads = self.pad(aim_colour.AimPad), aim_colour.ColourPad(self.box, app)
        with mock.patch.object(app, "command_allowed", return_value=False):
            for pad in pads:
                self.finger(pad, (50, 50), (90, 90))
        app.patch.add(Fixture("Lamp", 2, 1, 1, {"Dimmer": 1}))
        self.addCleanup(lambda: (app.patch.fixtures.pop("Lamp"), app.patch.levels.pop("Lamp")))
        app.set_selection(["Lamp"])
        for pad in pads:
            self.finger(pad, (50, 50), (90, 90))
        self.assertEqual({n: dict(v) for n, v in app.patch.levels.items() if n != "Lamp"}, before)
        self.assertEqual(len(app.history.undo_stack), self.steps)

    def test_a_light_that_makes_only_white_says_so_until_others_are_chosen(self):
        app = self.app
        app.patch.add(Fixture("Whites", 2, 1, 3, {"Dimmer": 1, "White": 2, "Amber": 3}))
        self.addCleanup(lambda: (app.patch.fixtures.pop("Whites"), app.patch.levels.pop("Whites")))
        card = aim_colour.ColourCard(self.box, app)
        app.set_selection(["Whites"])
        card.take((0, 0, 255))
        self.assertIn("only white", card.words.cget("text"))
        self.assertEqual(app.recent_colours, [])
        app.set_selection(self.names)
        card.refresh()
        self.assertNotIn("only white", card.words.cget("text"))
        card.take((0, 0, 255))
        self.assertEqual(card.words.cget("text"), "Blue")

    def test_nothing_hides_a_method_of_tk_and_every_look_can_come(self):
        """A dictionary called ``keys`` on a card stopped the change to another look."""
        import design_system
        window = aim_colour.open_window(self.app, teach=True)
        self.addCleanup(lambda: self.app.aim_window and self.app.aim_window.window.destroy())
        for widget in (window.aim, window.aim.pad, window.colour, window.colour.pad):
            hidden = [n for n in vars(widget) if callable(getattr(tk.Canvas, n, None)) or callable(getattr(tk.ttk.Frame, n, None))]
            self.assertEqual(hidden, [], type(widget).__name__)
            own = {n for c in type(widget).__mro__ if c.__module__ == "aim_colour" for n in vars(c) if not n.startswith("__")}
            self.assertEqual({n for n in own if hasattr(tk.Canvas, n) or hasattr(tk.ttk.Frame, n)}, set(), type(widget).__name__)
        before = design_system.SYSTEM.theme.name
        self.addCleanup(design_system.SYSTEM.set_theme, before)
        for look in ("Nocturne", "Midnight"):
            design_system.SYSTEM.set_theme(look)
            self.root.update()

    def test_a_running_fade_does_not_pull_against_the_finger(self):
        import time
        app, pad = self.app, self.pad(aim_colour.AimPad)
        target = {n: {**v, "Pan": 10, "Dimmer": 20} for n, v in app.patch.levels.items()}
        app.cues[(1, 0)] = target
        app.cue_timing[(1, 0)] = {"fade_in": 5.0, "fade_out": 5.0}
        app.go_cue((1, 0))
        w, _h = pad.area()
        self.finger(pad, (50, 50), (50 + w // 4, 50))
        held = self.pans()
        app.transition = (time.monotonic() - 9, *app.transition[1:]) if app.transition else None
        app.advance_transition()
        self.assertEqual(self.pans(), held)
        self.assertEqual(app.patch.levels[self.names[0]]["Dimmer"], 20, "everything else goes on to the cue")

    def test_saving_an_aim(self):
        app = self.app
        self.assertIn("Saved as Pulpit", aim_colour.save_aim(app, " Pulpit ", self.names[:2]))
        self.addCleanup(lambda: app.palettes.pop("Position", None))
        aim_colour.save_aim(app, "pulpit", self.names[2:])
        self.assertEqual(set(app.palettes["Position"]), {"Pulpit"})
        self.assertEqual({n: v["Pan"] for n, v in app.palettes["Position"]["Pulpit"].items()}, dict(zip(self.names, (100, 110, 120, 130))))

    def test_very_many_lights_change_when_the_finger_lets_go(self):
        pad = self.pad(aim_colour.AimPad)
        with mock.patch.object(live_hand, "LIVE", 2):
            self.finger(pad, (50, 50), let_go=False)
            pad.drag(SimpleNamespace(x=90, y=50, state=0))
            self.assertIsNone(pad.job)
            self.assertEqual(self.pans(), [100, 110, 120, 130])
            pad.release()
            self.assertGreater(self.pans()[0], 100)


if __name__ == "__main__":
    unittest.main()
