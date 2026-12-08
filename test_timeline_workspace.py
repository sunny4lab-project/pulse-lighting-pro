import unittest

from timeline_math import block_spans, format_clock, tick_step

try:
    import tkinter  # noqa: F401  show_control needs the theme module, which imports tkinter
    from show_control import cue_rows
except ImportError:
    cue_rows = None


class FakeApp:
    def __init__(self, cues, stack=(), active=None, index=0):
        self.cues = {key: {} for key in cues}
        self.cue_stack = list(stack)
        self.cue_names = {(1, 0): "Prayer"}
        self.active_cue = active
        self.index = index

    def cue_order(self):
        return [(b, s) for b, s, _ in self.cue_stack] if self.cue_stack else sorted(self.cues)

    def timeline_status(self):
        starts, total = [], 0.0
        for *_, wait in self.cue_stack:
            total += wait
            starts.append(total)
        return {"index": self.index, "starts": starts}

    def next_cue_key(self):
        order = self.cue_order()
        if self.cue_stack:
            return order[self.index] if self.index < len(order) else None
        index = order.index(self.active_cue) + 1 if self.active_cue in order else 0
        return order[index % len(order)] if order else None


class TimelineMathTest(unittest.TestCase):
    def test_blocks_run_until_the_next_cue_and_the_last_for_its_fade(self):
        self.assertEqual(block_spans([0, 2, 14], fade=8), [(0, 2), (2, 14), (14, 22)])
        self.assertEqual(block_spans([5], fade=0), [(5, 10)])
        self.assertEqual(block_spans([3, 3], fade=0)[0], (3, 3.2), "zero-length blocks stay clickable")

    def test_tick_spacing_keeps_labels_apart(self):
        self.assertEqual(tick_step(100), 1)
        self.assertEqual(tick_step(10), 10)
        self.assertEqual(tick_step(.01), 600)

    def test_clock_format(self):
        self.assertEqual(format_clock(43), "00:43.0")
        self.assertEqual(format_clock(125.25), "02:05.2")
        self.assertEqual(format_clock(-3), "00:00.0")


@unittest.skipIf(cue_rows is None, "tkinter is not available")
class ShowControlRowsTest(unittest.TestCase):
    def test_timeline_sequence_states_follow_the_playhead(self):
        app = FakeApp([(1, 0), (1, 1), (1, 2)], stack=[(1, 0, 0), (1, 1, 2), (1, 2, 12)],
                      active=(1, 1), index=2)
        rows = cue_rows(app)
        self.assertEqual([row[4] for row in rows], ["Complete", "On stage", "Next"])
        self.assertEqual(rows[0][2], "Prayer")
        self.assertEqual(rows[2][3], "00:14.0")
        self.assertEqual(rows[1][5], "Timeline · wait 2 s")

    def test_stored_cues_without_a_sequence_are_manual_go(self):
        app = FakeApp([(1, 0), (1, 1), (2, 0)], active=(1, 1))
        rows = cue_rows(app)
        self.assertEqual([row[4] for row in rows], ["Complete", "On stage", "Next"])
        self.assertTrue(all(row[5] == "Manual GO" for row in rows))

    def test_nothing_played_yet(self):
        rows = cue_rows(FakeApp([(1, 0), (1, 1)]))
        self.assertEqual([row[4] for row in rows], ["Next", "Queued"])


if __name__ == "__main__":
    unittest.main()
