import math
import unittest

import stage3d
from stage_renderer import trace_stage

DIMS = (12.0, 8.0, 5.0)


class FakeCanvas:
    """Text 7 px a character, 12 px high (as drawn), like a measured Tk canvas."""

    def __init__(self, width=0):
        self.texts, self.boxes, self.width = [], {}, width

    def create_text(self, x, y, **options):
        self.texts.append((x, y, options["text"]))
        item = len(self.texts)
        self.boxes[item] = (x, y - 6, x + 7 * len(options["text"]), y + 6)
        return item

    def bbox(self, item):
        return self.boxes.get(item)

    def delete(self, item):
        self.texts[item - 1] = None

    def winfo_width(self):
        return self.width


class CameraTest(unittest.TestCase):
    def setUp(self):
        self.camera = stage3d.Camera(DIMS, 1000, 600)

    def test_stage_fills_the_picture_whatever_its_shape(self):
        corners = [(x, y, z) for x in (0, 12) for y in (0, 8) for z in (0, 5)]
        for w, h in ((1000, 600), (500, 260), (620, 700), (1500, 420)):
            camera = stage3d.Camera(DIMS, w, h)
            points = [camera.project(corner) for corner in corners]
            wide = max(p[0] for p in points) - min(p[0] for p in points)
            high = max(p[1] for p in points) - min(p[1] for p in points)
            self.assertAlmostEqual(max(wide / (w * .93), high / (h * .84)), 1, places=6)
            self.assertAlmostEqual((max(p[0] for p in points) + min(p[0] for p in points)) / 2, w / 2, delta=1)

    def test_orbiting_does_not_change_the_size(self):
        turned = stage3d.Camera(DIMS, 1000, 600, orbit=(70, 30))
        self.assertEqual(turned.focal, self.camera.focal)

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
        self.assertEqual(stage3d.short_label("Mini 7x40W RGBW 4in1 Bee Eye LED Moving Head Light LM074 8"),
                         "Mini 7x… 8")
        self.assertEqual(stage3d.short_label("Head 12"), "Head 12")
        self.assertEqual(stage3d.short_label("Hazer"), "Hazer")

    def test_overlapping_labels_are_skipped(self):
        canvas, placed = FakeCanvas(), []
        self.assertTrue(stage3d.place_label(canvas, placed, 10, 10, "Front 1"))
        self.assertFalse(stage3d.place_label(canvas, placed, 14, 12, "Front 2"))
        self.assertTrue(stage3d.place_label(canvas, placed, 10, 30, "Front 3"))
        self.assertEqual([entry[2] for entry in canvas.texts if entry], ["Front 1", "Front 3"])

    def test_labels_are_measured_as_drawn_and_kept_inside_the_canvas(self):
        canvas, placed = FakeCanvas(width=120), []
        self.assertTrue(stage3d.place_label(canvas, placed, 10, 10, "Front 1"))
        # 7 px a character: "Front 1" ends at x 59, so a label at x 55 overlaps although an estimate
        # of 5 px a character would have let it through.
        self.assertFalse(stage3d.place_label(canvas, placed, 55, 10, "Rear 2"))
        self.assertFalse(stage3d.place_label(canvas, placed, 80, 40, "Right 8 long"))   # past the edge
        self.assertTrue(stage3d.place_label(canvas, placed, 70, 10, "Rear 2"))

    def test_real_stage_labels_never_overlap_at_any_text_size(self):
        import tkinter as tk
        import design_system as ds
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"No display: {exc}")
        self.addCleanup(root.destroy)
        root.withdraw()
        ds.install(root, scale=200)
        self.addCleanup(lambda: ds.SYSTEM.set_scale(100))
        canvas = tk.Canvas(root, width=400, height=200)
        canvas.pack()
        placed = []
        drawn = [stage3d.place_label(canvas, placed, 20 + 12 * i, 50 + (i % 3) * 4, f"Front {i}") for i in range(30)]
        self.assertTrue(any(drawn))
        boxes = [canvas.bbox(item) for item in canvas.find_all()]
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                self.assertFalse(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3], (a, b))


if __name__ == "__main__":
    unittest.main()
