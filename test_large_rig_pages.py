"""Phase 7: the pages of large rigs (Figma 90:1209 to 90:2305) and what they change. Nothing here reaches an interface."""
import json
import os
import struct
import tempfile
import time
import tkinter as tk
import types
import unittest
import unittest.mock as mock
from pathlib import Path

import add_lights
import bulk_patch
import capacity
import light_changes
import measure_capacity as mc
import network_interfaces
import network_nodes
import network_route
import network_workspace as nw
import pixel_engine
import pixel_looks
from enterprise_pool import EnterprisePatch
from inventory_workspace import overlaps
from network_watch import LineLog
from patch_engine import Fixture
from usb_dmx import HardwareManager

BAR = {"manufacturer": "Test", "model": "Bar", "footprint": 24, "channels": mc.BAR}


class Plans(unittest.TestCase):
    def test_a_light_never_crosses_a_universe_and_the_gap_stays_free(self):
        made = add_lights.plan(EnterprisePatch(), BAR, "Wall", 512, 12, 1, "Bars > Wall")
        self.assertEqual((len(made), made[0].universe, made[-1].universe, made[-1].address), (512, 12, 36, 169))        # as in the design
        self.assertTrue(all(f.address + f.footprint <= 513 for f in made))
        made = add_lights.plan(EnterprisePatch(), BAR, "Wall", 40, 1, 1, "Bars", gap=8)
        self.assertEqual([f.address for f in made[:3]], [1, 33, 65])
        self.assertEqual(sum(f.universe == 1 for f in made), add_lights.per_universe(24, 8))
        self.assertEqual((add_lights.per_universe(24), add_lights.per_universe(512), add_lights.per_universe(24, 8)), (21, 1, 16))
        for wrong in ({"count": 10 ** 12}, {"gap": -1}, {"gap": 512}, {"universe": 64000}):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                add_lights.plan(EnterprisePatch(), BAR, "Wall", **{"count": 1, "universe": 1, "address": 1, "group": "Bars", **wrong})

    def test_the_order_only_moves_the_drawing(self):
        names = [str(n) for n in range(50)]
        rows, snake, columns = (bulk_patch.arranged(names, order) for order in bulk_patch.ORDERS)
        self.assertEqual(sorted(rows.values()), sorted(set(rows.values())))                                           # nobody stands on another
        across = sum(y == rows["0"][1] for _x, y in rows.values())
        self.assertLess(rows["0"][0], rows["1"][0])
        self.assertEqual(snake[str(across)][0], rows[str(2 * across - 1)][0])                                          # the second row runs back
        self.assertEqual(columns["0"][0], columns["1"][0])
        self.assertTrue(all(0 <= v <= 1 for at in columns.values() for v in at))

    def test_overlaps_are_found_as_the_patch_finds_them(self):
        lights = [Fixture("a", 1, 1, 10, {}), Fixture("b", 1, 5, 2, {}), Fixture("c", 1, 11, 5, {}), Fixture("d", 1, 9, 3, {}), Fixture("e", 2, 1, 10, {})]
        self.assertEqual(overlaps(lights), {"a", "b", "c", "d"})
        self.assertEqual(overlaps(lights[2:3] + lights[4:]), set())

    def test_names_count_on(self):
        self.assertEqual(light_changes.count_on("Wall 9", 3), ["Wall 9", "Wall 10", "Wall 11"])
        self.assertEqual(light_changes.count_on("Wall 008", 3), ["Wall 008", "Wall 009", "Wall 010"])
        self.assertEqual(light_changes.count_on("Wall", 2), ["Wall 1", "Wall 2"])
        self.assertEqual(light_changes.count_on("  Key   left ", 1), ["Key left"])
        with self.assertRaises(ValueError):
            light_changes.count_on(" ", 2)


class Looks(unittest.TestCase):
    def setUp(self):
        self.patch = EnterprisePatch()
        mc.build(self.patch, 40)
        self.app = types.SimpleNamespace(patch=self.patch, positions={n: (i / 40, (i % 4) / 4) for i, n in enumerate(self.patch.fixtures)}, energy=types.SimpleNamespace(get=lambda: 0.0),
                                         pixel_layer=None, pixel_player=None, pixel_looks={"looks": [], "cues": {}})
        self.look = {"name": "Slow", "effect": "Ripple", "speed": .4, "brightness": .8, "size": .6, "direction": "forward", "layout": "stage"}

    def test_size_one_is_the_pattern_as_it_always_was(self):
        pixels = pixel_engine.PixelMap(self.patch, list(self.patch.fixtures))
        for effect in pixel_looks.PATTERNS:
            before = pixels.colours(effect, .3, .5, .7)
            pixels.size = 1.0
            self.assertEqual(before, pixels.colours(effect, .3, .5, .7))
            pixels.size = .5
            wide = [list(c) for c in pixels.colours(effect, .3, .5, .7)]
            with mock.patch.object(pixel_engine, "np", None):
                self.assertLessEqual(max(abs(a - b) for x, y in zip(wide, pixels.colours(effect, .3, .5, .7)) for a, b in zip(x, y)), 1, effect)
            pixels.size = 1.0

    @unittest.skipIf(pixel_engine.np is None, "numpy is not installed")
    def test_all_at_once_gives_the_same_bytes_as_light_by_light(self):
        import vector_look
        from PIL import Image
        picture = Image.new("RGB", (16, 9))
        picture.putdata([(i * 7 % 256, i * 13 % 256, i * 29 % 256) for i in range(144)])
        pixels = pixel_engine.PixelMap(self.patch, list(self.patch.fixtures))
        pixels.picture(picture)
        for effect in (*pixel_looks.PATTERNS, pixel_engine.PICTURE):
            for phase, energy, gain, size in ((0, 0, 1, 1), (.37, .4, .63, .6), (.999, 1, .005, .05)):
                pixels.size, looks = size, []
                for straight in (False, True):
                    look = vector_look.Look(self.patch)
                    look._read(self.patch.levels)
                    if straight:
                        pixels.into(look, effect, phase, energy, gain)
                    else:
                        look._pixels(pixels.values(effect, phase, energy, gain))
                    looks.append([kind.values.tolist() for kind in look.kinds])
                self.assertEqual(*looks, (effect, phase))
            with_numpy = pixels.colours(effect, .37, .4, .63)
            with mock.patch.object(pixel_engine, "np", None):
                plain = [list(c) for c in pixels.colours(effect, .37, .4, .63)]
            self.assertLessEqual(max(abs(a - b) for x, y in zip(with_numpy, plain) for a, b in zip(x, y)), 1, effect)

    def test_as_on_the_stage_keeps_left_and_right_and_a_bar_whole(self):
        pixels = pixel_engine.PixelMap(self.patch, list(self.patch.fixtures))
        rows = list(pixels.points)
        self.assertEqual(pixels.as_on_stage(self.app.positions), len(pixels.names))
        middles = [pixels.place(n)[0] for n in pixels.names]
        self.assertEqual(middles, sorted(middles))
        bar = next(n for n in pixels.names if n.startswith("Bar"))
        self.assertEqual(len(pixels.of(bar)), 8)
        self.assertEqual(len({pixels.points[i][1] for i in pixels.of(bar)}), 1)
        self.assertEqual(pixels.as_on_stage({}), 0)                      # nobody has a place: rows
        self.assertEqual(pixels.points, rows)

    def test_directions(self):
        self.assertEqual([round(pixel_looks.turned("forward", t), 3) for t in (0, .25, 1.25)], [0, .25, .25])
        self.assertEqual(round(pixel_looks.turned("back", .25), 3), .75)
        self.assertEqual([round(pixel_looks.turned("bounce", t), 2) for t in (0, .5, 1, 1.5, 2)], [0, .5, 1.0, .5, 0])

    def test_a_look_plays_and_follows_the_patch(self):
        player = pixel_looks.play(self.app, self.look)
        values = self.app.pixel_layer()
        self.assertEqual(set(values), set(pixel_engine.colour_lights(self.patch, self.patch.fixtures)))
        gone = next(iter(values))
        self.patch.remove([gone])
        self.assertNotIn(gone, self.app.pixel_layer())
        self.app.patch = EnterprisePatch()                               # another show was opened
        self.assertEqual(player.layer(), {})
        pixel_looks.stop(self.app)
        self.assertIsNone(self.app.pixel_layer)

    def test_no_lamp_with_colour_is_said(self):
        with self.assertRaisesRegex(ValueError, "red, green and blue"):
            pixel_looks.play(self.app, dict(self.look, lights=[n for n in self.patch.fixtures if n.startswith("Front")]))
        with self.assertRaisesRegex(ValueError, "picture"):
            pixel_looks.play(self.app, dict(self.look, effect="Picture", picture="/nowhere/none.png"))

    def test_a_cue_begins_its_look_and_the_next_ends_it_but_not_one_begun_by_hand(self):
        self.app.pixel_looks = {"looks": [self.look], "cues": {"1:0": "Slow"}}
        pixel_looks.cue_started(self.app, (1, 0))
        self.assertEqual(self.app.pixel_player.look["name"], "Slow")
        pixel_looks.cue_started(self.app, (1, 1))
        self.assertIsNone(self.app.pixel_layer)
        pixel_looks.play(self.app, dict(self.look, name="By hand"))
        pixel_looks.cue_started(self.app, (1, 1))
        self.assertIsNotNone(self.app.pixel_layer)

    def test_no_pattern_of_any_size_leaves_what_a_channel_can_hold(self):
        """Gradient below full size gave 258 and -29: with few lights output stopped, with many a colour jumped from 0 to full."""
        for effect in pixel_looks.PATTERNS:
            for size in (.05, .3, 1.0):
                for module in (pixel_engine.np, None):
                    with self.subTest(effect=effect, size=size, numpy=module is not None), mock.patch.object(pixel_engine, "np", module):
                        pixels = pixel_engine.PixelMap(self.patch, list(self.patch.fixtures))
                        pixels.size = size
                        found = [v for energy in (0, 1) for phase in (0, .4) for row in pixels.colours(effect, phase, energy, 1.0) for v in row]
                        self.assertGreaterEqual(min(found), 0)
                        self.assertLessEqual(max(found), 255)

    def faded(self, seconds, *cues, began=100.0):
        """Looks on cues 1:0 (Slow) and 1:1 (Fast); 1:2 has none. The clock is ``self.now``."""
        self.now = began
        clock = mock.patch.object(pixel_looks.time, "monotonic", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        for made in (pixel_looks.Player, pixel_looks.Fade):              # both took the real clock when they were defined
            defaults = tuple((lambda: self.now) if callable(d) else d for d in made.__init__.__defaults__)
            patcher = mock.patch.object(made.__init__, "__defaults__", defaults)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.app.pixel_looks = {"looks": [self.look, dict(self.look, name="Fast", effect="Rainbow", speed=0, brightness=1)], "cues": {"1:0": "Slow", "1:1": "Fast"}}
        for name, values in self.patch.levels.items():
            values.update({k: 40 for k in ("Red", "Green", "Blue", "White") if k in values})
        for slot in cues:
            pixel_looks.cue_started(self.app, (1, slot), seconds, self.now)

    def light(self, name="Head 0001"):
        """The colours of one light as they go out now."""
        import lighting_state
        self.patch.blackout = False
        found = lighting_state.resolve(self.patch, {}, 0, names=[name], pixel_layer=self.app.pixel_layer)[name][0]
        return [found[c] for c in ("Red", "Green", "Blue", "White")]

    def test_a_look_fades_in_from_the_colours_of_the_cue_and_out_again(self):
        self.faded(4, 1)
        self.assertEqual(self.light(), [40] * 4)
        self.now += 2
        half = self.light()
        self.now += 2
        full = self.light()
        self.assertEqual(half, [round((40 + v) / 2) for v in full])
        self.assertNotEqual(full, [40] * 4)
        self.assertIs(self.app.pixel_layer.__self__, self.app.pixel_player)      # the look runs by itself now
        pixel_looks.cue_started(self.app, (1, 2), 4, self.now)
        self.assertEqual((self.light(), self.app.pixel_player), (full, None))
        self.now += 2
        self.assertEqual(self.light(), half)
        self.now += 2
        self.assertEqual((self.light(), self.app.pixel_layer), ([40] * 4, None))

    def test_a_go_in_the_middle_of_a_fade_does_not_jump(self):
        self.faded(4, 0)
        self.now += 1.3
        names = pixel_engine.colour_lights(self.patch, self.patch.fixtures)
        for turn in range(30):                                          # far more than are mixed at once
            before = [self.light(n) for n in names if n.startswith("Head")]
            pixel_looks.cue_started(self.app, (1, (1, 2, 0)[turn % 3]), 4, self.now)
            after = [self.light(n) for n in names if n.startswith("Head")]
            self.assertLessEqual(max(abs(a - b) for x, y in zip(before, after) for a, b in zip(x, y)), 12 if turn > 6 else 0, turn)
            self.assertLessEqual(len(self.app.pixel_layer.__self__.held), pixel_looks.Fade.MOST)
            self.now += .5

    def test_the_delay_and_hold_of_the_cue_count_for_its_look(self):
        self.faded(2)
        pixel_looks.cue_started(self.app, (1, 1), 2, self.now + 3)
        self.now += 2.9
        self.assertEqual(self.light(), [40] * 4)
        self.now += 1.1
        half = self.light()
        self.assertNotEqual(half, [40] * 4)
        self.app.hold_started = self.now
        self.now += 60
        self.assertEqual(self.light(), half)
        self.app.hold_started = None
        pixel_looks.held(self.app, 60)
        self.assertEqual(self.light(), half)
        self.now += 1
        self.light()
        self.assertFalse(pixel_looks.fading(self.app))

    def test_the_same_look_in_the_next_cue_runs_on_and_stop_ends_a_fade(self):
        self.faded(4, 1)
        running = self.app.pixel_player
        self.app.pixel_looks["cues"]["1:3"] = "Fast"
        pixel_looks.cue_started(self.app, (1, 3), 4, self.now)
        self.assertIs(self.app.pixel_player, running)
        self.now += 1
        self.assertTrue(pixel_looks.fading(self.app))
        pixel_looks.cue_started(self.app, (1, 2), 4, self.now)          # fading out: nothing is "running", but there is a layer
        pixel_looks.stop(self.app)
        self.assertEqual((self.app.pixel_layer, self.light()), (None, [40] * 4))

    def test_what_is_kept_is_checked(self):
        kept = pixel_looks.check(dict(self.look, moved={"gone": [0, 0], "Head 0001": [.2, .3]}, lights=["Head 0001", "gone"]), self.patch.fixtures)
        self.assertEqual((kept["moved"], kept["lights"]), ({"Head 0001": [.2, .3]}, ["Head 0001"]))
        for wrong in ({"name": ""}, {"effect": "Fire"}, {"speed": float("nan")}, {"brightness": 2}, {"size": 0}, {"direction": "up"}, {"layout": 3}, {"lights": 5}, {"moved": []},
                      {"moved": {"Head 0001": [2, 0]}}, {"effect": "Picture"}, {"speed": True}):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                pixel_looks.check({**self.look, **wrong}, self.patch.fixtures)

    def test_names_are_followed(self):
        self.app.pixel_looks["looks"] = [dict(self.look, lights=["a", "b", "c"], moved={"a": [0, 0], "b": [1, 1]})]
        pixel_looks.follow(self.app, {"a": "b", "b": "a"}, {"c"})
        self.assertEqual((self.app.pixel_looks["looks"][0]["lights"], self.app.pixel_looks["looks"][0]["moved"]), (["b", "a"], {"b": [0, 0], "a": [1, 1]}))


class Watch(unittest.TestCase):
    def report(self, title, state="Sending", errors=0, **more):
        return {"title": title, "universes": (1,), "state": state, "why": "", "errors": errors, "returns": 0, "last_error": "", "last_error_at": None, **more}

    def test_a_line_is_lost_comes_back_and_is_released(self):
        log, lines = LineLog(clock=lambda: 100.0), [self.report("USB A"), self.report("Node B")]
        session = types.SimpleNamespace(reports=lambda: lines)
        log.look(None)
        self.assertEqual(log.events, [])
        log.look(session)
        lines[0] = self.report("USB A", "Not sending", 1, why="USB device removed", last_error_at=90.0)
        log.look(session)
        log.look(session)                                                # said once
        lines[0] = self.report("USB A", "Held dark", 1)
        log.look(session)
        lines[0] = self.report("USB A", "Sending", 1)
        log.look(session)
        log.look(None)
        self.assertEqual([(kind, line) for _at, kind, line, _w, _m in log.events], [("good", ""), ("bad", "USB A"), ("warn", "USB A"), ("good", "USB A"), ("off", "")])
        self.assertEqual((log.events[1][0], log.events[1][3], log.errors, log.last_error_at), (90.0, "USB device removed", 1, 90.0))
        self.assertIn("The other 1 line went on", log.events[1][4])

    def test_priorities_are_only_heard(self):
        from network_dmx import sacn_packet
        cid, heard = bytes(range(16)), []

        class Ear:
            def __init__(self):
                self.waiting = [sacn_packet(201, bytes(512), cid, 1, priority=130), b"noise", sacn_packet(9, bytes(512), cid, 1, priority=90)]

            def setsockopt(self, *args):
                heard.append(args)

            def recvfrom(self, _size):
                if self.waiting:
                    return self.waiting.pop(0), ("10.0.0.9", 5568)
                raise TimeoutError

            bind = settimeout = close = lambda self, *args: None                       # there is no way to send
        moments = iter(range(100))
        self.assertEqual(network_nodes.hear_priorities([201, 202], seconds=8, sock_factory=Ear, clock=lambda: next(moments)), {(cid.hex(), 201): 130})
        self.assertEqual(network_nodes.hear_priorities([]), {})


class Ways(unittest.TestCase):
    def setUp(self):
        self.manager = HardwareManager(lister=lambda: [], opener=None, store=None)
        self.addCleanup(self.manager.close)
        self.here = [network_interfaces.Interface("en5", "10.0.20.2", "en5", 5)]
        patcher = mock.patch.object(network_interfaces, "find", lambda name: next((one for one in self.here if one.id == name), None))
        patcher.start()
        self.addCleanup(patcher.stop)

    def held(self):
        return {u: a.key for u, a in self.manager.snapshot()[2].items()}

    def test_a_line_is_set_changed_and_taken_away_whole(self):
        many = nw.change(self.manager, None, "sACN", "multicast", "en5", 120, [67, 68, 69])
        other = nw.change(self.manager, None, "Art-Net", "10.0.20.11", "", 100, [3])
        with self.assertRaisesRegex(ValueError, "67 already goes out on another line"):
            nw.change(self.manager, other, "Art-Net", "10.0.20.12", "", 100, [3, 67])
        self.assertEqual(self.held(), {67: many, 68: many, 69: many, 3: other})                  # nothing changed
        new = nw.change(self.manager, many, "sACN", "multicast", "en5", 130, [68, 70])
        self.assertEqual(self.held(), {68: new, 70: new, 3: other})
        self.assertEqual(sorted(n.key for n in self.manager.network_snapshot()[0]), sorted([new, other]))
        same = nw.change(self.manager, new, "sACN", "multicast", "en5", 130, [68])
        self.assertEqual((same, self.held()), (new, {68: new, 3: other}))
        nw.forget(self.manager, new)
        self.assertEqual(self.held(), {3: other})

    def test_what_cannot_be_sent_is_refused_before_anything_changes(self):
        for protocol, host, via, priority, universes in (("sACN", "multicast", "", 100, [1]), ("sACN", "239.1.1.1", "", 100, [1]), ("sACN", "10.0.0.1", "", 201, [1]),
                                                         ("Art-Net", "10.0.0.1", "", 100, [40000]), ("Art-Net", "multicast", "en5", 100, [1]), ("sACN", "", "", 100, [1])):
            with self.subTest(host=host, via=via), self.assertRaises(ValueError):
                nw.change(self.manager, None, protocol, host, via, priority, universes)
        self.assertEqual((self.held(), self.manager.network_snapshot()[0]), ({}, []))

    def test_the_table_says_what_is_away(self):
        nw.change(self.manager, None, "sACN", "multicast", "en5", 120, [67])
        nw.change(self.manager, None, "Art-Net", "10.0.20.11", "", 100, [3])
        first, second = nw.ways(self.manager, self.here)
        self.assertEqual((first.title, first.where, first.priority, first.ready), ("Art-Net 10.0.20.11", "Chosen by the system", "—", True))
        self.assertEqual((second.title, second.where, second.priority, second.ready), ("sACN multicast", "en5 · 10.0.20.2", "120", True))
        self.here.clear()
        gone = nw.ways(self.manager, [])[1]
        self.assertEqual((gone.where, gone.ready), ("en5 is away", False))
        self.assertEqual(nw.spans([1, 2, 3, 9]), "U1–U3, U9")


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = tempfile.TemporaryDirectory()
        cls.environment = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": cls.config.name, "LOCALAPPDATA": cls.config.name})
        cls.environment.start()
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            cls.environment.stop()
            raise unittest.SkipTest(f"No display: {exc}")
        cls.root.geometry("1536x1000+0+0")
        cls.errors = []
        cls.root.report_callback_exception = lambda _kind, error, _trace: cls.errors.append(error)
        from enterprise_console import EnterpriseConsole
        cls.app = EnterpriseConsole(cls.root)
        cls.app.command_allowed = lambda *_a, **_k: True                 # signed in; what happens without is tested where it matters
        cls.hardware = HardwareManager(lister=lambda: [], opener=None, store=None)
        cls.app.hardware = cls.app.network_routing.hardware = cls.hardware
        cls.lan = [network_interfaces.Interface("en5", "10.0.20.2", "en5", 5), network_interfaces.Interface("en7", "10.0.30.2", "en7", 7)]
        cls.app.network_routing.listed = lambda: cls.lan
        cls.find = mock.patch.object(network_interfaces, "find", lambda name: next((one for one in cls.lan if one.id == name), None))
        cls.find.start()

    @classmethod
    def tearDownClass(cls):
        for step in (cls.find.stop, cls.app.quit, cls.root.destroy, cls.environment.stop, cls.config.cleanup):
            try:
                step()
            except Exception:
                pass

    def setUp(self):
        app = self.app
        app.patch = EnterprisePatch()
        mc.build(app.patch, 480)
        app.pixel_looks, app.pixel_layer, app.pixel_player, app.highlight = {"looks": [], "cues": {}}, None, None, ()
        for table in (app.positions, app.mounts, app.cues, app.cue_effects, app.group_masters, *app.palettes.values(), app.manual_overrides):
            table.clear()
        app.positions.update({n: ((i % 40) / 40, (i // 40) / 12) for i, n in enumerate(app.patch.fixtures) if i})
        app.effects.layers = []
        app.patch.blackout, app.active_cue, app.transition = True, None, None
        app.set_selection([])
        self.errors.clear()
        self.addCleanup(lambda: self.assertEqual(self.errors, []))

    def pump(self, seconds=.05):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(.005)

    def inventory(self):
        self.app.select_workspace("Fixture Inventory", "Fixtures")
        page = self.app.inventory
        page.query.set("")
        page.only, page.group, page.at = "All", "", 0
        page.facts.look_again()
        self.pump()
        page.refresh()
        self.pump()
        return page

    # ----- inventory -----
    def test_the_inventory_finds_and_pages(self):
        page = self.inventory()
        self.assertEqual((len(page.table.rows), page.where.cget("text"), page.count.cget("text")), (200, "1 of 3", "Lights 1–200 of 480 found"))
        page.turn(2)
        self.assertEqual(page.count.cget("text"), "Lights 401–480 of 480 found")
        page.query.set("bar ch24")
        self.assertEqual({row[0][:3] for row in page.table.rows}, {"Bar"})
        self.assertEqual((len(page.found), page.at), (60, 0))
        page.query.set("")
        page.show_group("Heads")
        self.assertEqual(len(page.found), 180)
        page.show_group("Heads")                                         # once more: all again
        self.assertEqual(len(page.found), 480)
        page.show_only("Not placed")
        self.assertEqual([f.name for f in page.found], [next(iter(self.app.patch.fixtures))])
        page.show_only("All")
        self.assertLessEqual(len(page.table.body.find_all()), 7 * (page.table.seen() + 1))         # only the lines that are seen are drawn

    def test_clicks_choose_and_pages_keep_their_choice(self):
        page, app = self.inventory(), self.app
        names = [row[0] for row in page.table.rows]
        page.table.take(0)
        page.table.take(4, shift=True)
        self.assertEqual(list(app.programmer_targets()), names[:5])
        page.table.take(9, more=True)
        page.table.take(1, more=True)
        self.assertEqual(set(app.programmer_targets()), {names[0], *names[2:5], names[9]})
        page.turn(1)
        page.table.take(3, more=True)
        self.assertEqual(len(app.programmer_targets()), 6)                                        # the ones on the other page stay
        page.table.take(3)
        self.assertEqual(len(app.programmer_targets()), 1)
        page.show_group("Bars")
        page.choose("All")
        page.choose("Odd")
        self.assertEqual(len(app.programmer_targets()), 30)
        self.assertEqual(page.about["Profile"].cget("text"), "LED bar · 8 segme…")
        self.assertEqual(page.about["Channels each"].cget("text"), "24")
        page.choose("None")
        self.assertEqual((page.cards[2].title.cget("text"), page.keys[0].instate(["disabled"])), ("Nothing selected", True))

    def test_looking_never_changes_the_show(self):
        before = json.dumps(self.app.patch.levels), list(self.app.patch.fixtures.values())
        for caption, label in (("Fixture Inventory", "Fixtures"), ("Bulk Patch", "Patch"), ("Pixel Mapping", "Effects"), ("Network Routing", "Hardware")):
            self.app.select_workspace(caption, label)
            self.pump(.4)
            self.assertEqual(self.app.current_workspace(), label)
        self.assertEqual((json.dumps(self.app.patch.levels), list(self.app.patch.fixtures.values())), before)
        self.assertEqual((self.app.programmer_selected.get(), self.app.pixel_layer), (False, None))

    def test_names_groups_and_removal_reach_everything(self):
        page, app = self.inventory(), self.app
        bars = [n for n in app.patch.fixtures if n.startswith("Bar")][:4]
        app.cues[1, 0] = {n: dict(app.patch.levels[n]) for n in bars}
        app.palettes["Color"] = {"Red": {n: {"Red": 9} for n in bars}}
        app.manual_overrides[bars[0]] = {"Red"}
        app.pixel_looks["looks"] = [{"name": "Slow", "effect": "Rainbow", "lights": list(bars)}]
        app.set_selection(bars)
        with mock.patch("inventory_workspace.simpledialog.askstring", return_value="Wall 009"):
            page.rename()
        new = ["Wall 009", "Wall 010", "Wall 011", "Wall 012"]
        self.assertEqual(list(app.programmer_targets()), new)
        for table in (app.cues[1, 0], app.palettes["Color"]["Red"]):
            self.assertEqual(list(table), new)
        self.assertEqual((app.pixel_looks["looks"][0]["lights"], app.manual_overrides), (new, {new[0]: {"Red"}}))
        page.group_name.set("Bars>Wall")
        page.regroup()
        self.assertEqual({app.patch.fixtures[n].group for n in new}, {"Bars > Wall"})
        self.assertIn("Bars > Wall", page.group_rows)
        with mock.patch("inventory_workspace.messagebox.askyesno", return_value=False):
            page.remove()
        self.assertIn(new[0], app.patch.fixtures)
        with mock.patch("inventory_workspace.messagebox.askyesno", return_value=True) as asked:
            page.remove()
        self.assertIn("1 cue holds", asked.call_args.args[1])
        self.assertEqual((len(app.patch.fixtures), app.cues[1, 0], app.palettes["Color"], app.pixel_looks["looks"][0]["lights"]), (476, {}, {}, []))
        self.assertFalse(set(new) & (app.positions.keys() | app.patch.levels.keys() | app.manual_overrides.keys()))
        with tempfile.TemporaryDirectory() as folder:                    # and such a show can be saved and opened
            app.write_project(Path(folder) / "show.json")
            from show_project import load_show
            self.assertEqual(len(load_show(Path(folder) / "show.json")[0].fixtures), 476)

    def test_names_can_be_traded_and_a_clash_changes_nothing(self):
        app = self.app
        a, b, c = list(app.patch.fixtures)[:3]
        app.patch.levels[a]["Dimmer"], app.patch.levels[b]["Dimmer"] = 11, 22
        from fixture_rename import rename_fixtures
        rename_fixtures(app, {a: b, b: a}, installation_path=False)
        self.assertEqual((app.patch.levels[b]["Dimmer"], app.patch.levels[a]["Dimmer"], app.patch.fixtures[a].name), (11, 22, a))
        before = list(app.patch.fixtures)
        with self.assertRaisesRegex(ValueError, "already called"):
            rename_fixtures(app, {a: c.upper()}, installation_path=False)
        self.assertEqual(list(app.patch.fixtures), before)

    def test_without_blackout_nothing_is_changed(self):
        app = self.app
        app.patch.blackout = False
        names = list(app.patch.fixtures)[:2]
        for action in (lambda: light_changes.remove_lights(app, names), lambda: light_changes.set_group(app, names, "X"), lambda: light_changes.rename_in_order(app, names, "X 1")):
            with self.assertRaisesRegex(ValueError, "BLACKOUT"):
                action()
        app.patch.blackout = True
        with mock.patch.object(type(app.live_output), "running", True), self.assertRaisesRegex(ValueError, "Output off"):
            light_changes.remove_lights(app, names)
        with mock.patch.object(app, "command_allowed", return_value=False), self.assertRaisesRegex(ValueError, "Sign in"):
            light_changes.remove_lights(app, names)
        self.assertEqual(len(app.patch.fixtures), 480)

    def test_another_profile_for_many(self):
        page, app = self.inventory(), self.app
        pars = [n for n in app.patch.fixtures if n.startswith("PAR")]
        app.set_selection(pars)
        profile = {"manufacturer": "Test", "model": "Wide PAR", "footprint": 3, "channels": {"Dimmer": 0, "Red": 3, "Green": 2, "Blue": 1}}
        with mock.patch("profile_library.save_profile") as saved, mock.patch("inventory_workspace.messagebox.askyesno", return_value=True):
            self.assertTrue(page.use_profile(pars, profile))
        saved.assert_called_once()
        self.assertEqual({tuple(app.patch.fixtures[n].channels.items()) for n in pars}, {tuple(profile["channels"].items())})
        self.assertTrue(app.patch.blackout)

    # ----- bulk patch -----
    def bulk(self):
        self.app.select_workspace("Bulk Patch", "Patch")
        self.pump(.3)
        page = self.app.bulk_patch
        entry = types.SimpleNamespace(profile=BAR, footprint=24, title="Test Bar", mode="", origin="yours")
        page.take(entry)
        return page

    def test_bulk_patch_plans_first_and_adds_all_or_none(self):
        page, app = self.bulk(), self.app
        for key, value in {"count": "50", "name": "Wall", "group": "Bars > Wall", "universe": "40", "address": "1"}.items():
            page.fields[key].set(value)
        page.set_order("Snake")
        self.pump(.3)
        self.assertEqual((page.button.cget("text"), page.used.cget("text"), page.span.cget("text")), ("Patch 50 lights", "3", "Universe 40 to 42"))
        self.assertEqual([row[1][0] for row in page.preview.rows], ["Wall 1", "Wall 2 … 49", "Wall 50"])
        self.assertEqual(len(app.patch.fixtures), 480)                  # still only a plan
        with mock.patch("profile_library.save_profile"):
            page.patch()
        self.assertEqual((len(app.patch.fixtures), len(app.programmer_targets()), app.patch.blackout), (530, 50, True))
        self.assertEqual({n: app.positions[n] for n in app.programmer_targets()}, bulk_patch.arranged(list(app.programmer_targets()), "Snake"))
        self.assertEqual({app.patch.levels[n]["Red"] for n in app.programmer_targets()}, {0})
        page = self.bulk()                                              # the same place again
        page.fields["universe"].set("40")
        page.fields["address"].set("1")
        page.fields["name"].set("Again")
        self.pump(.3)
        self.assertTrue(page.button.instate(["disabled"]))
        self.assertEqual((page.facts["Overlaps"].cget("text"), page.preview.rows[0][1][-1]), ("Yes", "Does not fit"))
        self.assertIn("Wall 1 is already there", page.why.cget("text"))
        page.patch()
        self.assertEqual(len(app.patch.fixtures), 530)

    def test_the_map_and_the_way_to_a_route(self):
        page = self.bulk()
        for key, value in {"count": "30", "universe": "65", "address": "1"}.items():
            page.fields[key].set(value)
        self.pump(.3)
        self.assertEqual(page.map_card.title.cget("text"), "Universes 61–120")
        page.click_map(types.SimpleNamespace(x=page.map.winfo_width() / 20 * 2.5, y=10))
        self.assertEqual(page.fields["universe"].get(), "63")
        self.pump(.3)
        page.choose_route()
        self.pump(.1)
        routing = self.app.network_routing
        self.assertEqual((self.app.current_workspace(), routing.universes.get(), routing.chosen), ("Hardware", "63-64", None))

    # ----- network routing -----
    def test_a_line_is_made_and_removed_on_the_page(self):
        routing = self.app.network_routing
        self.app.select_workspace("Network Routing", "Hardware")
        self.pump(.1)
        routing.new_line("sACN", "5–8")
        routing.apply()
        self.assertIn("Choose the network interface", routing.status.cget("text"))
        routing.via.set(self.lan[0].words)
        routing.priority.set("120")
        with mock.patch.object(self.app, "command_allowed", return_value=False):
            routing.apply()
        self.assertEqual(self.hardware.snapshot()[2], {})
        routing.apply()
        self.assertEqual(sorted(self.hardware.snapshot()[2]), [5, 6, 7, 8])
        row = next(row for row in routing.table.rows if row[0] == routing.chosen)
        self.assertEqual(row[1][:5], ("sACN multicast", "en5 · 10.0.20.2", "120", "U5–U8", "Ready"))
        self.assertEqual(routing.figures["Lines"].value.cget("text"), "1 of 1 ready")
        with mock.patch.object(type(self.app.live_output), "running", True):
            routing.universes.set("5")
            routing.apply()
            self.assertIn("Turn Output off", routing.status.cget("text"))
        self.assertEqual(len(self.hardware.snapshot()[2]), 4)
        with mock.patch("network_workspace.messagebox.askyesno", return_value=True):
            routing.remove()
        self.assertEqual((self.hardware.snapshot()[2], routing.table.rows), ({}, []))

    def test_other_consoles_are_heard_not_asked(self):
        routing = self.app.network_routing
        self.app.select_workspace("Network Routing", "Hardware")
        nw.change(self.hardware, None, "sACN", "multicast", "en5", 100, [7])
        self.addCleanup(lambda: [nw.forget(self.hardware, n.key) for n in self.hardware.network_snapshot()[0]])
        there = network_nodes.NetworkNode("sACN source", "10.0.20.9", "Media server", "CID ab", "", (7, 201), "sACN universe discovery")
        routing.listen(lambda **_k: ([there], ""), lambda universes: {("ab", 7): 130})
        routing.listening.join(3)
        routing.refresh()
        self.pump(.05)
        said = [w.cget("text") for row in routing.found.winfo_children() for w in row.winfo_children()]
        self.assertEqual(said, ["Media server · sACN", "U7, U201", "Priority there", "130", "Same universe as here", "U7"])

    def test_what_happened_is_shown_and_a_line_is_released(self):
        routing = self.app.network_routing
        self.app.select_workspace("Network Routing", "Hardware")
        line = types.SimpleNamespace(title="USB A", universes=("2",))
        session = types.SimpleNamespace(dark_lines=lambda: [line])
        routing.log.events[:] = [(1.0, "bad", "USB A", "USB device removed", "The other line went on.")]
        routing.show_needs(session)
        keys = [w.cget("text") for box in routing.needs.winfo_children() for w in box.winfo_children() if isinstance(w, tk.ttk.Button)]
        self.assertEqual(keys, ["Release line", "Details"])
        with mock.patch.object(self.app.live_output, "release_lines") as released, mock.patch.object(routing, "refresh"):
            routing.release()
        released.assert_called_once()
        with tempfile.TemporaryDirectory() as folder:
            path = routing.export(os.path.join(folder, "report.csv"))
            self.assertIn("USB device removed", Path(path).read_text(encoding="utf-8"))
        routing.log.events.clear()

    # ----- pixel mapping -----
    def pixels(self):
        self.app.select_workspace("Pixel Mapping", "Effects")
        page = self.app.pixel_mapping
        page.player = None
        self.pump(.4)
        return page

    def test_the_map_only_previews_until_it_is_run(self):
        page, app = self.pixels(), self.app
        self.assertIn("preview only", page.page.words.cget("text"))
        self.assertIsNone(app.pixel_layer)
        with mock.patch.object(app, "command_allowed", return_value=False):
            page.run()
        self.assertIsNone(app.pixel_layer)
        page.run()
        self.assertEqual(len(app.pixel_layer()), len(page.player.map.names))
        page.bright.set(0)
        self.assertEqual({v for values in app.pixel_layer().values() for v in values.values()}, {0})
        page.run()
        self.assertIsNone(app.pixel_layer)

    def test_a_video_is_prepared_shown_and_kept(self):
        from PIL import Image
        import pixel_video
        page, app = self.pixels(), self.app
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "film.gif")
            frames = [Image.new("RGB", (64, 36), c) for c in ((255, 0, 0), (0, 0, 255))]
            frames[0].save(path, save_all=True, append_images=frames[1:], duration=400)
            with mock.patch("pixel_workspace.filedialog.askopenfilename", return_value=path):
                page.show_effect("Video")
            self.assertIn("Preparing film.gif", page.looks_words.cget("text"))
            end = time.monotonic() + 20
            while page.video is not None and time.monotonic() < end:
                self.pump(.1)
            self.assertEqual((page.player.look["effect"], page.speed.get()), ("Video", 1.0))
            self.assertIn("ready", page.looks_words.cget("text"))
            self.assertIn("Active", str(page.effects["Video"].cget("style")))
            page.run()
            self.assertEqual({v["Red"] > 200 or v["Blue"] > 200 for n, v in app.pixel_layer().items() if n.startswith("PAR")}, {True})
            page.run()
            self.assertTrue(page.save("Film"))
            kept = app.pixel_looks["looks"][-1]
            pixel_video.ready(kept["prepared"]).unlink()                 # as on another computer: it is prepared again by itself
            app.videos_checked = None
            end = time.monotonic() + 20
            while not pixel_video.ready(kept["prepared"]).exists() and time.monotonic() < end:
                self.pump(.1)
            self.assertTrue(pixel_video.ready(kept["prepared"]).exists())
            pixel_video.ready(kept["prepared"]).unlink()
        self.pump(.3)
        app.videos_checked = None
        end = time.monotonic() + 5
        while "not on this computer" not in page.looks_words.cget("text") and time.monotonic() < end:
            self.pump(.1)
        self.assertIn("Film", page.looks_words.cget("text"))
        with mock.patch("pixel_workspace.filedialog.askopenfilename", return_value=""):
            page.show_effect("Video")                                    # nothing chosen: nothing changes
        app.pixel_looks = {"looks": [], "cues": {}}

    def test_lights_are_moved_and_put_back(self):
        page = self.pixels()
        page.draw()
        bar = next(n for n in page.player.map.names if n.startswith("Bar"))
        shape = [page.player.map.points[i][0] for i in page.player.map.of(bar)]
        x, y = page.where([page.player.map.place(bar)])[0]
        page.use("Move")
        page.selected, page.snap = [bar], 0
        with mock.patch.object(page, "under", return_value=bar):
            page.press(types.SimpleNamespace(x=x, y=y, state=0))
        page.motion(types.SimpleNamespace(x=page.size[0] / 2, y=page.size[1] / 2))
        page.release(types.SimpleNamespace(x=0, y=0))
        moved = [page.player.map.points[i][0] for i in page.player.map.of(bar)]
        for a, b in zip(page.player.map.place(bar), (.5, .5)):
            self.assertAlmostEqual(a, b, places=2)
        self.assertAlmostEqual(moved[1] - moved[0], shape[1] - shape[0], places=6)
        self.assertEqual(list(page.player.look["moved"]), [bar])
        page.put_back()
        self.assertEqual([page.player.map.points[i][0] for i in page.player.map.of(bar)], shape)
        page.use("Select")
        page.press(types.SimpleNamespace(x=0, y=0, state=0))
        page.motion(types.SimpleNamespace(x=page.size[0], y=page.size[1]))
        page.release(types.SimpleNamespace(x=page.size[0], y=page.size[1]))
        self.assertEqual(len(page.selected), len(page.player.map.names))

    def test_a_look_is_saved_with_the_show_and_a_cue_begins_it(self):
        page, app = self.pixels(), self.app
        page.show_effect("Ripple")
        page.turn("Bounce")
        page.wide.set(60)
        self.assertTrue(page.save("Slow ripple"))
        app.bank.set(3)
        page.save_scene(2)
        self.assertEqual(app.pixel_looks["cues"], {"3:1": "Slow ripple"})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "show.json"
            app.write_project(path)
            kept = json.loads(path.read_text(encoding="utf-8"))["pixel_looks"]
            self.assertEqual((kept["looks"][0]["effect"], kept["looks"][0]["size"], kept["looks"][0]["direction"]), ("Ripple", .6, "bounce"))
            app.pixel_looks = {"looks": [], "cues": {}}
            with mock.patch("enterprise_console.messagebox.askyesno", return_value=True), mock.patch("enterprise_console.messagebox.showerror") as wrong:
                app.restore_project(str(path), recovery=False)
            wrong.assert_not_called()
        self.assertEqual((app.pixel_looks["looks"], app.pixel_looks["cues"]), (kept["looks"], {"3:1": "Slow ripple"}))
        app.go_cue((3, 1))
        self.assertEqual(app.pixel_player.look["name"], "Slow ripple")
        self.pump(.4)
        self.assertEqual(page.named, "Slow ripple")                      # the page shows what runs
        self.assertIn("running on the lights", page.page.words.cget("text"))
        app.stop_playback()
        self.assertIsNone(app.pixel_layer)
        app.delete_cue((3, 1))
        self.assertEqual(app.pixel_looks["cues"], {})

    def test_a_show_without_looks_is_written_as_before(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "show.json"
            self.app.write_project(path)
            self.assertNotIn("pixel_looks", json.loads(path.read_text(encoding="utf-8")))
            data = json.loads(path.read_text(encoding="utf-8"))
            for damaged in ([], {"looks": 5}, {"looks": [{"name": "x"}], "cues": 3}, {"looks": [], "cues": {"a": "b"}}):
                path.write_text(json.dumps({**data, "pixel_looks": damaged}), encoding="utf-8")
                self.assertEqual(pixel_looks.load(path, self.app.patch.fixtures, self.app.cues), {"looks": [], "cues": {}})

    # ----- large stage -----
    def test_the_visualizer_changes_with_the_size_of_the_rig(self):
        app, panels = self.app, self.app.visualizer_panels
        heads = [n for n in app.patch.fixtures if n.startswith("Head")][:20]
        app.set_selection(heads)
        app.select_workspace("Enterprise programmer", "Visualizer")
        app.stage_view.set("3D")
        self.pump(1.2)
        import large_stage
        if large_stage.np is None:
            self.skipTest("numpy is not installed")
        self.assertTrue(panels.large and panels.selected.winfo_manager() and not panels.inspector.winfo_manager())
        self.assertEqual((panels.selected.title.cget("text"), panels.selected_facts["Groups"].cget("text"), panels.selected_facts["Mean intensity"].cget("text")), ("Selected · 20 lights", "Heads", "0 %"))
        self.assertIn("480 lights", app.stage_words.cget("text"))
        self.assertIn("Large stage · 480 lights", panels.subtitle.cget("text"))
        panels.detail_keys["Low"].invoke()
        self.assertEqual(app.stage_detail.get(), "Low")
        app.stage_detail.set("Automatic")
        app.inventory.show(app.programmer_targets())
        self.pump(.05)
        self.assertEqual(app.current_workspace(), "Fixtures")
        app.set_selection([])
        app.patch.remove(list(app.patch.fixtures)[8:])
        app.select_workspace("Enterprise programmer", "Visualizer")
        self.pump(.6)
        self.assertFalse(panels.large or panels.selected.winfo_manager() or app.stage_words.winfo_manager())
        self.assertTrue(panels.inspector.winfo_manager())
        self.assertEqual((panels.design_key.cget("text"), panels.layers.title.cget("text")), ("Edit stage", "Stage layers"))


if __name__ == "__main__":
    unittest.main()
