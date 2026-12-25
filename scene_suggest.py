"""Scene suggestions made by fixed rules (Phase 6, step 6C). Not AI: it runs offline and answers the same way every time.

A scene starts as a *recipe*: a few settings in the operator's words. ``cook`` turns a recipe into lights and effects. The
rules below fill in recipes for the parts of a service; the assistant (scene_assistant.py) and an AI model fill in the
same recipe, so all of them can be edited the same way and pass the same checks (stage_proposals.py). Several scenes in a row
(a lighting sequence), other versions of one scene and small changes in words are in scene_sequences.py.

    {"part", "name", "colours": [first, second] or None (keep), "intensity": % or None (keep), "movement": 0-3,
     "colour_motion": 0-2, "breathing": bool, "fade": seconds, "symmetry": bool, "grouping", "position",
     "keep": {"zone", "colour", "intensity"} or None}
"""
import colorsys
import copy
import re

import fixture_pixels
from stage_proposals import ProposalError, Scene

GROUPINGS = ("All together", "Every other light", "By group")
MOVEMENT = (None, (.05, 12.0), (.12, 18.0), (.28, 22.0))           # cycles a second, depth %: still, slow, medium, lively
COLOUR_MOTION = (None, (.05, 60.0), (.3, 90.0))                    # still, slow, lively
MOVEMENT_WORDS = ("Still", "Slow", "Medium", "Lively")
COLOURS = {"warm": "#ffb070", "amber": "#ff9a30", "gold": "#ffb84a", "white": "#fff2e0", "cool": "#dce8ff", "blue": "#2a50ff",
           "sky": "#30a0ff", "purple": "#6a2bd8", "violet": "#5a2bd8", "lavender": "#b090ff", "magenta": "#ff008c",
           "pink": "#ff5fa8", "red": "#ff1a10", "orange": "#ff7a18", "green": "#20d060", "teal": "#00c8a0"}


def _part(words, takes, intensity, fade, why, movement=0, colour_motion=0, breathing=False, grouping="All together"):
    return {"words": words, "takes": takes, "intensity": intensity, "fade": fade, "why": why, "movement": movement,
            "colour_motion": colour_motion, "breathing": breathing, "grouping": grouping}


# The order matters: the first part whose words appear in a sentence wins.
PARTS = {
    "Conference": _part(("conference", "seminar", "panel discussion", "presentation", "lecture"),
                        (("#f2f0ff", "#dce8ff"), ("#fff2e0", "#30a0ff"), ("#ffe9cf", "#2a50ff")), 85, 3,
                        "Even, near-white light for speakers and cameras, with a calm colour on the other lights", grouping="Every other light"),
    "Special celebration": _part(("special", "celebration", "christmas", "easter", "wedding", "anniversary", "thanksgiving", "new year"),
                                 (("#ffb84a", "#ff1a10"), ("#ffb84a", "#6a2bd8"), ("#ffd9b0", "#20d060")), 95, 2.5,
                                 "Festive gold with a second colour that changes gently", movement=2, colour_motion=1, grouping="Every other light"),
    "Altar call": _part(("altar",), (("#4b2bd0", "#8a5a30"), ("#ffb070", "#5a2bd8"), ("#3a48b8", "#4b2bd0")), 45, 6,
                        "Low, warm and slow, so people can come forward unwatched", breathing=True),
    "Prayer": _part(("prayer", "pray", "quiet", "reflect"), (("#3a48b8", "#4b2bd0"), ("#4b2bd0", "#3a48b8"), ("#8a5a30", "#3a48b8")),
                    35, 6, "Low and still, with a long fade, so nothing pulls attention"),
    "Scripture reading": _part(("scripture", "reading", "bible"), (("#fff2e0", "#ffe6c8"), ("#ffe6c8", "#fff2e0"), ("#f2f0ff", "#fff2e0")),
                               85, 3, "Bright enough to read by, and still"),
    "Sermon": _part(("sermon", "preach", "message", "teaching"), (("#fff2e0", "#ffe9cf"), ("#ffe9cf", "#fff2e0"), ("#f2f0ff", "#fff2e0")),
                    90, 3, "Even, near-white light: skin looks natural and cameras need not correct"),
    "Offering": _part(("offering", "giving", "tithe"), (("#ffb070", "#ffd2a0"), ("#ffd2a0", "#8060d0"), ("#ffb84a", "#ffd2a0")),
                      60, 4, "Warm and friendly, bright enough to move about"),
    "Choir": _part(("choir", "singers"), (("#ffe6c8", "#ffd2a0"), ("#ffd2a0", "#b090ff"), ("#e6f0ff", "#ffe6c8")), 90, 3,
                   "Warm, even light for the singers"),
    "Closing": _part(("closing", "benediction", "dismiss"), (("#ffd9b0", "#ffb84a"), ("#ffb84a", "#5a2bd8"), ("#e6f0ff", "#ffd9b0")),
                     80, 3, "Bright and warm to finish"),
    "Slow praise": _part(("slow praise", "gentle praise"), (("#2a50ff", "#b05090"), ("#6a2bd8", "#ff9a30"), ("#30a0ff", "#6a2bd8")),
                         75, 4, "Glad but unhurried: colour with a slow sway", movement=1, colour_motion=1, grouping="Every other light"),
    "Deep worship": _part(("deep worship", "intimate", "adoration", "soaking"),
                          (("#2a1fb0", "#4b2bd0"), ("#1c3cc8", "#5a2bd8"), ("#5a2bd8", "#8a2f70")), 40, 7,
                          "Dark, deep colour that breathes very slowly, so the room feels close", breathing=True),
    "Worship": _part(("worship", "slow", "ballad", "gentle", "calm"), (("#5a2bd8", "#2a50ff"), ("#2a50ff", "#5a2bd8"), ("#b05090", "#5a2bd8")),
                     60, 5, "Deep colour that breathes slowly", breathing=True),
    "Fast praise": _part(("praise", "fast", "energetic", "upbeat", "joy", "lively"),
                         (("#2040ff", "#ff008c"), ("#ff008c", "#ff9a30"), ("#ff9a30", "#2040ff")), 100, 1.5,
                         "Full light, moving heads and changing colour", movement=3, colour_motion=2, grouping="Every other light"),
}
NEUTRAL = _part((), (("#ffb070", "#ffd2a0"), ("#ffd2a0", "#ffb070"), ("#8060d0", "#ffb070")), 45, 5,
                "No known part of a service in your words: a neutral room to start from")


def shift(colour, turn, pale=0.0):
    h, s, v = colorsys.rgb_to_hsv(*(int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    return "#%02x%02x%02x" % tuple(round(c * 255) for c in colorsys.hsv_to_rgb((h + turn) % 1, max(0, s - pale), v))


def rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def rig_of(app):
    """What the rules may know of a show: names from left to right, groups, and the lights the operator gave each zone."""
    fixtures = list(app.patch.fixtures)
    placed = {n: app.positions[n][0] for n in fixtures if n in app.positions}
    order = sorted(fixtures, key=lambda n: (placed.get(n, 2.0), fixtures.index(n)))
    groups, zones = {}, {}
    for name in order:
        groups.setdefault(app.patch.fixtures[name].group, []).append(name)
    for zone in (getattr(app, "studio_layout", None) or {}).get("zones", []):
        entry = zones.setdefault(zone["kind"], [])
        entry += [n for n in zone["fixtures"] if n in app.patch.fixtures and n not in entry]
    import position_presets
    heads = [n for n in order if {"Pan", "Tilt"} <= set(app.patch.fixtures[n].channels)]
    stored = getattr(app, "movement_limits", {}) or {}
    return {"order": order, "bars": [n for n in order if fixture_pixels.segments(app.patch.fixtures[n].channels)], "groups": groups, "zones": zones, "placed": len(placed),
            "positions": list(app.palettes.get("Position") or {}),
            "room": {n: room_to_move(app.patch.levels[n], position_presets.limits_for(app, n)) for n in heads},
            "unproven": [n for n in heads if n not in app.stage_calibrations and n not in stored]}


EMPTY_RIG = {"order": [], "groups": {}, "zones": {}, "placed": 0, "positions": [], "room": {}, "unproven": []}


def room_to_move(levels, limits):
    """How far (percent of an effect's full reach) a head can swing both ways from where it points now, inside its limits."""
    shares = []
    for axis in ("Pan", "Tilt"):
        low, high = limits[axis]
        at = levels.get(axis, 128) * 257
        shares.append(min(at - low, high - at) / 257 / 127 * 100)
    return max(0.0, min(100.0, *shares))


def _sides(names, symmetry):
    """0 or 1 for each light in turn. With symmetry the pairs from the outside in are alike."""
    n = len(names)
    return {name: (min(i, n - 1 - i) if symmetry else i) % 2 for i, name in enumerate(names)}


def check_recipe(recipe, positions=None):
    """A complete, checked copy of a recipe; raises ProposalError. Every maker of recipes passes here: rules, models, files."""
    known = {"part", "name", "colours", "intensity", "movement", "colour_motion", "breathing", "fade", "symmetry", "grouping",
             "position", "keep"}
    if not isinstance(recipe, dict) or set(recipe) - known:
        raise ProposalError("A scene's settings are damaged")
    r = {"part": "", "name": "Scene", "colours": None, "intensity": None, "movement": 0, "colour_motion": 0, "breathing": False,
         "fade": 3.0, "symmetry": True, "grouping": GROUPINGS[0], "position": None, "keep": None, **copy.deepcopy(recipe)}
    if type(r["movement"]) is not int or not 0 <= r["movement"] < len(MOVEMENT) \
            or type(r["colour_motion"]) is not int or not 0 <= r["colour_motion"] < len(COLOUR_MOTION):
        raise ProposalError("Movement is still, slow, medium or lively")
    if r["grouping"] not in GROUPINGS:
        raise ProposalError("Unknown way of grouping lights")
    colours = r["colours"]
    if colours is not None and (not isinstance(colours, (list, tuple)) or not 1 <= len(colours) <= 2
                                or not all(isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in colours)):
        raise ProposalError("A scene has one or two colours")
    if r["keep"] is not None and (not isinstance(r["keep"], dict) or set(r["keep"]) - {"zone", "colour", "intensity"}):
        raise ProposalError("A scene's settings are damaged")
    if positions is not None and r["position"] is not None and r["position"] not in positions:
        raise ProposalError(f"This show has no position called {r['position']}. Aim and store it first.")
    r["name"] = str(r["name"] or r["part"] or "Scene")[:40]
    return r


def cook(recipe, rig=None, reasons=(), source="rules"):
    """A checked Scene from a recipe; raises ProposalError in the operator's words."""
    rig = {**EMPTY_RIG, **(rig or {})}
    r = check_recipe(recipe, rig["positions"])
    colours = r["colours"]
    parts, still, effects, reasons = [], [], [], [w for w in reasons if not w.startswith(LIMIT_WORDS)]
    fixed, limits_said = [], []
    first, second = (colours[0], colours[-1]) if colours else (None, None)
    if colours and second != first and r["grouping"] != GROUPINGS[0]:
        if r["grouping"] == GROUPINGS[1]:
            sides = _sides(rig["order"], r["symmetry"])
        else:
            sides = {n: i % 2 for i, names in enumerate(rig["groups"].values()) for n in names}
        other = [n for n, side in sides.items() if side]
        if other:
            parts.append({"names": other, "colour": second, "intensity": None})
    if r["keep"]:
        zone = r["keep"].get("zone")
        names = rig["zones"].get(zone) or []
        if not names:
            raise ProposalError(f"No lights are chosen for the {str(zone).lower()} yet. Draw that zone under Zones and tick its lights.")
        parts.append({"names": list(names), "colour": r["keep"].get("colour"), "intensity": r["keep"].get("intensity")})
        still = list(names)
    grouping = "Mirror" if r["symmetry"] else "Sequential"
    if r["movement"]:
        rate, depth = MOVEMENT[r["movement"]]
        depth, fixed, words = fit_movement(depth, rig, still)
        if words:
            limits_said.append(words)
        if depth:
            effects.append({"shape": "Wave", "rate": rate, "depth": depth, "spread": 360.0, "grouping": grouping})
    if r["colour_motion"] and colours:
        rate, depth = COLOUR_MOTION[r["colour_motion"]]
        effects.append({"shape": "Color Wave", "rate": rate, "depth": depth, "spread": 360.0, "grouping": grouping,
                        "colors": (rgb(first), rgb(second if second != first else shift(first, .08))),
                        **({"pixels": True} if rig.get("bars") else {})})
    if r["breathing"]:
        effects.append({"shape": "Pulse", "rate": .07, "depth": 20.0, "spread": 0.0})
    intensity = r["intensity"]
    look = {"name": str(r.get("name") or r["part"] or "Scene")[:40], "colour": first,
            "intensity": float(intensity) if type(intensity) in (int, float) else intensity, "position": r["position"],
            "effect": None, "rate": 0.0, "depth": 0.0, "fade": r["fade"], "note": ""}
    return Scene(look, effects, [*reasons[:7], *limits_said], source, parts, still, list(rig["order"]), r, fixed).checked()


LIMIT_WORDS = "Movement limit: "


def fit_movement(depth, rig, still=()):
    """(depth, heads that must not move, words): movement kept inside what each head may do.

    The reach is the same for all heads, so that they stay together: the smallest room among those that can move at all."""
    room = {n: share for n, share in rig["room"].items() if n not in still}
    if not room:
        return depth, [], ""
    able = {n: share for n, share in room.items() if share >= LEAST_ROOM}
    fixed = [n for n in room if n not in able]
    if not able:
        return 0.0, fixed, LIMIT_WORDS + "no head has room to move from where it points, so the heads stand still"
    fitted, words = min(depth, *able.values()), []
    unproven = [n for n in rig["unproven"] if n in able]
    if unproven and fitted > UNPROVEN:
        fitted = UNPROVEN
        words.append(f"{len(unproven)} heads have no calibration or limits stored, so the swing is kept small")
    elif fitted < depth:
        words.append("the swing is smaller, to stay inside the limits stored for the heads")
    if fixed:
        words.append(f"{len(fixed)} heads stand still, because they point at the edge of their range")
    return round(fitted, 1), fixed, LIMIT_WORDS + "; ".join(words) if words else ""


LEAST_ROOM, UNPROVEN = 3.0, 12.0          # percent of an effect's full reach


def edit(scene, rig, **changes):
    """The same scene with other settings."""
    return cook({**scene.recipe, **changes}, rig, scene.reasons, scene.source)


def recipes_for(part, name=None):
    """Three starting recipes for a part of the service."""
    base = PARTS.get(part, NEUTRAL)
    label = name or part or "Scene"
    return [{"part": part if part in PARTS else "", "name": f"{label[:36]} {i + 1}", "colours": list(take),
             "intensity": float(base["intensity"]), "movement": base["movement"], "colour_motion": base["colour_motion"],
             "breathing": base["breathing"], "fade": float(base["fade"]), "symmetry": True, "grouping": base["grouping"],
             "position": None, "keep": None} for i, take in enumerate(base["takes"])]


def generate(part, rig=None):
    """Three editable scenes for one part of a service."""
    if part not in PARTS:
        raise ValueError("Choose a part of the service")
    return [cook(recipe, rig, [PARTS[part]["why"]]) for recipe in recipes_for(part)]


def suggest(brief, positions=(), rig=None):
    """Three editable scenes for a sentence, by the rules of scene_assistant.py."""
    from scene_assistant import by_rules
    rig = {**(rig or EMPTY_RIG)}
    rig["positions"] = list(positions) or rig["positions"]
    return by_rules(brief, rig)
