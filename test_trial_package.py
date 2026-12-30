"""The Phase 7 trial package keeps away from the console that is used in services."""
import json
import os
import runpy
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent


class TrialTests(unittest.TestCase):
    def test_settings_of_its_own_and_no_discovery_by_itself(self):
        with tempfile.TemporaryDirectory() as folder, unittest.mock.patch.dict(os.environ, {"PULSE_EDITION": "x"}):
            separate = runpy.run_path(str(HERE / "packaging" / "trial_settings.py"))["separate"]
            home = Path(folder)
            for windows, key, usual in ((False, "XDG_CONFIG_HOME", ".config"), (True, "LOCALAPPDATA", "AppData/Local")):
                environment = {}
                base = separate(environment, windows, home)
                self.assertEqual(Path(environment[key]), home / usual / "PulseLightingPro-Trial10")
                self.assertFalse((home / usual / "PulseLightingPro").exists())
                self.assertEqual(json.loads((base / "PulseLightingPro" / "preferences.json").read_text()), {"auto_rdm_discovery": False})
                before = dict(environment)
                self.assertIsNone(separate(environment, windows, home))          # its helper processes start with these already
                self.assertEqual(environment, before)

    def test_every_package_has_a_name_of_its_own(self):
        mac, windows, linux = ((HERE / "packaging" / name).read_text(encoding="utf-8") for name in ("build_local_macos.sh", "windows.iss", "linux.sh"))
        self.assertIn("com.sunny4lab.pulselightingpro.trial10", mac)
        self.assertEqual(len({line for line in windows.splitlines() if line.startswith("#define ProductID")}), 3)
        self.assertIn("package=pulse-lighting-pro-trial10", linux)

    def test_the_build_tool_sees_every_module_of_ours(self):
        """It follows ``import`` but not ``__import__("name")``: Trial 10 was first built without the joystick window."""
        import ast
        ours, static, hidden = {p.stem for p in HERE.glob("*.py")}, set(), {}
        for path in HERE.glob("*.py"):
            if path.stem.startswith(("test_", "verify_", "benchmark")):
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    static |= {n.name.split(".")[0] for n in node.names}
                elif isinstance(node, ast.ImportFrom) and node.module:
                    static.add(node.module.split(".")[0])
                elif (isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) in ("__import__", "import_module")
                      and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value in ours):
                    hidden[node.args[0].value] = path.name
        self.assertEqual({name: where for name, where in hidden.items() if name not in static}, {})


if __name__ == "__main__":
    unittest.main()
