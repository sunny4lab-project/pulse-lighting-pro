"""Recognizable stage hardware for the previews: trusses and moving heads. Geometry from the show, no state."""


def hangs(mount, rig_height):
    """True for a fixture that hangs (yoke upwards), False when it stands on something."""
    if not mount:
        return False
    height, _yaw, kind = mount
    return kind not in ("Floor", "Riser", "Stand") and height > .3 * rig_height


def trusses(placements, dims):
    """The bars fixtures hang from, in metres: [((x0, y0, z), (x1, y1, z))]. Hung fixtures at one height that
    share a depth form a bar across the stage; the rest that share a side form a bar along it. A bar needs two."""
    width, depth, height = dims
    hung = [(px * width, py * depth, mount[0]) for px, py, mount in placements if hangs(mount, height)]
    bars, used = [], set()
    for across in (True, False):
        rows = {}
        for index, (x, y, z) in enumerate(hung):
            if index not in used:
                rows.setdefault((round((y if across else x) * 2), round(z * 4)), []).append(index)
        for members in rows.values():
            if len(members) < 2:
                continue
            used.update(members)
            points = [hung[i] for i in members]
            z = max(p[2] for p in points)
            if across:
                y = sum(p[1] for p in points) / len(points)
                low, high = max(0, min(p[0] for p in points) - .6), min(width, max(p[0] for p in points) + .6)
                bars.append(((low, y, z), (high, y, z)))
            else:
                x = sum(p[0] for p in points) / len(points)
                low, high = max(0, min(p[1] for p in points) - .5), min(depth, max(p[1] for p in points) + .5)
                bars.append(((x, low, z), (x, high, z)))
    return bars


def lattice(start, end, rise=.32, pitch=.55):
    """(top chord, bottom chord, zigzag) of a truss between two points, ``rise`` metres high."""
    length = sum((b - a) ** 2 for a, b in zip(start, end)) ** .5
    count = max(2, min(40, round(length / pitch)))
    along = [tuple(a + (b - a) * i / count for a, b in zip(start, end)) for i in range(count + 1)]
    lift = lambda p, z: (p[0], p[1], p[2] + z)
    low, high = .16, .16 + rise
    return ((lift(start, high), lift(end, high)), (lift(start, low), lift(end, low)),
            [lift(p, high if i % 2 else low) for i, p in enumerate(along)])


def moving_head(canvas, x, y, radius, *, hanging, body, tags):
    """Base and yoke of a moving head whose lens (the marker circle) is at x, y."""
    r, up = radius, -1 if hanging else 1
    top, bottom = sorted((y + up * r * 1.75, y + up * r * 2.6))
    canvas.create_line(x - r * 1.3, y, x - r * 1.3, y + up * r * 1.75, x + r * 1.3, y + up * r * 1.75, x + r * 1.3, y,
                       fill=body, width=max(1.5, r * .34), joinstyle="round", capstyle="round", tags=tags)
    canvas.create_rectangle(x - r * 1.15, top, x + r * 1.15, bottom, fill=body, outline="", tags=tags)
