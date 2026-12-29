"""The Figma typefaces (Inter, IBM Plex) ship with their licences and are registered for this process only."""
import hashlib
import os
import sys
import unittest

import font_assets

DIGESTS = {  # rsms/inter v4.1 release, extras/ttf
    "Inter-Regular.ttf": "40d692fce188e4471e2b3cba937be967878f631ad3ebbbdcd587687c7ebe0c82",
    "Inter-Medium.ttf": "97ad806f526e41546d46365bb3a393145f75b7b1568913db74549ad8b8dba872",
    "Inter-SemiBold.ttf": "78a843fade9d4612a5567302fb595b56976eb5fcebf4fea5a5912d638bafcde3",
    "Inter-Bold.ttf": "288316099b1e0a47a4716d159098005eef7c0066921f34e3200393dbdb01947f",
}

PLEX = {  # IBM/plex releases @ibm/plex-sans@1.3.6 and @ibm/plex-mono@2.5.0, fonts/complete/ttf
    "IBMPlexMono-Medium.ttf": "98fbd727aae340b236955879dabed4d991aac9e8e90b3b2a67ce4a59221cc97c",
    "IBMPlexMono-Regular.ttf": "7c6fbddca4b700be918f5f6183d9bd4464fa427fe435f0b480d77fe2bb8c5a43",
    "IBMPlexSans-Bold.ttf": "22f59d358e8b9b9fb38ac6ee26a7ea7263ffa1c89a9056c101acff5add91f5d6",
    "IBMPlexSans-Medium.ttf": "a494d5a69fa094f7071a9ffbc98e86c85337d1a29f3fc1ff7c2e1c46161ddf27",
    "IBMPlexSans-Regular.ttf": "b47ebd72b5ce53b60f909033ff84d6fc12358cc147e2981f8c321ad3f36246b6",
    "IBMPlexSans-SemiBold.ttf": "c51119b25f4a296da2b66edf3201b9aa1735091ed7efc1fca0313346f3851a4d",
}


class FontAssetTests(unittest.TestCase):
    def test_files_and_licence_are_bundled_unchanged(self):
        folder = font_assets.font_folder()
        plex = font_assets.font_folder("IBMPlex")
        self.assertEqual({*DIGESTS, *PLEX}, set(font_assets.FILES))
        for where, digests in ((folder, DIGESTS), (plex, PLEX)):
            for name, digest in digests.items():
                with open(os.path.join(where, name), "rb") as source:
                    self.assertEqual(hashlib.sha256(source.read()).hexdigest(), digest, name)
        with open(os.path.join(plex, "LICENSE.txt"), encoding="utf-8") as licence:
            text = licence.read()
        self.assertIn("SIL OPEN FONT LICENSE Version 1.1", text)
        self.assertIn("IBM Corp.", text)
        with open(os.path.join(folder, "LICENSE.txt"), encoding="utf-8") as licence:
            text = licence.read()
        self.assertIn("SIL OPEN FONT LICENSE Version 1.1", text)
        self.assertIn("The Inter Project Authors", text)

    def test_registered_and_used_by_the_type_scale(self):
        import tkinter as tk
        import tkinter.font as tkfont
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"No display: {exc}")
        self.addCleanup(root.destroy)
        root.withdraw()
        self.assertEqual(font_assets.register_fonts(), len(font_assets.FILES))
        import design_system as ds
        # macOS may not list the font yet right after registering it: the console must use it anyway.
        listed = tkfont.families
        if sys.platform == "darwin":
            tkfont.families = lambda *args, **kwargs: tuple(
                name for name in listed(*args, **kwargs) if name != "Inter")
            self.addCleanup(setattr, tkfont, "families", listed)
        else:
            self.assertIn("Inter", listed(root))
        ds.install(root)
        self.assertEqual(root.tk.call("font", "actual", "Pulse.body", "-family"), "Inter")
        self.assertIn(root.tk.call("font", "actual", "Pulse.button", "-family"), ("Inter", "Inter SemiBold"))
        # Nocturne has typefaces of its own, for figures too; every other look keeps Inter.
        actual = lambda role: str(root.tk.call("font", "actual", f"Pulse.{role}", "-family"))
        self.addCleanup(ds.SYSTEM.set_theme, ds.DEFAULT_THEME)
        for theme in (*ds.THEMES, "Midnight"):
            ds.SYSTEM.set_theme(theme)
            for role in ds.TYPE:
                wanted = "Inter" if theme != "Nocturne" else "IBM Plex Mono" if role.startswith("figure.") else "IBM Plex Sans"
                self.assertTrue(actual(role).startswith(wanted), (theme, role, actual(role)))


if __name__ == "__main__":
    unittest.main()
