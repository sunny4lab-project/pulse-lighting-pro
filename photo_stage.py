"""Measuring a stage from one photograph (Phase 6, Pulse AI Stage Studio). Pure geometry: no Tk, no network, no output.

The operator marks the four corners of the stage floor in the photo and at least two points whose height is known (the two
ends of a truss, for example). That fixes the camera. From then on:

  project(x, y, z)          where a point of the stage appears in the photo (to draw fixtures and beams over it);
  locate(u, v, height)      where something at a known height stands on the stage plan (to place a fixture seen on a truss).

One photo cannot give a height by itself, so ``height`` always comes from the operator or from a truss of the show. Stage
coordinates are those of the show: metres, x across the width, y from the audience edge to upstage, z up from the floor.
Nothing is written to a show here: ``suggest_placements`` returns proposals (stage_proposals.py) the operator accepts.
"""
import math


class PhotoError(ValueError):
    """The marked points cannot describe a stage; the text tells the operator what to do."""


def _solve(rows, right):
    """Least squares by the normal equations and Gaussian elimination with pivoting."""
    n = len(rows[0])
    a = [[sum(r[i] * r[j] for r in rows) for j in range(n)] + [sum(r[i] * b for r, b in zip(rows, right))] for i in range(n)]
    for i in range(n):
        pivot = max(range(i, n), key=lambda k: abs(a[k][i]))
        if abs(a[pivot][i]) < 1e-12:
            raise PhotoError("Those points are in one line or on top of each other. Mark them further apart.")
        a[i], a[pivot] = a[pivot], a[i]
        for k in range(n):
            if k != i:
                factor = a[k][i] / a[i][i]
                a[k] = [x - factor * y for x, y in zip(a[k], a[i])]
    return [a[i][n] / a[i][i] for i in range(n)]


def _turns(points):
    """Signs of the turns round a four-sided outline: all equal for a proper (convex, uncrossed) one."""
    signs = set()
    for i in range(4):
        (ax, ay), (bx, by), (cx, cy) = (points[(i + k) % 4] for k in range(3))
        cross = (bx - ax) * (cy - by) - (by - ay) * (cx - bx)
        signs.add(0 if abs(cross) < 1e-9 else math.copysign(1, cross))
    return signs


class PhotoStage:
    def __init__(self, size, floor, dims, heights):
        """``size`` photo pixels (w, h); ``floor`` the four corners in the photo: front left, front right, back right, back
        left as seen on the stage plan; ``dims`` the show's stage (width, depth, height) in metres; ``heights`` two or more
        ((u, v), (x, y, z)) pairs with z above the floor."""
        if len(floor) != 4 or len(_turns(floor)) != 1 or 0 in _turns(floor):
            raise PhotoError("Mark the four floor corners in order: front left, front right, back right, back left.")
        if len(heights) < 2 or any(point[2] <= 0 for _pixel, point in heights):
            raise PhotoError("Mark at least two points above the floor whose height you know, such as both ends of a truss.")
        self.size, self.dims, self.scale = tuple(size), tuple(dims), float(max(size))
        width, depth, _height = dims
        plan = ((0, 0), (width, 0), (width, depth), (0, depth))
        rows, right = [], []
        for (u, v), (x, y) in zip(floor, plan):
            u, v = u / self.scale, v / self.scale
            rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
            right += [u, v]
        h = [*_solve(rows, right), 1.0]
        self._x, self._y, self._one = (h[0], h[3], h[6]), (h[1], h[4], h[7]), (h[2], h[5], h[8])
        rows, right = [], []
        for (u, v), (x, y, z) in heights:                 # the camera's third column: what one metre up does
            u, v = u / self.scale, v / self.scale
            base = [self._x[i] * x + self._y[i] * y + self._one[i] for i in range(3)]
            rows += [[z, 0, -u * z], [0, z, -v * z]]
            right += [u * base[2] - base[0], v * base[2] - base[1]]
        self._z = tuple(_solve(rows, right))
        self.error = max(math.dist(self.project(*point), pixel) for pixel, point in
                         [*((c, (*p, 0)) for c, p in zip(floor, plan)), *heights])
        if self.error > .03 * self.scale:
            raise PhotoError(f"The marks do not fit one stage: a point is {self.error:.0f} pixels away. "
                             "Check the stage size and the heights.")

    def project(self, x, y, z):
        u, v, w = (self._x[i] * x + self._y[i] * y + self._z[i] * z + self._one[i] for i in range(3))
        if abs(w) < 1e-9:
            raise PhotoError("That point is behind the camera")
        return u / w * self.scale, v / w * self.scale

    def locate(self, u, v, height):
        """(x, y) in metres of something seen at pixel (u, v) and known to hang ``height`` metres up."""
        u, v = u / self.scale, v / self.scale
        c = [self._z[i] * height + self._one[i] for i in range(3)]
        return tuple(_solve([[self._x[0] - u * self._x[2], self._y[0] - u * self._y[2]],
                             [self._x[1] - v * self._x[2], self._y[1] - v * self._y[2]]],
                            [u * c[2] - c[0], v * c[2] - c[1]]))

    def on_wall(self, u, v, axis, value):
        """(x, y, z) in metres of something seen at (u, v) on an upright plane: axis 1 the back wall (y), axis 0 a side (x)."""
        u, v = u / self.scale, v / self.scale
        c = [(self._x, self._y)[axis][i] * value + self._one[i] for i in range(3)]
        other = (self._y, self._x)[axis]
        along, z = _solve([[other[0] - u * other[2], self._z[0] - u * self._z[2]],
                           [other[1] - v * other[2], self._z[1] - v * self._z[2]]], [u * c[2] - c[0], v * c[2] - c[1]])
        return (along, value, z) if axis == 1 else (value, along, z)

    def matrix(self):
        """The camera as a 3 x 4 matrix, metres to photo pixels (for stage_render.View)."""
        s = self.scale
        return [[k * axis[i] for axis in (self._x, self._y, self._z, self._one)] for i, k in enumerate((s, s, 1.0))]

    def uncertainty(self, u, v, height, pixels=4):
        """How far (metres) the place moves when the mark is ``pixels`` off: shown beside every suggestion."""
        x, y = self.locate(u, v, height)
        return max(math.dist((x, y), self.locate(u + du, v + dv, height)) for du, dv in
                   ((pixels, 0), (-pixels, 0), (0, pixels), (0, -pixels)))


def triangulate(sightings):
    """((x, y, z), error in metres) of one light seen in two or more measured photos: [(PhotoStage, u, v), ...].

    Two photos from different places do what one cannot: they give the height. The error is how far the photos disagree."""
    if len(sightings) < 2:
        raise PhotoError("Mark the same light in two photos taken from different places.")
    rows, right = [], []
    for photo, u, v in sightings:
        p, u, v = photo.matrix(), u, v
        for row, value in ((p[0], u), (p[1], v)):
            line = [row[i] - value * p[2][i] for i in range(4)]
            size = math.sqrt(sum(c * c for c in line[:3])) or 1.0
            rows.append([c / size for c in line[:3]])
            right.append(-line[3] / size)
    point = tuple(_solve(rows, right))
    error = max(abs(sum(a * b for a, b in zip(row, point)) - r) for row, r in zip(rows, right))
    if error > .5:
        raise PhotoError(f"The photos disagree by {error:.1f} m. Check that both marks are on the same light.")
    return point, error


def suggest_placements(photo, sightings, names):
    """Match ``sightings`` [(u, v, height)] to fixture ``names`` from stage left to right, as proposals.

    A photograph does not show which address a fixture has. The order is only a guess, and says so."""
    from stage_proposals import Placement
    width, depth, _height = photo.dims
    found = []
    for u, v, height in sightings:
        x, y = photo.locate(u, v, height)
        found.append((x, y, height, photo.uncertainty(u, v, height)))
    found.sort()
    result = []
    for name, (x, y, height, spread) in zip(names, found):
        inside = 0 <= x <= width and 0 <= y <= depth
        note = "Matched by order from left to right: identify the fixture before you accept"
        if not inside:
            note = f"Outside the stage plan ({x:.1f} m, {y:.1f} m): check the height. " + note
        result.append(Placement(name, (min(1, max(0, x / width)), min(1, max(0, y / depth))), height, spread, inside, note))
    return result
