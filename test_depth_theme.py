import unittest

import stage3d

try:
    import tkinter as tk
    from tkinter import ttk
    import depth_theme
except ImportError:
    tk = None


class FakeCanvas:
    def __init__(self):
        self.created, self.moved, self.configured, self.deleted = 0, 0, [], []

    def create_polygon(self, *coords, **options):
        self.created += 1
        return self.created

    create_oval = create_polygon

    def coords(self, item, *coords):
        self.moved += 1

    def itemconfigure(self, item, **options):
        self.configured.append((item, options))

    def delete(self, item):
        self.deleted.append(item)


class BeamPoolTest(unittest.TestCase):
    def test_items_are_reused_and_hidden_not_recreated(self):
        canvas = FakeCanvas()
        pool = stage3d.BeamPool(canvas)
        for _ in range(3):
            pool.begin()
            pool.polygon((0, 0), (0, 0, 1, 1, 2, 2), "#ffffff")
            pool.oval((0, "pool"), (0, 0, 4, 4), "#ffffff")
            pool.end()
        self.assertEqual(canvas.created, 2, "frames after the first must reuse items")
        self.assertEqual(canvas.configured, [], "unchanged colour must not reconfigure")
        pool.begin()
        pool.polygon((0, 0), (0, 0, 1, 1, 2, 2), "#ff0000")
        pool.end()
        self.assertIn((2, {"state": "hidden"}), canvas.configured, "undrawn beams are hidden")
        self.assertIn((1, {"fill": "#ff0000", "state": "normal"}), canvas.configured)
        pool.begin()
        pool.oval((0, "pool"), (0, 0, 4, 4), "#ffffff")
        pool.end()
        self.assertIn((2, {"fill": "#ffffff", "state": "normal"}), canvas.configured, "hidden beams come back")
        self.assertEqual(canvas.created, 2)


class SurfacePixelTest(unittest.TestCase):
    @unittest.skipIf(tk is None, "tkinter is not available")
    def test_a_surface_is_flat_with_an_outline_and_round_corners(self):
        rows = depth_theme.rounded_pixels("#102030", "#405060", "#000000", radius=6)
        border = depth_theme.BORDER
        middle = {colour for row in rows[border:-border] for colour in row[border:-border]}
        self.assertEqual(middle, {"#102030"}, "a flat centre: ttk tiles it")
        self.assertEqual(rows[0][12], "#405060")
        self.assertEqual(rows[-1][12], "#405060")
        self.assertIsNone(rows[0][0], "outside the corner is clear")
        self.assertEqual(rows, [row[::-1] for row in rows], "the same on both sides")

    @unittest.skipIf(tk is None, "tkinter is not available")
    def test_corners_that_cover_a_frame_show_the_page_behind_it(self):
        rows = depth_theme.rounded_pixels("#102030", "#405060", "#00ff00", radius=6, clear=False)
        self.assertEqual(rows[0][0], "#00ff00")

    @unittest.skipIf(tk is None, "tkinter is not available")
    def test_roles_follow_the_theme(self):
        import design_system as ds
        light, dark = ds.THEMES["Studio Light"], ds.THEMES["Midnight"]
        self.assertEqual(depth_theme.resolve(light, "panel"), light.panel)
        self.assertEqual(depth_theme.resolve(dark, ("panel", "text", 0)), dark.panel)


@unittest.skipIf(tk is None, "tkinter is not available")
class DepthStyleTest(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"no display: {exc}")
        self.root.withdraw()
        self.style = ttk.Style(self.root)
        self.style.theme_use("clam")

    def tearDown(self):
        self.root.destroy()

    def test_layouts_use_the_surfaces_and_images_are_made_once(self):
        first = depth_theme.apply_depth(self.root, self.style)
        second = depth_theme.apply_depth(self.root, self.style)
        self.assertIs(first, second)
        for style_name in depth_theme.BUTTONS:
            self.assertTrue(self.style.layout(style_name)[0][0].startswith("Surface"), style_name)
        self.assertEqual(self.style.layout("TLabelframe")[0][0], "SurfaceCard.border")
        self.assertIn("SurfaceEntry.field", str(self.style.layout("TEntry")))
        pixels = sum(image.width() * image.height() for states in first.values() for image in states.values())
        self.assertLess(pixels * 4, 2 * 1024 * 1024, "all surfaces together stay under 2 MB")
        # ttk repeats a picture's middle: small ones made macOS take over a second to draw a page (Effects).
        middle = 2 * depth_theme.BORDER
        for name in ("SurfaceCard.border", "SurfaceWell.border"):
            image = first[name]["normal"]
            pieces = (650 / (image.width() - middle)) * (370 / (image.height() - middle))
            self.assertLess(pieces, 20, f"{name}: pieces to fill a graph")
        button = ttk.Button(self.root, text="GO", style="Big.Go.TButton")
        button.pack()
        self.root.update()
        self.assertGreater(button.winfo_reqheight(), 10)


if __name__ == "__main__":
    unittest.main()
