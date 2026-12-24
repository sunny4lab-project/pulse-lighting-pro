"""The Figma typeface (Inter) ships with its licence and is registered for this process only."""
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


class FontAssetTests(unittest.TestCase):
    def test_files_and_licence_are_bundled_unchanged(self):
        folder = font_assets.font_folder()
        for name, digest in DIGESTS.items():
            with open(os.path.join(folder, name), "rb") as source:
                self.assertEqual(hashlib.sha256(source.read()).hexdigest(), digest, name)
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


if __name__ == "__main__":
    unittest.main()
