"""Scene suggestions from a short description (Phase 6). Rules, not a language model: it runs offline and answers the same way
every time. A model can be added later behind the same door: it would return the same ``Scene`` data and pass the same checks.

    suggest("slow worship, deep blue, heads still") -> [Scene, Scene, Scene]   (three takes on one mood)
"""
import colorsys
import re

from stage_proposals import Scene

COLOURS = {"warm": "#ffb070", "amber": "#ff9a30", "gold": "#ffb84a", "white": "#fff2e0", "blue": "#2a50ff", "sky": "#30a0ff",
           "purple": "#6a2bd8", "violet": "#5a2bd8", "lavender": "#b090ff", "magenta": "#ff008c", "pink": "#ff5fa8",
           "red": "#ff1a10", "green": "#20d060", "teal": "#00c8a0"}
# mood: words, name, colours, intensity %, fade s, effects, why
MOODS = (
    ("sermon", ("sermon", "preach", "message", "teaching", "speaker"), ("#fff2e0", "#ffe9cf", "#f2f0ff"), 95, 3, (),
     "Even, near-white light: faces look natural and cameras are happy"),
    ("reading", ("scripture", "reading", "bible"), ("#fff2e0", "#ffe6c8", "#f2f0ff"), 85, 3, (),
     "Bright enough to read by, and still"),
    ("prayer", ("prayer", "pray", "altar", "quiet", "reflect"), ("#3a48b8", "#4b2bd0", "#8a5a30"), 35, 6, (),
     "Low and still, with a long fade, so nothing pulls attention"),
    ("slow", ("worship", "slow", "ballad", "gentle", "calm"), ("#5a2bd8", "#2a50ff", "#b05090"), 60, 5,
     ({"shape": "Pulse", "rate": .07, "depth": 20.0, "spread": 0.0},), "Deep colour that breathes slowly"),
    ("fast", ("praise", "fast", "energetic", "upbeat", "celebration", "joy"), ("#2040ff", "#ff008c", "#ff9a30"), 100, 2,
     ({"shape": "Wave", "rate": .25, "depth": 20.0, "spread": 360.0},
      {"shape": "Color Wave", "rate": .3, "depth": 90.0, "spread": 360.0}), "Full light, moving heads and changing colour"),
    ("choir", ("choir", "singers", "band"), ("#ffe6c8", "#ffd2a0", "#e6f0ff"), 90, 3, (), "Warm light on the singers"),
    ("room", ("welcome", "pre-service", "preservice", "post-service", "arrive", "leave", "offering"),
     ("#ffb070", "#ffd2a0", "#8060d0"), 45, 5, (), "A friendly room"),
)
STILL = re.compile(r"\b(still|static|no (?:movement|moving|effects?)|without movement)\b")
MOVING = re.compile(r"\b(moving|movement|sweep|motion)\b")


def _rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def _shift(colour, turn):
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in _rgb(colour)))
    return "#%02x%02x%02x" % tuple(round(c * 255) for c in colorsys.hsv_to_rgb((h + turn) % 1, s, v))


def _says(words, text):
    return any(re.search(rf"\b{re.escape(word)}", text) for word in words)


def suggest(brief, positions=()):
    """Three editable scenes for ``brief``. ``positions``: the show's own position presets; no other name is ever used."""
    text = " ".join(str(brief).lower().split())[:400]
    if not text:
        raise ValueError("Say what the scene is for, such as: slow worship, deep blue, heads still")
    matched = [m for m in MOODS if _says(m[1], text)]
    order = [m[0] for m in matched]
    mood = next((m for m in matched if m[0] == "slow"), matched[0]) if "slow" in text and "slow" in order else \
        next((m for m in matched if m[0] == "fast"), matched[0]) if "fast" in text and "fast" in order else \
        matched[0] if matched else next(m for m in MOODS if m[0] == "room")
    _key, _words, colours, level, fade, effects, why = mood
    reasons = [why if matched else "No known part of a service in your words: a neutral room to start from"]
    asked = [value for word, value in COLOURS.items() if re.search(rf"\b{word}\b", text)]
    if asked:
        colours = [asked[0], asked[1] if len(asked) > 1 else _shift(asked[0], .06), _shift(asked[0], -.06)]
        reasons.append("Colour from your words")
    if re.search(r"\b(dim|dark|low)\b", text):
        level, _ = max(15, level * .55), reasons.append("Dimmer, as you asked")
    if re.search(r"\b(bright|full)\b", text):
        level, _ = 100, reasons.append("Full, as you asked")
    if STILL.search(text):
        effects, _ = tuple(e for e in effects if e["shape"] != "Wave"), reasons.append("Heads stand still, as you asked")
    elif MOVING.search(text) and not any(e["shape"] == "Wave" for e in effects):
        effects = (*effects, {"shape": "Wave", "rate": .1, "depth": 15.0, "spread": 360.0})
        reasons.append("Slow movement, as you asked")
    elif not any(e["shape"] == "Wave" for e in effects):
        reasons.append("The heads stand still")
    position = next((name for name in positions if re.search(rf"\b{re.escape(name.lower())}\b", text)), None)
    if position:
        reasons.append(f"Aimed with this show's own position {position}")
    label = str(brief).strip().split(",")[0][:30].strip().capitalize() or "Scene"
    scenes = []
    for index, colour in enumerate(colours):
        layers = []
        for effect in effects:
            effect = dict(effect)
            if effect["shape"] == "Color Wave":
                effect["colors"] = (_rgb(colour), _rgb(colours[(index + 1) % len(colours)]))
            layers.append(effect)
        scenes.append(Scene({"name": f"{label} {index + 1}", "colour": colour, "intensity": float(round(level)),
                             "position": position, "effect": None, "rate": 0.0, "depth": 0.0, "fade": float(fade),
                             "note": ""}, layers, list(reasons)).checked())
    return scenes
