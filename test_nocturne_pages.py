"""Performance and Programming of the Nocturne look: they do what the pages of the other looks do, through the same commands. Simulated, output off."""
import time
import types
import tkinter as tk
import unittest
from unittest import mock

import design_system as ds
import stage_plot
from patch_engine import Fixture

HEAD = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4, "White": 5, "Pan": 6, "Tilt": 7}


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"No display: {exc}")
        from enterprise_console import EnterpriseConsole
        cls.app = EnterpriseConsole(cls.root)
        cls.root.geometry("1536x960+0+0")
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        ds.SYSTEM.set_theme(ds.DEFAULT_THEME)
        cls.app.quit() if hasattr(cls.app, "quit") else cls.root.destroy()

    def setUp(self):
        from enterprise_pool import EnterprisePatch
        app = self.app
        app.patch = EnterprisePatch()
        app.patch.add_many([*(Fixture(f"Head {n + 1}", 1, n * 7 + 1, 7, dict(HEAD), "Heads") for n in range(6)), Fixture("Front 1", 1, 60, 1, {"Dimmer": 1}, "Front")])
        app.positions = {**{f"Head {n + 1}": (.1 + n * .16, .8) for n in range(6)}, "Front 1": (.5, .1)}
        app.mounts = {f"Head {n + 1}": (4.0, 180.0, "Truss") for n in range(6)}
        app.stage_targets = {"Pulpit": (.5, .4, 1.2), "Center": (.5, .5, 0)}
        for store in (app.cues, app.cue_names, app.cue_effects, app.cue_timing, app.manual_overrides, app.group_masters):
            store.clear()
        app.cue_stack, app.effects.layers = [], []
        app.transition = app.hold_started = app.active_cue = app.follow_at = app.installation_fault = None
        app.fade_seconds.set(0)
        app.fade_out_seconds.set(0)
        app.playback_stack = 1
        app.stack_positions.clear()
        for slot, (name, level) in enumerate((("Welcome", 60), ("Praise", 200), ("Worship", 120), ("Sermon", 80))):
            app.cues[1, slot] = {n: {**v, "Dimmer": level, **({"Blue": 255} if "Blue" in v else {})} for n, v in app.patch.levels.items()}
            app.cue_names[1, slot] = name
        app.patch.blackout = False
        app.refresh_table()
        app.set_selection([])
        ds.SYSTEM.set_theme("Nocturne")
        self.live, self.programming = app.nocturne_live, app.nocturne_programming
        self.programming.simple = True

    def pump(self, seconds=.4):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            self.root.update()
            time.sleep(.005)

    # ----- Performance -----
    def test_go_back_hold_stop_and_a_jump(self):
        app, live = self.app, self.live
        app.select_mode("Live")
        self.pump()
        self.assertFalse(app.performance_deck.scroll.shell.winfo_ismapped())
        self.assertIn("Welcome", live.go.cget("text"))
        live.go.invoke()
        live.go.invoke()
        self.pump()
        self.assertEqual((app.active_cue, live.now_name.cget("text"), live.now_number.cget("text")), ((1, 1), "Praise", "02"))
        self.assertIn("Worship", live.next_name.cget("text"))
        live.back.invoke()
        self.assertEqual(app.active_cue, (1, 0))
        live.rows[3]["frame"].event_generate("<Return>") if live.rows[3]["frame"].focus_force() else None
        self.root.update()
        live.deck.jump(3)
        self.pump()
        self.assertEqual((app.active_cue, live.next_name.cget("text")), ((1, 3), "01  Welcome"))                # it begins again, as on the deck of the other looks
        app.cue_timing[1, 0] = {"fade_in": 30.0, "fade_out": 30.0}
        live.deck.jump(0)
        live.hold.invoke()
        self.pump()
        self.assertEqual((app.hold_started is not None, live.hold.cget("text")), (True, "Resume"))
        live.hold.invoke()
        live.stop.invoke()
        self.pump()
        self.assertIsNone(app.transition)
        with mock.patch.object(app, "installation_fault", "cable"), mock.patch.object(app, "cue_advance_paused", lambda: True):
            live.refresh()
            self.assertTrue(live.go.instate(["disabled"]) and "FAULT" in live.go.cget("text"))

    def test_the_keyboard_of_the_live_page(self):
        app, live = self.app, self.live
        app.select_mode("Live")
        self.pump(.2)
        key = lambda action: live.deck.shortcut(types.SimpleNamespace(widget=live.stage), action)
        key("go")
        self.assertEqual(app.active_cue, (1, 0))
        key("go")
        key("previous")
        self.assertEqual(app.active_cue, (1, 0))
        look = live.deck.looks[0]["name"]
        key("look1")
        self.assertIn(look, live.deck.message)

    def test_looks_group_levels_presets_and_release(self):
        app, live = self.app, self.live
        app.select_mode("Live")
        self.pump()
        tiles = [w for w in live.strip.winfo_children()]
        self.assertTrue(tiles)
        seen = {t.look["name"] for t in tiles}
        while live.more.winfo_ismapped() and len(seen) < len(live.deck.looks):
            live.more.invoke()
            self.root.update()
            seen |= {t.look["name"] for t in live.strip.winfo_children()}
        self.assertEqual(seen, {look["name"] for look in live.deck.looks})
        live.strip.winfo_children()[0].apply()
        self.assertTrue(app.manual_overrides)
        app.go_cue((1, 1))
        app.program_attributes({"Red": 77}, ["Head 1"])
        live.refresh()
        live.release.invoke()
        self.assertFalse(app.manual_overrides)
        self.assertIn("Intensity 50 %", [item[0] for item in live.preset_items()])
        live.open_levels()
        levels = live.levels
        levels.faders["Heads"].set(40)
        self.assertEqual(app.group_masters["Heads"], 40)
        with mock.patch.object(app, "command_allowed", lambda *a, **k: False):
            levels.faders["Heads"].set(90)
            self.assertEqual((app.group_masters["Heads"], levels.faders["Heads"].get()), (40, 40))        # not allowed: the fader goes back
        levels.select("Front")
        self.assertEqual(app.programmer_targets(), ("Front 1",))
        levels.window.destroy()

    def test_the_other_look_gets_its_page_back(self):
        app = self.app
        app.select_mode("Live")
        self.pump(.2)
        self.assertIs(app.deck_stage, self.live.stage)
        ds.SYSTEM.set_theme("Midnight")
        self.pump(.2)
        self.assertTrue(app.performance_deck.scroll.shell.winfo_ismapped())
        self.assertEqual((app.deck_stage, app.live_keys, self.live.box, app.programming_stage), (app.performance_deck.stage, None, None, None))
        plots = len(app.stage_plots)
        app.nav_buttons["Programmer"].invoke()
        self.pump(.2)
        self.assertTrue(app.stage.winfo_viewable())
        self.assertFalse(self.programming.back_key.winfo_manager())
        for _ in range(3):
            ds.SYSTEM.set_theme("Nocturne")
            self.pump(.1)
            self.assertTrue(self.programming.stage.winfo_viewable())
            ds.SYSTEM.set_theme("Midnight")
            self.pump(.1)
            self.assertTrue(app.stage.winfo_viewable())                           # and not the empty place of the other page
        self.assertEqual((len(app.stage_plots), plots), (0, 0))

    # ----- Programming -----
    def open(self):
        self.app.nav_buttons["Programmer"].invoke()
        self.pump()
        return self.programming

    def test_choosing_lights(self):
        app, page = self.app, self.open()
        self.assertEqual(page.count.cget("text"), "All 7")
        page.tools["Odd"].invoke()
        self.assertEqual(set(app.programmer_targets()), {"Head 1", "Head 3", "Head 5", "Front 1"})
        page.tools["Even"].invoke()
        self.assertEqual((set(app.programmer_targets()), page.count.cget("text")), ({"Head 2", "Head 4", "Head 6"}, "3 selected"))
        self.assertEqual(page.tools["Even"].cget("style"), "Active.Compact.TButton")
        page.tools["None"].invoke()
        hits = {name: (x, y) for name, x, y in page.stage.plot.hits}
        self.assertEqual(len(hits), 7)
        click = lambda x, y, state=0: types.SimpleNamespace(x=x, y=y, state=state)
        page.press(click(*hits["Head 4"]))
        page.release(click(*hits["Head 4"]))
        page.press(click(*hits["Front 1"]))
        self.assertEqual(set(app.programmer_targets()), {"Head 4", "Front 1"})
        page.press(click(*hits["Head 4"]))
        self.assertEqual(app.programmer_targets(), ("Front 1",))
        (x0, y0), (x1, y1) = hits["Head 1"], hits["Head 3"]
        page.press(click(x0 - 30, y0 - 30))
        page.drag(click(x1, y1))
        page.release(click(x1 + 10, y1 + 10))
        self.assertEqual(set(app.programmer_targets()), {"Head 1", "Head 2", "Head 3"})
        page.press(click(x0 - 30, y0 - 30))
        page.release(click(x0 - 29, y0 - 30))                                     # a slip: nothing happens to the choice
        self.assertEqual(len(app.programmer_targets()), 3)
        items = {i[0]: i[1] for i in page.group_items() if i}
        items["Front"]()
        self.assertEqual(app.programmer_targets(), ("Front 1",))
        items["Invert"]()
        self.assertEqual(len(app.programmer_targets()), 6)

    def test_a_slider_is_one_step_and_goes_to_the_chosen_lights(self):
        app, page = self.app, self.open()
        page.take(["Head 1", "Head 2"])
        app.patch.levels["Head 2"]["Red"] = 9
        page.refresh()
        self.assertEqual((list(page.controls)[:5], page.controls["Red"].mixed), (["Dimmer", "Red", "Green", "Blue", "White"], True))
        red = page.controls["Red"]
        low, high = red.ends()
        steps = len(app.history.past) if hasattr(app.history, "past") else None
        red.pull(types.SimpleNamespace(x=low))
        red.pull(types.SimpleNamespace(x=low + (high - low) / 2))
        self.assertEqual(app.patch.levels["Head 1"]["Red"], 0)                    # still in the hand
        red.let_go()
        self.assertEqual([app.patch.levels[f"Head {n}"]["Red"] for n in (1, 2, 3)], [128, 128, 0])
        if steps is not None:
            self.assertEqual(len(app.history.past), steps + 1)
        app.undo_programming()
        self.assertEqual([app.patch.levels[f"Head {n}"]["Red"] for n in (1, 2)], [0, 9])
        page.take(["Front 1"])
        self.assertEqual(list(page.controls), ["Dimmer"])                         # what this light can do, no more
        page.show_family("Position")
        self.assertEqual([n for n in page.controls if n in ("Pan", "Tilt")], [])
        page.take(["Head 1"])
        before = page.controls["Pan"].value
        page.controls["Pan"].nudge(1)
        self.assertEqual(page.controls["Pan"].value // 257, round((before + 655) / 257))  # one hundredth of 65535, on a light without fine channels
        page.show_family("Raw DMX")
        page.controls["Red"].commit("Red", 33)
        self.assertEqual(page.controls["Red"].number.cget("text"), "33")
        with mock.patch.object(app, "command_allowed", lambda *a, **k: False):
            page.commit("Red", 200)
        self.assertEqual(app.patch.levels["Head 1"]["Red"], 33)
        page.show_family("All controls")

    def test_record_update_release_and_palettes(self):
        app, page = self.app, self.open()
        app.bank.set(1)
        app.go_cue((1, 1))
        page.take(["Head 1"])
        page.commit("Red", 210)
        page.free.invoke()
        app.transition = None
        page.commit("Green", 99)
        page.update.invoke()
        self.assertEqual(app.cues[1, 1]["Head 1"]["Green"], 99)
        self.assertIn("Undo", page.told.cget("text"))
        page.record.invoke()
        self.assertNotIn((1, 4), app.cues)                                       # the dialog asks first
        self.assertIs(page.record_cue(), page.recorder)                           # and there is only one
        self.assertTrue(page.recorder.record())
        self.assertIn((1, 4), app.cues)
        self.assertIn("Recorded", page.told.cget("text"))
        app.palettes["Color"] = {"Red wash": {f"Head {n}": {"Red": 255, "Green": 0, "Blue": 0} for n in range(1, 7)}}
        self.addCleanup(app.palettes.__setitem__, "Color", {})
        page.take(["Head 2", "Front 1"])
        dict((i[0], i[1]) for i in page.palette_items() if i)["Color  /  Red wash"]()
        self.assertEqual([app.patch.levels[f"Head {n}"]["Red"] for n in (2, 3)], [255, 0])                # only the chosen ones
        page.choose_with("None")
        page.use_palette("Color", "Red wash")
        self.assertEqual(app.patch.levels["Head 3"]["Red"], 255)

    def test_the_dialog_for_recording_a_cue(self):
        import nocturne_record
        app, page = self.app, self.open()
        for table in (app.cue_names, app.cue_timing, app.cue_effects):
            self.addCleanup(table.clear)
        self.addCleanup(app.effects.load, [])
        app.bank.set(1)
        app.effects.add("Pulse", ["Head 1"])
        page.take(["Head 1"])
        page.commit("Red", 77)
        dialog = page.record_cue()
        self.assertEqual((dialog.number.get(), dialog.stack.get(), dialog.follow.get(), dialog.key.cget("text")), ("5", "Bank 1", "None", "Record cue"))
        before = dict(app.cues)
        for field, wrong, words in ((dialog.number, "11", "1 to 10"), (dialog.number, "x", "1 to 10"), (dialog.fade_in, "soon", "Fade in"), (dialog.fade_out, "-1", "fade out"),
                                    (dialog.follow, "9999", "follow"), (dialog.name, "x" * 200, "")):
            old = field.get()
            field.set(wrong)
            self.assertFalse(dialog.record())
            self.assertIn(words, dialog.note.cget("text"))
            field.set(old)
        self.assertEqual(app.cues, before)
        dialog.name.set("New look")
        dialog.fade_in.set("3,5 s")
        dialog.fade_out.set("2")
        dialog.follow.set("12")
        dialog.switch.turn()
        self.assertIn("stops effects", dialog.note.cget("text"))
        with mock.patch.object(app, "command_allowed", lambda *a, **k: False):
            self.assertFalse(dialog.record())
        self.assertTrue(dialog.record())
        key = 1, 4
        self.assertEqual((app.cue_names[key], app.cue_timing[key], app.cue_effects[key]), ("New look", {"fade_in": 3.5, "fade_out": 2.0, "delay": 0.0, "follow": 12.0}, []))
        self.assertEqual(app.cues[key]["Head 1"]["Red"], 77)
        again = page.record_cue()                                                  # replacing is said before it happens
        again.number.set("5")
        self.assertEqual(again.key.cget("text"), "Replace cue")
        self.assertIn("New look", again.note.cget("text"))
        page.commit("Red", 11)
        self.assertTrue(again.record())
        self.assertEqual((app.cues[key]["Head 1"]["Red"], len(app.cue_effects[key]), key in app.cue_names), (11, 1, False))
        app.undo_programming()
        self.assertEqual((app.cues[key]["Head 1"]["Red"], app.cue_names[key]), (77, "New look"))
        meanwhile = page.record_cue()                                              # a cue comes into the place while the dialog is open
        meanwhile.number.set("6")
        app.cues[1, 5] = {n: dict(v) for n, v in app.patch.levels.items()}
        self.assertFalse(meanwhile.record())
        self.assertEqual(meanwhile.key.cget("text"), "Replace cue")
        for slot in range(10):
            app.cues[1, slot] = app.cues[1, 5]
        meanwhile.window.destroy()
        full = page.record_cue()
        self.assertIn("full", full.note.cget("text"))
        self.assertEqual((full.banks()[-1], full.stack.get(), full.number.get(), full.key.cget("text")), (2, "Bank 2", "1", "Record cue"))
        full.window.destroy()
        self.assertEqual([nocturne_record.seconds(t, "", none=True) for t in ("3 s", "", "none", "0,5")], [3.0, None, None, .5])

    def test_the_detailed_page_and_back(self):
        app, page = self.app, self.open()
        page.detailed()
        self.pump(.2)
        self.assertTrue(app.stage.winfo_viewable() and page.back_key.winfo_viewable())
        app.nav_buttons["Effects"].invoke()
        app.nav_buttons["Visualizer"].invoke()
        self.pump(.2)
        self.assertTrue(app.stage.winfo_viewable())
        app.nav_buttons["Programmer"].invoke()
        self.pump(.2)
        self.assertTrue(app.stage.winfo_viewable())                               # the choice is remembered
        page.back()
        self.pump(.2)
        self.assertTrue(page.stage.winfo_viewable())

    # ----- the map -----
    def test_places_colours_and_aim(self):
        app, page = self.app, self.open()
        app.go_cue((1, 1))
        app.advance_transition()
        self.pump()
        plot = page.stage.plot
        at = {name: (x, y) for name, x, y in plot.hits}
        self.assertLess(at["Head 1"][1], at["Front 1"][1])                        # .8 of the depth is far from the audience: further up
        self.assertLess(at["Head 1"][0], at["Head 6"][0])
        texts = [page.stage.itemcget(i, "text") for i in page.stage.find_all() if page.stage.type(i) == "text"]
        self.assertIn("PULPIT", texts)
        self.assertNotIn("CENTER", texts)
        self.assertTrue(any("6 moving heads" in t and "1 other light" in t for t in texts))
        fill = lambda index: page.stage.itemcget(plot.lights[index][2], "fill")
        blue = fill(0)
        self.assertGreater(int(blue[5:7], 16), 180)
        app.set_black(True)
        self.pump()
        self.assertNotEqual(fill(0), blue)
        self.assertEqual({page.stage.itemcget(light[3], "state") for light in plot.lights}, {"hidden"})
        app.set_black(False)
        self.pump()
        self.assertEqual(fill(0), blue)
        self.assertFalse(plot.draw(page.stage.winfo_width(), page.stage.winfo_height()))                  # nothing changed: nothing drawn

    def test_many_lights(self):
        from enterprise_pool import EnterprisePatch
        import measure_capacity
        app = self.app
        app.patch = EnterprisePatch()
        measure_capacity.build(app.patch, 700)
        app.positions = {}
        page = self.open()
        self.pump(1.2)
        plot = page.stage.plot
        self.assertEqual((len(plot.hits), plot.lights[0][3]), (700, None))
        texts = [page.stage.itemcget(i, "text") for i in page.stage.find_all() if page.stage.type(i) == "text"]
        self.assertTrue(any("not placed yet" in t for t in texts))
        app.patch.blackout = False                                                # a new patch begins dark
        for name in app.patch.levels:
            app.patch.levels[name].update({k: 255 for k in ("Dimmer", "Red") if k in app.patch.levels[name]})
        self.pump(1.8)
        dark = [i for i, light in enumerate(plot.lights) if page.stage.itemcget(light[2], "fill") == ds.SYSTEM.palette("#263648")]
        self.assertEqual(dark, [])                                                # part by part, and none is forgotten
        measured = []
        for _ in range(5):
            began = time.perf_counter()
            plot.draw(page.stage.winfo_width(), page.stage.winfo_height())
            measured.append(time.perf_counter() - began)
        self.assertLess(sorted(measured)[2], .01)
        app.patch = EnterprisePatch()
        measure_capacity.build(app.patch, stage_plot.MOST + 1)
        self.live.set_view("Plot")
        self.assertEqual(self.live.stage.view, "3D")


if __name__ == "__main__":
    unittest.main()
