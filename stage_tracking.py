"""Where people stand on the stage, from what a camera saw (Phase 8E, first part). Geometry and rules only.

It opens no camera, contains no recognition of people, and knows neither lights nor output: whatever finds people later gives this module points in
a picture and gets back places in metres, and words for a person at the console. No name, face or picture is kept, only a number for as long as
somebody is in view.

  Calibration   four or more marks on the FLOOR whose place on the stage was measured. A flat floor seen by a camera that stands still is one
                projective map; a moved or zoomed camera needs new marks. Several cameras: one Calibration each, all of them give metres.
  People        gives each person one track, smooths it, says when somebody is lost, and says so when it cannot tell two people apart.
  places        "somebody is at the pulpit", after standing there a moment. A suggestion, nothing else.
"""
import math
from dataclasses import dataclass

WORST = .5                       # metres that the marks may be off before the calibration is refused
OUTSIDE = 1.0                    # metres beside the stage that still count
FASTEST = 6.0                    # metres a second: nobody on a stage is faster, so a longer jump is somebody else
SEEN = 3                         # sightings before a new track is believed
LOST = .7                        # seconds without a sighting: lost, the place is only the last known one
FORGET = 5.0                     # seconds: after that it is a new person
SMOOTH = .25                     # seconds
CLOSE = .9                       # metres
NEAR, AWAY, STAYS = 1.2, 1.8, 1.5     # metres into a place, metres out of it, seconds before it is said


class Calibration:
    """``marks``: [((across, down) in the picture 0-1, (x, y) in metres)]; ``size``: (width, depth) of the stage."""

    def __init__(self, marks, size):
        import numpy as np
        if len(marks) < 4:
            raise ValueError("Show at least four marks on the floor")
        seen, there = (np.array([m[i] for m in marks], dtype=float) for i in (0, 1))
        if seen.shape != there.shape or seen.shape[1] != 2 or not (np.isfinite(seen).all() and np.isfinite(there).all()):
            raise ValueError("A mark needs its point in the picture and its place on the stage")
        self.size = float(size[0]), float(size[1])
        move, back = (self._centred(points) for points in (seen, there))
        rows = []
        for (u, v), (x, y) in zip(self._apply(move, seen), self._apply(back, there)):
            rows += [[u, v, 1, 0, 0, 0, -x * u, -x * v, -x], [0, 0, 0, u, v, 1, -y * u, -y * v, -y]]
        _u, strength, found = np.linalg.svd(np.array(rows))
        if strength[7] < 1e-3 * strength[0]:
            raise ValueError("The marks are too close to one line. Take marks at the corners of the stage")
        self.map = np.linalg.inv(back) @ found[-1].reshape(3, 3) @ move
        depth = np.c_[seen, np.ones(len(seen))] @ self.map[2]
        if not (abs(depth) > 1e-9).all() or not ((depth > 0).all() or (depth < 0).all()):
            raise ValueError("These marks do not fit together. Was one of them mixed up?")
        self.sign = 1.0 if depth[0] > 0 else -1.0
        self.nearest = float(abs(depth).min())
        self.error = float(np.hypot(*(self._apply(self.map, seen) - there).T).max())
        if self.error > WORST:
            raise ValueError(f"The marks are up to {self.error:.1f} m off. Check their places, or show them again")
        # Four marks always fit exactly: the error says nothing then.
        self.words = "Four marks: it cannot be checked. A fifth shows how good it is" if len(marks) == 4 else f"The marks fit within {self.error:.2f} m"

    @staticmethod
    def _centred(points):
        import numpy as np
        middle = points.mean(axis=0)
        reach = np.hypot(*(points - middle).T).mean()
        if reach < 1e-9:
            raise ValueError("All marks are in the same place")
        scale = math.sqrt(2) / reach
        return np.array([[scale, 0, -scale * middle[0]], [0, scale, -scale * middle[1]], [0, 0, 1]])

    @staticmethod
    def _apply(matrix, points):
        import numpy as np
        moved = np.c_[points, np.ones(len(points))] @ matrix.T
        return moved[:, :2] / moved[:, 2:]

    def place(self, across, down):
        """Metres (from the left, from the audience) of a point on the floor: the FEET of a person. None: not on this stage."""
        x, y, depth = self.map @ (across, down, 1.0)
        if not math.isfinite(depth) or depth * self.sign < self.nearest * .05:      # at or above the horizon of the floor
            return None
        x, y = x / depth, y / depth
        if not (-OUTSIDE <= x <= self.size[0] + OUTSIDE and -OUTSIDE <= y <= self.size[1] + OUTSIDE):
            return None
        return min(max(x, 0.0), self.size[0]), min(max(y, 0.0), self.size[1])


@dataclass
class Track:
    number: int
    at: tuple
    since: float
    seen: float
    count: int = 1
    unsure: bool = False          # two people were too close together to say who is who
    place: str = ""
    entered: float = None
    told: bool = False


class People:
    def __init__(self):
        self.tracks, self.next, self.latest = [], 1, None

    def update(self, points, now):
        """``points``: [(x, y)] in metres of one moment, of all cameras together. Moments that come late or twice are left out."""
        if not math.isfinite(now) or self.latest is not None and now <= self.latest:
            return self.people(now)
        self.latest = now
        points = self._once([p for p in points if all(math.isfinite(v) for v in p)])
        pairs = sorted((math.dist(t.at, p), n, i) for n, t in enumerate(self.tracks) for i, p in enumerate(points)
                       if math.dist(t.at, p) <= .5 + FASTEST * min(now - t.seen, 1.0))
        tracks, used = {}, set()
        for distance, n, i in pairs:
            if n in tracks or i in used:
                continue
            tracks[n] = i
            used.add(i)
        for n, i in tracks.items():
            track, wait = self.tracks[n], now - self.tracks[n].seen
            share = 1 - math.exp(-wait / SMOOTH)
            track.at = tuple(a + share * (b - a) for a, b in zip(track.at, points[i])) if wait < LOST else tuple(points[i])
            track.seen, track.count = now, track.count + 1
        # Two who came this close may have changed places: from here on their numbers are a guess, and stay one.
        for n, a in enumerate(self.tracks):
            for b in self.tracks[n + 1:]:
                if a.seen == b.seen == now and math.dist(a.at, b.at) < CLOSE:
                    a.unsure = b.unsure = True
        for i, point in enumerate(points):
            if i not in used:
                self.tracks.append(Track(self.next, tuple(point), now, now))
                self.next += 1
        return self.people(now)

    @staticmethod
    def _once(points):
        """One person seen by two cameras is one person: points within 0.6 m become one."""
        found = []
        for p in points:
            near = next((k for k, (q, _n) in enumerate(found) if math.dist(p, q) < .6), None)
            if near is None:
                found.append((tuple(p), 1))
            else:
                (x, y), n = found[near]
                found[near] = ((x * n + p[0]) / (n + 1), (y * n + p[1]) / (n + 1)), n + 1
        return [p for p, _n in found]

    def people(self, now):
        """[(track, "seen" or "lost")] that are believed. Also right when the camera says nothing any more."""
        self.tracks = [t for t in self.tracks if now - t.seen <= (FORGET if t.count >= SEEN else LOST)]
        return [(t, "lost" if now - t.seen > LOST else "seen") for t in self.tracks if t.count >= SEEN]

    def places(self, targets, now):
        """New words for the person at the console: [(number, place)]. ``targets``: {name: (x, y) in metres}, only those a person set in the show.
        It says that somebody stands there, not who: for that it does not matter whether two numbers were mixed up. Nothing is said of somebody lost."""
        said = []
        for track, state in self.people(now):
            if state == "lost":
                track.entered = None
                continue
            if track.place and (track.place not in targets or math.dist(track.at, targets[track.place]) > AWAY):
                track.place, track.entered, track.told = "", None, False
            if not track.place:
                near = min(((math.dist(track.at, at), name) for name, at in targets.items()), default=(math.inf, ""))
                if near[0] <= NEAR:
                    track.place, track.entered = near[1], now
            if track.place and track.entered is None:
                track.entered = now
            if track.place and not track.told and now - track.entered >= STAYS:
                track.told = True
                said.append((track.number, track.place))
        return said
