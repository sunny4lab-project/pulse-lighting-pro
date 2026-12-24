"""Small windows and large text: GO, HOLD, Output and Blackout stay whole, and pages pick a layout that fits."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))

CHILD = r'''
import json, os, sys, tempfile, time
import tkinter as tk
from pathlib import Path
from unittest.mock import patch
import serial.tools.list_ports
serial.tools.list_ports.comports = lambda *a, **k: []
from macos_startup import skip_reopen_question
skip_reopen_question()
import design_system as ds, enterprise_console
from church_demo import write_church_demo
root = tk.Tk(); app = enterprise_console.EnterpriseConsole(root)
show = Path(tempfile.mkdtemp()) / "Demo.json"; write_church_demo(show)
with patch("enterprise_console.filedialog.askopenfilename", return_value=str(show)), \
     patch("enterprise_console.messagebox.askyesno", return_value=True):
    app.open_project()
app.group_selection = set(app.patch.fixtures); app.programmer_selected.set(True); app.refresh_table()
def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        root.update(); time.sleep(.01)
def whole(widget):
    x, y = widget.winfo_rootx() - root.winfo_rootx(), widget.winfo_rooty() - root.winfo_rooty()
    font = tk.font.Font(root=root, font=tk.ttk.Style(root).lookup(widget.cget("style"), "font"))
    return bool(widget.winfo_viewable() and x >= 0 and y >= 0 and x + widget.winfo_width() <= root.winfo_width()
                and y + widget.winfo_height() <= root.winfo_height()
                and widget.winfo_width() >= font.measure(str(widget.cget("text"))))
import tkinter.font, tkinter.ttk
result = {}
for size, scale in (("1280x720", 200), ("1280x720", 100), ("1920x1080", 100)):
    root.geometry(size + "+0+0"); ds.SYSTEM.set_scale(scale)
    entry = result[f"{size} {scale}"] = {}
    pump(.5)
    asked = [int(part) for part in size.split("x")]
    entry["fits"] = root.winfo_width() >= asked[0] - 24 and root.winfo_height() >= asked[1] - 90
    app.nav_buttons["Effects"].invoke(); pump(1.5)
    keys = dict(zip(("GO", "HOLD", "STOP"), app.program_keys), output=app.output_button, blackout=app.blackout_button)
    entry["program"] = {name: whole(button) for name, button in keys.items()}
    entry["effects"] = app.effects_workspace.layout
    app.nav_buttons["Fixtures"].invoke(); pump(1.5)
    app.select_mode("Live"); pump(1.5)
    deck = app.performance_deck
    entry["live"] = {"GO": whole(deck.go_button), "HOLD": whole(deck.hold_button)}
    entry["keys_first"] = deck.keys_first
    entry["version"] = app.version_label.cget("text")
print("RESULT" + json.dumps(result)); sys.stdout.flush(); os._exit(0)
'''


class SmallLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as config:
            done = subprocess.run([sys.executable, "-c", CHILD], cwd=HERE, capture_output=True, text=True, timeout=120,
                                  env={**os.environ, "XDG_CONFIG_HOME": config, "LOCALAPPDATA": config})
        line = next((l for l in done.stdout.splitlines() if l.startswith("RESULT")), None)
        if line is None:
            if "no display" in done.stderr or "couldn't connect to display" in done.stderr:
                raise unittest.SkipTest("no display")
            raise AssertionError(done.stderr[-3000:])
        cls.result = json.loads(line[6:])

    def setUp(self):
        from run_tests import SMALL_SCREEN
        small = [where for where, entry in self.result.items() if not entry["fits"]]
        if small:
            self.skipTest(f"{SMALL_SCREEN} {', '.join(small)}")

    def test_playback_and_safety_keys_are_whole_at_every_size(self):
        for where, entry in self.result.items():
            for name, ok in {**entry["program"], **entry["live"]}.items():
                self.assertTrue(ok, f"{name} is cut or hidden at {where} %")

    def test_settings_shows_the_version(self):
        from build_info import build_info
        self.assertIn(build_info()["revision"][:7], self.result["1920x1080 100"]["version"])

    def test_effects_layout_follows_the_window(self):
        layouts = [self.result[key]["effects"] for key in ("1920x1080 100", "1280x720 100", "1280x720 200")]
        self.assertEqual(layouts, ["wide", "narrow", "stacked"])

    def test_live_puts_the_keys_first_only_when_there_is_no_height(self):
        self.assertTrue(self.result["1280x720 200"]["keys_first"])
        self.assertFalse(self.result["1920x1080 100"]["keys_first"])


if __name__ == "__main__":
    unittest.main()
