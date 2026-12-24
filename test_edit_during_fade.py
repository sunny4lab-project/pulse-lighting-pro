"""A hand edit during a cue fade holds what was touched; everything else finishes the fade."""
import os
import tempfile
import time
import tkinter as tk
import unittest

os.environ.setdefault("XDG_CONFIG_HOME", tempfile.mkdtemp(prefix="pulse-edit-fade-"))
os.environ.setdefault("LOCALAPPDATA", os.environ["XDG_CONFIG_HOME"])
from enterprise_console import EnterpriseConsole
from patch_engine import Fixture

CHANNELS = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4, "Pan": 5, "PanFine": 6, "Tilt": 7, "TiltFine": 8}
DARK = dict.fromkeys(CHANNELS, 0)
BRIGHT = {**dict.fromkeys(CHANNELS, 200), "PanFine": 0, "TiltFine": 0}


class EditDuringFadeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as error:
            raise unittest.SkipTest(f"no display: {error}")
        cls.root.withdraw()
        cls.app = EnterpriseConsole(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.app.close() if hasattr(cls.app, "close") else cls.root.destroy()

    def setUp(self):
        app = self.app
        for name in ("One", "Two"):
            if name not in app.patch.fixtures:
                app.patch.add(Fixture(name, 1, 1 + 8 * len(app.patch.fixtures), 8, dict(CHANNELS)))
        self.names = ["One", "Two"]
        app.transition = app.hold_started = app.pending_effects = app.follow_at = None
        app.manual_overrides = {}
        for name in self.names:
            app.patch.levels[name].update(DARK)
        app.cues[(1, 0)] = {name: dict(BRIGHT) for name in self.names}
        app.cue_timing[(1, 0)] = {"fade_in": 4.0, "fade_out": 4.0, "delay": 0.0, "follow": None}
        app.go_cue((1, 0))
        self.at(1.0)

    def at(self, seconds):
        """Put the running fade ``seconds`` after its start and let it draw."""
        self.app.transition = (time.monotonic() - seconds, *self.app.transition[1:])
        self.app.advance_transition()

    def level(self, name, attribute):
        return self.app.patch.levels[name][attribute]

    def test_the_other_values_finish_their_fade(self):
        self.app.program_attributes({"Red": 30}, names=["One"])
        self.assertIsNotNone(self.app.transition, "one touched slider stopped the whole fade")
        self.at(2.0)
        self.assertEqual(self.level("One", "Red"), 30)
        self.assertTrue(80 < self.level("Two", "Red") < 120)
        self.at(4.1)
        self.assertEqual({k: v for k, v in self.app.patch.levels["One"].items() if k in CHANNELS}, {**BRIGHT, "Red": 30})
        self.assertEqual({k: v for k, v in self.app.patch.levels["Two"].items() if k in CHANNELS}, BRIGHT)
        self.app.release_overrides()
        self.at(4.1)
        self.assertEqual(self.level("One", "Red"), 200)

    def test_a_position_edit_keeps_its_fine_channel(self):
        self.app.program_attributes({"Pan": 30000}, names=["One"])
        aimed = (self.level("One", "Pan"), self.level("One", "PanFine"))
        self.at(4.1)
        self.assertEqual((self.level("One", "Pan"), self.level("One", "PanFine")), aimed)
        self.assertEqual(self.level("Two", "Pan"), 200)

    def test_undo_goes_to_the_finished_cue_not_a_half_faded_look(self):
        self.app.program_attributes({"Red": 30}, names=["One"])
        self.at(4.1)
        self.app.restore_programmer(self.app.history.undo(self.app.programmer_state()))
        for name in self.names:
            self.assertEqual((self.level(name, "Red"), self.level(name, "Dimmer")), (200, 200))

    def test_release_during_the_fade_still_reaches_the_cue(self):
        self.app.program_attributes({"Red": 30}, names=["One"])
        self.app.release_overrides()
        self.at(4.1)
        for name in self.names:
            self.assertEqual((self.level(name, "Red"), self.level(name, "Dimmer")), (200, 200))

    def test_a_held_fade_stays_held_and_resumes(self):
        self.app.hold_cue()
        self.app.program_attributes({"Red": 30}, names=["One"])
        self.assertIsNotNone(self.app.hold_started)
        self.app.hold_cue()
        self.assertIsNone(self.app.hold_started)
        self.at(4.1)
        self.assertEqual((self.level("One", "Red"), self.level("Two", "Red")), (30, 200))


if __name__ == "__main__":
    unittest.main()
