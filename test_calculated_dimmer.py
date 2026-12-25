"""RGB, RGBW and RGBA lights without a dimmer channel: Pulse dims their colours. Simulated only."""
import json
import os
import tempfile
import unittest

import fixture_pixels as fp
from fixture_formats import build_profile
from fixture_intelligence import validate_profile
from patch_engine import Fixture, Patch
from quick_output import auto_config, home_frame, live_ranges

RGB = {"Red": 1, "Green": 2, "Blue": 3, "Dimmer": 0}
RGBA = {"Red": 1, "Green": 2, "Blue": 3, "Amber": 4, "Dimmer": 0}


def rig(channels=RGB, size=3):
    patch = Patch()
    patch.add(Fixture("Head", 1, 1, 5, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4, "White": 5}, "H"))
    patch.add(Fixture("Bar", 1, 6, size, dict(channels), "B"))
    patch.add(Fixture("Next", 1, 6 + size, 4, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}, "N"))
    return patch


class FrameTests(unittest.TestCase):
    def test_new_fixture_is_dark(self):
        self.assertFalse(any(rig().frames()[1]))

    def test_dimmer_dims_the_colours_and_touches_no_neighbour(self):
        patch = rig()
        patch.blackout = False
        patch.levels["Bar"].update(Red=200, Green=100, Blue=0, Dimmer=128)
        frame = patch.frames()[1]
        self.assertEqual(list(frame[5:8]), [100, 50, 0])
        self.assertFalse(any(frame[:5]) or any(frame[8:]))
        patch.levels["Bar"]["Dimmer"] = 0
        self.assertFalse(any(patch.frames()[1]))

    def test_blackout(self):
        patch = rig()
        patch.levels["Bar"].update(Red=255, Dimmer=255)
        patch.blackout = True
        self.assertFalse(any(patch.frames()[1]))

    def test_a_light_that_could_never_be_dark_is_refused(self):
        for channels in ({"Dimmer": 0, "Strobe": 1}, {"Dimmer": 0}, {"Red": 1}, {"Dimmer": 0, "Red": 1, "Pan": 0}, {"Dimmer": 1, "Red": 1}):
            with self.assertRaises(ValueError, msg=str(channels)):
                Patch().add(Fixture("X", 1, 1, 3, channels, "G"))

    def test_the_production_switch_turns_segments_off(self):
        from unittest import mock
        with mock.patch.object(fp, "SEGMENTS", False):
            channels = {"Dimmer": 1, "Red": 2, "Pixel 1 Red": 3, "Pixel 2 Red": 4}
            self.assertIsNone(fp.layout(channels))
            self.assertFalse(fp.may_send("Pixel 1 Red", channels))


class ProfileTests(unittest.TestCase):
    def made(self, *functions):
        return build_profile("Maker", "Bar", "3ch", [(f, f or "Macro") for f in functions], documentation="", source="test", license_name="")[0]

    def test_a_mode_without_a_dimmer_can_be_imported(self):
        profile = self.made("Red", "Green", "Blue")["profile"]
        self.assertEqual(profile["channels"], RGB)
        self.assertEqual(validate_profile(json.loads(json.dumps(profile)))["channels"], RGB)

    def test_a_mode_without_light_still_cannot(self):
        self.assertIsNone(self.made("Pan", "Tilt", None))


class OutputTests(unittest.TestCase):
    """The way of the real output, with a loopback route that is never opened."""

    def output(self, channels, size):
        from installation_output import Installation
        patch = rig(channels, size)
        profiles = {n: {"manufacturer": "Maker", "model": n, "footprint": f.footprint, "channels": f.channels} for n, f in patch.fixtures.items()}
        config = auto_config(patch, {"1": {"protocol": "Art-Net", "host": "127.0.0.1"}}, {n: {"profile": p} for n, p in profiles.items()})
        return patch, Installation(patch, config[0] if isinstance(config, tuple) else config)

    def test_home_frame_is_dark_and_every_colour_is_driven(self):
        patch = rig(RGBA, 4)
        slots, _rows = home_frame(patch.fixtures["Bar"], {"manufacturer": "M", "model": "B", "footprint": 4, "channels": RGBA}, "test")
        self.assertEqual(slots, [0, 0, 0, 0])
        self.assertEqual(set(live_ranges(patch.fixtures["Bar"])), {"Red", "Green", "Blue", "Amber"})

    def test_safe_frame_and_sent_values(self):
        for channels, size in ((RGB, 3), (RGBA, 4)):
            patch, output = self.output(channels, size)
            self.assertEqual(output.composed, {"Bar"})
            self.assertFalse(any(output.plan.safe_frames()[1][5:5 + size]))

    def test_a_safe_frame_that_shines_is_refused(self):
        from installation_output import Installation
        patch, output = self.output(RGB, 3)
        config = json.loads(json.dumps(output.config))
        record = next(r for r in config["fixtures"] if r["entry"]["name"] == "Bar")
        record["entry"]["safe_slots"][0] = 40
        with self.assertRaises(ValueError):
            Installation(patch, config)


class ConsoleTests(unittest.TestCase):
    """The whole console: program, master, group master, blackout, save and reopen. The bytes are the ones the output worker
    is given (Installation.snapshot, then the encoder); no output session runs, so a slow test computer changes nothing."""

    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        try:
            cls.root = tk.Tk()
        except tk.TclError as error:
            raise unittest.SkipTest(f"no display: {error}")
        cls.addClassCleanup(cls.root.destroy)
        cls.root.withdraw()
        from enterprise_console import EnterpriseConsole
        cls.app = EnterpriseConsole(cls.root)
        cls.app.patch.fixtures.clear()
        cls.app.patch.levels.clear()
        cls.app.patch.add(Fixture("Guard", 1, 397, 3, {"Dimmer": 1, "Red": 2, "Green": 3}, "Guard"))
        cls.app.patch.add(Fixture("RGB bar", 1, 400, 3, dict(RGB), "Bars"))

    def line(self):
        from installation_output import Installation
        output = Installation(self.app.patch, auto_config(self.app.patch, {"1": {"protocol": "Art-Net", "host": "127.0.0.1"}}))
        frame = output.plan.encode(output.snapshot(self.app))[1]
        return list(frame[396:399]), list(frame[399:402])

    def test_everything_that_makes_it_brighter_or_dark(self):
        app = self.app
        app.set_black(False)
        app.program_attributes({"Dimmer": 255, "Red": 200, "Green": 100, "Blue": 50}, names=["RGB bar"])
        self.assertEqual(self.line(), ([0, 0, 0], [200, 100, 50]))
        app.master.set(50)
        self.assertEqual(self.line()[1], [100, 50, 25])
        app.master.set(100)
        app.group_masters["Bars"] = 50
        self.assertEqual(self.line()[1], [100, 50, 25])
        app.group_masters["Bars"] = 100
        app.set_black(True)
        self.assertEqual(self.line(), ([0, 0, 0], [0, 0, 0]))
        app.set_black(False)
        self.assertEqual(self.line()[1], [200, 100, 50])

        path = os.path.join(tempfile.mkdtemp(prefix="pulse-dimmerless-"), "Bar.json")
        app.write_project(path)
        app.program_attributes({"Red": 1}, names=["RGB bar"])
        app.restore_project(path, recovery=False, confirm=False)
        self.assertEqual(app.patch.fixtures["RGB bar"].channels, RGB)
        self.assertEqual(app.patch.levels["RGB bar"]["Red"], 200)


if __name__ == "__main__":
    unittest.main()
