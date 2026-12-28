"""Colours made with every lamp of a light (color_mix), and palettes that keep them."""
import itertools
import json
import os
import tempfile
import tkinter as tk
import unittest

import color_mix as cm
import programmer
from patch_engine import Fixture

RGBW = {"Red": 1, "Green": 2, "Blue": 3, "White": 4}
SIX = {**RGBW, "Amber": 5, "UV": 6}
WARM = {"Red": 1, "Green": 2, "Blue": 3, "Emitter Warm white": 4, "Dimmer": 5}
RINGS = {"Dimmer": 1, **{f"Emitter {kind} white {n}": 2 * n + (kind == "Cool") for n in (1, 2, 3) for kind in ("Warm", "Cool")}}
COLOURS = list(itertools.product((0, 40, 128, 200, 255), repeat=3))


class Mixing(unittest.TestCase):
    def test_what_is_mixed_looks_as_asked_for_on_every_kind_of_light(self):
        for channels in (RGBW, SIX, WARM, {**SIX, "Lime": 7, "Emitter Cool white": 8}, {"Red": 1, "Green": 2, "Blue": 3, "Amber": 4}):
            for rgb in COLOURS:
                made = cm.mix(channels, rgb)
                self.assertTrue(all(0 <= v <= 255 for v in made.values()), (rgb, made))
                self.assertLessEqual(max(abs(a - b) for a, b in zip(cm.seen(made), rgb)), 2, (channels, rgb, made))

    def test_each_colour_comes_from_the_lamp_that_has_it(self):
        self.assertEqual(cm.mix(WARM, (255, 199, 133)), {"Emitter Warm white": 255, "Red": 0, "Green": 0, "Blue": 0})
        self.assertEqual(cm.mix(SIX, (255, 140, 0)), {"White": 0, "Amber": 255, "Red": 0, "Green": 0, "Blue": 0})
        self.assertEqual(cm.mix(SIX, (0, 0, 255)), {"White": 0, "Amber": 0, "Red": 0, "Green": 0, "Blue": 255})
        self.assertEqual(cm.mix(SIX, (0, 0, 0)), {"White": 0, "Amber": 0, "Red": 0, "Green": 0, "Blue": 0})

    def test_plain_white_as_in_the_service_scenes(self):
        import service_template
        for rgb in COLOURS:
            text = "#%02x%02x%02x" % rgb
            self.assertEqual(cm.mix(RGBW, rgb), service_template.rgbw(text, True))
            self.assertEqual(cm.mix({"Red": 1, "Green": 2, "Blue": 3}, rgb), service_template.rgbw(text, False))

    def test_a_white_light_goes_from_cool_to_warm_and_does_not_pretend_to_be_blue(self):
        self.assertTrue(cm.tunable(RINGS))
        warm, cool, between = cm.mix(RINGS, (255, 199, 133)), cm.mix(RINGS, (219, 237, 255)), cm.mix(RINGS, (255, 240, 212))
        self.assertLessEqual(max(v for k, v in warm.items() if "Cool" in k), 1)
        self.assertEqual({v for k, v in warm.items() if "Warm" in k}, {255})
        self.assertLessEqual(max(v for k, v in cool.items() if "Warm" in k), 1)
        self.assertGreater(min(between.values()), 40)
        for rgb in ((0, 0, 255), (255, 0, 0), (0, 255, 0), (255, 0, 255)):
            self.assertEqual(cm.mix(RINGS, rgb), {})
        self.assertEqual(set(cm.mix(RINGS, (0, 0, 0)).values()), {0})
        self.assertEqual(cm.mix({"Dimmer": 1, "White": 2}, (255, 200, 100)), {})

    def test_what_nobody_can_know_is_left_alone(self):
        odd = {**RGBW, "UV": 5, "Emitter Indigo": 6, "Cyan": 7, "Magenta": 8, "Yellow": 9, "Amber": 10, "WarmWhiteFine": 11}
        self.assertEqual(set(cm.mix(odd, (200, 180, 160))), {*RGBW, "Amber"})

    def test_when_lamps_are_mixed(self):
        for mode, expected in (("Automatic", (False, False, True, True, True)), ("All lamps", (False, True, True, True, True)), (cm.MODES[2], (False,) * 5)):
            self.assertEqual(tuple(cm.mixes(c, mode) for c in ({"Red": 1, "Green": 2, "Blue": 3}, RGBW, SIX, WARM, RINGS)), expected, mode)


class Views(unittest.TestCase):
    def test_the_stage_shows_the_lamps_and_lights_without_them_as_before(self):
        import stage_overview
        import virtual_beams
        self.assertEqual(stage_overview.colour_of({"Red": 0, "Emitter Warm white": 100}), (100, 78, 52))
        self.assertEqual(stage_overview.colour_of({"Red": 0, "Emitter Indigo": 90}), (90, 90, 90))
        self.assertEqual(stage_overview.colour_of({"Red": 10, "White": 20, "Amber": 30, "UV": 90}), (90, 38, 110))
        state = lambda values: [round(c, 3) for c in virtual_beams.beam_state(values, 255)[4]]
        self.assertEqual(state({"Emitter Warm white": 255}), [1.0, .78, .52])
        self.assertEqual(state({"Emitter Warm white": 0}), [0, 0, 0])
        self.assertEqual(state({"Red": 0, "Green": 0, "Blue": 0, "Amber": 255}), [1.0, .55, 0])
        self.assertEqual(state({"Red": 51, "White": 51}), [.4, .2, .2])
        self.assertEqual(state({"Dimmer": 9}), [1, 1, 1])


class Palettes(unittest.TestCase):
    def test_a_colour_palette_keeps_every_lamp_and_an_older_pulse_still_opens_the_show(self):
        bank = {"Color": {"Warm": {"A": {"Red": 1, "Amber": 200, "UV": 3, "Emitter Warm white": 90}, "B": {"Red": 5}}}, "Position": {"P": {"A": {"Pan": 4}}}}
        programmer.validate_palettes(bank)
        plain, lamps = programmer.split_palettes(bank)
        for kind, titles in plain.items():
            for rows in titles.values():
                for row in rows.values():
                    self.assertFalse(set(row) - programmer.PALETTE_ATTRIBUTES[kind])
        self.assertEqual(lamps, {"Warm": {"A": {"Amber": 200, "UV": 3, "Emitter Warm white": 90}}})
        self.assertEqual(programmer.join_palettes(plain, json.loads(json.dumps(lamps))), bank)
        for damaged in (None, 5, {"Warm": 3}, {"Gone": {"A": {"Amber": 1}}}, {"Warm": {"A": {"Amber": 999, "Pan": 4, "UV": True}}}):
            self.assertEqual(programmer.join_palettes(programmer.split_palettes(bank)[0], damaged), programmer.split_palettes(bank)[0])
        with self.assertRaises(ValueError):
            programmer.validate_palettes({"Color": {"X": {"A": {"Pan": 4}}}})


class Console(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["XDG_CONFIG_HOME"] = os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="pulse-mix-")
        from enterprise_console import EnterpriseConsole
        cls.root = tk.Tk()
        cls.app = EnterpriseConsole(cls.root)
        cls.app.command_allowed = lambda *a, **k: True

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except tk.TclError:
            pass

    def setUp(self):
        from enterprise_pool import EnterprisePatch
        app = self.app
        app.patch = EnterprisePatch()
        app.patch.add_many([Fixture("Head", 1, 1, 5, {**RGBW, "Dimmer": 5}), Fixture("Six", 1, 10, 7, {**SIX, "Dimmer": 7}), Fixture("Rings", 1, 30, 9, dict(RINGS)),
                            Fixture("Front", 1, 50, 1, {"Dimmer": 1})])
        app.palettes = {}
        app.color_mixing.set("Automatic")

    def test_one_pick_gives_each_light_its_own_mix_and_one_undo(self):
        app = self.app
        app.patch.levels["Head"]["White"] = 77
        app.patch.levels["Six"].update(UV=33)
        app.program_colour((255, 199, 133), ["Head", "Six", "Rings", "Front"])
        self.assertEqual([app.patch.levels["Head"][c] for c in RGBW], [255, 199, 133, 77])               # as it always was
        self.assertEqual(app.patch.levels["Six"]["UV"], 33)
        self.assertGreater(app.patch.levels["Six"]["White"], 100)
        self.assertEqual({v for k, v in app.patch.levels["Rings"].items() if "Warm" in k}, {255})
        self.assertEqual(app.patch.levels["Front"], {"Dimmer": 0})
        app.undo_programming()
        self.assertEqual((app.patch.levels["Six"]["White"], app.patch.levels["Head"]["Red"], app.patch.levels["Rings"]["Emitter Warm white 1"]), (0, 0, 0))
        app.color_mixing.set("All lamps")
        app.program_colour((255, 199, 133), ["Head"])
        self.assertEqual([app.patch.levels["Head"][c] for c in RGBW], [122, 66, 0, 133])
        app.color_mixing.set(cm.MODES[2])
        app.patch.levels["Six"].update(White=5, Amber=6)
        app.program_colour((9, 8, 7), ["Six"])
        self.assertEqual([app.patch.levels["Six"][c] for c in ("Red", "Green", "Blue", "White", "Amber")], [9, 8, 7, 5, 6])

    def test_nobody_without_permission_changes_a_colour(self):
        from unittest import mock
        with mock.patch.object(self.app, "command_allowed", lambda *a, **k: False):
            self.app.program_colour((255, 0, 0), ["Six"])
        self.assertEqual(self.app.patch.levels["Six"]["Red"], 0)

    def test_the_show_file_keeps_the_lamps_of_a_palette(self):
        app = self.app
        app.patch.levels["Six"].update(Amber=210, Red=4)
        app.palettes = {"Color": {"Gold": programmer.capture_palette("Color", app.patch, ["Six"])}}
        self.assertEqual(app.palettes["Color"]["Gold"]["Six"]["Amber"], 210)
        path = os.path.join(tempfile.mkdtemp(), "show.json")
        app.write_project(path)
        with open(path, encoding="utf-8") as file:
            kept = json.load(file)
        self.assertEqual((kept["palettes"]["Color"]["Gold"]["Six"], kept["palette_lamps"]["Gold"]["Six"]["Amber"]), ({"Red": 4, "Green": 0, "Blue": 0, "White": 0}, 210))
        app.palettes = {}
        app.restore_project(path, recovery=False, confirm=False)
        self.assertEqual(app.palettes["Color"]["Gold"]["Six"]["Amber"], 210)
        app.patch.levels["Six"].update(Amber=0)
        app.program_palette("Color", "Gold")
        self.assertEqual(app.patch.levels["Six"]["Amber"], 210)


if __name__ == "__main__":
    unittest.main()
