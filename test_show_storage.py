"""Phase 4 show storage: Save / Save As / Save a copy, backups, autosave retention, recovery that
never turns output on, and the service template persisting with the show.

Simulation only: temporary files, no interface, nothing transmitted. The console window is withdrawn.
"""
import json
import os
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

from enterprise_pool import EnterprisePatch
from patch_engine import Fixture

PAR = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}


def read_json(path):
    with open(path, encoding="utf-8") as source:
        return json.load(source)


@unittest.skipIf(sys.platform == "darwin" and os.environ.get("CI"), "Console tests run on Linux and Windows (macOS runners stall)")
class ShowStorageTests(unittest.TestCase):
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
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        app.patch = EnterprisePatch()
        app.patch.add(Fixture("Par 1", 1, 1, 4, dict(PAR), "Front"))
        app.cues = {(1, 0): {"Par 1": {"Dimmer": 90}}}
        app.cue_names = {(1, 0): "Welcome"}
        app.service_template = None
        app.autosave_project = None
        self.path = os.path.join(self.folder.name, "Sunday.json")

    def test_save_as_then_save_keeps_the_previous_file_as_bak(self):
        app = self.app
        with mock.patch("enterprise_console.filedialog.asksaveasfilename", return_value=self.path):
            app.save_project()
        self.assertEqual(Path(app.autosave_project), Path(self.path))
        app.cue_names[(1, 0)] = "Welcome song"
        self.assertEqual(app.save_show(), "break")
        with open(self.path, encoding="utf-8") as saved, open(self.path + ".bak", encoding="utf-8") as backup:
            self.assertIn("Welcome song", saved.read())
            self.assertNotIn("Welcome song", backup.read())   # the previous save
        self.assertTrue(os.path.isfile(self.path + ".bak"))
        self.assertIn("Saved Sunday.json", app.show_message)

    def test_save_without_a_file_asks_where(self):
        app = self.app
        with mock.patch("enterprise_console.filedialog.asksaveasfilename", return_value=self.path) as ask:
            app.save_show()
        ask.assert_called_once()
        self.assertTrue(os.path.isfile(self.path))

    def test_save_a_copy_keeps_working_on_the_open_show(self):
        app = self.app
        app.write_project(self.path)
        app.autosave_project = Path(self.path)
        copy = os.path.join(self.folder.name, "Copy.json")
        with mock.patch("enterprise_console.filedialog.asksaveasfilename", return_value=copy):
            self.assertEqual(app.save_copy(), copy)
        self.assertEqual(Path(app.autosave_project), Path(self.path))
        self.assertTrue(os.path.isfile(copy))
        with mock.patch("enterprise_console.filedialog.asksaveasfilename", return_value=self.path), \
                mock.patch("enterprise_console.messagebox.showerror") as error:
            self.assertIsNone(app.save_copy())             # a copy never replaces the open show
        error.assert_called_once()

    def test_autosave_keeps_the_chosen_number_of_versions_and_never_touches_the_show(self):
        from show_recovery import recovery_directory, save_snapshot, snapshots
        app = self.app
        app.write_project(self.path)
        with open(self.path, "rb") as source:
            original = source.read()
        for level in range(6):
            app.cues[(1, 0)]["Par 1"]["Dimmer"] = level
            save_snapshot(self.path, app.write_project, 3)
        self.assertEqual(len(snapshots(recovery_directory(self.path))), 3)
        with open(self.path, "rb") as source:
            self.assertEqual(source.read(), original)

    def test_recovery_restores_with_output_off_and_autosave_paused(self):
        from show_recovery import recovery_directory, save_snapshot, snapshots
        app = self.app
        app.write_project(self.path)
        save_snapshot(self.path, app.write_project, 3)
        snapshot = str(snapshots(recovery_directory(self.path))[0])
        live = app.live_output
        with mock.patch.object(live, "start", create=True) as start:
            self.assertTrue(app.restore_project(snapshot, recovery=True, confirm=False))
        start.assert_not_called()
        self.assertFalse(live.running)
        self.assertIsNone(app.autosave_project)          # Save As a new show to resume autosave
        self.assertIn("Par 1", app.patch.fixtures)

    def test_service_template_and_everything_else_survive_save_and_open(self):
        import service_template as st
        app = self.app
        template = st.defaults()
        template["looks"][1]["name"] = "Altar wash"
        app.service_template = template
        app.write_project(self.path)
        app.service_template = None
        app.restore_project(self.path, recovery=False, confirm=False)
        self.assertEqual(app.service_template["looks"][1]["name"], "Altar wash")
        again = os.path.join(self.folder.name, "again.json")
        app.write_project(again)
        ignored = {"saved_at", "version", "format_version", "application", "generator"}
        first = {k: v for k, v in read_json(self.path).items() if k not in ignored}
        second = {k: v for k, v in read_json(again).items() if k not in ignored}
        self.assertEqual(first, second)
