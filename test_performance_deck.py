"""Live Performance Deck (Figma 80:1358) and Guided Setup (Figma 80:1485) on the real console.

Simulation only: no interface is opened, nothing is sent. The console window is withdrawn.
"""
import os
import sys
import tempfile
import time
import tkinter as tk
import unittest
import unittest.mock
from unittest import mock

from enterprise_pool import EnterprisePatch
from patch_engine import Fixture
from tk_pump import pump

PAR = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}
HEAD = {"Dimmer": 1, "Pan": 2, "Tilt": 3, "Red": 4, "Green": 5, "Blue": 6}


@unittest.skipIf(sys.platform == "darwin" and os.environ.get("CI"), "Console tests run on Linux and Windows (macOS runners stall)")
class PerformanceDeckTests(unittest.TestCase):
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
        try:
            cls.app.quit()
        except Exception:
            pass
        try:
            cls.root.destroy()
        except tk.TclError:
            pass
        cls.environment.stop()
        cls.config.cleanup()

    def setUp(self):
        app = self.app
        app.patch = EnterprisePatch()
        app.patch.add(Fixture("Par 1", 1, 1, 4, dict(PAR), "Front"))
        app.patch.add(Fixture("Par 2", 1, 5, 4, dict(PAR), "Front"))
        app.patch.add(Fixture("Head 1", 1, 9, 6, dict(HEAD), "Rear"))
        app.cues, app.cue_names, app.cue_timing, app.cue_effects = {}, {}, {}, {}
        app.cue_stack, app.stack_positions, app.active_cue = [], {}, None
        app.effects.layers = []
        app.manual_overrides, app.cue_baseline = {}, None
        app.transition = app.hold_started = app.follow_at = app.pending_effects = None
        app.playback_stack = 0
        app.fade_seconds.set(0)
        app.fade_out_seconds.set(0)
        app.set_black(False)
        for slot, (name, level) in enumerate((("Opening", 40), ("Verse", 120), ("Chorus", 255))):
            app.cues[(1, slot)] = {fixture: {"Dimmer": level} for fixture in app.patch.fixtures}
            app.cue_names[(1, slot)] = name
        app.select_mode("Live")
        pump(self.root)
        self.deck = app.performance_deck

    def tearDown(self):
        self.app.palettes = {}
        self.app.movement_limits = {}
        self.app.set_black(True)

    def test_a_stored_position_is_recalled_from_the_presets_tab(self):
        # Palettes hold values per fixture; the button looked for the fixture names as attributes and did nothing.
        app = self.app
        app.palettes = {"Position": {"Pulpit": {"Head 1": {"Pan": 40, "Tilt": 200}, "Gone": {"Pan": 1}}},
                        "Color": {"Mix": {"Par 1": {"Red": 9}, "Par 2": {"Red": 7}}}}
        self.deck.preset(("palette", "Position", "Pulpit"), "Pulpit")
        self.assertEqual((app.patch.levels["Head 1"]["Pan"], app.patch.levels["Head 1"]["Tilt"]), (40, 200))
        self.assertIn("1 fixture", self.deck.message)
        self.deck.preset(("palette", "Color", "Mix"), "Mix")
        self.assertEqual([app.patch.levels[n]["Red"] for n in ("Par 1", "Par 2")], [9, 7])
        app.restore_programmer(app.history.undo(app.programmer_state()))
        self.assertNotEqual(app.patch.levels["Par 1"]["Red"], 9)          # one undo step for the whole palette

    def test_a_stored_position_respects_the_movement_limits(self):
        app = self.app
        app.palettes = {"Position": {"Wall": {"Head 1": {"Pan": 255, "Tilt": 128}}}}
        app.movement_limits = {"Head 1": {"Pan": (0, 30000)}}
        app.program_palette("Position", "Wall")
        self.assertLessEqual(app.patch.levels["Head 1"]["Pan"], 30000 // 256)

    def settle(self):
        for _ in range(3):
            self.app.advance_transition()
            pump(self.root)

    def test_cue_stack_shows_every_cue_with_its_fade(self):
        deck = self.deck
        deck.refresh(force=True)
        self.assertEqual([row["detail"].cget("text") for row in deck.rows][:1], ["Next  ·  Fade 0.0 s"])
        self.assertEqual(len(deck.rows), 3)
        self.assertEqual(deck.next_name.cget("text"), "Opening")
        self.assertEqual(deck.current_name.cget("text"), "No cue running")
        self.assertTrue(deck.previous_button.instate(["disabled"]))

    def test_go_previous_hold_stop_use_the_console_playback(self):
        app, deck = self.app, self.deck
        deck.go_button.invoke()
        self.settle()
        self.assertEqual(app.active_cue, (1, 0))
        self.assertEqual(app.patch.levels["Par 1"]["Dimmer"], 40)
        deck.refresh(force=True)
        self.assertEqual((deck.current_caption.cget("text"), deck.current_name.cget("text")), ("CURRENT · 01", "Opening"))
        self.assertEqual(deck.next_name.cget("text"), "Verse")
        self.assertIn("On stage", deck.rows[0]["detail"].cget("text"))
        deck.go_button.invoke()
        self.settle()
        self.assertEqual(app.active_cue, (1, 1))
        deck.previous_button.invoke()
        self.settle()
        self.assertEqual(app.active_cue, (1, 0))
        app.fade_seconds.set(5)
        app.fade_out_seconds.set(5)
        deck.go_button.invoke()
        deck.hold_button.invoke()
        self.assertIsNotNone(app.hold_started)
        self.assertEqual(deck.hold_button.cget("text"), "RESUME")
        deck.hold_button.invoke()
        self.assertIsNone(app.hold_started)
        deck.stop_button.invoke()
        deck.refresh(force=True)
        self.assertEqual(deck.hold_button.cget("text"), "HOLD")

    def test_clicking_a_cue_jumps_to_it(self):
        app, deck = self.app, self.deck
        deck.refresh(force=True)
        self.assertTrue(deck.rows[2]["frame"].bind("<Return>") and deck.rows[2]["number"].bind("<Button-1>"))
        deck.jump(2)
        self.settle()
        self.assertEqual(app.active_cue, (1, 2))
        self.assertEqual(app.patch.levels["Head 1"]["Dimmer"], 255)

    def test_select_stack_and_settings(self):
        app, deck = self.app, self.deck
        app.cues[(2, 0)] = {"Par 1": {"Dimmer": 10}}
        items = dict((entry[0], entry[1]) for entry in deck.stack_items() if entry)
        self.assertIn("Stack 2 · 1 cue", items)
        items["Stack 2 · 1 cue"]()
        self.assertEqual(app.playback_stack, 2)
        self.assertEqual(len(deck.rows), 1)
        self.assertEqual(deck.stack_title.cget("text"), "Cue stack 2")
        items["All cues"]()
        self.assertEqual(len(deck.rows), 4)
        app.cues.pop((2, 0))
        deck.settings_button.invoke()
        self.assertEqual((app.current_mode(), app.current_workspace()), ("Program", "Show Control"))
        app.select_mode("Live")

    def test_quick_looks_program_all_fixtures_and_clear(self):
        import service_template
        app, deck = self.app, self.deck
        self.assertEqual(list(deck.look_buttons), list(service_template.LOOKS))     # the template's ten looks
        deck.look_buttons["Blue worship"].invoke()
        look = next(l for l in service_template.DEFAULT_LOOKS if l["name"] == "Blue worship")
        for name, levels in app.patch.levels.items():
            expected = service_template.look_values(look, levels)
            self.assertEqual({k: levels[k] for k in expected}, expected, name)
        self.assertIn("Blue worship: 3 fixtures", deck.status_note.cget("text"))
        deck.look_buttons["Praise movement"].invoke()
        moving = [l for l in app.effects.layers if l.name.startswith(service_template.TEMPLATE_PREFIX)]
        self.assertEqual([(layer.shape, layer.targets) for layer in moving], [("Circle", ("Head 1",))])
        self.assertIn("1 effect running", deck.status_note.cget("text"))
        deck.look_buttons["Static look"].invoke()                # stops the movement, keeps the colour
        self.assertFalse([l for l in app.effects.layers if l.name.startswith(service_template.TEMPLATE_PREFIX)])
        app.undo_programming()                     # looks are undoable programmer steps
        self.assertEqual(len([l for l in app.effects.layers if l.name.startswith(service_template.TEMPLATE_PREFIX)]), 1)
        deck.look_buttons["Blackout"].invoke()
        self.assertTrue(app.patch.blackout)
        app.set_black(False)

    def test_quick_looks_follow_permissions(self):
        app, deck = self.app, self.deck
        before = app.patch.levels["Par 1"]["Red"]
        with mock.patch.object(app, "command_allowed", return_value=False):
            deck.look_buttons["Warm white"].invoke()
        self.assertEqual(app.patch.levels["Par 1"]["Red"], before)
        self.assertIn("need an operator", deck.status_note.cget("text"))

    def test_preview_views_and_status_line(self):
        app, deck = self.app, self.deck
        deck.set_view("Top")
        self.assertEqual(app.stage_canvas_override[deck.stage][0], "Top")
        self.assertTrue(deck.view_button.cget("text").startswith("Top"))
        deck.fit_stage()
        deck.set_view("3D")
        deck.refresh(force=True)
        self.assertEqual(deck.status_line.cget("text"), "Preview only — physical output is OFF.")
        self.assertEqual(deck.looks_target.cget("text"), "Preview")
        self.assertEqual(deck.stage_tag.cget("text"), "SIMULATED PREVIEW")

    def test_go_is_paused_by_an_output_fault(self):
        app, deck = self.app, self.deck
        app.installation_fault = "Route lost"
        try:
            deck.refresh(force=True)
            self.assertTrue(deck.go_button.instate(["disabled"]))
            self.assertIn("PAUSED", deck.go_button.cget("text"))
        finally:
            app.installation_fault = None
        deck.refresh(force=True)
        self.assertFalse(deck.go_button.instate(["disabled"]))

    def test_blackout_output_master_stay_in_the_bar_in_every_mode(self):
        app = self.app
        for mode in ("Live", "Program", "Setup"):
            app.select_mode(mode)
            pump(self.root)
            self.assertTrue(app.output_button.winfo_manager() and app.blackout_button.winfo_manager(), mode)
        app.select_mode("Live")

    def test_playback_and_quick_looks_fit_1280x720_and_1366x768(self):
        """GO, PREVIOUS, HOLD, STOP, Release, Cue stack settings and all quick looks are on screen
        without scrolling on the two common small screens (100 % text)."""
        app, deck, root = self.app, self.deck, self.root
        import design_system as ds
        if round(ds.SYSTEM.scale * 100) != 100:
            self.skipTest("measured at 100 % text")
        root.deiconify()
        self.addCleanup(root.withdraw)
        for size in ("1280x720", "1366x768"):
            root.geometry(size + "+0+0")
            end = time.monotonic() + 1.5
            while time.monotonic() < end:
                pump(root)
                time.sleep(.02)
            view = deck.scroll.canvas
            top, bottom = view.winfo_rooty(), view.winfo_rooty() + view.winfo_height()
            left, right = view.winfo_rootx(), view.winfo_rootx() + view.winfo_width()
            keys = [deck.previous_button, deck.go_button, deck.hold_button, deck.stop_button,
                    deck.release_button, deck.settings_button, *deck.look_buttons.values()]
            for key in keys:
                self.assertTrue(key.winfo_ismapped(), (size, key.cget("text")))
                self.assertGreaterEqual(key.winfo_rooty(), top, (size, key.cget("text")))
                self.assertLessEqual(key.winfo_rooty() + key.winfo_height(), bottom, (size, key.cget("text")))
                self.assertGreaterEqual(key.winfo_rootx(), left, (size, key.cget("text")))
                self.assertLessEqual(key.winfo_rootx() + key.winfo_width(), right, (size, key.cget("text")))
            self.assertEqual(deck.scroll.canvas.yview(), (0.0, 1.0), size)

    def test_live_panels_can_be_hidden_and_are_remembered(self):
        app, deck = self.app, self.deck
        deck.set_panels(preview=False, looks=False)
        pump(self.root)
        self.assertFalse(deck.preview_card.winfo_manager() or deck.looks_card.winfo_manager())
        self.assertEqual(app.operator_preferences["live_layout"],
                         {"view": deck.view.get(), "preview": False, "looks": False, "cue_cards": True})
        self.assertEqual(int(deck.stack_card.grid_info()["columnspan"]), 2)
        app.reset_workspace_layout()
        pump(self.root)
        self.assertTrue(deck.preview_card.winfo_manager() and deck.looks_card.winfo_manager())
        self.assertEqual(app.current_workspace(), "Programmer")
        app.select_mode("Live")

    def test_integration_center_reports_live_state_only(self):
        app = self.app
        app.select_workspace("Integration Center", "Integrations")
        pump(self.root)
        center = app.integration_center
        center.refresh(force=True)
        names = list(center.cards)
        self.assertEqual(names[:2], ["OSC", "Companion and Stream Deck"])
        self.assertIn("Browser remote", names)
        self.assertEqual(center.cards["OSC"]["value"].cget("text"), "Stopped")
        port = app.osc_input.start(0)
        try:
            center.refresh(force=True)
            self.assertEqual(center.cards["OSC"]["value"].cget("text"), "Listening")
            self.assertIn(f"127.0.0.1:{port}", center.cards["OSC"]["text"].cget("text"))
        finally:
            app.osc_input.stop()
        from integration_center import midi_backend
        midi = center.cards["MIDI"]["value"].cget("text")
        self.assertEqual(midi, "Closed" if midi_backend() else "Not available")
        app.select_mode("Live")

    def test_every_integration_card_opens_working_controls(self):
        """Each Integration Center card opens the page that holds its controls, and the controls
        there act on the live objects the card reports."""
        import socket
        import struct
        from tkinter import ttk
        app, root = self.app, self.root
        app.select_workspace("Integration Center", "Integrations")
        pump(root)
        center = app.integration_center
        center.refresh(force=True)
        wanted = {"OSC": ("Start local OSC", "Stop OSC"), "Companion and Stream Deck": ("Start local OSC",),
                  "MIDI": ("Find MIDI", "Open MIDI", "Close MIDI"), "Control mappings": ("Mapping activity",),
                  "Tempo and sync": ("Apply sync", "Tap tempo"), "Timecode": ("Apply LTC",),
                  "Browser remote": ("Start HTTPS", "Start WebSocket", "Revoke all pairings"),
                  "Audio input": ("Detect inputs", "Start audio input"), "Slides": ("Programs…",)}
        self.assertEqual(set(center.cards), {*wanted, "Joystick", "Keys and signals out"})
        self.assertEqual(center.cards["Joystick"]["value"].cget("text"), "Off")
        center.cards["Joystick"]["settings"].invoke()                    # a window of its own, not a page
        self.assertTrue(app.joystick_window.window.winfo_exists())
        self.assertEqual(app.current_workspace(), "Integrations")
        with unittest.mock.patch("operator_preferences.save_preferences"):
            app.joystick_window.window.destroy()

        def buttons(page):
            stack, found = [page], {}
            while stack:
                widget = stack.pop()
                if isinstance(widget, ttk.Button):
                    found[widget.cget("text")] = widget
                stack.extend(widget.winfo_children())
            return found
        pages = {}
        for name, labels in wanted.items():
            center.cards[name]["settings"].invoke()
            pump(root)
            page = root.nametowidget(app.tabs.select()) if hasattr(app, "tabs") else None
            notebook = next(w for w in root.winfo_children() if isinstance(w, ttk.Notebook))
            page = root.nametowidget(notebook.select())
            self.assertEqual(notebook.tab(page, "text"), center.cards[name]["settings"].page, name)
            found = buttons(page)
            for label in labels:
                self.assertIn(label, found, name)
            pages[name] = found
            self.assertEqual(app.current_mode(), "Program")
        # OSC: the page's Start button opens the listener the card reports; a /pulse/master message
        # reaches the console's master.
        pages["OSC"]["Start local OSC"].invoke()
        self.addCleanup(app.osc_input.stop)
        port = app.osc_input.socket.getsockname()[1]
        center.refresh(force=True)
        self.assertEqual(center.cards["OSC"]["value"].cget("text"), "Listening")
        raw = b"/pulse/master\0\0\0" + b",i\0\0" + struct.pack(">i", 37)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            sender.sendto(raw, ("127.0.0.1", port))
        end = time.monotonic() + 2
        while time.monotonic() < end and app.master.get() != 37:
            pump(root)
            app.process_preview_commands()
            time.sleep(.02)
        self.assertEqual(app.master.get(), 37)
        app.master.set(100)
        pages["OSC"]["Stop OSC"].invoke()
        center.refresh(force=True)
        self.assertEqual(center.cards["OSC"]["value"].cget("text"), "Stopped")
        # Tempo: Tap tempo twice half a second apart gives 120 BPM on the card.
        source = app.sync.source
        self.addCleanup(app.sync.configure, source, 120, 0)
        app.sync.configure("Tap", 120, 0)
        now = app.sync.clock()
        app.sync.tap(now - .5)
        app.sync.tap(now)
        center.refresh(force=True)
        self.assertEqual(center.cards["Tempo and sync"]["value"].cget("text"), "120.0 BPM")
        app.select_mode("Live")

    def test_guided_setup_next_step_follows_the_rig(self):
        app = self.app
        app.select_mode("Setup")
        app.select_setup_step("Connections")
        setup = app.guided_setup
        setup.refresh(force=True)
        self.assertEqual(setup.stat_cards["Patched fixtures"][1].cget("text"), "3")
        self.assertEqual(setup.stat_cards["Physical output"][1].cget("text"), "OFF")
        self.assertIn(setup.found_title.cget("text"), ("No interface found",) + tuple(
            f"{n} interface{'s' if n != 1 else ''} found" for n in range(1, 9)))
        saved = app.patch.fixtures
        try:
            app.patch.fixtures = {}
            setup.refresh(force=True)
            if setup.found_title.cget("text") != "No interface found":
                self.assertEqual(setup.step_title.cget("text"), "Next: patch fixtures")
                setup.step_primary.invoke()
                self.assertEqual((app.current_mode(), app.current_workspace()), ("Setup", "Patch"))
        finally:
            app.patch.fixtures = saved
        app.select_setup_step("Connections")
        app.select_mode("Live")


if __name__ == "__main__":
    unittest.main()


class WorkspaceLayoutPreferenceTests(unittest.TestCase):
    def test_layout_preferences_are_validated(self):
        from operator_preferences import validate_preferences
        values = validate_preferences({"workspace_mode": "Live", "workspace_page": "Effects", "setup_step": "Advanced",
                                       "start_mode": "Setup",
                                       "live_layout": {"view": "Top", "preview": False, "looks": True, "x": 1}})
        self.assertEqual((values["workspace_mode"], values["workspace_page"], values["setup_step"], values["start_mode"]),
                         ("Live", "Effects", "Advanced", "Setup"))
        self.assertEqual(values["live_layout"], {"view": "Top", "preview": False, "looks": True})
        bad = validate_preferences({"workspace_mode": "Debug", "workspace_page": "x" * 80, "setup_step": "Wiring",
                                    "live_layout": {"view": "Fisheye", "preview": "no"}, "start_mode": 3})
        self.assertFalse({"workspace_mode", "workspace_page", "setup_step", "live_layout", "start_mode"} & set(bad))
