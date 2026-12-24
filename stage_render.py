"""Drawing stage light by calculation (Phase 6, step 6E). No Tk, no show, no output: it runs in the studio's own process.

One method for the photo and for the 3D stage. Every pixel is followed from the camera to the floor, back wall or side walls;
each light adds what it throws there: colour x beam profile x angle of the surface / distance squared. Light is added in
linear values, so two beams that cross mix as real light does. The photo's own pixels act as the colour of the surfaces.
Haze is the light a view ray meets inside each beam. Everything here is arithmetic; there is no AI in it. stage_gpu.py does
the same sums on the graphics chip; this file is the reference it is tested against, and what runs when there is none.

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
AIRS = ("Even haze", "Drifting haze", "Low fog")
REFERENCE = 5.0                                          # metres at which a full white beam of NOMINAL degrees looks full


def available():
    return np is not None


def flat_matrix(kind, dims, width, height, zoom=1.0):
    """A plan ("Top") or elevation ("Front") as a 3 x 4 camera matrix: a camera so far away that nothing gets smaller with
    distance to the eye. The audience is at the bottom of the plan."""
    W, D, H = dims
    away = 400.0
    if kind == "Top":
        scale = min(width / W, height / D) * .88 * zoom
        right, down, forward, eye = (1, 0, 0), (0, -1, 0), (0, 0, -1), (W / 2, D / 2, away)
    else:
        scale = min(width / W, height / H) * .88 * zoom
        right, down, forward, eye = (1, 0, 0), (0, 0, -1), (0, 1, 0), (W / 2, -away, H / 2)
    focal = scale * (away if kind == "Top" else away + D)            # true size on the floor, or on the back wall
    rows = []
    for axis, middle in ((right, width / 2), (down, height / 2)):
        rows.append([focal * a + middle * f for a, f in zip(axis, forward)])
    rows.append(list(forward))
    return np.array([[*r, -sum(a * e for a, e in zip(r, eye))] for r in rows], float)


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

    def __init__(self, matrix, width, height, dims, step=1, closed=True, boxes=()):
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
        # A far camera (plan, elevation) is moved up to the stage, so that single precision is enough for every distance.
        near = max(0.0, float(np.linalg.norm(self.eye - np.array([dims[0] / 2, dims[1] / 2, dims[2] / 2]))) - 60)
        self.start = near
        self.rays = rays.astype("f4")
        self.eye = self.eye.astype("f4")
        self.boxes = [b for b in boxes][:40]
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
            for index, box in enumerate(self.boxes):
                low, high = np.array(box["from"], "f4"), np.array(box["to"], "f4")
                one, two = (low - eye) / rays, (high - eye) / rays
                first, last = np.minimum(one, two), np.maximum(one, two)
                enter, leave = first.max(-1), last.min(-1)
                good = (enter > .05) & (enter <= leave) & (enter < far + .02)
                far, kind = np.where(good, enter, far), np.where(good, 10 + index, kind)
                axis = first.argmax(-1)
                n = np.zeros_like(rays)
                np.put_along_axis(n, axis[..., None], -np.sign(np.take_along_axis(rays, axis[..., None], -1)), -1)
                normal = np.where(good[..., None], n, normal)
        self.kind, self.far, self.normal = kind.astype("u1"), far.astype("f4"), normal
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
        for index, box in enumerate(self.boxes):
            colour[self.kind == 10 + index] = BOX_COLOUR.get(box["kind"], (.3, .3, .3))
        return colour

    def photo_albedo(self, photos):
        """The stage in 3D wearing its photos: [(linear picture, 3 x 4 matrix)]. Each place takes the photo that sees it largest.

        What stands in front of a wall in a photo is painted ON the wall: a photo has no depth. Unseen places stay plain."""
        from photo_lens import sample
        colour, best = self.stage_albedo(), np.zeros((self.h, self.w), "f4")
        shown = self.kind > 0
        for picture, matrix in photos:
            matrix = np.asarray(matrix, float)
            eye = -np.linalg.inv(matrix[:, :3]) @ matrix[:, 3]
            p = self.points @ matrix[:, :3].T.astype("f4") + matrix[:, 3].astype("f4")
            centre = matrix[2, :3] @ np.array([self.dims[0] / 2, self.dims[1] / 2, 0]) + matrix[2, 3]
            depth = p[..., 2] * (1 if centre > 0 else -1)
            safe = np.where(np.abs(p[..., 2]) < 1e-6, 1e-6, p[..., 2])
            u, v = p[..., 0] / safe, p[..., 1] / safe
            d = eye.astype("f4") - self.points
            far = np.linalg.norm(d, axis=-1)
            worth = np.einsum("ijk,ijk->ij", d, self.normal) / np.maximum(far, .1) ** 3 * 100
            height, width = picture.shape[:2]
            good = shown & (depth > 0) & (u >= 1) & (v >= 1) & (u < width - 1) & (v < height - 1) & (worth > best)
            colour[good] = sample(picture, u, v)[good]
            best = np.where(good, worth, best)
        return colour


BOX_COLOUR = {"LED wall": (.10, .12, .16), "Riser": (.26, .24, .22), "Column": (.36, .35, .33), "Door or window": (.45, .47, .5),
              "Curtain": (.20, .06, .07), "Wall edge": (.4, .4, .4)}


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


def thickness(air, x, y, z, clock):
    """How much haze is at a place, 1 on average."""
    if air == "Low fog":
        return .25 + 2.6 * np.exp(-np.maximum(z, 0) / .6)
    if air == "Drifting haze":
        return 1 + .55 * np.sin(1.3 * x + .31 * clock) * np.sin(1.1 * y - .23 * clock + 1.7 * z)
    return 1.0


def gain_of(angle):
    """Same lamp, narrower lens: brighter centre. Limited, because a screen cannot show the real range."""
    return min(6.0, (math.tan(math.radians(NOMINAL / 2)) / math.tan(math.radians(angle / 2))) ** 2) ** .5


COVER = ((0.0, (8, 10, 24)), (.05, (28, 40, 110)), (.15, (20, 110, 160)), (.35, (40, 160, 90)), (.7, (220, 200, 60)), (1.4, (230, 90, 40)),
         (2.8, (255, 255, 255)))


def coverage(light):
    """False colours for how much light lands: ``light`` relative, 1 = one full white beam at 5 m."""
    from numpy import interp
    levels = [c[0] for c in COVER]
    return np.stack([interp(light, levels, [c[1][i] for c in COVER]) for i in range(3)], -1).astype("u1")


def render(view, albedo, beams, *, haze=.35, room=.10, exposure=1.0, air=AIRS[0], clock=0.0, cover=False):
    """One picture, h x w x 3 bytes. ``albedo`` linear surface colours of the view's size; ``room`` light without the rig."""
    total = np.full((view.h, view.w, 3), 0.0 if cover else room, "f4")
    glow_total = np.zeros((view.h, view.w, 3), "f4")
    surface = view.kind > 0
    eye = view.eye.astype("f8")
    for b in beams:
        if b["light"].max() <= .0005:
            continue
        spread = math.tan(math.radians(b["angle"] / 2))
        gain = gain_of(b["angle"])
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
        if haze > 0 and not cover:
            w0 = eye - origin
            rd = view.rays @ direction
            de, re = float(w0 @ direction) + view.start * rd, view.rays @ w0.astype("f4") + view.start
            below = np.maximum(1 - rd * rd, 1e-3)
            t_ray = np.maximum((rd * de - re) / below, -view.start)
            s = np.clip(de + t_ray * rd, 0, b["length"])
            limit = np.where(surface, view.far, 1e9) - view.start
            t_ray = np.clip(s * rd - re, -view.start, limit)              # nothing behind a surface shows
            gap = (w0 + view.start * view.rays).astype("f4") + view.rays * t_ray[..., None] - direction * s[..., None]
            near2 = np.einsum("ijk,ijk->ij", gap, gap)
            radius = .06 + s * spread
            glow = np.exp(-2.0 * near2 / (radius * radius)) / (radius * np.sqrt(below))
            glow *= .11 * haze * gain * (1 - .55 * s / b["length"])
            if air != AIRS[0]:
                glow *= thickness(air, *(origin[i] + direction[i] * s for i in range(3)), clock)
            glow_total += np.minimum(glow, 2.5)[..., None] * b["light"]
    if cover:
        picture = coverage(total @ np.array([.2126, .7152, .0722], "f4"))
        picture[~surface] = 0
        return picture
    return screen((albedo * total + glow_total) * exposure)


def simple_footprint(origin, target, angle):
    """(long, short) width in metres of the pool a beam leaves on the floor, for captions and checks."""
    ox, oy, oz = origin
    flat = math.dist((ox, oy), target[:2])
    tilt, half = math.atan2(flat, oz), math.radians(angle / 2)
    if tilt + half >= math.pi / 2:
        return math.inf, 2 * math.hypot(flat, oz) * math.tan(half)
    return oz * (math.tan(tilt + half) - math.tan(tilt - half)), 2 * math.hypot(flat, oz) * math.tan(half)
