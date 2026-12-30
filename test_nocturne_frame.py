"""The frame of the Nocturne look: every page and key of the other frame is there, and the other frame comes back as it was. Simulated, output off."""
import time
import types
import tkinter as tk
import unittest
from unittest import mock

import design_system as ds
import nocturne_frame as nf


class Places(unittest.TestCase):
    def test_the_open_page_is_found(self):
        for label, caption, mode, wanted in (("Visualizer", "Stage Design", "Program", ("Stage", "Design")), ("Visualizer", "Enterprise programmer", "Program", ("Stage", "Visualizer")),
                                             ("Programmer", "Enterprise programmer", "Program", ("Program", "Programmer")), ("Hardware", "Network Center", "Setup", ("Hardware", "Setup")),
                                             ("Hardware", "Network Routing", "Program", ("Hardware", "Diagnostics")), ("Fixtures", "Fixture Inventory", "Program", ("Patch", "Fixtures")),
                                             ("Nowhere", "Nothing", "Program", (None, None))):
            self.assertEqual(nf.place_of(label, caption, mode), wanted)

    def test_universes_in_words(self):
        app = lambda *u: types.SimpleNamespace(patch=types.SimpleNamespace(fixtures={n: types.SimpleNamespace(universe=v) for n, v in enumerate(u)}))
        self.assertEqual([nf.universes(app(*u)) for u in ((), (4,), (1, 2, 3, 3), (1, 5, 9))], ["No universes", "U4", "U1–U3", "3 universes"])


class Console(unittest.TestCase):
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
        ds.SYSTEM.set_theme("Nocturne")
        self.root.update()
        self.frame = self.app.nocturne_frame

    def shape(self):
        return [(str(w), {k: str(v) for k, v in w.pack_info().items()}) for w in self.root.pack_slaves()]

    def test_the_other_frame_comes_back_as_it_was(self):
        app = self.app
        app.select_workspace("Effects Engine", "Effects")
        ds.SYSTEM.set_theme("Midnight")
        self.root.update()
        before, own = self.shape(), (app.output_button, app.blackout_button, app.master_spin, app.program_keys)
        count = len(self.root.winfo_children())
        traces = len(app.master.trace_info())
        self.assertTrue(app.sidebar.winfo_ismapped())
        for _ in range(4):
            ds.SYSTEM.set_theme("Nocturne")
            self.root.update()
            self.assertTrue(self.frame.on and self.frame.rail.winfo_ismapped() and self.frame.top.winfo_ismapped() and self.frame.foot.winfo_ismapped())
            self.assertFalse(app.sidebar.winfo_ismapped() or own[1].winfo_ismapped() or app.mode_row.winfo_ismapped())
            self.assertIsNot(app.blackout_button, own[1])
            app.select_mode("Live")
            app.select_workspace("Effects Engine", "Effects")
            self.assertFalse(app.sidebar.winfo_manager())
            ds.SYSTEM.set_theme("Midnight")
            self.root.update()
            self.assertEqual(self.shape(), before)
            self.assertEqual((app.output_button, app.blackout_button, app.master_spin, app.program_keys), own)
        self.assertEqual((len(self.root.winfo_children()), len(app.master.trace_info())), (count, traces))
        self.assertTrue(app.sidebar.winfo_ismapped() and own[1].winfo_ismapped() and own[1].winfo_viewable())

    def test_every_page_of_the_other_list_is_in_the_rail(self):
        app = self.app
        reached = set()
        for group, items in nf.GROUPS:
            for name, _label, _caption in items:
                self.frame.groups[group][0].invoke()
                self.root.update()
                if len(items) > 1:
                    self.assertTrue(self.frame.pages[group, name].winfo_ismapped(), (group, name))
                    self.frame.pages[group, name].invoke()
                    self.root.update()
                    self.assertEqual(self.frame.pages[group, name].cget("style"), "Active.Sub.Rail.TButton")
                self.assertEqual(self.frame.groups[group][0].cget("style"), "Active.Rail.TButton")
                self.assertEqual([g for g, (_b, _m, subs) in self.frame.groups.items() if subs.winfo_manager()], [group] if len(items) > 1 else [])
                if app.current_mode() != "Setup":
                    reached.add(app.current_workspace())
        self.assertLessEqual(set(app.nav_buttons), reached)
        self.frame.pages["Program", "Timeline"].invoke()
        self.frame.groups["Patch"][0].invoke()
        self.frame.groups["Program"][0].invoke()                                  # a group opens the page last used in it
        self.assertEqual(app.current_workspace(), "Timeline")

    def test_the_menu_of_a_very_small_window_has_every_page(self):
        items = {item[0]: item[1] for item in self.frame.menu_items() if item}
        self.assertEqual(len(items), sum(len(pages) for _g, pages in nf.GROUPS) + 3)
        items["Program  /  Scenes"]()
        self.assertEqual(self.app.current_workspace(), "Scenes")
        items["Hardware  /  Setup"]()
        self.assertEqual(self.app.current_mode(), "Setup")
        items["Connect"]()
        self.assertEqual(self.app.current_workspace(), "Integrations")

    def test_rows_follow_the_text_size_while_the_console_runs(self):
        """A row kept its height: "All types" was cut in half at 200 % until the next start, in every look."""
        app = self.app
        self.addCleanup(ds.SYSTEM.set_scale, 100)
        app.select_workspace("Effects Engine", "Effects")
        self.root.update()
        rows = [w for w in self.walk(self.root) if hasattr(w, "_high") and w.winfo_viewable()]
        self.assertTrue(rows)
        for scale in (200, 100):
            ds.SYSTEM.set_scale(scale)
            self.root.update()
            self.assertEqual({(int(w.cget("height")), ds.SYSTEM.px(w._high)) for w in rows if int(w.cget("height")) != ds.SYSTEM.px(w._high)}, set())

    def walk(self, widget):
        for child in widget.winfo_children():
            yield child
            yield from self.walk(child)

    def test_playback_output_and_blackout(self):
        app = self.app
        app.select_workspace("Effects Engine", "Effects")
        self.root.update()
        self.assertTrue(all(key.winfo_ismapped() for key in app.program_keys))
        before = app.patch.blackout
        app.blackout_button.invoke()
        self.assertNotEqual(app.patch.blackout, before)
        self.frame.paint()
        self.assertEqual("ACTIVE" in app.blackout_button.cget("text"), app.patch.blackout)
        app.blackout_button.invoke()
        self.assertEqual(app.patch.blackout, before)
        for mode in ("Live", "Setup"):
            app.select_mode(mode)
            self.root.update()
            self.assertFalse(any(key.winfo_ismapped() for key in app.program_keys), mode)
            self.assertTrue(app.blackout_button.winfo_viewable() and app.output_button.winfo_viewable(), mode)
        live = app.live_output
        for state, words, tone in (({"waiting": True}, "RECONNECTING", "Wait"), ({}, "OFF", "Bar")):
            with mock.patch.multiple(live, **state) if state else mock.patch.object(live, "message", "Output off"):
                self.frame.paint()
                self.assertIn(words, app.output_button.cget("text"))
                self.assertTrue(app.output_button.cget("style").startswith(tone))
        with mock.patch.object(app, "installation_fault", "cable", create=True):
            self.frame.paint()
            self.assertIn("OUTPUT FAULT", self.frame.pill.cget("text") + self.frame.left.cget("text"))

    def test_the_master_never_jumps(self):
        app, master = self.app, self.frame.master
        self.addCleanup(app.master.set, 100)
        self.root.update()
        app.master.set(80)
        click = lambda x: master.press(types.SimpleNamespace(x=x))
        click(master.place(5))
        self.assertEqual(app.master.get(), 75)                                    # far from the thumb: one step
        master.drag(types.SimpleNamespace(x=master.place(5)))
        self.assertEqual(app.master.get(), 75)                                    # and holding on there does nothing more
        click(master.place(100))
        self.assertEqual(app.master.get(), 80)
        click(master.place(80) + 2)
        self.assertEqual(app.master.get(), 80)                                    # taking hold of it changes nothing
        master.drag(types.SimpleNamespace(x=master.place(40) + 2))
        self.assertEqual(app.master.get(), 40)
        master.drag(types.SimpleNamespace(x=-500))
        self.assertEqual(app.master.get(), 0)
        master.event_generate("<ButtonRelease-1>")
        master.drag(types.SimpleNamespace(x=master.place(90)))
        self.assertEqual(app.master.get(), 0)
        self.frame.paint()
        self.assertEqual(self.frame.percent.cget("text"), "0%")

    def test_long_names_and_small_windows(self):
        app = self.app
        was = app.show_name.get()
        self.addCleanup(app.show_name.set, was)
        self.addCleanup(self.root.geometry, "1536x960+0+0")
        app.show_name.set("The very long name of a very long Sunday service with guests, part one of three, evening")
        for size, step in (("1536x960", 0), ("1280x720", 1), ("900x640", 2), ("700x560", 3)):
            self.root.geometry(size + "+0+0")
            until = time.monotonic() + 1
            while time.monotonic() < until:                                       # its own clock notices the new size
                self.root.update()
                time.sleep(.01)
            self.assertEqual(self.frame.step()[0], step, size)
            for key in (app.blackout_button, app.output_button):
                self.assertTrue(key.winfo_viewable() and key.winfo_width() >= key.winfo_reqwidth(), size)
                self.assertLessEqual(key.winfo_rootx() + key.winfo_width(), self.root.winfo_rootx() + self.root.winfo_width(), size)
            self.assertEqual((bool(self.frame.rail.winfo_ismapped()), self.frame.menu is None), (step < 3, step < 3), size)
            title = self.frame.title
            self.assertTrue(title.cget("text").startswith("The"), size)
            self.assertLessEqual(title.winfo_rootx() + title.winfo_reqwidth(), app.output_button.winfo_rootx() + 2, size)


if __name__ == "__main__":
    unittest.main()
