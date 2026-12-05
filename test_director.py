import unittest

from audio_analysis import AudioAnalysis
from automation import Director, preview_overlay


class DirectorTests(unittest.TestCase):
    def test_tempo_from_repeatable_onsets(self):
        analysis = AudioAnalysis()
        for index in range(6):
            moment = index * .5
            output = analysis.feed([.9] * 10, moment)
            analysis.feed([0] * 10, moment + .1)
        self.assertAlmostEqual(output["tempo_estimate"], 120)
        self.assertEqual(output["last_onset"], 2.5)

    def test_smooth_scene_and_manual_override(self):
        director = Director()
        director.mode = "Auto"
        first = director.suggest(.4, 1)
        director.select("Praise")
        transition = director.suggest(.4, 1.1, tempo=120, onset=1)
        self.assertGreater(transition["Red"], 230)
        self.assertLess(transition["Red"], first["Red"])
        self.assertEqual(len(director.decisions), 2)
        director.mode = "Manual"
        self.assertIsNone(director.suggest(0, 1.2))
        self.assertEqual(director.decisions[-1][1], "Manual")

    def test_overlay_uses_copy_and_master_scale(self):
        patch_values = {"Red": 10, "Pan": 0, "PanFine": 1}
        look = {"Red": 200, "Pan": 80, "Dimmer": 120}
        values, dimmer = preview_overlay(patch_values, 0, look, "Auto", scale=.25)
        self.assertEqual(values, {"Red": 200, "Pan": 80, "PanFine": 80})
        self.assertEqual(dimmer, 30)
        self.assertEqual(patch_values["Pan"], 0)
