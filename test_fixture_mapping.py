"""Phase 6F/6G: segments, charts, recognition, the guided check and the window. Simulated only: no output, no RDM, no internet."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["PULSE_STUDIO_NO_KEY"] = "1"
import dmx_chart as chart
import fixture_check as fcheck
import fixture_pixels as fp
import fixture_recognition as rec
from fixture_intelligence import validate_profile
from patch_engine import Fixture, Patch

HEAD = """CH Function Value
1 Pan 0-255
2 Pan fine 0-255
3 Tilt 0-255
4 Tilt fine 0-255
5 Dimmer 0-255
6 Strobe 0-9 no strobe 10-255 strobe slow to fast
7 Red 0-255
8 Green 0-255
9 Blue 0-255
10 White 0-255
11 Colour macro 0-255
12 Reset 250-255 reset"""


def functions(draft):
    return {r["slot"]: r["function"] for r in draft["rows"]}


def bar(segments=4, dimmer=True, colours="Red Green Blue".split()):
    channels, slot = ({"Dimmer": 1}, 2) if dimmer else ({}, 1)
    for n in range(1, segments + 1):
        for c in colours:
            channels[fp.pixel_name(n, c)] = slot
            slot += 1
    return fp.complete(channels), slot - 1


class ChartTests(unittest.TestCase):
    def test_a_moving_head_chart(self):
        draft = chart.read(HEAD)
        self.assertEqual([functions(draft)[s] for s in range(1, 11)],
                         ["Pan", "PanFine", "Tilt", "TiltFine", "Dimmer", "Strobe", "Red", "Green", "Blue", "White"])
        self.assertIsNone(functions(draft)[11])
        self.assertEqual((functions(draft)[12], draft["rows"][11]["protected"]), (None, True))
        self.assertNotIn("verified", {r["certainty"] for r in draft["rows"]})
        made = chart.profile(draft, "Maker", "Head", "12CH", "manual.pdf")
        self.assertEqual(made["protected"], [12])
        self.assertEqual(functions(chart.draft_of(made)), functions(draft))

    def test_two_modes_stay_apart(self):
        text = "Basic 4CH mode\n1 Red\n2 Green\n3 Blue\n4 White\n\nFull 6CH mode\n1 Dimmer\n2 Red\n3 Green\n4 Blue\n5 White\n6 Strobe\n"
        modes = chart.split_modes(text)
        self.assertEqual([chart.read(t)["footprint"] for _n, t in modes], [4, 6])

    def test_another_size_than_the_light_reports_is_said(self):
        self.assertIn("14", " ".join(chart.read(HEAD, 14)["problems"]))

    def test_words_without_a_chart_are_refused(self):
        with self.assertRaises(chart.ChartError):
            chart.read("Thank you for buying this product.\nRead the safety notes.")

    def test_a_word_beside_the_function_makes_it_another_channel(self):
        for words in ("Dimmer speed", "Dimmer curve", "Dimmer mode", "Red fine", "Blue 16 bit", "Red master", "Prism 2", "Gobo wheel 2", "Zoom presets",
                      "Pan mode", "White temperature", "Background red", "Colour wheel speed", "Zoom fine"):
            self.assertIsNone(chart.function_of(words)[0], words)
        for words, function in (("Strobe speed", "Strobe"), ("Pan (16 bit MSB)", "Pan"), ("Master dimmer", "Dimmer"), ("Tilt fine", "TiltFine"), ("Dimmer 0-100%", "Dimmer"),
                                ("Pan/Tilt speed", "MovementSpeed"), ("Red 1", "Red")):
            self.assertEqual(chart.function_of(words)[0], function, words)
        got = chart.from_model({"name": "", "channels": [{"first": 1, "last": 1, "words": "Dimmer", "function": "Dimmer", "ranges": []},
                                                         {"first": 2, "last": 2, "words": "Red fine", "function": "Red", "ranges": []}]})
        self.assertEqual(functions(got), {1: "Dimmer", 2: None})

    def test_segments_by_hand(self):
        draft = chart.fill_segments(chart.blank(24), 1, "RGB", 8)
        self.assertEqual(functions(draft)[24], "Pixel 8 Blue")
        self.assertEqual(chart.profile(draft, "M", "Bar")["channels"]["Dimmer"], 0)
        with self.assertRaises(chart.ChartError):
            chart.fill_segments(chart.blank(23), 1, "RGB", 8)

    def test_a_light_nobody_knows_drives_nothing(self):
        with self.assertRaises(ValueError):
            chart.profile(chart.blank(9), "M", "Mystery")

    def test_editing_one_line_keeps_what_was_seen_on_the_others(self):
        made = chart.profile(chart.read(HEAD), "M", "Head")
        made = fcheck.record(made, [7], "yes", "Ann", True)
        draft = chart.assign(chart.draft_of(made), 11, "Zoom")
        self.assertEqual(draft["rows"][6]["certainty"], "verified")
        self.assertEqual(draft["rows"][10]["certainty"], "inferred")
        self.assertEqual(chart.assign(draft, 7, "Amber")["rows"][6]["certainty"], "inferred")


class WrongModelTests(unittest.TestCase):
    """What an AI model reads is checked like any chart, and can be wrong in any way."""

    def draft(self, channels, text=None):
        return chart.from_model({"name": "x", "channels": [dict({"last": c["first"], "ranges": []}, **c) for c in channels]}, text)

    def test_contradictions_are_taken_back(self):
        got = self.draft([{"first": 1, "words": "Tilt", "function": "Pan"}, {"first": 2, "words": "Dimmer", "function": "Dimmer"},
                          {"first": 3, "words": "Lamp on / reset", "function": "Red"}, {"first": 4, "words": "Dimmer", "function": "Dimmer"},
                          {"first": 5, "words": "Turbo", "function": "Warp"}])
        self.assertEqual(functions(got), {1: None, 2: "Dimmer", 3: None, 4: None, 5: None})
        self.assertTrue(got["rows"][2]["protected"])

    def test_service_values_hidden_in_a_range(self):
        got = self.draft([{"first": 1, "words": "Dimmer", "function": "Dimmer"},
                          {"first": 2, "words": "Speed", "function": "MovementSpeed", "ranges": [{"low": 0, "high": 249, "words": "speed"}, {"low": 250, "high": 255, "words": "Reset"}]}])
        self.assertEqual((functions(got)[2], got["rows"][1]["protected"]), (None, True))

    def test_words_this_computer_does_not_find_are_not_believed(self):
        got = self.draft([{"first": 1, "words": "Dimmer", "function": "Dimmer"}, {"first": 2, "words": "Zoom", "function": "Zoom"}], "1 | Dimmer\n2 | Focus")
        self.assertEqual(functions(got), {1: "Dimmer", 2: None})

    def test_nonsense_numbers(self):
        got = self.draft([{"first": -3, "words": "Red", "function": "Red"}, {"first": 1, "words": "Dimmer", "function": "Dimmer"},
                          {"first": 1, "words": "Red", "function": "Red"}, {"first": 900, "words": "Blue", "function": "Blue"},
                          {"first": 3, "words": "Green", "function": "Green"}])
        self.assertEqual(functions(got), {1: "Dimmer", 2: None, 3: "Green"})
        with self.assertRaises(chart.ChartError):
            self.draft([])


class PixelTests(unittest.TestCase):
    def frame(self, patch, u=1):
        return patch.frames()[u]

    def test_a_calculated_dimmer_never_writes_into_the_light_before(self):
        channels, size = bar(4, dimmer=False)
        patch = Patch()
        patch.add(Fixture("PAR", 1, 1, 3, fp.complete({"Red": 1, "Green": 2, "Blue": 3}), "P"))
        patch.add(Fixture("Bar", 1, 4, size, channels, "B"))
        patch.set_blackout(False) if hasattr(patch, "set_blackout") else setattr(patch, "blackout", False)
        patch.levels["Bar"].update({"Dimmer": 128, "Red": 200})
        frame = self.frame(patch)
        self.assertEqual(list(frame[:3]), [0, 0, 0])
        self.assertEqual([frame[3], frame[6], frame[4]], [100, 100, 0])
        self.assertFalse(any(frame[3 + size:]))

    def test_dark_when_the_dimmer_is_down_and_in_blackout(self):
        channels, size = bar(4, dimmer=False)
        patch = Patch()
        patch.add(Fixture("Bar", 1, 1, size, channels, "B"))
        patch.levels["Bar"].update({"Dimmer": 0, "Red": 255, "Pixel 2 Blue": 255})
        patch.blackout = False
        self.assertFalse(any(self.frame(patch)))
        patch.levels["Bar"]["Dimmer"] = 255
        self.assertTrue(any(self.frame(patch)))
        patch.blackout = True
        self.assertFalse(any(self.frame(patch)))

    def test_an_irregular_set_is_named_but_never_sent(self):
        channels = {"Dimmer": 1, "Red": 2, "Pixel 1 Red": 3, "Pixel 3 Red": 4}
        self.assertEqual(fp.segments(channels), [])
        self.assertFalse(fp.may_send("Pixel 1 Red", channels))

    def test_one_shared_colour_control_has_no_segments(self):
        self.assertEqual(fp.segments({"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}), [])


class EffectTests(unittest.TestCase):
    """Moving heads, segment bars and a bar with one shared colour, together."""

    def rig(self):
        patch = Patch()
        patch.add(Fixture("Head", 1, 1, 6, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4, "Pan": 5, "Tilt": 6}, "H"))
        channels, size = bar(4, dimmer=False)
        patch.add(Fixture("Bar", 1, 20, size, channels, "B"))
        patch.add(Fixture("Simple bar", 1, 60, 4, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}, "S"))
        for levels in patch.levels.values():
            levels["Dimmer"] = 255
        patch.blackout = False
        return patch

    def seen(self, patch, shape, **settings):
        import lighting_state
        from effect_layers import EffectEngine
        engine = EffectEngine()
        engine.add(shape, ("Head", "Bar", "Simple bar"), **settings)
        engine.step(0.0)
        engine.step(5.0)
        moves = engine.contributions(patch)
        result = {}
        for name in patch.fixtures:
            values, level, _c = lighting_state.resolve(patch, {name: 255}, 5.0, names=[name], layers=moves)[name]
            channels = patch.fixtures[name].channels
            result[name] = [c for c, _l in fp.segment_colours(values, level, channels)] or [tuple(values[c] for c in ("Red", "Green", "Blue"))]
        return [result["Head"][0], *result["Bar"], result["Simple bar"][0]], moves

    def test_a_gradient_runs_through_head_segments_and_simple_bar(self):
        line, _m = self.seen(self.rig(), "Gradient", rate=0.0, depth=100, spread=180, colors=((255, 0, 0), (0, 0, 255)), pixels=True)
        self.assertEqual(len(set(line)), 6)
        self.assertTrue(all(abs(a[0] - b[0]) < 60 for a, b in zip(line, line[1:])))

    def test_without_segments_the_bar_is_one_light(self):
        line, _m = self.seen(self.rig(), "Gradient", rate=0.0, depth=100, spread=180, colors=((255, 0, 0), (0, 0, 255)))
        self.assertEqual(len(set(line[1:5])), 1)

    def test_every_colour_and_intensity_effect_in_every_direction_stays_in_range(self):
        import effect_layers as fx
        for shape in (*fx.SHAPES["colour"], *fx.SHAPES["intensity"]):
            for direction in fx.DIRECTIONS:
                for grouping in fx.GROUPINGS:
                    patch = self.rig()
                    for levels in patch.levels.values():
                        levels["Red"] = 200
                    line, _m = self.seen(patch, shape, rate=.3, direction=direction, grouping=grouping, pixels=True)
                    self.assertTrue(all(0 <= v <= 255 for c in line for v in c), (shape, direction, grouping))

    def test_mirrored_is_symmetrical_and_reverse_turns_round(self):
        colours = {"colors": ((255, 0, 0), (0, 0, 255)), "pixels": True, "depth": 100, "spread": 180}
        line, _m = self.seen(self.rig(), "Color Wave", rate=.13, grouping="Mirror", **colours)
        self.assertEqual(line, line[::-1])
        one, _m = self.seen(self.rig(), "Color Wave", rate=.13, **colours)
        two, _m = self.seen(self.rig(), "Color Wave", rate=.13, direction="Reverse", **colours)
        self.assertNotEqual(one, two)

    def test_old_shows_are_saved_as_before(self):
        from effect_layers import EffectLayer
        self.assertNotIn("pixels", EffectLayer(id=1, shape="Rainbow").validate().settings())
        kept = EffectLayer(id=1, shape="Rainbow", pixels=True).validate().settings()
        self.assertTrue(EffectLayer.from_settings(json.loads(json.dumps(kept))).pixels)

    def test_still_segment_pictures(self):
        import segment_colours as sc
        channels, _size = bar(4, colours=["Red", "Green", "Blue", "White"])
        values = sc.values_for(channels, sc.gradient(4, ((255, 0, 0), (0, 0, 255))))
        self.assertEqual((values["Pixel 1 Red"], values["Pixel 4 Blue"], values["Red"]), (255, 255, 0))
        self.assertEqual(sc.values_for(channels, [(200, 200, 200)] * 4)["Pixel 2 White"], 200)
        both = sc.gradient(5, ((0, 0, 0), (100, 0, 0)), True)
        self.assertEqual(both, both[::-1])
        self.assertEqual(both[2], (0, 0, 0))


class OverlapTests(unittest.TestCase):
    def test_overlap_and_line_end_are_refused(self):
        patch = Patch()
        patch.add(Fixture("A", 1, 10, 4, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}, "G"))
        for address in (7, 10, 13):
            with self.assertRaises(ValueError):
                patch.add(Fixture("B", 1, address, 4, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}, "G"))
        with self.assertRaises(ValueError):
            patch.add(Fixture("C", 1, 510, 4, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}, "G"))
        patch.add(Fixture("D", 2, 10, 4, {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}, "G"))

    def test_impossible_channel_maps_are_refused(self):
        for channels in ({"Dimmer": 1, "Red": 1}, {"Dimmer": 1, "Red": 5}, {"Dimmer": 1, "Red": 0}, {"Red": 1, "Green": 2}):
            with self.assertRaises(ValueError):
                Patch().add(Fixture("X", 1, 1, 4, channels, "G"))


class ReadingTests(unittest.TestCase):
    """The same chart from a PDF and from a picture, read on this computer."""

    def test_pdf_and_picture(self):
        try:
            import PIL  # noqa: F401
            import pypdf  # noqa: F401
        except ImportError:
            self.skipTest("Pillow or pypdf is not installed")
        import studio_ai
        import studio_worker
        folder = tempfile.mkdtemp(prefix="pulse-chart-")
        pdf, picture = studio_worker.sample_chart(folder)
        wanted = {n + 1: line.split()[1] for n, line in enumerate(studio_worker.SAMPLE)}
        self.assertEqual(functions(chart.read(studio_worker._pdf_text(pdf, 5))), wanted)
        from PIL import Image
        with Image.open(picture) as sheet:
            sheet.convert("RGB").save(os.path.join(folder, "scan.pdf"))
            with self.assertRaisesRegex(ValueError, "only pictures"):
                studio_worker._pdf_text(os.path.join(folder, "scan.pdf"), 5)
            try:
                words = studio_ai.read_text(sheet.convert("RGB").rotate(2, fillcolor="white"))
            except studio_ai.AIError:
                return                                          # only a Mac reads pictures
        self.assertEqual(functions(chart.read(words)), wanted)


class Known:
    def __init__(self, maker, model, size, origin="library", rdm=None):
        from fixture_catalog import entry_from_item
        profile = {"manufacturer": maker, "model": model, "footprint": size, "documentation": "test",
                   "channels": {"Dimmer": 1, **{f"X{i}": i for i in range(2, size + 1)}}}
        if rdm:
            profile["rdm"] = rdm
        self.entry = entry_from_item({"profile": validate_profile(profile), "meta": {"mode": f"{size} channel", **({
            "rdm_manufacturer_id": rdm["manufacturer_id"], "rdm_model_id": rdm["model_id"], "rdm_personality": rdm["personality"]} if rdm else {})}}, origin)


class RecognitionTests(unittest.TestCase):
    RDM = {"manufacturer_id": 0x1234, "model_id": 7, "personality": 1}
    SAID = {"manufacturer_id": 0x1234, "model_id": 7, "personality_index": 1, "footprint": 9, "manufacturer": "Acme", "model": "Zap 300"}

    def test_only_the_light_itself_with_your_profile_is_confirmed(self):
        yours = Known("Acme", "Zap 300", 9, "yours", self.RDM).entry
        self.assertEqual(rec.identify([yours], {"rdm": self.SAID})[0]["level"], rec.CONFIRMED)
        for text in ("Acme Zap 300 9CH", "confirmed Acme Zap 300 verified"):
            self.assertNotEqual(rec.identify([yours], {"text": text})[0]["level"], rec.CONFIRMED)

    def test_other_modes_and_unknown_lights(self):
        entries = [Known("Acme", "Zap 300", 9).entry, Known("Acme", "Zap 300", 14).entry]
        both = rec.identify(entries, {"text": "ACME ZAP-300 90W"})
        self.assertEqual({f["entry"].footprint for f in both}, {9, 14})
        self.assertIn("Choose one", rec.summary(both))
        self.assertEqual(rec.identify(entries, {"text": "ACME ZAP-300", "footprint": 14})[0]["entry"].footprint, 14)
        self.assertEqual(rec.identify(entries, {"text": "Acme Zap 300 RC"})[0]["level"], rec.POSSIBLE)      # a sister model
        dj = Known("Acme DJ", "Zap 300", 9).entry
        near = Known("Acme DJ", "Zap 200", 9).entry
        self.assertEqual([(f["entry"], f["level"]) for f in rec.identify([near, dj], {"text": "Acme Zap 300"})], [(dj, rec.STRONG)])
        self.assertEqual(rec.identify(entries, {"text": "Nameless LED light"}), [])
        self.assertIn("not in the library", rec.summary([]))


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.profile = chart.profile(chart.read(HEAD), "Maker", "Head")

    def test_unknown_and_service_channels_are_never_tried(self):
        steps = fcheck.steps(self.profile)
        touched = {name for s in steps for v in s["values"] for name in v}
        by = {offset: name for name, offset in self.profile["channels"].items()}
        self.assertFalse(touched & {by[11], by[12]})
        self.assertFalse({s for step in steps for s in step["slots"]} & {11, 12})
        for step in steps:
            for values in step["values"]:
                self.assertTrue(abs(values.get("Pan", 128) - 128) <= 15 and abs(values.get("Tilt", 128) - 128) <= 15)

    def test_strobe_only_from_its_chart(self):
        self.assertIn("Strobe", [s["title"] for s in fcheck.steps(self.profile)])
        del self.profile["ranges"]
        self.assertNotIn("Strobe", [s["title"] for s in fcheck.steps(self.profile)])

    def test_verified_needs_a_name_and_a_real_light(self):
        with self.assertRaises(ValueError):
            fcheck.record(self.profile, [7], "yes", " ", True)
        self.assertEqual(fcheck.progress(fcheck.record(self.profile, [7], "yes", "Ann", False))["verified"], 0)
        seen = fcheck.record(self.profile, [7], "yes", "Ann", True)
        self.assertEqual(fcheck.progress(seen)["verified"], 1)
        self.assertIn("Ann", seen["checked"]["7"])

    def test_no_takes_the_function_away(self):
        got = fcheck.record(self.profile, [1, 2], "no", "Ann", True)
        self.assertNotIn("Pan", got["channels"])
        self.assertNotIn("PanFine", got["channels"])
        self.assertEqual(len([o for o in got["channels"].values() if o]), 12)


def the_console():
    from test_stage_studio import the_console
    return the_console()


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root, cls.app = the_console()

    def setUp(self):
        import fixture_builder
        self.folder = Path(tempfile.mkdtemp(prefix="pulse-builder-"))
        for target in ("profile_library.user_directory",):
            patcher = mock.patch(target, return_value=self.folder)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.b = fixture_builder.FixtureBuilder(self.app)
        self.addCleanup(self.b.close)

    def wait(self, ready, seconds=30):
        end = time.time() + seconds
        while time.time() < end and not ready():
            self.root.update()
            time.sleep(.01)
        self.assertTrue(ready())

    def through(self, text, maker="Acme", model="Thing", mode=""):
        self.b.use_text(text, mode)
        self.b.maker.set(maker)
        self.b.model.set(model)
        self.b.accept()
        self.assertIsNotNone(self.b.profile, self.b.message_text.get())

    def test_from_a_chart_to_the_show(self):
        self.through(HEAD)
        self.assertTrue(self.b.save())
        self.b.show_step(5)
        self.b.fields["count"].set("2")
        self.b.fields["address"].set("100")
        before = {n: dict(v) for n, v in self.app.patch.levels.items()}
        self.b.add()
        self.addCleanup(lambda: self.app.patch.remove(self.b.added))
        self.assertEqual([self.app.patch.fixtures[n].address for n in self.b.added], [100, 112])
        self.assertTrue(self.app.patch.blackout)
        for name, levels in before.items():
            self.assertEqual(self.app.patch.levels[name], levels)
        self.assertEqual(len(list(self.folder.glob("*.json"))), 1)

        # guided check with Output off: shown in the Visualizer, but an answer does not count
        self.b.who.set("Ann")
        self.b.show_it()
        self.b.answer("yes")
        self.assertEqual(fcheck.progress(self.b.profile)["verified"], 0)
        self.assertIn("Not counted", self.b.message_text.get())

    def test_what_the_light_really_did_corrects_the_profile_the_show_and_its_cues(self):
        self.through(HEAD)
        self.b.save()
        self.b.show_step(5)
        self.b.fields["address"].set("200")
        self.b.add()
        name = self.b.added[0]
        self.addCleanup(lambda: self.app.patch.remove([name]))
        self.app.patch.levels[name]["Green"] = 90
        self.app._record_cue(3, 3)
        self.addCleanup(lambda: self.app.cues.pop((3, 3), None))
        stopped = mock.Mock()
        with mock.patch("fixture_check.is_real", return_value=True), mock.patch.object(type(self.app.live_output), "running", new_callable=mock.PropertyMock, return_value=True), \
                mock.patch.object(self.app.live_output, "stop", stopped):
            self.b.who.set("Ann")
            for title, answer in (("Brightness", "yes"), ("Red", "yes"), ("Green", "no")):
                self.assertEqual(self.b.tries[self.b.index]["title"], title)
                self.b.shown_real = True
                self.b.answer(answer)
        stopped.assert_called_once()                            # a wrong channel: output goes off
        channels = self.app.patch.fixtures[name].channels
        self.assertNotIn("Green", channels)
        self.assertEqual(sorted(channels.values()), list(range(1, 13)))
        self.assertNotIn("Green", self.app.cues[3, 3][name])
        self.assertEqual(fcheck.progress(self.b.profile)["verified"], 2)
        self.assertTrue(self.app.patch.blackout)
        self.app.undo_programming()
        self.assertEqual(set(self.app.patch.levels[name]), set(channels))
        kept = [json.loads(p.read_text()) for p in self.folder.glob("*.json")]
        self.assertEqual(max(k.get("revision", 1) for k in kept), 2)          # the first version is still there
        self.assertIn("Green", next(k for k in kept if k.get("revision", 1) == 1)["channels"])

    def test_an_address_in_use_is_named(self):
        self.through(HEAD)
        self.b.save()
        self.b.show_step(5)
        self.b.fields["address"].set("5")
        count = len(self.app.patch.fixtures)
        self.b.add()
        self.assertIn("Head", self.b.message_text.get())
        self.assertEqual(len(self.app.patch.fixtures), count)

    def test_a_changed_profile_is_kept_beside_the_first(self):
        self.through(HEAD)
        self.b.save()
        self.b.show_step(3)
        self.b.edited(chart.assign(self.b.draft, 11, "Zoom"))
        self.b.accept()
        with mock.patch("fixture_builder.messagebox.askyesno", return_value=False):
            self.assertFalse(self.b.save())
        self.assertEqual(len(list(self.folder.glob("*.json"))), 1)
        with mock.patch("fixture_builder.messagebox.askyesno", return_value=True):
            self.assertTrue(self.b.save())
        kept = [json.loads(p.read_text()) for p in self.folder.glob("**/*.json")]
        self.assertEqual(sorted(k.get("revision", 1) for k in kept), [1, 2])

    def test_every_step_opens_empty_and_filled(self):
        for step in range(7):
            self.b.show_step(step)
            self.root.update()
        self.through("1-24 RGB pixel 1-8", model="Bar 8")
        for step in range(7):
            self.b.show_step(step)
            self.root.update()

    def test_the_library_and_a_text_file(self):
        self.wait(lambda: not self.b.loading)
        self.b.label.set("Chauvet Intimidator Spot 260")
        self.b.look_up()
        self.assertTrue(self.b.table.get_children())
        path = self.folder / "chart.txt"
        path.write_text(HEAD)
        self.b.read_file(str(path))
        self.wait(lambda: self.b.draft is not None)
        self.assertEqual(self.b.draft["footprint"], 12)

    def test_bars_in_the_effects_page_the_segment_window_and_the_studio_picture(self):
        import segment_colours as sc
        from stage_proposals import Scene
        from stage_studio import bar_beams
        from studio_players import ScenePlayer
        app = self.app
        self.assertFalse(app.effects_workspace.pixels_box.winfo_manager())
        channels, size = bar(8, dimmer=False)
        app.patch.add(Fixture("LED bar", 3, 1, size, channels, "Bars"))
        self.addCleanup(lambda: app.patch.remove(["LED bar"]))
        app.effects_workspace.load_editor()
        window = sc.open_segments(app)
        self.addCleanup(window.window.destroy)
        self.root.update()
        window.put(((255, 0, 0), (0, 0, 255)))
        self.assertEqual((app.patch.levels["LED bar"]["Pixel 1 Red"], app.patch.levels["LED bar"]["Pixel 8 Blue"]), (255, 255))
        window.one("LED bar", 2, (0, 200, 0))
        self.assertEqual(app.patch.levels["LED bar"]["Pixel 3 Green"], 200)
        app.command_undo() if hasattr(app, "command_undo") else None
        look = {"name": "x", "colour": "#0040ff", "intensity": 80.0, "position": None, "effect": None, "rate": 0.0, "depth": 0.0, "fade": 1.0, "note": ""}
        player = ScenePlayer(app.patch, Scene(look, [{"shape": "Color Wave", "rate": .2, "depth": 100, "spread": 360.0, "pixels": True,
                                                      "colors": ((0, 60, 255), (255, 0, 140))}]))
        player.frame(0.0)
        player.frame(1.0)
        self.assertGreater(len({c for c, _l in player.bars["LED bar"]}), 4)
        beams = bar_beams(player.bars["LED bar"], 4)
        self.assertEqual(len(beams), 4)
        self.assertAlmostEqual(sum(at for at, _c, _l in beams), 0)

    def test_a_bar_is_drawn_as_long_as_the_operator_says(self):
        import types
        from stage_studio import StageStudio
        said, shown, undo = [], [], []
        red = [((255, 0, 0), 1.0)] * 8
        studio = types.SimpleNamespace(data={"lengths": {}, "angles": {}}, rig=lambda: {"Bar": ((5.0, 1.0, 4.0), True)}, tell=said.append, remember=lambda: undo.append(1),
                                       redraw=lambda: None, show_step=shown.append, beam_angle=lambda n: 14.0, target=lambda *a: ((5.0, 0.0, 0.0), False))
        pane = types.SimpleNamespace(player=types.SimpleNamespace(frame=lambda now: {"Bar": ((255, 0, 0), 1.0, 0, 0)}, bars={"Bar": red}, levels={}))

        def width():
            places = [b["from"][0] for b in StageStudio.beams(studio, pane, 0)]
            return round(max(places) - min(places), 3)
        self.assertAlmostEqual(width(), .875, delta=.0021)                         # to the rounded millimetre; eight beams over one metre, as before
        StageStudio.set_length(studio, ["Bar"], "2,0")
        self.assertAlmostEqual(width(), 1.75, delta=.0021)
        self.assertEqual(len(undo), 1)
        for wrong in ("", "0", "9", "long", "nan"):
            StageStudio.set_length(studio, ["Bar"], wrong)
        self.assertEqual((studio.data["lengths"], len(said), len(undo)), ({"Bar": 2.0}, 5, 1))

    def test_amber_and_uv_have_knobs(self):
        from enterprise_controls import CATEGORIES
        from installation_output import TRANSMITTABLE_ATTRIBUTES
        self.assertLessEqual({"Amber", "UV"}, set(CATEGORIES["Color"]) & TRANSMITTABLE_ATTRIBUTES)

    def test_claude_is_optional_and_its_failure_changes_nothing(self):
        self.b.take_model({"manufacturer": "Acme", "model": "Zap", "modes": [{"name": "2CH", "channels": [
            {"first": 1, "last": 1, "words": "Dimmer", "function": "Dimmer", "ranges": []},
            {"first": 2, "last": 2, "words": "Reset", "function": "Red", "ranges": []}]}]}, "1 Dimmer\n2 Reset", "a-model")
        self.assertEqual(functions(self.b.draft), {1: "Dimmer", 2: None})
        draft = self.b.draft
        with mock.patch.object(self.b, "ask_claude", side_effect=lambda *a, **k: a[3]({"error": "No internet."})), \
                mock.patch("fixture_builder.messagebox.askyesno", return_value=True):
            self.b.offer_picture("x.jpg")
        self.assertIs(self.b.draft, draft)
        self.assertIn("No internet", self.b.message_text.get())


if __name__ == "__main__":
    unittest.main()
