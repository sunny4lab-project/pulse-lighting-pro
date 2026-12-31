"""Phase 8D: linked keys, signals to other programs, ports that come back, profiles. Made-up ports only: no MIDI device and no light is used."""
import json
import os
import socket
import struct
import tempfile
import time
import tkinter as tk
import types
import unittest
from pathlib import Path
from unittest import mock

import key_triggers
import signal_output
import sync_desk
from integration_core import CommandQueue, validate_command
from integration_profiles import IntegrationProfiles
from midi_input import MidiInput
from patch_engine import Fixture
from tk_pump import pump


class Message:
    def __init__(self, type, **fields):
        self.type = type
        self.fields = fields
        self.__dict__.update(fields)

    def __repr__(self):
        return " ".join([self.type, *(str(v) for v in self.fields.values())])


class Midi:
    """Stands for mido."""
    Message = Message

    def __init__(self):
        self.outputs, self.inputs, self.sent, self.closed, self.fail = ["Desk"], ["Pads"], [], 0, False

    def get_output_names(self):
        return list(self.outputs)

    def get_input_names(self):
        return list(self.inputs)

    def open_output(self, name):
        if name not in self.outputs:
            raise OSError(f"unknown port {name}")
        outer = self

        class Port:
            def send(self, message):
                if outer.fail:
                    raise OSError("unplugged")
                outer.sent.append((time.monotonic(), message))

            def close(self):
                outer.closed += 1
        return Port()

    def open_input(self, name, callback=None):
        if name not in self.inputs:
            raise OSError(f"unknown port {name}")
        return types.SimpleNamespace(name=name, close=lambda: None, poll=lambda: None)

    def words(self):
        return [repr(m) for _t, m in self.sent if m.type != "clock"]


def until(true, seconds=3):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        time.sleep(.005)
    return true()


class Pieces(unittest.TestCase):
    def test_only_keys_pulse_does_not_need_can_be_linked(self):
        from performance_deck import PerformanceDeck
        for sequence, _action in PerformanceDeck.SHORTCUTS:
            name = sequence.strip("<>")
            self.assertFalse(key_triggers.allowed(name.lower()), name)
            self.assertFalse(key_triggers.allowed("shift+" + name.lower()), name)
        for name in ("escape", "f1", "f11", "f12", "1", "0", "space", "return", "kp_enter", "ctrl+a", "", None, 5, "shift+shift+a", "f22"):
            self.assertFalse(key_triggers.allowed(name), name)
        for name in ("f2", "f10", "shift+f5", "a", "shift+z", "kp_7", "kp_add"):
            self.assertTrue(key_triggers.allowed(name), name)

    def test_new_actions_are_checked(self):
        self.assertEqual(validate_command("transport", {"name": "GO"}), {"name": "GO"})
        for args in ({}, {"name": "Arm"}, {"name": "GO", "more": 1}, {"name": []}):
            with self.assertRaises(ValueError):
                validate_command("transport", args)
        with self.assertRaises(ValueError):
            validate_command("look", {"name": ""})

    def test_mappings_go_to_a_file_and_back_and_an_older_pulse_refuses_only_what_it_cannot_do(self):
        profile = IntegrationProfiles(CommandQueue())
        profile.bind("MIDI", "note:1:36", "cue", {"bank": 1, "slot": 0})
        self.assertEqual(profile.payload()["version"], 2)
        profile.bind("Key", "f5", "transport", {"name": "GO"})
        profile.bind("MIDI", "pc:1:4", "look", {"name": "Worship"})
        self.assertEqual(profile.payload()["version"], 3)
        with self.assertRaisesRegex(ValueError, "cannot move a value"):
            profile.bind("Key", "f6", "master", {"value": 0}, scale=(0, 0, 127, 0, 100))
        other = IntegrationProfiles(CommandQueue())
        other.take(json.loads(json.dumps(profile.payload())))
        self.assertEqual((other.routes, other.scales), (profile.routes, profile.scales))

    def test_settings_that_make_no_sense_are_left_out(self):
        good = {"port": "Desk", "channel": 3, "cues": False, "clock": True, "code": True, "code_rate": 25, "osc": True, "osc_port": 9100,
                "messages": [{"bank": 1, "slot": 2, "kind": "Note", "channel": 1, "number": 60, "value": 100}]}
        self.assertEqual(signal_output.clean(good), good)
        for wrong in (None, [], {"channel": 0}, {"channel": True}, {"osc_port": 80}, {"messages": [{"bank": 1}]}, {"port": "a\nb"}, {"messages": 5}, {"code": 1}, {"code_rate": 29}, {"code_rate": "30"}):
            self.assertEqual(signal_output.clean(wrong), signal_output.clean({}))

    def test_osc_is_written_as_the_standard_says(self):
        self.assertEqual(signal_output.osc("/pulse/state/cue", 1, 3), b"/pulse/state/cue\0\0\0\0,ii\0" + struct.pack(">ii", 1, 3))

    def test_a_late_go_is_left_out_but_never_a_blackout(self):
        queue, now = CommandQueue(), time.monotonic()
        midi = MidiInput(queue)
        note = Message("note_on", channel=0, note=36, velocity=90)
        midi.accept(note, 1, now - 3)
        self.assertEqual((list(queue.drain()), midi.late), ([], 1))
        midi.accept(note, 1, now)
        self.assertEqual(len(list(queue.drain())), 1)
        midi.late_allowed = lambda trigger: trigger == "note:1:36"
        midi.accept(note, 1, now - 3)
        self.assertEqual(len(list(queue.drain())), 1)

    def test_clock_has_24_ticks_a_beat_and_never_a_burst(self):
        midi = Midi()
        sender = signal_output.MidiSender(midi, "Desk")
        sender.bpm = 150.0                                   # 60 ticks a second
        self.assertTrue(until(lambda: len(midi.sent) > 62))
        sender.bpm = None
        self.assertTrue(until(lambda: midi.words()[-1] == "stop"))
        self.assertEqual(midi.words(), ["start", "stop"])
        ticks = [at for at, m in midi.sent if m.type == "clock"]
        self.assertAlmostEqual((ticks[-1] - ticks[0]) / (len(ticks) - 1), 1 / 60, delta=.003)
        # A computer that was held up for a while: the ticks go on, they are not made good.
        gap = [0.0]
        sender.clock = lambda: time.monotonic() + gap[0]
        sender.bpm = 60.0
        self.assertTrue(until(lambda: sender.ticks > len(ticks) + 3))
        before = sender.ticks
        gap[0] = 30.0
        time.sleep(.2)
        self.assertLess(sender.ticks - before, 12)
        sender.close()
        self.assertEqual((midi.words()[-1], midi.closed), ("stop", 1))

    def test_timecode_is_understood_by_a_receiver_and_never_a_burst(self):
        """Read back by Pulse's own receiver, which is written after the same standard."""
        for rate in signal_output.CODES:
            midi, receiver = Midi(), MidiInput(CommandQueue())
            sender = signal_output.MidiSender(midi, "Desk")
            began, start = time.monotonic(), 3599.2                                # over the hour
            sender.code = start, began, rate
            self.assertTrue(until(lambda: sender.codes > 5 * rate))                # 1.25 s
            sender.code = None
            time.sleep(.1)
            count = sender.codes
            time.sleep(.1)
            self.assertEqual(sender.codes, count)                                  # it stops at once
            sent = list(midi.sent)
            sender.close()
            self.assertEqual([m.type for _t, m in sent].count("sysex"), 1)
            self.assertEqual(sent[0][1].type, "sysex")
            read = []
            for at, message in sent:
                receiver.accept(message, 1, at)
                if receiver.timecode is not None and (not read or read[-1][1] != receiver.timecode):
                    read.append((at, receiver.timecode, message.type))
            self.assertGreater(len(read), rate // 2)
            for at, code, kind in read:
                late = 0 if kind == "sysex" else 1.75 / rate                       # the eighth message comes that much after the first, by the standard
                self.assertAlmostEqual(code.seconds() + late, start + at - began, delta=1 / rate + .03, msg=(rate, str(code)))
            self.assertEqual(read[-1][1].hour, 1)
            self.assertEqual(int(read[-1][1].rate), rate)
        gap = [0.0]                                                                # a computer that was held up says anew where it is
        midi = Midi()
        sender = signal_output.MidiSender(midi, "Desk", lambda: time.monotonic() + gap[0])
        sender.code = 10.0, time.monotonic(), 30
        self.assertTrue(until(lambda: sender.codes > 10))
        before, gap[0] = sender.codes, 30.0
        time.sleep(.2)
        self.assertLess(sender.codes - before, 30)
        sender.close()
        again = [m.data for _t, m in midi.sent if m.type == "sysex"]
        self.assertEqual((len(again), again[1][6]), (2, 40))

    def test_every_timecode_of_a_day(self):
        self.assertEqual(signal_output.timecode(0, 30), (0, 0, 0, 0))
        self.assertEqual(signal_output.timecode(86399.99, 25), (23, 59, 59, 24))
        self.assertEqual(signal_output.timecode(86400, 24), (0, 0, 0, 0))
        for rate, number in signal_output.CODES.items():
            pieces = [signal_output.quarter(n, (23, 59, 58, rate - 1), rate) for n in range(8)]
            self.assertTrue(all(0 <= p < 16 for p in pieces))
            self.assertEqual([pieces[n] | pieces[n + 1] << 4 for n in (0, 2, 4, 6)], [rate - 1, 58, 59, 23 | number << 5])

    def test_stop_is_told_whenever_the_port_is_closed(self):
        for wait in (0, .004, .011, .017, .023, .031):
            midi = Midi()
            sender = signal_output.MidiSender(midi, "Desk")
            sender.bpm = 60.0
            self.assertTrue(until(lambda: sender.ticks > 1))
            time.sleep(wait)
            sender.close()
            self.assertEqual((midi.words(), midi.closed), (["start", "stop"], 1), wait)

    def test_an_interface_that_hangs_holds_nobody_up(self):
        midi = Midi()
        real = midi.open_output

        def slow(name):
            port = real(name)
            port.send = lambda message: time.sleep(2)
            return port
        midi.open_output = slow
        sender = signal_output.MidiSender(midi, "Desk")
        started = time.perf_counter()
        for _ in range(1000):
            sender.send(Message("note_on"))
        self.assertLess(time.perf_counter() - started, .2)
        self.assertGreater(sender.dropped, 700)
        started = time.perf_counter()
        sender.close(.1)
        self.assertLess(time.perf_counter() - started, .5)

    def test_a_profile_from_elsewhere_is_checked_whole(self):
        good = {"pulse_sync_profile": 1, "midi_in": "Pads", "midi_channel": 3, "osc_port": 9010, "tempo": ["MIDI Clock", 120, 0], "keys": True}
        kept = sync_desk.checked(good)
        self.assertEqual(sync_desk.checked(json.loads(json.dumps(kept))), kept)
        for more in ({"pulse_sync_profile": 2}, {"tempo": ["MIDI Clock", 1000, 0]}, {"tempo": [1]}, {"tempo": ["Warp", 120, 0]}, {"midi_channel": 17}, {"osc_port": 22}, {"midi_in": 4},
                     {"mappings": {"version": 3, "mappings": [{"source": "Key", "trigger": "escape", "action": "blackout", "args": {}}]}}, {"mappings": 4}):
            with self.subTest(more=more), self.assertRaises(ValueError):
                sync_desk.checked({**good, **more})
        for name, beginning in sync_desk.STARTERS.items():
            sync_desk.checked({"pulse_sync_profile": 1, **beginning})


class Console(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = tempfile.TemporaryDirectory()
        cls.environment = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": cls.config.name, "LOCALAPPDATA": cls.config.name})
        cls.environment.start()
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover
            cls.environment.stop()
            raise unittest.SkipTest(f"No display: {exc}")
        from enterprise_console import EnterpriseConsole
        cls.app = EnterpriseConsole(cls.root)
        pump(cls.root)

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
        self.midi = Midi()
        desk = app.sync_desk
        self.desk, desk.out._module, app.midi_input.backend = desk, self.midi, self.midi
        desk.out.settings, desk.out.told, desk.out.heard = signal_output.clean({}), {}, {}
        desk.keys.on, desk.keys.down, desk.outside_live, desk.blocked = False, {}, False, 0
        desk.profiles, desk.name = {}, ""
        app.control_profiles.routes, app.control_profiles.scales = {}, {}
        app.control_profiles.learning = app.control_profiles.learned = None
        app.active_cue, app.installation_active = None, False
        if "One" not in app.patch.fixtures:
            app.patch.add(Fixture("One", 1, 1, 4, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}))
        levels = {"One": {"Red": 10, "Green": 0, "Blue": 0}}
        app.cues = {(1, 0): levels, (1, 1): levels, (2, 4): levels}
        app.sync.configure("Internal", 120, 0)
        self.addCleanup(self.tidy)

    def tidy(self):
        self.desk.close_ports()
        self.desk.watch.want(False)
        self.desk.out.change(osc=False)
        self.app.installation_active = False
        self.app.midi_input.backend = None

    def key(self, name, keycode=None, state=0, widget=None):
        self.desk.keys.press(types.SimpleNamespace(keysym=name, keycode=keycode or hash(name), state=state, widget=widget or self.root))

    def sent(self):
        time.sleep(.12)
        return self.midi.words()

    # ----- keys -----
    def test_a_key_acts_once_and_not_while_somebody_types(self):
        app = self.app
        app.control_profiles.bind("Key", "f5", "cue", {"bank": 1, "slot": 1})
        with mock.patch.object(app, "go") as go:
            self.key("F5")
            go.assert_not_called()                           # not switched on
            self.desk.keys.on, self.desk.keys.down = True, {}
            for _ in range(5):                               # held down
                self.key("F5")
            self.assertEqual(go.call_count, 1)
            self.desk.keys.down = {}
            self.key("F5", state=1)                          # Shift is another key
            entry = tk.Entry(self.root)
            self.desk.keys.down = {}
            self.key("F5", widget=entry)
            window = tk.Toplevel(self.root)
            self.key("F5", widget=window)
            self.assertEqual(go.call_count, 1)
            for widget in (entry, window):
                widget.destroy()
            with mock.patch.object(app, "command_allowed", return_value=False):
                self.desk.keys.down = {}
                self.key("F5")
            self.assertEqual(go.call_count, 1)

    def test_learning_a_key_refuses_pulses_own(self):
        profile = self.app.control_profiles
        profile.learning = "Key"
        self.key("Escape")
        self.assertIsNone(profile.learned)
        self.assertIn("not free", self.desk.keys.refused)
        self.key("F6")
        self.assertEqual(profile.learned, ("Key", "f6"))
        self.assertEqual(profile.routes, {})

    def test_every_transport_action_does_what_its_key_on_the_live_page_does(self):
        app = self.app
        app.active_cue = None
        for name, method in (("GO", "go_next_cue"), ("Previous", "go_previous_cue"), ("Hold", "hold_cue"), ("Stop", "stop_playback"), ("Release", "release_overrides")):
            with mock.patch.object(app, method) as done:
                self.assertTrue(app.run_command("transport", {"name": name}))
                done.assert_called_once_with()
        was = app.sync.source
        app.run_command("transport", {"name": "Tap tempo"})
        self.assertEqual((was, app.sync.source), ("Internal", "Tap"))

    # ----- while the output is on -----
    def test_outside_commands_while_output_is_on(self):
        app = self.app
        app.installation_active = True
        app.set_black(False)
        with mock.patch.object(app, "go") as go:
            app.commands.submit("cue", bank=1, slot=1)
            app.process_preview_commands()
            go.assert_not_called()
            self.assertEqual(self.desk.blocked, 1)
            self.assertIn("Blocked: Output is on", app.commands.events[-1][3])
            self.assertFalse(self.desk.allow_live(True))     # nobody is signed in
            with mock.patch.object(app, "command_allowed", return_value=True):
                self.assertTrue(self.desk.allow_live(True))
            app.commands.submit("cue", bank=1, slot=1)
            for more in ({"action": "attribute", "fixture": "One", "attribute": "Red", "value": 200}, {"action": "intensity", "fixture": "One", "value": 200},
                         {"action": "automation", "name": "Auto"}):
                app.commands.submit(more.pop("action"), **more)      # never single lights, never the automatic
            before = {k: dict(v) for k, v in app.patch.levels.items()}
            app.process_preview_commands()
            self.assertEqual((go.call_count, self.desk.blocked), (1, 3))
            self.assertEqual({k: dict(v) for k, v in app.patch.levels.items()}, before)
            app.patch.blackout = True
            app.commands.submit("cue", bank=1, slot=1)
            app.process_preview_commands()
            self.assertTrue(app.patch.blackout)              # nobody outside ends a blackout
            app.set_black(False)
            self.desk.allow_live(False)
            app.commands.submit("blackout")
            app.process_preview_commands()
            self.assertTrue(app.patch.blackout)              # but everybody can begin one
        with mock.patch.object(app, "command_allowed", return_value=False):
            self.assertFalse(self.desk.allow_live(True))
        self.assertFalse(self.desk.outside_live)
        app.set_black(False)

    def test_an_event_of_another_program_is_a_cue_only_when_it_was_learned(self):
        """By real packets on this computer. A link kept in an old show, which no page can show, does nothing."""
        app = self.app
        app.integration_routes = {("pulse-studio", "song/2"): (2, 4)}
        self.addCleanup(setattr, app, "integration_routes", {})
        self.addCleanup(app.control_profiles.take, app.control_profiles.payload())
        port = app.osc_input.start(0)
        self.addCleanup(app.osc_input.stop)

        def send(address):
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as out:
                out.sendto(signal_output.osc(address), ("127.0.0.1", port))
            time.sleep(.05)
            app.osc_input.poll()
            app.process_preview_commands()
        with mock.patch.object(app, "go") as go:
            send("/pulse/pulse-studio/song/2")
            go.assert_not_called()
            app.control_profiles.bind("OSC", "/pulse/pulse-studio/song/2", "cue", {"bank": 2, "slot": 4})
            send("/pulse/pulse-studio/song/9")
            go.assert_not_called()
            send("/pulse/pulse-studio/song/2")
            go.assert_called_once_with(4)

    # ----- signals out -----
    def test_a_cue_is_told_once_and_the_old_note_is_let_go(self):
        app, out = self.app, self.desk.out
        out.change(port="Desk", channel=2, messages=[{"bank": 1, "slot": 1, "kind": "Note", "channel": 1, "number": 60, "value": 99}])
        app.active_cue = (1, 1)
        out.open()
        out.tick()
        self.assertEqual(self.sent(), ["program_change 1 0", "note_on 1 37 100"])     # opened in the middle of a cue: no song is started by that
        out.tick()
        self.assertEqual(len(self.sent()), 2)
        del self.midi.sent[:]
        app.go_cue((2, 4))
        out.tick()
        app.go_cue((1, 1))
        out.tick()
        self.assertEqual(self.sent(), ["note_off 1 37", "program_change 1 1", "note_on 1 40 100", "note_off 1 40", "program_change 1 0", "note_on 1 37 100", "note_on 0 60 99"])
        app.go_cue((1, 1))                                   # the same cue again is a new start
        out.tick()
        self.assertEqual(self.sent()[-1], "note_on 0 60 99")
        out.close()
        self.assertEqual(self.sent()[-1], "note_off 1 37")

    def test_what_comes_back_does_not_go_round_for_ever(self):
        app, out, now = self.app, self.desk.out, [100.0]
        out.clock = lambda: now[0]
        self.addCleanup(setattr, out, "clock", time.monotonic)
        out.change(port="Desk", channel=1)
        out.open()
        app.go_cue((1, 1))
        out.tick()
        back = Message("note_on", channel=0, note=37, velocity=100)
        list(app.commands.drain(256))
        app.midi_input.accept(back, 1)
        self.assertEqual((list(app.commands.drain()), app.midi_input.echoes), ([], 1))
        now[0] += .3                                         # a person presses the same pad
        app.midi_input.accept(back, 1)
        self.assertEqual(len(list(app.commands.drain())), 1)

    def test_timecode_follows_the_timeline_and_jumps_with_it(self):
        app, out = self.app, self.desk.out
        out.change(port="Desk", code=True, code_rate=25, cues=False)
        out.open()
        self.addCleanup(setattr, app, "timeline_status", app.timeline_status)
        self.addCleanup(setattr, out, "clock", time.monotonic)
        now, state = [100.0], {"running": False, "paused": False, "position": 0.0, "clock": "Internal"}
        out.clock, app.timeline_status = lambda: now[0], lambda: state
        out.tick()
        self.assertIsNone(out.sender.code)
        state["running"] = True
        out.tick()
        first = out.sender.code
        self.assertEqual(first, (0.0, 100.0, 25))
        now[0], state["position"] = 105.0, 5.01
        out.tick()
        self.assertIs(out.sender.code, first)                                      # it runs on: nothing is said anew
        state["position"] = 60.0
        out.tick()
        self.assertEqual(out.sender.code, (60.0, 105.0, 25))
        for wrong in ({"paused": True}, {"clock": "MIDI Timecode"}, {"running": False}):
            out.sender.code = first
            app.timeline_status = lambda: {**state, **wrong}
            out.tick()
            self.assertIsNone(out.sender.code, wrong)                              # above all not back to the program it comes from

    def test_clock_follows_the_tempo_but_never_a_clock_pulse_follows(self):
        app, out = self.app, self.desk.out
        out.change(port="Desk", clock=True, cues=False)
        out.open()
        self.desk.tick()
        self.assertEqual(out.sender.bpm, 120)
        out.tick(None)                                       # no beat for a moment
        self.assertEqual(out.sender.bpm, 120)
        app.sync.configure("MIDI Clock", 120, 0)
        out.tick(98.0)
        self.assertIsNone(out.sender.bpm)
        self.assertIn("follows one", out.words)

    def test_osc_state_goes_to_this_computer_and_not_to_pulse_itself(self):
        app, out = self.app, self.desk.out
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.settimeout(2)
            port = listener.getsockname()[1]
            app.active_cue = (2, 4)
            app.master.set(70)
            out.change(osc=True, osc_port=port)
            out.tick()
            got = {listener.recv(256) for _ in range(3)}
            self.assertEqual(got, {signal_output.osc("/pulse/state/cue", 2, 5), signal_output.osc("/pulse/state/blackout", int(app.patch.blackout)), signal_output.osc("/pulse/state/master", 70)})
            app.master.set(100)
            with mock.patch.object(app, "osc_input", types.SimpleNamespace(socket=listener, stop=lambda: None)):
                out.tick()
            listener.settimeout(.1)
            with self.assertRaises(socket.timeout):
                listener.recv(256)

    # ----- ports that come and go -----
    def test_ports_that_were_pulled_out_come_back(self):
        app, desk = self.app, self.desk
        desk.out.change(port="Desk")
        app.sync_page["fields"]("Pads", 0, 9010)
        self.assertEqual([why for _what, why in desk.connect()], ["", ""])
        app.active_cue = (1, 0)

        def look():
            desk.watch.look()
            desk.tick()
        with mock.patch.object(desk.watch, "want"):
            look()
            self.assertIsNotNone(app.midi_input.port)
            self.midi.inputs, self.midi.outputs = [], []
            look()
            self.assertIsNone(app.midi_input.port)
            self.assertIsNone(desk.out.sender)
            self.assertIn("Waiting", desk.out.words)
            look()
            self.midi.inputs, self.midi.outputs = ["Pads"], ["Desk"]
            del self.midi.sent[:]
            look()
            self.assertEqual(app.midi_input.port.name, "Pads")
            self.assertIsNotNone(desk.out.sender)
            self.assertIn("note_on 15 36 100", self.sent())  # and shows again which cue is on
            self.midi.fail = True                            # there by name, but writing fails
            app.go_cue((1, 1))
            desk.out.tick()
            self.assertTrue(until(lambda: not desk.out.sender.alive))
            self.midi.fail = False
            look()
            self.assertIn("unplugged", desk.out.words)
            look()
            self.assertIsNotNone(desk.out.sender)
            desk.close_ports()                               # closed by the person: it stays closed
            look()
            self.assertIsNone(app.midi_input.port)
            self.assertIsNone(desk.out.sender)

    # ----- profiles -----
    def test_profiles_are_kept_and_the_links_are_there_after_a_restart(self):
        app, desk = self.app, self.desk
        app.control_profiles.bind("Key", "f5", "transport", {"name": "GO"})
        app.control_profiles.bind("MIDI", "note:1:40", "blackout", {})
        app.control_profiles.allow_blackout, desk.keys.on, desk.outside_live = True, True, True
        desk.out.change(port="Desk", clock=True)
        app.sync.configure("Tap", 90, .5)
        desk.save_as("  Sunday   morning ")
        self.assertEqual(set(desk.profiles), {"Sunday morning"})
        text = sync_desk.path().read_text(encoding="utf-8")
        self.assertNotIn("allow", text)
        self.assertNotIn("live", text)
        app.control_profiles.routes, desk.keys.on = {}, False
        app.sync.configure("Internal", 120, 0)
        desk.take("Sunday morning")
        self.assertEqual((len(app.control_profiles.routes), desk.keys.on, app.sync.source, app.sync.internal, desk.out.settings["port"]), (2, True, "Tap", 90, "Desk"))
        self.assertFalse(app.control_profiles.allow_blackout)
        self.assertIsNone(desk.out.sender)                   # nothing was opened
        fresh = types.SimpleNamespace(r=self.root, commands=CommandQueue())
        fresh.control_profiles = IntegrationProfiles(fresh.commands)
        with mock.patch.object(self.root, "bind_all"):
            again = sync_desk.SyncDesk(fresh, self.midi)
        self.assertEqual(fresh.control_profiles.routes, app.control_profiles.routes)
        self.assertEqual((again.profiles, again.keys.on, again.outside_live, again.out.sender), (desk.profiles, True, False, None))

    def test_a_damaged_file_loses_only_what_is_damaged(self):
        self.desk.save_as("Good")
        data = json.loads(sync_desk.path().read_text(encoding="utf-8"))
        data["profiles"]["Bad"] = {"pulse_sync_profile": 1, "osc_port": 5}
        sync_desk.path().write_text(json.dumps(data), encoding="utf-8")
        fresh = types.SimpleNamespace(r=self.root, commands=CommandQueue())
        fresh.control_profiles = IntegrationProfiles(fresh.commands)
        with mock.patch.object(self.root, "bind_all"):
            self.assertEqual(set(sync_desk.SyncDesk(fresh, self.midi).profiles), {"Good"})
            for text in ("{", "[]", '{"profiles": 4, "last": 7}'):
                sync_desk.path().write_text(text, encoding="utf-8")
                self.assertEqual(sync_desk.SyncDesk(fresh, self.midi).profiles, {})

    def test_a_profile_is_shared_as_a_file_and_old_mapping_files_still_come_in(self):
        app, desk = self.app, self.desk
        app.control_profiles.bind("OSC", "/song/1", "cue", {"bank": 1, "slot": 0})
        desk.save_as("Band")
        with tempfile.TemporaryDirectory() as folder:
            file, old = Path(folder) / "band.json", Path(folder) / "older one.json"
            desk.export("Band", file)
            app.control_profiles.save(old)
            self.assertEqual(desk.bring(file), "Band (2)")
            self.assertEqual(desk.profiles["Band (2)"], desk.profiles["Band"])
            self.assertEqual(desk.bring(old), "older one")
            self.assertEqual(desk.profiles["older one"]["mappings"], app.control_profiles.payload())
            file.write_text('{"something": 1}', encoding="utf-8")
            with self.assertRaises(ValueError):
                desk.bring(file)

    def test_a_beginning_changes_only_what_it_names(self):
        app, desk = self.app, self.desk
        app.control_profiles.bind("MIDI", "note:1:1", "stack", {})
        desk.out.change(port="Desk")
        for name in sync_desk.STARTERS:
            desk.take(name)
            self.assertEqual((len(app.control_profiles.routes), desk.out.settings["port"], desk.out.sender), (1, "Desk", None), name)
        self.assertEqual(app.sync.source, "MIDI Clock")

    def test_the_window(self):
        import sync_window
        window = sync_window.open_window(self.app)
        self.addCleanup(lambda: window.window.winfo_exists() and window.window.destroy())
        pump(self.root)
        window.find()
        self.assertEqual(self.desk.out.settings["port"], "Desk")
        window.add()
        window.add()
        self.assertEqual((window.list.size(), window.told.cget("text")), (1, "This message is there already"))
        window.fields["Number"].set("200")
        window.add()
        self.assertEqual(window.list.size(), 1)
        window.list.selection_set(0)
        window.remove()
        self.assertEqual(self.desk.out.settings["messages"], [])
        window.osc_port.set("80")
        window.osc_changed()
        self.assertEqual(window.osc_port.get(), "9011")
        window.connect()
        self.assertIn("MIDI out, Desk", window.told.cget("text"))
        with mock.patch("sync_window.simpledialog.askstring", return_value="Mine"):
            window.save()
        window.use()
        self.assertIn("press Connect", window.told.cget("text"))
        with mock.patch("sync_window.messagebox.askyesno", return_value=True):
            window.delete()
        self.assertEqual(self.desk.profiles, {})
        self.assertIs(sync_window.open_window(self.app), window)


if __name__ == "__main__":
    unittest.main()
