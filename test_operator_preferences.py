import tempfile
import unittest
from pathlib import Path

from operator_preferences import DEFAULTS, load_preferences, save_preferences
from show_engine import movement_positions


class OperatorPreferencesTests(unittest.TestCase):
    def test_allowlist_and_invalid_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"preferences.json"
            save_preferences({"autosave_seconds":45,"autosave_versions":9,"stage_quality":"Off",
                              "audio_device":"Preferred interface","arm":True,"blackout":False},path)
            self.assertEqual(load_preferences(path),{"autosave_seconds":45,"autosave_versions":9,
                             "stage_quality":"Off","audio_device":"Preferred interface"})
            path.write_text('{"autosave_seconds":5,"stage_quality":"weird","arm":true}',encoding="utf-8")
            self.assertEqual(load_preferences(path),DEFAULTS)
            path.write_text("{",encoding="utf-8")
            self.assertEqual(load_preferences(path),DEFAULTS)

    def test_new_motion_patterns_keep_phase_across_pages(self):
        for pattern in ("Fan","Random movement"):
            whole=movement_positions(10,1.5,pattern,depth=60,phase_offset=37)
            page=movement_positions(3,1.5,pattern,depth=60,phase_offset=37,start=4,total=10)
            self.assertEqual(page,whole[4:7])
            self.assertTrue(all(68<=axis<=188 for position in whole for axis in position))
