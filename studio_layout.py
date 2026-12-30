"""What the Stage Studio remembers inside a show (Phase 6, step 6A). Plain data, no Tk.

    {"photos": [{"name", "view", "path", "size", "bend", "corners", "heights", "items", "tally"}],
                                                 marks in pixels of the straightened photo; the photo itself stays a file
     "sizes": "estimated" or "measured",         whether the operator measured the stage; every place found rests on it
     "places": {fixture: {"basis", "error"}},    how the place of a light on the plan is known (studio_structures.py)
     "structures": [...], "viewpoints": [{"name", "orbit", "zoom", "flat"}], "scenes": [kept recipes],
     "zones":  [{"name", "kind", "x", "y", "width", "depth", "height", "fixtures"}],   metres on the stage plan
     "angles": {fixture: [degrees at Zoom 0, degrees at Zoom full]},           from the fixture's manual, typed in
     "lengths": {LED bar: metres},                                             typed in; a bar without one is drawn 1 m long
     "render": {"haze", "air", "room", "quality", "engine"}}

It is stored under the show's "stage" section, which older versions read past, so a show stays usable everywhere. Damaged
studio data is dropped with a note; it can never stop a show from opening. Nothing here holds DMX values.
"""
import math

import studio_structures
from photo_stage import PhotoError, PhotoStage

VIEWS = ("Front", "Left side", "Right side", "Rear", "Elevated")
KINDS = ("Pulpit", "Choir", "Musicians", "Altar", "Worship leader", "Congregation", "Screen", "Platform", "Other")
# Where the middle of the light should be for a person there, metres above that floor.
FACE_HEIGHT = {"Pulpit": 1.6, "Choir": 1.6, "Musicians": 1.3, "Altar": 1.2, "Worship leader": 1.6, "Congregation": 1.2,
               "Screen": 2.5, "Platform": 0.0, "Other": 1.5}
MOST = {"photos": 12, "zones": 24, "structures": studio_structures.MOST, "viewpoints": 12, "scenes": 40}
QUALITIES = ("Automatic", "Fast", "Balanced", "Best")
AIRS = ("Even haze", "Drifting haze", "Low fog")
ENGINES = ("Automatic", "Processor only")
FLAT = (None, "Top", "Front")
LINKS = ("assumed", "confirmed")            # how a light in a photo came to its fixture: a guess, or the operator identified it
ITEMS = 80
LENGTHS = (.1, 6)                          # metres an LED bar can be long
DESIGNS = ("By hand", "Suggestions", "With Claude")      # what the studio offers; nothing already made depends on it


def empty():
    return {"photos": [], "zones": [], "angles": {}, "lengths": {}, "sizes": studio_structures.ESTIMATED, "places": {}, "structures": [],
            "viewpoints": [], "scenes": [], "roles": {}, "taught": {}, "design": DESIGNS[1],
            "render": {"haze": .35, "air": AIRS[0], "room": .08, "quality": "Automatic", "engine": ENGINES[0]}}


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
    import photo_lens
    items = [check_item(i) for i in item.get("items", [])]
    if len(items) > ITEMS:
        raise ValueError(f"At most {ITEMS} items in one photo")
    tally = {_text(source, "Finder", 60): {k: int(_number(counts.get(k, 0), 0, 1e6, "Count")) for k in ("found", "removed", "renamed")}
             for source, counts in list(item.get("tally", {}).items())[:12]}
    import re
    asked = str(item.get("asked", ""))
    return {**({"asked": asked} if re.fullmatch("[0-9a-f]{64}", asked) else {}), "bend": _number(item.get("bend", 0.0), *photo_lens.LIMITS, "Lens bend"), "items": items, "tally": tally, "name": _text(item["name"], "Photo name"), "view": item["view"], "path": _text(item["path"], "Photo path", 1024),
            "size": size, "corners": corners, "heights": heights}


def check_item(item):
    """Something found in a photo, or marked by the operator."""
    result = {"kind": _text(item["kind"], "Kind"), "x": _number(item["x"], -20000, 40000, "Mark"),
              "y": _number(item["y"], -20000, 40000, "Mark"), "confidence": _number(item.get("confidence", 1), 0, 1, "Confidence"),
              "source": _text(item.get("source", "you"), "Source", 60), "checked": bool(item.get("checked")),
              "why": str(item.get("why", ""))[:160], "library": str(item.get("library", ""))[:120]}
    if item.get("renamed"):
        result["renamed"] = True
    for key in ("box", "line"):
        if item.get(key):
            result[key] = [_number(v, -20000, 40000, "Mark") for v in item[key]]
            if len(result[key]) != 4:
                raise ValueError("Damaged mark")
    if item.get("fixture"):
        result["fixture"] = _text(item["fixture"], "Fixture", 200)
        result["linked"] = item.get("linked") if item.get("linked") in LINKS else LINKS[0]
    return result


def check_viewpoint(item):
    orbit = [_number(v, -360, 360, "Viewpoint") for v in _pair(item["orbit"])]
    if item.get("flat") not in FLAT:
        raise ValueError("Unknown view")
    return {"name": _text(item["name"], "Viewpoint name", 24), "orbit": orbit, "zoom": _number(item["zoom"], .2, 8, "Zoom"),
            "flat": item.get("flat")}


def check_kept(item):
    """A kept scene: its recipe is checked the same way as a new suggestion, when the show opens and again when it is used."""
    from scene_suggest import check_recipe
    return {"recipe": check_recipe(item["recipe"]), "why": [str(w)[:160] for w in item.get("why", [])][:8],
            "source": _text(item.get("source", "rules"), "Source", 60)}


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
        for photo in result["photos"]:
            for item in photo["items"]:
                if item.get("fixture") not in fixtures:         # taken out of the patch: the light in the photo stays
                    item.pop("fixture", None), item.pop("linked", None)
        result["design"] = data.get("design") if data.get("design") in DESIGNS else DESIGNS[1]
        result["structures"] = [studio_structures.checked(i, dims) for i in data.get("structures", [])]
        result["viewpoints"] = [check_viewpoint(v) for v in data.get("viewpoints", [])]
        for item in data.get("scenes", []):
            try:
                result["scenes"].append(check_kept(item))
            except (ValueError, KeyError, TypeError):           # one damaged scene does not cost the marks and zones
                continue
        import light_roles
        import stage_teach
        result["taught"] = stage_teach.check(data.get("taught", {}), fixtures)
        roles = data.get("roles", {})
        result["roles"] = {g: r for g, r in list(roles.items())[:500] if isinstance(g, str) and r in light_roles.ROLES} if isinstance(roles, dict) else {}
        bases = (studio_structures.ESTIMATED, studio_structures.MEASURED)
        result["sizes"] = data.get("sizes") if data.get("sizes") in bases else bases[0]
        result["places"] = {n: {"basis": p["basis"] if p["basis"] in bases else bases[0], "error": _number(p["error"], 0, 100, "Error")}
                            for n, p in data.get("places", {}).items() if n in fixtures}
        for key in ("photos", "zones", "structures", "viewpoints"):
            names = [item["name"].casefold() for item in result[key]]
            if len(names) != len(set(names)):
                raise ValueError(f"Two {key} have the same name")
        result["angles"] = {n: [_number(a, 1, 90, "Beam angle") for a in _pair(v)] for n, v in data.get("angles", {}).items() if n in fixtures}
        result["lengths"] = {n: _number(v, *LENGTHS, "Length of a bar") for n, v in data.get("lengths", {}).items() if n in fixtures}
        render = {**result["render"], **data.get("render", {})}
        for key, words in (("quality", QUALITIES), ("air", AIRS), ("engine", ENGINES)):
            if render[key] not in words:
                raise ValueError(f"Unknown {key}")
        result["render"] = {"haze": _number(render["haze"], 0, 1, "Haze"), "room": _number(render["room"], 0, 1, "Room light"),
                            **{key: render[key] for key in ("quality", "air", "engine")}}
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
        for item in data.get("structures", []):
            for end in ("from", "to"):
                item[end] = [min(max(v, low), high + more) for v, low, high, more in zip(item[end], (-10, -20, 0), dims, (10, 10, 0))]
        return validate(data, dims, fixtures)
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def rename(data, old, new):
    """Follow a fixture that got a new name."""
    rename_all(data, {old: new})


def rename_all(data, names):
    """Follow fixtures that got new names: {old: new}."""
    if data:
        for part in ("angles", "lengths", "places", "taught"):
            data[part] = {names.get(n, n): v for n, v in data.get(part, {}).items()}
        for photo in data["photos"]:
            for item in photo["items"]:
                if item.get("fixture") in names:
                    item["fixture"] = names[item["fixture"]]
        for zone in data["zones"]:
            zone["fixtures"] = [names.get(n, n) for n in zone["fixtures"]]


def read(stage, dims, fixtures):
    """From a show's "stage" section. Damaged data gives an empty studio, never an error."""
    try:
        return validate(stage["studio"], dims, fixtures) if "studio" in stage else empty()
    except ValueError:
        return empty()


def load(path, dims, fixtures):
    from show_project import read_file
    data = read_file(path)
    stage = data.get("stage") if isinstance(data, dict) else None
    return read(stage, dims, fixtures) if isinstance(stage, dict) else empty()


def is_empty(data):
    return not data or not any(data.get(part) for part in ("photos", "zones", "angles", "lengths", "structures", "viewpoints", "scenes", "places", "roles", "taught"))


def measured(photo, dims):
    """The PhotoStage of a stored photo, or None until it has four corners and two heights that fit."""
    if len(photo["corners"]) != 4 or len(photo["heights"]) < 2:
        return None
    try:
        return PhotoStage(photo["size"], photo["corners"], dims, photo["heights"])
    except PhotoError:
        return None


def confidence_words(photo):
    """{finder: "8 found, 1 wrong, 2 missed"} for a photo the operator corrected: how good the finder was HERE.

    What the operator removed or renamed was wrong; what the operator had to add was missed."""
    added = sum(i["source"] == "you" for i in photo["items"])
    result = {}
    for source, n in photo["tally"].items():
        wrong = n["removed"] + n["renamed"]
        result[source] = f"{n['found']} found, {wrong} wrong, {added} added by you"
    return result


def nearest_lights(zone, positions, dims, count=2):
    """The lights that hang closest to a zone on the plan: a starting point by distance, not knowledge of what they light."""
    from math import dist
    order = sorted(positions, key=lambda n: dist((positions[n][0] * dims[0], positions[n][1] * dims[1]), (zone["x"], zone["y"])))
    return order[:count]
