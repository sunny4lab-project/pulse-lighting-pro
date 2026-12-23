"""Keys that stand for a light's colour show that colour in every theme."""
import tkinter as tk
import unittest

import design_system as ds


class LightSwatchTests(unittest.TestCase):
    def test_colour_is_the_lights_in_every_theme(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"No display: {exc}")
        self.addCleanup(root.destroy)
        root.withdraw()
        from widget_updates import LightSwatch
        start = ds.SYSTEM.theme.name
        ds.SYSTEM.install(root)
        self.addCleanup(lambda: ds.SYSTEM.set_theme(start))
        sent = []
        swatch = LightSwatch(root, "#55ebf0", lambda: sent.append("cyan"))     # also the Midnight accent
        plain = tk.Label(root, background="#55ebf0")
        for name in ds.THEMES:
            ds.SYSTEM.set_theme(name)
            self.assertEqual(str(swatch.cget("background")), "#55ebf0", name)
        ds.SYSTEM.set_theme("Graphite")
        self.assertNotEqual(str(plain.cget("background")), "#55ebf0")          # the interface does follow
        swatch.paint("#f1f4fb")
        self.assertEqual(str(swatch.cget("background")), "#f1f4fb")
        swatch.invoke()
        swatch.configure(state="disabled")
        swatch.invoke()
        self.assertEqual(sent, ["cyan"])


if __name__ == "__main__":
    unittest.main()
