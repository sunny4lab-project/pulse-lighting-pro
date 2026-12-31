"""Phase 8C: a whole show by fixed rules. Nothing here is sent anywhere; the console is the one of the studio's tests."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from tk_pump import pump

import light_roles
import scene_suggest
import show_designer as designer
import studio_layout
from stage_proposals import ATTRIBUTES, ProposalError
from test_stage_studio import the_console

HEADS, KEYS, BARS = [f"H{i}" for i in range(8)], ["K1", "K2"], ["B1", "B2"]
RIG = {**scene_suggest.EMPTY_RIG, "order": [*HEADS, *KEYS, *BARS], "groups": {"Heads": HEADS, "Key lights": KEYS, "Bars": BARS},
       "room": {n: 60.0 for n in HEADS}, "front": KEYS}
BRIEF = ("Pre-service", "Opening prayer", "Fast praise", "Slow praise", "Worship", "Choir ministration", "Scripture reading", "Sermon", "Altar call", "Closing prayer")


def made(text, rig=RIG, kind="Church service", **more):
    return designer.design(designer.read(text, kind), rig, **more)


class RuleTests(unittest.TestCase):
    def test_every_part_of_the_brief_and_every_kind_of_show(self):
        self.assertLessEqual(set(BRIEF), {name for name, _p, _m in designer.KINDS["Church service"]})
        self.assertEqual(set(designer.FRONT), set(scene_suggest.PARTS))
        for kind, usual in designer.KINDS.items():
            items = made(designer.usual(kind), kind=kind)
            self.assertEqual([(i.name, i.part, i.minutes) for i in items], list(usual))
            for item in items:
                self.assertFalse(item.guess)
                scene = item.steps[0][0].checked()
                self.assertTrue(scene.reasons and scene.look["fade"] > 0)
                for name in RIG["order"]:
                    levels = {"Dimmer": 0, "Red": 0, "Green": 0, "Blue": 0, "White": 0, "Pan": 9, "Reset": 0, "Mystery": 0}
                    self.assertLessEqual(set(scene.values(name, levels)), ATTRIBUTES)

    def test_faces_are_lit_apart_and_no_effect_touches_them(self):
        for item in made(designer.usual("Church service")):
            scene = item.steps[0][0]
            self.assertLessEqual(set(KEYS), set(scene.still), item.name)
            levels = {"Dimmer": 0, "Red": 0, "Green": 0, "Blue": 0}
            face = scene.values("K1", levels)
            self.assertGreater(min(face["Red"], face["Green"], face["Blue"]), 130, item.name)
        sermon = made("Sermon")[0].steps[0][0]
        self.assertGreater(sermon.values("K1", {"Dimmer": 0})["Dimmer"], 2 * sermon.values("H1", {"Dimmer": 0})["Dimmer"])
        alone = made("Sermon", {**RIG, "front": []})[0].steps[0][0]              # no light for people: all of them light the preacher
        self.assertEqual((alone.look["intensity"], alone.recipe.get("front")), (90.0, None))

    def test_a_light_left_alone_gets_nothing(self):
        for item in made(designer.usual("Church service"), {**RIG, "alone": ["H3", "K1"]}):
            scene = item.steps[0][0]
            self.assertEqual((scene.values("H3", {"Dimmer": 0}), scene.values("K1", {"Dimmer": 0})), ({}, {}))
            fixtures = {n: mock.Mock(channels={"Pan": 1, "Tilt": 2, "Red": 3, "Green": 4, "Blue": 5, "Dimmer": 6}) for n in RIG["order"]}
            for effect in scene.effects:
                self.assertFalse({"H3", "K1"} & set(scene.effect_targets(effect["shape"], fixtures)))

    def test_a_setlist_with_tempo_and_wishes(self):
        text = "1. Welcome 5 min\n2. Way Maker 68 bpm, blue and purple, heads still\nJoy 128 bpm\nGreat Are You Lord\nSermon - Grace (35 min), warmer\nPrayer, like in Lagos"
        welcome, way, joy, great, sermon, prayer = made(text)
        self.assertEqual([i.part for i in (welcome, way, joy, great, sermon)], ["Announcements", "Worship", "Fast praise", "Worship", "Sermon"])
        self.assertEqual((way.steps[0][0].recipe["colours"], way.steps[0][0].recipe["movement"]), (["#2a50ff", "#6a2bd8"], 0))
        self.assertTrue(great.guess and not way.guess)
        self.assertEqual(sermon.minutes, 35)
        self.assertIn("warmer", " ".join(sermon.steps[0][0].reasons))
        self.assertIn("Not understood", " ".join(prayer.steps[0][0].reasons))
        self.assertNotEqual(way.steps[0][0].recipe["colours"], great.steps[0][0].recipe["colours"])
        for effect in joy.steps[0][0].effects:                                    # whole bars: 4, 8, 16 ... beats for one round
            beats = 128 / 60 / effect["rate"]
            self.assertLess(min(abs(beats - n) for n in (4, 8, 16, 32, 64, 128)), .05)

    def test_wishes_are_measured_against_the_part_itself(self):
        plain, dim, full = (made(f"Worship{w}")[0].steps[0][0].look["intensity"] for w in ("", ", dim", ", bright"))
        self.assertTrue(dim < plain < full == 100)
        with self.assertRaisesRegex(ProposalError, "Sermon: No lights are chosen for the pulpit"):
            made("Sermon, keep the pastor lit and dim the rest")

    def test_colours_of_a_whole_show_leave_white_alone(self):
        items = made(designer.usual("Theatre"), kind="Theatre", theme="Gold and red")
        by_name = {i.name: i.steps[0][0].recipe["colours"] for i in items}
        self.assertEqual(set(by_name["Night"]), {"#ffb84a", "#ff1a10"})
        self.assertEqual(by_name["Day"], ["#fff2e0", "#ffd9b0"])

    def test_nonsense_is_refused_in_words(self):
        for text in ("", "\n \n", "---", "\n".join(["Song"] * 41)):
            with self.assertRaises(ProposalError):
                designer.read(text)

    def test_a_song_changes_the_light_where_it_grows_and_peaks(self):
        item = made("Way Maker")[0]
        heard = {"seconds": 240.0, "bpm": 68, "moments": [{"at": 60.0, "what": "Build-up"}, {"at": 75.0, "what": "Peak"}, {"at": 77.0, "what": "Peak"}, {"at": 5.0, "what": "Peak"},
                                                          {"at": 150.0, "what": "Build-up"}, {"at": 90.0, "what": "Speech"}]}
        song = designer.to_song(item, heard, RIG, "way.wav")
        self.assertEqual([s.look["name"].split(": ")[1] for s, _t in song.steps], ["Begin", "Rise", "Full", "Rise 2", "End"])
        at, starts = 0.0, []
        for scene, seconds in song.steps:
            scene.checked()
            self.assertGreaterEqual(seconds, 0)
            starts.append(round(at))
            at += scene.look["fade"] + seconds
        self.assertEqual((starts, round(at)), ([0, 60, 75, 150, 220], 240))
        level = [s.look["intensity"] for s, _t in song.steps]
        self.assertTrue(level[0] < level[1] < level[2] and level[4] < level[0])
        self.assertEqual((song.bpm, song.song, len(item.steps)), (68, "way.wav", 1))
        again = designer.to_song(song, heard, RIG)                                # a second time gives the same, not an even darker one
        self.assertEqual([s.look["intensity"] for s, _t in again.steps], level)
        busy = {**heard, "seconds": 600.0, "moments": [{"at": 15.0 * i, "what": ("Build-up", "Peak")[i % 2]} for i in range(1, 38)]}
        self.assertEqual(len(designer.to_song(item, busy, RIG).steps), 10)
        with self.assertRaises(ProposalError):
            designer.to_song(item, {**heard, "seconds": 9.0}, RIG)

    def test_other_lamps_that_make_a_colour_take_part(self):
        """Found with the owner's second rig: a light with a lime lamp made the studio refuse every suggestion."""
        scene = made("Worship, green and gold")[0].steps[0][0]
        lime = scene.values("H1", {"Dimmer": 0, "Red": 0, "Green": 0, "Blue": 0, "Lime": 0, "Emitter Warm White": 0, "Emitter Indigo": 0, "UV": 0})
        self.assertGreater(lime["Lime"], 0)
        self.assertFalse({"Emitter Indigo", "UV"} & set(lime))

    def test_lights_that_are_always_white_do_not_wash_the_colour_out(self):
        """The owner's second rig: heads with a colour wheel shone full white into a blue worship scene."""
        rig = {**RIG, "plain": ["H0", "H1", "K1"]}
        worship, reading = (made(t, rig)[0].steps[0][0] for t in ("Worship", "Curtain call"))
        level = lambda scene, name: scene.values(name, {"Dimmer": 0})["Dimmer"]
        self.assertLess(level(worship, "H0"), .4 * level(worship, "H2"))
        self.assertEqual(level(worship, "K1"), level(worship, "K2"), "light on people is white on purpose")
        self.assertEqual(level(reading, "H0"), level(reading, "H2"))

    def test_the_same_answer_every_time(self):
        self.assertEqual(made(designer.usual("Concert"), kind="Concert", several=True), made(designer.usual("Concert"), kind="Concert", several=True))


    def test_another_version_of_one_part_leaves_the_others(self):
        items = made(designer.usual("Church service"))
        for theme in designer.THEMES:
            first = designer.design(items, RIG, theme)
            versions = [first]
            for _ in range(3):
                versions.append(designer.another(versions[-1], 2, RIG, theme))
            looks = [v[2].steps[0][0].recipe["colours"] for v in versions]
            self.assertNotEqual(looks[0], looks[1], theme)
            self.assertEqual(looks[0], looks[3], theme)                            # three of them, always the same
            for v in versions[1:]:
                self.assertEqual([i for n, i in enumerate(v) if n != 2], [i for n, i in enumerate(first) if n != 2])
                self.assertEqual((v[2].name, v[2].part, v[2].minutes), (first[2].name, first[2].part, first[2].minutes))
            self.assertEqual(first[2].take, 0)


class Console:
    @classmethod
    def setUpClass(cls):
        cls.root, cls.app = the_console()

    def setUp(self):
        app = self.app
        self.groups = {n: f.group for n, f in app.patch.fixtures.items()}
        self.addCleanup(lambda: [self.regroup(n, g) for n, g in self.groups.items()])
        app.cues.clear()
        app.cue_stack = []
        app.effects.load([])
        app.studio_layout = studio_layout.empty()
        app.music.change(order=[], protected=[])
        self.addCleanup(lambda: app.music.change(order=[], protected=[]))

    def regroup(self, name, group):
        import dataclasses
        self.app.patch.fixtures[name] = dataclasses.replace(self.app.patch.fixtures[name], group=group)

    def items(self, text=None, **more):
        return made(text or designer.usual("Church service"), scene_suggest.rig_of(self.app), **more)


class ConsoleTests(Console, unittest.TestCase):
    def test_what_a_group_is_for(self):
        app = self.app
        self.regroup("Head 1", "Key lights")
        roles = {g: (r, w) for g, _n, r, w in light_roles.by_group(app)}
        self.assertEqual(roles["Key lights"], ("colour", ""), "a head that moves is no front light just by its name")
        plain = SimpleNamespace(patch=SimpleNamespace(fixtures={str(i): SimpleNamespace(group=g, channels={"Dimmer": 1}) for i, g in enumerate(
            ("Key lights", "Theater spots", "Front wash", "Stage lights", "Light bars", "Floor wash", "Keyboard", ""))}), studio_layout=None)
        self.assertEqual([g for g, _n, r, w in light_roles.by_group(plain) if r == "front"], ["Key lights", "Theater spots", "Front wash", "Stage lights"])
        app.studio_layout["roles"]["Key lights"] = "front"
        self.assertEqual(light_roles.of(app)["front"], {"Head 1"})
        app.music.change(protected=["Key lights"])
        self.assertEqual(light_roles.of(app)["alone"], {"Head 1"}, "protected wins over what the group is for")
        self.assertEqual(studio_layout.validate(app.studio_layout, app.stage_dims, app.patch.fixtures)["roles"], {"Key lights": "front"})
        damaged = {**studio_layout.empty(), "roles": {"A": "everything", "B": "alone", 3: "front"}}
        self.assertEqual(studio_layout.validate(damaged, app.stage_dims, app.patch.fixtures)["roles"], {"B": "alone"})

    def test_a_show_becomes_cues_in_empty_banks_as_one_step(self):
        app = self.app
        app.cues[(1, 4)], app.cue_names[(1, 4)] = {n: dict(v) for n, v in app.patch.levels.items()}, "Mine"
        before, mine = app.programmer_state(), dict(app.cues[(1, 4)])
        steps = len(app.history.undo_stack)
        items = self.items(several=True)
        keys, ordered = designer.accept_show(app, items)
        self.assertTrue(ordered)
        self.assertNotIn(1, {bank for part in keys for bank, _s in part})
        self.assertEqual(len(app.cues), 1 + sum(len(i.steps) for i in items))
        self.assertEqual(app.cues[(1, 4)], mine)
        for part in keys:
            self.assertEqual(len({bank for bank, _s in part}), 1, "scenes that follow each other stay in one bank")
            self.assertEqual([app.cue_timing[k]["follow"] is None for k in part], [False] * (len(part) - 1) + [True])
        order = app.music.settings["order"]
        self.assertEqual([(i["name"], i["scene"]) for i in order], [(i.name, k[0]) for i, k in zip(items, keys)])
        self.assertEqual(len(app.history.undo_stack), steps + 1)
        app.undo_programming()
        self.assertEqual(app.programmer_state(), before)
        self.assertTrue(designer.forget_order(app, items, keys))
        self.assertEqual(app.music.settings["order"], [])

    def test_an_order_that_is_there_is_not_replaced(self):
        self.app.music.change(order=[{"name": "Mine", "minutes": 5, "kind": None, "scene": None}])
        items = self.items("Sermon")
        keys, ordered = designer.accept_show(self.app, items)
        self.assertFalse(ordered)
        self.assertEqual([i["name"] for i in self.app.music.settings["order"]], ["Mine"])
        self.assertFalse(designer.forget_order(self.app, items, keys))

    def test_all_or_nothing_and_never_while_output_is_on(self):
        app, items = self.app, self.items()
        before = app.programmer_state()
        items[5].steps[0][0].look["position"] = "Moon"
        with self.assertRaises(ProposalError):
            designer.accept_show(app, items)
        self.assertEqual((app.programmer_state(), app.cues, app.music.settings["order"]), (before, {}, []))

        class On:
            running = True
        with mock.patch.object(app, "live_output", On(), create=True), self.assertRaises(ProposalError):
            designer.accept_show(app, self.items())
        self.assertEqual(app.cues, {})

    def test_a_light_left_alone_stays_as_it_is_when_the_cue_plays_and_after_saving(self):
        import os
        import tempfile
        from show_project import load_show
        app = self.app
        self.regroup("Head 2", "Choir lights")
        app.studio_layout["roles"]["Choir lights"] = "alone"
        keys, _ordered = designer.accept_show(app, self.items("Fast praise"))
        key = keys[0][0]
        self.assertEqual(set(app.cues[key]), set(app.patch.fixtures) - {"Head 2"})
        saved = {n: dict(v) for n, v in app.patch.levels.items()}
        self.addCleanup(lambda: [app.patch.levels[n].update(v) for n, v in saved.items()])
        app.patch.levels["Head 2"].update(Dimmer=77, Pan=12)
        app.cue_timing[key] = {"fade_in": 0.0, "fade_out": 0.0}
        app.go_cue(key)
        self.assertEqual((app.patch.levels["Head 2"]["Dimmer"], app.patch.levels["Head 2"]["Pan"]), (77, 12))
        self.assertEqual(app.patch.levels["Head 1"]["Dimmer"], 255)
        path = os.path.join(tempfile.mkdtemp(prefix="pulse-designer-"), "show.json")
        app.write_project(path)
        self.assertEqual(set(load_show(path)[1][key]), set(app.patch.fixtures) - {"Head 2"})
        self.assertEqual(studio_layout.load(path, app.stage_dims, app.patch.fixtures)["roles"], {"Choir lights": "alone"})

    def test_a_stored_position_is_used_and_never_moves_a_light_left_alone(self):
        app = self.app
        self.regroup("Head 2", "Choir lights")
        app.studio_layout["roles"]["Choir lights"] = "alone"
        self.assertIn("keep the aim", " ".join(designer.facts(self.items(), app)))
        app.palettes["Position"] = {"Pulpit left": {n: {"Pan": 10, "Tilt": 20} for n in app.patch.fixtures}}
        self.addCleanup(lambda: app.palettes.pop("Position", None))
        items = self.items("Sermon\nWorship")
        self.assertEqual([i.steps[0][0].look["position"] for i in items], ["Pulpit left", None])
        keys, _o = designer.accept_show(app, items)
        self.assertEqual(app.cues[keys[0][0]]["Head 1"]["Pan"], 10)
        self.assertEqual(app.cues[keys[1][0]]["Head 1"]["Pan"], 99)
        self.assertNotIn("Head 2", app.cues[keys[0][0]])
        self.assertEqual(app.patch.levels["Head 2"]["Pan"], 99)


class PageTests(Console, unittest.TestCase):
    def setUp(self):
        super().setUp()
        import stage_studio
        self.studio = stage_studio.open_studio(self.app)
        self.addCleanup(lambda: self.app.stage_studio and self.studio.close())
        self.studio.show_step("Scenes")
        self.studio.open_show(True)

    def keys(self, widget=None):
        found, line = [], [widget or self.studio.panel]
        while line:
            w = line.pop()
            line += w.winfo_children()
            if w.winfo_class() == "TButton":
                found.append(w)
        return found

    def press(self, words):
        next(k for k in self.keys() if str(k.cget("text")) == words).invoke()

    def test_the_page_from_the_usual_order_to_cues_and_back(self):
        studio, app = self.studio, self.app
        before = {n: dict(v) for n, v in app.patch.levels.items()}
        self.press("Design the show")
        self.assertEqual(len(studio.show_items), 12)
        self.assertEqual(app.cues, {})
        self.press("Open")
        self.press("Settings…")
        studio.change(studio.show_items[0].steps[0][0], intensity=33.0)
        self.assertEqual(studio.show_items[0].steps[0][0].look["intensity"], 33.0)
        studio.change_show("dimmer")
        self.assertLess(studio.show_items[0].steps[0][0].look["intensity"], 33.0)
        studio.change_show("like a sunset over Lagos")
        self.assertIn("The word rules know", studio.message_text.get())
        self.press("Add the show as cues")
        self.assertEqual((len(app.cues), len(app.music.settings["order"])), (12, 12))
        studio.undo()
        self.assertEqual((app.cues, app.music.settings["order"]), ({}, []))
        studio.redo()
        self.assertEqual((len(app.cues), len(app.music.settings["order"])), (12, 12))
        self.assertEqual({n: dict(v) for n, v in app.patch.levels.items()}, before)
        self.press("Design again")                                                 # another design, added beside the first; both can be undone
        self.press("Add the show as cues")
        self.assertEqual(len(app.cues), 24)
        studio.undo()
        self.assertEqual((len(app.cues), len(app.music.settings["order"])), (12, 12))
        studio.undo()
        self.assertEqual((app.cues, app.music.settings["order"]), ({}, []))

    def test_other_versions_and_the_way_back(self):
        studio = self.studio
        self.press("Design the show")
        self.assertNotIn("Undo this change", [str(k.cget("text")) for k in self.keys()])
        look = lambda: [(i.steps[0][0].look["intensity"], tuple(i.steps[0][0].recipe["colours"])) for i in studio.show_items]
        first = look()
        studio.open_item(2)
        self.press("Another version")
        second = look()
        self.assertNotEqual(first[2], second[2])
        self.assertEqual(first[:2] + first[3:], second[:2] + second[3:])
        studio.change(studio.show_items[2].steps[0][0], intensity=21.0)            # by hand, in the settings
        edited = look()
        studio.change_show("dimmer")
        studio.drop_part(11)
        for wanted in (11, 12):
            self.assertEqual(len(studio.show_items), wanted)
            self.press("Undo this change")
        self.assertEqual(look(), edited)
        self.press("Undo this change")
        self.assertEqual(look(), first)
        self.assertEqual((studio.show_before, self.app.cues), ([], {}))
        for _ in range(30):
            studio.another_version(0)
        self.assertEqual(len(studio.show_before), 20)

    def test_the_keys_of_an_open_part_do_what_they_say(self):
        """Remove and the list of kinds did nothing useful: the photo steps of the studio have functions of the same names."""
        import inspect
        studio = self.studio
        self.press("Design the show")
        studio.open_item(3)
        self.press("Remove")
        self.assertEqual(len(studio.show_items), 11)
        studio.open_item(3)
        studio.other_kind(3, "Theatre night")
        self.assertEqual(studio.show_items[3].part, "Theatre night")
        seen = {}
        for part in type(studio).__mro__[:-1]:
            for name, _f in inspect.getmembers(part, inspect.isfunction):
                if name in vars(part) and not name.startswith("__"):
                    self.assertNotIn(name, seen, f"{name} is in {seen.get(name)} and in {part.__name__}")
                    seen[name] = part.__name__

    def test_own_orders_are_kept_on_this_computer(self):
        import show_orders
        studio = self.studio
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(show_orders, "path", lambda: Path(folder) / "orders.json"):
            studio.take_kind("Conference")
            studio.show_text, studio.show_box, studio.show_theme, studio.show_several = "Doors\nKeynote 30 min", None, "Gold and red", True
            with mock.patch("tkinter.simpledialog.askstring", return_value="Our day"):
                studio.save_order()
            self.assertIn("Our day", studio.message_text.get())
            studio.take_kind("Theatre")
            studio.show_theme, studio.show_several = "As the part asks", False
            studio.take_order("Our day")
            self.assertEqual((studio.show_kind, studio.show_text, studio.show_theme, studio.show_several), ("Conference", "Doors\nKeynote 30 min", "Gold and red", True))
            with mock.patch("tkinter.messagebox.askyesno", return_value=False):
                studio.delete_order("Our day")
            self.assertEqual(list(show_orders.load()), ["Our day"])
            with mock.patch("tkinter.messagebox.askyesno", return_value=True):
                studio.delete_order("Our day")
            self.assertEqual(show_orders.load(), {})
            for wrong in ({}, {"kind": "Party", "text": "A", "theme": "Gold and red", "several": True}, {"kind": "Concert", "text": " ", "theme": "Gold and red", "several": True}, 5):
                with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                    show_orders.save("X", wrong)
            show_orders.path().write_text('{"Bad": 5, "Good": {"kind": "Concert", "text": "Song", "theme": "Gold and red", "several": false}}')
            self.assertEqual(list(show_orders.load()), ["Good"])
            show_orders.path().write_text("[")
            self.assertEqual(show_orders.load(), {})

    def test_the_text_a_person_wrote_is_never_lost(self):
        studio = self.studio
        studio.show_box.delete("1.0", "end")
        studio.show_box.insert("1.0", "Way Maker 68 bpm\nSermon")
        studio.toggle_lights()
        studio.show_step("Check")
        studio.show_step("Scenes")
        self.assertEqual(studio.show_text, "Way Maker 68 bpm\nSermon")
        studio.take_kind("Concert")
        self.assertEqual(studio.show_text, "Way Maker 68 bpm\nSermon")
        self.press("Usual order")
        self.assertEqual(studio.show_text, designer.usual("Concert"))
        studio.take_kind("Theatre")
        self.assertEqual(studio.show_text, designer.usual("Theatre"))

    def test_a_song_file_is_read_in_another_process(self):
        import os
        import tempfile
        import time
        from test_music_shape import growing, write
        studio = self.studio
        path = os.path.join(tempfile.mkdtemp(prefix="pulse-designer-"), "song.wav")
        write(path, growing())
        self.press("Design the show")
        studio.read_song(4, path)
        self.assertNotEqual(studio.show_song["worker"].process.pid, os.getpid())
        end = time.monotonic() + 60
        while studio.show_song and time.monotonic() < end:
            pump(self.root)
            time.sleep(.01)
        self.assertIsNone(studio.show_song)
        self.assertEqual(studio.show_items[4].song, "song.wav", studio.message_text.get())
        self.assertGreater(len(studio.show_items[4].steps), 1)
        studio.read_song(3, path + ".missing")
        while studio.show_song and time.monotonic() < end:
            pump(self.root)
            time.sleep(.01)
        self.assertIn("no such file", studio.message_text.get())
        self.assertEqual(studio.show_items[3].song, "")


if __name__ == "__main__":
    unittest.main()
