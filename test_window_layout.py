import unittest

from operator_preferences import validate_preferences
from window_layout import clamp_window


class WindowLayoutTests(unittest.TestCase):
    def test_saved_large_or_offscreen_window_fits_available_monitor(self):
        for width,height in ((800,600),(1024,768),(1280,720),(1366,768),(1440,900),
                             (1920,1080),(2560,1440),(3840,2160)):
            for percent in (100,125,150,175,200):
                with self.subTest(size=(width,height),scale=percent):
                    right,bottom=width*100//percent,height*100//percent
                    w,h,x,y=clamp_window((3840,2160,-100,10000),(0,0,right,bottom))
                    self.assertEqual((w,h,x,y),(right,bottom,0,0))
        self.assertEqual(clamp_window((640,480,-4000,90),(-1920,40,0,1080)),
                         (640,480,-1920,90))

    def test_local_preference_validation(self):
        self.assertEqual(validate_preferences({"window":[800,600,10,20],"ui_scale":125})["window"],
                         [800,600,10,20])
        self.assertNotIn("window",validate_preferences({"window":[True,600,10,20]}))
        self.assertNotIn("ui_scale",validate_preferences({"ui_scale":900}))
        self.assertIs(validate_preferences({"auto_rdm_discovery":False})["auto_rdm_discovery"],False)
        self.assertNotIn("auto_rdm_discovery",validate_preferences({"auto_rdm_discovery":"no"}))
