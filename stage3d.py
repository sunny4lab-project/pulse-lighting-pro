"""Perspective camera for the stage preview. Pure geometry, no Tk.

World coordinates are metres: x across the stage width, y from the audience
edge (0) to upstage (depth), z up from the floor. Fixture positions are stored
as stage fractions, so ``world_point`` converts them. The camera orbits a
target in the middle of the stage; yaw 0 looks from the audience towards
upstage, which matches the Top view (audience at the top edge) and the Front
view.
"""
import math
from functools import lru_cache

DEFAULT_ORBIT = (0.0, 16.0)   # audience-level view, as in the Figma stage   # yaw, pitch in degrees
PITCH_LIMITS = (5.0, 80.0)


def clamp_orbit(yaw, pitch):
    return (yaw + 180.0) % 360.0 - 180.0, max(PITCH_LIMITS[0], min(PITCH_LIMITS[1], pitch))


def world_point(fx, fy, elevation, dims):
    width, depth, _ = dims
    return fx * width, fy * depth, elevation


def _norm(v):
    length = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / length for c in v)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


@lru_cache(maxsize=32)
def _audience_box(dims):
    """Screen box of the whole stage from the default view, for a focal length of 1."""
    camera = Camera.__new__(Camera)
    camera._aim(dims, DEFAULT_ORBIT)
    camera.near, camera.focal, camera.cx, camera.cy = .1, 1.0, 0.0, 0.0
    width, depth, height = dims
    points = [camera.project((x, y, z)) for x in (0, width) for y in (0, depth) for z in (0, height)]
    points = [p for p in points if p]
    return (min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points))


class Camera:
    """A pinhole camera orbiting the stage centre."""

    def _aim(self, dims, orbit):
        width, depth, height = dims
        yaw, pitch = (math.radians(a) for a in clamp_orbit(*orbit))
        target = (width / 2, depth / 2, height * .25)
        radius = 1.15 * math.sqrt(width * width + depth * depth + height * height)
        away = (-math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch))
        self.eye = tuple(t + radius * a for t, a in zip(target, away))
        self.forward = _norm(tuple(-a for a in away))
        self.right = _norm(_cross(self.forward, (0.0, 0.0, 1.0)))
        self.up = _cross(self.right, self.forward)

    def __init__(self, dims, w, h, orbit=DEFAULT_ORBIT, zoom=1.0, offset=(0, 0)):
        self._aim(dims, orbit)
        self.near = .1
        # The stage fills the picture whatever the window's shape: measured once, from the audience view, so
        # orbiting never changes the size.
        self.focal, self.cx, self.cy = 1.0, 0.0, 0.0
        left, top, right, bottom = _audience_box(dims)
        fit = min(w * .93 / (right - left), h * .84 / (bottom - top))
        self.focal = fit * zoom
        self.cx = w / 2 + offset[0]
        self.cy = h * .53 - (top + bottom) / 2 * fit * zoom + offset[1]

    def depth(self, point):
        return _dot(tuple(p - e for p, e in zip(point, self.eye)), self.forward)

    def project(self, point):
        """Return (screen x, screen y, depth) or None when behind the camera."""
        rel = tuple(p - e for p, e in zip(point, self.eye))
        z = _dot(rel, self.forward)
        if z < self.near:
            return None
        return (self.cx + self.focal * _dot(rel, self.right) / z,
                self.cy - self.focal * _dot(rel, self.up) / z, z)

    def scale_at(self, depth):
        """Pixels per metre at a given depth."""
        return self.focal / max(self.near, depth)


def flat_polygon(camera, corners):
    """Project a polygon, returning flat screen coordinates or None if any corner is behind."""
    points = []
    for corner in corners:
        projected = camera.project(corner)
        if projected is None:
            return None
        points.extend(projected[:2])
    return points


def aim_without_tilt(has_tilt, pitch):
    """Fixed fixtures without a tilt channel are previewed aiming down onto the stage."""
    return pitch if has_tilt else math.radians(-45)


def short_label(name):
    """'V-Front 001' -> 'Front 1'. Keeps names short enough to sit beside a marker."""
    base,_,number=name.rpartition(" ")
    if not (base and number.isdigit()):
        return name[:10]
    if len(base)>2 and base[1]=="-":
        base=base[2:]
    if len(base)>8:                      # a profile-style name: show that it is cut, keep the number
        return f"{base[:7].rstrip()}… {int(number)}"
    return f"{base[:8]} {int(number)}"


def place_label(canvas,placed,x,y,text,gap=2):
    """Draw a marker label unless it would overlap one already drawn.

    The label is measured as drawn (the design system sets the real font and size, which grows with
    the interface text size), so labels never overlap whatever the scale. Labels that would collide
    are left out; the markers stay, and the fixture name is still shown on hover and selection."""
    item=canvas.create_text(x,y,text=text,anchor="w",fill="#d5e2ee",font=("Segoe UI",7),tags="preview-marker")
    box=canvas.bbox(item)
    if box is None:
        return True
    # Tk's text box includes a pixel of slack left and the line leading above and below the letters.
    inset=max(1,(box[3]-box[1])//6)
    box=(box[0]+2,box[1]+inset,box[2]+gap,box[3]-inset)
    width=int(float(canvas.winfo_width() or 0))
    if (any(box[0]<b[2] and b[0]<box[2] and box[1]<b[3] and b[1]<box[3] for b in placed)
            or (width>1 and box[2]>width)):
        canvas.delete(item)
        return False
    placed.append(box)
    return True


class BeamPool:
    """Reuses Canvas items for beams between frames.

    Deleting and recreating every beam polygon each frame is the main cost of an
    animated preview in Tk. The pool keeps one item per (fixture, layer) slot,
    moves it with ``coords`` and only reconfigures colour when it changes. Slots
    not drawn in a frame are hidden, not deleted.
    """

    def __init__(self, canvas, tag="preview-beam"):
        self.canvas = canvas
        self.tag = tag
        self.items = {}
        self.used = set()

    def begin(self):
        self.used = set()

    def _place(self, slot, kind, coords, fill, stipple):
        canvas = self.canvas
        entry = self.items.get(slot)
        if entry is None or entry[1] != kind:
            if entry is not None:
                canvas.delete(entry[0])
            create = canvas.create_polygon if kind == "polygon" else canvas.create_oval
            item = create(*coords, fill=fill, outline="", stipple=stipple, tags=self.tag)
            self.items[slot] = [item, kind, fill, True]
        else:
            item = entry[0]
            canvas.coords(item, *coords)
            if entry[2] != fill or not entry[3]:
                canvas.itemconfigure(item, fill=fill, state="normal")
                entry[2], entry[3] = fill, True
        self.used.add(slot)

    def polygon(self, slot, coords, fill, stipple=""):
        self._place(slot, "polygon", coords, fill, stipple)

    def oval(self, slot, coords, fill):
        self._place(slot, "oval", coords, fill, "")

    def end(self):
        for slot, entry in self.items.items():
            if slot not in self.used and entry[3]:
                self.canvas.itemconfigure(entry[0], state="hidden")
                entry[3] = False

