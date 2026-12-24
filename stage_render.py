"""Drawing stage light by calculation (Phase 6, step 6E). No Tk, no show, no output: it runs in the studio's own process.

One method for the photo and for the 3D stage. Every pixel is followed from the camera to the floor, back wall or side walls;
each light adds what it throws there: colour x beam profile x angle of the surface / distance squared. Light is added in
linear values, so two beams that cross mix as real light does. The photo's own pixels act as the colour of the surfaces.
Haze is the light a view ray meets inside each beam. Everything here is arithmetic; there is no AI in it.

It shows what the numbers given to it mean. It does not know the real brightness of a lamp, dark clothing or shiny floors.
"""
import math

try:
    import numpy as np
except ImportError:                          # the console works without it; the studio then keeps its simple outlines
    np = None

QUALITY = {"Fast": 4, "Balanced": 2, "Best": 1}          # one calculated pixel for every N x N screen pixels
SHARPEST, WIDEST = 1.0, 60.0                             # full beam angle, degrees
NOMINAL = 18.0                                           # used, and said, when a fixture's angle is not known
REFERENCE = 5.0                                          # metres at which a full white beam of NOMINAL degrees looks full


def available():
    return np is not None


def camera_matrix(project):
    """The 3 x 4 matrix of any pinhole camera given only as project(x, y, z) -> (u, v). None when it is not one."""
    points = [(x, y, z) for x in (0.0, 5.0, 11.0) for y in (0.0, 3.0, 8.0) for z in (0.0, 1.5, 4.0)]
    rows, scale = [], 1000.0
    for x, y, z in points:
        seen = project(x, y, z)
        if seen is None:
            continue
        u, v = seen[0] / scale, seen[1] / scale
        rows += [[x, y, z, 1, 0, 0, 0, 0, -u * x, -u * y, -u * z, -u], [0, 0, 0, 0, x, y, z, 1, -v * x, -v * y, -v * z, -v]]
    if len(rows) < 12:
        return None
    _u, _s, vt = np.linalg.svd(np.array(rows, float))
    p = vt[-1].reshape(3, 4)
    p[:2] *= scale
    return p


class View:
    """What each pixel of one camera looks at. Built once per camera and size, then reused for every frame."""

    def __init__(self, matrix, width, height, dims, step=1, closed=True):
        matrix = np.asarray(matrix, float).reshape(3, 4)
        self.dims, self.step = tuple(dims), step
        self.w, self.h = max(2, width // step), max(2, height // step)
        inverse = np.linalg.inv(matrix[:, :3])
        self.eye = (-inverse @ matrix[:, 3])
        u, v = np.meshgrid((np.arange(self.w) + .5) * width / self.w, (np.arange(self.h) + .5) * height / self.h)
        rays = np.stack([u, v, np.ones_like(u)], -1) @ inverse.T
        centre = np.array([dims[0] / 2, dims[1] / 2, dims[2] * .3]) - self.eye
        if np.sum(rays[self.h // 2, self.w // 2] * centre) < 0:
            rays = -rays
        rays /= np.linalg.norm(rays, axis=-1, keepdims=True)
        self.rays = rays.astype("f4")
        self.eye = self.eye.astype("f4")
        self._surfaces(closed)

    def _surfaces(self, closed):
        """First of floor, back wall and side walls each ray meets; walls only when seen from inside the room."""
        W, D, H = self.dims
        eye, rays = self.eye, self.rays
        far = np.full(rays.shape[:2], 1e9, "f4")
        normal = np.zeros_like(rays)
        kind = np.zeros(rays.shape[:2], "u1")
        margin = max(W, D)
        planes = [(2, 0.0, 1.0, 1, (-margin, W + margin), (-margin, D))]
        if closed and eye[1] < D:
            planes.append((1, D, -1.0, 2, (0, W), (0, H)))
            if 0 < eye[0] < W:
                planes += [(0, 0.0, 1.0, 3, (0, D), (0, H)), (0, W, -1.0, 3, (0, D), (0, H))]
        with np.errstate(divide="ignore", invalid="ignore"):
            for axis, at, facing, name, first, second in planes:
                t = (at - eye[axis]) / rays[..., axis]
                hit = eye + rays * t[..., None]
                a, b = [hit[..., i] for i in range(3) if i != axis]
                good = (t > .05) & (t < far) & (a >= first[0]) & (a <= first[1]) & (b >= second[0]) & (b <= second[1])
                far = np.where(good, t, far)
                kind = np.where(good, name, kind)
                n = np.zeros(3, "f4")
                n[axis] = facing
                normal[good] = n
        self.kind, self.far, self.normal = kind, far.astype("f4"), normal
        self.points = (eye + rays * np.where(kind > 0, far, 0)[..., None]).astype("f4")

    def stage_albedo(self):
        """Surface colours for the 3D stage: dark floor with a one-metre grid, plain walls."""
        W, D, _H = self.dims
        colour = np.zeros((self.h, self.w, 3), "f4")
        x, y = self.points[..., 0], self.points[..., 1]
        floor, on = self.kind == 1, (x >= 0) & (x <= W) & (y >= 0) & (y <= D)
        colour[floor] = .10
        colour[floor & on] = .30
        line = ((np.abs(x - np.round(x)) < .02) | (np.abs(y - np.round(y)) < .02)) & floor & on
        colour[line] = .42
        colour[self.kind == 2] = .34
        colour[self.kind == 3] = .22
        return colour


def linear(picture):
    """0-255 screen values to linear light."""
    return (np.asarray(picture, "f4") / 255.0) ** 2.2


def screen(light):
    """Linear light to 0-255: very bright spots roll off instead of clipping to flat colour."""
    light = np.where(light > .8, .8 + .2 * (1 - np.exp(-(light - .8) / .2)), light)
    return (np.clip(light, 0, 1) ** (1 / 2.2) * 255 + .5).astype("u1")


def beam(origin, target, colour, level, angle=NOMINAL, dims=None):
    """One light as the renderer wants it. ``colour`` 0-255 RGB, ``level`` 0-1, ``angle`` full beam angle in degrees."""
    origin, target = np.array(origin, "f4"), np.array(target, "f4")
    direction = target - origin
    length = float(np.linalg.norm(direction))
    if length < 1e-3:
        direction, length = np.array([0, 0, -1], "f4"), 1.0
    else:
        direction = direction / length
    if dims is not None:                                 # carry on to the surface it hits, wherever the target is
        reach = []
        for axis, low, high in ((0, 0, dims[0]), (1, None, dims[1]), (2, 0, None)):
            if direction[axis] < -1e-6 and low is not None:
                reach.append((low - origin[axis]) / direction[axis])
            elif direction[axis] > 1e-6 and high is not None:
                reach.append((high - origin[axis]) / direction[axis])
        reach = [r for r in reach if r > .05]
        length = float(min(reach)) if reach else 20.0
    angle = max(SHARPEST, min(WIDEST, float(angle)))
    return {"origin": origin, "direction": direction, "length": min(length, 40.0), "angle": angle,
            "light": linear(colour) * float(max(0, min(1, level))) ** 1.0}


def render(view, albedo, beams, *, haze=.35, room=.10, exposure=1.0):
    """One picture, h x w x 3 bytes. ``albedo`` linear surface colours of the view's size; ``room`` light without the rig."""
    total = np.full((view.h, view.w, 3), room, "f4")
    air = np.zeros((view.h, view.w, 3), "f4")
    surface = view.kind > 0
    for b in beams:
        if b["light"].max() <= .0005:
            continue
        half = math.radians(b["angle"] / 2)
        spread = math.tan(half)
        # Same lamp, narrower lens: brighter centre. Limited, because a screen cannot show the real range.
        gain = min(6.0, (math.tan(math.radians(NOMINAL / 2)) / spread) ** 2) ** .5
        origin, direction = b["origin"], b["direction"]
        # ----- what lands on the surfaces
        d = view.points - origin
        distance2 = np.maximum(np.einsum("ijk,ijk->ij", d, d), .04)
        distance = np.sqrt(distance2)
        along = d @ direction
        away = np.sqrt(np.maximum(distance2 - along * along, 0))
        ratio = away / (np.maximum(along, 1e-3) * spread)                 # 1 at the edge of the beam
        lit = surface & (along > 0) & (ratio < 2)
        facing = np.maximum(-np.einsum("ijk,ijk->ij", d, view.normal) / distance, 0)
        flux = np.where(lit, np.exp(-2.0 * ratio * ratio) * facing * REFERENCE ** 2 / distance2, 0) * gain * 1.6
        total += np.minimum(flux, 8)[..., None] * b["light"]
        # ----- what the haze shows: nearest approach of the view ray to the beam's axis
        if haze > 0:
            w0 = view.eye - origin
            rd = view.rays @ direction
            de, re = float(w0 @ direction), view.rays @ w0
            below = np.maximum(1 - rd * rd, 1e-3)
            t_ray = np.maximum((rd * de - re) / below, 0)
            s = np.clip(de + t_ray * rd, 0, b["length"])
            t_ray = np.clip(s * rd - re, 0, np.where(surface, view.far, 1e9))      # nothing behind a surface shows
            gap = w0 + view.rays * t_ray[..., None] - direction * s[..., None]
            near2 = np.einsum("ijk,ijk->ij", gap, gap)
            radius = .06 + s * spread
            glow = np.exp(-2.0 * near2 / (radius * radius)) / (radius * np.sqrt(below))
            glow *= .11 * haze * gain * (1 - .55 * s / b["length"])
            air += np.minimum(glow, 2.5)[..., None] * b["light"]
    return screen((albedo * total + air) * exposure)


def simple_footprint(origin, target, angle):
    """(long, short) width in metres of the pool a beam leaves on the floor, for captions and checks."""
    ox, oy, oz = origin
    flat = math.dist((ox, oy), target[:2])
    tilt, half = math.atan2(flat, oz), math.radians(angle / 2)
    if tilt + half >= math.pi / 2:
        return math.inf, 2 * math.hypot(flat, oz) * math.tan(half)
    return oz * (math.tan(tilt + half) - math.tan(tilt - half)), 2 * math.hypot(flat, oz) * math.tan(half)
