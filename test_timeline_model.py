import unittest

from timeline_model import from_starts, insert, length, move, remove, reorder, snap, spans, starts

STACK = [(1, 0, 0.0), (1, 1, 15.0), (1, 2, 20.0), (1, 3, 20.0)]      # starts 0, 15, 35, 55


def timing(key):
    return {(1, 3): (4.0, 2.0, 1.0, None)}.get(key, (2.0, 2.0, 0.0, None))


class TimelineModelTests(unittest.TestCase):
    def test_starts_and_back(self):
        self.assertEqual(starts(STACK), [0, 15, 35, 55])
        self.assertEqual(from_starts([(1, 0, 0), (1, 1, 15), (1, 2, 35), (1, 3, 55)]), STACK)
        with self.assertRaises(ValueError):
            from_starts([(1, 0, 0), (1, 1, 4000)])

    def test_drag_keeps_other_cues_in_place_and_snaps(self):
        moved, index = move(STACK, 1, 23.4, step=5)
        self.assertEqual(index, 1)
        self.assertEqual(starts(moved), [0, 25, 35, 55])                  # only cue 2 moved
        moved, index = move(STACK, 1, 41.2, step=1)                       # dragged past cue 3: reorders
        self.assertEqual([(b, s) for b, s, _ in moved], [(1, 0), (1, 2), (1, 1), (1, 3)])
        self.assertEqual((index, starts(moved)), (2, [0, 35, 41, 55]))
        moved, index = move(STACK, 3, -10)
        self.assertEqual((index, starts(moved)[0:2]), (1, [0, 0]))        # clamped at 0, after cue 1
        self.assertEqual(snap(12.26, .5), 12.5)
        self.assertEqual(snap(12.26, 0), 12.26)
        with self.assertRaises(IndexError):
            move(STACK, 9, 1)

    def test_reorder_insert_remove_keep_times(self):
        swapped, index = reorder(STACK, 1, 1)
        self.assertEqual(([(b, s) for b, s, _ in swapped], starts(swapped), index),
                         ([(1, 0), (1, 2), (1, 1), (1, 3)], [0, 15, 35, 55], 2))
        self.assertEqual(reorder(STACK, 0, -1), (STACK, 0))
        added, index = insert(STACK, (2, 0), 2, 5.0)
        self.assertEqual((starts(added), index), ([0, 15, 20, 35, 55], 2))
        self.assertEqual(starts(remove(STACK, 1)), [0, 35, 55])

    def test_length_and_spans_use_per_cue_timing(self):
        self.assertEqual(length(STACK, timing), 55 + 1 + 4)
        self.assertEqual(spans(STACK, timing)[-1], (55, 60))
        self.assertEqual(spans(STACK, timing)[0], (0, 15))
        self.assertEqual(length([], timing), 0.0)


if __name__ == "__main__":
    unittest.main()
