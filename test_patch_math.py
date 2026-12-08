import unittest
from types import SimpleNamespace as F

from patch_math import universe_usage


class UniverseUsageTests(unittest.TestCase):
    def test_counts_slots_and_orders_by_address(self):
        fixtures = [F(name="B", universe=1, address=17, footprint=16), F(name="A", universe=1, address=1, footprint=16),
                    F(name="Other", universe=2, address=1, footprint=8)]
        members, slots, conflicts = universe_usage(fixtures, 1)
        self.assertEqual([f.name for f in members], ["A", "B"])
        self.assertEqual(len(slots), 32)
        self.assertEqual(conflicts, set())

    def test_overlap_marks_both_fixtures(self):
        fixtures = [F(name="A", universe=3, address=1, footprint=16), F(name="B", universe=3, address=10, footprint=4),
                    F(name="C", universe=3, address=40, footprint=4)]
        _members, slots, conflicts = universe_usage(fixtures, 3)
        self.assertEqual(conflicts, {"A", "B"})
        self.assertEqual(slots[10], ["A", "B"])

    def test_empty_universe(self):
        self.assertEqual(universe_usage([], 5), ([], {}, set()))


if __name__ == "__main__":
    unittest.main()
