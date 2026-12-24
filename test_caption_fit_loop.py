"""Layout callbacks that measure what they change must settle (macOS freezes in the RC1 build)."""
import os
import tkinter as tk
import unittest
from unittest import mock

import fluid_text


class Caption:
    def __init__(self, text):
        self.options = {"text": text, "width": 12}

    def cget(self, name):
        return self.options[name]

    def configure(self, **options):
        self.options.update(options)


class Container:
    """Its width depends on the caption, and a change is delivered during update_idletasks, as in Tk."""

    def __init__(self, button, width_long, width_short):
        self.button, self.widths = button, (width_long, width_short)
        self.last, self.calls, self.fit = None, 0, None

    def long(self):
        return self.button.cget("text") == "Copy values"

    def winfo_width(self):
        return self.widths[0] if self.long() else self.widths[1]

    def winfo_reqwidth(self):
        return 250 if self.long() else 150

    def bind(self, _sequence, handler, add=None):
        self.fit = handler

    def update_idletasks(self):
        self.calls += 1
        if self.calls > 60:
            raise AssertionError("the captions never settle")
        if self.winfo_width() != self.last:
            self.last = self.winfo_width()
            self.fit()


class CaptionFitLoopTests(unittest.TestCase):
    def test_settles_on_the_short_caption_when_width_follows_the_caption(self):
        button = Caption("Copy values")
        bar = Container(button, 200, 300)
        fit = fluid_text.short_texts(bar, {button: "Copy"})
        for _ in range(5):
            fit()
        self.assertEqual(button.cget("text"), "Copy")
        self.assertLess(bar.calls, 10)

    def test_long_caption_still_returns_when_there_is_room(self):
        button = Caption("Copy values")
        bar = Container(button, 200, 200)
        fit = fluid_text.short_texts(bar, {button: "Copy"})
        fit()
        self.assertEqual(button.cget("text"), "Copy")
        bar.widths = (260, 260)
        fit()
        self.assertEqual(button.cget("text"), "Copy values")


class PageWidthTests(unittest.TestCase):
    def test_a_page_with_two_resting_widths_keeps_the_narrow_one(self):
        page, given = fluid_text.PageWidth(), []
        for step in range(40):                       # what macOS did: 1062, 968, 1062, 968 ...
            given.append(page.choose(968, 1062 if step % 2 else 900, now=step * .005))
        self.assertEqual(set(given[12:]), {968})

    def test_the_same_cycle_on_a_busy_computer_ends_too(self):
        page = fluid_text.PageWidth()
        given = [page.choose(968, 1062 if step % 2 else 900, now=step * .8) for step in range(40)]
        self.assertEqual(set(given[12:]), {968})
        attempts = fluid_text.Attempts()
        self.assertEqual(sum(attempts.allow(968, now=10 + step * .3) for step in range(12)), fluid_text.Attempts.LIMIT)
        self.assertTrue(attempts.allow(700, now=46))

    def test_ordinary_content_and_window_changes_are_followed(self):
        page = fluid_text.PageWidth()
        self.assertEqual(page.choose(1000, 800, now=0), 1000)
        self.assertEqual(page.choose(1000, 1300, now=.1), 1300)
        self.assertEqual(page.choose(700, 1300, now=.2), 1300)
        for step in range(30):
            page.choose(700, 1300 if step % 2 else 650, now=.3 + step * .005)
        self.assertEqual(page.choose(700, 1300, now=.5), 700)
        self.assertEqual(page.choose(720, 1300, now=.6), 1300)     # a new window width starts again
        self.assertEqual(page.choose(720, 1250, now=9), 1250)      # and so does new content later on


class LegendTests(unittest.TestCase):
    def test_names_fit_with_room_for_the_rest_note(self):
        from patch_workspace import legend_count
        self.assertEqual(legend_count([100] * 3, 60, 300), 3)
        self.assertEqual(legend_count([100] * 3, 60, 299), 2)
        self.assertEqual(legend_count([100] * 9, 60, 1000), 6)        # never more than six names
        self.assertEqual(legend_count([100] * 9, 60, 40), 0)
        self.assertEqual(legend_count([100] * 9, 60, None), 6)        # not laid out yet


@unittest.skipUnless(os.environ.get("DISPLAY") or os.name == "nt" or os.uname().sysname == "Darwin", "needs a display")
class FlowTests(unittest.TestCase):
    def test_a_row_that_cannot_fit_is_wrapped_once_per_content(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.geometry("150x200")
        row = tk.Frame(root)
        row.pack(fill="x")
        for _ in range(4):
            tk.Label(row, text="A control").pack(side="left")
        fluid_text.flow(row)
        real, wraps = fluid_text._wrap_lines, []

        def wrap(target, width):
            wraps.append(width)
            done = real(target, width)
            for holder in target.pack_slaves():         # still too wide, whatever is done
                holder.winfo_reqwidth = lambda: 9999
            return done
        with mock.patch.object(fluid_text, "_wrap_lines", wrap):
            root.update()
            for _ in range(8):
                for child in row.winfo_children():
                    child.event_generate("<Configure>")
                root.update()
        self.assertGreaterEqual(len(wraps), 1)
        self.assertLessEqual(len(wraps), 3)

    def test_lines_are_laid_out_again_when_the_row_gets_wider(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.geometry("120x300")
        row = tk.Frame(root)
        row.pack(fill="x")
        for _ in range(5):
            tk.Frame(row, width=100, height=20).pack(side="left")
        fluid_text.flow(row)
        root.update()
        self.assertEqual([len(line.pack_slaves()) for line in row.pack_slaves()], [1] * 5)
        root.geometry("450x300")                   # room for four, not for five
        root.update()
        root.update()
        self.assertEqual([len(line.pack_slaves()) for line in row.pack_slaves()], [4, 1])

    def test_a_long_fitting_pass_goes_on_later(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        page = tk.Frame(root)
        page.pack()
        for times in range(2, 6):
            tk.Label(page, text="A long hint about this part of the page " * times).pack(anchor="w")
        with mock.patch.object(fluid_text, "BUDGET", -1):
            fluid_text.follow(page, 300)
        self.assertTrue(page._fluid_more)
        for _ in range(3):
            fluid_text.follow(page, 300)
        self.assertFalse(page._fluid_more)
        root.update_idletasks()
        self.assertLessEqual(page.winfo_reqwidth(), 304)     # was over 700


if __name__ == "__main__":
    unittest.main()
