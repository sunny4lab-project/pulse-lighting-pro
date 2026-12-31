"""Phase 8 in the console: what is heard becomes proposals, people come first, and the music only takes light away. No sound input is opened."""
import dataclasses
import json
import os
import tempfile
import time
import tkinter as tk
import unittest
from unittest import mock

import auto_lights
import music_deck
from patch_engine import Fixture
from tk_pump import pump

try:
    import numpy as np
except ImportError:
    np = None
HEAD = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4, "White": 5, "Pan": 6, "Tilt": 7}


def report(**more):
    from music_listen import Beat
    return {"the beat": Beat(.5, 0.0), "bpm": 120.0, "sure": 1.0, "beat": 0, "phase": 0.0, "next": 0, "level": -10.0, "strength": 1.0, "pauses": 0.0, "voice": .3,
            "silent": False, "tapped": False, **more}


class Stream:
    active = True

    def stop(self):
        pass

    close = start = stop


@unittest.skipIf(np is None, "numpy is not installed")
class Automatic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["XDG_CONFIG_HOME"] = os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="pulse-music-")
        from enterprise_console import EnterpriseConsole
        cls.root = tk.Tk()
        cls.root.geometry("1536x1000")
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
        app.patch.add_many([*(Fixture(f"Head {n}", 1, n * 7 + 1, 7, dict(HEAD), "Heads > Left" if n < 2 else "Heads > Right") for n in range(4)), Fixture("Front", 1, 60, 1, {"Dimmer": 1}, "Front")])
        app.cues.clear()
        app.cue_names.clear()
        app.cue_effects.clear()
        app.effects.layers = []
        app.transition = app.hold_started = app.active_cue = None
        app.installation_fault = None
        for slot, (name, level) in enumerate((("Fast praise", 200), ("Slow song", 120), ("Talk", 80), ("Welcome", 60))):
            app.cues[1, slot] = {n: {**v, "Dimmer": level} for n, v in app.patch.levels.items()}
            app.cue_names[1, slot] = name
        app.patch.blackout = False
        app.audio.stream = app.audio.heard = None
        app.sync.source = "Audio"
        self.now = 1000.0
        self.deck = app.music
        self.deck.clock = lambda: self.now
        self.deck.use(auto_lights.check({}, app.cues, set()))
        self.deck._levels, self.deck.next_guess, self.deck._share, self.deck._share_at = None, 0.0, 1.0, None
        self.deck.forget_taps()
        self.deck._slide = self.deck._told = None
        self.deck.change(scenes={"Praise": [(1, 0)], "Worship": [(1, 1)], "Sermon": [(1, 2)]}, follow={"on": True, "groups": ["Heads"], "depth": .5}, fade=0)
        self.addCleanup(self.deck.choose, "Off")
        self.addCleanup(setattr, app.audio, "stream", None)

    def hear(self, seconds, **more):
        self.app.audio.stream = self.app.audio.stream or Stream()
        for _ in range(round(seconds * 4)):
            self.now += .25
            self.app.audio.heard = self.now, report(**more)
            self.deck.tick()
            self.app.advance_transition()

    def test_it_proposes_and_a_person_decides(self):
        self.deck.choose("Suggest")
        self.hear(12, bpm=128.0)
        self.assertEqual((self.deck.auto.offer[0], self.app.active_cue), ((1, 0), None))
        self.assertTrue(self.deck.take())
        self.assertEqual((self.app.active_cue, self.deck.auto.held_until, self.deck.auto.log[-1][2]), ((1, 0), None, "accepted"))

    def test_automatic_takes_scenes_but_never_within_the_time_or_in_blackout(self):
        self.deck.choose("Automatic")
        self.hear(12)
        self.assertEqual(self.app.active_cue, (1, 0))
        first = self.deck.auto.changed_at
        quiet = dict(sure=0.0, voice=.9, pauses=.4, strength=.7, **{"the beat": None})
        self.hear(40, **quiet)
        self.assertEqual(self.app.active_cue, (1, 2))
        self.assertGreaterEqual(self.deck.auto.changed_at - first, 20)
        self.app.set_black(True)
        self.hear(60)
        self.assertEqual((self.app.active_cue, self.app.patch.blackout), ((1, 2), True))                     # still dark, and nothing was fired

    def test_every_touch_of_a_person_stops_it(self):
        app = self.app
        touches = {"GO": lambda: app.go_cue((1, 3)), "STOP": app.stop_playback, "a value": lambda: app.program_attributes({"Red": 9}, ["Head 1"]), "blackout": lambda: app.set_black(True),
                   "release": lambda: app.set_black(False), "master": lambda: app.master.set(90), "group": lambda: app.group_masters.update({"Heads": 70}), "a colour": lambda: app.program_colour((1, 2, 3), ["Head 1"])}
        self.addCleanup(app.master.set, 100)
        self.addCleanup(app.group_masters.clear)
        for name, touch in touches.items():
            with self.subTest(name=name):
                self.deck.choose("Automatic")
                self.deck.tick()
                self.assertIsNone(self.deck.auto.held_until)
                touch()
                self.deck.tick()
                self.assertAlmostEqual(self.deck.auto.held_until, self.now + auto_lights.HANDS_OFF, delta=1)
                app.patch.blackout = False
                before = app.active_cue
                self.hear(20)
                self.assertEqual(app.active_cue, before)
        self.deck.auto.take_over()
        self.hear(120)
        self.assertEqual(app.active_cue, before)
        self.assertEqual(self.deck.why_held(), "You have the lights")

    def test_a_fault_a_missing_permission_and_a_silent_input_change_nothing(self):
        app = self.app
        self.deck.choose("Automatic")
        app.installation_fault = "gone"
        self.hear(30)
        self.assertIsNone(app.active_cue)
        app.installation_fault = None                                                 # acknowledged: what was proposed meanwhile does not happen now
        self.now += .1
        self.deck.tick()
        self.assertEqual((app.active_cue, self.deck.auto.offer), (None, None))
        self.deck.guess.kind = None
        self.hear(12)
        self.assertEqual(app.active_cue, (1, 0))
        app.active_cue, self.deck.auto.changed_at = None, None
        self.deck.auto.heard("Praise", "loud", self.now, None)
        app.audio.heard = None                                                        # the cable is pulled: a proposal of that music is void
        for _ in range(100):
            self.now += .25
            self.deck.tick()
        self.assertEqual((app.active_cue, self.deck.guess.kind), (None, None))
        self.deck.choose("Off")
        with mock.patch.object(app, "command_allowed", lambda *a, **k: False):
            self.assertFalse(self.deck.choose("Automatic"))
        self.assertEqual(self.deck.auto.mode, "Off")

    def levels(self):
        import lighting_state
        from playback_mix import mix_levels
        app = self.app
        mixed = mix_levels(app.patch, app.cues, app.faders, app.flashes, app.group_masters, app.master.get())
        return {n: row[1] for n, row in lighting_state.resolve_app(app, mixed, 0).items()}

    def test_the_music_only_takes_light_from_the_chosen_groups(self):
        app = self.app
        for values in app.patch.levels.values():
            values["Dimmer"] = 200
        app.audio.stream = Stream()
        seen = []
        for mode in ("Off", "Suggest"):
            self.deck.choose(mode)
            seen = []
            for _ in range(100):
                self.now += .04
                app.audio.heard = self.now, report()
                seen.append(self.levels())
            self.assertEqual({row["Front"] for row in seen}, {200})
            heads = [row["Head 0"] for row in seen]
            self.assertLessEqual(max(heads), 200)
            if mode == "Off":
                self.assertEqual(min(heads), 200)
        self.assertLess(min(heads), 140)
        self.assertGreaterEqual(min(heads), 200 * (1 - auto_lights.DEEPEST) - 1)
        self.assertGreater(max(heads), 185)
        app.patch.levels["Head 1"]["Dimmer"] = 0
        self.assertEqual(self.levels()["Head 1"], 0)                                  # a light that is off stays off
        app.highlight = {"Head 0"}
        self.now += .2
        self.assertEqual(self.levels()["Head 0"], 255)                                # the finder of a light is not dimmed
        app.highlight = set()
        self.deck.touched("x")                                                        # a person: the light comes back, softly
        back = []
        for _ in range(20):
            self.now += .04
            back.append(self.levels()["Head 0"])
        self.assertEqual(back[-1], 200)
        self.assertTrue(all(b - a <= 21 for a, b in zip(back, back[1:])), back)
        app.patch.blackout = True
        self.assertEqual(set(self.levels().values()), {0})

    def test_a_broken_deck_never_stops_the_engine(self):
        with mock.patch.object(self.deck, "share", side_effect=RuntimeError("no")):
            self.assertEqual(len(self.levels()), 5)

    def test_the_beat_of_another_program_and_tapping(self):
        sync = self.app.sync
        with mock.patch.object(sync, "clock", lambda: self.now):
            sync._midi.clear()
            sync.source, sync._midi_count = "MIDI Clock", -1
            for _ in range(97):
                self.now += .5 / 24
                sync.midi_tick(self.now)
            heard = self.deck.heard()
            self.assertAlmostEqual(heard["bpm"], 120, delta=.5)
            self.assertAlmostEqual((heard["phase"] + .5) % 1, .5, delta=.02)
            self.assertEqual(heard["from"], "MIDI clock")
        sync.source = "Audio"
        self.assertIsNone(self.deck.heard())
        for _ in range(4):
            self.now += .6
            bpm = self.deck.tap()
        self.assertAlmostEqual(bpm, 100, delta=1)
        self.assertEqual(self.deck.heard()["from"], "tapped")

    def test_the_listening_thread_of_the_sound_input(self):
        from audio_input import AudioInput
        from test_music_automation import RATE, song
        sound, taken = song(120, 10), {}

        class Backend:
            def describe(self, device):
                return {"name": "made up", "hostapi": 0, "max_input_channels": 2}

            def open(self, settings, callback):
                taken["callback"] = callback
                return Stream(), RATE
        clock = [0.0]
        audio = AudioInput(Backend(), clock=lambda: clock[0])
        audio.start(None, channels=(1, 2))
        self.addCleanup(audio.stop)
        for i in range(0, len(sound) - 1024, 1024):
            clock[0] = (i + 1024) / RATE
            taken["callback"](np.stack([sound[i:i + 1024]] * 2, 1), 1024, None, None)
            end = time.monotonic() + 2
            while (audio.last is None or audio.last[0] < clock[0]) and time.monotonic() < end:
                time.sleep(.0002)
        self.assertEqual((audio.overruns, audio.music_problem), (0, ""))
        self.assertAlmostEqual(audio.heard[1]["bpm"], 120, delta=1)
        self.assertIn("bass", audio.last[1])                                          # what the Director uses is still there

    def test_it_is_kept_with_the_show_and_other_shows_are_written_as_before(self):
        app = self.app
        self.deck.change(order=[{"name": "Songs", "minutes": 20}, {"name": "Word", "scene": (1, 2), "minutes": 30}])
        self.deck.choose("Automatic")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "show.json")
            app.write_project(path)
            with open(path, encoding="utf-8") as file:
                data = json.load(file)
            self.assertEqual((data["music"]["scenes"]["Praise"], data["music"]["order"][1]["scene"]), ([[1, 0]], [1, 2]))
            kept = self.deck.settings
            self.deck.use(auto_lights.check({}, app.cues, set()))
            app.restore_project(path, recovery=False, confirm=False)
            self.assertEqual((self.deck.settings, self.deck.auto.mode), (kept, "Off"))                     # never on by itself
            data["music"].update(scenes={"Party": 5}, fade="soon")
            with open(path, "w", encoding="utf-8") as file:
                json.dump(data, file)
            app.restore_project(path, recovery=False, confirm=False)
            self.assertEqual((self.deck.settings["scenes"], self.deck.settings["fade"], len(self.deck.settings["order"])), ({}, 4.0, 2))
            self.deck.use(auto_lights.check({}, app.cues, set()))
            app.write_project(path)
            with open(path, encoding="utf-8") as file:
                self.assertNotIn("music", json.load(file))

    def test_propresenter_and_other_programs(self):
        import music_workspace
        from test_presenters import Pretended
        app, page, deck = self.app, self.app.music_page, self.deck
        other = Pretended()
        self.addCleanup(other.close)
        self.addCleanup(deck.slides.stop)
        window = music_workspace.ProgramsWindow(app, page)
        window.host.set("8.8.8.8/x")
        window.connect()
        self.assertFalse(deck.slides.on)
        window.host.set("127.0.0.1")
        window.port.set(str(other.port))
        window.connect()
        end = time.monotonic() + 5
        while "First Song" not in window.status.cget("text") and time.monotonic() < end:
            self.pump(.05)                                     # the window looks three times a second
        self.assertIn("First Song", window.status.cget("text"))
        window.add_now()
        self.assertEqual((window.lines[0]["words"].get(), window.lines[0]["of"].get()), ("Verse 1", "Part"))
        window.lines[0]["scene"].set("Slow song")
        window.add()
        window.lines[1]["words"].set("Chorus")
        window.lines[1]["scene"].set("Fast praise")
        window.least.set("x")
        self.assertFalse(window.keep())
        window.least.set("6")
        self.assertTrue(window.keep())
        self.assertEqual((deck.settings["least_seconds"], [link["scene"] for link in deck.settings["links"]]), (6, [(1, 1), (1, 0)]))
        deck.choose("Automatic")                                          # what is on now counts at once
        deck.tick()
        self.assertEqual(app.active_cue, (1, 1))
        other.index = 2
        end = time.monotonic() + 5
        while (deck.slides.now or ("", ""))[1] != "Chorus" and time.monotonic() < end:
            time.sleep(.02)
        app.transition = None
        deck.tick()
        self.assertEqual((app.active_cue, deck.auto.offer[0]), ((1, 1), (1, 0)))       # not within the 6 seconds
        self.now += 7
        deck.tick()
        self.assertEqual(app.active_cue, (1, 0))
        deck.slides.stop()
        deck.auto.offer, deck.auto.origin = ((1, 1), "x"), "slides"
        self.now += 60
        deck.tick()
        self.assertEqual((app.active_cue, deck.auto.offer), ((1, 0), None))            # the link is gone: nothing of it happens later
        from operator_preferences import load_preferences
        self.assertEqual(load_preferences()["presenter"], ["ProPresenter 7", "127.0.0.1", other.port])
        self.assertFalse(deck.slides.on)

    def test_signals_of_any_program(self):
        import music_workspace
        app, deck = self.app, self.deck
        deck.change(order=[{"name": "A", "scene": (1, 3)}])
        window = music_workspace.ProgramsWindow(app, app.music_page)
        window.learn()
        self.assertTrue(app.outside_signal("MIDI", "note:1:60", (100,)))
        self.pump(.4)
        self.assertEqual((window.lines[0]["words"].get(), window.lines[0]["of"].get(), deck.learning), ("MIDI note:1:60", "Signal", False))
        window.lines[0]["scene"].set("Talk")
        window.learn()
        app.outside_signal("OSC", "/my/next")
        self.pump(.4)
        window.lines[1]["scene"].set(music_workspace.NEXT_WORDS)
        self.assertTrue(window.keep())
        self.assertEqual([link["scene"] for link in deck.settings["links"]], [(1, 2), "next"])
        self.assertFalse(app.outside_signal("MIDI", "note:1:61", (100,)))                  # everybody else's signals go on to where they went
        deck.choose("Automatic")
        app.outside_signal("MIDI", "note:1:60", (100,))
        deck.tick()
        self.assertEqual(app.active_cue, (1, 2))
        app.transition = None
        app.outside_signal("OSC", "/my/next")
        self.now += 2
        deck.tick()
        self.assertEqual((deck.auto.at, app.active_cue, deck.auto.offer[0]), (0, (1, 2), (1, 3)))      # a part begins by the usual rule of time
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "show.json")
            app.write_project(path)
            app.restore_project(path, recovery=False, confirm=False)
        self.assertEqual([link["scene"] for link in deck.settings["links"]], [(1, 2), "next"])
        window = music_workspace.ProgramsWindow(app, app.music_page)
        self.assertEqual(window.lines[1]["scene"].get(), music_workspace.NEXT_WORDS)
        window.learn()
        window.window.destroy()
        self.assertFalse(deck.learning)

    def colours(self):
        import lighting_state
        self.app.patch.blackout = False
        return {n: tuple(row[0].get(c) for c in ("Red", "Green", "Blue", "White", "Pan")) for n, row in lighting_state.resolve_app(self.app, {}, 0).items()}

    def test_colours_change_with_the_bars_and_go_back_for_a_person(self):
        import pixel_looks
        app, deck = self.app, self.deck
        clock = mock.patch.object(pixel_looks.Fade.__init__, "__defaults__", (None, lambda: self.now))
        clock.start()
        self.addCleanup(clock.stop)
        self.addCleanup(setattr, app, "pixel_layer", None)
        for values in app.patch.levels.values():
            values.update({k: 10 for k in values})
        app.palettes = {"Color": {name: {n: {"Red": r, "Green": g, "Blue": b, "White": 0, "Pan": 200} for n in app.patch.fixtures if n != "Front"} for name, (r, g, b) in
                                  (("Red", (255, 0, 0)), ("Blue", (0, 0, 255)))}}
        self.addCleanup(setattr, app, "palettes", {})
        deck._colour, deck._turn, deck._bar = None, 0, None
        deck.change(follow={**deck.settings["follow"], "groups": ["Heads > Left"], "palettes": ["Red", "Gone", "Blue"], "bars": 1})
        app.audio.stream = Stream()

        def at(beat, seconds=2.0):
            self.now += seconds
            app.audio.heard = self.now, report(**{"the beat": __import__("music_listen").Beat(.5, self.now, beat)})
            deck.tick()
        at(0)
        self.assertIsNone(app.pixel_layer)                                      # Off
        deck.choose("Suggest")
        at(0)
        self.assertEqual(self.colours()["Head 0"], (10, 10, 10, 10, 10))         # a fade begins where it was
        self.now += 1
        seen = self.colours()
        self.assertEqual((seen["Head 0"], seen["Head 3"]), ((255, 0, 0, 0, 10), (10, 10, 10, 10, 10)))     # only the chosen group, only colours
        at(3)
        self.assertEqual(self.colours()["Head 0"], (255, 0, 0, 0, 10))
        at(4)
        self.now += 1
        self.assertEqual(self.colours()["Head 0"], (0, 0, 255, 0, 10))
        app.program_attributes({"Red": 77}, ["Head 0"])                          # a person: back to the scene's own colours, softly
        at(8, .1)
        self.now += .5
        between = self.colours()["Head 0"]
        self.now += 1
        self.assertTrue(10 < between[0] < 77, between)
        self.assertEqual(self.colours()["Head 0"], (77, 10, 10, 10, 10))
        self.assertIsNone(app.pixel_layer)
        deck.give_back()
        at(12)
        self.assertIsNotNone(deck._colour)
        look = {"name": "Mine", "effect": "Rainbow", "speed": .4, "brightness": 1, "size": 1, "direction": "forward", "layout": "rows"}
        player = pixel_looks.play(app, look)                                     # a pixel look by hand has the colours
        at(16)
        at(20)
        self.assertEqual((app.pixel_layer, deck._colour), (player.layer, None))
        pixel_looks.stop(app)
        at(24)
        app.stop_playback()
        self.assertIsNone(app.pixel_layer)

    def test_effects_keep_the_tempo_while_they_may(self):
        app, deck = self.app, self.deck
        app.effects.add("Circle", ["Head 0"], rate=.6, depth=20)
        layer = app.effects.layers[0]
        self.addCleanup(app.effects.load, [])
        deck.change(follow={**deck.settings["follow"], "effects": True})
        app.audio.stream = Stream()

        def rate():
            self.now += .3
            app.audio.heard = self.now, report()
            deck.tick()
            return deck.pace(layer)
        self.assertEqual(rate(), .6)
        deck.choose("Suggest")
        self.assertEqual(rate(), .5)                                            # 120 beats a minute: a turn in four beats
        self.assertEqual(layer.rate, .6)                                        # what the person set is not changed
        app.effects.step(5000.0)
        before = layer.cycles
        app.effects.step(5000.5)
        self.assertAlmostEqual(layer.cycles - before, .25)
        deck.touched("x")
        self.assertEqual(rate(), .6)

    def test_automation_presets_hold_the_way_and_never_the_place(self):
        import automation_presets as presets
        app, deck = self.app, self.app.music
        was, mode = deck.settings, deck.auto.mode
        self.addCleanup(lambda: setattr(deck.auto, "settings", was))
        app.palettes.setdefault("Color", {})["Preset blue"] = {}
        self.addCleanup(app.palettes["Color"].pop, "Preset blue", None)
        deck.change(protected=["Gone"], follow={**was["follow"], "on": False, "palettes": ["Preset blue"], "timing": .05, "sensitivity": 2.0})
        before = deck.settings
        for name in presets.BUILT_IN:
            presets.take(deck, name, app.palettes["Color"])
            now = deck.settings
            self.assertEqual(presets.of(now)["fade"], presets.BUILT_IN[name]["fade"])
            for kept in ("own", "protected", "scenes", "order", "links", "lost"):
                self.assertEqual(now[kept], before[kept])
            for kept in ("on", "groups", "timing", "sensitivity", "palettes"):
                self.assertEqual(now["follow"][kept], before["follow"][kept])
            self.assertEqual(deck.auto.mode, mode)
        deck.change(fade=3.5)
        presets.save(" My  way ", deck.settings)
        self.assertNotIn("Gone", presets.path().read_text(encoding="utf-8"))
        presets.take(deck, "Calm: long fades, light that breathes", {})
        presets.take(deck, "My way", {})
        self.assertEqual(deck.settings["fade"], 3.5)
        with self.assertRaises(ValueError):
            presets.save("Worship: slow and soft", deck.settings)
        with self.assertRaises(ValueError):
            presets.checked({"follow": {"depth": 5}})
        presets.delete("My way")
        self.assertEqual(presets.load(), {})
        presets.path().write_text("[1", encoding="utf-8")
        self.assertEqual(presets.load(), {})
        presets.path().unlink()

    def test_the_window_for_more_and_the_setlist(self):
        import music_workspace
        app, page, deck = self.app, self.app.music_page, self.deck
        app.palettes = {"Color": {"Red": {}, "Blue": {}}}
        self.addCleanup(setattr, app, "palettes", {})
        window = music_workspace.FollowWindow(app, page)
        window.flip("Blue")
        window.set_bars("Every 8 bars")
        window.change(effects=True)
        window.timing.set(40)
        window.sensitivity.set(2)
        self.pump(.5)
        self.assertLess(window.window.winfo_height(), window.box.winfo_reqheight() + window.sheet.keys.winfo_reqheight() + 30)
        self.assertLess(window.window.winfo_height(), 640)
        follow = deck.settings["follow"]
        self.assertEqual((follow["palettes"], follow["bars"], follow["effects"], follow["timing"], follow["sensitivity"]), (["Blue"], 8, True, .04, 2))
        window.flip("Blue")
        self.assertEqual(deck.settings["follow"]["palettes"], [])
        window.window.destroy()
        deck.change(follow={"on": True, "groups": ["Heads"]})
        order = music_workspace.OrderWindow(app, page)
        paste = music_workspace.SetlistWindow(order)
        paste.take()
        self.assertIn("No line", paste.words.cget("text"))
        paste.text.insert("1.0", "Welcome\nFirst Song 128 bpm\nSecond Song\nSermon 30 min")
        paste.take()
        self.assertEqual([line["scene"].get() for line in order.lines], ["Welcome", "a praise scene", "from the music", "a sermon scene"])
        self.assertTrue(order.keep())
        self.assertEqual([(i["kind"], i["scene"], i["minutes"]) for i in deck.settings["order"]], [(None, (1, 3), 5), ("Praise", None, 5), (None, None, 5), ("Sermon", None, 30)])
        deck.choose("Suggest")
        page.go_to(1)
        self.assertEqual(deck.auto.offer[0], (1, 0))
        again = music_workspace.OrderWindow(app, page)
        self.assertEqual([line["scene"].get() for line in again.lines], ["Welcome", "a praise scene", "from the music", "a sermon scene"])
        again.window.destroy()

    def test_windows_with_many_lines_stay_on_the_screen(self):
        import music_workspace
        for kind in (music_workspace.ProgramsWindow, music_workspace.OrderWindow):
            window = kind(self.app, self.app.music_page)
            for _ in range(45):
                window.add()
            self.pump(.4)
            self.assertEqual(len(window.lines), 40)
            self.assertLessEqual(window.window.winfo_height(), window.window.winfo_screenheight() - 60)
            self.assertGreater(window.box.winfo_reqheight(), window.window.winfo_height())      # there is more than one sees: it scrolls
            keys = window.sheet.keys
            self.assertLessEqual(keys.winfo_y() + keys.winfo_height(), window.window.winfo_height())
            window.window.destroy()

    def test_a_program_that_tells_song_and_part_itself(self):
        app, deck = self.app, self.deck
        deck.change(links=[{"words": "Chorus", "of": "Part", "scene": (1, 0)}])
        deck.choose("Suggest")
        app.commands.submit("slide", song="Any Song", part="Chorus")
        with mock.patch.object(app, "installation_active", True, create=True):
            app.process_preview_commands()
        deck.tick()
        self.assertEqual((deck.slide(), deck.auto.offer), (("Any Song", "Chorus", 0), ((1, 0), "The slides: Any Song · Chorus")))
        app.commands.submit("slide", song="", part="")
        app.process_preview_commands()
        self.assertIsNone(deck.slide())

    def test_a_part_named_by_osc(self):
        app, deck = self.app, self.deck
        deck.change(order=[{"name": "Welcome", "scene": (1, 3)}, {"name": "Word", "scene": (1, 2)}])
        app.commands.submit("part", number=1)
        app.process_preview_commands()
        self.assertIsNone(deck.auto.offer)                                # the automatic is off: nothing
        deck.choose("Suggest")
        with mock.patch.object(app, "installation_active", True, create=True):
            for number in (0, 0, 0):
                app.commands.submit("part", number=number)
            app.commands.submit("cue", bank=1, slot=0)                    # as before: nobody fires a scene from outside while output is on
            app.process_preview_commands()
        self.assertEqual((deck.auto.at, deck.auto.offer[0], app.active_cue), (1, (1, 2), None))

    def test_a_deleted_scene_disappears_here_too(self):
        self.deck.choose("Suggest")
        self.hear(12)
        self.assertEqual(self.deck.auto.offer[0], (1, 0))
        self.app.delete_cue((1, 0))
        self.deck.tick()
        self.assertEqual((self.deck.auto.offer, self.deck.settings["scenes"]["Praise"]), (None, []))

    # ----- the page -----
    # ----- Hybrid, protected groups, a lost sound (Phase 8B) -----
    def lights(self):
        return {n: v["Dimmer"] for n, v in self.app.patch.levels.items()}

    def test_hybrid_has_only_its_own_groups(self):
        app = self.app
        app.go_cue((1, 3))
        app.advance_transition()
        app.transition = None
        app.patch.levels = {**app.cues[1, 3], **{n: dict(v) for n, v in app.cues[1, 3].items()}}
        self.deck.change(own=["Heads > Left"])
        self.deck.choose("Hybrid")
        self.hear(12, bpm=128.0)
        self.assertEqual(self.lights(), {"Head 0": 200, "Head 1": 200, "Head 2": 60, "Head 3": 60, "Front": 60})
        self.assertEqual((app.active_cue, app.stack_positions[1], self.deck.active()), ((1, 3), (1, 3), (1, 0)))     # the person's scene stays the scene
        app.program_attributes({"Dimmer": 99}, ["Head 3"])
        self.deck.tick()
        self.assertIsNone(self.deck.auto.held_until)                              # his own light: nobody has to step back
        app.program_attributes({"Dimmer": 11}, ["Head 0"])
        self.assertIsNotNone(self.deck.auto.held_until)                           # a light of the automatic
        self.hear(20, bpm=70.0)
        self.assertEqual((self.lights()["Head 0"], self.lights()["Head 3"]), (11, 99))
        app.manual_overrides = {}
        app.go_cue((1, 2))                                                        # GO by hand is for every light, and stops it
        app.advance_transition()
        self.assertIn("GO", self.deck.auto.why_held)

    def test_hybrid_without_groups_or_in_a_fade_does_nothing(self):
        app, before = self.app, None
        self.deck.choose("Hybrid")
        before = self.lights()
        self.hear(30)
        self.assertEqual((self.lights(), app.active_cue), (before, None))
        self.deck.change(own=["Heads"], links=[{"words": "MIDI Note 1", "of": "Signal", "scene": (1, 2)}])
        app.fade_seconds.set(30)
        self.addCleanup(app.fade_seconds.set, 0)
        self.deck.firing = True
        app.go_cue((1, 1))
        self.deck.firing = False
        running = app.transition
        self.assertTrue(self.deck.signal("MIDI", "Note 1"))
        self.now += .25
        self.deck.tick()
        self.assertIs(app.transition, running)                                    # not even a signal cuts into the fade of the person
        app.transition = None

    def test_the_follow_time_of_the_persons_scene_survives(self):
        app = self.app
        app.cue_timing[1, 2] = {"follow": 500.0, "fade_in": 0, "fade_out": 0}
        self.addCleanup(app.cue_timing.clear)
        self.addCleanup(setattr, app, "follow_at", None)
        app.go_cue((1, 2))
        app.advance_transition()
        waiting = app.follow_at
        self.assertEqual(waiting[1], (1, 2))
        self.deck.change(own=["Heads"])
        self.deck.choose("Hybrid")
        self.hear(12)
        self.assertEqual((self.deck.active(), app.follow_at), ((1, 0), waiting))

    def test_a_protected_group_is_never_touched(self):
        app = self.app
        self.deck.change(protected=["Front"], follow={"on": True, "groups": ["Heads", "Front"], "depth": .5})
        app.patch.levels["Front"]["Dimmer"] = 222
        app.effects.add("Pulse", ["Head 1", "Front"])
        app.effects.add("Pulse", ["Head 1"])
        self.addCleanup(app.effects.load, [])
        app.cue_effects[1, 0] = [{**layer, "id": n + 50} for n, layer in enumerate(app.effects.to_data())]
        for mode in ("Automatic", "Hybrid"):
            with self.subTest(mode=mode):
                app.effects.load([])
                self.deck.choose("Off")
                app.go_cue((1, 3))                                                # the person's scene
                app.advance_transition()
                app.transition = None
                app.patch.levels["Front"]["Dimmer"] = 222
                self.deck.change(own=["Front", "Heads"])
                self.deck.choose(mode)
                self.hear(30)                                                    # 20 s lie between two scenes
                self.assertEqual((self.deck.active(), self.lights()["Front"], self.lights()["Head 1"]), ((1, 0), 222, 200))
                self.assertEqual([layer.targets for layer in app.effects.layers], [("Head 1",)])      # not the effect that reaches the front light
                self.assertNotIn("Front", self.deck.names())
                self.assertEqual(app.release_overrides(), 0)                      # nobody changed anything: nothing to release
                app.effects.add("Pulse", ["Head 2"])                              # a person did
                self.assertEqual(app.release_overrides(), 1)
                app.transition = None
                self.assertEqual((self.lights()["Front"], [layer.targets for layer in app.effects.layers if not layer.ending]), (222, [("Head 1",)]))
        self.deck._bpm = 97.0
        both, one = app.effects.add("Pulse", ["Head 1", "Front"]), app.effects.add("Pulse", ["Head 1"])
        layers = {layer.targets: layer for layer in app.effects.layers}
        self.assertEqual(self.deck.pace(layers["Head 1", "Front"]), layers["Head 1", "Front"].rate)
        self.assertNotEqual(self.deck.pace(layers["Head 1",]), layers["Head 1",].rate)

    def test_a_renamed_protected_group_stops_the_automatic(self):
        app = self.app
        self.deck.change(protected=["Front"])
        self.deck.choose("Automatic")
        old = app.patch.fixtures["Front"]
        app.patch.fixtures["Front"] = dataclasses.replace(old, group="Pulpit")
        self.hear(30)
        self.assertEqual(app.active_cue, None)
        self.assertIn("Front", self.deck.why_held())
        app.patch.fixtures["Front"] = old
        self.hear(30)
        self.assertEqual((self.deck.why_held(), app.active_cue), ("", None))       # free again, but nothing has waited for that moment
        self.deck.choose("Automatic")
        self.hear(1)
        self.assertEqual(app.active_cue, (1, 0))

    def test_a_lost_sound_leads_to_the_chosen_scene_once(self):
        app = self.app
        for scene in (None, (1, 3)):
            with self.subTest(scene=scene):
                app.active_cue = None
                self.deck.change(lost={"after": 5, "scene": scene}, least_seconds=5)
                self.deck.choose("Automatic")
                self.hear(12)
                self.assertEqual(app.active_cue, (1, 0))
                for _ in range(200):                                              # the input still stands there, but nothing comes
                    self.now += .1
                    self.deck.tick()
                    app.advance_transition()
                self.assertEqual(app.active_cue, scene or (1, 0))
                if scene:
                    app.active_cue = (1, 1)
                    for _ in range(200):
                        self.now += .1
                        self.deck.tick()
                    self.assertEqual(app.active_cue, (1, 1))                      # once
        self.hear(8)
        app.active_cue = (1, 1)
        app.audio.stream = None                                                   # closed by a person: no failure
        for _ in range(200):
            self.now += .1
            self.deck.tick()
        self.assertEqual(app.active_cue, (1, 1))

    def test_a_peak_may_lead_to_a_scene(self):
        self.deck.change(links=[{"words": "Peak", "of": "Sound", "scene": (1, 1)}], scenes={})
        self.deck.choose("Suggest")
        for n in range(100):
            self.hear(.25, level=-40 + min(30, n * .75), strength=1.0)
        self.assertEqual((self.deck.auto.offer[0], self.deck.auto.offer[1]), ((1, 1), "In the music: peak"))
        with self.assertRaises(ValueError):
            self.deck.change(links=[{"words": "Anything", "of": "Sound", "scene": (1, 1)}])

    def test_the_new_settings_are_kept_with_the_show(self):
        import tempfile
        self.deck.change(own=["Heads"], protected=["Front"], lost={"after": 7, "scene": (1, 2)})
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "Show.json")
            self.app.write_project(path)
            found = music_deck.load(path, self.app.cues, self.deck.groups())
        self.assertEqual((found["own"], found["protected"], found["lost"]), (["Heads"], ["Front"], {"after": 7.0, "scene": (1, 2)}))
        self.deck.choose("Off")
        self.assertNotIn("Hybrid", auto_lights.SHOWN)                            # its key comes when a group is Pulse's own

    def test_a_group_keeps_its_brightness_between_two_values(self):
        """Only in scenes the automatic takes: a person is never held back, and a light that is off stays off."""
        app = self.app
        app.cues[1, 0]["Head 3"]["Dimmer"] = 0
        self.deck.change(rules={"Heads": {"most": 50}, "Heads > Right": {"least": 90}, "Front": {"most": 20}}, follow={"on": False})
        low, high = round(50 * 2.55), round(90 * 2.55)
        self.deck.choose("Automatic")
        self.hear(12)
        self.assertEqual(app.active_cue, (1, 0))
        self.assertEqual(self.lights(), {"Head 0": low, "Head 1": low, "Head 2": high, "Head 3": 0, "Front": 51})      # the nearest group decides
        self.assertEqual(app.cues[1, 0]["Head 0"]["Dimmer"], 200)                 # the scene itself is not changed
        self.assertEqual(app.release_overrides(), 0)
        app.program_attributes({"Dimmer": 255}, ["Head 0"])                      # by hand: above the limit, at once
        self.assertEqual(self.lights()["Head 0"], 255)
        app.manual_overrides = {}
        app.go_cue((1, 0))                                                       # GO by hand: the scene as it was recorded
        self.assertEqual([app.transition[4][n]["Dimmer"] for n in ("Head 1", "Head 2", "Front")], [200, 200, 200])
        app.transition = None
        for mode in ("Hybrid", "Automatic"):                                      # neither rule nor scene reaches a protected light
            app.go_cue((1, 3))
            app.advance_transition()
            app.transition = None
            app.patch.levels["Front"]["Dimmer"] = 222
            self.deck.change(own=["Heads", "Front"], protected=["Front"])
            self.deck.choose(mode)
            self.hear(30)
            self.assertEqual((self.lights()["Head 0"], self.lights()["Front"]), (low, 222), mode)

    def test_a_scene_a_person_takes_from_the_proposal_has_the_limits_too(self):
        self.deck.change(rules={"Front": {"most": 10}}, follow={"on": False})
        self.deck.choose("Suggest")
        self.hear(12)
        self.assertTrue(self.deck.take())
        self.app.advance_transition()
        self.assertEqual((self.lights()["Front"], self.lights()["Head 0"]), (26, 200))

    def test_every_group_may_follow_the_music_in_its_own_way(self):
        app = self.app
        self.deck.change(follow={"on": True, "groups": ["Heads", "Front"], "depth": .5}, rules={
            "Heads > Right": {"depth": .1, "shape": "Breathe", "every": "Every bar"}, "Front": {"least": 75, "depth": .6}})
        for values in app.patch.levels.values():
            values["Dimmer"] = 200
        app.audio.stream = Stream()
        self.deck.choose("Suggest")
        seen = []
        for _ in range(200):
            self.now += .04
            app.audio.heard = self.now, report()
            seen.append(self.levels())
        lowest = {name: min(row[name] for row in seen) for name in seen[0]}
        self.assertEqual(lowest["Head 0"], lowest["Head 1"])
        self.assertLess(lowest["Head 0"], 125)
        self.assertGreaterEqual(lowest["Head 2"], 179)
        self.assertLess(lowest["Head 2"], 185)
        self.assertEqual(lowest["Front"], round(75 * 2.55))                       # would go to 80 without its floor
        self.assertLessEqual(max(max(row.values()) for row in seen), 200)
        app.patch.levels["Front"]["Dimmer"] = 100                                 # already below: the floor never makes it brighter
        self.now += .2
        self.assertEqual(self.levels()["Front"], 100)

    def test_the_lights_that_follow_are_not_counted_anew_for_every_frame(self):
        self.deck.change(own=["Heads"], protected=["Front"], rules={"Heads > Right": {"depth": .2}})
        for mode in ("Automatic", "Hybrid"):
            self.deck.choose(mode)
            self.assertIs(self.deck.names(), self.deck.names())
            self.assertIs(self.deck._parts(), self.deck._parts())
        before = self.deck.names()
        self.app.patch.fixtures["Head 1"] = dataclasses.replace(self.app.patch.fixtures["Head 1"], group="Elsewhere")
        self.assertEqual(before - self.deck.names(), {"Head 1"})                   # but at once when the patch changes

    def test_rules_are_checked_and_kept(self):
        for wrong in (5, {"Heads": 3}, {"Heads": {"least": 60, "most": 50}}, {"Heads": {"most": 101}}, {"Heads": {"depth": .9}}, {"Heads": {"shape": "Strobe"}},
                      {"Heads": {"every": "Always"}}, {"Heads": {"speed": 1}}, {"": {"most": 5}}, {"Heads": {"least": float("nan")}}):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                self.deck.change(rules=wrong)
        self.assertEqual(self.deck.settings["rules"], {})
        self.deck.change(rules={"Heads": {"least": 0, "most": 100}, "Gone": {"most": 40}, "Front": {"shape": "Steps", "least": 5}})
        kept = {"Gone": {"most": 40.0}, "Front": {"shape": "Steps", "least": 5.0}}                 # a rule that says nothing is none; one for a group that is gone waits for it
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "Show.json")
            self.app.write_project(path)
            self.assertEqual(music_deck.load(path, self.app.cues, self.deck.groups())["rules"], kept)
            with open(path) as file:
                data = json.load(file)
            data["music"]["rules"] = {"Front": {"most": "much"}}                                    # damaged: left out, the show opens
            with open(path, "w") as file:
                json.dump(data, file)
            found = music_deck.load(path, self.app.cues, self.deck.groups())
        self.assertEqual((found["rules"], found["follow"]["groups"]), ({}, ["Heads"]))

    def test_switched_off_the_frames_are_the_same_bytes(self):
        """Phase 7 and Phase 8 with the automatic off: every setting filled in, and no byte of the output differs."""
        from installation_output import Installation
        from quick_output import auto_config
        app = self.app
        app.go_cue((1, 1))
        app.advance_transition()
        route = {"1": {"protocol": "ENTTEC", "port": "P1", "case_serial": "00000001", "firmware": "2.4"}}
        installation = Installation(app.patch, auto_config(app.patch, route, {}, [], holds={}))
        def frames():
            return {u: bytes(f) for u, f in installation.frames(app).items()}
        deck, app.music = app.music, None
        try:
            before = frames()
        finally:
            app.music = deck
        self.deck.change(own=["Heads"], protected=["Front"], lost={"after": 5, "scene": (1, 2)}, rules={"Heads": {"most": 5, "least": 1, "depth": .6}})
        self.deck.choose("Off")
        self.hear(30)
        self.assertEqual(frames(), before)
        self.assertTrue(any(before[1]))

    def pump(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            pump(self.root, .05)
            time.sleep(.01)

    def test_the_window_for_groups_and_safety(self):
        import automation_windows as aw
        app, page, deck = self.app, self.app.music_page, self.deck
        app.select_workspace("Music and Automation", "Automation")
        deck.change(protected=["Gone"], links=[{"words": "Chorus", "of": "Part", "scene": (1, 1)}, {"words": "Peak", "of": "Sound", "scene": (1, 0)}])
        page.refresh()
        self.assertFalse(page.modes["Hybrid"].winfo_manager())                     # as in the approved drawing, until a group is Pulse's own
        window = page.open_groups()
        self.assertEqual(list(window.lines), ["Front", "Heads", "Heads > Left", "Heads > Right", "Gone"])
        self.assertEqual((window.lines["Gone"]["who"].get(), window.moments["Peak"].get(), window.moments["Speech"].get()), (aw.PROTECTED, "Fast praise", aw.NOTHING))
        before = deck.settings
        window.lines["Front"]["who"].set(aw.PROTECTED)
        window.lines["Heads > Left"]["who"].set(aw.ITS)
        window.lines["Heads"]["most"].set("70")
        window.lines["Heads > Right"]["shape"].set("Breathe")
        window.lines["Heads > Right"]["depth"].set("15")
        window.moments["Peak"].set(aw.NOTHING)
        window.moments["Speech"].set("Talk")
        window.lost.set("Welcome")
        window.after.set("8")
        for what, wrong, words in (("least", "80", "above"), ("least", "x", "not a number"), ("depth", "90", "Depth")):
            old = window.lines["Heads"][what].get()
            window.lines["Heads"][what].set(wrong)
            self.assertFalse(window.keep())
            self.assertIn(words, window.problem.cget("text"))
            window.lines["Heads"][what].set(old)
        with mock.patch.object(app, "command_allowed", lambda *a, **k: False):
            self.assertFalse(window.keep())
        self.assertIs(deck.settings, before)
        self.assertTrue(window.keep())
        s = deck.settings
        self.assertEqual((s["own"], s["protected"]), (["Heads > Left"], ["Front", "Gone"]))
        self.assertEqual(s["rules"], {"Heads": {"most": 70.0}, "Heads > Right": {"shape": "Breathe", "depth": .15}})
        self.assertEqual(s["links"], [{"words": "Chorus", "of": "Part", "scene": (1, 1)}, {"words": "Speech", "of": "Sound", "scene": (1, 2)}])
        self.assertEqual(s["lost"], {"after": 8.0, "scene": (1, 3)})
        page.refresh()
        self.assertTrue(page.modes["Hybrid"].winfo_manager())
        again = page.open_groups()                                                 # opened and kept without a change: nothing changes
        self.assertTrue(again.keep())
        self.assertEqual({k: s[k] for k in ("own", "rules", "links", "lost")}, {k: deck.settings[k] for k in ("own", "rules", "links", "lost")})
        import music_workspace
        programs = music_workspace.ProgramsWindow(app, page)
        self.assertEqual([line["words"].get() for line in programs.lines], ["Chorus"])
        self.assertTrue(programs.keep())
        self.assertEqual(deck.settings["links"], s["links"])                       # the other window does not lose the moments
        deck.change(protected=[])
        page.choose("Hybrid")
        self.assertEqual(deck.auto.mode, "Hybrid")
        page.refresh()
        self.assertNotIn("proposes", page.figures["Next change"].detail.cget("text"))
        last = page.open_groups()
        last.lines["Heads > Left"]["who"].set(aw.YOURS)
        self.assertTrue(last.keep())
        self.assertEqual(deck.auto.mode, "Off")

    def test_what_pulse_hears_and_a_typed_tempo(self):
        app, page, deck = self.app, self.app.music_page, self.deck
        window = page.open_hearing()
        self.assertIn("No sound input", window.now.cget("text"))
        for wrong, words in (("x", "not a number"), ("20", "between"), ("nan", "between"), ("", "not a number")):
            window.bpm.set(wrong)
            window.use()
            self.assertIn(words, window.said.cget("text"))
        self.assertIsNone(deck.heard())
        window.bpm.set("72,5")
        window.use()
        self.assertEqual((round(deck.heard()["bpm"], 2), deck.heard()["from"]), (72.5, "tapped"))
        app.audio.stream = Stream()
        app.audio.asked.clear()
        window.use()
        self.assertEqual(list(app.audio.asked), [("tempo", 72.5)])
        self.hear(10, bass=.6, middle=.3, high=.1)
        window.draw()
        self.assertIn("% sure", window.now.cget("text"))
        self.assertTrue(window.line.find_all() and window.bars.find_all())
        for _ in range(1000):
            window.draw()
        self.assertLessEqual(len(window.past), window.SECONDS * 4)
        window.forget()
        self.assertIsNone(deck.tapped)
        window.window.destroy()

    def test_the_page(self):
        import music_workspace
        app = self.app
        app.select_workspace("Music and Automation", "Automation")
        self.pump(.5)
        page = app.music_page
        page.choose("Suggest")
        self.assertIn("Active", str(page.modes["Suggest"].cget("style")))
        self.assertEqual(page.figures["Tempo"].value.cget("text"), "—")
        page.tick("Prayer", (1, 3))
        self.assertEqual(self.deck.settings["scenes"]["Prayer"], [(1, 3)])
        self.assertEqual([w for w, _c in page.more_scenes("Prayer")], ["Fast praise", "Slow song", "Talk"])
        page.untick("Prayer", (1, 3))
        self.assertEqual(self.deck.settings["scenes"]["Prayer"], [])
        page.set_follow(shape="Breathe", every="Every bar")
        page.depth.set(45)
        page.fade.set(2.5)
        self.assertEqual((self.deck.settings["follow"]["depth"], self.deck.settings["fade"], self.deck.settings["follow"]["shape"]), (.45, 2.5, "Breathe"))
        self.hear(12)
        page.refresh()
        self.assertEqual((page.figures["It sounds like"].value.cget("text"), page.figures["Tempo"].value.cget("text")), ("Praise", "120"))
        page.take()
        self.assertEqual(app.active_cue, (1, 0))
        page.take_over()
        self.assertEqual(page.over_key.cget("text"), "Give it back")
        page.take_over()
        self.assertEqual(self.deck.why_held(), "")
        with mock.patch.object(app, "command_allowed", lambda *a, **k: False):
            page.tick("Prayer", (1, 3))
            page.next_part()
        self.assertEqual((self.deck.settings["scenes"]["Prayer"], self.deck.auto.at), ([], None))
        window = music_workspace.OrderWindow(app, page)
        window.lines[0]["name"].set("Songs")
        window.add()
        window.lines[1]["name"].set("Word")
        window.lines[1]["scene"].set("Talk")
        window.lines[1]["minutes"].set("x")
        self.assertFalse(window.keep())
        window.lines[1]["minutes"].set("35")
        self.assertTrue(window.keep())
        page.next_part()
        page.next_part()
        self.assertEqual((self.deck.auto.at, self.deck.auto.offer[0]), (1, (1, 2)))
        with mock.patch.object(app.audio, "devices", side_effect=ImportError("no sounddevice")):
            window = music_workspace.InputWindow(app, page)
        self.assertIn("no sound input part", window.words.cget("text"))
        window.window.destroy()


if __name__ == "__main__":
    unittest.main()
