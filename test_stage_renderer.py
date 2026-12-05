import math
import unittest

from stage_renderer import project, trace_stage
from stage_haze import Image, apply_opacity
from virtual_beams import DEFAULT_CALIBRATION, aim_angles


class StageRendererTests(unittest.TestCase):
    @unittest.skipIf(Image is None,"optional Pillow renderer unavailable")
    def test_fast_opacity_matches_previous_pixel_values(self):
        ramp=Image.frombytes("L",(16,16),bytes(range(256)))
        for gain in (0,.17,.5,.973,1):
            with self.subTest(gain=gain):
                expected=ramp.point([round(i*gain) for i in range(256)])
                self.assertEqual(apply_opacity(ramp,gain).tobytes(),expected.tobytes())

    def test_floor_and_wall_hit_from_world_space(self):
        dims=(12,8,5)
        self.assertEqual(trace_stage(.5,.5,3,0,-math.pi/2,dims)[:4],(.5,.5,0,True))
        self.assertEqual(trace_stage(.5,.5,3,0,0,dims),(.5,1,3,False,4))
        end_x,end_y,height,floor,_=trace_stage(.5,.5,3,0,math.pi/2,dims)
        self.assertEqual((end_x,end_y,height,floor),(.5,.5,5,False))

    def test_front_top_and_perspective_use_same_fixture_position(self):
        self.assertEqual(project(.5,.5,0,"2D",5),(656.5,448))
        self.assertEqual(project(.5,.5,5,"2D",5),(656.5,167))
        self.assertEqual(project(.5,.5,0,"Top",5),project(.5,.5,5,"Top",5))
        self.assertNotEqual(project(.5,.4,3,"3D",5),project(.5,.6,3,"3D",5))

    def test_aim_uses_fine_channels_and_calibration(self):
        levels={"Pan":128,"PanFine":0,"Tilt":64,"TiltFine":0}
        yaw=30
        heading,pitch=aim_angles(levels,None,yaw,DEFAULT_CALIBRATION)
        self.assertAlmostEqual(math.degrees(heading),30.003,places=2)
        self.assertAlmostEqual(math.degrees(pitch),-45,places=2)
