"""An unsaved show (for example an RDM import) survives quitting and is offered at the next start."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    import tkinter as tk
except ImportError:  # pragma: no cover
    tk = None

from patch_engine import Fixture


@unittest.skipIf(tk is None, "Tk not available")
@unittest.skipIf(sys.platform == "darwin" and os.environ.get("CI"), "Full-console tests run on Linux and Windows; macOS CI runners stall "
                                           "creating the console in-process (see test_fixtures_workspace)")
class UnsavedSessionTests(unittest.TestCase):
    def setUp(self):
        self.config = tempfile.TemporaryDirectory()
        self.environment = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.config.name,
                                                       "LOCALAPPDATA": self.config.name})
        self.environment.start()
        self.roots = []

    def tearDown(self):
        for root in self.roots:
            try:
                root.destroy()
            except tk.TclError:
                pass
        self.environment.stop()
        self.config.cleanup()

    def console(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover
            self.skipTest(f"No display: {exc}")
        root.withdraw()
        self.roots.append(root)
        from enterprise_console import EnterpriseConsole
        return EnterpriseConsole(root)

    def test_unsaved_patch_is_kept_and_offered_again(self):
        first = self.console()
        first.patch.add(Fixture("Head 1", 1, 1, 2, {"Dimmer": 1, "Pan": 2}, "RDM"))
        self.assertTrue(first.save_unsaved_session())
        path = first.session_path()
        self.assertTrue(path.exists())
        second = self.console()
        with mock.patch("enterprise_console.messagebox.askyesno", return_value=True) as asked:
            second.offer_unsaved_session()
        self.assertIn("1 fixtures", asked.call_args[0][1])
        self.assertIn("Head 1", second.patch.fixtures)
        self.assertIsNone(second.autosave_project)                 # still has to be saved as a show
        self.assertTrue(second.patch.blackout)

    def test_declining_keeps_a_copy_and_stops_asking(self):
        first = self.console()
        first.patch.add(Fixture("Head 1", 1, 1, 1, {"Dimmer": 1}, "RDM"))
        first.save_unsaved_session()
        second = self.console()
        with mock.patch("enterprise_console.messagebox.askyesno", return_value=False):
            second.offer_unsaved_session()
        self.assertFalse(second.session_path().exists())
        self.assertEqual(len(list(Path(self.config.name, "PulseLightingPro").glob("unsaved-session-declined-*"))), 1)
        self.assertNotIn("Head 1", second.patch.fixtures)

    def test_automatic_rdm_discovery_choice_survives_a_restart(self):
        def checkbox(root):
            stack = [root]
            while stack:
                widget = stack.pop()
                if widget.winfo_class() == "TCheckbutton" and widget.cget("text") == "Discover automatically":
                    return widget
                stack.extend(widget.winfo_children())
        first = self.console()
        box = checkbox(first.r)
        first.r.update()
        self.assertTrue(box.instate(["selected"]))              # default: on, as before
        first.r.globalsetvar(str(box.cget("variable")), False)
        from operator_preferences import load_preferences
        self.assertIs(load_preferences()["auto_rdm_discovery"], False)
        self.roots.remove(first.r)
        first.r.destroy()
        second = self.console()
        # Tk on macOS never drains update() for a second main window in one process (the application only
        # ever makes one), so lay out without it.
        second.r.update_idletasks()
        self.assertFalse(checkbox(second.r).instate(["selected"]))

    def test_virtual_demo_and_empty_patch_are_not_kept(self):
        console = self.console()
        self.assertFalse(console.save_unsaved_session())
        console.patch.simulation_only = True
        console.patch.add(Fixture("V 1", 1, 1, 1, {"Dimmer": 1}))
        self.assertFalse(console.save_unsaved_session())


if __name__ == "__main__":
    unittest.main()
