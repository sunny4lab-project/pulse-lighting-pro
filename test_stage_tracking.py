"""Phase 8E, geometry and rules. Made-up cameras and people: no camera, no picture, no light."""
import math
import random
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError:
    np = None

import stage_tracking as tracking

SIZE = 10.0, 6.0


def camera(eye=(5.0, -9.0, 3.5), look=(5.0, 3.0, 0.0), zoom=1.1, wide=16 / 9):
    """A pinhole at ``eye``: (x, y) on the floor -> (across, down) in the picture."""
    eye, look = np.array(eye, float), np.array(look, float)
    ahead = (look - eye) / np.linalg.norm(look - eye)
    right = np.cross(ahead, (0, 0, 1))
    right /= np.linalg.norm(right)
    up = np.cross(right, ahead)

    def see(x, y, height=0.0):
        d = np.array((x, y, height)) - eye
        return .5 + zoom * (d @ right) / (d @ ahead) / 2, .5 - zoom * wide * (d @ up) / (d @ ahead) / 2
    return see


CORNERS = [(0, 0), (10, 0), (10, 6), (0, 6), (5, 3)]


@unittest.skipIf(np is None, "numpy is not installed")
class CalibrationTests(unittest.TestCase):
    def test_places_are_right_everywhere_on_the_floor(self):
        for eye in ((5, -9, 3.5), (-4, -7, 5), (13, -2, 2.5)):
            see = camera(eye)
            found = tracking.Calibration([(see(*c), c) for c in CORNERS], SIZE)
            self.assertLess(found.error, 1e-6)
            for x in (0.5, 3, 7.7):
                for y in (.2, 2.5, 5.9):
                    self.assertLess(math.dist(found.place(*see(x, y)), (x, y)), 1e-6)

    def test_marks_shown_a_little_beside_give_places_a_little_beside(self):
        rng, see, off = random.Random(4), camera(), []
        for _ in range(200):
            marks = [(tuple(v + rng.gauss(0, .003) for v in see(*c)), c) for c in CORNERS]      # 6 points of a picture 1,920 wide
            found = tracking.Calibration(marks, SIZE)
            x, y = rng.uniform(1, 9), rng.uniform(1, 5)
            off.append(math.dist(found.place(*see(x, y)), (x, y)))
        off.sort()
        self.assertLess(off[100], .15)
        self.assertLess(off[190], .5)

    def test_marks_that_cannot_be_right_are_refused(self):
        see = camera()
        good = [(see(*c), c) for c in CORNERS]
        for wrong in (good[:3], [(see(x, 1), (x, 1)) for x in range(5)], [((.5, .5), c) for c in CORNERS], [((float("nan"), 0), (0, 0)), *good[1:]],
                      [(good[0][0], (6, 1)), *good[1:]], [(good[1][0], good[0][1]), (good[0][0], good[1][1]), *good[2:]]):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                tracking.Calibration(wrong, SIZE)
        self.assertIn("cannot be checked", tracking.Calibration(good[:4], SIZE).words)

    def test_the_sky_and_the_first_row_are_not_on_the_stage(self):
        see = camera()
        found = tracking.Calibration([(see(*c), c) for c in CORNERS], SIZE)
        self.assertIsNone(found.place(.5, .0))
        self.assertIsNone(found.place(*see(5, -3)))
        self.assertIsNone(found.place(.5, -5))
        self.assertEqual(found.place(*see(-.4, 3))[0], 0.0)


class PeopleTests(unittest.TestCase):
    def walk(self, people, path, start=0.0, every=.1):
        now = start
        for points in path:
            now += every
            state = people.update(points, now)
        return now, state

    def test_one_person_keeps_one_number_and_a_flicker_is_nobody(self):
        people = tracking.People()
        now, state = self.walk(people, [[(1 + n * .1, 2)] + ([(8, 5)] if n == 20 else []) for n in range(60)])
        self.assertEqual([(t.number, s) for t, s in state], [(1, "seen")])
        self.assertLess(math.dist(state[0][0].at, (6.9, 2)), .5)

    def test_lost_found_again_and_forgotten(self):
        people = tracking.People()
        now, _ = self.walk(people, [[(3, 2)]] * 10)
        self.assertEqual([s for _t, s in people.people(now + 1)], ["lost"])          # the camera itself fell silent
        now, state = self.walk(people, [[]] * 20, now)
        self.assertEqual([s for _t, s in state], ["lost"])
        now, state = self.walk(people, [[(4, 2)]], now)
        self.assertEqual([(t.number, s, t.at) for t, s in state], [(1, "seen", (4, 2))])
        self.assertEqual(people.people(now + 6), [])
        _now, state = self.walk(people, [[(4, 2)]] * 4, now + 6)
        self.assertEqual([t.number for t, _s in state], [2])

    def test_somebody_far_away_is_somebody_else(self):
        people = tracking.People()
        now, _ = self.walk(people, [[(1, 1)]] * 5)
        _now, state = self.walk(people, [[(9, 5)]] * 5, now)
        self.assertEqual({t.number for t, _s in state}, {1, 2})

    def test_two_who_meet_are_followed_but_no_longer_told_apart(self):
        people = tracking.People()
        self.walk(people, [[(2 + n * .1, 3), (8 - n * .1, 3.7)] for n in range(60)])
        self.assertTrue(any(t.unsure for t in people.tracks))
        apart = tracking.People()
        self.walk(apart, [[(2, 1 + n * .05), (8, 1 + n * .05)] for n in range(60)])
        self.assertFalse(any(t.unsure for t in apart.tracks))

    def test_two_cameras_see_one_person(self):
        people = tracking.People()
        _now, state = self.walk(people, [[(3, 2), (3.3, 2.1)]] * 6)
        self.assertEqual(len(state), 1)

    def test_late_and_broken_moments_are_left_out(self):
        people = tracking.People()
        now, _ = self.walk(people, [[(3, 2)]] * 5)
        for moment in (now - .2, now, float("nan")):
            people.update([(9, 5)], moment)
        people.update([(float("nan"), 1), (3, 2)], now + .1)
        self.assertEqual(len(people.tracks), 1)

    def test_a_place_is_said_once_after_standing_there(self):
        people, said, now = tracking.People(), [], 0.0
        targets = {"Pulpit": (5, 1), "Choir": (2, 5)}
        for n in range(200):                                 # walks past the pulpit, comes back and stays, then goes to the choir
            now += .1
            x = 1 + n * .2 if n < 40 else 9 - (n - 40) * .2 if n < 60 else 5 + .3 * math.sin(n) if n < 120 else max(2, 5 - (n - 120) * .1)
            y = 1 if n < 120 else min(5, 1 + (n - 120) * .1)
            people.update([(x, y)], now)
            said += [(n, *more) for more in people.places(targets, now)]
        self.assertEqual([place for _n, _who, place in said], ["Pulpit", "Choir"])
        self.assertGreater(said[0][0], 60)

    def test_nothing_is_said_of_somebody_lost(self):
        people = tracking.People()
        now, _ = self.walk(people, [[(5, 1)]] * 5)
        people.places({"Pulpit": (5, 1)}, now)
        self.assertEqual(people.places({"Pulpit": (5, 1)}, now + 2), [])

    def test_it_knows_no_lights(self):
        source = Path(tracking.__file__).read_text(encoding="utf-8")
        imports = {line.split()[1] for line in source.splitlines() if line.strip().startswith(("import ", "from "))}
        self.assertEqual(imports, {"math", "dataclasses", "numpy"})


if __name__ == "__main__":
    unittest.main()
