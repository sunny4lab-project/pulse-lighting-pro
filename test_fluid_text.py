import os
import sys
import unittest
import tkinter as tk
from tkinter import ttk

import fluid_text


@unittest.skipUnless(os.environ.get("DISPLAY") or os.name == "nt" or sys.platform == "darwin", "needs a display")
class FluidTextTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.page = ttk.Frame(self.root)
        self.page.pack()

    def tearDown(self):
        self.root.destroy()

    def width(self):
        self.root.update_idletasks()
        return self.page.winfo_reqwidth()

    def test_long_hint_wraps_until_the_page_fits_and_unwraps_when_wide(self):
        hint = ttk.Label(self.page, text="Drag a cue to move it · drag a fade's edge to resize · " * 3)
        hint.pack(anchor="w")
        ttk.Button(self.page, text="Keep").pack(anchor="w")
        wide = self.width()
        self.assertTrue(fluid_text.fit_width(self.page, 420))
        self.assertLessEqual(self.width(), 420)
        self.assertIn("Drag a cue", hint.cget("text"))            # nothing is cut, only wrapped
        self.assertTrue(fluid_text.unwrap(self.page, 2000))
        self.assertEqual(self.width(), wide)

    def test_button_row_goes_onto_several_lines_and_comes_back(self):
        row = ttk.Frame(self.page)
        row.pack(fill="x")
        buttons = [ttk.Button(row, text=f"Action number {i}") for i in range(6)]
        for button in buttons:
            button.pack(side="left")
        wide = self.width()
        self.assertTrue(fluid_text.fit_width(self.page, wide // 2))
        self.assertLessEqual(self.width(), wide // 2 + 2)
        self.root.update_idletasks()
        self.assertTrue(all(b.winfo_manager() == "pack" for b in buttons))
        fluid_text.unwrap(self.page, wide + 100)
        self.assertEqual(self.width(), wide)
        self.assertEqual(row.pack_slaves(), buttons)              # original order restored

    def test_table_columns_narrow_and_restore(self):
        tree = ttk.Treeview(self.page, columns=("a", "b", "c"), show="headings")
        for column in ("a", "b", "c"):
            tree.column(column, width=200)
        tree.pack()
        self.assertTrue(fluid_text.fit_width(self.page, 450))
        self.assertLessEqual(self.width(), 452)
        fluid_text.unwrap(self.page, 1000)
        self.assertEqual([tree.column(c, "width") for c in ("a", "b", "c")], [200, 200, 200])

    def test_a_change_that_does_not_narrow_the_page_is_undone(self):
        ttk.Frame(self.page, width=600, height=10).pack()       # a fixed-width block sets the width
        note = ttk.Label(self.page, text="A short note that is long enough to wrap " * 2)
        note.pack()
        before = str(note.cget("wraplength"))
        fluid_text.fit_width(self.page, 300)
        self.assertEqual(str(note.cget("wraplength")), before)

    def test_short_captions_while_narrow(self):
        self.root.deiconify()
        holder = tk.Frame(self.root, width=60, height=40)
        holder.pack_propagate(False)
        holder.pack()
        bar = ttk.Frame(holder)
        bar.pack(fill="x")
        fit_button = ttk.Button(bar, text="Fit stage and frame every fixture")
        fit_button.pack(side="left")
        fit = fluid_text.short_texts(bar, {fit_button: "Fit"})
        self.root.update()
        fit()
        self.assertEqual(fit_button.cget("text"), "Fit")
        holder.configure(width=900)
        self.root.update()
        fit()
        self.assertEqual(fit_button.cget("text"), "Fit stage and frame every fixture")


if __name__ == "__main__":
    unittest.main()
