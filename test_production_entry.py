"""The redesigned interface is the shipped application, not a separate prototype."""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


class ProductionEntryTests(unittest.TestCase):
    def test_every_installer_builds_enterprise_console_with_the_fonts(self):
        for name in ("build.yml", "macos-release.yml"):
            with open(os.path.join(HERE, ".github", "workflows", name), encoding="utf-8") as source:
                text = source.read()
            commands = [line for line in text.splitlines() if "PyInstaller" in line or "args=(" in line]
            builds = [line for line in commands if "--noconfirm" in line]
            self.assertTrue(builds, name)
            for line in builds:
                self.assertIn("--add-data fonts:fonts", line, name)
            self.assertTrue(re.search(r"PyInstaller.*enterprise_console\.py", text), name)
        with open(os.path.join(HERE, "packaging", "windows.iss"), encoding="utf-8") as source:
            self.assertIn(r"dist\PulseLightingPro\*", source.read())

    def test_the_entry_point_builds_the_redesigned_shell(self):
        with open(os.path.join(HERE, "enterprise_console.py"), encoding="utf-8") as source:
            text = source.read()
        main = text[text.index('if __name__=="__main__":'):]
        self.assertIn("EnterpriseConsole(root)", main)
        self.assertIn("performance_deck", main)            # the smoke test checks the three Figma shells
        with open(os.path.join(HERE, "enterprise_theme.py"), encoding="utf-8") as source:
            theme = source.read()
        for module in ("performance_deck", "guided_setup", "integration_center"):
            self.assertIn(f"from {module} import", theme)


if __name__ == "__main__":
    unittest.main()
