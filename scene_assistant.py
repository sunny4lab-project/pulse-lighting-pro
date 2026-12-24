"""Requests in ordinary words (Phase 6, step 6D): "Keep the pastor illuminated while dimming the rest of the stage."

``by_rules`` looks for known words. It is a word list with fixed answers, NOT artificial intelligence: it does not understand
a sentence, it runs offline, and it says which words it used. ``studio_ai.scenes`` sends the same request to an AI model, only
when the operator turned that on. Both fill in recipes (scene_suggest.py) and neither touches the running show.
"""
import re

from scene_suggest import COLOURS, GROUPINGS, NEUTRAL, PARTS, cook, recipes_for, shift
from stage_proposals import ProposalError

METHOD = "Word rules (not AI)"
STILL = re.compile(r"\b(still|static|no (?:movement|moving|motion|effects?)|without (?:movement|motion))\b")
MOVING = re.compile(r"\b(moving|movement|sweep(?:ing)?|motion|sequence|chase)\b")
LOW = re.compile(r"\b(dim|dark|darker|low|subtle|soft)\b")
FULL = re.compile(r"\b(bright|brighter|full)\b")
CAMERA = re.compile(r"\b(camera|broadcast|stream(?:ing)?|video|livestream)\b")
KEEP = re.compile(r"\b(keep|leave|hold|illuminat\w*|spotlight|only)\b")
REST = re.compile(r"\b(rest|everything else|others?|remaining|background|around)\b")
CAMERA_WHITE, WARM_CAMERA = ("#fff2e0", "#ffe9cf", "#f2f0ff"), ("#ffe0bd", "#ffe9d2", "#ffd6a8")
PEOPLE = (("Pulpit", r"pastor|preacher|pulpit|speaker|minister|bishop"), ("Choir", r"choir|singers"),
          ("Worship leader", r"worship leader|lead singer|vocalist"),
          ("Musicians", r"band|musicians?|drums?|drummer|guitar\w*|keyboard\w*|piano"), ("Altar", r"altar"),
          ("Congregation", r"congregation|audience|house lights?"))


def _has(words, text):
    return any(re.search(rf"\b{re.escape(w)}", text) for w in words)


def _person(text):
    return next((kind for kind, words in PEOPLE if re.search(rf"\b(?:{words})\b", text)), None)


def by_rules(request, rig):
    """Three scenes and why. Raises ValueError (ProposalError) with what to do when the request cannot be met."""
    text = " ".join(str(request).lower().split())[:400]
    if not text:
        raise ValueError("Say what the scene is for, such as: slow worship, deep blue, heads still")
    who = _person(text)
    keeping = who and KEEP.search(text) and (REST.search(text) or re.search(r"\bdim", text))
    part = next((p for p, d in PARTS.items() if _has(d["words"], text)), None)
    if part == "Choir" and keeping:
        part = None
    if part == "Worship" and _has(PARTS["Fast praise"]["words"], text) and "slow" not in text:
        part = "Fast praise"
    label = part or ("Keep " + who.lower() if keeping else str(request).strip().split(",")[0][:30].strip().capitalize() or "Scene")
    base = PARTS.get(part, NEUTRAL)
    recipes, reasons = recipes_for(part, label), [base["why"]]

    if keeping:
        levels = (15, 30, 5)
        lit = "#fff2e0"
        for recipe, rest in zip(recipes, levels):
            recipe.update(keep={"zone": who, "colour": lit, "intensity": 95.0}, intensity=float(rest), movement=0,
                          colour_motion=0, breathing=False, fade=3.0, grouping=GROUPINGS[0], name=f"{label} · rest {rest} %")
            if part is None:
                recipe["colours"] = None                      # only the brightness of the rest changes
        reasons = [f"The lights chosen for the {who.lower()} stay near white at 95 %", "The rest is dimmed; nothing moves"]

    found = sorted((m.start(), value, word) for word, value in COLOURS.items() for m in [re.search(rf"\b{word}\b", text)] if m)
    asked = [value for _at, value, _word in found]
    if asked:
        one, two = asked[0], asked[1] if len(asked) > 1 else shift(asked[0], .06)
        takes = ((one, two), (two, one), (shift(one, -.03, .15), shift(two, .03, .15)))
        for recipe, take in zip(recipes, takes):
            recipe["colours"] = list(take)
            if len(asked) > 1 and recipe["grouping"] == GROUPINGS[0]:
                recipe["grouping"] = GROUPINGS[1]
        reasons.append("Colours from your words: " + " and ".join(w for _a, _v, w in found[:2]))
    if CAMERA.search(text):
        warm = re.search(r"\b(warm|amber|gold)\b", text)
        for recipe, colour in zip(recipes, WARM_CAMERA if warm else CAMERA_WHITE):
            recipe.update(colours=[colour], movement=0, colour_motion=0, breathing=False,
                          intensity=min(90.0, recipe["intensity"] or 90.0), grouping=GROUPINGS[0])
        if asked:
            reasons = [r for r in reasons if not r.startswith("Colours from")]
        reasons.append(("Warm white" if warm else "Near white") + " that keeps skin natural on camera; nothing moves or changes; not at full")
    if not keeping and not CAMERA.search(text):
        if LOW.search(text):
            for recipe in recipes:
                recipe["intensity"] = max(15.0, round(recipe["intensity"] * .55))
            reasons.append("Dimmer, as you asked")
        elif FULL.search(text):
            for recipe in recipes:
                recipe["intensity"] = 100.0
            reasons.append("Full, as you asked")
        if STILL.search(text):
            for recipe in recipes:
                recipe["movement"] = 0
            reasons.append("Heads stand still, as you asked")
        elif MOVING.search(text) and not recipes[0]["movement"]:
            for recipe in recipes:
                recipe["movement"] = 1
            reasons.append("Slow movement, as you asked")
        elif not recipes[0]["movement"]:
            reasons.append("The heads stand still")
    seconds = re.search(r"\b(\d{1,2}(?:\.\d)?)[- ]?(?:s|sec|seconds?)\b", text)
    if seconds:
        for recipe in recipes:
            recipe["fade"] = min(60.0, float(seconds.group(1)))
        reasons.append(f"Fades over {seconds.group(1)} seconds, as you asked")
    position = next((n for n in rig["positions"] if re.search(rf"\b{re.escape(n.lower())}\b", text)), None)
    if position:
        for recipe in recipes:
            recipe["position"] = position
        reasons.append(f"Aimed with this show's own position {position}")
    return [cook(recipe, rig, reasons) for recipe in recipes]


__all__ = ["METHOD", "by_rules", "ProposalError"]
