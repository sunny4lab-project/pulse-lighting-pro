import json
import os
import tempfile
import unittest

from cue_playback import deserialise, validate_timing
from patch_engine import Fixture, Patch
from show_project import load_cue_extras, load_show, save_show


class TimingTests(unittest.TestCase):
    def test_validation(self):
        self.assertEqual(validate_timing({"fade_in": 2, "fade_out": None, "delay": 0, "follow": None}),
                         {"fade_in": 2.0, "fade_out": None, "delay": 0.0, "follow": None})
        self.assertEqual(validate_timing({})["delay"], 0.0)
        for bad in ({"fade_in": -1}, {"delay": None}, {"follow": "soon"}, {"fade_in": float("nan")},
                    {"fade_out": 601}, {"wait": 1}, []):
            with self.assertRaises(ValueError):
                validate_timing(bad)


class ShowFileTests(unittest.TestCase):
    def test_cue_effects_and_timing_round_trip_and_old_shows(self):
        patch = Patch()
        patch.add(Fixture("Head", 1, 1, 4, {"Pan": 1, "Tilt": 2, "Dimmer": 3, "Red": 4}))
        cues = {(1, 0): {"Head": {"Pan": 128, "Tilt": 128, "Dimmer": 255, "Red": 0}},
                (1, 1): {"Head": {"Pan": 0, "Tilt": 0, "Dimmer": 0, "Red": 255}}}
        layer = {"id": 3, "shape": "Circle", "targets": ["Head"], "rate": .4}
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "show.json")
            save_show(path, patch, cues, cue_effects={(1, 0): [layer], (9, 9): [layer]},
                      cue_timing={(1, 1): {"fade_in": 3, "fade_out": .5, "delay": 1, "follow": 2}})
            effects, timing = load_cue_extras(path, load_show(path)[1])
            self.assertEqual(list(effects), [(1, 0)])                   # cues that do not exist are dropped
            self.assertEqual((effects[(1, 0)][0]["shape"], effects[(1, 0)][0]["rate"]), ("Circle", .4))
            self.assertEqual(timing[(1, 1)], {"fade_in": 3.0, "fade_out": .5, "delay": 1.0, "follow": 2.0})
            with open(path, encoding="utf-8") as source:
                data = json.load(source)
            for key in ("cue_effects", "cue_timing"):
                data.pop(key)
            with open(path, "w", encoding="utf-8") as out:
                json.dump(data, out)
            self.assertEqual(load_cue_extras(path, cues), ({}, {}))      # a show saved before them
            with self.assertRaises(ValueError):
                deserialise({"1:0": [{"id": 1, "shape": "Teleport"}]}, {}, cues)
            with self.assertRaises(ValueError):
                deserialise({}, {"1:0": {"fade_in": -2}}, cues)


if __name__ == "__main__":
    unittest.main()
