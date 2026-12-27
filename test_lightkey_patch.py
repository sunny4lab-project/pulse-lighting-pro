"""Patching a whole Lightkey project, and light profiles that travel with the show (Phase 8, fixes 2 and 5). Simulated only."""
import json
import os
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

import lightkey_patch
import show_profiles
from enterprise_pool import EnterprisePatch
from patch_engine import Fixture
from quick_output import auto_config
from show_project import load_show, save_show

LOOP = {"1": {"protocol": "Art-Net", "host": "127.0.0.1"}, "2": {"protocol": "Art-Net", "host": "127.0.0.1"}}
WASH = {"manufacturer": "Maker", "model": "Ring wash", "footprint": 12, "documentation": "test", "protected": [12],
        "channels": {"Pan": 1, "Tilt": 2, "Dimmer": 3, "Shutter": 4, "WarmWhite": 5, "WarmWhiteFine": 6, "White": 7, "WarmWhite (ch 8)": 8, "CoolWhite": 9,
                     "Area Option": 10, "Zoom": 11, "Reset": 12},
        "ranges": {"4": [[0, 3, "Shutter open"], [4, 255, "Strobe"]], "10": [[0, 22, "Area 1, 2, 3"], [23, 68, "Area 2"], [69, 91, "No Function"], [92, 255, "Area 1"]],
                   "12": [[70, 74, "Reset"]]}, "intensity": [3, 5, 6, 7, 8, 9]}
SPOT = {"manufacturer": "Maker", "model": "Lamp spot", "footprint": 5, "documentation": "test", "protected": [5],
        "channels": {"Pan": 1, "Tilt": 2, "Dimmer": 3, "Strobe (ch 4)": 4, "Lamp / Reset": 5},
        "ranges": {"4": [[0, 3, "Dark"], [4, 103, "Pulse strobe"], [104, 107, "Open"], [108, 251, "Strobe"], [252, 255, "Open"]],
                   "5": [[100, 105, "Lamp off"], [200, 205, "Lamp on"], [240, 255, "Reset"]]}, "intensity": [3]}
BAR = {"manufacturer": "Maker", "model": "Tilt bar", "footprint": 7, "documentation": "test", "protected": [7],
       "channels": {"Dimmer": 0, "Y-Axis Motor": 1, "Y-Axis Motor Speed": 2, "Red": 3, "Green": 4, "Blue": 5, "White": 6, "Reset": 7},
       "ranges": {"7": [[150, 255, "Reset"]]}, "intensity": [3, 4, 5, 6]}


def items():
    use = lambda *rows: {"patched": [{"universe": u, "address": a, "name": n} for n, u, a in rows]}
    return [{"profile": WASH, "meta": use(("MH2", 1, 13), ("MH1", 1, 1))}, {"profile": SPOT, "meta": use(("MH5", 1, 40), ("MH6", 2, 1))},
            {"profile": BAR, "meta": use(("B1", 1, 60), ("B1", 1, 70))}, {"profile": BAR, "meta": {}}], []


class AdaptTests(unittest.TestCase):
    def test_rings_of_white_become_colours_and_all_rings_are_on(self):
        p, notes = lightkey_patch.adapt(WASH)
        self.assertEqual({p["channels"][n] for n in ("Emitter Warm white 1", "Emitter Warm white 2", "Emitter Cool white 1", "Emitter Cool white 2")}, {5, 7, 8, 9})
        self.assertEqual(p["defaults"], {"10": 0})
        self.assertTrue(any("Area 1, 2, 3" in note for note in notes))
        levels = lightkey_patch.first_levels(p)
        self.assertEqual((levels["Dimmer"], levels["Shutter"], levels["Emitter Warm white 1"], levels["Pan"]), (0, 0, 255, 128))

    def test_a_strobe_channel_with_open_and_dark_is_the_shutter(self):
        p, notes = lightkey_patch.adapt(SPOT)
        self.assertEqual(p["channels"]["Shutter"], 4)
        self.assertEqual(lightkey_patch.first_levels(p)["Shutter"], 255)
        self.assertTrue(any("lamp" in note for note in notes))

    def test_a_bar_gets_tilt_and_raising_its_dimmer_shows_white(self):
        p, _notes = lightkey_patch.adapt(BAR)
        self.assertEqual(p["channels"]["Tilt"], 1)
        levels = lightkey_patch.first_levels(p)
        self.assertEqual((levels["White"], levels["Red"], levels["Dimmer"], levels["Tilt"]), (255, 0, 0, 128))

    def test_nothing_changes_for_an_ordinary_light(self):
        plain = {"manufacturer": "M", "model": "Head", "footprint": 4, "channels": {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}, "ranges": {}}
        p, notes = lightkey_patch.adapt(plain)
        self.assertEqual((p["channels"], notes, p.get("defaults")), (plain["channels"], [], None))

    def test_groups_of_neighbours(self):
        got = lightkey_patch.group_names(["MH10", "MH9", "MH11", "P1", "MH13", "Haze"])
        self.assertEqual(got, {"MH9": "MH9-MH11", "MH10": "MH9-MH11", "MH11": "MH9-MH11", "MH13": "MH13", "P1": "P1", "Haze": "Haze"})


class OwnFolder(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        env = mock.patch.dict("os.environ", {"XDG_CONFIG_HOME": self.folder.name, "LOCALAPPDATA": self.folder.name})
        env.start()
        self.addCleanup(env.stop)


class ProjectTests(OwnFolder):
    def rows(self):
        with mock.patch("fixture_formats.read_profile_file", return_value=items()):
            return lightkey_patch.read("rig.lightkeyproj")

    def patch(self):
        patch, rows = EnterprisePatch(), self.rows()
        patch.add_many([r["fixture"] for r in rows])
        show_profiles.remember(patch, [r["profile"] for r in rows])
        return patch

    def test_names_addresses_and_a_repeated_name(self):
        self.assertEqual([(r["fixture"].name, r["fixture"].universe, r["fixture"].address) for r in self.rows()],
                         [("MH1", 1, 1), ("MH2", 1, 13), ("MH5", 1, 40), ("B1", 1, 60), ("B1 (2)", 1, 70), ("MH6", 2, 1)])

    def test_a_file_without_lights_says_what_to_do(self):
        with mock.patch("fixture_formats.read_profile_file", return_value=([{"profile": BAR, "meta": {}}], [])):
            with self.assertRaisesRegex(ValueError, "No patched lights"):
                lightkey_patch.read("empty.lightkeyproj")

    def test_the_show_brings_its_profiles_to_another_computer(self):
        patch, path = self.patch(), os.path.join(self.folder.name, "rig.json")
        safe = lambda p: {r["entry"]["name"]: r["entry"]["safe_slots"] for r in auto_config(p, LOOP, {}, show_profiles.catalog_for(p), {})["fixtures"]}
        here = safe(patch)
        save_show(path, patch, {})
        other = load_show(path)[0]
        self.assertEqual(len(other.show_profiles), 3)
        self.assertEqual(safe(other), here)
        self.assertEqual(here["MH1"][9], 0, "all rings, not 'No Function'")
        self.assertFalse(os.path.exists(os.path.join(self.folder.name, "PulseLightingPro", "fixture_profiles")), "the operator's folder is not written")
        save_show(path, other, {})                          # and once more, from the other computer
        self.assertEqual(safe(load_show(path)[0]), here)

    def test_the_operators_own_profile_wins(self):
        from profile_library import save_profile
        patch = self.patch()
        mine = dict(patch.show_profiles[0], defaults={"10": 5})
        save_profile(mine)
        light = next(f for f in patch.fixtures.values() if f.channels == mine["channels"])
        from safe_frame import profile_for
        self.assertEqual(profile_for(light, {}, show_profiles.catalog_for(patch))[0]["defaults"], {"10": 5})

    def test_only_profiles_in_use_are_saved_and_damage_is_refused(self):
        patch, path = self.patch(), os.path.join(self.folder.name, "rig.json")
        patch.remove(["B1", "B1 (2)"])
        save_show(path, patch, {})
        data = json.loads(Path(path).read_text())
        self.assertEqual({p["model"] for p in data["light_profiles"]}, {"Ring wash", "Lamp spot"})
        for bad in ({"a": 1}, [{"model": "x"}], [data["light_profiles"][0]] * 2, [None]):
            Path(path).write_text(json.dumps({**data, "light_profiles": bad}))
            with self.assertRaises(ValueError):
                load_show(path)

    def test_a_show_without_known_profiles_is_written_as_before(self):
        patch, path = EnterprisePatch(), os.path.join(self.folder.name, "plain.json")
        patch.add(Fixture("One", 1, 1, 2, {"Dimmer": 1, "Fog": 2}))
        save_show(path, patch, {})
        self.assertNotIn("light_profiles", json.loads(Path(path).read_text()))


class WindowTests(OwnFolder):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as error:
            raise unittest.SkipTest(f"no display: {error}")
        cls.addClassCleanup(cls.root.destroy)
        cls.root.withdraw()
        from enterprise_console import EnterpriseConsole
        cls.app = EnterpriseConsole(cls.root)

    def setUp(self):
        super().setUp()
        self.app.patch.remove(list(self.app.patch.fixtures))
        self.app.patch.simulation_only = False
        with mock.patch("fixture_formats.read_profile_file", return_value=items()):
            self.window = lightkey_patch.open_lightkey_patch(self.app, "rig.lightkeyproj")
        self.addCleanup(self.window.window.destroy)

    def test_choose_one_line_and_add(self):
        window, app = self.window, self.app
        self.assertEqual(len(window.chosen()), 6)
        self.assertIn("2 DMX lines", window.status.cget("text"))
        window.boxes[2].set(False)
        window.mark()
        self.assertEqual(window.button.cget("text"), "Add 5 lights to the show")
        window.add()
        self.assertEqual(set(app.patch.fixtures), {"MH1", "MH2", "MH5", "B1", "B1 (2)"})
        self.assertTrue(app.patch.blackout)
        self.assertEqual({app.patch.levels[n]["Dimmer"] for n in app.patch.fixtures}, {0})
        self.assertEqual(app.patch.levels["MH5"]["Shutter"], 255)
        window.boxes[1].set(True)
        window.mark()
        self.assertEqual([r["fixture"].name for r in window.chosen()], [], "lights in the show are not offered again")

    def test_refused_while_output_runs_and_nothing_half_added(self):
        with mock.patch.object(self.app, "live_output", mock.Mock(running=True)):
            self.window.add()
        self.assertIn("Turn Output off", self.window.status.cget("text"))
        self.assertFalse(self.app.patch.fixtures)
        self.app.patch.add(Fixture("In the way", 1, 62, 3, {"Dimmer": 1}))
        with self.assertRaisesRegex(ValueError, "In the way uses these channels"):
            lightkey_patch.add(self.app, self.window.rows)
        self.assertEqual(list(self.app.patch.fixtures), ["In the way"])


if __name__ == "__main__":
    unittest.main()
