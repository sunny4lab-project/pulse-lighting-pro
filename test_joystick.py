"""A joystick aims the chosen lights and nothing else. Made-up sticks only: no controller, no MIDI port and no light is used."""
import ctypes
import os
import struct
import sys
import tempfile
import types
import tkinter as tk
import unittest
from unittest import mock

import gamepad
import joystick
from operator_preferences import validate_preferences
from patch_engine import Fixture

FINE = {"Dimmer": 1, "Pan": 2, "PanFine": 3, "Tilt": 4, "TiltFine": 5}
COARSE = {"Dimmer": 1, "Pan": 2, "Tilt": 3}


class Pad:
    """Stands for gamepad.Gamepad."""
    name, problem, state = "Made up", "", (0.0, 0.0, False)

    def read(self):
        return self.state


class Usb:
    """Stands for usb_joystick.UsbStick."""
    name, problem, axes = "Desk stick", "", None

    def read(self):
        return dict(self.axes) if self.axes is not None else None

    def close(self):
        self.closed = True


class Pieces(unittest.TestCase):
    def test_the_middle_is_still_and_the_push_begins_gently(self):
        self.assertEqual([joystick.bend(v) for v in (0, .1, -.12, 1, -1)], [0, 0, 0, 1, -1])
        self.assertLess(joystick.bend(.5), .2)
        self.assertEqual(joystick.bend(-.5), -joystick.bend(.5))

    def test_settings_that_make_no_sense_are_left_out(self):
        good = {"pad": True, "midi_on": True, "midi": {"right": ["pitch:1", .5, 1.0], "up": ["cc:1:1", 0, 1]}, "speed": "Slow", "turn_pan": True, "turn_tilt": False}
        kept = joystick.clean(good)
        self.assertEqual(kept["midi"]["up"], ["cc:1:1", 0.0, 1.0])
        self.assertEqual(joystick.clean(kept), kept)
        for wrong in (None, 5, [], {"midi": 3}, {"midi": {"right": ["cc:1:200", 0, 1]}}, {"midi": {"right": ["cc:0:1", 0, 1]}}, {"midi": {"right": ["pitch:1", .5, .6]}},
                      {"midi": {"right": ["pitch:1", float("nan"), 1]}}, {"midi": {"aside": ["pitch:1", 0, 1]}}, {"speed": "Warp"}, {"pad": 1}):
            with self.subTest(wrong=wrong):
                self.assertEqual(joystick.clean(wrong), joystick.clean({}))
        self.assertEqual(validate_preferences({"joystick": good})["joystick"], kept)
        self.assertNotIn("joystick", validate_preferences({"joystick": "on"}))

    def test_learning_a_direction(self):
        now = [0.0]
        learner = joystick.Learner("right", lambda: now[0])
        for value in (.5, .52, .5):                                               # a touch
            learner.hear("pitch:1", value)
        now[0] = 1
        self.assertIsNone(learner.found())
        for value in (.6, .9, 1.0, .7, .5):
            learner.hear("pitch:1", value)
        learner.hear("cc:1:74", .4)                                               # something else moved a little
        self.assertIsNone(learner.found())                                        # not quiet yet
        now[0] = 2
        self.assertEqual(learner.found(), ["pitch:1", .5, 1.0])

    def test_the_first_controller_and_one_that_goes(self):
        now, system = [0.0], mock.Mock()
        system.find.return_value = None
        pad = gamepad.Gamepad(system, lambda: now[0])
        self.assertIsNone(pad.read())
        pad.read()
        self.assertEqual(system.find.call_count, 1)                               # not searched at every look
        now[0], system.find.return_value, system.read.return_value = 3, (7, "Pad"), (2.0, -.5, True)
        self.assertEqual((pad.read(), pad.name), ((1.0, -.5, True), "Pad"))
        system.read.return_value = None
        self.assertEqual((pad.read(), pad.name), (None, ""))
        now[0], system.read.side_effect = 9, OSError("gone")
        self.assertIsNone(pad.read())
        self.assertIn("gone", pad.problem)
        system.read.side_effect, system.read.return_value = None, (float("nan"), 0, False)
        now[0] = 19
        self.assertIsNone(pad.read())

    def test_windows_and_linux_read_the_left_stick(self):
        windows = gamepad.Windows.__new__(gamepad.Windows)

        def call(index, pointer):
            if index != 1:
                return 1167
            pad = pointer._obj
            pad.lx, pad.ly, pad.buttons = 32767, -32768, 0x0100
            return 0
        windows.call = call
        self.assertEqual((windows.find()[0], windows.read(1), windows.read(0)), (1, (1.0, -1.0, True), None))
        self.assertEqual(ctypes.sizeof(gamepad.Windows.Pad), 16)
        if sys.platform == "win32":
            return
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "js0")
            event = lambda value, kind, number: struct.pack("IhBB", 0, value, kind, number)
            with open(path, "wb") as out:
                out.write(event(16384, 0x82, 0) + event(-32767, 2, 1) + event(9, 2, 3) + event(1, 1, 4))
            linux = gamepad.Linux(os.path.join(folder, "js*"))
            right, up, fine = linux.read(linux.find()[0])
            self.assertAlmostEqual(right, .5, places=2)
            self.assertEqual((up, fine), (1.0, True))
            os.close(linux.file)

    def test_usb_sticks_of_windows_and_linux(self):
        import usb_joystick
        windows = usb_joystick.Windows.__new__(usb_joystick.Windows)
        windows.number = None

        def call(number, pointer):
            state = pointer._obj
            self.assertEqual((state.size, state.flags), (52, 0xFF))
            if number != 2:
                return 167
            state.x, state.y, state.rz = 65535, 0, 32767
            return 0
        windows.call = call
        stick = usb_joystick.UsbStick(windows)
        found = stick.read()
        self.assertEqual((stick.name, found["x"], found["y"], round(found["rz"], 2)), ("USB joystick 3", 1.0, 0.0, .5))
        if sys.platform == "win32":
            return
        with tempfile.TemporaryDirectory() as folder:
            event = lambda value, kind, number: struct.pack("IhBB", 0, value, kind, number)
            with open(os.path.join(folder, "js0"), "wb") as out:
                out.write(event(32767, 0x82, 0) + event(-32768, 2, 1) + event(1, 1, 0) + event(0, 2, 5))
            stick = usb_joystick.UsbStick(usb_joystick.Linux(os.path.join(folder, "js*")))
            found = stick.read()
            self.assertEqual((found["a0"], found["a1"], round(found["a5"], 2), set(found)), (1.0, 0.0, .5, {"a0", "a1", "a5"}))
            stick.close()
            self.assertEqual((stick.name, stick.system.file), ("", None))

    def test_a_usb_stick_that_goes_or_cannot_be_read(self):
        import usb_joystick
        now, system = [0.0], mock.Mock()
        system.find.return_value = None
        stick = usb_joystick.UsbStick(system, lambda: now[0])
        self.assertIsNone(stick.read())
        stick.read()
        self.assertEqual(system.find.call_count, 1)
        now[0], system.find.return_value, system.read.return_value = 3, "Stick", {"x": 1.4, "y": -.2}
        self.assertEqual((stick.read(), stick.name), ({"x": 1.0, "y": 0.0}, "Stick"))
        system.read.side_effect = OSError("gone")
        self.assertEqual((stick.read(), stick.name), (None, ""))
        self.assertIn("gone", stick.problem)

    @unittest.skipUnless(sys.platform == "darwin", "the Mac's own part")
    def test_the_joystick_list_of_macos_answers(self):
        import usb_joystick
        stick = usb_joystick.UsbStick()
        self.assertEqual(stick.problem, "")
        found = stick.read()
        self.assertTrue(found is None or len(found) >= 2)
        stick.close()

    @unittest.skipUnless(sys.platform == "darwin", "the Mac's own framework")
    def test_the_framework_of_macos_answers(self):
        """Without a controller it says so; with one it gives three numbers. Both are read from the real framework."""
        found = gamepad.Mac().find()
        self.assertTrue(found is None or isinstance(found[1], str))
        self.assertEqual(gamepad.Mac().ask(None, "count", ctypes.c_ulong), 0)


class Moving(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"No display: {exc}")
        from enterprise_console import EnterpriseConsole
        cls.app = EnterpriseConsole(cls.root)
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        cls.app.quit() if hasattr(cls.app, "quit") else cls.root.destroy()

    def setUp(self):
        from enterprise_pool import EnterprisePatch
        app = self.app
        app.patch = EnterprisePatch()
        app.patch.add_many([*(Fixture(f"Head {n}", 1, n * 5 + 1, 5, dict(FINE), "Heads") for n in range(3)), Fixture("Old head", 1, 40, 3, dict(COARSE), "Heads"), Fixture("Front", 1, 60, 1, {"Dimmer": 1}, "Front")])
        for n in range(3):
            app.patch.levels[f"Head {n}"].update({"Pan": 40 * (n + 1), "Tilt": 100})
        app.movement_limits, app.manual_overrides, app.transition, app.cue_baseline = {}, {}, None, None
        app.cues.clear()
        app.refresh_table()
        app.set_selection([])
        self.now, self.pad, self.usb = 100.0, Pad(), Usb()
        self.stick = joystick.Joystick(app, self.pad, lambda: self.now, self.usb)
        self.stick.settings = joystick.clean({"pad": True, "speed": "Normal"})
        was, app.joystick = app.joystick, self.stick
        self.addCleanup(setattr, app, "joystick", was)
        self.addCleanup(app.operator_preferences.pop, "joystick", None)

    def at(self, name, axis="Pan"):
        levels = self.app.patch.levels[name]
        return levels[axis] * 256 + levels.get(axis + "Fine", 0) if axis + "Fine" in levels else levels[axis] * 257

    def hold(self, seconds, right=0.0, up=0.0, fine=False):
        self.pad.state = (right, up, fine)
        for _ in range(round(seconds / .04)):
            self.now += .04
            self.stick.tick()

    def test_each_chosen_light_moves_from_its_own_place_and_stays(self):
        app = self.app
        app.set_selection(["Head 0", "Head 1", "Front"])
        before = {n: self.at(n) for n in ("Head 0", "Head 1", "Head 2")}
        others = {n: dict(v) for n, v in app.patch.levels.items()}
        self.hold(.04)
        self.hold(1.2, right=1.0)
        moved = {n: self.at(n) - before[n] for n in before}
        self.assertAlmostEqual(moved["Head 0"], 65535 * 1.2 / 12, delta=400)       # a tenth of the whole range in a tenth of 12 s
        self.assertAlmostEqual(moved["Head 0"], moved["Head 1"], delta=2)
        self.assertEqual(moved["Head 2"], 0)
        self.assertEqual((self.at("Head 0", "Tilt"), app.patch.levels["Head 0"]["Dimmer"], app.patch.levels["Front"]), (25600, others["Head 0"]["Dimmer"], others["Front"]))
        place = self.at("Head 0")
        self.hold(3)                                                              # let go: the spring brings the stick back, not the light
        self.assertEqual(self.at("Head 0"), place)
        self.assertIsNone(self.stick.push)
        app.undo_programming()
        self.assertEqual({n: self.at(n) for n in before}, before)                 # one push, one step
        self.hold(1.2, up=-1.0, fine=True)
        self.assertAlmostEqual(25600 - self.at("Head 0", "Tilt"), 65535 * 1.2 / 12 / 4, delta=200)

    def test_without_a_choice_nothing_moves(self):
        before = {n: dict(v) for n, v in self.app.patch.levels.items()}
        self.assertEqual(len(self.app.programmer_targets()), 5)                   # a slider would mean all of them
        self.hold(2, right=1.0, up=1.0)
        self.assertEqual({n: dict(v) for n, v in self.app.patch.levels.items()}, before)
        self.assertIn("Choose", self.stick.words)
        self.app.set_selection(["Front"])
        self.hold(.6)
        self.hold(1, right=1.0)
        self.assertIn("None of", self.stick.words)

    def test_limits_permission_and_switched_off(self):
        app = self.app
        app.set_selection(["Head 0", "Head 1"])
        app.movement_limits = {"Head 0": {"Pan": (10000, 11000)}}
        self.hold(6, right=1.0)
        self.assertEqual(self.at("Head 0"), 11000)
        self.assertGreater(self.at("Head 1"), 40000)
        self.hold(1)
        place = self.at("Head 1")
        with mock.patch.object(app, "command_allowed", lambda *a, **k: False):
            self.hold(1, right=-1.0)
        self.assertEqual(self.at("Head 1"), place)
        self.assertIn("Locked", self.stick.words)
        self.hold(1)
        self.hold(.2, right=-1.0)
        locked = self.at("Head 1")
        self.assertLess(locked, place)
        with mock.patch.object(app, "command_allowed", lambda *a, **k: False):    # locked in the middle of a push
            self.hold(1, right=-1.0)
        self.assertEqual((self.at("Head 1"), self.stick.push), (locked, None))
        self.hold(1)
        self.stick.change(pad=False)
        self.hold(1, right=1.0)
        self.assertEqual(self.at("Head 1"), locked)

    def test_unplugged_in_the_middle_of_a_push(self):
        self.app.set_selection(["Head 1"])
        self.hold(.4, right=1.0)
        place, self.pad.state = self.at("Head 1"), None
        for _ in range(50):
            self.now += .04
            self.stick.tick()
        self.assertEqual((self.at("Head 1"), self.stick.push), (place, None))

    def test_a_long_pause_of_the_window_is_no_jump(self):
        self.app.set_selection(["Head 1"])
        self.hold(.08, right=1.0)
        place = self.at("Head 1")
        self.now += 5
        self.stick.tick()
        self.assertLess(self.at("Head 1") - place, 65535 * .11 / 12)

    def test_a_cue_and_a_fade_meanwhile(self):
        app = self.app
        app.set_selection(["Head 0"])
        app.cues[1, 0] = {n: {**v, "Pan": 200, "Dimmer": 255} for n, v in app.patch.levels.items() if "Pan" in v}
        app.fade_seconds.set(20)
        self.addCleanup(app.fade_seconds.set, 0)
        self.hold(.2, right=1.0)
        app.go_cue((1, 0))
        self.hold(.4, right=1.0)
        place = self.at("Head 0")
        app.advance_transition()
        self.assertEqual(self.at("Head 0"), place)                                # the hand keeps this light, the fade has the others
        self.assertIn("Pan", app.manual_overrides["Head 0"])
        app.transition = None
        app.patch.levels["Head 0"].update({"Pan": 10, "PanFine": 0})              # something else put it elsewhere
        self.hold(.04, right=1.0)
        self.assertLess(self.at("Head 0"), 3200)                                  # on from there, no jump back

    def test_an_older_head_without_fine_channels(self):
        self.app.set_selection(["Old head"])
        self.app.patch.levels["Old head"]["Pan"] = 100
        self.hold(1.2, right=.4)                                                  # each step is far less than one of its 256
        self.assertGreater(self.app.patch.levels["Old head"]["Pan"], 100)

    def test_a_midi_stick_from_learning_to_moving(self):
        app, stick = self.app, self.stick
        port = types.SimpleNamespace(closed=False)
        patcher = mock.patch.object(app.midi_input, "port", port)
        patcher.start()
        self.addCleanup(patcher.stop)
        app.midi_input.stick_receiver = stick.midi
        self.addCleanup(lambda: setattr(app.midi_input, "stick_receiver", app.joystick.midi))
        bend = lambda v: app.midi_input.accept(types.SimpleNamespace(type="pitchwheel", channel=0, pitch=v), 1)
        turn = lambda n, v: app.midi_input.accept(types.SimpleNamespace(type="control_change", channel=0, control=n, value=v), 1)
        stick.settings = joystick.clean({})
        # Right and left are one message with the rest in its middle; up and down are two messages that rest at nothing (as many small keyboards do).
        for way, send in (("right", lambda: [bend(v) for v in (4000, 8191, 0)]), ("left", lambda: [bend(v) for v in (-4000, -8192, 0)]),
                          ("up", lambda: [turn(1, v) for v in (60, 127, 0)]), ("down", lambda: [turn(2, v) for v in (60, 127, 0)])):
            stick.learn(way)
            send()
            self.assertIsNone(stick.learned())
            self.now += 1
            self.assertEqual(stick.learned(), way)
        stick.change(midi_on=True)
        self.assertEqual(app.operator_preferences["joystick"]["midi"]["down"], ["cc:1:2", 0.0, 1.0])
        self.assertTrue(stick.wants_midi)
        app.set_selection(["Head 1"])
        place = self.at("Head 1"), self.at("Head 1", "Tilt")
        with mock.patch.object(app.midi_input, "event_receiver") as outside:
            bend(8191)
            turn(2, 127)
            outside.assert_not_called()                                           # its messages start no cue and move no master
        for _ in range(25):
            self.now += .04
            stick.tick()
        self.assertGreater(self.at("Head 1"), place[0] + 3000)
        self.assertLess(self.at("Head 1", "Tilt"), place[1] - 3000)
        bend(0)
        turn(2, 0)
        for _ in range(25):
            self.now += .04
            stick.tick()
        place = self.at("Head 1")
        bend(8191)                                                                # and its "let go" is lost on the way
        for _ in range(1000):
            self.now += .04
            stick.tick()
        self.assertLessEqual(self.at("Head 1") - place, 65535 * (joystick.SILENT + .2) / 12)
        self.assertIsNone(stick.push)
        master = app.master.get()
        app.midi_input.accept(types.SimpleNamespace(type="control_change", channel=0, control=7, value=0), 1)       # other messages go where they went
        self.assertEqual([c for c in app.commands.drain()][0][0], "master")
        app.master.set(master)

    def test_the_window(self):
        import joystick_window
        app = self.app
        window = joystick_window.open_window(app)
        self.assertIs(joystick_window.open_window(app), window)
        app.set_selection(["Head 0", "Head 1", "Front"])
        self.hold(.2)
        window.beat()
        self.assertIn("2 moving lights", window.state.cget("text"))
        self.assertIn("Made up", window.pad_words.cget("text"))
        window.speeds["Slow"].invoke()
        self.assertEqual((self.stick.settings["speed"], app.operator_preferences["joystick"]["speed"]), ("Slow", "Slow"))
        window.learn("midi")
        self.assertIn("open its MIDI port", window.words["midi"].cget("text"))
        window.learn("usb")
        self.assertIn("RIGHT", window.words["usb"].cget("text"))           # the made-up one has a name, so it is there
        for way, axis, value in (("right", "x", 1.0), ("left", "x", 0.0), ("up", "y", 0.0), ("down", "y", 1.0)):
            self.assertEqual(window.steps[0], way)
            self.push_usb(axis, value, window.beat)
        self.assertEqual((window.steps, window.switches["usb"].get(), self.stick.settings["usb_on"]), ([], True, True))
        self.assertIn("all four", window.words["usb"].cget("text"))
        self.usb.name = "Another stick"
        window.paint()
        self.assertIn("another joystick", window.words["usb"].cget("text"))
        self.usb.name = "Desk stick"
        with mock.patch("operator_preferences.save_preferences") as kept:
            window.window.destroy()
            kept.assert_called_once()

    def push_usb(self, axis, value, look):
        """One push of the made-up USB stick, looked at as the window does."""
        self.usb.axes = {"x": .5, "y": .5, "rz": .5, "slider": .2}
        look()
        for part in (.5, 1.0, .5, 0.0):
            self.usb.axes[axis] = .5 + (value - .5) * part
            self.now += .1
            look()
        self.now += 1
        look()

    def teach(self, ways):
        for way, axis, value in ways:
            self.stick.learn(way, "usb")
            self.push_usb(axis, value, lambda: self.learned.append(self.stick.learned()))

    def test_a_usb_stick_is_taught_and_aims_and_zooms(self):
        app, stick = self.app, self.stick
        app.patch.add_many([Fixture("Zoomer", 1, 80, 6, {**FINE, "Zoom": 6}, "Heads")])
        app.patch.levels["Zoomer"].update({"Pan": 100, "Tilt": 100, "Zoom": 100})
        stick.settings, self.learned = joystick.clean({}), []
        # Up is a falling y here, as on most sticks; the twist is an axis of its own.
        self.teach((("right", "x", 1.0), ("left", "x", 0.0), ("up", "y", 0.0), ("down", "y", 1.0), ("wider", "rz", 1.0), ("narrower", "rz", 0.0)))
        self.assertEqual([w for w in self.learned if w], ["right", "left", "up", "down", "wider", "narrower"])
        self.assertEqual((stick.settings["usb"]["up"][0], stick.settings["usb_name"]), ("usb:y", "Desk stick"))
        stick.change(usb_on=True)
        app.set_selection(["Zoomer", "Head 0"])
        rest = {"x": .5, "y": .5, "rz": .5, "slider": .9}
        pan, tilt, zoom = self.at("Zoomer"), self.at("Zoomer", "Tilt"), app.patch.levels["Zoomer"]["Zoom"]

        def hold(seconds, **axes):
            self.usb.axes = {**rest, **axes}
            for _ in range(round(seconds / .04)):
                self.now += .04
                stick.tick()
        hold(.1)
        hold(1, x=1.0, y=0.0)
        self.assertGreater(self.at("Zoomer"), pan + 3000)
        self.assertGreater(self.at("Zoomer", "Tilt"), tilt + 3000)
        self.assertEqual(app.patch.levels["Zoomer"]["Zoom"], zoom)
        self.assertNotIn("Zoom", app.manual_overrides["Zoomer"])
        hold(1)
        place = self.at("Zoomer")
        hold(1.2, rz=0.0)
        self.assertAlmostEqual(app.patch.levels["Zoomer"]["Zoom"], zoom - 25.5, delta=2)
        self.assertEqual(self.at("Zoomer"), place)
        self.assertIn("Zoom", app.manual_overrides["Zoomer"])
        hold(1)
        app.undo_programming()
        self.assertEqual(app.patch.levels["Zoomer"]["Zoom"], zoom)
        hold(1, slider=0.0)                                                       # the throttle was not taught: it does nothing
        self.assertEqual(self.at("Zoomer"), place)
        # Another joystick in its place, and one that was pulled out.
        self.usb.name = "Another stick"
        hold(1, x=1.0)
        self.assertEqual(self.at("Zoomer"), place)
        self.assertIn("taught", stick.words)
        kept = dict(stick.settings)
        self.teach((("right", "x", 1.0),))                                        # teaching the new one forgets the old one
        self.assertEqual((list(stick.settings["usb"]), stick.settings["usb_name"]), (["right"], "Another stick"))
        stick.settings = kept
        self.usb.name = "Desk stick"
        hold(1)
        place = self.at("Zoomer")
        hold(.2, x=1.0)
        place, self.usb.axes = self.at("Zoomer"), None
        for _ in range(30):
            self.now += .04
            stick.tick()
        self.assertEqual((self.at("Zoomer"), stick.push), (place, None))
        stick.change(usb_on=False)
        self.assertTrue(self.usb.closed)

    def test_what_stays_where_it_is_left_is_never_learned(self):
        """A throttle would push the lights for ever."""
        stick, self.learned = self.stick, []
        stick.learn("right", "usb")
        self.usb.axes = {"x": .5, "slider": 0.0}
        stick.learned()
        for value in (.2, .5, .8, 1.0):
            self.now += .1
            self.usb.axes["slider"] = value
            stick.learned()
        self.now += 1
        self.assertIsNone(stick.learned())
        self.assertEqual(stick.settings["usb"], {})
        stick.learn("right", "usb")                                               # moved both ways, and left at the other end
        self.usb.axes = {"x": .5, "slider": .5}
        stick.learned()
        for value in (.3, 0.0, .4, .8, 1.0):
            self.now += .1
            self.usb.axes["slider"] = value
            stick.learned()
        self.now += 1
        self.assertIsNone(stick.learned())
        self.assertEqual(stick.settings["usb"], {})
        stick.learn("right")
        for value in (.1, .4, .7, 1.0, 1.0):
            stick.learner.hear("cc:1:7", value)
        self.now += 1
        self.assertIsNone(stick.learned())

    def test_a_fault_switches_it_off_and_the_console_goes_on(self):
        with mock.patch.object(self.stick, "tick", side_effect=ValueError("x")), mock.patch.object(self.app.r, "after") as after:
            self.app.joystick_tick()
            after.assert_called_once()
        self.assertFalse(self.stick.settings["pad"])
        self.assertIn("fault", self.stick.words)


if __name__ == "__main__":
    unittest.main()
