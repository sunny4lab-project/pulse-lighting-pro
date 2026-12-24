"""What the Stage Studio remembers inside a show (Phase 6, step 6A). Plain data, no Tk.

    {"photos": [{"name", "view", "path", "size", "corners", "heights"}],      marks in photo pixels; the photo itself stays a file
     "zones":  [{"name", "kind", "x", "y", "width", "depth", "height", "fixtures"}],   metres on the stage plan
     "angles": {fixture: [degrees at Zoom 0, degrees at Zoom full]},           from the fixture's manual, typed in
     "render": {"haze", "room", "quality"}}

It is stored under the show's "stage" section, which older versions read past, so a show stays usable everywhere. Damaged
studio data is dropped with a note; it can never stop a show from opening. Nothing here holds DMX values.
"""
import math

from photo_stage import PhotoError, PhotoStage

VIEWS = ("Front", "Left side", "Right side", "Rear", "Elevated")
KINDS = ("Pulpit", "Choir", "Musicians", "Altar", "Worship leader", "Congregation", "Screen", "Platform", "Other")
# Where the middle of the light should be for a person there, metres above that floor.
FACE_HEIGHT = {"Pulpit": 1.6, "Choir": 1.6, "Musicians": 1.3, "Altar": 1.2, "Worship leader": 1.6, "Congregation": 1.2,
               "Screen": 2.5, "Platform": 0.0, "Other": 1.5}
MOST = {"photos": 12, "zones": 24}
QUALITIES = ("Fast", "Balanced", "Best")


def empty():
    return {"photos": [], "zones": [], "angles": {}, "render": {"haze": .35, "room": .08, "quality": "Balanced"}}


def _number(value, low, high, label):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{label} must be between {low:g} and {high:g}")
    return float(value)


def _text(value, label, longest=40):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= longest or not value.isprintable():
        raise ValueError(f"{label} must be 1 to {longest} ordinary characters")
    return value.strip()


def _pair(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError("A beam angle needs the zoomed-in and the zoomed-out value")
    return value


def check_photo(item):
    size = [int(_number(v, 16, 20000, "Photo size")) for v in item["size"]]
    spot = lambda p: tuple(_number(v, -20000, 40000, "Mark") for v in p)
    corners = [spot(p) for p in item.get("corners", [])]
    heights = [(spot(uv), tuple(_number(v, -100, 100, "Reference") for v in xyz)) for uv, xyz in item.get("heights", [])]
    if len(size) != 2 or len(corners) > 4 or len(heights) > 6 or any(len(p) != 2 for p in corners) \
            or any(len(uv) != 2 or len(xyz) != 3 for uv, xyz in heights):
        raise ValueError("Photo marks are damaged")
    if item["view"] not in VIEWS:
        raise ValueError("Unknown photo view")
    return {"name": _text(item["name"], "Photo name"), "view": item["view"], "path": _text(item["path"], "Photo path", 1024),
            "size": size, "corners": corners, "heights": heights}


def check_zone(item, dims, fixtures=None):
    kind = item.get("kind", "Other")
    if kind not in KINDS:
        raise ValueError("Unknown zone kind")
    lights = [str(n) for n in item.get("fixtures", [])]
    return {"name": _text(item["name"], "Zone name"), "kind": kind,
            "x": _number(item["x"], 0, dims[0], "Zone position across"),
            "y": _number(item["y"], -20, dims[1], "Zone position deep"),
            "width": _number(item["width"], .3, 60, "Zone width"), "depth": _number(item["depth"], .3, 60, "Zone depth"),
            "height": _number(item.get("height", FACE_HEIGHT[kind]), 0, dims[2], "Zone height"),
            "fixtures": [n for n in lights if fixtures is None or n in fixtures]}


def validate(data, dims, fixtures):
    """A checked copy; raises ValueError. ``fixtures``: the patched names (removed ones are forgotten)."""
    if not isinstance(data, dict):
        raise ValueError("Studio data is damaged")
    result = empty()
    for part, most in MOST.items():
        items = data.get(part, [])
        if not isinstance(items, list) or len(items) > most:
            raise ValueError(f"At most {most} {part}")
    try:
        result["photos"] = [check_photo(p) for p in data.get("photos", [])]
        result["zones"] = [check_zone(z, dims, fixtures) for z in data.get("zones", [])]
        for key in ("photos", "zones"):
            names = [item["name"].casefold() for item in result[key]]
            if len(names) != len(set(names)):
                raise ValueError(f"Two {key} have the same name")
        result["angles"] = {n: [_number(a, 1, 90, "Beam angle") for a in _pair(v)] for n, v in data.get("angles", {}).items() if n in fixtures}
        render = {**result["render"], **data.get("render", {})}
        if render["quality"] not in QUALITIES:
            raise ValueError("Unknown quality")
        result["render"] = {"haze": _number(render["haze"], 0, 1, "Haze"), "room": _number(render["room"], 0, 1, "Room light"),
                            "quality": render["quality"]}
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"Studio data is damaged ({error})") from error
    return result


def for_saving(data, dims, fixtures):
    """Studio data must never stop a show from being saved: zones are kept on a stage that became smaller, and damaged
    data is left out."""
    import copy
    data = copy.deepcopy(data)
    try:
        for zone in data.get("zones", []):
            zone["x"], zone["y"] = min(max(zone["x"], 0), dims[0]), min(zone["y"], dims[1])
            zone["height"] = min(zone["height"], dims[2])
        return validate(data, dims, fixtures)
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def rename(data, old, new):
    """Follow a fixture that got a new name."""
    if data:
        data["angles"] = {new if n == old else n: v for n, v in data["angles"].items()}
        for zone in data["zones"]:
            zone["fixtures"] = [new if n == old else n for n in zone["fixtures"]]


def read(stage, dims, fixtures):
    """From a show's "stage" section. Damaged data gives an empty studio, never an error."""
    try:
        return validate(stage["studio"], dims, fixtures) if "studio" in stage else empty()
    except ValueError:
        return empty()


def load(path, dims, fixtures):
    import json
    with open(path, encoding="utf-8") as source:
        data = json.load(source)
    stage = data.get("stage") if isinstance(data, dict) else None
    return read(stage, dims, fixtures) if isinstance(stage, dict) else empty()


def is_empty(data):
    return not data or (not data.get("photos") and not data.get("zones") and not data.get("angles"))


def measured(photo, dims):
    """The PhotoStage of a stored photo, or None until it has four corners and two heights that fit."""
    if len(photo["corners"]) != 4 or len(photo["heights"]) < 2:
        return None
    try:
        return PhotoStage(photo["size"], photo["corners"], dims, photo["heights"])
    except PhotoError:
        return None


def nearest_lights(zone, positions, dims, count=2):
    """The lights that hang closest to a zone on the plan: a starting point by distance, not knowledge of what they light."""
    from math import dist
    order = sorted(positions, key=lambda n: dist((positions[n][0] * dims[0], positions[n][1] * dims[1]), (zone["x"], zone["y"])))
    return order[:count]
