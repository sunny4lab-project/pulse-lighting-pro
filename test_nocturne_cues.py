"""The Show Control page of the Nocturne look (Figma 36:490) drives the console's own cue commands. Simulated: no output, no light."""
import time
import tkinter as tk
import types
import unittest
from unittest import mock

import design_system as ds
from patch_engine import Fixture
from tk_pump import pump

HEAD = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4}


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"No display: {exc}")
        from enterprise_console import EnterpriseConsole
        cls.app = EnterpriseConsole(cls.root)
        cls.root.geometry("1536x960+0+0")
        pump(cls.root)

    @classmethod
    def tearDownClass(cls):
        ds.SYSTEM.set_theme(ds.DEFAULT_THEME)
        cls.app.quit() if hasattr(cls.app, "quit") else cls.root.destroy()

    def setUp(self):
        from enterprise_pool import EnterprisePatch
        app = self.app
        app.patch = EnterprisePatch()
        app.patch.add_many([Fixture(f"Head {n + 1}", 1, n * 4 + 1, 4, dict(HEAD), "Heads") for n in range(3)])
        for store in (app.cues, app.cue_names, app.cue_effects, app.cue_timing, app.manual_overrides, app.stack_positions):
            store.clear()
        app.pixel_looks["cues"].clear()
        app.cue_stack, app.effects.layers = [], []
        app.timeline_stop()
        app.transition = app.hold_started = app.active_cue = app.follow_at = app.installation_fault = None
        app.fade_seconds.set(0)
        app.fade_out_seconds.set(0)
        app.playback_stack = 1
        for slot, (name, level) in enumerate((("Welcome", 60), ("Praise", 200), ("Worship", 120), ("Sermon", 80))):
            app.cues[1, slot] = {n: {**v, "Dimmer": level} for n, v in app.patch.levels.items()}
            app.cue_names[1, slot] = name
        app.patch.blackout = False
        app.refresh_table()
        ds.SYSTEM.set_theme("Nocturne")
        page = self.page = app.nocturne_cues
        page.simple, page.picked, page.touched, page.drafts, page.loaded = True, None, False, {}, None
        app.select_workspace("Show Control")
        self.wait()

    def wait(self, seconds=.25):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            pump(self.root, .05)
            time.sleep(.005)

    def cells(self, column):
        from show_control import cue_rows
        return [self.page.line(row)[column][0] for row in cue_rows(self.app)]

    def test_what_the_page_says(self):
        app, page = self.app, self.page
        app.cue_effects[1, 1] = [{"id": 1, "name": "Praise · Wave", "shape": "Wave"}]
        app.pixel_looks["cues"]["1:2"] = "Ocean"
        app.cue_timing[1, 3] = {"fade_in": 4.0, "fade_out": 2.0, "delay": 0.0, "follow": 9.0}
        app.go_cue((1, 1), stack=1)
        app.advance_transition()
        page.refresh()
        self.assertTrue(page.page.winfo_viewable())
        self.assertEqual(self.cells("NAME"), ["Welcome", "Praise", "Worship", "Sermon"])
        self.assertEqual(self.cells("STATUS"), ["Played", "On stage", "Next", "Ready"])
        self.assertEqual(self.cells("LOOK / FX"), ["—", "Wave", "Ocean", "—"])
        self.assertEqual((self.cells("IN")[3], self.cells("OUT")[3], self.cells("FOLLOW")), ("4.0", "2.0", ["—", "—", "—", "9 s"]))
        self.assertEqual((page.where.cget("text"), page.now.cget("text"), page.next.cget("text")), ("ACTIVE CUE 02  /  NEXT 03", "02 Praise", "03 Worship"))
        self.assertEqual((page.key(), page.title.cget("text"), page.fields["name"].get()), ((1, 2), "Cue 03  /  Worship", "Worship"))      # the next one, until a person chooses

    def test_there_is_always_one_go_and_one_stop_in_sight(self):
        app, page, bar = self.app, self.page, self.app.nocturne_frame.keys
        self.assertEqual((page.go is not None, bool(bar.winfo_manager())), (True, False))
        with mock.patch.object(page, "step", lambda: 2):                           # a very small window scrolls: the bar below has them
            page.build()
            page.refresh()
            self.assertEqual((page.go, page.playback_keys(), bool(bar.winfo_manager())), (None, None, True))
        page.build()
        self.assertFalse(bar.winfo_manager())
        page.detailed()
        self.assertTrue(bar.winfo_manager())
        page.back()
        self.assertFalse(bar.winfo_manager())
        app.select_workspace("Timeline")
        self.assertTrue(bar.winfo_manager())

    def test_go_hold_back_stop_and_a_double_click(self):
        app, page = self.app, self.page
        page.go.invoke()
        page.go.invoke()
        self.assertEqual(app.active_cue, (1, 1))
        page.refresh()
        page.previous.invoke()
        self.assertEqual(app.active_cue, (1, 0))
        page.pick(2)
        self.assertEqual((app.active_cue, page.key()), ((1, 0), (1, 2)))           # choosing plays nothing
        page.play(3)
        self.assertEqual(app.active_cue, (1, 3))
        app.cue_timing[1, 0] = {"fade_in": 30.0, "fade_out": 30.0}
        page.play(0)
        page.hold.invoke()
        page.refresh()
        self.assertEqual((app.hold_started is not None, page.hold.cget("text")), (True, "Resume"))
        page.hold.invoke()
        page.stop.invoke()
        self.assertIsNone(app.transition)
        with mock.patch.object(app, "cue_advance_paused", lambda: True):
            page.refresh()
            self.assertTrue(page.go.instate(["disabled"]))
            self.assertIn("FAULT", page.where.cget("text"))
        with mock.patch.object(app, "command_allowed", lambda *a, **k: False):
            page.play(2)
        self.assertEqual(app.active_cue, (1, 0))

    def test_name_and_times_are_one_step_and_the_light_stays(self):
        app, page = self.app, self.page
        page.pick(1)
        light = {n: dict(v) for n, v in app.cues[1, 1].items()}
        app.program_attributes({"Red": 99}, ["Head 1"])                            # something else is on stage now
        for field, wrong, words in (("fade_in", "soon", "Fade in"), ("fade_out", "-2", "fade out"), ("delay", "x", "Delay"), ("follow", "99999", "follow"), ("name", "a" * 70, "60")):
            old = page.fields[field].get()
            page.fields[field].set(wrong)
            self.assertFalse(page.update_cue())
            self.assertIn(words, page.told.cget("text"))
            page.fields[field].set(old)
        self.assertEqual((app.cue_timing, page.drafts), ({}, {}))
        for field, value in (("name", "Fast praise"), ("fade_in", "2,5"), ("fade_out", ""), ("delay", "1 s"), ("follow", "None")):
            page.fields[field].set(value)
        with mock.patch.object(app, "command_allowed", lambda *a, **k: False):
            self.assertFalse(page.update_cue())
        self.assertTrue(page.update_cue())
        self.assertEqual((app.cue_names[1, 1], app.cue_timing[1, 1]), ("Fast praise", {"fade_in": 2.5, "fade_out": None, "delay": 1.0, "follow": None}))
        self.assertEqual(app.cues[1, 1], light)
        app.undo_programming()
        page.refresh()
        self.assertEqual((app.cue_names[1, 1], app.cue_timing, page.fields["name"].get(), page.fields["fade_in"].get()), ("Praise", {}, "Praise", ""))

    def test_what_was_typed_is_not_lost(self):
        app, page = self.app, self.page
        page.pick(1)
        page.fields["fade_in"].set("7")
        page.refresh()
        self.assertIn("Not stored", (page.speak(), setattr(page, "until", 0), page.speak(), page.told.cget("text"))[-1])
        page.go.invoke()                                                           # playback goes on; the field stays
        page.refresh()
        self.assertEqual((page.key(), page.fields["fade_in"].get()), ((1, 1), "7"))
        page.pick(2)
        self.assertEqual(page.fields["fade_in"].get(), "")
        page.pick(1)
        self.assertEqual(page.fields["fade_in"].get(), "7")
        self.assertEqual(app.cue_timing, {})
        page.build()                                                               # another window size
        self.assertEqual(page.fields["fade_in"].get(), "7")
        app.delete_cue((1, 1))
        page.refresh()
        self.assertEqual(page.drafts, {})

    def test_run_after_the_previous_cue(self):
        app, page = self.app, self.page
        page.pick(0)
        self.assertFalse(page.switch.usable)                                       # the first one starts with GO
        page.pick(2)
        page.switch.turn()
        self.assertEqual((app.cue_timing[1, 1]["follow"], page.after.get()), (0.0, True))
        app.cue_timing[1, 1]["follow"] = 50.0
        page.play(1)
        app.advance_transition()
        self.assertEqual(app.follow_at[1], (1, 1))
        page.switch.turn()                                                         # taken away while it was waiting: it does not run any more
        self.assertEqual((app.cue_timing[1, 1]["follow"], page.after.get(), app.follow_at), (None, False, None))
        app.undo_programming()
        page.refresh()
        self.assertTrue(page.after.get())
        app.cue_timing[1, 1]["follow"] = 0.0
        page.play(1)
        app.advance_transition()
        app.advance_transition()
        self.assertEqual(app.active_cue, (1, 2))                                   # and with it, by itself

    def test_a_copy_and_its_end(self):
        app, page = self.app, self.page
        app.cue_effects[1, 1] = [{"id": 1, "name": "Wave", "shape": "Wave"}]
        app.cue_timing[1, 1] = {"fade_in": 3.0, "fade_out": 3.0, "delay": 0.0, "follow": None}
        page.pick(1)
        self.assertEqual(page.duplicate(), (1, 4))
        self.assertEqual((app.cue_names[1, 4], app.cue_timing[1, 4], page.key()), ("Praise copy", app.cue_timing[1, 1], (1, 4)))
        app.cues[1, 4]["Head 1"]["Dimmer"] = 1
        app.cue_effects[1, 4][0]["name"] = "Other"
        self.assertEqual((app.cues[1, 1]["Head 1"]["Dimmer"], app.cue_effects[1, 1][0]["name"]), (200, "Wave"))        # a copy of its own
        app.undo_programming()
        self.assertNotIn((1, 4), app.cues)
        page.pick(1)
        app.go_cue((1, 1), stack=1)
        app.advance_transition()
        lights = {n: dict(v) for n, v in app.patch.levels.items()}
        with mock.patch.object(app, "command_allowed", lambda *a, **k: False):
            self.assertFalse(page.remove_cue())
            self.assertIsNone(page.duplicate())
        self.assertTrue(page.remove_cue())
        self.assertNotIn((1, 1), app.cues)
        self.assertEqual(app.patch.levels, lights)
        app.undo_programming()
        self.assertEqual(app.cue_names[1, 1], "Praise")
        for slot in range(10):
            app.cues.setdefault((1, slot), app.cues[1, 0])
        page.pick(0)
        self.assertIsNone(page.duplicate())
        self.assertIn("full", page.told.cget("text"))

    def test_the_timeline(self):
        app, page = self.app, self.page
        app.cue_stack = [(1, 0, 2.0), (1, 1, 5.0), (1, 0, 5.0)]                     # the same cue twice
        app.playback_stack = "timeline"
        page.refresh()
        self.assertEqual(self.cells("FOLLOW"), ["at 00:02.0", "at 00:07.0", "at 00:12.0"])
        page.pick(2)
        self.assertEqual((page.picked, page.switch.usable, page.entries["follow"].instate(["disabled"])), ((2, (1, 0)), False, True))
        self.assertTrue(page.remove_cue())
        self.assertEqual(([c[:2] for c in app.cue_stack], (1, 0) in app.cues), ([(1, 0), (1, 1)], True))
        page.pick(0)
        self.assertEqual(page.duplicate(), (1, 4))
        self.assertEqual(app.cue_stack, [(1, 0, 2.0), (1, 4, 0.0), (1, 1, 5.0)])     # beside its original; the others keep their times
        app.timeline_play()
        self.assertFalse(page.remove_cue())
        self.assertIn("Stop it first", page.told.cget("text"))
        app.timeline_stop()

    def test_stacks_recording_and_the_detailed_page(self):
        app, page = self.app, self.page
        app.cues[3, 0] = app.cues[1, 0]
        names = [item[0] for item in page.stack_items()]
        self.assertEqual(names, ["All cues", "Stack 1 · 4 cues", "Stack 3 · 1 cue"])
        dict(page.stack_items())["Stack 3 · 1 cue"]()
        self.assertEqual((app.playback_stack, page.key(), page.stack_name.cget("text")), (3, (3, 0), "Stack 3"))
        dialog = page.record_cue()
        self.assertEqual((dialog.stack.get(), dialog.number.get()), ("Bank 3", "2"))
        self.assertTrue(dialog.record())
        self.assertEqual(page.key(), (3, 1))
        dialog = page.new_stack()
        self.assertEqual((dialog.stack.get(), dialog.number.get()), ("Bank 2", "1"))
        self.assertTrue(dialog.record())
        self.assertEqual((app.playback_stack, (2, 0) in app.cues), (3, True))      # what GO plays did not change
        self.assertIn("Choose that stack", page.told.cget("text"))
        page.detailed()
        self.wait()
        self.assertTrue(app.show_control.table.winfo_viewable() and page.back_key.winfo_manager())
        page.back_key.invoke()
        self.wait()
        self.assertTrue(page.page.winfo_viewable())
        ds.SYSTEM.set_theme("Midnight")
        self.wait()
        self.assertTrue(app.show_control.table.winfo_viewable())
        self.assertIsNone(page.box)
        self.assertFalse(page.back_key.winfo_manager())

    def test_a_long_list_draws_only_what_is_in_sight(self):
        app, page = self.app, self.page
        for bank in range(2, 102):
            for slot in range(10):
                app.cues[bank, slot] = app.cues[1, 0]
        app.playback_stack = 0
        page.refresh()
        self.assertLess(len(page.list.find_all()), 220)
        page.list.move(10 ** 6)
        self.assertEqual(page.key(), (101, 9))
        self.assertGreater(page.list.first, 900)
        page.list.press(types.SimpleNamespace(y=page.list.head() + 3))
        self.assertEqual(page.picked[0], int(page.list.first))
        started = time.perf_counter()
        for _ in range(10):
            page.refresh()
        self.assertLess((time.perf_counter() - started) / 10, .04)

    def test_an_empty_show(self):
        app, page = self.app, self.page
        app.cues.clear()
        app.cue_names.clear()
        page.refresh()
        self.assertEqual((page.key(), page.update_cue(), page.remove_cue(), page.duplicate()), (None, False, False, None))
        self.assertTrue(page.go.instate(["disabled"]) and page.update.instate(["disabled"]))


if __name__ == "__main__":
    unittest.main()
