from pathlib import Path
import tempfile
import unittest

from enterprise_pool import EnterprisePatch
from patch_engine import Fixture
from programmer import ProgrammerHistory, apply_attributes, capture_palette, crossfade
from show_engine import movement_positions
from show_project import load_show, save_show


class ProgrammerTests(unittest.TestCase):
    def setUp(self):
        self.patch = EnterprisePatch()
        self.patch.add(Fixture("Head", 1, 1, 4, {"Dimmer": 1, "Red": 2, "Pan": 3, "PanFine": 4}))
        self.patch.levels["Head"].update(Red=200, Pan=90, PanFine=50)

    def test_palette_filters_attributes_and_recall_honors_selection(self):
        palette = capture_palette("Position", self.patch, ["Head", "Removed"])
        self.assertEqual(palette, {"Head": {"Pan": 90, "PanFine": 50}})
        self.patch.levels["Head"]["Pan"] = 11
        apply_attributes(self.patch, palette, [])
        self.assertEqual(self.patch.levels["Head"]["Pan"], 11)
        apply_attributes(self.patch, palette, ["Head"])
        self.assertEqual(self.patch.levels["Head"]["Pan"], 90)
        self.assertEqual(self.patch.levels["Head"]["Red"], 200)

    def test_independent_fades_and_movement_phase(self):
        initial = {"Head": {"Dimmer": 200, "Red": 0}}
        target = {"Head": {"Dimmer": 0, "Red": 200}}
        self.assertEqual(crossfade(initial, target, 1, 2, 4), {"Head": {"Dimmer": 150, "Red": 100}})
        self.assertEqual(movement_positions(1, 0, "Circle", phase_offset=90), [(128, 160)])
        self.assertEqual(crossfade({"Head": {"Pan": 0, "PanFine": 254}},
                                   {"Head": {"Pan": 1, "PanFine": 2}}, 1, 2, 4),
                         {"Head": {"Pan": 1, "PanFine": 0}})

    def test_history_and_show_backup(self):
        history = ProgrammerHistory()
        before = {"Head": {"Red": 4}}
        after = {"Head": {"Red": 8}}
        history.record(before, after)
        before["Head"]["Red"] = 10
        self.assertEqual(history.undo(after), {"Head": {"Red": 4}})
        self.assertEqual(history.redo(before), after)
        self.assertIsNone(history.redo(before))
        palettes = {"Color": {"Red look": capture_palette("Color", self.patch, ["Head"])}}
        cues = {(1, 0): {"Head": {"Dimmer": 42}}}
        with tempfile.TemporaryDirectory() as tmp:
            show = Path(tmp) / "show.json"
            save_show(show,self.patch,cues,palettes=palettes,timeline=[(1, 0, 0)])
            original = show.read_bytes()
            save_show(show,self.patch,cues,palettes=palettes,timeline=[(1, 0, 1.5)],backup=True)
            self.assertEqual(Path(str(show) + ".bak").read_bytes(), original)
            self.assertEqual(load_show(show,include_programming=True)[-2:], (palettes, [(1, 0, 1.5)]))
            with self.assertRaises(ValueError):
                save_show(show,self.patch,cues,timeline=[(1, 9, 0)],backup=True)
            self.assertEqual(load_show(show,include_programming=True)[-1], [(1, 0, 1.5)])
