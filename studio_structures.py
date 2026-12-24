"""The stage around the lights: trusses, LED walls, risers and other fixed parts (Phase 6). Plain data and geometry, no Tk.

    {"name", "kind", "from": [x, y, z], "to": [x, y, z], "basis", "error"}       metres; a truss is a line, all else is a box

``basis`` says how a size is known, and every caption repeats it:
    estimated   worked out from marks in a photo, or a model's guess: it can be off, by at least ``error`` metres;
    measured    the operator measured it at the stage and said so. Only the operator can set this.
Changing a number by hand does not make it measured. Nothing here aims a light.
"""
import math

ESTIMATED, MEASURED = "estimated", "measured"
KINDS = ("Truss", "LED wall", "Riser", "Column", "Door or window", "Curtain", "Wall edge", "Other")
ON_WALL = ("LED wall", "Door or window", "Curtain")
THICK = {"LED wall": .1, "Door or window": .05, "Curtain": .1, "Column": .3, "Wall edge": .1, "Riser": 0.0, "Other": .3}
MOST = 40
# What a finder may call a thing in a photo, and what it becomes on the stage.
FROM_PHOTO = {"truss or pipe": "Truss", "LED wall or screen": "LED wall", "screen": "LED wall", "riser or platform": "Riser",
              "column": "Column", "door or window": "Door or window", "curtain": "Curtain"}


def checked(item, dims):
    """A checked copy; raises ValueError in the operator's words."""
    name = str(item.get("name", "")).strip()
    if not 1 <= len(name) <= 40 or not name.isprintable():
        raise ValueError("Give it a name of 1 to 40 characters")
    if item.get("kind") not in KINDS:
        raise ValueError("Unknown kind of structure")
    if item.get("basis") not in (ESTIMATED, MEASURED):
        raise ValueError("A size is either estimated or measured")
    ends = []
    for key in ("from", "to"):
        point = item.get(key)
        if not isinstance(point, (list, tuple)) or len(point) != 3 \
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in point):
            raise ValueError(f"{name} needs three sizes at each end")
        for value, low, high, label in zip(point, (-10, -20, 0), (dims[0] + 10, dims[1] + 10, dims[2]), ("across", "deep", "high")):
            if not low - 1e-6 <= value <= high + 1e-6:
                raise ValueError(f"{name} would lie outside the stage ({value:.1f} m {label})")
        ends.append([round(float(v), 3) for v in point])
    error = item.get("error", 0.0)
    if type(error) not in (int, float) or not 0 <= error <= 100:
        raise ValueError("Damaged structure")
    if item["kind"] != "Truss":
        ends = [[min(a, b) for a, b in zip(*ends)], [max(a, b) for a, b in zip(*ends)]]
    return {"name": name, "kind": item["kind"], "from": ends[0], "to": ends[1], "basis": item["basis"], "error": round(float(error), 3)}


def size_words(item):
    """"6.0 m wide, 3.4 m high" with how it is known."""
    d = [abs(b - a) for a, b in zip(item["from"], item["to"])]
    if item["kind"] == "Truss":
        words = f"{math.dist(item['from'], item['to']):.1f} m long, {(item['from'][2] + item['to'][2]) / 2:.1f} m up"
    elif item["kind"] == "Riser":
        words = f"{d[0]:.1f} x {d[1]:.1f} m, {d[2]:.2f} m high"
    else:
        words = f"{d[0]:.1f} m wide, {d[2]:.1f} m high"
    return f"{words} · " + ("measured by you" if item["basis"] == MEASURED else f"estimated ± {max(.05, item['error']):.1f} m")


def from_box(photo, kind, box, height=None, line=None):
    """A structure from a rectangle (left, top, right, bottom) in a measured photo, always estimated. Raises ValueError.

    One photo gives no depth. So a flat thing is taken to stand ON the back wall, a truss to hang ``height`` metres up, and a
    riser to stand on the floor; the operator corrects what is not so."""
    from photo_stage import PhotoError
    left, top, right, bottom = box
    width, depth, tall = photo.dims
    middle = (top + bottom) / 2
    off = photo.uncertainty((left + right) / 2, bottom if kind != "Truss" else middle, 0 if kind != "Truss" else height or tall)
    try:
        if kind == "Truss":
            if not height:
                raise ValueError("A truss needs its height: one photo cannot give it")
            x0, y0, x1, y1 = line or (left, middle, right, middle)          # a truss seen from the side runs at a slant
            a, b = photo.locate(x0, y0, height), photo.locate(x1, y1, height)
            ends = [*a, height], [*b, height]
        elif kind in ON_WALL:
            corners = [photo.on_wall(u, v, 1, depth) for u in (left, right) for v in (top, bottom)]
            ends = ([min(c[0] for c in corners), depth - THICK[kind], max(0.0, min(c[2] for c in corners))],
                    [max(c[0] for c in corners), depth, min(tall, max(c[2] for c in corners))])
        else:
            (x0, y0), (x1, y1) = photo.locate(left, bottom, 0), photo.locate(right, bottom, 0)
            y = (y0 + y1) / 2
            rise = max(.1, photo.on_wall((left + right) / 2, top, 1, y)[2])
            if kind == "Riser":                             # its top runs back; how deep it is, a front photo barely shows
                rise, deep = min(rise * .5, .6), 1.5
            else:
                deep = THICK[kind]
            ends = [min(x0, x1), y, 0.0], [max(x0, x1), min(depth, y + deep), min(tall, rise)]
    except PhotoError as error:
        raise ValueError(str(error)) from error
    limits = ((-10, width + 10), (-20, depth + 10), (0, tall))
    inside = all(low <= v <= high for end in ends for v, (low, high) in zip(end, limits))
    if not inside:
        raise ValueError(f"That {kind.lower()} would lie outside the stage. Check the marks and the stage size.")
    return {"kind": kind, "from": ends[0], "to": ends[1], "basis": ESTIMATED, "error": round(off, 2)}


def outline(item):
    """Lines [((x, y, z), (x, y, z))] to draw it with."""
    a, b = item["from"], item["to"]
    if item["kind"] == "Truss":
        up = .35
        ends = [((*a[:2], a[2]), (*b[:2], b[2])), ((*a[:2], a[2] + up), (*b[:2], b[2] + up))]
        count = max(2, min(60, round(math.dist(a, b) / .5)))
        at = lambda t, z: tuple(p + (q - p) * t for p, q in zip(a[:2], b[:2])) + (a[2] + (b[2] - a[2]) * t + z,)
        return ends + [(at(i / count, up * (i % 2)), at((i + 1) / count, up * ((i + 1) % 2))) for i in range(count)]
    c = [(x, y, z) for x in (a[0], b[0]) for y in (a[1], b[1]) for z in (a[2], b[2])]
    return [(c[i], c[j]) for i in range(8) for j in range(i + 1, 8) if sum(p != q for p, q in zip(c[i], c[j])) == 1]
