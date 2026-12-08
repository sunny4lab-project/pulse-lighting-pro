import unittest
from types import SimpleNamespace as F

from output_preflight import FAIL, PASS, WARN, preflight_checks, ready_to_arm
from patch_math import suggest_moves, universe_usage


def rig(*specs):
    return [F(name=n, universe=u, address=a, footprint=fp) for n, u, a, fp in specs]


class SuggestMovesTests(unittest.TestCase):
    def test_moves_only_the_overlapping_fixture(self):
        fixtures = rig(("L1", 1, 1, 26), ("L2", 1, 21, 26), ("B1", 1, 53, 20))
        moves = suggest_moves(fixtures, 1)
        self.assertEqual(moves, [("L2", 21, 27)])
        moved = [F(name=f.name, universe=1, address=dict((m[0], m[2]) for m in moves).get(f.name, f.address),
                   footprint=f.footprint) for f in fixtures]
        self.assertEqual(universe_usage(moved, 1)[2], set())

    def test_fits_in_gap_after_the_blocker(self):
        moves = suggest_moves(rig(("A", 1, 1, 10), ("B", 1, 5, 10), ("C", 1, 40, 10)), 1)
        self.assertEqual(moves, [("B", 5, 11)])

    def test_no_conflicts_no_moves(self):
        self.assertEqual(suggest_moves(rig(("A", 1, 1, 10), ("B", 1, 11, 10)), 1), [])

    def test_full_universe_has_no_fix(self):
        self.assertIsNone(suggest_moves(rig(("A", 1, 1, 512), ("B", 1, 1, 1)), 1))


class PreflightTests(unittest.TestCase):
    routes = {"1": {"protocol": "Art-Net", "host": "10.0.0.5"}}

    def test_all_pass(self):
        checks = preflight_checks(rig(("A", 1, 1, 8)), self.routes, cue="03 Chorus")
        self.assertTrue(ready_to_arm(checks))
        self.assertTrue(all(state == PASS for *_rest, state in checks))

    def test_conflict_missing_route_and_fault_fail(self):
        checks = dict((t, s) for t, _d, s in preflight_checks(
            rig(("A", 1, 1, 8), ("B", 1, 4, 8), ("C", 2, 1, 8)), self.routes, fault="Node lost", allowed=False))
        self.assertEqual(checks["DMX patch"], FAIL)
        self.assertEqual(checks["Output routes"], FAIL)
        self.assertEqual(checks["Output connection"], FAIL)
        self.assertEqual(checks["Operator permission"], FAIL)
        self.assertEqual(checks["Cue to hold at arm"], WARN)

    def test_no_routes_blocks_arming(self):
        self.assertFalse(ready_to_arm(preflight_checks(rig(("A", 1, 1, 8)), {}, cue="1")))


if __name__ == "__main__":
    unittest.main()
