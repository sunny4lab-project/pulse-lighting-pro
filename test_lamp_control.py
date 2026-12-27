"""Lamp on: only a documented command, only on request, five seconds, ended by blackout (Phase 8, fix 3). Loopback only."""
import time
import tkinter as tk
import unittest
from unittest import mock

import lamp_control
import show_profiles
from patch_engine import Fixture
from test_quick_output import LiveOutputTests as Rig
from quick_output import LiveOutput

SPOT = {"manufacturer": "Maker", "model": "Lamp spot", "footprint": 5, "documentation": "test", "protected": [5],
        "channels": {"Pan": 1, "Tilt": 2, "Dimmer": 3, "Shutter": 4, "Lamp / Reset": 5}, "intensity": [3],
        "ranges": {"4": [[0, 3, "Dark"], [4, 255, "Open"]], "5": [[100, 105, "Lamp off"], [200, 205, "Lamp on"], [210, 255, "Reset"]]}}


class CommandTests(unittest.TestCase):
    def test_only_a_clear_lamp_on(self):
        self.assertEqual(lamp_control.command(SPOT), (5, 202))
        for label in ("Lamp off", "Reset", "Lamp on / reset", "Lamp", "Lamp on after reset"):
            self.assertIsNone(lamp_control.command({"ranges": {"5": [[200, 205, label]]}}), label)
        self.assertIsNone(lamp_control.command({"ranges": {"5": [[200, 205, "Lamp on"], [190, 255, "Reset"]]}}), "shared with another command")
        self.assertIsNone(lamp_control.command(None))


class LampTests(Rig):
    """On the rig of test_quick_output: real output to 127.0.0.1."""
    for _name in [n for n in dir(Rig) if n.startswith("test_")]:
        locals()[_name] = None
    del _name

    def setUp(self):
        super().setUp()
        for i, name in enumerate(("Spot 1", "Spot 2")):
            self.patch.add(Fixture(name, 1, 101 + 10 * i, 5, dict(SPOT["channels"]), "Spots"))
        show_profiles.remember(self.patch, [SPOT])
        self.live = self.app.live_output = LiveOutput(self.app)
        self.addCleanup(self.live.stop)

    def on(self):
        self.patch.blackout = True
        self.assertTrue(self.live.start(), self.live.message)
        self.frame(lambda f: f[0] == 128)
        self.patch.blackout = False
        self.frame(lambda f: True)

    def test_refused_until_everything_is_right(self):
        with self.assertRaisesRegex(ValueError, "Turn Output on"):
            lamp_control.switch_on(self.app, ["Spot 1"])
        self.on()
        self.patch.blackout = True
        with self.assertRaisesRegex(ValueError, "Release blackout"):
            lamp_control.switch_on(self.app, ["Spot 1"])
        self.patch.blackout = False
        self.app.command_allowed = lambda *_a, **_k: False
        with self.assertRaisesRegex(ValueError, "Sign in"):
            lamp_control.switch_on(self.app, ["Spot 1"])
        self.app.command_allowed = lambda *_a, **_k: True
        with self.assertRaisesRegex(ValueError, "with a lamp"):
            lamp_control.switch_on(self.app, ["MH25"])

    def test_only_that_channel_for_that_time(self):
        self.on()
        before = self.frame(lambda f: f[104] == 0)
        with mock.patch.object(lamp_control, "HOLD", .6):
            started = time.monotonic()
            self.assertEqual(lamp_control.switch_on(self.app, ["Spot 1"]), ["Spot 1"])
            with self.assertRaisesRegex(ValueError, "Wait"):
                lamp_control.switch_on(self.app, ["Spot 2"])
        lit = self.frame(lambda f: f[104] == 202)
        self.assertEqual([i for i in range(512) if lit[i] != before[i]], [104], "no other channel, no other light")
        after = self.frame(lambda f: f[104] == 0, 3)
        self.assertLess(time.monotonic() - started, 1.5)
        self.assertEqual(after, before)

    def test_blackout_ends_it_and_it_does_not_come_back(self):
        self.on()
        lamp_control.switch_on(self.app, ["Spot 1", "Spot 2"])
        self.frame(lambda f: f[104] == 202 and f[114] == 202)
        self.patch.blackout = True
        self.frame(lambda f: f[104] == 0 and f[114] == 0)
        self.patch.blackout = False
        end = time.monotonic() + .6
        while time.monotonic() < end:
            self.assertEqual(self.frame(lambda f: True)[104], 0)

    def test_without_a_request_the_frames_are_the_same_object(self):
        frames = {1: b"x"}
        self.assertIs(lamp_control.overlay(self.app, frames), frames)

    def test_the_window_asks_first_each_time(self):
        self.app.set_black = lambda value: setattr(self.patch, "blackout", value)
        self.on()
        window = lamp_control.open_lamps(self.app)
        self.assertEqual(window.tree.selection(), ("Spot 1", "Spot 2"))
        self.assertEqual(str(window.button.cget("state")), "disabled")
        window.clear.set(True)
        window.look()
        self.assertEqual(str(window.button.cget("state")), "normal")
        window.button.invoke()
        self.assertTrue(lamp_control.active(self.app))
        self.assertFalse(window.clear.get())
        self.assertEqual(str(window.button.cget("state")), "disabled")


if __name__ == "__main__":
    unittest.main()
