import tempfile
import unittest
from pathlib import Path

from advanced_preview import curve_at, load_favorites, pixel_values, save_favorites


class AdvancedPreviewTests(unittest.TestCase):
    def test_curve_passes_through_knots_and_wraps(self):
        knots = [(.2,.3),(.7,.8),(.5,.3)]
        for index, knot in enumerate(knots):
            self.assertEqual(curve_at(knots,index/3),knot)
        self.assertEqual(curve_at(knots,1),knots[0])
        self.assertAlmostEqual(curve_at(knots,-.00001)[0],knots[0][0],places=4)
        self.assertNotEqual(curve_at(knots,.2),curve_at(knots,.6))

    def test_pixel_direction_and_rgbw_energy(self):
        self.assertNotEqual(pixel_values("Vertical chase",.5,0,0,0),
                            pixel_values("Vertical chase",.5,.5,0,0))
        self.assertEqual(set(pixel_values("Gradient",.5,0,0,0,True)),{"Red","Green","Blue","White"})
        self.assertGreater(pixel_values("Audio pulse",0,0,0,.9,True)["White"],
                           pixel_values("Audio pulse",0,0,0,.1,True)["White"])
        self.assertNotEqual(pixel_values("Rainbow",0,0,0,0),pixel_values("Rainbow",0,0,.5,0))

    def test_favorites_survive_restart_and_reject_invalid_records(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"favorites.json"
            good = {"Praise":{"color":[255,0,120],"pattern":"Fan"}}
            save_favorites(path,good | {"Bad":{"color":[0,-1,6],"pattern":"Off"}})
            self.assertEqual(load_favorites(path),good)
