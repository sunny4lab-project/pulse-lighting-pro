"""Saved stage views (Figma Visualizer "Saved views"). Pure data, no Tk.

A view stores how the stage is looked at: camera mode, orbit, zoom, pan offset
and which layers are hidden. It never stores levels or output state, so
recalling a view cannot change what the fixtures do.
"""
import math

import stage3d

MAX_VIEWS = 12
VIEW_MODES = ("3D", "Top", "Front")
# Camera positions every show has, seen from the room (not stored; Save view keeps your own).
STANDARD_VIEWS = tuple({"name": name, "mode": mode, "orbit": [yaw, pitch], "zoom": zoom, "offset": [0.0, 0.0]}
                       for name, mode, yaw, pitch, zoom in (
                           ("Main stage", "3D", *stage3d.DEFAULT_ORBIT, 1.0), ("House left", "3D", 38.0, 18.0, 1.0),
                           ("House right", "3D", -38.0, 18.0, 1.0), ("Balcony", "3D", 0.0, 38.0, 1.0),
                           ("Close", "3D", 0.0, 9.0, 1.45), ("Side", "3D", 88.0, 12.0, 1.0),
                           ("Top plan", "Top", 0.0, 16.0, 1.0), ("Front", "Front", 0.0, 16.0, 1.0)))
MODE_LABELS = {"3D": "Perspective", "Top": "Top plan", "Front": "Front elevation"}


def _number(value, low, high, label):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"Saved view {label} is out of range")
    return float(value)


def _name(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 40 or not value.isprintable():
        raise ValueError("Saved view names must be 1–40 printable characters")
    return value.strip()


def validate_view(view):
    if not isinstance(view, dict):
        raise ValueError("Invalid saved view")
    mode = view.get("mode")
    if mode not in VIEW_MODES:
        raise ValueError("Saved view mode must be Perspective, Top or Front")
    orbit = view.get("orbit", list(stage3d.DEFAULT_ORBIT))
    offset = view.get("offset", [0, 0])
    if not isinstance(orbit, (list, tuple)) or len(orbit) != 2:
        raise ValueError("Invalid saved view orbit")
    if not isinstance(offset, (list, tuple)) or len(offset) != 2:
        raise ValueError("Invalid saved view offset")
    hidden = view.get("hidden", [])
    if (not isinstance(hidden, list) or len(hidden) > 256
            or any(not isinstance(g, str) or not 1 <= len(g) <= 60 for g in hidden)):
        raise ValueError("Invalid hidden layers in saved view")
    yaw, pitch = stage3d.clamp_orbit(_number(orbit[0], -3600, 3600, "yaw"),
                                     _number(orbit[1], -360, 360, "pitch"))
    return {
        "name": _name(view.get("name")),
        "mode": mode,
        "orbit": [yaw, pitch],
        "zoom": _number(view.get("zoom", 1.0), .5, 4, "zoom"),
        "offset": [_number(offset[0], -10000, 10000, "offset"), _number(offset[1], -10000, 10000, "offset")],
        "hidden": sorted(set(hidden)),
        "room": bool(view.get("room", True)),
        "beams": bool(view.get("beams", True)),
    }


def validate_views(views):
    if not isinstance(views, list) or len(views) > MAX_VIEWS:
        raise ValueError(f"A show can keep at most {MAX_VIEWS} saved views")
    result = [validate_view(view) for view in views]
    names = [view["name"].casefold() for view in result]
    if len(names) != len(set(names)):
        raise ValueError("Saved view names must be unique")
    return result


def capture(name, mode, orbit, zoom, offset, hidden, room=True, beams=True):
    return validate_view({"name": name, "mode": mode, "orbit": list(orbit), "zoom": zoom,
                          "offset": list(offset), "hidden": sorted(hidden), "room": room, "beams": beams})


def render_state(view):
    """The per-canvas override tuple the stage renderer understands."""
    return (view["mode"], (tuple(view["orbit"]), view["zoom"], tuple(view["offset"])),
            frozenset(view["hidden"]), view["room"], view["beams"])


def caption(view):
    hidden = len(view["hidden"])
    extra = f" · {hidden} layer{'s' if hidden != 1 else ''} hidden" if hidden else ""
    return MODE_LABELS[view["mode"]] + extra


def upsert(views, view):
    """Replace a view of the same name, or append; enforces the limit."""
    others = [v for v in views if v["name"].casefold() != view["name"].casefold()]
    replaced = len(others) != len(views)
    if not replaced and len(views) >= MAX_VIEWS:
        raise ValueError(f"A show can keep at most {MAX_VIEWS} saved views")
    if replaced:
        return [view if v["name"].casefold() == view["name"].casefold() else v for v in views]
    return [*views, view]
