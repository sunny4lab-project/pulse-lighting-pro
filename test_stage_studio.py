"""Phase 6, first slice: measuring a stage in a photo, and suggestions that never touch the show or the output by themselves."""
import math
import os
import pathlib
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


def the_console(_made=[]):
    """One console for the whole file, as in the program: two of them in one process keep Tk busy for ever on a Mac."""
    if not _made:
        try:
            root = tk.Tk()
        except tk.TclError as error:
            raise unittest.SkipTest(f"no display: {error}")
        root.withdraw()
        from enterprise_console import EnterpriseConsole
        from patch_engine import Fixture
        app = EnterpriseConsole(root)
        channels = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4, "White": 5, "Pan": 6, "Tilt": 7, "Reset": 8}
        for i in range(4):
            app.patch.add(Fixture(f"Head {i + 1}", 1, 1 + 8 * i, 8, dict(channels)))
            app.patch.levels[f"Head {i + 1}"].update(Dimmer=40, Pan=99, Tilt=88)
        _made += [root, app]
    return _made


class ShowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root, cls.app = the_console()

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


class AssistantTests(unittest.TestCase):
    RIG = {"order": [f"H{i}" for i in range(8)], "groups": {"A": ["H0", "H1", "H2", "H3"], "B": ["H4", "H5", "H6", "H7"]},
           "zones": {"Pulpit": ["H3", "H4"]}, "placed": 8, "positions": []}

    def test_the_four_example_requests(self):
        from scene_assistant import by_rules
        slow = by_rules("Create a slow blue and purple worship scene", self.RIG)[0]
        self.assertEqual(slow.recipe["colours"], ["#2a50ff", "#6a2bd8"])
        self.assertFalse(any(e["shape"] == "Wave" for e in slow.effects))
        fast = by_rules("Create an energetic praise sequence", self.RIG)[0]
        self.assertEqual({e["shape"] for e in fast.effects}, {"Wave", "Color Wave"})
        keep = by_rules("Keep the pastor illuminated while dimming the rest of the stage", self.RIG)
        for scene in keep:
            lit = scene.values("H3", {"Dimmer": 0, "Red": 0, "Green": 0, "Blue": 0})
            dim = scene.values("H0", {"Dimmer": 0, "Red": 0, "Green": 0, "Blue": 0})
            self.assertGreater(lit["Dimmer"], 235)
            self.assertLess(dim["Dimmer"], 80)
            self.assertNotIn("Red", dim)                       # the rest keeps its colour
        warm = by_rules("Create a warm, camera-friendly sermon look", self.RIG)
        for scene in warm:
            r, g, b = (int(scene.look["colour"][i:i + 2], 16) for i in (1, 3, 5))
            self.assertTrue(r >= g >= b >= 160, scene.look["colour"])      # warm white, not orange
            self.assertEqual((scene.effects, scene.parts), ([], []))
            self.assertLessEqual(scene.look["intensity"], 90)

    def test_a_person_without_lights_is_an_instruction_not_a_guess(self):
        from scene_assistant import by_rules
        with self.assertRaisesRegex(ProposalError, "No lights are chosen for the choir"):
            by_rules("keep the choir lit and dim the rest", self.RIG)

    def test_every_part_of_the_service_gives_three_different_safe_scenes(self):
        import scene_suggest
        self.assertEqual(set(scene_suggest.PARTS), {"Fast praise", "Slow praise", "Worship", "Prayer", "Choir", "Sermon",
                                                    "Scripture reading", "Offering", "Altar call", "Closing"})
        for part in scene_suggest.PARTS:
            scenes = scene_suggest.generate(part, self.RIG)
            self.assertEqual(len({tuple(s.recipe["colours"]) for s in scenes}), 3, part)
            for scene in scenes:
                scene.checked()
                if part in ("Sermon", "Scripture reading", "Prayer"):
                    self.assertEqual(scene.effects, [], part)

    def test_symmetry_grouping_and_every_setting_can_be_edited(self):
        import scene_suggest
        scene = scene_suggest.generate("Fast praise", self.RIG)[0]
        other = set(scene.parts[0]["names"])
        for i in range(8):
            self.assertEqual(f"H{i}" in other, f"H{7 - i}" in other)       # mirror pairs match
        plain = scene_suggest.edit(scene, self.RIG, symmetry=False)
        self.assertEqual(set(plain.parts[0]["names"]), {"H1", "H3", "H5", "H7"})
        group = scene_suggest.edit(scene, self.RIG, grouping="By group")
        self.assertEqual(set(group.parts[0]["names"]), {"H4", "H5", "H6", "H7"})
        calm = scene_suggest.edit(scene, self.RIG, movement=0, colour_motion=0, fade=9, intensity=20, colours=["#112233", "#112233"])
        self.assertEqual((calm.effects, calm.parts, calm.look["fade"], calm.look["intensity"]), ([], [], 9.0, 20.0))
        for bad in ({"movement": 9}, {"grouping": "x"}, {"colours": ["red"]}, {"fade": 500}, {"position": "Moon"}, {"channel": 3}):
            with self.assertRaises(ProposalError, msg=bad):
                scene_suggest.edit(scene, self.RIG, **bad)


class LayoutTests(unittest.TestCase):
    def sample(self):
        return {"photos": [{"name": "Front", "view": "Front", "path": "/a/b.jpg", "size": [1600, 1000],
                            "corners": [[1, 2], [3, 4]], "heights": []}],
                "zones": [{"name": "Pulpit", "kind": "Pulpit", "x": 6, "y": 2, "width": 2, "depth": 1.5, "height": 1.6,
                           "fixtures": ["Head 1", "Gone"]}],
                "angles": {"Head 1": [6, 40], "Gone": [5, 5]}, "render": {"haze": .5, "room": .1, "quality": "Best"}}

    def test_a_show_keeps_the_layout_and_an_older_reader_opens_it(self):
        import json
        import studio_layout
        from enterprise_pool import EnterprisePatch
        from patch_engine import Fixture
        from show_project import load_show, save_show
        patch = EnterprisePatch()
        patch.add(Fixture("Head 1", 1, 1, 1, {"Dimmer": 1}))
        folder = tempfile.mkdtemp(prefix="pulse-studio-show-")
        with_studio, without = os.path.join(folder, "a.json"), os.path.join(folder, "b.json")
        save_show(with_studio, patch, {}, stage_dimensions=DIMS, studio=self.sample())
        save_show(without, patch, {}, stage_dimensions=DIMS)
        kept = studio_layout.load(with_studio, DIMS, patch.fixtures)
        self.assertEqual(kept["zones"][0]["fixtures"], ["Head 1"])         # the removed fixture is forgotten
        self.assertEqual(kept["angles"], {"Head 1": [6.0, 40.0]})
        self.assertEqual(kept["photos"][0]["corners"], [(1.0, 2.0), (3.0, 4.0)])
        read = lambda path: json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        data = read(with_studio)
        del data["stage"]["studio"]
        self.assertEqual(data, read(without))                   # nothing else in the file differs
        load_show(with_studio)

    def test_damaged_studio_data_never_stops_a_show(self):
        import studio_layout
        for damage in ({"photos": "x"}, {"zones": [{"name": "a"}]}, {"photos": [{}]}, [], {"render": {"quality": "Ultra"}}):
            self.assertEqual(studio_layout.read({"studio": damage}, DIMS, {}), studio_layout.empty())
        self.assertIsNone(studio_layout.for_saving({"zones": [{}]}, DIMS, {}))
        smaller = studio_layout.for_saving(self.sample(), (4.0, 1.0, 1.0), {"Head 1": 1})
        self.assertEqual((smaller["zones"][0]["x"], smaller["zones"][0]["height"]), (4.0, 1.0))

    def test_a_renamed_light_keeps_its_zone(self):
        import studio_layout
        data = studio_layout.validate(self.sample(), DIMS, {"Head 1": 1})
        studio_layout.rename(data, "Head 1", "Left")
        self.assertEqual((data["zones"][0]["fixtures"], data["angles"]), (["Left"], {"Left": [6.0, 40.0]}))


class TwoPhotoTests(unittest.TestCase):
    def test_two_photos_give_the_height_one_cannot(self):
        from photo_stage import triangulate
        see1, one = photograph((0, 14))
        see2, two = photograph((50, 25))
        (x, y, z), error = triangulate([(one, *see1((3, 6, 4.2))), (two, *see2((3, 6, 4.2)))])
        self.assertLess(math.dist((x, y, z), (3, 6, 4.2)), .02)
        with self.assertRaises(PhotoError):                                # different lights: refused, not averaged
            triangulate([(one, *see1((3, 6, 4.2))), (two, *see2((9, 2, 1)))])
        with self.assertRaises(PhotoError):
            triangulate([(one, 1, 1)])


try:
    import numpy as np
    import PIL                                    # noqa: F401
    import stage_render
except ImportError:
    np = None


@unittest.skipIf(np is None, "needs numpy and Pillow")
class RenderTests(unittest.TestCase):
    def view(self, orbit=(0, 30), step=2):
        camera = Camera(DIMS, 800, 500, orbit)
        see = lambda *p: (camera.project(p) or (None, None))[:2]
        return see, stage_render.View(stage_render.camera_matrix(see), 800, 500, DIMS, step)

    def test_every_pixel_knows_its_place_from_any_side(self):
        for orbit in ((0, 14), (60, 20), (-120, 30), (180, 14), (0, 60)):
            see, view = self.view(orbit, 1)
            for point in ((3, 2, 0), (9, 6, 0)):
                u, v = see(*point)
                self.assertLess(np.linalg.norm(view.points[int(v), int(u)] - point), .12, orbit)

    def test_a_pool_lies_where_the_light_points_and_grows_with_its_angle(self):
        see, view = self.view()
        plain = np.full((view.h, view.w, 3), .5, "f4")
        areas = []
        for angle in (8, 16, 32):
            picture = stage_render.render(view, plain, [stage_render.beam((4, 5, 4.5), (7, 2, 0), (255, 255, 255), 1, angle, DIMS)],
                                          haze=0, room=0).astype(float).sum(-1)
            y, x = np.unravel_index(picture.argmax(), picture.shape)
            self.assertLess(math.dist(view.points[y, x][:2], (7, 2)), .8)      # brightest a little towards the lamp: it is nearer
            areas.append((picture > picture.max() * .5).sum())
        self.assertTrue(areas[0] < areas[1] < areas[2], areas)

    def test_crossing_beams_mix_like_light(self):
        see, view = self.view()
        plain = np.full((view.h, view.w, 3), .5, "f4")
        red = stage_render.beam((4, 5, 4), (6, 3, 0), (255, 0, 0), .5, 20, DIMS)
        green = stage_render.beam((8, 5, 4), (6, 3, 0), (0, 255, 0), .5, 20, DIMS)
        draw = lambda *beams: stage_render.render(view, plain, beams, haze=.3, room=0)
        u, v = (int(c / 2) for c in see(6, 3, 0))
        both = draw(red, green)[v, u]
        self.assertGreater(min(both[0], both[1]), 60)
        self.assertLess(both[2], 5)
        self.assertEqual(draw(red)[v, u][1], 0)
        self.assertEqual(draw().max(), 0)

    def test_haze_shows_the_beam_and_none_hides_it(self):
        see, view = self.view((0, 14))
        plain = view.stage_albedo()
        light = [stage_render.beam((6, 6, 4.5), (6, 2, 0), (255, 255, 255), 1, 12, DIMS)]
        u, v = (int(c / 2) for c in see(6, 4.4, 2.7))
        values = [int(stage_render.render(view, plain, light, haze=h, room=0)[v, u].max()) for h in (0, .3, 1)]
        self.assertTrue(values[0] < values[1] < values[2], values)

    def test_bright_spots_finds_lamps_and_not_a_window(self):
        from fixture_finder import bright_spots
        picture = np.full((500, 900, 3), 40, "u1")
        yy, xx = np.mgrid[:500, :900]
        lamps = [(100 + 100 * i, 90) for i in range(8)]
        for x, y in lamps:
            picture[(xx - x) ** 2 + (yy - y) ** 2 < 30] = 250
        picture[200:380, 600:820] = 240                                        # a window
        found = bright_spots(picture)
        for lamp in lamps:
            self.assertTrue(any(math.dist(lamp, (f["x"], f["y"])) < 3 for f in found), lamp)
        self.assertFalse(any(610 < f["x"] < 810 and 210 < f["y"] < 370 for f in found))
        self.assertTrue(all(0 < f["confidence"] < 1 for f in found))

    def test_library_match_is_a_likeness_of_names(self):
        from fixture_finder import match_library
        profiles = [{"manufacturer": "Chauvet", "model": "Intimidator Spot 260"}, {"manufacturer": "Martin", "model": "MAC Aura"}]
        self.assertEqual(match_library("martin mac aura", profiles)[0], (1.0, "Martin MAC Aura"))
        self.assertEqual(match_library("", profiles), [])
        self.assertEqual(match_library("zzz qqq", profiles), [])


def pretend_claude(reply, status=200, stop="end_turn"):
    """A local stand-in for the online service: checks what we send and answers with ``reply``. Says nothing about accuracy."""
    import http.server
    import json
    import threading
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            body = json.dumps({"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
                               "content": [{"type": "text", "text": reply if isinstance(reply, str) else json.dumps(reply)}],
                               "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}
                              if status == 200 else {"type": "error", "error": {"type": "authentication_error", "message": "no"}}).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass
    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


try:
    import anthropic                              # noqa: F401
except ImportError:
    anthropic = None


@unittest.skipIf(np is None or anthropic is None, "needs the optional AI packages")
class ModelConnectionTests(unittest.TestCase):
    def serve(self, *args, **kwargs):
        server, seen = pretend_claude(*args, **kwargs)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}", seen

    def test_a_photo_goes_out_at_a_known_size_without_camera_data_and_boxes_come_back_to_scale(self):
        import base64
        import io
        import studio_ai
        from PIL import Image
        picture = Image.new("RGB", (5000, 3000), (30, 30, 40))
        width, height = studio_ai.sent_size(5000, 3000)
        item = {"kind": "moving head", "left": width / 2, "top": 0, "right": width / 2 + 50, "bottom": 60, "confidence": 140,
                "model_guess": "", "why": "x"}
        url, seen = self.serve({"items": [item, {**item, "kind": "laser cannon"}, {**item, "right": item["left"]}]})
        found, model = studio_ai.see(picture, "test-key", url)
        self.assertEqual((len(found), model), (1, "claude-opus-5-6"))
        self.assertAlmostEqual(found[0]["left"], 2500, delta=3)
        self.assertEqual(found[0]["confidence"], 1.0)
        sent = Image.open(io.BytesIO(base64.b64decode(seen[0]["messages"][0]["content"][0]["source"]["data"])))
        self.assertEqual((sent.size, len(sent.getexif())), ((width, height), 0))

    def test_failures_are_told_in_words(self):
        import studio_ai
        for kwargs, words in (({"status": 401}, "did not accept"), ({"stop": "refusal"}, "no usable answer")):
            url, _seen = self.serve({"scenes": []}, **kwargs)
            with self.assertRaisesRegex(studio_ai.AIError, words):
                studio_ai.scenes("x", [], [8], "test-key", url)
        with self.assertRaisesRegex(studio_ai.AIError, "No connection"):
            studio_ai.scenes("x", [], [8], "test-key", "http://127.0.0.1:9")
        with self.assertRaisesRegex(studio_ai.AIError, "Add a Claude API key"):
            studio_ai.scenes("x", [], [8], "")

    def test_a_models_scene_passes_the_same_checks_as_any_other(self):
        import scene_suggest
        import studio_ai
        good = {"name": "Calm", "colours": ["#102030", "#405060"], "intensity": 900, "movement": 1, "colour_motion": 0,
                "breathing": True, "fade": 4, "symmetry": True, "grouping": "Every other light", "keep_zone": "Moon",
                "keep_colour": "", "keep_intensity": 90, "why": "Soft"}
        url, seen = self.serve({"scenes": [good, {**good, "colours": ["red"]}, {**good, "keep_zone": "Pulpit"}]})
        recipes, model = studio_ai.scenes("calm", ["Pulpit"], [4, 4], "test-key", url)
        self.assertNotIn("H3", str(seen))                                    # no fixture names leave
        scene = scene_suggest.cook(recipes[0][0], AssistantTests.RIG, [recipes[0][1]], model)
        self.assertEqual((scene.look["intensity"], scene.source, scene.recipe["keep"]), (100.0, "claude-opus-5-6", None))
        with self.assertRaises(ProposalError):
            scene_suggest.cook(recipes[1][0], AssistantTests.RIG)
        self.assertEqual(scene_suggest.cook(recipes[2][0], AssistantTests.RIG).still, ["H3", "H4"])

    def test_hidden_people_cannot_be_recognised(self):
        import studio_ai
        from PIL import Image
        noise = Image.fromarray(np.random.default_rng(1).integers(0, 255, (200, 200, 3), "u1"))
        hidden = np.asarray(studio_ai.hide(noise, [{"left": 50, "top": 50, "right": 150, "bottom": 150}]), float)
        self.assertLess(hidden[60:140, 60:140].std(), 25)
        self.assertGreater(hidden[:30, :30].std(), 60)


@unittest.skipIf(np is None, "needs numpy and Pillow")
class StudioWindowTests(unittest.TestCase):
    """The window itself, on a photo whose truth is known (the visualizer's own camera)."""

    @classmethod
    def setUpClass(cls):
        cls.root, cls.app = the_console()
        cls.app.stage_dims = DIMS
        cls.folder = tempfile.mkdtemp(prefix="pulse-studio-photo-")
        cls.photo = os.path.join(cls.folder, "stage.png")
        from PIL import Image
        Image.new("RGB", (1600, 1000), (60, 70, 85)).save(cls.photo)

    def setUp(self):
        import stage_studio
        import studio_layout
        for store in (self.app.cues, self.app.positions, self.app.mounts):
            store.clear()
        self.app.history.undo_stack.clear()
        self.app.studio_layout = studio_layout.empty()
        self.studio = stage_studio.open_studio(self.app)
        self.addCleanup(lambda: self.app.stage_studio and self.studio.close())
        self.wait(lambda: self.studio.panes[0].w > 100)
        self.open(self.photo)
        camera = Camera(DIMS, 1600, 1000, (10, 20))
        self.see = lambda p: camera.project(p)[:2]
        self.studio.height.set("4")

    def wait(self, ready, seconds=20):
        import time
        end = time.monotonic() + seconds
        while not ready():
            self.assertLess(time.monotonic(), end, "nothing happened: " + self.studio.status.cget("text"))
            self.root.update()
            time.sleep(.01)

    def open(self, path):
        count = len(self.app.studio_layout["photos"])
        self.studio.add_photo(path)
        self.wait(lambda: len(self.app.studio_layout["photos"]) > count)
        self.root.update()

    def click(self, point):
        u, v = self.see(point)
        pane = self.studio.panes[0]
        k = pane.w / 1600
        self.studio.press(tk_event(pane.x + u * k, pane.y + v * k))
        self.studio.release()

    def measured(self):
        for corner in CORNERS:
            self.click(corner)
        for end in ((0, 8, 4), (12, 8, 4)):
            self.click(end)
        self.assertIsNotNone(self.studio.stage, self.studio.status.cget("text"))

    def test_marks_measure_the_photo_and_stay_with_the_show(self):
        import stage_studio
        self.measured()
        self.assertLess(self.studio.stage.error, 1)
        self.studio.close()
        self.studio = stage_studio.open_studio(self.app)
        self.assertIsNotNone(self.studio.stage)
        folder = tempfile.mkdtemp(prefix="pulse-studio-saved-")
        path = os.path.join(folder, "show.json")
        self.app.write_project(path)
        import studio_layout
        self.assertEqual(len(studio_layout.load(path, DIMS, self.app.patch.fixtures)["photos"][0]["corners"]), 4)

    def test_lights_marked_in_the_photo_are_placed_all_or_none_and_can_be_put_back(self):
        self.measured()
        self.studio.set_mode("lights")
        for x in (9, 3):
            self.click((x, 7, 4))
        self.studio.use_found()
        self.assertEqual([p.name for p in self.studio.places], ["Head 1", "Head 2"])
        levels = {n: dict(v) for n, v in self.app.patch.levels.items()}
        self.studio.places[1].inside = False
        self.studio.accept_places()
        self.assertEqual(self.app.positions, {})                 # one was refused: none was placed
        self.studio.places[1].inside = True
        self.studio.rename_place(0, "Head 2")                    # swap the guess
        self.studio.accept_places()
        self.assertAlmostEqual(self.app.positions["Head 2"][0], 3 / 12, places=2)
        self.assertAlmostEqual(self.app.positions["Head 1"][0], 9 / 12, places=2)
        self.assertEqual({n: dict(v) for n, v in self.app.patch.levels.items()}, levels)
        self.studio.undo_places()
        self.assertEqual((self.app.positions, self.app.mounts), ({}, {}))

    def test_playing_a_scene_here_never_touches_the_console(self):
        class On:
            running = True
        self.measured()
        before = self.app.programmer_state()
        saved, self.app.live_output = getattr(self.app, "live_output", None), On()     # even while output is on
        try:
            self.studio.brief.set("fast praise")
            self.studio.suggest()
            pane = self.studio.panes[0]
            looks = [pane.player.frame(t / 10) for t in range(40)]
            self.assertGreater(len({frame["Head 1"][0] for frame in looks}), 3)          # colours move
            self.assertGreater(max(abs(f["Head 1"][2]) + abs(f["Head 1"][3]) for f in looks), .05)
            pane.image = None
            self.wait(lambda: pane.image is not None)                                    # drawn by the other process
            self.studio.toggle_compare()
            self.wait(lambda: self.studio.panes[1].image is not None)
            self.assertEqual(self.app.programmer_state(), before)
            self.studio.add(self.studio.scenes[0])
            self.assertEqual(self.app.cues, {})                  # refused: output is on
            self.assertIn("output off", self.studio.message_text.get())
        finally:
            self.app.live_output = saved

    def test_an_edited_scene_becomes_a_cue_and_undo_takes_it_away(self):
        self.assertIn("front left corner", self.studio.status.cget("text"))
        self.studio.brief.set("scripture reading")
        self.studio.suggest()
        self.assertIn("not marked yet", self.studio.status.cget("text"))
        self.studio.show_step("Photos")
        self.assertEqual(self.studio.mode, "corners")            # marking goes on where it stopped
        scene = self.studio.change(self.studio.scenes[0], intensity=75.0)
        self.studio.add(scene)
        self.assertEqual(list(self.app.cues), [(1, 0)], self.studio.message_text.get())
        self.assertEqual(self.app.cues[(1, 0)]["Head 1"]["Dimmer"], round(75 * 2.55))
        self.app.restore_programmer(self.app.history.undo(self.app.programmer_state()))
        self.assertEqual(self.app.cues, {})

    def test_the_pastor_stays_lit_while_the_rest_dims(self):
        self.measured()
        self.studio.zone_kind.set("Pulpit")
        self.studio.set_mode("zone")
        self.click((6, 2, 0))
        zone = self.app.studio_layout["zones"][0]
        self.assertLess(math.dist((zone["x"], zone["y"]), (6, 2)), .1)
        self.studio.brief.set("Keep the pastor illuminated while dimming the rest of the stage")
        self.studio.suggest()
        self.assertIn("No lights are chosen", self.studio.message_text.get())
        zone["fixtures"] = ["Head 2"]
        self.studio.suggest()
        self.studio.add(self.studio.scenes[0])
        cue = self.app.cues[(1, 0)]
        self.assertGreater(cue["Head 2"]["Dimmer"], 235)
        self.assertLess(cue["Head 1"]["Dimmer"], 50)
        self.assertEqual({k: v for k, v in cue["Head 1"].items() if k in ("Pan", "Tilt", "Reset")}, {"Pan": 99, "Tilt": 88, "Reset": 0})

    def test_the_stage_from_every_side_and_nothing_is_drawn_twice(self):
        import stage_studio
        for _name, orbit, zoom in stage_studio.VIEWPOINTS:
            self.studio.panes[0].image = None
            self.studio.look_from(orbit, zoom)
            self.wait(lambda: self.studio.panes[0].image is not None)
        self.wait(lambda: not self.studio.worker.waiting)
        asked = self.studio.worker.next_id
        for _ in range(20):
            self.root.update()
            self.studio.draw()
        self.assertEqual(self.studio.worker.next_id, asked)       # a still stage costs nothing

    def test_a_stopped_picture_process_is_told_and_harms_nothing(self):
        self.studio.worker.process.kill()                          # the worker this test started
        self.studio.worker.process.wait(5)
        self.studio.redraw()
        self.wait(lambda: "stopped" in self.studio.status.cget("text"))
        self.assertTrue(self.app.patch.fixtures)

    def test_a_file_that_is_not_a_photo_is_refused_in_words(self):
        path = os.path.join(self.folder, "notes.jpg")
        with open(path, "w") as out:
            out.write("not a photo")
        with unittest.mock.patch("stage_studio.messagebox.showerror") as shown:
            self.studio.add_photo(path)
            self.wait(lambda: shown.called)
        self.assertEqual(len(self.app.studio_layout["photos"]), 1)

    def test_no_photo_is_sent_without_a_key_or_against_the_operators_will(self):
        self.measured()
        sent = []
        self.studio.worker.ask = lambda op, *_a, **_k: sent.append(op)
        with unittest.mock.patch.object(self.studio, "key", return_value=""):
            self.studio.find_with_claude()
            self.studio.suggest_with_claude()
        with unittest.mock.patch.object(self.studio, "key", return_value="k"), \
                unittest.mock.patch("stage_studio.messagebox.askyesno", return_value=False) as asked:
            self.studio.find_with_claude()
        asked.assert_called_once()
        self.assertFalse({"see", "scenes"} & set(sent))


def tk_event(x, y):
    import types
    return types.SimpleNamespace(x=x, y=y)


if __name__ == "__main__":
    unittest.main()
