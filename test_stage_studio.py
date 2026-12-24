"""Phase 6, first slice: measuring a stage in a photo, and suggestions that never touch the show or the output by themselves."""
import math
import os
import tempfile
import tkinter as tk
import unittest
import unittest.mock

os.environ.setdefault("XDG_CONFIG_HOME", tempfile.mkdtemp(prefix="pulse-studio-"))
os.environ.setdefault("LOCALAPPDATA", os.environ["XDG_CONFIG_HOME"])
from photo_stage import PhotoError, PhotoStage, suggest_placements
from scene_suggest import suggest
from stage3d import Camera
from stage_proposals import ProposalError, Scene, accept, preview

DIMS = (12.0, 8.0, 5.0)
SIZE = (1600, 1000)
CORNERS = ((0, 0, 0), (12, 0, 0), (12, 8, 0), (0, 8, 0))


def photograph(orbit=(18, 22), noise=0.0):
    """The stage seen by the visualizer's own camera: a photo whose truth is known."""
    camera = Camera(DIMS, *SIZE, orbit)
    see = lambda point: camera.project(point)[:2]
    shake = [(noise, -noise), (-noise, noise), (noise, noise), (-noise, -noise)]
    floor = [(u + du, v + dv) for (u, v), (du, dv) in zip(map(see, CORNERS), shake)]
    truss = [(1, 6, 4), (11, 6, 4)]
    return see, PhotoStage(SIZE, floor, DIMS, [(see(p), p) for p in truss])


class PhotoTests(unittest.TestCase):
    def test_places_are_measured_to_a_centimetre_with_exact_marks(self):
        for orbit in ((0, 16), (18, 22), (-35, 12)):
            see, photo = photograph(orbit)
            for point in ((2, 6, 4), (9.5, 6, 4), (6, 3, 0), (4, 7, 2.5)):
                self.assertLess(math.dist(photo.locate(*see(point), point[2]), point[:2]), .01)
                self.assertLess(math.dist(photo.project(*point), see(point)), .5)

    def test_a_few_pixels_of_marking_error_stay_small_and_are_reported(self):
        see, photo = photograph(noise=3)
        place = photo.locate(*see((3, 6, 4)), 4)
        self.assertLess(math.dist(place, (3, 6)), .5)
        self.assertGreater(photo.uncertainty(*see((3, 6, 4)), 4), 0)

    def test_marks_that_cannot_be_a_stage_are_refused(self):
        see, _photo = photograph()
        floor = [see(p) for p in CORNERS]
        heights = [(see((1, 6, 4)), (1, 6, 4)), (see((11, 6, 4)), (11, 6, 4))]
        for corners, known in ((floor[:3], heights), ([floor[0], floor[2], floor[1], floor[3]], heights),
                               ([(0, 0), (1, 1), (2, 2), (3, 3)], heights), (floor, heights[:1]),
                               (floor, [((0, 0), (1, 6, 4)), ((1500, 990), (11, 6, 4))])):
            with self.assertRaises(PhotoError):
                PhotoStage(SIZE, corners, DIMS, known)

    def test_placements_say_that_the_order_is_a_guess_and_flag_impossible_ones(self):
        see, photo = photograph()
        places = suggest_placements(photo, [(*see((9, 6, 4)), 4), (*see((3, 6, 4)), 4), (*see((3, 6, 4)), .1)], ["A", "B", "C"])
        self.assertEqual([p.inside for p in places].count(False), 1)
        self.assertTrue(all("identify" in p.note for p in places))
        self.assertAlmostEqual(next(p for p in places if p.inside).position[0], 3 / 12, places=2)


class SuggestionTests(unittest.TestCase):
    def test_words_shape_the_scenes(self):
        scenes = suggest("slow worship, deep blue, heads still")
        self.assertEqual(len(scenes), 3)
        self.assertEqual(scenes[0].look["colour"], "#2a50ff")
        self.assertFalse(any(e["shape"] == "Wave" for s in scenes for e in s.effects))
        fast = suggest("fast praise")[0]
        self.assertTrue(any(e["shape"] == "Wave" for e in fast.effects))
        self.assertGreater(fast.look["intensity"], scenes[0].look["intensity"])
        self.assertEqual(suggest("sermon")[0].effects, [])
        self.assertEqual(suggest("fast praise"), suggest("fast praise"))
        self.assertIn("neutral", suggest("xyzzy")[0].reasons[0])
        moving = suggest("slow worship with movement")[0]
        self.assertTrue(any(e["shape"] == "Wave" for e in moving.effects))
        self.assertFalse(any("still" in reason for reason in moving.reasons))

    def test_positions_are_used_only_when_the_show_has_them(self):
        self.assertIsNone(suggest("sermon at the pulpit")[0].look["position"])
        self.assertEqual(suggest("sermon at the pulpit", ["Choir", "Pulpit"])[0].look["position"], "Pulpit")

    def test_unsafe_suggestions_are_refused_whoever_made_them(self):
        look = suggest("sermon")[0].look
        for effects in ([{"shape": "Pulse", "rate": 5}], [{"shape": "Strobe"}], [{"shape": "Wave", "rate": 2}],
                        [{"shape": "Pulse", "channel": 19}], [{"shape": "Pulse"}] * 5):
            with self.assertRaises(ProposalError):
                Scene(look, effects, source="model").checked()
        with self.assertRaises(ProposalError):
            Scene({**look, "intensity": 400}, source="model").checked()


class ShowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as error:
            raise unittest.SkipTest(f"no display: {error}")
        cls.root.withdraw()
        from enterprise_console import EnterpriseConsole
        from patch_engine import Fixture
        cls.app = EnterpriseConsole(cls.root)
        channels = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4, "White": 5, "Pan": 6, "Tilt": 7, "Reset": 8}
        for i in range(4):
            cls.app.patch.add(Fixture(f"Head {i + 1}", 1, 1 + 8 * i, 8, dict(channels)))
            cls.app.patch.levels[f"Head {i + 1}"].update(Dimmer=40, Pan=99, Tilt=88)

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self.app.cues.clear()

    def test_a_preview_leaves_the_show_as_it_was(self):
        before = self.app.programmer_state()
        with preview(self.app, suggest("fast praise")[0]):
            self.assertEqual(self.app.patch.levels["Head 1"]["Dimmer"], 255)
            self.assertEqual(len(self.app.effects.layers), 2)
        self.assertEqual(self.app.programmer_state(), before)

    def test_nothing_is_previewed_or_accepted_while_output_is_on(self):
        class On:
            running = True
        saved, self.app.live_output = getattr(self.app, "live_output", None), On()
        try:
            for attempt in (lambda: preview(self.app, suggest("sermon")[0]).__enter__(),
                            lambda: accept(self.app, suggest("sermon")[0], (1, 0))):
                with self.assertRaises(ProposalError):
                    attempt()
            self.assertEqual(self.app.cues, {})
        finally:
            self.app.live_output = saved

    def test_an_accepted_scene_is_an_ordinary_cue_and_never_replaces_one(self):
        scene = suggest("fast praise")[1]
        accept(self.app, scene, (3, 0))
        cue = self.app.cues[(3, 0)]
        self.assertEqual(self.app.cue_names[(3, 0)], "Fast praise 2")
        self.assertEqual(len(self.app.cue_effects[(3, 0)]), 2)
        self.assertEqual({(v["Pan"], v["Tilt"], v["Reset"]) for v in cue.values()}, {(99, 88, 0)})
        self.assertEqual(self.app.patch.levels["Head 1"]["Dimmer"], 40)
        with self.assertRaises(ProposalError):
            accept(self.app, scene, (3, 0))

    def test_an_accepted_placement_moves_only_the_drawing(self):
        see, photo = photograph()
        self.app.stage_dims = DIMS
        levels = {n: dict(v) for n, v in self.app.patch.levels.items()}
        good, outside = (suggest_placements(photo, [(*see((3, 6, 4)), h)], ["Head 1"])[0] for h in (4, .1))
        good.accept(self.app)
        self.assertAlmostEqual(self.app.positions["Head 1"][0], .25, places=2)
        self.assertEqual(self.app.mounts["Head 1"], (4.0, 0.0, "Truss"))
        self.assertEqual({n: dict(v) for n, v in self.app.patch.levels.items()}, levels)
        self.assertNotIn("Head 1", self.app.stage_calibrations)
        with self.assertRaises(ProposalError):
            outside.accept(self.app)

    def test_an_unknown_position_is_refused_not_guessed(self):
        scene = suggest("sermon")[0]
        scene.look["position"] = "Pulpit"
        with self.assertRaises(ProposalError):
            accept(self.app, scene, (3, 1))
        self.assertEqual(self.app.patch.levels["Head 1"]["Dimmer"], 40)


class StudioWindowTests(unittest.TestCase):
    """The window itself, on a photo whose truth is known (the visualizer's own camera)."""

    @classmethod
    def setUpClass(cls):
        ShowTests.setUpClass.__func__(cls)
        cls.app.stage_dims = DIMS
        cls.folder = tempfile.mkdtemp(prefix="pulse-studio-photo-")
        cls.photo = os.path.join(cls.folder, "stage.png")
        picture = tk.PhotoImage(master=cls.root, width=880, height=550)
        picture.put("#334455", to=(0, 0, 880, 550))
        picture.write(cls.photo, format="png")

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        import stage_studio
        self.app.cues.clear()
        self.app.positions.clear()
        self.app.mounts.clear()
        self.app.history.undo_stack.clear()
        stage_studio.StageStudio.marks_path().unlink(missing_ok=True)
        self.studio = stage_studio.open_studio(self.app)
        self.addCleanup(lambda: self.app.stage_studio and self.studio.close())
        self.assertTrue(self.studio.open_photo(self.photo))
        camera = Camera(DIMS, self.studio.image.width(), self.studio.image.height(), (10, 20))
        self.see = lambda p: camera.project(p)[:2]
        self.studio.height.set("4")

    def click(self, point):
        x, y = self.see(point)
        self.studio.press(tk_event(x, y))
        self.studio.release()

    def measured(self):
        for corner in CORNERS:
            self.click(corner)
        for end in ((0, 8, 4), (12, 8, 4)):
            self.click(end)
        self.assertIsNotNone(self.studio.stage, self.studio.status.cget("text"))

    def test_marks_measure_the_photo_and_are_remembered(self):
        import stage_studio
        self.measured()
        self.assertLess(self.studio.stage.error, 1)
        self.studio.close()
        self.studio = stage_studio.open_studio(self.app)
        self.assertIsNotNone(self.studio.stage)
        self.assertEqual(len(self.studio.corners), 4)

    def test_lights_clicked_in_the_photo_are_placed_all_or_none(self):
        self.measured()
        self.studio.mark_lights()
        for x in (9, 3):
            self.click((x, 7, 4))
        self.assertEqual([p.name for p in self.studio.places], ["Head 1", "Head 2"])
        levels = {n: dict(v) for n, v in self.app.patch.levels.items()}
        self.studio.places[1].inside = False
        self.studio.accept_places()
        self.assertEqual(self.app.positions, {})                 # one was refused: none was placed
        self.studio.places[1].inside = True
        self.studio.accept_places()
        self.assertAlmostEqual(self.app.positions["Head 1"][0], 3 / 12, places=2)
        self.assertAlmostEqual(self.app.positions["Head 2"][0], 9 / 12, places=2)
        self.assertEqual({n: dict(v) for n, v in self.app.patch.levels.items()}, levels)

    def test_playing_a_scene_here_never_touches_the_console(self):
        class On:
            running = True
        before = self.app.programmer_state()
        saved, self.app.live_output = getattr(self.app, "live_output", None), On()     # even while output is on
        try:
            self.studio.brief.set("fast praise")
            self.studio.ask()
            looks = [self.studio.player.frame(t / 10) for t in range(40)]
            self.studio.draw(4.0)
            self.assertGreater(len({frame["Head 1"][0] for frame in looks}), 3)          # colours move
            self.assertGreater(max(abs(f["Head 1"][2]) + abs(f["Head 1"][3]) for f in looks), .05)
            self.assertEqual(self.app.programmer_state(), before)
            self.studio.add(self.studio.scenes[0])
            self.assertEqual(self.app.cues, {})                  # refused: output is on
            self.assertIn("output off", self.studio.message.cget("text"))
        finally:
            self.app.live_output = saved

    def test_an_edited_scene_becomes_a_cue_and_undo_takes_it_away(self):
        self.studio.brief.set("sermon")
        self.studio.ask()
        scene = self.studio.scenes[0]
        self.studio.change(scene, -10)
        self.studio.add(scene)
        self.assertEqual(list(self.app.cues), [(1, 0)], self.studio.message.cget("text"))
        self.assertEqual(self.app.cues[(1, 0)]["Head 1"]["Dimmer"], round(85 * 2.55))
        self.app.restore_programmer(self.app.history.undo(self.app.programmer_state()))
        self.assertEqual(self.app.cues, {})

    def test_a_file_that_is_not_a_photo_is_refused_in_words(self):
        path = os.path.join(self.folder, "notes.jpg")
        with open(path, "w") as out:
            out.write("not a photo")
        with unittest.mock.patch("stage_studio.messagebox.showerror") as shown:
            self.assertFalse(self.studio.open_photo(path))
        shown.assert_called_once()


def tk_event(x, y):
    import types
    return types.SimpleNamespace(x=x, y=y)


if __name__ == "__main__":
    unittest.main()
