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


class BevelPixelTest(unittest.TestCase):
    @unittest.skipIf(tk is None, "tkinter is not available")
    def test_centre_is_flat_so_tiled_images_do_not_stripe(self):
        rows = depth_theme.bevel_pixels("#204060")
        border = depth_theme.BORDER
        centre = {row[12] for row in rows[border:len(rows) - border]}
        self.assertEqual(centre, {"#204060"})
        self.assertNotEqual(rows[1][12], rows[-2][12], "raised surfaces have a light top and dark bottom")
        self.assertIsNone(rows[0][0], "corners are transparent")

    @unittest.skipIf(tk is None, "tkinter is not available")
    def test_inset_reverses_the_light(self):
        raised, inset = depth_theme.bevel_pixels("#204060"), depth_theme.bevel_pixels("#204060", inset=True)
        self.assertGreater(raised[1][12], raised[-2][12])
        self.assertLess(inset[1][12], inset[-2][12])

    @unittest.skipIf(tk is None, "tkinter is not available")
    def test_card_body_matches_the_panel(self):
        rows = depth_theme.bevel_pixels("#0d1823", 32, 34, shadow_rows=3, backdrop="#0d1823", flat_body=True)
        self.assertEqual({row[16] for row in rows[3:28]}, {"#0d1823"})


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

    def test_layouts_use_depth_elements_and_images_are_made_once(self):
        first = depth_theme.apply_depth(self.root, self.style)
        second = depth_theme.apply_depth(self.root, self.style)
        self.assertIs(first, second)
        for style_name in depth_theme.BUTTONS:
            self.assertTrue(self.style.layout(style_name)[0][0].startswith("Depth"), style_name)
        self.assertEqual(self.style.layout("TLabelframe")[0][0], "DepthCard.border")
        self.assertIn("DepthEntry.field", str(self.style.layout("TEntry")))
        pixels = sum(image.width() * image.height() for states in first.values() for image in states.values())
        self.assertLess(pixels * 4, 256 * 1024, "all depth images together stay under 256 KB")
        button = ttk.Button(self.root, text="GO", style="Big.Go.TButton")
        button.pack()
        self.root.update()
        self.assertGreater(button.winfo_reqheight(), 10)


if __name__ == "__main__":
    unittest.main()
