"""Real keystrokes (focus + event_generate) while typing in fields and with a dialog open.

Simulation only: no interface is opened and nothing is transmitted. The shortcuts of the Live deck
and the console (GO, Previous, Hold, Stop, Release, quick looks 1-0, tabs, Tap, Output off, undo,
save, select all) must not act while the operator types in a text field, a spin box or a combo box,
or while a dialog has the keyboard. Escape is the documented emergency blackout and only ever
turns blackout ON.
"""
import os
import sys
import tempfile
import tkinter as tk
import unittest
from tkinter import ttk
from unittest import mock

from enterprise_pool import EnterprisePatch
from patch_engine import Fixture

PAR = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4, "White": 5}
KEYS = ("<space>", "<Return>", "<Right>", "<Left>", "<Prior>", "<Next>", "<BackSpace>", "<h>", "<H>", "<S>",
        "<r>", "<R>", "<t>", "<T>", "<O>", "<l>", "<g>", "<p>", "<Key-1>", "<Key-5>", "<Key-0>")
MOD = "Command" if tk.TkVersion and sys.platform == "darwin" else "Control"


class InOwnProcess(unittest.TestCase):
    """Real keyboard focus is taken here, so these tests run in a fresh interpreter: in the full
    suite, after other modules have created and destroyed their own Tk roots, Tk's focus_force
    crashed (a Tk limitation with several interpreters in one process; Pulse has one)."""

    def test_keystrokes(self):
        import subprocess
        if os.environ.get("PULSE_KEYSTROKES_CHILD"):
            self.skipTest("already the child")
        result = subprocess.run([sys.executable, "-m", "unittest", "-q", "test_shortcut_keystrokes.KeystrokeTests"],
                                cwd=os.path.dirname(os.path.abspath(__file__)), capture_output=True, text=True,
                                timeout=300, env={**os.environ, "PULSE_KEYSTROKES_CHILD": "1"})
        self.assertEqual(result.returncode, 0, result.stderr[-3000:])
        if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
            self.skipTest("no display")
        self.assertIn("Ran 5 tests", result.stderr)
        self.assertNotIn("skipped", result.stderr)


@unittest.skipUnless(os.environ.get("PULSE_KEYSTROKES_CHILD"), "runs in its own process (InOwnProcess)")
class KeystrokeTests(unittest.TestCase):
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
        from enterprise_console import EnterpriseConsole
        cls.app = EnterpriseConsole(cls.root)
        cls.root.geometry("1280x720+0+0")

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
        for index in range(3):
            app.patch.add(Fixture(f"Par {index + 1}", 1, 1 + index * 5, 5, dict(PAR), "Front"))
        app.cues, app.cue_names, app.cue_timing, app.cue_effects = {}, {}, {}, {}
        app.cue_stack, app.stack_positions, app.active_cue = [], {}, None
        app.manual_overrides, app.cue_baseline = {}, None
        app.transition = app.hold_started = app.follow_at = app.pending_effects = None
        app.fade_seconds.set(0)
        app.cues[(1, 0)] = {name: {"Dimmer": 40} for name in app.patch.fixtures}
        app.cues[(1, 1)] = {name: {"Dimmer": 200} for name in app.patch.fixtures}
        app.cue_names.update({(1, 0): "Opening", (1, 1): "Verse"})
        app.set_black(False)
        self.root.deiconify()
        self.root.update()

    def state(self):
        app = self.app
        return (app.active_cue, app.patch.blackout, app.hold_started, app.sync.source,
                getattr(app.performance_deck, "access", None),
                {n: dict(v) for n, v in app.patch.levels.items()},
                bool(getattr(app.live_output, "running", False)))

    def type_into(self, widget, keys):
        # Keys only go to a mapped window: synthesising them for a dialog that is not on screen
        # yet crashed Tk under Xvfb (no window manager).
        import time
        top = widget.winfo_toplevel()
        top.deiconify()
        end = time.monotonic() + 3
        while not widget.winfo_viewable() and time.monotonic() < end:
            self.root.update()
            time.sleep(.02)
        self.assertTrue(widget.winfo_viewable())
        # the application takes the keyboard once (focus_force on a dialog itself crashed Tk under
        # Xvfb in the full suite), then the widget gets the focus as a click would give it
        self.root.focus_force()
        self.root.update()
        widget.focus_set()
        self.root.update()
        self.assertEqual(str(self.root.focus_get()), str(widget))
        for key in keys:
            widget.event_generate(key, when="tail")
            self.root.update()

    def fields(self, parent):
        entry = ttk.Entry(parent)
        spin = ttk.Spinbox(parent, from_=0, to=10)
        combo = ttk.Combobox(parent, values=("a", "b"))
        text = tk.Text(parent, height=2, width=20)
        for widget in (entry, spin, combo, text):
            widget.pack()
        return entry, spin, combo, text

    def test_live_deck_keys_do_nothing_while_typing(self):
        app = self.app
        app.select_mode("Live")
        self.root.update()
        page = app.performance_deck.page
        for widget in self.fields(page):
            with self.subTest(widget=widget.winfo_class()):
                before = self.state()
                self.type_into(widget, KEYS)
                self.assertEqual(self.state(), before)
            widget.destroy()

    def test_console_keys_do_nothing_while_typing(self):
        app = self.app
        app.select_mode("Program")
        self.root.update()
        app.patch.levels["Par 1"]["Dimmer"] = 77
        app.history.record(app.programmer_state(), app.programmer_state())
        holder = ttk.Frame(self.root)
        holder.place(x=0, y=0)
        self.addCleanup(holder.destroy)
        with mock.patch.object(app, "save_project") as save_as, mock.patch.object(app, "write_show", create=True):
            for widget in self.fields(holder):
                with self.subTest(widget=widget.winfo_class()):
                    before = self.state()
                    self.type_into(widget, (f"<{MOD}-z>", f"<{MOD}-y>", f"<{MOD}-a>", f"<{MOD}-s>",
                                            f"<{MOD}-Shift-S>", *KEYS))
                    self.assertEqual(self.state(), before)
            save_as.assert_not_called()

    def test_a_dialog_has_the_keyboard(self):
        app = self.app
        app.select_mode("Live")
        self.root.update()
        dialog = tk.Toplevel(self.root)
        self.addCleanup(dialog.destroy)
        button = ttk.Button(dialog, text="OK")
        button.pack()
        entry, *_rest = self.fields(dialog)
        for widget in (dialog, button, entry):
            with self.subTest(widget=widget.winfo_class()):
                before = self.state()
                self.type_into(widget, KEYS)
                self.assertEqual(self.state(), before)

    def test_escape_only_ever_turns_blackout_on(self):
        app = self.app
        app.select_mode("Live")
        self.root.update()
        entry = ttk.Entry(app.performance_deck.page)
        entry.pack()
        self.addCleanup(entry.destroy)
        self.assertFalse(app.patch.blackout)
        self.type_into(entry, ("<Escape>",))
        self.assertTrue(app.patch.blackout)
        self.type_into(entry, ("<Escape>",))
        self.assertTrue(app.patch.blackout)              # never toggles back off

    def test_deck_keys_work_when_no_field_has_the_keyboard(self):
        app = self.app
        app.select_mode("Live")
        self.root.update()
        self.type_into(app.performance_deck.page, ("<space>",))
        self.assertIsNotNone(app.active_cue)


if __name__ == "__main__":
    unittest.main()
