"""Lighting sequences, other versions of a scene, and small changes in words (Phase 6). Fixed rules, NOT artificial intelligence.

  sequence   a part of a service as several scenes in a row, each with a time to stand;
  vary       another version of ONE side of a scene (colours, movement or brightness); everything else stays as it is;
  adjust     "a bit warmer, slower": known words change the scene, and it says which words it used.
All of them only change recipes (scene_suggest.py), so every result passes the same checks as a first suggestion.
"""
import colorsys
import re

from scene_suggest import COLOURS, GROUPINGS, PARTS, cook, edit, recipes_for, shift
from stage_proposals import ProposalError

# (name of the step, share of the part's brightness, seconds it stands, changes)
STILL = (("Begin", .7, 20, {}), ("Settle", 1.0, 60, {}), ("End", .75, 20, {}))
FLOWING = (("Begin", .6, 20, {"movement": 0, "colour_motion": 0}), ("Rise", .85, 30, {}), ("Full", 1.15, 30, {"swap": True}),
           ("Rest", .55, 20, {"movement": 0, "colour_motion": 0, "breathing": True}))
LIVELY = (("Opening", .8, 12, {"movement": 1, "colour_motion": 1}), ("Verse", .7, 24, {"movement": 2, "colour_motion": 1}),
          ("Chorus", 1.0, 24, {}), ("Break", .45, 12, {"movement": 0, "colour_motion": 0, "breathing": True}),
          ("Last chorus", 1.0, 24, {"swap": True}))
SHAPE = {"Fast praise": LIVELY, "Special celebration": LIVELY, "Slow praise": FLOWING, "Worship": FLOWING, "Deep worship": FLOWING,
         "Altar call": FLOWING}
WHY = {"Begin": "Comes up gently", "Settle": "The level for most of this part", "End": "Steps down, ready for what follows",
       "Rise": "Grows with the song", "Full": "The strongest moment, with the colours exchanged", "Rest": "Falls back to calm",
       "Opening": "Starts with energy but leaves room to grow", "Verse": "Lower, so the chorus stands out", "Chorus": "Everything the part has",
       "Break": "Dark and still for contrast", "Last chorus": "Full again, with the colours exchanged"}
ASPECTS = ("Colours", "Movement", "Brightness")
WHITES = ("#fff2e0", "#ffe9cf", "#f2f0ff", "#ffe0bd")


def sequence(scene, rig):
    """[(scene, seconds it stands)] built from one scene; its part decides the shape. Raises ProposalError."""
    recipe, steps = scene.recipe, []
    base = 60.0 if recipe["intensity"] is None else recipe["intensity"]
    for name, share, seconds, changes in SHAPE.get(recipe["part"], STILL):
        changes = dict(changes)
        colours = recipe["colours"]
        if changes.pop("swap", False) and colours:
            colours = [colours[-1], colours[0]]
        for key in ("movement", "colour_motion"):             # never livelier than the scene the operator chose
            if key in changes:
                changes[key] = min(changes[key], recipe[key])
        title = re.sub(r" \d$", "", recipe["name"])
        made = {**recipe, **changes, "colours": colours, "intensity": round(max(5.0, min(100.0, base * share))),
                "name": f"{title[:38 - len(name)]}: {name}"}
        steps.append((cook(made, rig, [WHY[name]], scene.source), seconds))
    return steps


# ----- colour harmony ---------------------------------------------------------------------------------------------------

def _hsv(colour):
    return colorsys.rgb_to_hsv(*(int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)))


def nearly_white(colour):
    return _hsv(colour)[1] < .35


def relation(one, two):
    """How two colours stand to each other, in words. By their distance on the colour circle."""
    if nearly_white(one) or nearly_white(two):
        return "white with a colour" if nearly_white(one) != nearly_white(two) else "two whites"
    apart = abs(_hsv(one)[0] - _hsv(two)[0])
    apart = min(apart, 1 - apart) * 360
    if apart < 12:
        return "one colour in two shades"
    if apart <= 65:
        return "neighbours: calm together"
    if apart >= 150:
        return "opposites: strong contrast, and white-grey where they mix"
    return "far apart: lively"


def _colour_versions(recipe):
    first = (recipe["colours"] or [WHITES[0]])[0]
    if nearly_white(first):
        return [([w], "another white, still natural on skin") for w in WHITES if w != first]
    own = [list(t) for t in PARTS.get(recipe["part"], {"takes": ()})["takes"] if list(t) != recipe["colours"]]
    result = [(t, "another pair for this part of the service") for t in own]
    for turn, pale, why in ((.09, 0, "a neighbouring colour beside the first"), (-.09, 0, "the neighbour on the other side"),
                            (.5, .25, "the opposite colour, softened, for contrast"), (0, .45, "one colour in two shades")):
        result.append(([first, shift(first, turn, pale)], why))
    return [r for r in result if r[0] != recipe["colours"]]


def vary(scene, rig, aspect, turn=0):
    """The same scene with only ``aspect`` made again; ``turn`` 0, 1, 2 ... gives the next version each time."""
    recipe = scene.recipe
    if aspect == "Colours":
        versions = _colour_versions(recipe)
        colours, why = versions[turn % len(versions)]
        changes = {"colours": colours}
        if len(colours) == 2 and recipe["grouping"] == GROUPINGS[0] and not recipe["keep"]:
            changes["grouping"] = GROUPINGS[1]
        why = f"New colours: {why}"
    elif aspect == "Movement":
        speaking = PARTS.get(recipe["part"], {}).get("movement") == 0 and not PARTS[recipe["part"]]["breathing"]
        choices = [(0, 0, False), (0, 0, True)] if speaking else [(1, 1, False), (0, 1, True), (2, 1, False), (0, 0, True), (3, 2, False),
                                                                    (0, 0, False)]
        now = recipe["movement"], recipe["colour_motion"], recipe["breathing"]
        choices = [c for c in choices if c != now]
        movement, motion, breathing = choices[turn % len(choices)]
        changes = {"movement": movement, "colour_motion": motion, "breathing": breathing}
        why = "New movement: " + (("still", "a slow sway", "a medium sway", "lively")[movement]
                                  + (", colours change" if motion else "") + (", brightness breathes" if breathing else ""))
    elif aspect == "Brightness":
        base = 60.0 if recipe["intensity"] is None else recipe["intensity"]
        levels = [float(round(max(5, min(100, base * k)) / 5) * 5) for k in (.75, 1.25, .55, 1.5)]
        levels = [v for v in dict.fromkeys(levels) if v != base]
        changes = {"intensity": levels[turn % len(levels)]}
        why = f"New brightness: {changes['intensity']:g} %"
    else:
        raise ProposalError("Choose colours, movement or brightness")
    return cook({**recipe, **changes}, rig, [*[r for r in scene.reasons if not r.startswith("New ")], why], scene.source)


# ----- a change in words ------------------------------------------------------------------------------------------------

def _mix(colour, other, share):
    one, two = ([int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (colour, other))
    return "#%02x%02x%02x" % tuple(round(a + (b - a) * share) for a, b in zip(one, two))


KNOWN = "warmer, cooler, brighter, dimmer, slower, faster, still, longer or shorter fade, softer, deeper, or a colour"


def adjust(scene, words, rig):
    """The scene after "a bit warmer and slower". Raises ProposalError when no word is known."""
    text, recipe, said = " ".join(str(words).lower().split())[:200], scene.recipe, []
    has = lambda pattern: re.search(rf"\b(?:{pattern})\b", text)
    much = 1.6 if has("much|lot|far") else .6 if has("bit|little|slightly|touch") else 1.0
    changes, colours = {}, list(recipe["colours"] or [])
    level = 60.0 if recipe["intensity"] is None else recipe["intensity"]
    if has("fade") and has("longer|slower|softer"):
        changes["fade"], _ = min(60.0, round(recipe["fade"] * (1 + .6 * much) + .5, 1)), said.append("longer fade")
        text = re.sub(r"\b(longer|slower|softer)\b", "", text)
    elif has("fade") and has("shorter|faster|quicker"):
        changes["fade"], _ = max(0.0, round(recipe["fade"] / (1 + .6 * much), 1)), said.append("shorter fade")
        text = re.sub(r"\b(shorter|faster|quicker)\b", "", text)
    if has("brighter|lighter|more light"):
        changes["intensity"], _ = min(100.0, round(level + 20 * much)), said.append("brighter")
    elif has("dimmer|darker|lower|less light"):
        changes["intensity"], _ = max(5.0, round(level - 20 * much)), said.append("dimmer")
    if has("still|no movement|stop moving"):
        changes.update(movement=0, colour_motion=0)
        said.append("still")
    elif has("slower|calmer|less movement|gentler"):
        changes.update(movement=max(0, recipe["movement"] - 1), colour_motion=max(0, recipe["colour_motion"] - 1))
        said.append("slower")
    elif has("faster|livelier|more movement|more energy"):
        changes.update(movement=min(3, recipe["movement"] + 1), colour_motion=min(2, recipe["colour_motion"] + 1))
        said.append("livelier")
    toward = [(p, c, w) for p, c, w in (("warmer", "#ff9a40", "warmer"), ("cooler|colder", "#4a7dff", "cooler"),
                                        ("softer|paler", "#fff2e0", "paler")) if has(p)]
    toward += [(w, c, "more " + w) for w, c in COLOURS.items() if has(w)]
    if toward:
        colours = colours or ["#fff2e0"]
        for _pattern, colour, label in toward[:2]:
            share = min(.8, .3 * much if not label.startswith("more ") else .5 * much)
            colours = [_mix(c, colour, share) for c in colours]
            said.append(label)
    if has("deeper|richer"):
        colours = [_deeper(c, .35 * much) for c in colours or ["#fff2e0"]]
        said.append("deeper")
    if colours and colours != recipe["colours"]:
        changes["colours"] = colours
    if not said:
        raise ProposalError(f"The word rules know: {KNOWN}. For anything else use the settings, or ask Claude.")
    made = edit(scene, rig, **changes)
    made.reasons.append("Changed: " + ", ".join(said))
    return made


def _deeper(colour, share):
    h, s, v = _hsv(colour)
    return "#%02x%02x%02x" % tuple(round(c * 255) for c in colorsys.hsv_to_rgb(h, min(1, s + (1 - s) * share), v))


__all__ = ["sequence", "vary", "adjust", "relation", "recipes_for", "ASPECTS"]
