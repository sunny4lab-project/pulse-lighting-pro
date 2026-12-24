"""Straightening a photo taken with a wide lens (Phase 6). Pure arithmetic: no Tk, no network; the picture part needs numpy.

Wide phone lenses bend straight edges outwards. One number, the *bend*, describes it well enough here: a point at distance r
from the middle of the photo (1 = the corner) belongs at r * (1 + bend * r * r) / (1 + bend). Corners stay where they are, so
nothing at the edge is lost. The operator marks points along an edge that is straight in reality, such as a truss or the
front of the stage, and ``measure_bend`` finds the bend that makes them straight again.
"""
import math

LIMITS = (-.25, .6)


def _polar(point, size):
    half = math.hypot(*size) / 2
    x, y = (point[0] - size[0] / 2) / half, (point[1] - size[1] / 2) / half
    return x, y, math.hypot(x, y), half


def straight(point, size, bend):
    """Where a pixel of the original photo lies in the straightened one."""
    x, y, r, half = _polar(point, size)
    k = (1 + bend * r * r) / (1 + bend)
    return size[0] / 2 + x * k * half, size[1] / 2 + y * k * half


def original(point, size, bend):
    """The reverse of ``straight``."""
    x, y, want, half = _polar(point, size)
    r = want
    for _ in range(40):                                     # Newton; the curve rises everywhere within LIMITS
        slope = (1 + 3 * bend * r * r) / (1 + bend)
        r -= (r * (1 + bend * r * r) / (1 + bend) - want) / max(slope, .1)
    k = r / want if want > 1e-9 else 1 + bend
    return size[0] / 2 + x * k * half, size[1] / 2 + y * k * half


def crookedness(points):
    """Largest distance (pixels) of a point from the straight line that fits all of them best."""
    n = len(points)
    mx, my = sum(p[0] for p in points) / n, sum(p[1] for p in points) / n
    xx, yy, xy = (sum(f(p) for p in points) for f in (lambda p: (p[0] - mx) ** 2, lambda p: (p[1] - my) ** 2,
                                                       lambda p: (p[0] - mx) * (p[1] - my)))
    angle = .5 * math.atan2(2 * xy, xx - yy)
    return max(abs((p[1] - my) * math.cos(angle) - (p[0] - mx) * math.sin(angle)) for p in points)


def measure_bend(points, size):
    """(bend, crookedness before, after). ``points``: three or more pixels of the original photo along one straight edge."""
    if len(points) < 3:
        raise ValueError("Mark at least three points along one straight edge.")
    if max(math.dist(a, b) for a in points for b in points) < .3 * max(size):
        raise ValueError("Mark a longer edge: at least a third of the photo.")
    before = crookedness(points)
    error = lambda bend: crookedness([straight(p, size, bend) for p in points])
    low, high = LIMITS
    steps = [low + (high - low) * i / 85 for i in range(86)]
    best = min(steps, key=error)
    for width in (.01, .001, .0001):
        best = min((best + width * i for i in range(-10, 11) if low <= best + width * i <= high), key=error)
    after = error(best)
    if before - after < .5:                                 # already straight, or through the middle, where nothing bends
        return 0.0, before, before
    return round(best, 4), before, after


def straighten(picture, bend):
    """The straightened photo as a Pillow picture of the same size."""
    if not bend:
        return picture
    import numpy as np
    from PIL import Image
    data = np.asarray(picture.convert("RGB"))
    height, width = data.shape[:2]
    half = math.hypot(width, height) / 2
    x = (np.arange(width) + .5 - width / 2) / half
    y = (np.arange(height) + .5 - height / 2) / half
    want = np.sqrt(x[None, :] ** 2 + y[:, None] ** 2)
    known = np.linspace(0, 1.6, 4000)
    r = np.interp(want, known * (1 + bend * known ** 2) / (1 + bend), known)
    k = np.where(want > 1e-6, r / np.maximum(want, 1e-6), 1 + bend)
    return Image.fromarray(sample(data, x[None, :] * k * half + width / 2 - .5, y[:, None] * k * half + height / 2 - .5))


def sample(data, u, v):
    """Pixels of ``data`` at fractional places, smoothly; black outside."""
    import numpy as np
    height, width = data.shape[:2]
    inside = (u > -1) & (v > -1) & (u < width) & (v < height)
    u, v = np.clip(u, 0, width - 1), np.clip(v, 0, height - 1)
    x, y = np.minimum(u.astype("i4"), width - 2), np.minimum(v.astype("i4"), height - 2)
    fx, fy = (u - x)[..., None].astype("f4"), (v - y)[..., None].astype("f4")
    top = data[y, x] * (1 - fx) + data[y, x + 1] * fx
    low = data[y + 1, x] * (1 - fx) + data[y + 1, x + 1] * fx
    out = (top * (1 - fy) + low * fy) * inside[..., None]
    return (out + .5).astype("u1") if data.dtype == np.uint8 else out.astype("f4")
