"""Choosing a group always selects it, whatever was picked before (Phase 8, fix 1). Simulated only."""
import tempfile
import time
import tkinter as tk
import unittest
from tkinter import ttk
from unittest import mock

from patch_engine import Fixture

HEAD = {"Dimmer": 1, "Pan": 2, "Tilt": 3, "Red": 4, "Green": 5, "Blue": 6}
GROUPS = ("Floor heads MH5-8", "LED bars", "Minis MH17-24", "Minis MH9-16", "Stage spotlights", "Stage wash MH1-4", "Back row", "Haze", "House")


def every(widget):
    for child in widget.winfo_children():
        yield child
        yield from every(child)


class GroupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.env = mock.patch.dict("os.environ", {"XDG_CONFIG_HOME": cls.folder.name, "LOCALAPPDATA": cls.folder.name})
        cls.env.start()
        from enterprise_console import EnterpriseConsole
        cls.root = tk.Tk()
        cls.root.geometry("1440x900")
        cls.app = EnterpriseConsole(cls.root)
        cls.app.patch.remove(list(cls.app.patch.fixtures))
        for i, group in enumerate(GROUPS):
            for n in (1, 2):
                cls.app.patch.add(Fixture(f"{group} {n}", 1, i * 12 + n * 6 - 5, 6, dict(HEAD), group))
        cls.app.refresh_table()
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()
        cls.env.stop()
        cls.folder.cleanup()

    def lights(self, group):
        return {f"{group} 1", f"{group} 2"}

    def test_the_list_lets_go_of_a_picked_light(self):
        app = self.app
        app.choose_programmer_fixture("LED bars 1")
        for group in GROUPS:
            app.groups.set(group)
            app.groups.event_generate("<<ComboboxSelected>>")
            self.root.update()
            self.assertEqual(set(app.programmer_targets()), self.lights(group))
        app.program_attributes({"Dimmer": 77})
        self.assertEqual({n for n, v in app.patch.levels.items() if v["Dimmer"] == 77}, self.lights(GROUPS[-1]))

    def test_every_group_has_a_button_with_its_name(self):
        pool, seen = self.app.fixture_pool, {}
        for _ in range(6):
            for button in pool.groups.winfo_children():
                seen[button.cget("text")] = button
                if not button.cget("text").startswith("More"):
                    self.assertIn(button.cget("text"), ("All", *GROUPS))
            more = [b for b in pool.groups.winfo_children() if b.cget("text").startswith("More")]
            if not more:
                break
            more[0].invoke()
            self.root.update()
        self.assertLessEqual({"All", *GROUPS}, set(seen))

    def test_long_names_keep_their_start_and_end(self):
        pool = self.app.fixture_pool
        with mock.patch.object(pool, "group_width", return_value=90):
            text = pool.fit_group("Stage left upper catwalk side light 12", 1)
        self.assertTrue(text.startswith("Sta") and text.endswith("12") and "…" in text, text)

    def test_the_buttons_come_to_rest_at_every_width(self):
        """Buttons that widened their pane, which changed the buttons, froze the window (found by the whole test run)."""
        pool = self.app.fixture_pool
        built = []
        with mock.patch.object(pool, "group_places", side_effect=lambda g, f=pool.group_places: built.append(1) or f(g)):
            for width in (1440, 1024, 1180, 1366, 1920, 1440):
                self.root.geometry(f"{width}x900")
                before = len(built)
                end = time.monotonic() + .4
                while time.monotonic() < end:
                    self.root.update_idletasks()
                    self.root.dooneevent(2) if hasattr(self.root, "dooneevent") else self.root.tk.dooneevent(2)
                self.assertLess(len(built) - before, 8, width)

    def test_fixtures_page_picker_selects_the_group(self):
        app = self.app
        app.select_workspace("Fixtures", "Fixtures")
        self.root.update()
        pickers = [w for w in every(self.root) if isinstance(w, ttk.Combobox) and tuple(w.cget("values"))[:1] == ("All",)
                   and w is not app.groups and "LED bars" in w.cget("values") and str(w.cget("state")) == "readonly"]
        self.assertEqual(len(pickers), 1)
        app.choose_programmer_fixture("House 2")
        for group in ("LED bars", "Stage wash MH1-4"):
            pickers[0].set(group)
            pickers[0].event_generate("<<ComboboxSelected>>")
            self.root.update()
            self.assertEqual(set(app.programmer_targets()), self.lights(group))
        pickers[0].set("All")
        pickers[0].event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual(set(app.programmer_targets()), self.lights("Stage wash MH1-4"), "showing all lights keeps the selection")


if __name__ == "__main__":
    unittest.main()
