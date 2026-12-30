"""What each group of lights is for, so that a designed show keeps faces lit while the rest makes colour. Plain rules, no Tk.

  front   light on people: near white, never part of an effect;
  colour  colour, brightness and movement;
  alone   never touched by a suggestion: such lights are not even in its cues, so they stay as they are when it plays.

A person's choice for a group (kept with the show) wins. Without one a group that the automatic must protect is left alone, and a group of lights
that cannot move is front light when its own name says so ("Key lights", "Front wash"). That is a guess from a word, and it is shown as one.
"""
import re

ROLES = ("front", "colour", "alone")
WORDS = {"front": "Light on people", "colour": "Colour and movement", "alone": "Leave alone"}
_FRONT = re.compile(r"\b(front|face|faces|key|foh|fresnels?|pulpit|(?:stage|theat(?:er|re)) (?:lights?|spots?|spotlights?))\b", re.I)


def groups(app):
    """{group: [lights]} by the first group of each light, as in the patch."""
    found = {}
    for name, fixture in app.patch.fixtures.items():
        found.setdefault(fixture.group, []).append(name)
    return found


def _protected(app):
    deck = getattr(app, "music", None)
    return deck.protected() if deck is not None else set()


def by_group(app):
    """[(group, lights, role, why)]; ``why`` is "chosen", "protected", "name" or ""."""
    chosen = (getattr(app, "studio_layout", None) or {}).get("roles", {})
    protected, rows = _protected(app), []
    for group, names in groups(app).items():
        if group in chosen:
            rows.append((group, names, chosen[group], "chosen"))
        elif all(n in protected for n in names):
            rows.append((group, names, "alone", "protected"))
        elif _FRONT.search(group) and not any("Pan" in app.patch.fixtures[n].channels for n in names):
            rows.append((group, names, "front", "name"))
        else:
            rows.append((group, names, "colour", ""))
    return rows


def of(app):
    """{"front": {names}, "colour": {names}, "alone": {names}}. A protected light is always left alone, whatever its group is for."""
    result, protected = {role: set() for role in ROLES}, _protected(app)
    for _group, names, role, _why in by_group(app):
        for name in names:
            result["alone" if name in protected else role].add(name)
    return result
