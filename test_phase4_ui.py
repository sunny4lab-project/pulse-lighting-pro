"""Phase 4 interface fixes: fixture pool names stay distinguishable, saved views stay reachable,
the Executors bank fits the page.

Simulation only: no interface is opened and nothing is transmitted. The console window is withdrawn.
"""
import os
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
import unittest.mock
from unittest import mock

from enterprise_controls import tile_name


class TileNameTests(unittest.TestCase):
    def test_long_profile_names_keep_their_number(self):
        names = [f"Mini 7x40W RGBW 4in1 Bee Eye LED Moving Head Light LM074 {n}" for n in range(1, 9)]
        tiles = [tile_name(name) for name in names]
        self.assertEqual(len(set(tiles)), 8)                  # eight heads, eight different tiles
        self.assertTrue(all(len(tile) <= 11 for tile in tiles))
        self.assertEqual(tiles[2], "Mini 7x40…3")

    def test_short_names_are_unchanged(self):
        self.assertEqual(tile_name("Par 12"), "Par 12")
        self.assertEqual(tile_name("Front wash left"), "Front wash…")


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


@unittest.skipIf(sys.platform == "darwin" and os.environ.get("CI"), "Console tests run on Linux and Windows (macOS runners stall)")
class ConsoleLayoutTests(unittest.TestCase):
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

    def show(self, size):
        self.root.deiconify()
        self.addCleanup(self.root.withdraw)
        self.root.geometry(size + "+0+0")
        for _ in range(40):
            self.root.update()
        from run_tests import needs_screen
        needs_screen(self, self.root, size)

    def test_twelve_saved_views_wrap_inside_the_stage_pane(self):
        import stage_views
        app = self.app
        panels = app.visualizer_panels
        app.stage_views = [stage_views.capture(f"View {n}", "3D", (0.6, 0.3), 1.0, (0, 0), set())
                           for n in range(stage_views.MAX_VIEWS)]
        app.select_workspace("Enterprise programmer", "Visualizer")
        self.show("1280x720")
        panels.show(True)
        panels.refresh_views()
        for _ in range(20):
            self.root.update()
        right = panels.cards.winfo_rootx() + panels.cards.winfo_width()
        cards = [card for card, _title, _view in panels.card_widgets]
        self.assertEqual(len(cards), stage_views.MAX_VIEWS)
        for card in cards:
            self.assertLessEqual(card.winfo_rootx() + card.winfo_reqwidth(), right + 1)
        rows = {int(card.grid_info()["row"]) for card in cards}
        self.assertGreater(len(rows), 1)
        app.stage_views = []

    def test_saved_views_stay_inside_the_pane_while_the_window_is_resized(self):
        import design_system as ds
        import stage_views
        app = self.app
        panels = app.visualizer_panels
        app.stage_views = [stage_views.capture(f"Saved view with a long name {n}", "3D", (0.6, 0.3), 1.0, (0, 0),
                                               set()) for n in range(stage_views.MAX_VIEWS)]
        app.select_workspace("Enterprise programmer", "Visualizer")
        try:
            for scale in (100, 125):
                ds.SYSTEM.set_scale(scale)
                for size in ("1920x1080", "1280x720", "1600x900", "1366x768", "1280x720"):
                    with self.subTest(scale=scale, size=size):
                        self.show(size)
                        panels.show(True)
                        panels.refresh_views()
                        for _ in range(15):
                            self.root.update()
                        panels.refresh_views()        # the Visualizer's own refresh tick
                        self.root.update()
                        right = panels.cards.winfo_rootx() + panels.cards.winfo_width()
                        cards = [card for card, _title, _view in panels.card_widgets]
                        self.assertEqual(len(cards), stage_views.MAX_VIEWS)
                        for card in cards:
                            self.assertTrue(card.winfo_ismapped())
                            self.assertLessEqual(card.winfo_rootx() + card.winfo_reqwidth(), right + 1)
                        drawn = [canvas for canvas, _view in panels.thumbnails if canvas.find_all()]
                        self.assertEqual(len(drawn), len(cards))     # every thumbnail has its picture
        finally:
            ds.SYSTEM.set_scale(100)
            app.stage_views = []

    def test_fixtures_page_as_figma(self):
        """Figma 85:1875: three cards above one inventory card; mixed values are named, not edited."""
        app = self.app
        app.select_workspace("Fixtures")
        self.show("1536x1024")
        page = next(w for w in _walk(self.root) if hasattr(w, "fixture_console"))
        parts = page.fixture_console
        texts = {str(w.cget("text")) for w in _walk(page) if isinstance(w, (ttk.Label, tk.Label))}
        self.assertTrue({"Fixture library", "Fixture controls", "Patch inspector", "Fixture inventory",
                         "Position presets"} <= texts, texts)
        self.assertNotIn("Fixture preview", texts)
        names = app.patch.bulk_add("Figma", 2, 5, {"Dimmer": 1, "Pan": 2, "Tilt": 3}, "Heads")
        self.addCleanup(lambda: ([app.patch.fixtures.pop(n, None) for n in names], app.set_selection([])))
        first, second = (app.patch.fixtures[name] for name in names)
        self.assertNotEqual(first.address, second.address)
        app.set_selection(names)
        for _ in range(10):
            self.root.update()
        app.refresh_table()
        parts["refresh"]()
        self.assertEqual(parts["fields"]["Address"].get(), "Mixed")
        self.assertEqual(parts["fields"]["Universe"].get(),
                         str(first.universe) if first.universe == second.universe else "Mixed")
        self.assertEqual(str(parts["apply"].cget("state")), "disabled")     # only one can be edited
        app.set_selection(names[:1])
        parts["refresh"]()
        self.assertEqual(parts["fields"]["Address"].get(), str(first.address))
        self.assertEqual(str(parts["apply"].cget("state")), "normal")
        app.programmer_selected.set(False)
        parts["refresh"]()
        self.assertEqual([value.get() for value in parts["fields"].values()], [""] * len(parts["fields"]))

    def test_visualizer_page_and_programmer_share_one_stage_toolbar(self):
        """Figma 86:2084: its own heading and one toolbar row; the Programmer gets its own back."""
        app = self.app
        panels, parts = app.visualizer_panels, app.stage_toolbar_parts
        self.show("1536x1024")
        for _ in range(2):
            app.select_workspace("Enterprise programmer", "Visualizer")
            self.root.update()
            self.assertTrue(panels.header.winfo_manager() and panels.saved.winfo_manager())
            self.assertFalse(app.programmer_heading.winfo_manager())
            self.assertEqual([parts[p].winfo_manager() for p in ("zoom_out", "zoom_in", "design")],
                             [""] * 3)
            app.select_workspace("Enterprise programmer", "Programmer")
            self.root.update()
            self.assertFalse(panels.header.winfo_manager() or panels.saved.winfo_manager())
            self.assertTrue(app.programmer_heading.winfo_manager())
            self.assertTrue(all(parts[p].winfo_manager() for p in ("design", "grid", "fit")))
            self.assertTrue(all(button.winfo_manager() for button in panels.view_zoom))
            # "3D room" beside them pushed "+" out of the row: a key in the row is also on the screen, or it is in the menu.
            row = [w for w in parts["toolbar"].winfo_children() if w.winfo_manager() == "pack"]
            self.assertTrue(row and all(w.winfo_ismapped() and w.winfo_width() >= w.winfo_reqwidth() - 6 for w in row if isinstance(w, ttk.Button)),
                            [(str(w.cget("text")), w.winfo_width(), w.winfo_reqwidth()) for w in row])
            self.assertTrue(parts["room"].winfo_manager() or panels.more.winfo_manager())

    def test_a_narrow_stage_pane_keeps_every_key_in_a_menu(self):
        """200 % text on 1280 x 720: zoom, grid and stage design used to be missing from the Programmer."""
        app = self.app
        panels, parts = app.visualizer_panels, app.stage_toolbar_parts
        app.select_workspace("Enterprise programmer", "Programmer")
        opened = []
        with unittest.mock.patch("tkinter.Menu.tk_popup", lambda menu, *_: opened.append(menu)):
            for tiny in (2, 1):
                panels.tiny = tiny
                panels.arrange_toolbar(False)
                self.assertTrue(panels.more.winfo_manager())
                panels.more.open_menu()
                menu = opened[-1]
                labels = {menu.entrycget(i, "label"): i for i in range(menu.index("end") + 1) if menu.type(i) == "command"}
                self.assertLessEqual({"Fit stage", "Zoom in", "Zoom out", "Stage design…", "3D room…"}, set(labels))
                grid, zoom = app.stage_grid.get(), app.stage_zoom
                menu.invoke(labels["Hide grid" if grid else "Show grid"])
                menu.invoke(labels["Zoom in"])
                self.assertEqual(app.stage_grid.get(), not grid)
                self.assertGreater(app.stage_zoom, zoom)
                menu.invoke(labels["Fit stage"])
                app.stage_grid.set(grid)
        panels.tiny = 0
        panels.arrange_toolbar(False)
        self.assertFalse(panels.more.winfo_manager())
        self.assertTrue(all(parts[p].winfo_manager() for p in ("design", "grid", "fit")))

    def test_an_active_key_is_as_large_as_its_neighbours(self):
        sizes = set()
        for style in ("Compact.TButton", "Active.Compact.TButton"):
            button = ttk.Button(self.root, text="Moving", style=style)
            sizes.add((button.winfo_reqwidth(), button.winfo_reqheight()))
            button.destroy()
        self.assertEqual(len(sizes), 1)

    def test_resizing_the_fixtures_page_never_freezes_the_window(self):
        """1536 -> 1152 -> 800 px wide: wrapping and the inventory's row count fed each other for
        ever (found by verify_reference_dashboard)."""
        import time
        app = self.app
        app.select_workspace("Fixtures")
        self.show("1536x1024")
        for size in ("1152x768", "800x600", "1024x768", "800x600", "1440x900"):
            with self.subTest(size=size):
                self.root.geometry(size + "+0+0")
                began = time.monotonic()
                end = began + 1.5
                while time.monotonic() < end:
                    self.root.update()
                self.assertLess(time.monotonic() - began, 6)

    def test_setup_dmx_monitor_step_has_its_own_page(self):
        """Figma 87:1904: the DMX monitor step, never sending anything."""
        app = self.app
        app.select_setup_step("DMX monitor")
        self.show("1536x1024")
        step = app.setup_dmx_monitor
        step.refresh(force=True)
        tabs = next(w for w in self.root.winfo_children() if isinstance(w, ttk.Notebook))
        self.assertEqual(tabs.tab(tabs.select(), "text"), "Setup DMX monitor")
        self.assertEqual(step.kpis["Output"][0].cget("text"), "OFF")
        self.assertEqual(step.kpis["Output"][1].cget("text"), "Preview only")
        self.assertFalse(app.physical_session_active())
        step.toggle_pause()
        self.assertTrue(step.monitor.paused.get())
        self.assertEqual(step.pause_button.cget("text"), "Resume")
        step.toggle_pause()
        step.next_button.invoke()
        self.assertEqual(app.current_mode(), "Setup")

    def test_setup_fixture_patch_checks_and_moves_one_fixture(self):
        """Figma 87:1807: overlap check, then the move asks first and leaves blackout on."""
        from unittest import mock
        from setup_steps import address_problems
        app = self.app
        app.select_setup_step("Fixture patch")
        self.show("1536x1024")
        from patch_engine import Fixture
        for index in range(2):
            name = f"Setup Par {index + 1}"
            if name not in app.patch.fixtures:
                app.patch.add(Fixture(name, 1, 400 + index * 5, 5, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4,
                                                                     "White": 5}, "Front"))
        step = app.setup_fixture_patch
        step.refresh()
        names = step.names()
        first, second = app.patch.fixtures["Setup Par 1"], app.patch.fixtures["Setup Par 2"]
        self.assertTrue(address_problems(app.patch, first.name, second.universe, second.address))
        self.assertIn("run past 512", " ".join(address_problems(app.patch, first.name, 1, 512)))
        step.fixture.set(first.name)
        step.universe.set(9)
        step.start.set(100)
        self.assertEqual(step.check(), [])
        app.set_black(False)
        with mock.patch("tkinter.messagebox.askyesno", return_value=False):
            step.apply()
        self.assertEqual(app.patch.fixtures[first.name].universe, first.universe)   # declined: unchanged
        with mock.patch("tkinter.messagebox.askyesno", return_value=True):
            step.apply()
        moved = app.patch.fixtures[first.name]
        self.assertEqual((moved.universe, moved.address), (9, 100))
        self.assertTrue(app.patch.blackout)
        self.assertFalse(app.physical_session_active())
        step.fixture.set(first.name)
        step.universe.set(first.universe)
        step.start.set(first.address)
        with mock.patch("tkinter.messagebox.askyesno", return_value=True):
            step.apply()                                      # back where it was
        step.index = 0
        step.turn(1)
        self.assertEqual(step.current(), step.names()[1 % len(step.names())])
        for name in ("Setup Par 1", "Setup Par 2"):
            app.patch.fixtures.pop(name, None)
            app.patch.levels.pop(name, None)

    def test_stage_design_edits_the_existing_stage_model(self):
        """Figma 88:1186: placement, stage size and targets go into positions, mounts, stage_dims and
        stage_targets (the saved show model); levels are never touched."""
        from unittest import mock
        from patch_engine import Fixture
        app = self.app
        name = "Stage Par 1"
        if name not in app.patch.fixtures:
            app.patch.add(Fixture(name, 1, 480, 5, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4, "White": 5},
                                  "Front"))
        app.positions[name] = (0.5, 0.5)
        before_levels = {n: dict(v) for n, v in app.patch.levels.items()}
        saved = (dict(app.positions), dict(app.mounts), app.stage_dims, dict(app.stage_targets))
        try:
            app.select_workspace("Stage Design", "Visualizer")
            self.show("1536x1024")
            design = app.stage_design
            design.select(name)
            design.place["X"].set("3")
            design.place["Y"].set("2")
            design.place["Height"].set("4")
            design.place["Yaw"].set("90")
            design.kind.set("Truss")
            design.apply_placement()
            width, depth, _height = app.stage_dims
            self.assertAlmostEqual(app.positions[name][0], 3 / width)
            self.assertAlmostEqual(app.positions[name][1], 2 / depth)
            self.assertEqual(app.mounts[name], (4.0, 90.0, "Truss"))
            design.place["Height"].set("99")
            with mock.patch("stage_design.messagebox.showerror") as error:
                design.apply_placement()
            error.assert_called_once()
            self.assertEqual(app.mounts[name], (4.0, 90.0, "Truss"))         # refused: unchanged
            design.add_target()
            self.assertTrue(app.stage_targets)
            first = sorted(app.stage_targets)[0]
            design.remove_target(first)
            self.assertNotIn(first, app.stage_targets)
            for var, value in zip(design.dims, (14, 9, 6)):
                var.set(value)
            design.apply_dims()
            self.assertEqual(app.stage_dims, (14.0, 9.0, 6.0))
            design.set_mode("Move")
            design.draw(force=True)
            _n, x, y = next(hit for hit in design.hits if hit[0] == name)
            design.press(type("E", (), {"x": x, "y": y})())
            design.motion(type("E", (), {"x": x + 40, "y": y})())
            design.release()
            self.assertGreater(app.positions[name][0], 3 / 14)
            self.assertEqual({n: dict(v) for n, v in app.patch.levels.items()}, before_levels)
        finally:
            app.positions, app.mounts, app.stage_dims, app.stage_targets = (
                saved[0], saved[1], saved[2], saved[3])
            app.patch.fixtures.pop(name, None)
            app.patch.levels.pop(name, None)

    def test_executor_bank_fits_1280_without_scrolling(self):
        app = self.app
        app.select_workspace("Live Console", "Executors")
        self.show("1280x720")
        faders = app.live_faders
        self.assertEqual(len(faders), 10)
        page = faders[0].master.master
        right = page.winfo_rootx() + page.winfo_width()
        for fader in faders:
            card = fader.master
            self.assertTrue(card.winfo_ismapped())
            self.assertLessEqual(card.winfo_rootx() + card.winfo_width(), right + 1)
