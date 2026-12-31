"""A clock that is always due again must not hold a test for ever."""
import time
import tkinter as tk
import unittest

from tk_pump import pump


class PumpTests(unittest.TestCase):
    def test_it_comes_back_although_something_is_always_due(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:  # pragma: no cover
            self.skipTest(f"No display: {exc}")
        self.addCleanup(root.destroy)
        ran = []

        def slow():
            ran.append(1)
            root.after(1, slow)
            time.sleep(.01)                       # longer than the wait: due again at once
        root.after(1, slow)
        time.sleep(.01)
        started = time.monotonic()
        pump(root, .2)
        self.assertLess(time.monotonic() - started, 2)
        self.assertGreater(len(ran), 3)


if __name__ == "__main__":
    unittest.main()
