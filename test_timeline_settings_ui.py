"""Timeline (Figma 86:2426) and Settings (Figma 87:1531).

Simulation only: no interface is opened and nothing is transmitted. The console window is withdrawn.
"""
import os
import sys
import tempfile
import time
import tkinter as tk
from tkinter import ttk
import unittest
from unittest import mock

import timeline_workspace as tw


class TimeTextTests(unittest.TestCase):
    def test_shown_times_read_back_exactly(self):
        for value in (0.0, 2.5, 12.0, 12.25, 59.999, 60.0, 754.125, 35999.5):
            self.assertEqual(tw.parse_time(tw.start_text(value)), value)
            self.assertEqual(tw.parse_time(tw.seconds_text(value)), value)
        self.assertEqual(tw.start_text(12.0), "00:12.0")

    def test_blank_dash_and_default_mean_not_set(self):
        for text in ("", "  ", "—", "Default · 2 s"):
            self.assertIsNone(tw.parse_time(text))

    def test_wrong_times_are_refused(self):
        for text in ("two", "1:75", "x:10", "-1:10", "1:2:3"):
            with self.assertRaises(ValueError):
                tw.parse_time(text)


class CaptionTests(unittest.TestCase):
    def test_a_long_name_uses_two_lines_before_it_is_shortened(self):
        self.assertEqual(tw.split_caption("Choir special", 8, len, 1), None)
        self.assertEqual(tw.split_caption("Choir special", 8, len, 2), "Choir\nspecial")
        self.assertEqual(tw.split_caption("Choir special number", 9, len, 2, cut=True), "Choir\nspecial…")

    def test_no_line_is_ever_wider_than_its_block(self):
        for room in range(4, 20):
            shown = tw.split_caption("Congregational worship response", room, len, 2, cut=True)
            self.assertLessEqual(max(map(len, shown.split("\n"))), room)
            self.assertLessEqual(len(shown.split("\n")), 2)


@unittest.skipIf(sys.platform == "darwin" and os.environ.get("CI"), "Console tests run on Linux and Windows (macOS runners stall)")
class PageTests(unittest.TestCase):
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

    def show(self, page, size):
        self.root.deiconify()
        self.addCleanup(self.root.withdraw)
        self.root.geometry(size + "+0+0")
        self.app.select_workspace(page)
        # The window system answers a new size when it can, and the page fits itself 40 ms after that. On GitHub's Linux 40 quick
        # rounds were over before either: go on when the window has its size and the page has been at rest for a quarter of a second.
        wanted, end, rest, seen = int(size.split("x")[0]), time.monotonic() + 5, time.monotonic(), None
        while time.monotonic() < end and (self.root.winfo_width() != wanted or time.monotonic() - rest < .25):
            self.root.update()
            now = self.root.winfo_width(), self.app.timeline_workspace.loop_button.master.winfo_reqwidth()
            if now != seen:
                seen, rest = now, time.monotonic()
            time.sleep(.005)
        from run_tests import needs_screen
        needs_screen(self, self.root, size)

    def sequence(self):
        app, page = self.app, self.app.timeline_workspace
        app.bank.set(9)
        for slot in range(3):
            app.store(slot)
        app.cue_stack[:] = [(9, 0, 0.0), (9, 1, 10.25), (9, 2, 10.0)]
        app.cue_names[(9, 1)] = "Congregational worship response"
        app.timeline_refresh()

        def clean():
            app.cue_stack[:] = []
            for slot in range(3):
                for store in (app.cues, app.cue_names, app.cue_timing, app.cue_effects):
                    store.pop((9, slot), None)
            page.selected = page.selected_layer = None
            app.timeline_refresh()
        self.addCleanup(clean)
        return app, page

    def test_applying_unchanged_timing_changes_nothing(self):
        app, page = self.sequence()
        self.show("Timeline", "1280x720")
        stack = list(app.cue_stack)
        page.select(1)
        self.assertEqual(page.fields["start"].get(), "00:10.25")
        self.assertTrue(page.fields["fade_in"].get().startswith("Default"))
        self.assertTrue(page.update_cue())
        self.assertEqual(app.cue_stack, stack)
        self.assertIsNone(app.cue_timing[(9, 1)]["fade_in"])           # still the console default
        self.assertIsNone(app.cue_timing[(9, 1)]["follow"])

    def test_timeline_names_and_markers(self):
        app, page = self.sequence()
        self.show("Timeline", "1536x1024")
        page.select(1)
        self.root.update()
        self.assertEqual(page.subtitle.cget("text"), "Sequence · cue 02 Congregational worship response selected")
        self.assertEqual(page.inspector_title.cget("text"), "02 · Congregational worship response")
        captions = [page.canvas.itemcget(item, "text").replace("\n", " ") for item in page.canvas.find_all()
                    if page.canvas.type(item) == "text"]
        self.assertIn("Congregational worship response", captions)
        self.assertIn("Markers", captions)
        self.assertTrue(any(text.startswith("00:10.2") and "wait 10.25 s" in text for text in captions), captions)

    def test_effects_part_only_for_a_cue_with_effects(self):
        app, page = self.sequence()
        self.show("Timeline", "1280x720")
        page.select(0)
        self.assertFalse(page.layer_box.winfo_manager())
        app.cue_effects[(9, 0)] = [{"id": 1, "shape": "Pulse", "rate": .5, "depth": 50, "targets": ["A"]}]
        page.select(0)
        self.assertTrue(page.layer_box.winfo_manager())

    def test_inspector_hides_and_returns_beside_the_sequence(self):
        _app, page = self.sequence()
        self.show("Timeline", "1280x720")
        page.toggle_inspector()
        self.root.update()
        self.assertEqual(page.inspector_button.cget("text"), "Show inspector")
        page.toggle_inspector()
        for _ in range(10):
            self.root.update()
        self.assertGreater(page.inspector_card.winfo_rootx(), page.canvas.winfo_rootx())
        self.assertGreater(page.inspector_card.winfo_width(), 200)

    def cards(self):
        grid = self.app.settings_checks["grid"]
        while not (grid.winfo_manager() == "grid" and hasattr(grid, "tag")):
            grid = grid.master
        cards = {card.title.cget("text"): card for card in grid.master.grid_slaves()}
        self.assertEqual(set(cards), {"Interface", "Workstation & sign-in", "Workspace layout", "Window",
                                      "Preview settings"})
        return cards

    def test_settings_three_cards_over_two(self):
        self.show("Settings", "1536x1024")
        rows = {}
        for name, card in self.cards().items():
            rows.setdefault(card.winfo_rooty(), []).append((card.winfo_rootx(), name))
        self.assertEqual([[name for _x, name in sorted(row)] for _y, row in sorted(rows.items())],
                         [["Interface", "Workstation & sign-in", "Workspace layout"], ["Window", "Preview settings"]])

    def test_settings_cards_step_down_in_a_narrow_window(self):
        self.show("Settings", "900x700")
        cards = self.cards()
        self.assertLess(len({card.winfo_rootx() for card in cards.values()}), 3)
        self.show("Settings", "1536x1024")                              # and they come back
        self.assertEqual(cards["Interface"].winfo_rooty(), cards["Workspace layout"].winfo_rooty())

    def test_settings_choices_reach_the_console(self):
        import design_system as ds
        app = self.app
        self.addCleanup(lambda: (ds.SYSTEM.set_theme("Midnight"), ds.SYSTEM.set_scale(100)))
        app.interface_theme_box.set("Graphite")
        app.interface_theme_box.event_generate("<<ComboboxSelected>>")
        app.interface_size_box.set("125%")
        app.interface_size_box.event_generate("<<ComboboxSelected>>")
        self.root.update()
        self.assertEqual((ds.SYSTEM.theme.name, round(ds.SYSTEM.scale * 100)), ("Graphite", 125))
        self.assertEqual((app.operator_preferences["theme"], app.operator_preferences["ui_scale"]), ("Graphite", 125))

    def test_a_wrapped_row_keeps_its_colour_in_the_light_theme(self):
        import design_system as ds
        self.addCleanup(ds.SYSTEM.set_theme, "Midnight")
        ds.SYSTEM.set_theme("Studio Light")
        self.show("Timeline", "700x700")
        row = self.app.timeline_workspace.loop_button.master
        lines = [line for line in row.pack_slaves() if getattr(line, "_fluid_holder", False)]
        self.assertGreater(len(lines), 1, f"window {self.root.winfo_width()}, row {row.winfo_width()} of {row.winfo_reqwidth()} px")
        for line in lines:
            colour = (ttk.Style(line).lookup(line.cget("style") or "TFrame", "background")
                      if isinstance(line, ttk.Frame) else str(line.cget("background")))
            self.assertEqual(colour, ds.SYSTEM.theme.panel)

    def test_a_narrow_window_wraps_the_row_and_a_wide_one_puts_it_back(self):
        row = self.app.timeline_workspace.loop_button.master
        for size, wrapped in (("1536x1024", False), ("700x700", True), ("1536x1024", False), ("700x700", True)):
            self.show("Timeline", size)
            self.assertEqual(hasattr(row, "_fluid_pack"), wrapped, size)
            if wrapped:
                self.assertLess(row.winfo_reqwidth(), 700)

    def test_sidebar_choice_follows_the_sidebar(self):
        def boxes(widget):
            for child in widget.winfo_children():
                if isinstance(child, ttk.Checkbutton) and child.cget("text") == "Sidebar expanded":
                    yield child
                yield from boxes(child)
        app, box = self.app, next(boxes(self.root))
        self.addCleanup(app.sidebar_requested.set, app.sidebar_requested.get())
        app.sidebar_requested.set(True)
        self.assertFalse(box.instate(["selected"]))
        box.invoke()
        self.assertFalse(app.sidebar_requested.get())


if __name__ == "__main__":
    unittest.main()
