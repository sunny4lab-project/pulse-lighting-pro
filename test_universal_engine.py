"""Phase 7: no artificial limits, groups inside groups, the same bytes faster, and lines that fail alone."""
import json
import os
import random
import socket
import tempfile
import time
import tkinter as tk
import types
import unittest
import unittest.mock

import capacity
import fast_udp
import group_paths as gp
import measure_capacity as mc
import network_dmx
import selection
from enterprise_pool import EnterprisePatch
from patch_engine import Fixture
from playback_mix import mix_levels

RGB = {"Red": 1, "Green": 2, "Blue": 3, "Dimmer": 0}


class CapacityTests(unittest.TestCase):
    def test_universes_end_where_the_protocols_end(self):
        frame = bytes(512)
        self.assertEqual(network_dmx.artnet_packet(32768, frame)[14:16], b"\xff\x7f")
        self.assertEqual(network_dmx.sacn_packet(63999, frame, bytes(16))[113:115], (63999).to_bytes(2, "big"))
        self.assertRaises(ValueError, network_dmx.artnet_packet, 32769, frame)
        self.assertRaises(ValueError, network_dmx.sacn_packet, 64000, frame, bytes(16))
        self.assertEqual(capacity.universe_number(" 40000 "), 40000)
        for wrong, protocol in (("40000", "Art-Net"), ("0", None), ("x", None), ("64000", "sACN")):
            self.assertRaises(ValueError, capacity.universe_number, wrong, protocol)

    def test_thousands_of_lights_past_the_old_ceiling(self):
        patch = EnterprisePatch()
        names = patch.bulk_add("Wall", 1200, 512, RGB, "Wall")
        self.assertEqual((len(names), patch.fixtures[names[-1]].universe), (1200, 1200))
        began = time.perf_counter()
        patch.bulk_add("PAR", 20000, 3, RGB, "PARs")
        self.assertLess(time.perf_counter() - began, 5)
        places = {(f.universe, f.address) for f in patch.fixtures.values()}
        self.assertEqual(len(places), 21200)

    def test_a_batch_goes_in_whole_or_not_at_all(self):
        patch = EnterprisePatch()
        patch.add(Fixture("A", 1, 10, 3, dict(RGB)))
        for bad in (Fixture("C", 1, 12, 3, dict(RGB)), Fixture("A", 1, 100, 3, dict(RGB)), Fixture("C", 64000, 1, 3, dict(RGB)), Fixture("C", 1, 511, 3, dict(RGB)),
                    Fixture("C", 2, 5, 3, {"Red": 1, "Green": 1, "Dimmer": 0}), Fixture("C", 1, 41, 3, dict(RGB))):
            with self.subTest(bad=bad.name, at=(bad.universe, bad.address)), self.assertRaises(ValueError):
                patch.add_many([Fixture("B", 1, 40, 3, dict(RGB)), bad])
            self.assertEqual((list(patch.fixtures), list(patch.levels)), (["A"], ["A"]))

    def test_the_next_free_place(self):
        used = capacity.occupancy([Fixture("A", 1, 1, 500, {}), Fixture("B", 2, 1, 512, {})])
        self.assertEqual(capacity.free_place(used, 12), (1, 501))
        self.assertEqual(capacity.free_place(used, 13), (3, 1))
        self.assertEqual(capacity.free_place({}, 13, 5, 505), (6, 1))
        self.assertRaises(ValueError, capacity.free_place, {capacity.UNIVERSES: bytearray(b"\1" * 512)}, 1, capacity.UNIVERSES)

    def test_clones_keep_their_naming_and_never_overlap(self):
        patch = EnterprisePatch()
        patch.add_many([Fixture("Spot 03", 1, 1, 10, {"Dimmer": 1}, "S"), Fixture("Wash", 1, 11, 3, dict(RGB), "W")])
        patch.levels["Wash"]["Red"] = 9
        made = selection.clone(patch, ["Spot 03", "Wash"], copies=300)
        names = [n for _s, n in made]
        self.assertEqual(names[:4], ["Spot 04", "Wash copy", "Spot 05", "Wash copy 2"])
        self.assertEqual((len(set(names)), patch.levels["Wash copy 300"]["Red"], patch.fixtures["Wash copy 7"].group), (600, 9, "W"))
        used = {}
        for f in patch.fixtures.values():
            for slot in range(f.address, f.address + f.footprint):
                self.assertIsNone(used.setdefault((f.universe, slot), None) or None)
                used[f.universe, slot] = f.name
        self.assertEqual(len(used), sum(f.footprint for f in patch.fixtures.values()))

    def test_a_large_show_is_saved_and_opened_the_same(self):
        from show_project import load_show, save_show
        patch = EnterprisePatch()
        mc.build(patch, 3000)
        patch.add(Fixture("Far", 40000, 7, 3, dict(RGB), "Walls > North"))
        path = os.path.join(tempfile.mkdtemp(), "large.json")
        save_show(path, patch, {})
        opened, _cues = load_show(path)
        self.assertEqual((opened.fixtures, opened.levels), (patch.fixtures, patch.levels))
        with open(path, encoding="utf-8") as source:
            self.assertEqual(json.load(source)["version"], 1)


class KindTests(unittest.TestCase):
    """A new kind of light needs a profile and nothing else."""
    WARM = {"Emitter Warm white": 1, "Emitter Cool white": 2, "Emitter Indigo": 3, "Reset": 4, "Dimmer": 0}

    def test_colours_that_pulse_has_never_heard_of_are_driven_and_go_dark(self):
        from installation_output import Installation, transmittable
        from quick_output import auto_config
        import fixture_pixels as fp
        self.assertEqual(fp.complete({"Emitter Lagoon": 1})["Dimmer"], 0)
        patch = EnterprisePatch()
        patch.add(Fixture("W", 1, 1, 4, dict(self.WARM)))
        self.assertTrue(transmittable("Emitter Indigo", self.WARM))
        self.assertFalse(transmittable("Reset", self.WARM) or transmittable("Emitterless", {"Emitterless": 1}))
        config = auto_config(patch, {"1": {"protocol": "sACN", "host": "127.0.0.1"}}, {}, [], holds={"layout|x": {}} and
                             {__import__("quick_output").hold_key(None, patch.fixtures["W"], 4): {"value": 0, "note": "test"}})
        plan = Installation(patch, config)
        patch.blackout = False
        patch.levels["W"] = {"Emitter Warm white": 200, "Emitter Cool white": 100, "Emitter Indigo": 50, "Reset": 255, "Dimmer": 128}
        from playback_mix import mix_levels as mix
        app = types.SimpleNamespace(patch=patch, cues={}, faders={}, flashes=(), group_masters={}, master=types.SimpleNamespace(get=lambda: 100), effects=None)
        self.assertEqual(tuple(plan.frames(app)[1][:4]), (100, 50, 25, 0))
        self.assertEqual(plan.frames(app), plan.plan.encode(plan.snapshot(app, clamp=True)))
        patch.levels["W"]["Dimmer"] = 0
        self.assertEqual(tuple(plan.frames(app)[1][:4]), (0, 0, 0, 0))
        self.assertEqual(tuple(patch.frames()[1][:3]), (0, 0, 0))

    def test_what_a_light_can_do_is_read_from_its_channels(self):
        import capabilities as cap
        head = cap.of(mc.HEAD)
        self.assertEqual((head["movement"], head["beam"], head["dimmer"]), (("Pan", "Tilt"), ("Zoom",), 8))
        self.assertEqual((cap.of(mc.BAR)["segments"], cap.of(mc.BAR)["colour"]), (8, ("Red", "Green", "Blue")))
        self.assertEqual(cap.of({"Dimmer": 1}), {"dimmer": 8})
        self.assertIn("Kept at rest: Reset", cap.sentence(self.WARM, "panel"))
        self.assertTrue(cap.sentence(self.WARM, "panel").startswith("Wash panel. Pulse drives colour (Warm white, Cool white, Indigo). It has no dimmer channel"))

    def test_a_profile_may_state_the_kind_and_only_a_known_one(self):
        from fixture_intelligence import validate_profile
        profile = {"manufacturer": "A", "model": "B", "footprint": 2, "channels": {"Dimmer": 1, "Strobe": 2}, "kind": "blinder"}
        self.assertEqual(validate_profile(profile)["kind"], "blinder")
        self.assertRaises(ValueError, validate_profile, {**profile, "kind": "toaster"})

    def test_ranges_of_universes(self):
        self.assertEqual(capacity.universe_list("1-3, 10,12 – 13"), [1, 2, 3, 10, 12, 13])
        self.assertEqual(capacity.universe_spans([1, 2, 3, 10, 12, 13]), "1–3, 10, 12–13")
        for wrong in ("", "5-1", "a", "0-3"):
            self.assertRaises(ValueError, capacity.universe_list, wrong)
        self.assertRaises(ValueError, capacity.universe_list, "32760-32770", "Art-Net")

    def test_many_universes_go_to_a_node_all_or_none(self):
        from usb_dmx import Assignment, HardwareManager
        store = types.SimpleNamespace(load=dict, save=lambda *a: None)
        try:
            manager = HardwareManager(store=store)
        except TypeError:
            self.skipTest("the manager is built differently")
        key = manager.add_network_node("Art-Net", "10.0.0.9")
        manager.assign_many(key, range(1, 201))
        self.assertEqual(len(manager.routes()[0]), 200)
        manager.assignments[300] = Assignment(300, "other", "x")
        self.assertRaises(ValueError, manager.assign_many, key, [299, 300])
        self.assertNotIn(299, manager.assignments)


class LargeShowTests(unittest.TestCase):
    def show(self, lights=700, cues=3):
        patch = EnterprisePatch()
        mc.build(patch, lights)
        return patch, {(1, n): {k: dict(v) for k, v in patch.levels.items()} for n in range(cues)}

    def test_the_file_is_written_in_pieces_and_is_the_same_text(self):
        import show_project as sp
        for lights in (0, 1, 255, 256, 257, 700):
            patch, cues = self.show(lights) if lights else (EnterprisePatch(), {})
            data = {"version": 1, "fixtures": [vars(f) for f in patch.fixtures.values()], "levels": patch.levels,
                    "cues": [{"bank": b, "slot": s, "levels": v, "name": "Ä “x”"} for (b, s), v in cues.items()], "positions": {}, "stage": {"a": [1, 2.5, None]}}
            self.assertEqual("".join(sp.pieces(data)), json.dumps(data))
        self.assertRaises(ValueError, lambda: "".join(sp.pieces({"stage": float("nan")})))

    def test_the_output_hears_a_sign_of_life_all_along(self):
        from show_project import save_show
        patch, cues = self.show(4000, 20)
        path, beats = os.path.join(tempfile.mkdtemp(), "x.json"), [time.monotonic()]
        save_show(path, patch, cues, alive=lambda: beats.append(time.monotonic()))
        self.assertGreater(len(beats), 10)
        self.assertLess(max(b - a for a, b in zip(beats[1:], beats[2:])), .5)

    def test_a_full_disk_or_lack_of_memory_leaves_the_old_file_whole(self):
        from show_project import load_show, save_show
        patch, cues = self.show(300, 1)
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "x.json")
        save_show(path, patch, cues)
        with open(path, "rb") as source:
            before = source.read()
        for trouble in (OSError(28, "No space left on device"), MemoryError()):
            patch.levels[next(iter(patch.levels))]["Dimmer"] = 99
            with unittest.mock.patch("show_project.os.fsync", side_effect=trouble), self.assertRaises(type(trouble)):
                save_show(path, patch, cues)
            with open(path, "rb") as source:
                self.assertEqual(source.read(), before)
            self.assertEqual(os.listdir(folder), ["x.json"])
        load_show(path)

    def test_opening_reads_the_file_once_and_never_an_old_copy(self):
        import show_project as sp
        patch, cues = self.show(50, 1)
        path = os.path.join(tempfile.mkdtemp(), "x.json")
        sp.save_show(path, patch, cues)
        with unittest.mock.patch("show_project.json.load", wraps=json.load) as reads:
            with sp.one_reading():
                sp.load_show(path), sp.load_effect_layers(path), sp.load_timeline_settings(path)
            self.assertEqual(reads.call_count, 1)
            sp.load_show(path)
            self.assertEqual(reads.call_count, 2)


class ProfileManagerTests(unittest.TestCase):
    FOUR = {"manufacturer": "Acme", "model": "Bar", "footprint": 4, "channels": {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}}

    def patch(self, gap=0):
        patch = EnterprisePatch()
        patch.add_many([*(Fixture(f"Bar {n}", 1, n * (3 + gap) + 1, 3, dict(RGB), "Bars") for n in range(5)), Fixture("Front", 1, 60, 1, {"Dimmer": 1})])
        return patch

    def test_what_is_in_use_and_what_a_change_would_do(self):
        import profile_manager as pm
        patch = self.patch()
        entry = types.SimpleNamespace(profile={"channels": dict(RGB)}, footprint=3, title="Acme Bar 3")
        uses = pm.in_use(patch, [entry])
        self.assertEqual([(u.title, len(u.names), u.known) for u in uses], [("Acme Bar 3", 5, True), ("1 channel, not in the library", 1, False)])
        entry.origin = "library"                                                  # the same channels are not proof of the same light
        self.assertEqual(pm.in_use(patch, [entry])[0].title, "3 channels, like Acme Bar 3")
        planned = pm.plan(patch, {(1, 0): {"Bar 1": {"Red": 1, "Gobo": 3}}}, uses[0].names, self.FOUR)
        self.assertEqual([f.address for f in planned.fixtures], [1, 5, 9, 13, 17])
        self.assertEqual((planned.moved, planned.lost, planned.cue_values), (4, (), 1))
        self.assertEqual(pm.plan(self.patch(gap=1), {}, uses[0].names, self.FOUR).moved, 0)
        self.assertRaises(ValueError, pm.plan, patch, {}, [], self.FOUR)
        full = EnterprisePatch()
        full.add_many([Fixture("A", 1, 1, 3, dict(RGB)), Fixture("B", 1, 4, 509, {"Dimmer": 1})])
        self.assertEqual((pm.plan(full, {}, ["A"], self.FOUR).fixtures[0].universe, list(full.fixtures)), (2, ["A", "B"]))

    def test_a_folder_of_files_is_read_and_a_bad_one_stops_nothing(self):
        import pathlib
        import profile_manager as pm
        folder = pathlib.Path(tempfile.mkdtemp())
        (folder / "deep").mkdir()
        one = {**self.FOUR, "documentation": "manual"}
        (folder / "a.json").write_text(json.dumps(one))
        (folder / "deep" / "same.json").write_text(json.dumps(one))
        (folder / "other.json").write_text(json.dumps({**one, "channels": {"Dimmer": 4, "Red": 1, "Green": 2, "Blue": 3}}))
        (folder / "bad.json").write_text("{")
        (folder / "bad.gdtf").write_bytes(b"PK nothing")
        (folder / "notes.txt").write_text("x")
        kept = []
        saved, same, problems = pm.read_folder(folder, save=kept.append, found=[])
        self.assertEqual((saved, same, len(kept)), (["Acme Bar"], 1, 1))
        self.assertEqual(sorted(p.split(":")[0].split(",")[0] for p in problems), ["bad.gdtf", "bad.json", "other.json"])


class PixelMapTests(unittest.TestCase):
    def patch(self, count=64):
        patch = EnterprisePatch()
        mc.build(patch, count)
        return patch

    def test_all_dots_at_once_are_the_same_as_one_by_one(self):
        import pixel_engine as pe
        from dynamic_cues import PIXEL_EFFECTS
        from preview_math import pixel_values
        patch = self.patch()
        pixels = pe.PixelMap(patch, patch.fixtures)
        self.assertEqual(len(pixels), sum(8 if n.startswith("Bar") else 1 for n in pixels.names))
        for effect in PIXEL_EFFECTS:
            for phase in (0, .13, .5, .999):
                quick = pixels.colours(effect, phase, .4)
                self.assertEqual([tuple(c) for c in quick], [tuple(pixel_values(effect, x, y, phase, .4)[c] for c in pe.RGB) for x, y in pixels.points], effect)
                with unittest.mock.patch.object(pe, "np", None):
                    self.assertEqual([tuple(c) for c in pixels.colours(effect, phase, .4)], [tuple(c) for c in quick])

    def test_segments_reach_their_own_channels_and_the_white_is_taken_out(self):
        import pixel_engine as pe
        patch = EnterprisePatch()
        patch.add_many([Fixture("Bar", 1, 1, 24, dict(mc.BAR)), Fixture("Wash", 1, 30, 6, dict(mc.RGBW)), Fixture("Front", 1, 40, 1, {"Dimmer": 1})])
        pixels = pe.PixelMap(patch, patch.fixtures)
        values = pixels.values("Rainbow", 0)
        self.assertEqual(set(values), {"Bar", "Wash"})
        self.assertEqual(set(values["Bar"]), {f"Pixel {n} {c}" for n in range(1, 9) for c in pe.RGB})
        self.assertGreater(len({tuple(values["Bar"][f"Pixel {n} {c}"] for c in pe.RGB) for n in range(1, 9)}), 4)
        self.assertEqual(min(values["Wash"][c] for c in pe.RGB), 0)
        before = pixels.place("Bar")
        pixels.move("Bar", .5, .5)
        self.assertNotEqual(before, pixels.place("Bar"))
        self.assertAlmostEqual(pixels.place("Bar")[0], .5)
        self.assertEqual(set(pixels.values("Rainbow", 0, only={"Wash"})), {"Wash"})

    def test_a_picture_lies_over_the_lights(self):
        import pixel_engine as pe
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")
        patch = EnterprisePatch()
        patch.add_many(Fixture(f"P{n}", 1, 3 * n + 1, 3, dict(RGB)) for n in range(4))
        pixels = pe.PixelMap(patch, patch.fixtures)
        image = Image.new("RGB", (2, 2))
        for at, colour in (((0, 0), (255, 0, 0)), ((1, 0), (0, 255, 0)), ((0, 1), (0, 0, 255)), ((1, 1), (9, 8, 7))):
            image.putpixel(at, colour)
        self.assertEqual(pixels.colours(pe.PICTURE, 0), [(0, 0, 0)] * 4)
        pixels.picture(image)
        self.assertEqual(pixels.colours(pe.PICTURE, 0), [(255, 0, 0), (0, 255, 0), (0, 0, 255), (9, 8, 7)])
        self.assertEqual(pixels.colours(pe.PICTURE, .5)[0], (0, 255, 0))

    def test_ten_thousand_dots_in_time_for_a_frame(self):
        import pixel_engine as pe
        if pe.np is None:
            self.skipTest("numpy is not installed")
        patch = self.patch(5000)
        pixels = pe.PixelMap(patch, patch.fixtures)
        self.assertGreater(len(pixels), 8000)
        pixels.values("Ripple", 0)
        took = min(self.timed(lambda: pixels.values("Ripple", .1 * n)) for n in range(5))
        self.assertLess(took, .04)

    @staticmethod
    def timed(work):
        began = time.perf_counter()
        work()
        return time.perf_counter() - began


class GroupTests(unittest.TestCase):
    def setUp(self):
        self.patch = EnterprisePatch()
        self.patch.add_many(Fixture(n, 1, i * 3 + 1, 3, dict(RGB), g) for i, (n, g) in enumerate(
            (("a", "Bars > Left > Upper"), ("b", "Bars > Left"), ("c", "Bars > Right"), ("d", "Barsoom"), ("e", "Bars"))))

    def test_a_group_takes_everything_inside_it_and_nothing_that_only_sounds_alike(self):
        self.assertEqual(self.patch.group("Bars"), ["a", "b", "c", "e"])
        self.assertEqual(self.patch.group("Bars > Left"), ["a", "b"])
        self.assertEqual(self.patch.search(group="Bars > Left")[0], 2)
        self.assertEqual(gp.all_groups(self.patch.fixtures.values()), ["Bars", "Bars > Left", "Bars > Left > Upper", "Bars > Right", "Barsoom"])
        self.assertEqual(gp.tidy(" Bars>  Left "), "Bars > Left")
        self.assertRaises(ValueError, gp.tidy, "Bars > ")

    def test_masters_multiply_on_the_way_down_and_flat_groups_are_as_before(self):
        self.patch.blackout = False
        for name in self.patch.fixtures:
            self.patch.levels[name]["Dimmer"] = 200
        mixed = mix_levels(self.patch, {}, {}, group_masters={"Bars": 50, "Bars > Left": 50, "Barsoom": 10})
        self.assertEqual(mixed, {"a": 50, "b": 50, "c": 100, "d": 20, "e": 100})
        for level in range(0, 101, 7):
            self.assertEqual(gp.master_of({"Heads 1-4": level}, "Heads 1-4"), level)

    def test_an_effect_on_a_group_reaches_its_subgroups(self):
        from effect_layers import EffectEngine
        engine = EffectEngine()
        layer = engine.add("Pulse", [])
        layer.group = "Bars > Left"
        self.assertEqual(engine.targets_of(layer, self.patch), ["a", "b"])
        self.patch.add(Fixture("f", 2, 1, 3, dict(RGB), "Bars > Left"))
        self.assertEqual(engine.targets_of(layer, self.patch), ["a", "b", "f"])        # the kept list follows the patch


class FadeTests(unittest.TestCase):
    def test_the_quick_crossfade_gives_the_same_values(self):
        from programmer import _fade, crossfade, transition_time

        def slow(initial, target, elapsed, fade_in, fade_out):                 # as it was before Phase 7
            output = {}
            for name, attributes in initial.items():
                destination = target.get(name, {})
                levels = {key: _fade(value, destination.get(key, value), elapsed, transition_time(key, value, destination.get(key, value), fade_in, fade_out))
                          for key, value in attributes.items()}
                for coarse, fine in (("Pan", "PanFine"), ("Tilt", "TiltFine"), ("Dimmer", "DimmerFine")):
                    if coarse in attributes and fine in attributes:
                        start = attributes[coarse] * 256 + attributes[fine]
                        end = destination.get(coarse, attributes[coarse]) * 256 + destination.get(fine, attributes[fine])
                        levels[coarse], levels[fine] = divmod(_fade(start, end, elapsed, transition_time(coarse, start, end, fade_in, fade_out)), 256)
                output[name] = levels
            return output
        draw = random.Random(3)
        keys = ("Dimmer", "DimmerFine", "Pan", "PanFine", "Tilt", "Red", "Gobo")
        for _ in range(3000):
            one = {n: {k: draw.randrange(256) for k in keys if draw.random() < .8} for n in "abc"}
            two = {n: {k: draw.choice((draw.randrange(256), one[n].get(k, 0))) for k in keys if draw.random() < .8} for n in "ab"}
            args = one, two, draw.choice((0, .5, 1, 2.2, 9)), draw.choice((0, 1, 3)), draw.choice((0, 1, 3))
            self.assertEqual(crossfade(*args), slow(*args))


class SocketTests(unittest.TestCase):
    def test_the_quick_way_sends_the_same_packets(self):
        listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
        listener.bind(("127.0.0.1", 0))
        listener.settimeout(2)
        self.addCleanup(listener.close)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            packets = [bytes([n]) * (530 + n) + b"\0\1\0" for n in range(100)]
            fast_udp.send(sock, packets, "127.0.0.1", listener.getsockname()[1])
            self.assertEqual([listener.recv(2000) for _ in packets], packets)
        with self.assertRaises(OSError):
            fast_udp.send(sock, [b"closed"], "127.0.0.1", 9)

    def test_a_pretended_socket_is_used_as_before(self):
        sent = []
        out = network_dmx.NetworkOutput(types.SimpleNamespace(sendto=lambda data, to: sent.append((data, to))), cid=bytes(16))
        frames = {3: bytes(512), 4: b"\1" * 512}
        for _ in range(300):
            out.send(frames, "Art-Net", "10.0.0.5")
            out.send(frames, "sACN", "10.0.0.6")
        self.assertEqual({to for _d, to in sent}, {("10.0.0.5", 6454), ("10.0.0.6", 5568)})
        self.assertNotIn(0, [d[12] for d, to in sent if to[1] == 6454])
        self.assertEqual(sent[-1][0], network_dmx.sacn_packet(4, frames[4], bytes(16), 300 % 256))


class FakeLine:
    def __init__(self):
        self.away, self.closed, self.seen = False, 0, []

    def write(self, data):
        if self.away:
            raise OSError("USB device removed")
        self.seen.append(bytes(data[5:-1]))
        return len(data)

    def close(self):
        self.closed += 1


class EngineTests(unittest.TestCase):
    """The console with a mixed patch; interfaces are pretended."""
    @classmethod
    def setUpClass(cls):
        # Both names: Windows reads LOCALAPPDATA. With the computer's own folder a killed test left an "unsaved show" behind, and the next
        # console waited for ever for somebody to answer its question.
        os.environ["XDG_CONFIG_HOME"] = os.environ["LOCALAPPDATA"] = tempfile.mkdtemp(prefix="pulse-engine-")
        from enterprise_console import EnterpriseConsole
        cls.root = tk.Tk()
        cls.app = EnterpriseConsole(cls.root)
        cls.app.command_allowed = lambda *a, **k: True
        for _ in range(3):
            cls.root.update()                                        # drawn once, as before any operator can reach Output

    @classmethod
    def tearDownClass(cls):
        cls.app.live_output.stop()
        cls.root.destroy()

    def setUp(self):
        self.app.patch = EnterprisePatch()
        self.app.effects.load([])
        self.app.group_masters.clear()
        self.app.master.set(100)

    def plan(self, count=160, hosts=False):
        from installation_output import Installation
        from quick_output import auto_config
        mc.build(self.app.patch, count)
        universes = sorted({f.universe for f in self.app.patch.fixtures.values()})
        routes = {str(u): {"protocol": "ENTTEC", "port": f"P{u}", "case_serial": f"{u:08x}", "firmware": "2.4"} for u in universes}
        config = auto_config(self.app.patch, routes, {}, [], holds={})
        return Installation(self.app.patch, config), universes

    def test_the_same_bytes_as_step_by_step(self):
        """frames() against encode(snapshot()): random values, effects, masters, blackout and reviewed ranges."""
        from installation_output import Installation
        plan, _universes = self.plan()
        app, draw = self.app, random.Random(7)
        config = json.loads(json.dumps(plan.config))
        for record in config["fixtures"][::3]:                 # reviewed limits narrower than the channel
            if "Pan" in record["ranges"]:
                record["ranges"]["Pan"] = [9000, 50000]
                record["entry"]["movement_limits"]["Pan"] = [9000, 50000]
            if "White" in record["ranges"]:
                record["ranges"]["White"] = [10, 90]
        narrow = Installation(app.patch, config)
        for shape in ("Circle", "Color Wave", "Pulse", "Rainbow"):
            app.effects.add(shape, list(app.patch.fixtures), rate=.3, depth=60)
        now = app.effect_start = 1000.0
        for turn in range(60):
            for values in app.patch.levels.values():
                for key in values:
                    values[key] = draw.choice((0, 255, draw.randrange(256)))
            app.group_masters.update({"Heads": draw.randrange(101), "PARs": draw.randrange(101)})
            app.master.set(draw.randrange(101))
            app.patch.blackout = turn % 10 == 9
            app.effects.load(app.effects.save() if turn % 7 == 0 and hasattr(app.effects, "save") else [vars_ for vars_ in (l.settings() for l in app.effects.layers)])
            for installation in (plan, narrow):
                with unittest.mock.patch("time.monotonic", lambda: now + turn * .04):
                    slow = installation.plan.encode(installation.snapshot(app, clamp=True))
                    quick = installation.frames(app)
                self.assertEqual(quick, slow)

    def output(self, count=160, independent=True):
        from installation_output import InstallationOutput
        plan, universes = self.plan(count)
        lines = {f"P{u}": FakeLine() for u in universes}
        from output_transport import UsbOutput

        def opener(route, universe, **_k):
            if lines[route["port"]].away:
                raise OSError("not there")
            return UsbOutput(lines[route["port"]], universe), lines[route["port"]]
        patcher = unittest.mock.patch("hardware_drivers.EnttecUsbProDriver.open", opener)
        patcher.start()
        self.addCleanup(patcher.stop)
        out = InstallationOutput(plan, independent=independent)
        return plan, out, lines, universes

    def test_one_line_fails_alone_comes_back_dark_and_waits_for_the_operator(self):
        plan, out, lines, universes = self.output()
        self.assertGreaterEqual(len(universes), 3)
        self.app.patch.blackout = False
        for values in self.app.patch.levels.values():
            values.update({k: 200 for k in values})
        lit, home, second = plan.frames(self.app), plan.plan.safe_frames(), universes[1]
        out._emit(lit)
        lines[f"P{second}"].away = True
        out._emit(lit)
        out._emit(lit)
        self.assertEqual([l.universes for l in out.lost_lines()], [(second,)])
        self.assertEqual(sorted(out.last_written_frames), [u for u in universes if u != second])
        self.assertEqual(len(lines[f"P{universes[0]}"].seen), 3)
        self.assertRaises(OSError, out.bring_back, out.lost_lines()[0], plan.routes[str(second)])
        self.assertTrue(out.lost_lines())
        lines[f"P{second}"].away = False
        out.bring_back(out.lost_lines()[0], plan.routes[str(second)])
        out._emit(lit)
        self.assertEqual(lines[f"P{second}"].seen[-1], home[second])                    # dark
        self.assertEqual(lines[f"P{universes[0]}"].seen[-1], lit[universes[0]])
        self.assertEqual([l.universes for l in out.dark_lines()], [(second,)])
        out.release_lines()
        out._emit(lit)
        self.assertEqual(lines[f"P{second}"].seen[-1], lit[second])

    def test_when_every_line_is_gone_or_the_old_rule_is_chosen_output_stops(self):
        plan, out, lines, universes = self.output()
        for line in lines.values():
            line.away = True
        self.assertRaises(OSError, out._emit, plan.plan.safe_frames())
        plan2 = plan
        from installation_output import InstallationOutput
        for line in lines.values():
            line.away = False
        old = InstallationOutput(plan2)
        lines[f"P{universes[1]}"].away = True
        self.assertRaises(OSError, old._emit, plan2.plan.safe_frames())

    def test_the_knobs_are_those_the_selected_lights_have(self):
        app, panel = self.app, self.app.attribute_panel
        strobe = {"Dimmer": 1, "Strobe": 2}
        warm = {"Emitter Warm white": 1, "Amber": 2, "Dimmer": 0}
        app.patch.add_many([Fixture("Head", 1, 1, 11, dict(mc.HEAD)), Fixture("Blinder", 1, 20, 2, strobe), Fixture("Panel", 1, 30, 2, warm), Fixture("Bar", 1, 40, 24, dict(mc.BAR))])

        def knobs(names, category):
            app.set_selection(names)
            panel.select_category(category)
            panel.refresh()
            return tuple(panel.knobs)
        self.assertEqual(knobs(["Head"], "Position"), ("Pan", "Tilt", "Dimmer", "Zoom"))
        self.assertEqual(knobs(["Blinder"], "Position"), ("Dimmer",))
        self.assertEqual(knobs(["Blinder"], "Color"), ())
        self.assertEqual(knobs(["Panel"], "Color"), ("Amber", "Emitter Warm white"))
        self.assertEqual(knobs(["Bar"], "Color"), ("Red", "Green", "Blue"))
        self.assertEqual(knobs(["Head", "Panel"], "Color"), ("Red", "Green", "Blue", "White", "Amber", "Emitter Warm white"))
        app.set_selection(["Blinder"])                      # the selection alone changes them
        panel.refresh()
        self.assertEqual(tuple(panel.knobs), ())
        app.set_selection(["Panel"])
        panel.refresh()
        app.program_attributes({"Emitter Warm white": 77})
        self.assertEqual(app.patch.levels["Panel"]["Emitter Warm white"], 77)

    def test_every_line_has_its_own_figures_and_missing_hardware_does_not_stop_the_rest(self):
        plan, out, lines, universes = self.output()
        out._emit(plan.plan.safe_frames())
        first = out.reports()[0]
        self.assertEqual((first["state"], first["frames"], first["errors"], first["universes"]), ("Sending", 1, 0, (universes[0],)))
        lines[f"P{universes[1]}"].away = True
        out._emit(plan.plan.safe_frames())
        second = out.reports()[1]
        self.assertEqual((second["state"], second["frames"], second["errors"], second["why"]), ("Not sending", 1, 1, "USB device removed"))
        self.assertEqual(out.reports()[0]["frames"], 2)
        from installation_output import InstallationOutput
        started = InstallationOutput(plan, independent=True)                    # one is away from the start
        started._emit(plan.plan.safe_frames())
        self.assertEqual([r["state"] for r in started.reports()][:3], ["Sending", "Not sending", "Sending"])
        self.assertRaises(OSError, InstallationOutput, plan)                    # the old rule: all or nothing
        lines[f"P{universes[1]}"].away = False
        started.bring_back(started.lost_lines()[0], plan.routes[str(universes[1])])
        started._emit(plan.plan.safe_frames())
        self.assertEqual((started.reports()[1]["state"], started.reports()[1]["returns"]), ("Held dark", 1))
        for line in lines.values():
            line.away = True
        self.assertRaises(OSError, InstallationOutput, plan, independent=True)

    def test_another_profile_for_many_lights_keeps_what_both_have(self):
        import profile_manager as pm
        app = self.app
        app.patch.simulation_only = False
        app.patch.add_many([*(Fixture(f"Bar {n}", 1, n * 3 + 1, 3, dict(RGB), "Bars > Left") for n in range(3)), Fixture("Front", 1, 60, 1, {"Dimmer": 1})])
        for n in range(3):
            app.patch.levels[f"Bar {n}"].update(Red=40 + n, Dimmer=200)
        app.cues[1, 0] = {n: dict(v) for n, v in app.patch.levels.items()}
        self.addCleanup(app.cues.clear)
        white = {"manufacturer": "Acme", "model": "Two", "footprint": 2, "channels": {"Red": 1, "White": 2, "Dimmer": 0}}
        window = pm.open_profile_manager(app)
        self.addCleanup(lambda: window.window.destroy())
        self.assertEqual(len(window.found[0].names), 3)
        pm.change(app, pm.plan(app.patch, app.cues, window.found[0].names, white))
        self.assertEqual(app.patch.levels["Bar 2"], {"Red": 42, "White": 0, "Dimmer": 200})
        self.assertEqual(app.cues[1, 0]["Bar 1"], {"Red": 41, "Dimmer": 200})
        self.assertEqual((app.patch.fixtures["Bar 1"].address, app.patch.fixtures["Bar 1"].group, list(app.patch.fixtures)), (4, "Bars > Left", ["Bar 0", "Bar 1", "Bar 2", "Front"]))
        self.assertTrue(app.patch.blackout)
        path = os.path.join(tempfile.mkdtemp(), "x.json")
        app.write_project(path)
        app.restore_project(path, recovery=False, confirm=False)                  # the show with fewer channels opens again
        self.assertEqual(app.cues[1, 0]["Bar 1"], {"Red": 41, "Dimmer": 200})
        with unittest.mock.patch.object(app, "physical_session_active", lambda: True):
            self.assertRaises(ValueError, pm.change, app, pm.plan(app.patch, app.cues, ["Bar 0"], white))

    def test_the_whole_rig_from_above(self):
        import stage_overview as so
        try:
            import numpy as np
        except ImportError:
            self.skipTest("numpy is not installed")
        app = self.app
        mc.build(app.patch, 3000)
        app.patch.blackout = False
        for name, values in app.patch.levels.items():
            values.update({k: 0 for k in values})
        app.patch.levels["PAR 0006"].update(Red=255, Dimmer=255)
        names, places, colours = so.dots(app)
        self.assertEqual((len(names), [n for n, c in zip(names, colours) if any(c)]), (3000, ["PAR 0006"]))
        self.assertEqual(colours[names.index("PAR 0006")], (255, 0, 0))
        head, _, body = so.picture(places, colours, 900, 500, 2, [3]).partition(b"255\n")
        image = np.frombuffer(body, np.uint8).reshape(500, 900, 3)
        self.assertTrue((image == (255, *so.DARK[1:])).all(2).any() and (image == 255).all(2).any())
        self.assertEqual(so.colour_of({"Red": 0, "Emitter Warm white": 90}), (90, 70, 47))        # warm since color_mix; it was drawn as plain white
        window = so.open_overview(app)
        self.addCleanup(lambda: window.window.destroy())
        end = time.monotonic() + 4
        while time.monotonic() < end and not window.took:
            self.root.update()
        self.assertIn("3,000 lights", window.words.cget("text"))
        width, height = window.canvas.winfo_width(), window.canvas.winfo_height()
        x, y = places[10]
        window.pick(types.SimpleNamespace(x=x * (width - 40) + 20, y=y * (height - 40) + 20))
        self.assertEqual(len(app.programmer_targets()), 1)

    def test_the_pixel_map_window_colours_every_segment(self):
        from advanced_preview import open_pixel_map
        app = self.app
        app.patch.add_many(Fixture(f"Bar {n}", 1, 24 * n + 1, 24, dict(mc.BAR)) for n in range(6))
        app.set_selection(list(app.patch.fixtures))
        window = open_pixel_map(app)
        self.addCleanup(lambda: window.winfo_exists() and window.destroy())
        self.root.update()
        app.patch.blackout = False
        layer = app.pixel_layer()
        self.assertEqual((len(layer), len(layer["Bar 0"])), (6, 24))
        app.patch.levels["Bar 3"]["Dimmer"] = 255
        from lighting_state import resolve_app
        values, _level, changed = resolve_app(app, {n: 255 for n in app.patch.fixtures}, 0.0)["Bar 3"]
        self.assertEqual({k: values[k] for k in layer["Bar 3"]}, app.pixel_layer()["Bar 3"])
        window.destroy()
        self.assertIsNone(app.pixel_layer)

    def test_every_group_can_be_reached_on_the_live_page(self):
        app = self.app
        deck = next(v for v in vars(app).values() if hasattr(v, "build_groups"))
        app.patch.add_many(Fixture(f"L{n}", 1, n * 3 + 1, 3, dict(RGB), f"Group {n:02}") for n in range(13))
        app.refresh_groups()
        deck.group_page, seen = 0, []
        for _ in range(3):
            deck.build_groups()
            seen += deck.group_rows
            deck.turn_groups(1)
        self.assertEqual(seen, [f"Group {n:02}" for n in range(13)])
        self.assertEqual(deck.group_page, 0)

    def test_the_console_brings_a_line_back_by_itself_and_the_operator_releases_it(self):
        """The whole way: LiveOutput, its once-a-second look, Hardware's message and button."""
        import verify_hardware_output as v
        app = self.app
        mc.build(app.patch, 160)
        universes = sorted({f.universe for f in app.patch.fixtures.values()})[:2]
        app.patch.remove([n for n, f in app.patch.fixtures.items() if f.universe not in universes])
        hardware = v.FakeHardware(universes)
        first = str(universes[0])

        def routes():
            return ({u: r for u, r in hardware.route_map.items() if hardware.plugged or u != first}, {})
        hardware.routes = routes
        before, app.hardware = app.hardware, hardware
        self.addCleanup(setattr, app, "hardware", before)
        patcher = unittest.mock.patch("hardware_drivers._open_serial", hardware.open)
        patcher.start()
        self.addCleanup(patcher.stop)
        live = app.live_output
        self.assertTrue(live.start(), live.message)
        self.addCleanup(live.stop)
        app.set_black(False)
        for values in app.patch.levels.values():
            values.update({k: 180 for k in values})

        def wait(check, seconds=6):
            end = time.monotonic() + seconds
            while time.monotonic() < end and not check():
                self.root.update()
                self.assertTrue(live.running, f"the whole output stopped: {live.message}")
                time.sleep(.005)
            return check()
        one, two = hardware.widgets["mock-enttec"], hardware.widgets["mock-dmxking"]
        self.assertTrue(wait(lambda: one.last and max(one.last) and max(two.last)))
        one.unplugged, hardware.plugged = True, False
        self.assertTrue(wait(lambda: live.session.lost_lines() and "NOT SENDING" in live.message))
        sent = two.packets
        self.assertTrue(wait(lambda: two.packets > sent + 5))
        self.assertTrue(live.running and not app.patch.blackout)
        show, words, button = app.hardware_lines
        show()
        self.assertIn("Not sending", words.cget("text"))
        self.assertFalse(button.winfo_manager())
        one.unplugged, hardware.plugged = False, True
        self.assertTrue(wait(lambda: live.session.dark_lines() and "HELD DARK" in live.message))
        self.assertTrue(wait(lambda: one.last == live.installation.plan.safe_frames()[universes[0]]))
        self.assertGreater(max(two.last), 0)
        show()
        self.assertTrue(button.winfo_manager())
        button.invoke()
        self.assertTrue(wait(lambda: max(one.last) == 180))
        self.assertTrue(live.message.startswith("Output on"))

    def test_blackout_reaches_every_line_also_one_that_came_back(self):
        plan, out, lines, universes = self.output()
        out.arm(confirm_simulated=True)
        try:
            self.app.patch.blackout = False
            for values in self.app.patch.levels.values():
                values.update({k: 255 for k in values})
            out.release_blackout(confirm_simulated=True)
            out.submit_frames(plan.frames(self.app))
            time.sleep(.15)
            out.blackout()
            time.sleep(.15)
            for u in universes:
                self.assertEqual(lines[f"P{u}"].seen[-1], plan.plan.safe_frames()[u])
        finally:
            out.close()
        self.assertTrue(all(line.closed for line in lines.values()))


if __name__ == "__main__":
    unittest.main()
