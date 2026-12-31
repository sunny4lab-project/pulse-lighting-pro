"""Phase 6, first slice: measuring a stage in a photo, and suggestions that never touch the show or the output by themselves."""
import math
import os
import pathlib
import tempfile
import tkinter as tk
import unittest
import unittest.mock
from tk_pump import pump

os.environ.setdefault("XDG_CONFIG_HOME", tempfile.mkdtemp(prefix="pulse-studio-"))
os.environ.setdefault("LOCALAPPDATA", os.environ["XDG_CONFIG_HOME"])
os.environ["PULSE_STUDIO_NO_KEY"] = "1"            # never the owner's own key: no test can ask Claude for real, or cost anything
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
                                                    "Scripture reading", "Offering", "Altar call", "Closing", "Deep worship",
                                                    "Conference", "Special celebration",
                                                    "Pre-service", "Post-service", "Opening prayer", "Closing prayer", "Announcements",
                                                    "Concert opener", "Concert song", "Concert ballad", "Theatre day", "Theatre evening",
                                                    "Theatre night", "Curtain call"})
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


class SequenceTests(unittest.TestCase):
    RIG = {"order": [f"H{i}" for i in range(8)], "groups": {"A": ["H0", "H1", "H2", "H3"], "B": ["H4", "H5", "H6", "H7"]}, "zones": {},
           "placed": 8, "positions": [], "room": {f"H{i}": 60.0 for i in range(8)}, "unproven": []}

    def test_every_part_makes_a_sequence_that_passes_the_checks(self):
        import scene_sequences
        import scene_suggest
        for part in scene_suggest.PARTS:
            scene = scene_suggest.generate(part, self.RIG)[0]
            steps = scene_sequences.sequence(scene, self.RIG)
            self.assertGreaterEqual(len(steps), 3)
            self.assertEqual(len({s.look["name"] for s, _t in steps}), len(steps))
            self.assertGreater(len({s.look["intensity"] for s, _t in steps}), 1, part)
            for step, seconds in steps:
                step.checked()
                self.assertGreater(seconds, 0)
                self.assertLessEqual(step.recipe["movement"], scene.recipe["movement"])

    def test_only_the_side_asked_for_is_made_again(self):
        import scene_sequences
        import scene_suggest
        may = {"Colours": {"colours", "grouping"}, "Movement": {"movement", "colour_motion", "breathing"}, "Brightness": {"intensity"}}
        for part in scene_suggest.PARTS:
            for scene in scene_suggest.generate(part, self.RIG):
                for aspect, keys in may.items():
                    for turn in range(6):
                        new = scene_sequences.vary(scene, self.RIG, aspect, turn)
                        changed = {k for k in new.recipe if new.recipe[k] != scene.recipe[k]}
                        self.assertTrue(changed and changed <= keys, (part, aspect, changed))

    def test_a_change_in_words_says_what_it_did_or_what_it_knows(self):
        import scene_sequences
        import scene_suggest
        scene = scene_suggest.generate("Worship", self.RIG)[0]
        new = scene_sequences.adjust(scene, "a bit warmer and much dimmer", self.RIG)
        self.assertLess(new.look["intensity"], scene.look["intensity"])
        self.assertGreater(int(new.look["colour"][1:3], 16), int(scene.look["colour"][1:3], 16))
        self.assertIn("dimmer, warmer", new.reasons[-1])
        with self.assertRaisesRegex(ProposalError, "The word rules know"):
            scene_sequences.adjust(scene, "like a sunset over Lagos", self.RIG)

    def test_movement_stays_inside_what_each_head_may_do(self):
        import scene_suggest
        wave = lambda s: next((e for e in s.effects if e["shape"] == "Wave"), None)
        free = scene_suggest.generate("Fast praise", self.RIG)[0]
        self.assertEqual(wave(free)["depth"], 22.0)
        tight = scene_suggest.generate("Fast praise", {**self.RIG, "room": {**self.RIG["room"], "H2": 9.0, "H5": 0.0}})[0]
        self.assertEqual(wave(tight)["depth"], 9.0)
        self.assertEqual(tight.fixed, ["H5"])
        unproven = scene_suggest.generate("Fast praise", {**self.RIG, "unproven": ["H1"]})[0]
        self.assertEqual(wave(unproven)["depth"], scene_suggest.UNPROVEN)
        self.assertIn("no calibration", " ".join(unproven.reasons))
        stuck = scene_suggest.generate("Fast praise", {**self.RIG, "room": {n: 0.0 for n in self.RIG["room"]}})[0]
        self.assertIsNone(wave(stuck))
        limits = {"Pan": (0, 65535), "Tilt": (30000, 40000)}
        self.assertLess(scene_suggest.room_to_move({"Pan": 128, "Tilt": 128}, limits), 25)

    def test_the_review_warns_about_faces_cameras_and_the_front_rows(self):
        import scene_review
        import scene_suggest
        lamp = {"known": True, "angle": 18.0, "placed": True, "colour": True, "dimmer": True, "white": True, "moves": True, "calibrated": True}
        known = {f"H{i}": {**lamp, "origin": (i + .5, 6, 4), "target": (6, 3, 1.6) if i < 4 else (i + .5, 3, 1.6)} for i in range(8)}
        zones = [{"name": "Pulpit", "kind": "Pulpit", "x": 6, "y": 3, "width": 1, "depth": 1, "height": 1.6, "fixtures": ["H0", "H1", "H2", "H3"]}]
        said = lambda scene, colour: " | ".join(f"{w}: {t}" for w, t in
                                                scene_review.review(scene, known, zones, {n: (colour, 1.0) for n in known}))
        blue = said(scene_suggest.generate("Sermon", self.RIG)[0], (20, 30, 255))
        self.assertIn("warn: Pulpit: strongly blue light on faces", blue)
        white = said(scene_suggest.generate("Sermon", self.RIG)[0], (255, 242, 224))
        self.assertIn("good: Pulpit: near-white light on faces", white)
        fast = said(scene_suggest.generate("Fast praise", self.RIG)[0], (255, 255, 255))
        self.assertIn("front rows", fast)
        self.assertIn("The two colours are", fast)


class AccountTests(unittest.TestCase):
    """What Claude costs, the limit, answers kept, and the key. No network."""

    def setUp(self):
        import ai_costs
        self.folder, self.now = tempfile.mkdtemp(prefix="pulse-account-"), 1798000000.0
        self.costs, self.account = ai_costs, ai_costs.Account(self.folder, lambda: self.now)

    def test_a_request_counts_in_full_until_its_cost_is_known(self):
        worst = self.costs.most("photo", 4784)
        number = self.account.begin("Photo", worst)
        self.assertAlmostEqual(self.account.spent()["day"], worst, places=5)
        paid = self.account.finish(number, [{"model": "claude-opus-5-6", "sent": 6000, "answered": 3000}])
        self.assertAlmostEqual(paid, .084)
        self.assertAlmostEqual(self.costs.Account(self.folder, lambda: self.now).spent()["month"], .084)
        lost = self.account.begin("Photo", worst)
        self.account.finish(lost, None, certain=False)
        self.assertAlmostEqual(self.account.spent()["month"], .084 + worst, places=5)
        free = self.account.begin("Photo", worst)
        self.account.finish(free, None, certain=True)
        self.assertAlmostEqual(self.account.spent()["month"], .084 + worst, places=5)
        self.assertLess(self.costs.usual("photo", 4784), worst)
        self.assertEqual(self.costs.cost([{"model": "unknown", "sent": 1_000_000, "answered": 0}]), self.costs.DEAREST[0])

    def test_nothing_can_pass_the_limits(self):
        self.account.set_limits(month=1.0, day=.5)
        asked = 0
        for day in range(4):
            for _ in range(5):
                try:
                    number = self.account.begin("x", .2)
                    self.account.finish(number, None, certain=False)
                    asked += 1
                except self.costs.LimitReached:
                    pass
            self.assertLessEqual(self.account.spent()["day"], .5)
            self.now += 86400
        self.assertEqual(asked, 5)
        self.assertEqual(self.account.left(), 0)
        self.now += 35 * 86400
        self.assertEqual(self.account.spent()["month"], 0)
        for bad in ({"month": -1, "day": 0}, {"month": 1, "day": 2}, {"month": float("nan"), "day": 0}, {"month": 1e9, "day": 1}):
            with self.assertRaises(ValueError):
                self.account.set_limits(**bad)

    def test_two_programs_at_once_share_one_limit(self):
        import threading
        self.account.set_limits(month=1.0, day=1.0)
        done = []

        def ask():
            try:
                self.account.begin("x", .3)
                done.append(1)
            except self.costs.LimitReached:
                pass
        threads = [threading.Thread(target=ask) for _ in range(12)]
        [t.start() for t in threads], [t.join() for t in threads]
        self.assertEqual(len(done), 3)

    def test_an_account_that_cannot_be_trusted_asks_nothing(self):
        self.account.begin("x", .1)
        with open(self.account.path, "a") as out:
            out.write('{"id": "cut off by a cra')
        self.assertAlmostEqual(self.account.spent()["month"], .1)          # the last line, broken by a crash
        self.account.begin("y", .1)
        with self.assertRaisesRegex(self.costs.LimitReached, "damaged"):   # now it is in the middle: something else is wrong
            self.account.begin("z", .1)
        self.account.reset_damaged()
        with self.assertRaisesRegex(self.costs.LimitReached, "pass your limit"):
            self.account.begin("z", .1)
        with open(self.account.limits_path, "w") as out:
            out.write("{")
        self.assertEqual(self.account.limits, {"month": 0.0, "day": 0.0})

    def test_answers_are_kept_by_question_and_only_the_operator_approves(self):
        import ai_answers
        answers, mark = ai_answers.Answers(self.folder), ai_answers.fingerprint("a", b"picture")
        self.assertNotEqual(ai_answers.fingerprint("ab", "c"), ai_answers.fingerprint("a", "bc"))
        self.assertIsNone(answers.get(mark))
        answers.put(mark, "photo", "Stage", "m", [{"kind": "light"}])
        self.assertFalse(answers.get(mark)["checked"])
        self.assertEqual(answers.all("photo", True), [])
        answers.approve(mark, [])
        self.assertEqual((answers.get(mark)["checked"], answers.get(mark)["content"]), (True, []))
        with self.assertRaises(ValueError):
            answers.forget("../../etc/passwd")
        with open(os.path.join(answers.folder, mark + ".json"), "w") as out:
            out.write("[")
        self.assertIsNone(answers.get(mark))

    def test_the_key_never_stands_in_a_command_or_a_file(self):
        import studio_key
        import types
        seen, vault = [], {}

        def run(command, input=None, **_more):
            seen.append(command)
            if input:
                vault["key"] = input.split(" -w ")[1].split()[0]
            return types.SimpleNamespace(returncode=0, stdout=vault.get("key", ""))
        with unittest.mock.patch.dict(os.environ):
            os.environ.pop("PULSE_STUDIO_NO_KEY")
            store = studio_key.KeyStore("darwin", run)
            self.assertTrue(store.save(" sk-ant-secret\n"))
            self.assertEqual(studio_key.KeyStore("darwin", run).load(), "sk-ant-secret")
        import base64
        self.assertNotIn(base64.b64encode(b"sk-ant-secret").decode(), str(seen))
        self.assertNotIn("sk-ant-secret", str(seen))
        for bad in ("", "two words", "é"):
            with self.assertRaises(ValueError):
                store.save(bad)
        none = studio_key.KeyStore("none")
        self.assertFalse(none.save("sk-ant-secret"))                    # no store: only until the program closes
        self.assertEqual((none.load(), studio_key.KeyStore("none").load()), ("sk-ant-secret", ""))

    @unittest.skipUnless(os.name == "nt", "Windows Credential Manager")
    def test_windows_credential_manager_keeps_and_forgets(self):
        import studio_key
        with unittest.mock.patch.dict(os.environ), unittest.mock.patch.object(studio_key, "SERVICE", "Pulse Stage Studio test"):
            os.environ.pop("PULSE_STUDIO_NO_KEY")
            store = studio_key.KeyStore()
            try:
                self.assertTrue(store.save("sk-ant-secret"))
                self.assertEqual(studio_key.KeyStore()._stored(), "sk-ant-secret")
            finally:
                store.delete()
            self.assertEqual(studio_key.KeyStore()._stored(), "")

    def test_the_online_part_knows_nothing_of_the_output(self):
        """Read from the code: neither the model's side nor its process can reach the show, the DMX thread or an interface."""
        import ast
        allowed = {"studio_ai", "studio_worker", "stage_render", "stage_gpu", "fixture_finder", "photo_lens", "ai_answers", "stage3d", "song_file"}
        here = pathlib.Path(__file__).parent
        ours = {p.stem for p in here.glob("*.py")}
        for name in ("studio_ai", "studio_worker", "ai_costs", "ai_answers"):
            tree = ast.parse((here / f"{name}.py").read_text(encoding="utf-8"))
            used = {n.name.split(".")[0] for t in ast.walk(tree) if isinstance(t, ast.Import) for n in t.names}
            used |= {t.module.split(".")[0] for t in ast.walk(tree) if isinstance(t, ast.ImportFrom) and t.module}
            self.assertLessEqual(used & ours, allowed, name)


class LensAndPartsTests(unittest.TestCase):
    def test_a_bent_edge_gives_the_bend_and_marks_move_both_ways(self):
        import photo_lens
        for bend in (.18, -.07):
            edge = [photo_lens.original((x, 140 + .05 * x), SIZE, bend) for x in (80, 500, 900, 1500)]
            found, before, after = photo_lens.measure_bend(edge, SIZE)
            self.assertAlmostEqual(found, bend, places=2)
            self.assertLess(after, .5)
            for point in ((0, 0), (800, 500), (1599, 20)):
                self.assertLess(math.dist(photo_lens.straight(photo_lens.original(point, SIZE, bend), SIZE, bend), point), .01)
        with self.assertRaises(ValueError):
            photo_lens.measure_bend([(1, 1), (2, 2)], SIZE)
        with self.assertRaises(ValueError):
            photo_lens.measure_bend([(1, 1), (2, 2), (9, 9)], SIZE)

    def test_a_wall_is_measured_and_parts_say_that_they_are_estimates(self):
        import studio_structures as parts
        see, photo = photograph()
        self.assertLess(math.dist(photo.on_wall(*see((4, 8, 3)), 1, 8), (4, 8, 3)), .02)
        a, b = see((3, 8, 4)), see((9, 8, 1))
        wall = parts.from_box(photo, "LED wall", (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))
        self.assertEqual(wall["basis"], parts.ESTIMATED)
        self.assertLess(abs(wall["from"][0] - 3) + abs(wall["to"][0] - 9), 1.2)
        one, two = see((1, 6, 4)), see((11, 6, 4))
        truss = parts.from_box(photo, "Truss", (one[0], min(one[1], two[1]), two[0], max(one[1], two[1])), 4, [*one, *two])
        self.assertLess(math.dist(truss["from"], (1, 6, 4)) + math.dist(truss["to"], (11, 6, 4)), .1)
        kept = parts.checked({**truss, "name": "Back truss"}, DIMS)
        self.assertIn("estimated ±", parts.size_words(kept))
        self.assertIn("measured by you", parts.size_words({**kept, "basis": parts.MEASURED}))
        with self.assertRaisesRegex(ValueError, "needs its height"):
            parts.from_box(photo, "Truss", (1, 1, 50, 50))
        for bad in ({"basis": "certain"}, {"from": [0, 0, 99]}, {"to": [1, 2]}, {"kind": "Ship"}):
            with self.assertRaises(ValueError):
                parts.checked({**kept, **bad}, DIMS)

    def test_a_finder_is_scored_against_what_the_operator_says(self):
        from fixture_finder import score
        truth = [{"kind": "light", "x": x, "y": 10} for x in (100, 200, 300, 400)]
        found = [{"kind": "moving head", "x": 103, "y": 12}, {"kind": "light", "x": 201, "y": 9}, {"kind": "light", "x": 202, "y": 9},
                 {"kind": "column", "x": 300, "y": 10}]
        result = score(found, truth, 15)
        self.assertEqual((result["right"], result["wrong"], result["missed"]), (2, 2, 2))
        self.assertEqual((result["precision"], result["recall"]), (.5, .5))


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

    def test_the_length_of_a_bar_is_kept_renamed_and_checked(self):
        import studio_layout
        data = studio_layout.validate({**self.sample(), "lengths": {"Head 1": 2, "Gone": 1}}, DIMS, {"Head 1": 1})
        self.assertEqual(data["lengths"], {"Head 1": 2.0})
        self.assertEqual(studio_layout.validate(self.sample(), DIMS, {"Head 1": 1})["lengths"], {})      # a show from before
        self.assertFalse(studio_layout.is_empty({"lengths": {"Head 1": 2.0}}))
        studio_layout.rename(data, "Head 1", "Bar")
        self.assertEqual(data["lengths"], {"Bar": 2.0})
        for wrong in (0, 7, "2", float("nan"), True):
            self.assertRaises(ValueError, studio_layout.validate, {"lengths": {"Head 1": wrong}}, DIMS, {"Head 1": 1})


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

    def test_the_graphics_chip_draws_the_same_picture(self):
        try:
            import stage_gpu
            chip = stage_gpu.Renderer()
        except Exception as error:
            raise unittest.SkipTest(f"no graphics chip here: {error}")
        boxes = [{"kind": "LED wall", "from": [4, 7.9, 1], "to": [8, 8, 4]}, {"kind": "Riser", "from": [2, 5, 0], "to": [4, 6, .4]}]
        colours = ((90, 40, 255), (255, 80, 20), (255, 255, 240))
        beams = [stage_render.beam((.3 + .38 * i, 6.5, 4.2), (1 + .3 * i, 2.5, 1), colours[i % 3], .9, 8 + i % 5 * 9, DIMS) for i in range(30)]
        camera = Camera(DIMS, 480, 300, (20, 18))
        for matrix in (stage_render.camera_matrix(lambda *p: camera.project(p)[:2]), stage_render.flat_matrix("Top", DIMS, 480, 300)):
            view = stage_render.View(matrix, 480, 300, DIMS, 1, boxes=boxes)
            for air in stage_render.AIRS:
                for cover in (False, True):
                    settings = {"haze": .4, "air": air, "clock": 3.0, "cover": cover}
                    one = stage_render.render(view, view.stage_albedo(), beams, **settings).astype(int)
                    two = chip.render(view, view.stage_albedo(), beams, **settings).astype(int)
                    self.assertLessEqual(abs(one - two).max(), 3, (air, cover))

    def test_flat_views_are_true_to_scale(self):
        for kind, points in (("Top", ((0, 0, 0), (12, 0, 0), (12, 8, 0))), ("Front", ((0, 8, 0), (12, 8, 0), (12, 8, 5)))):
            m = stage_render.flat_matrix(kind, DIMS, 900, 600)
            a, b, c = (tuple((m @ [*p, 1])[:2] / (m @ [*p, 1])[2]) for p in points)
            across, up = math.dist(a, b) / 12, math.dist(b, c) / (8 if kind == "Top" else 5)
            self.assertAlmostEqual(across, up, places=3)
            self.assertLess(abs(a[1] - b[1]), .01)
            view = stage_render.View(m, 900, 600, DIMS, 2)
            place = np.array([3, 2, 0] if kind == "Top" else [3, 8, 2])
            q = m @ [*place, 1]
            u, v = (int(x / 2) for x in q[:2] / q[2])
            self.assertLess(np.linalg.norm(view.points[v, u] - place), .06)

    def test_low_fog_lies_low_and_a_riser_stands_in_front_of_the_floor(self):
        see, view = self.view((0, 14))
        light = [stage_render.beam((6, 6, 4.5), (6, 2, 0), (255, 255, 255), 1, 12, DIMS)]
        at = lambda picture, *p: int(picture[int(see(*p)[1] / 2), int(see(*p)[0] / 2)].max())
        dark = np.zeros((view.h, view.w, 3), "f4")
        even, fog = (stage_render.render(view, dark, light, haze=.3, room=0, air=a) for a in ("Even haze", "Low fog"))
        self.assertGreater(at(fog, 6, 2.4, .3), at(even, 6, 2.4, .3))
        self.assertLess(at(fog, 6, 5.4, 3.9), at(even, 6, 5.4, 3.9))
        camera = Camera(DIMS, 800, 500, (0, 14))
        boxed = stage_render.View(stage_render.camera_matrix(lambda *p: camera.project(p)[:2]), 800, 500, DIMS, 2,
                                  boxes=[{"kind": "Riser", "from": [5, 3, 0], "to": [7, 4, 1]}])
        u, v = (int(c / 2) for c in see(6, 3, .5))
        self.assertEqual(int(boxed.kind[v, u]), 10)
        self.assertLess(np.linalg.norm(boxed.points[v, u] - np.array([6, 3, .5])), .06)

    def test_edges_and_panels_finds_a_truss_and_a_bright_wall(self):
        from fixture_finder import shapes
        picture = np.full((500, 900, 3), 40, "u1")
        picture[80:84, 80:820] = picture[100:104, 80:820] = 130                  # two pipes of one truss
        picture[180:330, 300:620] = 210                                          # an LED wall
        found = shapes(picture)
        truss = next(f for f in found if f["kind"] == "truss or pipe" and abs(f["top"] - 80) < 12)
        self.assertLess(abs(truss["left"] - 80) + abs(truss["right"] - 820), 40)
        wall = next(f for f in found if f["kind"] == "LED wall or screen")
        self.assertLess(sum(abs(a - b) for a, b in zip((wall["left"], wall["top"], wall["right"], wall["bottom"]), (300, 180, 620, 330))), 40)
        self.assertEqual(shapes(np.full((300, 400, 3), 90, "u1")), [])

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
        found, model, usage = studio_ai.see(picture, "test-key", url)
        self.assertEqual(usage, [{"model": "claude-opus-5-6", "sent": 1, "answered": 1}])
        self.assertEqual((len(found), model), (1, "claude-opus-5-6"))
        self.assertAlmostEqual(found[0]["left"], 2500, delta=3)
        self.assertEqual(found[0]["confidence"], 1.0)
        sent = Image.open(io.BytesIO(base64.b64decode(seen[0]["messages"][0]["content"][0]["source"]["data"])))
        self.assertEqual((sent.size, len(sent.getexif())), ((width, height), 0))

    def test_failures_are_told_in_words(self):
        import studio_ai
        for kwargs, words in (({"status": 401}, "did not accept"), ({"stop": "refusal"}, "declined")):
            url, _seen = self.serve({"scenes": []}, **kwargs)
            with self.assertRaisesRegex(studio_ai.AIError, words):
                studio_ai.scenes("x", [], "test-key", url)
        with self.assertRaisesRegex(studio_ai.AIError, "No internet connection"):
            studio_ai.scenes("x", [], "test-key", "http://127.0.0.1:9")
        with self.assertRaisesRegex(studio_ai.AIError, "Add a Claude API key"):
            studio_ai.scenes("x", [], "")

    def test_a_models_scene_passes_the_same_checks_as_any_other(self):
        import scene_suggest
        import studio_ai
        good = {"name": "Calm", "colours": ["#102030", "#405060"], "intensity": 900, "movement": 1, "colour_motion": 0,
                "breathing": True, "fade": 4, "symmetry": True, "grouping": "Every other light", "keep_zone": "Moon",
                "keep_colour": "", "keep_intensity": 90, "why": "Soft"}
        url, seen = self.serve({"scenes": [good, {**good, "colours": ["red"]}, {**good, "keep_zone": "Pulpit"}]})
        recipes, model, _usage = studio_ai.scenes(studio_ai.scene_question("calm", ["Pulpit"], [4, 4]), ["Pulpit"], "test-key", url)
        self.assertNotIn("H3", str(seen))                                    # no fixture names leave
        scene = scene_suggest.cook(recipes[0][0], AssistantTests.RIG, [recipes[0][1]], model)
        self.assertEqual((scene.look["intensity"], scene.source, scene.recipe["keep"]), (100.0, "claude-opus-5-6", None))
        with self.assertRaises(ProposalError):
            scene_suggest.cook(recipes[1][0], AssistantTests.RIG)
        self.assertEqual(scene_suggest.cook(recipes[2][0], AssistantTests.RIG).still, ["H3", "H4"])

    def test_a_change_keeps_the_scene_in_the_question_and_the_service_can_be_asked_whether_it_works(self):
        import studio_ai
        url, _seen = self.serve({"scenes": []})
        text = studio_ai.scene_question("warmer", [], [8], "8 lights", {
            "name": "Calm", "colours": ["#102030"], "intensity": 40, "movement": 0, "colour_motion": 0, "breathing": False, "fade": 3,
            "symmetry": True, "grouping": "All together"}, "Colours")
        self.assertIn("#102030", text)
        self.assertIn("Change only its colours", text)
        self.assertIn("8 lights", text)
        self.assertEqual(studio_ai.reachable("", url), "no key")
        self.assertEqual(studio_ai.reachable("test-key", "http://127.0.0.1:9"), "no connection")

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
        self.app.cue_stack, self.app.patch.blackout = [], False
        self.app.effects.load([])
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
            pump(self.root)
            time.sleep(.01)

    def fresh(self):
        """Wait for a picture asked for after this moment, not one still on its way."""
        self.wait(lambda: not self.studio.panes[0].waiting)
        self.studio.redraw()
        self.studio.panes[0].image = None
        self.wait(lambda: self.studio.panes[0].image is not None)

    def open(self, path):
        count = len(self.app.studio_layout["photos"])
        self.studio.add_photo(path)
        self.wait(lambda: len(self.app.studio_layout["photos"]) > count)
        pump(self.root)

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
        self.studio.undo()
        self.assertEqual((self.app.positions, self.app.mounts), ({}, {}))

    def test_playing_a_scene_here_never_touches_the_console(self):
        class On:
            running, message = True, ""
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
            pump(self.root)
            self.studio.draw()
        self.assertEqual(self.studio.worker.next_id, asked)       # a still stage costs nothing

    def test_undo_and_redo_cover_marks_zones_and_cues(self):
        self.measured()
        corners = [tuple(c) for c in self.studio.photo["corners"]]
        self.studio.restart()
        self.assertIsNone(self.studio.stage)
        self.studio.undo()
        self.assertEqual([tuple(c) for c in self.studio.photo["corners"]], corners)
        self.assertIsNotNone(self.studio.stage)
        self.studio.set_mode("zone")
        self.click((6, 2, 0))
        self.studio.undo()
        self.assertEqual(self.app.studio_layout["zones"], [])
        self.studio.redo()
        self.assertEqual(len(self.app.studio_layout["zones"]), 1)
        self.studio.generate()
        self.studio.add(self.studio.scenes[0])
        self.assertEqual(len(self.app.cues), 1)
        self.studio.undo()
        self.assertEqual((self.app.cues, len(self.app.studio_layout["zones"])), ({}, 1))
        self.studio.redo()
        self.assertEqual(len(self.app.cues), 1)
        self.studio.undo()
        self.studio.redo()
        self.app.edit_show(lambda: self.app.cue_names.update({(1, 0): "Mine"}))        # the operator goes on in the console
        self.studio.undo()
        self.assertEqual(self.app.cue_names[(1, 0)], "Mine")                           # their work is not undone from here
        self.assertIn("Use its own Undo", self.studio.message_text.get())

    def test_everything_found_can_be_corrected_and_comes_back_with_the_show(self):
        import studio_layout
        self.measured()
        self.studio.show_step("Find")
        self.studio.take_in("Bright spots", [{"kind": "light", "x": x, "y": 300.0, "confidence": .5, "why": "bright"} for x in (300.0, 600.0, 900.0)])
        one, two, three = self.studio.found
        self.studio.change_item(one, kind="column")
        self.studio.drop_item(two)
        self.studio.link_item(three, "Head 3")
        self.studio.change_item(three, linked="confirmed", library="Martin MAC Aura")
        self.studio.item_kind.set("LED wall or screen")
        self.studio.set_mode("lights")
        self.click((6, 8, 3))
        self.assertEqual([i["kind"] for i in self.studio.found], ["column", "light", "LED wall or screen"])
        pane, k = self.studio.panes[0], self.studio.panes[0].w / 1600
        box = list(self.studio.found[2]["box"])
        self.studio.set_mode(None)
        self.studio.press(tk_event(pane.x + box[2] * k, pane.y + box[3] * k))            # its corner makes it larger
        self.studio.drag(tk_event(pane.x + (box[2] + 90) * k, pane.y + (box[3] + 40) * k))
        self.studio.release()
        self.assertAlmostEqual(self.studio.found[2]["box"][2], box[2] + 90, delta=3)
        self.assertIn("3 found, 2 wrong, 1 added by you", studio_layout.confidence_words(self.studio.photo)["Bright spots"])
        self.studio.take_in("Bright spots", [{"kind": "light", "x": 902.0, "y": 301.0, "confidence": .5, "why": "bright"}])
        self.assertEqual(len(self.studio.found), 3)                                      # checked items stay, doubles are left out
        self.studio.use_areas()
        self.assertEqual(self.app.studio_layout["structures"][0]["basis"], "estimated")
        self.studio.keep(self.studio.scenes[0]) if self.studio.scenes else self.studio.generate()
        self.studio.keep(self.studio.scenes[0])
        self.studio.look_from((20, 30), 1.4)
        with unittest.mock.patch("studio_scene_steps.simpledialog.askstring", return_value="Camera 2"):
            self.studio.save_view()
        path = os.path.join(tempfile.mkdtemp(prefix="pulse-studio-saved-"), "show.json")
        self.app.write_project(path)
        back = studio_layout.load(path, DIMS, self.app.patch.fixtures)
        self.assertEqual(back, studio_layout.validate(self.app.studio_layout, DIMS, self.app.patch.fixtures))
        item = back["photos"][0]["items"][1]
        self.assertEqual((item["fixture"], item["linked"], item["library"]), ("Head 3", "confirmed", "Martin MAC Aura"))
        self.assertEqual((back["viewpoints"][0]["name"], len(back["scenes"])), ("Camera 2", 1))

    def test_straightening_a_photo_keeps_every_mark_on_the_same_thing(self):
        import photo_lens
        self.measured()
        before = [photo_lens.original(c, (1600, 1000), 0.0) for c in self.studio.photo["corners"]]
        self.studio.set_mode("edge")
        for x in (100, 500, 900, 1500):
            u, v = photo_lens.original((x, 120), (1600, 1000), .12)
            pane = self.studio.panes[0]
            self.studio.press(tk_event(pane.x + u * pane.w / 1600, pane.y + v * pane.w / 1600))
            self.studio.release()
        self.studio.straighten()
        self.assertAlmostEqual(self.studio.photo["bend"], .12, delta=.02)
        after = [photo_lens.original(c, (1600, 1000), self.studio.photo["bend"]) for c in self.studio.photo["corners"]]
        self.assertLess(max(math.dist(a, b) for a, b in zip(before, after)), .1)
        self.studio.panes[0].image = None
        self.wait(lambda: self.studio.panes[0].image is not None)
        self.studio.undo()
        self.assertEqual(self.studio.photo["bend"], 0.0)

    def test_the_floor_from_above_and_the_photos_on_the_3d_stage(self):
        from PIL import Image, ImageDraw
        path = os.path.join(self.folder, "marked.png")
        picture = Image.new("RGB", (1600, 1000), (40, 40, 45))
        ImageDraw.Draw(picture).polygon([self.see(p) for p in ((8, 1, 0), (11, 1, 0), (11, 3, 0), (8, 3, 0))], fill=(230, 30, 30))
        picture.save(path)
        self.open(path)
        self.measured()
        pane = self.studio.panes[0]
        red = lambda x, y: (lambda p: p[0] > 1.6 * p[1])(pane.image.get(int(x), int(y)))
        self.studio.look_flat("floor")
        self.fresh()
        self.assertTrue(red(9.5 / 12 * pane.w, (1 - 2 / 8) * pane.h))
        self.assertFalse(red(3 / 12 * pane.w, (1 - 2 / 8) * pane.h))
        self.studio.generate()
        self.studio.look_from((-20, 40), 1.0)
        self.studio.set_wear(True)
        self.app.studio_layout["render"].update(room=1.0, haze=0.0)
        pane.show(type("Dark", (), {"frame": lambda *_a: {}, "levels": lambda *_a: {}})())
        self.fresh()
        self.assertTrue(red(*self.studio.projection(pane)(9.5, 2, 0)))
        self.assertFalse(red(*self.studio.projection(pane)(3, 2, 0)))

    def test_a_sequence_becomes_cues_that_follow_each_other_in_one_undo_step(self):
        self.app.cues[(1, 4)] = {n: dict(v) for n, v in self.app.patch.levels.items()}
        self.app.cue_stack = [(1, 4, 0.0)]
        self.studio.part.set("Fast praise")
        self.studio.generate()
        self.studio.make_sequence(self.studio.scenes[0])
        self.studio.on_timeline = True
        steps = len(self.studio.steps)
        self.studio.play_sequence()
        shown = self.studio.panes[0].scene
        self.studio.advance_sequence(self.studio.running[1] + 1000)
        self.assertIsNot(self.studio.panes[0].scene, shown)
        before = self.app.programmer_state()
        self.studio.add_sequence()
        keys = [(2, i) for i in range(steps)]                         # bank 1 is in use, so bank 2
        self.assertEqual(sorted(self.app.cues), [(1, 4), *keys], self.studio.message_text.get())
        self.assertEqual([self.app.cue_timing[k]["follow"] is not None for k in keys], [True] * (steps - 1) + [False])
        self.assertEqual([e[:2] for e in self.app.cue_stack], [(1, 4), *keys])
        self.assertTrue(self.app.cue_effects[keys[2]])                 # native effect layers
        import timeline_model
        starts = timeline_model.starts(self.app.cue_stack)
        self.assertEqual(starts, sorted(starts))
        self.studio.undo()
        self.assertEqual(self.app.programmer_state(), before)

        class On:
            running, message = True, ""
        saved, self.app.live_output = getattr(self.app, "live_output", None), On()
        try:
            self.studio.add_sequence()
            self.studio.hand_over(self.studio.scenes[0])
        finally:
            self.app.live_output = saved
        self.assertEqual(self.app.programmer_state(), before)          # refused as a whole while output is on

    def test_a_scene_goes_to_the_programmer_as_ordinary_values_and_effects(self):
        before = self.app.programmer_state()
        self.studio.part.set("Fast praise")
        self.studio.generate()
        self.studio.hand_over(self.studio.scenes[0])
        self.assertEqual(self.app.patch.levels["Head 1"]["Dimmer"], 255)
        self.assertEqual((self.app.patch.levels["Head 1"]["Pan"], self.app.patch.levels["Head 1"]["Reset"]), (99, 0))
        self.assertEqual({layer.kind for layer in self.app.effects.layers}, {"movement", "colour"})
        self.studio.undo()
        self.assertEqual(self.app.programmer_state()[:3], before[:3])

    def test_the_console_and_its_cues_can_be_looked_at_without_changing_them(self):
        import studio_scene_steps
        self.studio.part.set("Worship")
        self.studio.generate()
        self.studio.add(self.studio.scenes[0])
        self.studio.select_photo(None)
        state = self.app.programmer_state()
        pane = self.studio.panes[0]
        for words, key in ((self.studio.cue_words((1, 0)), (1, 0)), (studio_scene_steps.NOW, None)):
            self.studio.look_at(words, key)
            pane.image = None
            self.wait(lambda: pane.image is not None)
            levels = {n: f[1] for n, f in pane.player.frame(1.0).items()}
            self.assertAlmostEqual(levels["Head 1"], self.app.cues[(1, 0)]["Head 1"]["Dimmer"] / 255 if key else 40 / 255, delta=.13)
        self.assertEqual(self.app.programmer_state(), state)

    def connected(self):
        """The studio with a pretended key, an empty account and no worker: asked() returns what would go online."""
        import ai_answers
        import ai_costs
        import types
        folder = tempfile.mkdtemp(prefix="pulse-studio-claude-")
        self.studio.keys = types.SimpleNamespace(load=lambda: "k", place="a test", save=lambda _k: True, delete=lambda: None)
        self.studio.keyed, self.studio.account, self.studio.answers = None, ai_costs.Account(folder), ai_answers.Answers(folder)
        waiting, worker = [], self.studio.worker.ask

        def ask(op, done, **settings):
            if op in ("see", "scenes", "status"):
                waiting.append((op, done, settings))
            else:
                worker(op, done, **settings)
        self.studio.ask = ask
        return waiting
    USED = [{"model": "claude-opus-5-6", "sent": 1000, "answered": 1000}]

    def test_without_an_answer_from_claude_the_word_rules_step_in_and_say_so(self):
        waiting = self.connected()
        self.studio.brief.set("fast praise")
        self.studio.suggest_with_claude()
        op, done, sent = waiting.pop()
        self.assertEqual(op, "scenes")
        self.assertNotIn("Head", str(sent))                       # no fixture names
        self.assertGreater(self.studio.account.spent()["month"], .1)   # counted in full while nobody knows
        done({"error": "No internet connection to Claude.", "certain": True, "kind": "offline", "usage": None}, b"")
        self.assertEqual(self.studio.account.spent()["month"], 0)
        self.assertEqual({s.source for s in self.studio.scenes}, {"rules"})
        self.assertIn("not from AI", self.studio.message_text.get())
        self.assertIn("Not available", self.studio.service_words())
        scene = self.studio.scenes[0]
        self.studio.suggest_with_claude(scene, "Colours")
        other = {**scene.recipe, "colours": ["#112233", "#445566"], "intensity": 7.0, "movement": 0, "name": "X"}
        waiting.pop()[1]({"recipes": [[other, "calm"]], "model": "claude-opus-5-6", "usage": self.USED}, b"")
        new = self.studio.scenes[0]
        self.assertEqual(new.recipe["colours"], ["#112233", "#445566"])
        self.assertEqual((new.recipe["intensity"], new.recipe["movement"]), (scene.recipe["intensity"], scene.recipe["movement"]))
        self.assertEqual(new.source, "claude-opus-5-6")
        self.assertAlmostEqual(self.studio.account.spent()["month"], .024)

    def test_an_answer_that_was_used_is_not_paid_for_twice(self):
        import scene_suggest
        waiting = self.connected()
        self.studio.brief.set("quiet evening prayer")
        recipe = {**scene_suggest.recipes_for("Prayer")[0], "name": "Evening"}
        answer = {"recipes": [[recipe, "calm"]], "model": "claude-opus-5-6", "usage": self.USED}
        self.studio.suggest_with_claude()
        waiting.pop()[1](answer, b"")
        self.studio.suggest_with_claude()                         # not used yet: a new question
        waiting.pop()[1](answer, b"")
        self.studio.add(self.studio.scenes[0])                    # used: that approves it
        paid = self.studio.account.spent()["month"]
        self.studio.show_suggestions(scene_suggest.generate("Sermon"))
        self.studio.keys.load = lambda: ""                        # and now without a key or internet
        self.studio.suggest_with_claude()
        self.assertEqual((waiting, self.studio.scenes[0].look["name"]), ([], "Evening"))
        self.assertEqual(self.studio.account.spent()["month"], paid)
        self.assertEqual(len(self.studio.answers.all("scenes", True)), 1)
        self.studio.open_answer(self.studio.answers.all("scenes", True)[0])
        self.studio.add(self.studio.scenes[0])                    # plays and becomes a cue offline
        self.assertEqual(len(self.app.cues), 2)

    def test_the_limit_stops_the_question_and_the_operator_goes_on(self):
        waiting = self.connected()
        self.studio.account.set_limits(month=.05, day=.05)
        self.studio.brief.set("slow worship")
        self.studio.suggest_with_claude()
        self.assertEqual(waiting, [])
        self.assertIn("would pass your limit", self.studio.message_text.get())
        self.assertEqual({s.source for s in self.studio.scenes}, {"rules"})
        self.assertIsNone(self.studio.asking)

    def test_waiting_can_be_stopped_and_a_late_answer_changes_nothing(self):
        waiting = self.connected()
        self.studio.brief.set("fast praise")
        self.studio.suggest()
        before = list(self.studio.scenes)
        self.studio.brief.set("something else")
        self.studio.suggest_with_claude()
        self.studio.suggest_with_claude()
        self.assertEqual(len(waiting), 1)                          # one question at a time
        self.assertTrue(self.studio.ask_bar.winfo_manager())
        self.studio.stop_waiting()
        self.assertFalse(self.studio.ask_bar.winfo_manager())
        waiting.pop()[1]({"recipes": [], "model": "claude-opus-5-6", "usage": self.USED}, b"")
        self.assertEqual(self.studio.scenes, before)
        self.assertAlmostEqual(self.studio.account.spent()["month"], .024)     # but it is counted

    def test_a_corrected_photo_answer_is_kept_for_that_very_picture(self):
        import studio_photo_steps
        from PIL import Image
        waiting = self.connected()
        path = os.path.join(self.folder, "uneven.png")
        Image.fromarray(np.linspace(0, 255, 1600 * 1000 * 3).reshape(1000, 1600, 3).astype("u1")).save(path)
        self.open(path)
        self.measured()
        check = studio_photo_steps.SendCheck(self.studio)
        self.wait(lambda: check.shown is not None)
        self.assertTrue(check.send_key.instate(["disabled"]))       # no tick, no sending
        check.agreed.set(True)
        check.paint()
        check.send()
        box = {"left": 100.0, "top": 100.0, "right": 140.0, "bottom": 140.0, "confidence": .4, "model_guess": "", "why": "x"}
        waiting.pop()[1]({"items": [{"kind": "moving head", **box}, {"kind": "speaker", **{**box, "left": 500.0, "right": 560.0}}],
                          "model": "claude-opus-5-6", "usage": self.USED}, b"")
        self.assertIn("cost 2 cents", self.studio.message_text.get())
        self.assertFalse(any(i.get("checked") for i in self.studio.found))
        self.studio.drop_item(self.studio.found[1])
        self.studio.approve_answer()
        self.studio.photo["items"] = []
        again = studio_photo_steps.SendCheck(self.studio)
        self.wait(lambda: again.earlier is not None)
        again.use_earlier()
        self.assertEqual([(i["kind"], i["checked"]) for i in self.studio.found], [("moving head", True)])
        self.assertEqual(waiting, [])
        other = studio_photo_steps.SendCheck(self.studio)           # another line is another picture
        other.share.set(.3)
        other.later()
        self.wait(lambda: other.shown == 300)
        self.assertIsNone(other.earlier)
        self.assertFalse(other.agreed.get())
        other.cancel()

    def test_each_way_of_working_offers_what_it_says(self):
        from tkinter import ttk
        self.connected()
        self.studio.suggest()

        def words(widget):
            result = [str(widget.cget("text"))] if isinstance(widget, (ttk.Button, ttk.Label)) else []
            return result + [w for child in widget.winfo_children() for w in words(child)]
        shown = {}
        for mode in self.studio.mode_buttons:
            self.studio.set_design(mode)
            shown[mode] = ""
            for step in self.studio.step_buttons:
                self.studio.show_step(step)
                shown[mode] += " | ".join(words(self.studio.panel))
        self.assertNotIn("Ask Claude", shown["By hand"] + shown["Suggestions"])
        self.assertNotIn("Bright spots", shown["By hand"])
        self.assertIn("New scene", shown["By hand"])
        self.assertIn("Bright spots", shown["Suggestions"])
        self.assertIn("Ask Claude (about 4 cents)", shown["With Claude"])
        self.assertNotIn("API", shown["With Claude"])
        self.studio.set_design("By hand")
        self.studio.blank_scene()
        self.assertEqual(self.studio.scenes[0].source, "you")
        self.studio.undo() if self.studio.done_before else None
        self.assertEqual(self.studio.design, "By hand")

    def test_the_connection_window_saves_tests_and_forgets(self):
        waiting = self.connected()
        saved = []
        self.studio.keys.save = lambda k: saved.append(k) or True
        window = self.studio.connect()
        window.entry.insert(0, "sk-test")
        window.save_key()
        self.assertEqual((saved, window.entry.get()), (["sk-test"], ""))
        waiting.pop()[1]({"claude": "works", "vision": True}, b"")
        self.assertIn("It works", window.note.cget("text"))
        window.fields["day"].delete(0, "end")
        window.fields["day"].insert(0, "50")
        window.save_limits()
        self.assertIn("cannot be higher", window.note.cget("text"))
        self.assertEqual(self.studio.account.limits["day"], 2.0)
        self.studio.keys.load = lambda: ""
        window.remove_key()
        self.assertIn("No key yet", window.state.cget("text"))
        window.window.destroy()

    def test_a_person_checks_the_reference_marks_and_only_that_counts(self):
        import json

        import reference_review as review
        from PIL import Image
        folder = tempfile.mkdtemp(prefix="pulse-review-")
        lamps = [{"kind": "light", "on": True, "box": [100 + 100 * i, 50, 120 + 100 * i, 70]} for i in range(4)]
        for name in ("a", "b"):
            Image.new("RGB", (1500, 900), (40, 40, 40)).save(os.path.join(folder, name + ".jpg"))
            for what, data in (("truth", lamps), ("answer", {"items": [{"kind": "moving head", "left": 100 + 100 * i, "top": 50, "right": 120 + 100 * i,
                                                                      "bottom": 70} for i in range(3)]})):
                with open(os.path.join(folder, f"{name}.{what}.json"), "w") as out:
                    json.dump(data, out)
        self.assertEqual(review.result_of(folder)["photos"], 0)          # the model's own marks do not count as reviewed
        window = review.ReviewWindow(self.studio.window, folder)
        pump(self.root)
        window.done()
        self.assertIn("name", window.words.cget("text"))
        window.reviewer.set("Tester")
        at = lambda x, y: tk_event(round(x * window.zoom), round(y * window.zoom))
        window.press(at(410, 60))
        window.remove()                                                 # the fourth was no lamp
        window.toggle_add()
        window.press(at(700, 200)), window.move(at(730, 230)), window.release(at(730, 230))
        window.toggle_add()
        window.done()
        result = review.result_of(folder)
        self.assertEqual((result["photos"], result["of"], result["reviewers"]), (1, 2, ["Tester"]))
        self.assertEqual(result["changed"], {"removed": 1, "added": 1, "kept": 3})
        self.assertEqual(result["finder"]["light"], {"right": 3, "wrong": 0, "missed": 1})
        self.assertIn("3 of 4 lamps (75 %)", review.words_of(result))
        self.assertEqual(window.name, "b")
        window.done()
        self.assertIn("2 of 2 photos", window.words.cget("text"))
        window.go(1)
        window.chosen = window.marks[0]
        window.rekind()                                                  # a later change makes that photo unfinished again
        self.assertEqual(review.result_of(folder)["photos"], 1)
        window.undo()
        window.window.destroy()

    def test_colours_and_effects_become_palettes_and_library_effects(self):
        import effect_layers
        palettes = {k: dict(v) for k, v in self.app.palettes.items()}
        self.studio.part.set("Fast praise")
        self.studio.generate()
        scene = self.studio.scenes[0]
        self.studio.save_palettes(scene)
        name = scene.look["name"]
        self.assertEqual(self.app.palettes["Color"][name]["Head 1"], {k: v for k, v in scene.values("Head 1", self.app.patch.levels["Head 1"]).items() if k != "Dimmer"})
        self.assertEqual(self.app.palettes["Intensity"][name]["Head 1"], {"Dimmer": 255})
        from programmer import validate_palettes
        validate_palettes(self.app.palettes)
        self.studio.save_palettes(scene)
        self.assertIn(name + " 2", self.app.palettes["Color"])
        self.studio.undo()
        self.studio.undo()
        self.assertEqual({k: v for k, v in self.app.palettes.items() if v}, {k: v for k, v in palettes.items() if v})
        self.studio.save_effects(scene)
        self.assertTrue([n for n in effect_layers.load_presets() if n.startswith(name)], self.studio.message_text.get())

        class On:
            running, message = True, ""
        saved, self.app.live_output = getattr(self.app, "live_output", None), On()
        try:
            self.studio.save_palettes(scene)
            self.assertIn("output off", self.studio.message_text.get())
        finally:
            self.app.live_output = saved

    def test_poor_photos_are_told_and_lost_ones_harm_nothing(self):
        from PIL import Image, ImageFilter
        self.measured()
        photos = {"dark.png": Image.new("RGB", (900, 600), (3, 3, 3)), "white.png": Image.new("RGB", (900, 600), (252, 252, 252))}
        noise = Image.fromarray(np.random.default_rng(2).integers(0, 255, (600, 900, 3), "u1"))
        photos["blur.png"] = noise.filter(ImageFilter.GaussianBlur(25))
        for (name, picture), words in zip(photos.items(), ("very dark", "very bright", "blurred")):
            path = os.path.join(self.folder, name)
            picture.save(path)
            self.studio.tell("")
            self.open(path)
            self.wait(lambda: words in self.studio.message_text.get())
            self.studio.show_step("Find")
            for look in (self.studio.find_spots, self.studio.find_shapes):
                self.studio.tell("")
                look()
                self.wait(lambda: "Looking" not in self.studio.message_text.get())
        tiny, half = os.path.join(self.folder, "tiny.png"), os.path.join(self.folder, "half.jpg")
        Image.new("RGB", (20, 20)).save(tiny)
        noise.save(half)
        with open(half, "rb") as source:
            data = source.read()
        with open(half, "wb") as out:
            out.write(data[:len(data) // 3])                            # a copy that broke off
        for path in (tiny, half, os.path.join(self.folder, "nowhere.jpg")):
            count = len(self.app.studio_layout["photos"])
            with unittest.mock.patch("stage_studio.messagebox.showerror") as shown:
                self.studio.add_photo(path)
                self.wait(lambda: shown.called or len(self.app.studio_layout["photos"]) > count)
                if path != half:                                        # macOS can still read part of a broken photo
                    self.assertTrue(shown.called)
        first = self.app.studio_layout["photos"][0]
        first["path"] = os.path.join(self.folder, "moved-away.png")      # the file is gone since the show was saved
        self.studio.select_photo(first)
        self.studio.panes[0].image = None
        self.wait(lambda: "no longer where it was" in self.studio.status.cget("text"))
        self.studio.select_photo(None)
        self.studio.panes[0].image = None
        self.wait(lambda: self.studio.panes[0].image is not None)        # the 3D stage goes on

    def test_every_step_opens_in_every_state(self):
        self.studio.brief.set("fast praise")
        self.studio.suggest()
        self.studio.choose_scene(self.studio.scenes[0])
        self.studio.make_sequence(self.studio.scenes[0])
        self.studio.show_step("Photos")
        self.measured()
        self.studio.show_step("Scenes")
        for photo in (self.studio.photo, None):
            self.studio.select_photo(photo)
            for step in self.studio.step_buttons:
                self.studio.show_step(step)
                pump(self.root)
        self.studio.set_cover(True)
        self.studio.new_part()
        self.studio.show_step("Zones")
        pump(self.root)

    def test_a_stopped_picture_process_is_replaced_and_a_broken_one_is_told(self):
        import stage_studio
        for _ in range(stage_studio.RESTARTS):
            old = self.studio.worker
            old.process.kill()                                     # the worker this test started
            old.process.wait(5)
            self.studio.panes[0].image = None
            self.studio.redraw()
            self.wait(lambda: self.studio.worker is not old and self.studio.panes[0].image is not None)
        self.studio.worker.process.kill()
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
        import studio_photo_steps
        waiting = self.connected()
        self.measured()
        self.studio.keys.load = lambda: ""
        self.studio.find_with_claude()                                  # opens the connection window instead
        self.studio.suggest_with_claude()
        self.assertEqual(waiting, [])
        self.studio.connection.window.destroy()
        self.studio.keys.load, self.studio.keyed = lambda: "k", None
        check = studio_photo_steps.SendCheck(self.studio)
        check.send()                                                    # nothing shown yet: refused
        self.wait(lambda: check.shown is not None)
        self.assertEqual(check.shown, 500)                              # the lower half is hidden from the start
        check.send()                                                    # not agreed: refused
        self.assertEqual(waiting, [])
        check.agreed.set(True)
        check.share.set(.3)
        check.later()
        self.assertFalse(check.agreed.get())                            # the tick was for the other picture
        check.agreed.set(True)
        check.send()                                                    # the new picture was not shown yet
        self.assertEqual(waiting, [])
        self.wait(lambda: check.shown == 300)
        check.agreed.set(True)
        check.send()
        self.assertEqual([s["below"] for op, _d, s in waiting if op == "see"], [300])
        other = studio_photo_steps.SendCheck(self.studio)
        self.wait(lambda: other.shown is not None)
        other.cancel()
        self.assertEqual(len(waiting), 1)

    def test_nothing_can_be_recognised_below_the_line(self):
        import studio_ai
        from PIL import Image
        noise = Image.fromarray(np.random.default_rng(3).integers(0, 255, (400, 600, 3), "u1"))
        hidden = np.asarray(studio_ai.hide_below(noise, 200), float)
        self.assertLess(hidden[200:].std(), 12)
        self.assertTrue((hidden[:200] == np.asarray(noise)[:200]).all())
        self.assertIs(studio_ai.hide_below(noise, 400), noise)


def tk_event(x, y):
    import types
    return types.SimpleNamespace(x=x, y=y)


if __name__ == "__main__":
    unittest.main()
