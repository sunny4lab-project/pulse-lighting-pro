import json
import tempfile
import unittest
from pathlib import Path
from enterprise_pool import EnterprisePatch
from patch_engine import Fixture
from show_storage import save_show, load_show
from show_project import save_show as save_project, load_show as load_project
from stage_layout import DEFAULT_DIMENSIONS
from virtual_beams import beam_state, optical_profile, projected_movement
import math

class ShowStorageTests(unittest.TestCase):
    def test_roundtrip(self):
        p=EnterprisePatch()
        p.add(Fixture("Head",1,1,16,{"Dimmer":1,"Pan":2}))
        p.set_level(["Head"],"Dimmer",200)
        p.blackout=False
        cues={(2,9):{"Head":{"Dimmer":120,"Pan":64}}}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"show.json"
            save_show(path,p,cues)
            q,c=load_show(path,True)
            self.assertEqual(c,cues)
            self.assertEqual(q.levels,p.levels)
            self.assertTrue(q.blackout)
            self.assertEqual(q.frames()[1][0],0)
            data=json.loads(path.read_text())
            data["cues"][0]["levels"]["Head"]["Dimmer"]=256
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError): load_show(path,True)
    def test_legacy(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"old.json"
            path.write_text('{"version":1,"fixtures":[]}')
            p,c=load_show(path,True)
            self.assertEqual(c,{})
            self.assertTrue(p.blackout)

    def test_stage_state_roundtrip_and_legacy_import(self):
        patch = EnterprisePatch()
        patch.add(Fixture("Head", 1, 1, 16, {"Dimmer": 1, "Pan": 2, "Shutter": 3}))
        patch.set_level(["Head"], "Dimmer", 200)
        cues = {(2, 9): {"Head": {"Dimmer": 100}}}
        positions = {"Head": (0.25, 0.5)}
        dimensions = (20, 15, 6)
        mounts = {"Head": (5.5, 90, "Truss")}
        calibration = {"Head": (0, 540, -135, 135)}
        optics = {"Head": {"Shutter": [[0, 7, "closed"]]}}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "stage.json"
            save_project(path, patch, cues, positions, stage_dimensions=dimensions, mounts=mounts,
                         calibrations=calibration, optics=optics)
            recalled, *stage = load_project(path, include_stage=True)
            self.assertEqual(stage, [cues, positions, dimensions, mounts, calibration, optics])
            self.assertEqual(recalled.levels, patch.levels)
            self.assertTrue(recalled.blackout)
            with self.assertRaises(ValueError):
                save_project(path, patch, cues, positions, stage_dimensions=(20, 15, 4), mounts=mounts)
            self.assertEqual(load_project(path, include_stage=True)[-3], mounts)
            save_show(path, patch, cues)
            recalled, *stage = load_project(path, include_stage=True)
            self.assertEqual(stage, [cues, {}, DEFAULT_DIMENSIONS, {}, {}, {}])
            self.assertEqual(recalled.levels, patch.levels)

    def test_stage_beam_uses_fine_channels_and_view(self):
        limits = (0, 180, 0, 90)
        angle, length = projected_movement({"Pan": 0, "Tilt": 0}, None, 0, "Top", limits)
        self.assertAlmostEqual(angle, 0)
        self.assertAlmostEqual(length, 1)
        fine_angle, _ = projected_movement({"Pan": 0, "PanFine": 255, "Tilt": 0}, None, 0, "Top", limits)
        self.assertAlmostEqual(fine_angle, math.pi / 257)
        front = beam_state({"Pan": 0, "Tilt": 255}, 255, view="Front", limits=limits)
        top = beam_state({"Pan": 0, "Tilt": 255}, 255, view="Top", limits=limits)
        self.assertAlmostEqual(front[0], math.pi)
        self.assertGreater(front[3], 0)
        self.assertEqual(top[3], 0)

    def test_optical_mapping_shapes_color_and_gates_shutter(self):
        channels = {"ColorWheel": 1, "Shutter": 2}
        optics = optical_profile({"ColorWheel": [[25, 50, [255, 0, 128]]],
                                  "Shutter": [[0, 7, "closed"]]}, channels)
        open_beam = beam_state({"ColorWheel": 25, "Shutter": 8}, 255, optics=optics)
        closed_beam = beam_state({"ColorWheel": 25, "Shutter": 7}, 255, optics=optics)
        self.assertEqual(open_beam[4], [1, 0, 128 / 255])
        self.assertEqual(closed_beam[3], 0)
        with self.assertRaises(ValueError):
            optical_profile({"Shutter": [[0, 10, "closed"], [10, 20, "open"]]}, channels)
