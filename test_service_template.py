"""Church service template, the Live deck shortcuts, groups and presets (Phase 4).

Simulation only: no interface is opened and nothing is transmitted. The console window is withdrawn.
"""
import hashlib
import json
import os
import sys
import tempfile
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest import mock

import service_template as st
from enterprise_pool import EnterprisePatch
from patch_engine import Fixture

def digest(path):
    with open(path, "rb") as source:
        return hashlib.sha256(source.read()).hexdigest()


def read_json(path):
    with open(path, encoding="utf-8") as source:
        return json.load(source)


PAR = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4, "White": 5}
HEAD = {"Dimmer": 1, "Pan": 2, "Tilt": 3, "Red": 4, "Green": 5, "Blue": 6}


class TemplateModelTests(unittest.TestCase):
    def test_defaults_are_the_requested_service_order_and_looks(self):
        template = st.defaults()
        self.assertEqual([look["name"] for look in template["segments"]], list(st.SEGMENTS))
        self.assertEqual([look["name"] for look in template["looks"]], list(st.LOOKS))
        self.assertEqual(len(st.SEGMENTS), 12)
        self.assertEqual(len(st.LOOKS), 10)
        self.assertEqual(st.validate(template), template)
        blackout = next(look for look in template["looks"] if look["name"] == "Blackout")
        self.assertIsNone(blackout["colour"])

    def test_validation_rejects_bad_values_with_a_readable_sentence(self):
        good = st.defaults()["looks"][0]
        for change, words in (({"colour": "red"}, "colour"), ({"intensity": 140}, "intensity"),
                              ({"effect": "Strobe storm"}, "service effects"), ({"fade": 99}, "fade"),
                              ({"name": ""}, "name")):
            with self.subTest(change=change):
                with self.assertRaises(ValueError) as caught:
                    st.validate_look({**good, **change})
                self.assertIn(words, str(caught.exception))

    def test_rgbw_moves_the_common_part_to_white(self):
        self.assertEqual(st.rgbw("#ffd2a0", True), {"Red": 95, "Green": 50, "Blue": 0, "White": 160})
        self.assertEqual(st.rgbw("#ffd2a0", False), {"Red": 255, "Green": 210, "Blue": 160})

    def test_look_values_only_touch_attributes_a_fixture_has(self):
        look = st.validate_look({"name": "x", "colour": "#0000ff", "intensity": 50})
        self.assertEqual(st.look_values(look, {"Dimmer": 0}), {"Dimmer": 128})
        self.assertEqual(st.look_values(look, {"Pan": 0}), {})

    def test_cue_slots_fill_bank_one_then_bank_two(self):
        self.assertEqual(st.cue_slots(12)[9:], [(1, 9), (2, 0), (2, 1)])

    def test_template_round_trips_in_a_show_file_and_old_shows_still_load(self):
        from show_project import save_show, load_show
        patch = EnterprisePatch()
        patch.add(Fixture("Par 1", 1, 1, 5, dict(PAR), "Front"))
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "show.json")
            template = st.defaults()
            template["looks"][0]["intensity"] = 70.0
            save_show(path, patch, {}, {}, service=template)
            self.assertEqual(st.load_from_show(path)["looks"][0]["intensity"], 70.0)
            old = os.path.join(folder, "old.json")
            save_show(old, patch, {}, {})                     # no "service" key, as before Phase 4
            self.assertNotIn("service", read_json(old))
            self.assertIsNone(st.load_from_show(old))
            self.assertIn("Par 1", load_show(old)[0].fixtures)


@unittest.skipIf(sys.platform == "darwin" and os.environ.get("CI"), "Console tests run on Linux and Windows (macOS runners stall)")
class ServiceOnConsoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = tempfile.TemporaryDirectory()
        cls.environment = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": cls.config.name,
                                                       "LOCALAPPDATA": cls.config.name})
        cls.environment.start()
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover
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
        app = self.app
        app.patch = EnterprisePatch()
        app.patch.add(Fixture("Par 1", 1, 1, 5, dict(PAR), "Front"))
        app.patch.add(Fixture("Head 1", 1, 9, 6, dict(HEAD), "Rear"))
        app.cues, app.cue_names, app.cue_timing, app.cue_effects = {}, {}, {}, {}
        app.cue_stack, app.stack_positions, app.active_cue = [], {}, None
        app.effects.layers = []
        app.manual_overrides, app.cue_baseline = {}, None
        app.transition = app.hold_started = app.follow_at = app.pending_effects = None
        app.service_template = None
        app.fade_seconds.set(0)
        app.fade_out_seconds.set(0)
        app.set_black(False)
        app.cues[(1, 0)] = {name: {"Dimmer": 40} for name in app.patch.fixtures}
        app.cues[(1, 1)] = {name: {"Dimmer": 200} for name in app.patch.fixtures}
        app.cue_names.update({(1, 0): "Opening", (1, 1): "Verse"})
        app.select_mode("Live")
        self.root.update()
        self.deck = app.performance_deck
        self.deck.rebuild_looks()

    def tearDown(self):
        self.app.set_black(True)

    # ----- looks ------------------------------------------------------------------------------
    def test_blue_worship_sets_colour_and_intensity_on_each_fixture(self):
        app = self.app
        look = next(l for l in st.DEFAULT_LOOKS if l["name"] == "Blue worship")
        st.apply_look(app, look)
        for name, levels in app.patch.levels.items():
            expected = st.look_values(look, levels)
            self.assertTrue(expected)
            self.assertEqual({key: levels[key] for key in expected}, expected, name)
        self.assertIn("White", st.look_values(look, app.patch.levels["Par 1"]))
        self.assertNotIn("White", st.look_values(look, app.patch.levels["Head 1"]))

    def test_blackout_look_uses_the_console_blackout(self):
        st.apply_look(self.app, next(l for l in st.DEFAULT_LOOKS if l["name"] == "Blackout"))
        self.assertTrue(self.app.patch.blackout)

    # ----- the service show -------------------------------------------------------------------
    def test_create_service_show_never_touches_the_open_show(self):
        app = self.app
        with tempfile.TemporaryDirectory() as folder:
            current = os.path.join(folder, "Owner show.json")
            app.write_project(current)
            app.autosave_project = current
            before = digest(current)
            cues = {key: {f: dict(v) for f, v in cue.items()} for key, cue in app.cues.items()}
            levels = {f: dict(v) for f, v in app.patch.levels.items()}
            undo = len(app.history.undo_stack)
            with self.assertRaises(ValueError):
                st.create_service_show(app, current)        # never over the owner's file
            target = os.path.join(folder, "Sunday Service (template).json")
            keys = st.create_service_show(app, target)
            self.assertEqual(len(keys), 12)
            self.assertEqual(digest(current), before)
            self.assertEqual(app.cues, cues)
            self.assertEqual({f: dict(v) for f, v in app.patch.levels.items()}, levels)
            self.assertEqual(len(app.history.undo_stack), undo)
            self.assertIsNone(app.service_template)
            data = read_json(target)
            self.assertEqual(len(data["service"]["segments"]), 12)
            from show_project import load_show
            _patch, loaded = load_show(target, include_programming=True)[:2]
            self.assertEqual(len(loaded), 12)
            app.autosave_project = None

    def test_create_service_show_refuses_while_output_is_live(self):
        app = self.app
        with tempfile.TemporaryDirectory() as folder:
            app.autosave_project = os.path.join(folder, "a.json")
            app.write_project(app.autosave_project)
            with mock.patch.object(type(app.live_output), "running", new_callable=mock.PropertyMock,
                                   return_value=True):
                with self.assertRaises(ValueError):
                    st.create_service_show(app, os.path.join(folder, "b.json"))
            self.assertFalse(os.path.exists(os.path.join(folder, "b.json")))
            app.autosave_project = None

    # ----- editor -----------------------------------------------------------------------------
    def test_editor_changes_a_look_and_the_deck_follows(self):
        from service_editor import open_service_template
        app = self.app
        window = open_service_template(app, self.root)
        self.addCleanup(window.destroy)
        window.parts["looks"].invoke()
        window.listing.selection_set("0")
        self.root.update()
        window.fields["name"].set("Altar wash")
        window.fields["intensity"].set("65")
        self.assertIsNotNone(window.apply())
        self.assertEqual(app.service_template["looks"][0]["name"], "Altar wash")
        self.assertIn("Altar wash", self.deck.look_buttons)
        window.fields["intensity"].set("250")
        self.assertIsNone(window.apply())
        self.assertIn("intensity", window.status.cget("text"))
        self.assertEqual(app.service_template["looks"][0]["intensity"], 65.0)

    # ----- Live keyboard ----------------------------------------------------------------------
    def key(self, action, widget=None):
        if not self.deck.page.winfo_viewable():
            self.root.deiconify()                           # keys only act on the visible deck
            self.addCleanup(self.root.withdraw)
            self.root.update()
        return self.deck.shortcut(SimpleNamespace(widget=widget or self.deck.page), action)

    def test_shortcuts_drive_playback_and_looks(self):
        app = self.app
        self.assertEqual(self.key("go"), "break")
        for _ in range(3):
            app.advance_transition()
        self.assertEqual(app.active_cue, (1, 0))
        self.key("go")
        for _ in range(3):
            app.advance_transition()
        self.assertEqual(app.active_cue, (1, 1))
        self.key("previous")
        for _ in range(3):
            app.advance_transition()
        self.assertEqual(app.active_cue, (1, 0))
        self.key("look3")                                   # Blue worship
        self.assertEqual(app.patch.levels["Par 1"]["Blue"],
                         st.look_values(st.DEFAULT_LOOKS[2], app.patch.levels["Par 1"])["Blue"])
        self.key("groups")
        self.assertEqual(self.deck.access, "groups")
        self.key("looks")

    def test_shortcuts_ignore_typing_focused_buttons_dialogs_and_other_modes(self):
        app, deck = self.app, self.deck
        entry = tk.Entry(deck.page)
        self.addCleanup(entry.destroy)
        self.assertIsNone(self.key("go", entry))
        self.assertIsNone(self.key("go", deck.stop_button))    # Space presses the focused button itself
        dialog = tk.Toplevel(self.root)
        self.addCleanup(dialog.destroy)
        self.assertIsNone(self.key("go", dialog))
        app.select_mode("Program")
        self.root.update()
        self.assertIsNone(self.key("go"))
        app.select_mode("Live")
        self.root.update()
        self.assertIsNone(app.active_cue)

    def test_output_key_only_turns_output_off(self):
        live = self.app.live_output
        with mock.patch.object(type(live), "running", new_callable=mock.PropertyMock, return_value=False), \
                mock.patch.object(live, "start", create=True) as start, mock.patch.object(live, "stop") as stop:
            self.key("output_off")                          # off already: nothing happens, never on
        start.assert_not_called()
        stop.assert_not_called()
        with mock.patch.object(type(live), "running", new_callable=mock.PropertyMock, return_value=True), \
                mock.patch.object(live, "stop") as stop:
            self.key("output_off")
        stop.assert_called_once()

    # ----- quick access -----------------------------------------------------------------------
    def test_group_buttons_set_group_masters(self):
        app, deck = self.app, self.deck
        app.groups.configure(values=["All", "Front", "Rear"])
        deck.build_groups()
        self.assertEqual(sorted(deck.group_rows), ["Front", "Rear"])
        _level, buttons = deck.group_rows["Front"]
        buttons[1].invoke()                                 # 50 %
        self.assertEqual(app.group_masters.get("Front"), 50)
        deck.paint_groups()
        self.assertEqual(deck.group_rows["Front"][0].cget("text"), "50 %")
        buttons[2].invoke()
        self.assertEqual(app.group_masters.get("Front"), 100)

    def test_tap_sets_the_tempo_and_shows_it(self):
        app, deck = self.app, self.deck
        clock = [100.0]
        app.sync.clock = lambda: clock[0]
        for _ in range(4):
            self.key("tap")
            clock[0] += 0.5                       # 120 BPM
        self.assertEqual(app.sync.source, "Tap")
        self.assertIn("120 BPM · tap", deck.bpm_label.cget("text"))

    def test_manual_overrides_are_shown(self):
        app, deck = self.app, self.deck
        app.manual_overrides = {"Par 1": {"Dimmer": 10, "Red": 3}}
        deck.refresh(force=True)
        self.assertIn("2 manual overrides held", deck.status_note.cget("text"))
        app.manual_overrides = {}

    def test_presets_offer_service_colours_when_the_show_has_no_palettes(self):
        app, deck = self.app, self.deck
        app.palettes = {}
        deck.build_presets()
        self.assertIn("Blue", deck.preset_buttons)
        deck.preset_buttons["Blue"].invoke()
        self.assertEqual(app.patch.levels["Head 1"]["Blue"], 255)
        self.assertEqual(app.patch.levels["Par 1"]["White"], 32)        # RGBW: the common part on white
        self.assertIn("Blue on 2 fixtures", deck.status_note.cget("text"))
