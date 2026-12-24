"""Trusses and moving heads from the show's own geometry, the standard cameras, and the Shows page's file facts."""
import os
import tempfile
import time
import unittest
from pathlib import Path

import show_status
import stage_glyphs
import stage_views

DIMS = (12.0, 8.0, 5.0)


class RigTests(unittest.TestCase):
    def test_hung_rows_form_trusses_and_floor_fixtures_do_not(self):
        front = [(x / 8, .2, (4.3, 0, "Truss")) for x in range(1, 8)]
        side = [(.1, y / 8, (4.0, 90, "Truss")) for y in range(2, 6)]
        floor = [(x / 8, .8, (0, 0, "Floor")) for x in range(1, 8)]
        bars = stage_glyphs.trusses(front + side + floor + [(.5, .5, None)], DIMS)
        self.assertEqual(len(bars), 2)
        (x0, y0, z0), (x1, y1, z1) = bars[0]
        self.assertEqual((y0, z0), (y1, z1))
        self.assertTrue(0 <= x0 < 1.5 and 10.5 < x1 <= 12)
        self.assertEqual(bars[1][0][0], bars[1][1][0])

    def test_one_hung_fixture_needs_no_truss(self):
        self.assertEqual(stage_glyphs.trusses([(.5, .5, (4, 0, "Truss"))], DIMS), [])

    def test_lattice_starts_and_ends_with_the_truss(self):
        top, bottom, web = stage_glyphs.lattice((0, 1, 4), (6, 1, 4))
        self.assertGreater(top[0][2], bottom[0][2])
        self.assertEqual((web[0][0], web[-1][0]), (0, 6))

    def test_standard_views_are_valid_views_with_distinct_names(self):
        views = [stage_views.validate_view(dict(view)) for view in stage_views.STANDARD_VIEWS]
        self.assertEqual(len({view["name"] for view in views}), len(views))


class LightColourTests(unittest.TestCase):
    def test_a_beam_keeps_its_colour_in_every_theme(self):
        import tkinter as tk
        import design_system as ds
        from virtual_beams import beam_color
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"no display: {exc}")
        root.withdraw()
        try:
            system = ds.install(root, "Midnight", 100)
            canvas = tk.Canvas(root)
            cyan = beam_color((0, 1, 1), 1)
            for theme in ds.THEMES:
                system.set_theme(theme)
                beam = canvas.create_oval(0, 0, 5, 5, fill=cyan)
                self.assertEqual(canvas.itemcget(beam, "fill"), "#00ffff", theme)
            system.set_theme("Midnight")
        finally:
            root.destroy()

    def test_the_blackout_key_is_red_in_every_theme(self):
        import design_system as ds
        import depth_theme
        for name, theme in ds.THEMES.items():
            red, green, blue = depth_theme._rgb(depth_theme.resolve(theme, "blackout_ready"))[:3]
            self.assertGreater(red, 2 * green, name)
            self.assertGreater(red, 1.9 * blue, name)


class ShowStatusTests(unittest.TestCase):
    def test_facts_of_a_saved_show(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Easter.json"
            self.assertEqual(show_status.facts(None)["file"], None)
            path.write_text("{}")
            Path(str(path) + ".bak").write_text("{}")
            recovery = Path(str(path) + ".recovery")
            recovery.mkdir()
            for stamp in (1, 2, 3):
                (recovery / f"snapshot-{stamp:020d}.json").write_text("{}")
            before = sorted(os.listdir(folder))
            found = show_status.facts(path)
            self.assertEqual((found["file"], found["versions"]), ("Easter.json", 3))
            for part in ("saved", "backup", "newest"):
                self.assertTrue(found[part].startswith("today at "), part)
            self.assertEqual(sorted(os.listdir(folder)), before, "looking never writes beside a show")

    def test_dates_read_like_a_person_says_them(self):
        now = time.mktime((2026, 12, 24, 12, 0, 0, 0, 0, -1))
        self.assertEqual(show_status.when(now - 3600, now), "today at 11:00")
        self.assertEqual(show_status.when(now - 86400, now), "yesterday at 12:00")
        self.assertEqual(show_status.when(now - 5 * 86400, now), "19 Dec at 12:00")

    def test_home_is_short_and_a_long_folder_keeps_its_end(self):
        self.assertEqual(show_status.short_folder(Path.home() / "Downloads" / "a.json"), "~/Downloads".replace("/", os.sep))
        long = Path.home() / ("x" * 40) / ("y" * 40) / "Christmas" / "a.json"
        text = show_status.short_folder(long)
        self.assertLessEqual(len(text), 56)
        self.assertTrue(text.endswith("Christmas"))


if __name__ == "__main__":
    unittest.main()
