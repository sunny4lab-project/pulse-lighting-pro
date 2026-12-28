"""Pure preview calculations and favorite storage, independent of Tk.

Kept separate from advanced_preview so they can be tested and reused on
systems without a GUI toolkit.
"""
import colorsys
import json
import math
import os
from pathlib import Path
import tempfile

from show_engine import MOVEMENT_PATTERNS


def curve_at(points, phase):
    """A closed chain of cubic Bézier segments with continuous tangents."""
    if not 3 <= len(points) <= 64:
        raise ValueError("Use 3–64 control points")
    step = (phase % 1) * len(points)
    index, t = int(step), step % 1
    previous, start, end, following = (points[(index + offset) % len(points)]
                                       for offset in (-1, 0, 1, 2))
    result = []
    for a, b, c, d in zip(previous, start, end, following):
        left = b + (c - a) / 6
        right = c - (d - b) / 6
        u = 1 - t
        result.append(max(0, min(1, u**3*b + 3*u*u*t*left + 3*u*t*t*right + t**3*c)))
    return tuple(result)


def pixel_values(effect, x, y, phase, energy, white=False):
    if effect == "Rainbow":
        rgb = colorsys.hsv_to_rgb((x + y*.25 - phase) % 1, 1, 1)
    else:
        position = y if effect == "Vertical chase" else x
        if effect == "Ripple":
            position = math.hypot(x-.5, y-.5)
        amplitude = ((1 + math.cos(math.tau*(position-phase))) / 2)
        if effect in ("Horizontal chase", "Vertical chase"):
            amplitude **= 8
        if effect == "Audio pulse":
            amplitude = max(0, min(1, energy))
        if effect == "Gradient":
            x = max(0, min(1, x))                 # pixel_engine asks beyond the edge when a pattern is made smaller
            rgb = (x, 1-x, .6)
        else:
            rgb = tuple(component * amplitude for component in (.35, .8, 1))
    levels = dict(zip(("Red", "Green", "Blue"), (round(255*v) for v in rgb)))
    if white:
        neutral = min(levels.values())
        levels = {key: value-neutral for key, value in levels.items()} | {"White": neutral}
    return levels


def validate_favorites(data):
    if not isinstance(data,dict):
        return {}
    return {name: entry for name, entry in list(data.items())[:32]
            if isinstance(name,str) and 1<=len(name)<=60 and name.isprintable()
            and isinstance(entry,dict) and set(entry) == {"color","pattern"}
            and isinstance(entry["color"],list) and len(entry["color"])==3
            and all(type(v) is int and 0<=v<=255 for v in entry["color"])
            and entry["pattern"] in MOVEMENT_PATTERNS}


def load_favorites(path):
    try:
        with path.open("rb") as stream:
            data = json.loads(stream.read(65537))
        return validate_favorites(data)
    except (OSError, ValueError):
        pass
    return {}


def save_favorites(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".pulse-favorites-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as stream:
            json.dump(records,stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary,path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def load_points(path, *, mapping):
    with path.open("rb") as stream:
        points = json.loads(stream.read(1 << 26 if mapping else 65537))
    if mapping:
        if not isinstance(points,dict):
            raise ValueError("Expected a fixture-cell map")
        coordinates = points.values()
    else:
        if not isinstance(points,list) or not 3<=len(points)<=64:
            raise ValueError("Expected 3–64 path nodes")
        coordinates = points
    for pair in coordinates:
        if (not isinstance(pair,list) or len(pair)!=2 or
                any(type(value) not in (int,float) or not 0<=value<=1 for value in pair)):
            raise ValueError("Coordinates must be numbers from 0 to 1")
    return points
