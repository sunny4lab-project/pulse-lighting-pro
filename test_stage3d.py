import math
import unittest

import stage3d
from stage_renderer import trace_stage

DIMS = (12.0, 8.0, 5.0)


class FakeCanvas:
    def __init__(self):
        self.texts = []

    def create_text(self, x, y, **options):
        self.texts.append((x, y, options["text"]))


class CameraTest(unittest.TestCase):
    def setUp(self):
        self.camera = stage3d.Camera(DIMS, 1000, 600)

    def test_stage_centre_projects_near_screen_centre(self):
        x, y, _ = self.camera.project((6, 4, DIMS[2] * .25))
        self.assertAlmostEqual(x, 500, delta=1)
        self.assertAlmostEqual(y, 300, delta=1)

    def test_default_view_looks_from_the_audience_towards_upstage(self):
        front = self.camera.project((6, 0, 0))
        back = self.camera.project((6, 8, 0))
        self.assertGreater(front[1], back[1], "audience edge should be lower on screen")
        self.assertLess(front[2], back[2], "audience edge should be nearer the camera")
        left = self.camera.project((0, 4, 0))
        right = self.camera.project((12, 4, 0))
        self.assertLess(left[0], right[0], "stage left/right must not be mirrored against Top view")

    def test_whole_stage_fits_the_view_at_default_zoom(self):
        corners = [(x, y, z) for x in (0, 12) for y in (0, 8) for z in (0, 5)]
        for corner in corners:
            x, y, _ = self.camera.project(corner)
            self.assertTrue(0 <= x <= 1000 and 0 <= y <= 600, corner)

    def test_points_behind_the_camera_are_not_projected(self):
        behind = tuple(e - f * 5 for e, f in zip(self.camera.eye, self.camera.forward))
        self.assertIsNone(self.camera.project(behind))
        self.assertIsNone(stage3d.flat_polygon(self.camera, [(0, 0, 0), behind]))

    def test_orbit_is_clamped_and_wrapped(self):
        self.assertEqual(stage3d.clamp_orbit(190, 120), (-170, stage3d.PITCH_LIMITS[1]))
        self.assertEqual(stage3d.clamp_orbit(0, -20)[1], stage3d.PITCH_LIMITS[0])

    def test_orbiting_moves_the_camera_around_the_stage(self):
        side = stage3d.Camera(DIMS, 1000, 600, orbit=(90, 24))
        self.assertLess(side.eye[0], 0)
        self.assertAlmostEqual(side.eye[1], 4, places=6)

    def test_zoom_scales_the_image_about_the_centre(self):
        near = stage3d.Camera(DIMS, 1000, 600, zoom=2)
        a = self.camera.project((0, 0, 0))
        b = near.project((0, 0, 0))
        self.assertAlmostEqual(b[0] - 500, 2 * (a[0] - 500), places=6)


class BeamAimTest(unittest.TestCase):
    def test_downward_beam_from_truss_lands_on_the_floor(self):
        x, y, z, floor, travel = trace_stage(.5, .2, 4.3, 0.0, math.radians(-60), DIMS)
        self.assertTrue(floor)
        self.assertAlmostEqual(z, 0, places=6)
        self.assertGreater(y, .2)
        self.assertAlmostEqual(travel, 4.3 / math.sin(math.radians(60)), places=6)

    def test_fixtures_without_tilt_aim_down(self):
        self.assertEqual(stage3d.aim_without_tilt(True, .3), .3)
        self.assertLess(stage3d.aim_without_tilt(False, .3), 0)


class LabelTest(unittest.TestCase):
    def test_short_labels_are_unique_per_group(self):
        self.assertEqual(stage3d.short_label("V-Front 001"), "Front 1")
        self.assertEqual(stage3d.short_label("V-Rear 001"), "Rear 1")
        self.assertEqual(stage3d.short_label("Head 12"), "Head 12")
        self.assertEqual(stage3d.short_label("Hazer"), "Hazer")

    def test_overlapping_labels_are_skipped(self):
        canvas, placed = FakeCanvas(), []
        self.assertTrue(stage3d.place_label(canvas, placed, 10, 10, "Front 1"))
        self.assertFalse(stage3d.place_label(canvas, placed, 14, 12, "Front 2"))
        self.assertTrue(stage3d.place_label(canvas, placed, 10, 30, "Front 3"))
        self.assertEqual([text for _, _, text in canvas.texts], ["Front 1", "Front 3"])


if __name__ == "__main__":
    unittest.main()
