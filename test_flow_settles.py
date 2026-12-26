"""A row that continues on a second line comes to rest, whatever its page does with the width it is given.

On Windows the Settings page gave the row of window buttons one width while it stood in one arrangement and another width in the next:
the row moved, the page answered, and the window never came back. Rare, and only found by tracing the window (trace_window.py)."""
import time
import tkinter as tk
import unittest
from tkinter import ttk

import fluid_text


class RestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover
            raise unittest.SkipTest(f"No display: {exc}")

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def row(self, answer):
        """A row of six buttons on a page that sets the width by ``answer(lines)``; returns (row, moves, page)."""
        page = tk.Frame(self.root, width=900, height=300)
        page.pack_propagate(False)
        page.pack()
        self.addCleanup(page.destroy)
        row = fluid_text.flow(ttk.Frame(page))
        row.pack(fill="x")
        for n in range(6):
            tk.Frame(row, width=100, height=20).pack(side="left")
        moves = []

        def lines():
            return max(1, len([h for h in row.winfo_children() if getattr(h, "_fluid_holder", False)]))

        def look():
            wanted = answer(lines())
            if wanted and int(page.cget("width")) != wanted:
                moves.append(wanted)
                page.configure(width=wanted)
            self.job = self.root.after(5, look)
        self.lines = lines
        look()
        self.addCleanup(lambda: self.root.after_cancel(self.job))
        return row, moves, page

    def spin(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(.002)

    def comes_to_rest(self, answer):
        _row, moves, _page = self.row(answer)
        self.spin(3.5)                                                  # it looks once more after its first rest
        before = len(moves)
        self.spin(1.5)
        self.assertGreater(before, 1, "the page never answered: this proves nothing")
        self.assertEqual(len(moves), before, "the row still moves")
        self.assertGreater(self.lines(), 1, "it rests in more than one line, where every button can be reached")

    def test_between_one_line_and_two(self):
        self.comes_to_rest(lambda lines: 300 if lines == 1 else 900)

    def test_between_two_lines_and_three(self):
        self.comes_to_rest(lambda lines: {1: 320, 2: 220, 3: 320}.get(lines))

    def test_a_window_pulled_back_and_forth_is_still_followed(self):
        _row, _moves, page = self.row(lambda _lines: None)
        for _ in range(3):
            for _ in range(4):
                page.configure(width=320)
                self.spin(.15)
                self.assertEqual(self.lines(), 2)
                page.configure(width=900)
                self.spin(.15)
                self.assertEqual(self.lines(), 1)
            self.spin(1.1)

    def test_a_row_held_back_by_mistake_finds_its_one_line_again(self):
        """A busy page can move a row many times before it is wide at last (Timeline on Linux)."""
        wide = [False]
        _row, _moves, page = self.row(lambda lines: 900 if wide[0] else 300 if lines == 1 else 900)
        self.spin(.8)
        wide[0] = True
        self.spin(2.5)
        self.assertEqual(self.lines(), 1)


if __name__ == "__main__":
    unittest.main()
