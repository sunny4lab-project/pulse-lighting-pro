import math
import unittest

import gpu_stage
import stage3d

DIMS = (12.0, 8.0, 5.0)


@unittest.skipUnless(gpu_stage.available(), "moderngl and numpy are not installed")
class CameraMatchTest(unittest.TestCase):
    """Markers and clicks come from stage3d; the GPU image must land on the same pixels."""

    def setUp(self):
        gpu_stage._load()

    def test_gpu_projection_matches_vector_camera(self):
        np = gpu_stage.np
        for orbit, zoom, offset, size in (((0, 24), 1, (0, 0), (1100, 560)), ((-35, 40), 1.6, (40, -25), (800, 600)),
                                          ((120, 10), .7, (0, 0), (320, 180))):
            camera = stage3d.Camera(DIMS, *size, orbit, zoom, offset)
            matrix = gpu_stage.projection(camera, *size) @ gpu_stage.look_at(camera)
            for point in ((0, 0, 0), (12, 8, 5), (6, 4, 1.25), (2, 7, 4.3)):
                expected = camera.project(point)
                if expected is None:
                    continue
                clip = matrix @ np.array([*point, 1.0])
                ndc = clip[:3] / clip[3]
                x = (ndc[0] + 1) / 2 * size[0]
                y = (1 - ndc[1]) / 2 * size[1]
                self.assertAlmostEqual(x, expected[0], delta=.05, msg=(orbit, point))
                self.assertAlmostEqual(y, expected[1], delta=.05, msg=(orbit, point))
                self.assertTrue(-1 <= ndc[2] <= 1)

    def test_beam_and_head_geometry_are_vectorised_triangles(self):
        beams = [((1, 1, 4), (0, .5, -math.sqrt(.75)), 5.0, .6, (1, .5, .2)), ((3, 2, 4), (0, 0, -1), 4.0, .4, (0, 0, 1))]
        data = gpu_stage.beam_geometry(beams, segments=12)
        self.assertEqual(len(data), 2 * 12 * 3 * 10)
        verts = data.reshape(-1, 10)
        self.assertTrue(((verts[:, 9] == 0) | (verts[:, 9] == 1)).all())
        apex = verts[0, :3]
        self.assertTrue((abs(apex - (1, 1, 4)) < 1e-5).all())
        far = verts[verts[:, 9] == 1][:12, :3]
        end = gpu_stage.np.array((1, 1, 4)) + 5.0 * gpu_stage.np.array(beams[0][1])
        self.assertTrue((abs(gpu_stage.np.linalg.norm(far - end, axis=1) - .6) < 1e-4).all(), "cone end radius")
        heads = gpu_stage.head_geometry([((1, 1, 4), (0, 0, -1), (1, 1, 1))], segments=8)
        self.assertEqual(len(heads), (8 * 6 + 8 * 3 * 2) * 10)
        self.assertIsNone(gpu_stage.beam_geometry([]))

    def test_static_scene_rigs_truss_only_for_flown_fixtures(self):
        floor_only = gpu_stage.static_scene(DIMS, [(1, 1, .4), (2, 1, .4)])
        flown = gpu_stage.static_scene(DIMS, [(1, 1.28, 4.3), (11, 1.28, 4.3)])
        self.assertEqual(len(flown) - len(floor_only), 36 * 10, "one truss box for a flown row")


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.gpu = gpu_stage.shared()
        if self.gpu is None:
            self.skipTest(gpu_stage.failure())

    def test_spotlight_pool_and_beam_appear_where_aimed(self):
        gpu_stage._load()
        np = gpu_stage.np
        camera = stage3d.Camera(DIMS, 400, 240)
        origin, direction = (6.0, 3.0, 4.5), (0.0, 0.0, -1.0)
        light = (origin, direction, (1.0, 1.0, 1.0), math.cos(.25), math.cos(.12))
        dark = self.gpu.render(camera, 400, 240, DIMS, [origin], [], [], [(origin, direction, (0, 0, 0))])
        lit = self.gpu.render(camera, 400, 240, DIMS, [origin], [light],
                              [(origin, direction, 4.5, .9, (1.0, 1.0, 1.0))], [(origin, direction, (1, 1, 1))])
        self.assertTrue(lit.startswith(b"P6 400 240 255\n"))

        def pixel(frame, point):
            x, y, _ = camera.project(point)
            body = np.frombuffer(frame, np.uint8, offset=len(b"P6 400 240 255\n")).reshape(240, 400, 3)
            return int(body[int(y), int(x)].sum())

        pool = (6.0, 3.0, 0.0)
        self.assertGreater(pixel(lit, pool), pixel(dark, pool) + 120, "no light pool under the fixture")
        corner = (11.5, 7.5, 0.0)
        self.assertLess(abs(pixel(lit, corner) - pixel(dark, corner)), 25, "light spilled outside its cone")
        mid_beam = (6.0, 3.0, 2.2)
        self.assertGreater(pixel(lit, mid_beam), pixel(dark, mid_beam) + 60, "beam volume not drawn")

    def test_led_screen_shows_default_content_and_custom_images(self):
        gpu_stage._load()
        np = gpu_stage.np
        camera = stage3d.Camera(DIMS, 400, 240)
        x0, z0, x1, z1 = gpu_stage.screen_rect(DIMS)
        x, y, _ = camera.project(((x0 + x1) / 2, DIMS[1] - .05, z0 + (z1 - z0) * .55))

        def centre(frame):
            body = np.frombuffer(frame, np.uint8, offset=len(b"P6 400 240 255\n")).reshape(240, 400, 3)
            return body[int(y), int(x)].astype(int)

        default = centre(self.gpu.render(camera, 400, 240, DIMS, [], [], [], []))
        self.assertGreater(default.sum(), 300, "default screen shows a bright cross at its centre")
        red = bytes([255, 0, 0]) * (8 * 8)
        self.gpu.set_screen_image(red, (8, 8), "red.png")
        image = centre(self.gpu.render(camera, 400, 240, DIMS, [], [], [], []))
        self.assertGreater(image[0], image[2] + 80, "custom screen image is not shown")
        self.gpu.set_screen_image(None, None, None)
        self.assertIsNone(self.gpu.screen_texture)

    def test_resources_stay_bounded_across_many_sizes(self):
        camera = stage3d.Camera(DIMS, 64, 64)
        for size in range(64, 64 + 12 * 8, 8):
            self.gpu.render(camera, size, size, DIMS, [], [], [], [])
        self.assertLessEqual(len(self.gpu.targets), 7)


if __name__ == "__main__":
    unittest.main()
