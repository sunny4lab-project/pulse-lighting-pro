"""Design system: type scale, interface scaling, theme mapping and live re-theming (Tk, no output)."""
import tkinter as tk
import tkinter.font as tkfont
import unittest
from tkinter import ttk

import design_system as ds
from operator_preferences import validate_preferences


class DesignSystemTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk is not available: {exc}")
        self.root.withdraw()
        self.system = ds.install(self.root, "Midnight", 100)
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.system.set_theme("Midnight")
        self.system.set_scale(100)
        self.root.destroy()
        del self.root, self.system            # keep no destroyed interpreter alive (macOS Tk)

    def size(self, font):
        return abs(tkfont.Font(root=self.root, font=font).actual("size"))

    def test_type_scale_and_minimum_sizes(self):
        factor = self.system.px_factor()
        body = tk.Label(self.root, text="x", font=("Segoe UI", 9))
        tiny = tk.Label(self.root, text="x", font=("Segoe UI", 7))
        heading = tk.Label(self.root, text="x", font=("Segoe UI", 18, "bold"))
        self.assertEqual(body.cget("font"), "Pulse.secondary")
        self.assertEqual(tiny.cget("font"), "Pulse.secondary")
        self.assertEqual(heading.cget("font"), "Pulse.metric")
        self.assertEqual(tkfont.nametofont("Pulse.body", root=self.root).cget("size"), -round(14 * factor))
        for size in range(6, 30):
            label = tk.Label(self.root, text="x", font=("Segoe UI", size))
            px = -tkfont.nametofont(label.cget("font"), root=self.root).cget("size")
            self.assertGreaterEqual(px, round(13 * factor), size)       # smallest text of the pages; body and keys are 14 px
        self.assertEqual(tkfont.nametofont("TkDefaultFont", root=self.root).cget("size"), -round(14 * factor))

    def test_scaling_resizes_in_place(self):
        label = tk.Label(self.root, text="x", font=("Segoe UI", 9, "bold"))
        style = ttk.Style(self.root)
        style.configure("Probe.TButton", padding=(6, 3))
        before = style.lookup("Probe.TButton", "padding")
        self.system.set_scale(200)
        font = tkfont.nametofont(label.cget("font"), root=self.root)
        self.assertEqual(font.cget("size"), -round(13 * 2 * self.system.px_factor()))
        after = style.lookup("Probe.TButton", "padding")
        self.assertNotEqual(str(before), str(after))
        self.assertEqual(ds.normalise_scale(90), 100)
        self.assertEqual(ds.normalise_scale(160), 150)
        self.assertEqual(ds.normalise_scale(250), 200)

    def test_theme_maps_roles_and_restores(self):
        frame = tk.Frame(self.root, background="#0d1823")
        label = tk.Label(frame, background="#0d1823", foreground="#edf6fd", text="x")
        canvas = tk.Canvas(frame, background="#0a1119")
        chrome = canvas.create_rectangle(0, 0, 5, 5, fill="#245756", outline="#55ebf0")
        beam = canvas.create_oval(0, 0, 5, 5, fill="#76a9fa")
        tree = ttk.Treeview(frame)
        tree.tag_configure("Fault", foreground="#ff8a9a")
        style = ttk.Style(self.root)
        style.configure("Probe.TLabel", background="#0d1823", foreground="#a1b4c6")
        took = self.system.set_theme("Studio Light")
        theme = ds.THEMES["Studio Light"]
        self.assertLess(took, 1000)
        self.assertEqual(frame.cget("background"), theme.panel)
        self.assertEqual(label.cget("foreground"), ds.Palette(theme)("#edf6fd"))
        self.assertEqual(canvas.itemcget(chrome, "fill"), theme.accent_soft)
        self.assertEqual(canvas.itemcget(chrome, "outline"), theme.accent)
        self.assertEqual(canvas.itemcget(beam, "fill"), "#76a9fa")              # data colours unchanged
        self.assertEqual(str(tree.tag_configure("Fault", "foreground")), theme.bad)
        self.assertEqual(style.lookup("Probe.TLabel", "foreground"), theme.muted)
        # New widgets created under a theme get the theme's colours.
        late = tk.Label(self.root, background="#0d1823")
        self.assertEqual(late.cget("background"), theme.panel)
        self.system.set_theme("Graphite")
        self.assertEqual(frame.cget("background"), ds.THEMES["Graphite"].panel)
        self.system.set_theme("Midnight")
        midnight = ds.THEMES["Midnight"]                      # a mapping of the pages' colours like the others
        self.assertEqual(frame.cget("background"), midnight.panel)
        self.assertEqual(canvas.itemcget(chrome, "fill"), midnight.accent_soft)
        self.assertEqual(style.lookup("Probe.TLabel", "foreground"), ds.THEMES["Midnight"].muted)

    def test_every_theme_keeps_text_readable(self):
        def luminance(value):
            channels = [int(value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            channels = [c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4 for c in channels]
            return .2126 * channels[0] + .7152 * channels[1] + .0722 * channels[2]

        def contrast(a, b):
            la, lb = sorted((luminance(a), luminance(b)), reverse=True)
            return (la + .05) / (lb + .05)
        for name, theme in ds.THEMES.items():
            for fg, bg in (("text", "bg"), ("text", "panel"), ("muted", "panel"), ("accent_text", "accent"),
                           ("accent_soft_text", "accent_soft"), ("accent_text", "primary"), ("chosen_text", "chosen"),
                           ("accent", "nav"), ("good", "panel"), ("warn", "panel"), ("bad", "panel")):
                self.assertGreaterEqual(contrast(getattr(theme, fg), getattr(theme, bg)), 4.5, (name, fg, bg))
            self.assertGreaterEqual(contrast("#ffffff", theme.blackout), 4.5, name)

    def test_nocturne_has_the_colours_that_were_approved(self):
        """Figma Q3WOZ4nP40mqq7OaWre3Ae, 35:216. The other looks draw their keys in the accent, as before."""
        import depth_theme
        nocturne = ds.THEMES["Nocturne"]
        for role, colour in {"bg": "#151417", "panel": "#211f25", "raised": "#29262e", "border": "#35323b", "muted": "#a8a3af", "text": "#f2eee9", "primary": "#f2eee9",
                             "chosen": "#c7b8fa", "chosen_text": "#131117", "nav": "#29262e", "good": "#a2d6bc", "warn": "#ffc18a", "blackout": "#b83240"}.items():
            self.assertEqual(getattr(nocturne, role), colour, role)
        self.assertEqual(depth_theme.resolve(nocturne, "blackout_ready"), "#b83240")
        for name, theme in ds.THEMES.items():
            if name != "Nocturne":
                self.assertEqual((theme.primary, theme.chosen, theme.chosen_text, theme.nav), (theme.accent, theme.accent_soft, theme.accent_soft_text, theme.accent_soft), name)
                self.assertEqual(depth_theme.resolve(theme, "chosen_line"), theme.line(), name)

    def test_preferences_keep_theme_and_scale(self):
        values = validate_preferences({"theme": "Performance", "ui_scale": 175, "sidebar_collapsed": True})
        self.assertEqual((values["theme"], values["ui_scale"], values["sidebar_collapsed"]), ("Performance", 175, True))
        for name in ds.THEMES:
            self.assertEqual(validate_preferences({"theme": name})["theme"], name)
        self.assertNotIn("theme", validate_preferences({"theme": ["Midnight"]}))
        self.assertEqual(validate_preferences({"ui_scale": 90})["ui_scale"], 100)      # older 80–150 % settings
        self.assertNotIn("theme", validate_preferences({"theme": "Neon"}))


if __name__ == "__main__":
    unittest.main()
