import json
import tempfile
import unittest
from pathlib import Path

import stage_views
from patch_engine import Fixture
from show_project import load_show, save_show
from enterprise_pool import EnterprisePatch


def view(name="Main stage", **changes):
    return stage_views.capture(name, changes.get("mode", "3D"), changes.get("orbit", (10, 30)),
                               changes.get("zoom", 1.5), changes.get("offset", (5, -3)),
                               changes.get("hidden", {"Rear"}))


class StageViewTest(unittest.TestCase):
    def test_capture_normalises_and_round_trips_to_render_state(self):
        saved = view(orbit=(370, 200))
        self.assertEqual(saved["orbit"], [10.0, 80.0])
        mode, camera, hidden, room, beams = stage_views.render_state(saved)
        self.assertEqual((mode, camera), ("3D", ((10.0, 80.0), 1.5, (5.0, -3.0))))
        self.assertEqual(hidden, frozenset({"Rear"}))
        self.assertTrue(room and beams)
        self.assertEqual(stage_views.caption(saved), "Perspective · 1 layer hidden")

    def test_invalid_views_are_rejected(self):
        for bad in ({"name": "", "mode": "3D"}, {"name": "x", "mode": "Side"},
                    {"name": "x", "mode": "3D", "zoom": 9}, {"name": "x", "mode": "3D", "zoom": float("nan")},
                    {"name": "x", "mode": "3D", "orbit": [0]}, {"name": "x", "mode": "3D", "hidden": [1]},
                    {"name": "x" * 41, "mode": "3D"}, "not a view"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                stage_views.validate_view(bad)
        with self.assertRaises(ValueError):
            stage_views.validate_views([view("A"), view("a")])

    def test_upsert_replaces_by_name_and_enforces_the_limit(self):
        views = [view(f"View {i}") for i in range(stage_views.MAX_VIEWS)]
        replaced = stage_views.upsert(views, view("view 3", mode="Top"))
        self.assertEqual(len(replaced), stage_views.MAX_VIEWS)
        self.assertEqual(replaced[3]["mode"], "Top")
        with self.assertRaises(ValueError):
            stage_views.upsert(views, view("One too many"))


class ShowFileTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "show.json"
        self.patch = EnterprisePatch()
        self.patch.add(Fixture("Front 1", 1, 1, 2, {"Dimmer": 1, "Pan": 2}, "Front"))

    def tearDown(self):
        self.folder.cleanup()

    def load_views(self):
        return load_show(self.path, include_stage_views=True)[-1]

    def test_views_save_with_the_show_and_load_back(self):
        views = [view("Main stage"), view("Plan", mode="Top", hidden=set())]
        save_show(self.path, self.patch, {}, stage_views=views)
        self.assertEqual(self.load_views(), views)

    def test_shows_without_views_are_unchanged_and_load_empty(self):
        save_show(self.path, self.patch, {})
        self.assertNotIn("views", json.loads(self.path.read_text())["stage"])
        self.assertEqual(self.load_views(), [])
        self.assertEqual(len(load_show(self.path)), 2, "older callers keep the original result shape")

    def test_damaged_views_do_not_stop_a_show_from_opening(self):
        save_show(self.path, self.patch, {}, stage_views=[view()])
        data = json.loads(self.path.read_text())
        data["stage"]["views"] = [{"name": "Broken", "mode": "Sideways"}]
        self.path.write_text(json.dumps(data))
        self.assertEqual(self.load_views(), [])
        self.assertIn("Front 1", load_show(self.path)[0].fixtures)

    def test_screen_image_path_round_trips_and_is_validated(self):
        save_show(self.path, self.patch, {}, screen_image="C:/Shows/cross.png")
        self.assertEqual(load_show(self.path, include_screen_image=True)[-1], "C:/Shows/cross.png")
        save_show(self.path, self.patch, {})
        self.assertIsNone(load_show(self.path, include_screen_image=True)[-1])
        with self.assertRaises(ValueError):
            save_show(self.path, self.patch, {}, screen_image="slides.pdf")
        data = json.loads(self.path.read_text())
        data["stage"]["screen_image"] = "x" * 2000 + ".png"
        self.path.write_text(json.dumps(data))
        self.assertIsNone(load_show(self.path, include_screen_image=True)[-1], "bad path must not block opening")

    def test_saving_invalid_views_is_refused(self):
        with self.assertRaises(ValueError):
            save_show(self.path, self.patch, {}, stage_views=[{"name": "x", "mode": "Side"}])


if __name__ == "__main__":
    unittest.main()
