"""Church service template: the order of a Sunday service and the quick looks a volunteer needs.

Every look is a *suggestion* in plain terms: a colour, an intensity, an optional position preset, an
optional effect and a transition time. Nothing here holds DMX values for a particular fixture: a look
is turned into channel values only for the fixtures in the open show that have those attributes
(intensity on fixtures with a dimmer, colour on fixtures with red/green/blue, and white on fixtures
that have a white emitter). Pan and tilt come only from the show's own position presets, so a look
never guesses where a head should point, and calibration is never touched.

The template is stored in the show (section ``service``, ignored by older versions). Creating a service
show writes a *new* show file from the open show's patch, stage and presets; the show on disk is not
changed.
"""
import copy
import re

from effect_layers import SHAPES

SEGMENTS = ("Pre-service", "Service opening", "Praise", "Worship", "Prayer", "Scripture reading", "Sermon",
            "Offering", "Altar call", "Announcements", "Closing", "Post-service")

LOOKS = ("Warm white", "Cool white", "Blue worship", "Purple worship", "Praise movement", "Pastor spotlight",
         "Choir lighting", "Full stage wash", "Static look", "Blackout")

# Effects offered in the service workflow: the established library shapes only (no experimental ones).
SERVICE_EFFECTS = ("Circle", "Wave", "Figure eight", "Sweep", "Color Chase", "Rainbow", "Pulse")
STOP_EFFECTS = "Stop effects"           # a look that clears the template's running effects
KEEP = None

_HEX = re.compile(r"#[0-9a-fA-F]{6}")


def _look(name, colour, intensity, position=KEEP, effect=KEEP, rate=0.1, depth=25.0, fade=3.0, note=""):
    return {"name": name, "colour": colour, "intensity": intensity, "position": position, "effect": effect,
            "rate": rate, "depth": depth, "fade": fade, "note": note}


DEFAULT_SEGMENTS = (
    _look("Pre-service", "#ffb070", 35, fade=5.0, note="Soft warm room while people arrive"),
    _look("Service opening", "#ffd9b0", 85, fade=3.0),
    _look("Praise", "#4060ff", 100, effect="Wave", rate=0.15, depth=20.0, fade=2.0),
    _look("Worship", "#5a2bd8", 60, effect=STOP_EFFECTS, fade=4.0),
    _look("Prayer", "#3040a0", 30, fade=5.0),
    _look("Scripture reading", "#fff2e0", 90, position="Pulpit", fade=3.0),
    _look("Sermon", "#fff2e0", 100, position="Pulpit", fade=3.0),
    _look("Offering", "#ffb070", 60, fade=3.0),
    _look("Altar call", "#4b2bd0", 45, fade=6.0),
    _look("Announcements", "#ffffff", 85, fade=2.0),
    _look("Closing", "#ffd9b0", 80, fade=3.0),
    _look("Post-service", "#ffb070", 35, effect=STOP_EFFECTS, fade=5.0),
)

DEFAULT_LOOKS = (
    _look("Warm white", "#ffd2a0", 100, fade=1.0),
    _look("Cool white", "#e6f0ff", 100, fade=1.0),
    _look("Blue worship", "#2a50ff", 70, fade=2.0),
    _look("Purple worship", "#6a2bd8", 70, fade=2.0),
    _look("Praise movement", "#4060ff", 100, effect="Circle", rate=0.1, depth=25.0, fade=1.0),
    _look("Pastor spotlight", "#fff2e0", 100, position="Pulpit", fade=1.0),
    _look("Choir lighting", "#ffe6c8", 90, fade=1.0, note="Set a position preset for the choir if you have one"),
    _look("Full stage wash", "#fff4e6", 100, fade=1.0),
    _look("Static look", KEEP, KEEP, effect=STOP_EFFECTS, fade=0.0, note="Stops movement, keeps the colours"),
    _look("Blackout", KEEP, KEEP, fade=0.0, note="Same as the BLACKOUT button"),
)


def defaults():
    return {"segments": [dict(look) for look in DEFAULT_SEGMENTS], "looks": [dict(look) for look in DEFAULT_LOOKS]}


def validate_look(look):
    """A checked copy of one look; raises ValueError with a sentence the operator can act on."""
    if not isinstance(look, dict):
        raise ValueError("A look must be a set of named settings")
    name = str(look.get("name", "")).strip()
    if not name or len(name) > 40:
        raise ValueError("Give the look a name of 1 to 40 characters")
    colour = look.get("colour")
    if colour is not None and not (isinstance(colour, str) and _HEX.fullmatch(colour)):
        raise ValueError(f"{name}: colour must look like #ffd2a0")
    intensity = look.get("intensity")
    if intensity is not None and (type(intensity) not in (int, float) or not 0 <= intensity <= 100):
        raise ValueError(f"{name}: intensity is a percentage from 0 to 100")
    position = look.get("position")
    if position is not None and (not isinstance(position, str) or not position.strip() or len(position) > 40):
        raise ValueError(f"{name}: choose a position preset or leave it unchanged")
    effect = look.get("effect")
    if effect is not None and effect not in SERVICE_EFFECTS and effect != STOP_EFFECTS:
        raise ValueError(f"{name}: choose one of the service effects")
    numbers = {}
    for key, low, high in (("rate", 0.0, 10.0), ("depth", 0.0, 100.0), ("fade", 0.0, 60.0)):
        value = look.get(key, 0.0)
        if type(value) not in (int, float) or not low <= value <= high:
            raise ValueError(f"{name}: {key} must be between {low:g} and {high:g}")
        numbers[key] = float(value)
    note = str(look.get("note", ""))[:120]
    return {"name": name, "colour": colour.lower() if colour else None,
            "intensity": float(intensity) if intensity is not None else None, "position": position,
            "effect": effect, **numbers, "note": note}


def validate(template):
    if not isinstance(template, dict):
        raise ValueError("Invalid service template")
    checked = {}
    for part in ("segments", "looks"):
        looks = template.get(part, [])
        if not isinstance(looks, list) or len(looks) > 40:
            raise ValueError(f"Invalid service template {part}")
        checked[part] = [validate_look(look) for look in looks]
    return checked


def load_from_show(path):
    """The template stored in a show file, or None (shows saved before templates)."""
    try:
        from show_project import read_file
        data = read_file(path)
        raw = data.get("service") if isinstance(data, dict) else None
        return validate(raw) if raw else None
    except (OSError, ValueError):
        return None


def for_show(app):
    """The open show's template (a copy), or the defaults."""
    stored = getattr(app, "service_template", None)
    try:
        return validate(stored) if stored else defaults()
    except ValueError:
        return defaults()


# ----- turning a look into channel values ---------------------------------------------------------

def rgbw(colour, has_white):
    """#rrggbb → channel values. With a white emitter the common part of R, G and B goes to white,
    which is how a near-white look gets its full brightness on an RGBW fixture."""
    red, green, blue = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    if not has_white:
        return {"Red": red, "Green": green, "Blue": blue}
    white = min(red, green, blue)
    return {"Red": red - white, "Green": green - white, "Blue": blue - white, "White": white}


def look_values(look, levels):
    """Values one look sets on one fixture (only for attributes the fixture has)."""
    values = {}
    if look["intensity"] is not None and "Dimmer" in levels:
        values["Dimmer"] = round(look["intensity"] * 255 / 100)
    if look["colour"] is not None and {"Red", "Green", "Blue"} <= set(levels):
        import color_mix
        values.update(color_mix.mix(levels, tuple(int(look["colour"][i:i + 2], 16) for i in (1, 3, 5))))     # rgbw() for a light with plain white
    elif not {"Red", "Green", "Blue"} & set(levels):
        import color_mix
        if look["colour"] is not None:
            values.update(color_mix.mix(levels, tuple(int(look["colour"][i:i + 2], 16) for i in (1, 3, 5))))         # from cool to warm, where it can
        if look["intensity"] is not None and not color_mix.lamps(levels).keys() & {color_mix.tint(key) for key in values}:
            values.update({lamp: 255 for names in color_mix.lamps(levels).values() for lamp in names})               # a white light: open, its dimmer sets how bright
    return values


TEMPLATE_PREFIX = "Service · "


def apply_look(app, look):
    """Run a look now, through the programmer (undoable, permission-checked, released by Release).
    Returns a one-line result for the status line."""
    look = validate_look(look)
    if look["name"] == "Blackout" and look["colour"] is None and look["intensity"] is None:
        app.set_black(True)
        return "Blackout"
    if not app.command_allowed("play"):
        return "Looks need an operator who can run playback."
    parts = []
    before = app.programmer_state()
    by_values = {}
    for name, levels in app.patch.levels.items():
        values = look_values(look, levels)
        if values:
            by_values.setdefault(tuple(sorted(values.items())), []).append(name)
    for values, names in by_values.items():
        app.program_attributes(dict(values), names=names)
    if by_values:
        parts.append(f"{sum(len(n) for n in by_values.values())} fixtures")
    if look["effect"] is not None:
        removed = [layer.id for layer in app.effects.layers if layer.name.startswith(TEMPLATE_PREFIX)]
        for layer_id in removed:
            app.effects.remove(layer_id)
        if look["effect"] != STOP_EFFECTS:
            kind = next(k for k, shapes in SHAPES.items() if look["effect"] in shapes)
            needed = {"movement": ("Pan", "Tilt"), "colour": ("Red", "Green", "Blue"), "intensity": ("Dimmer",)}[kind]
            names = [n for n, levels in app.patch.levels.items() if any(k in levels for k in needed)]
            if names:
                app.effects.add(look["effect"], names, name=TEMPLATE_PREFIX + look["name"],
                                rate=look["rate"], depth=look["depth"])
                parts.append(f"{look['effect'].lower()} on {len(names)}")
        elif removed:
            parts.append("effects stopped")
    if look["position"]:
        parts.append(recall_position(app, look["position"]))
    app.history.record(before, app.programmer_state())
    return f"{look['name']}: " + (", ".join(p for p in parts if p) or "no patched fixture has these attributes")


def recall_position(app, preset):
    """Aim moving heads with one of the show's position presets; never invented."""
    import position_presets
    names = [n for n, levels in app.patch.levels.items() if "Pan" in levels and "Tilt" in levels]
    if not names:
        return ""
    if preset not in position_presets.PRESETS:
        return f"position '{preset}' is not a preset in this version"
    try:
        moved, skipped = position_presets.recall(app, preset, names)
    except position_presets.AimError as exc:
        return f"position not set ({exc})"
    return f"aimed {len(moved)} at {preset}" + (f", {len(skipped)} not moved" if skipped else "")


# ----- a service show from the template --------------------------------------------------------------

def cue_slots(count):
    """Cue keys for the service order: bank 1 slots 1-10, then bank 2 (ten executors per bank)."""
    return [(1 + index // 10, index % 10) for index in range(count)]


def create_service_show(app, path):
    """Record one cue per service segment into a new show file built from the open show's patch.

    The open show must be saved first and ``path`` must be a different file. The cues are recorded in
    memory, written to ``path``, and then the open show is put back exactly as it was (cues, programmer,
    effects, undo history), so its autosave never sees the template. The caller opens the new file."""
    from pathlib import Path
    current = getattr(app, "autosave_project", None)
    if current is None:
        raise ValueError("Save your show first: the service show is built from its fixtures and presets.")
    if Path(path).resolve() == Path(current).resolve():
        raise ValueError("Choose a new file name: your current show is never overwritten by the template.")
    if not app.patch.fixtures:
        raise ValueError("Patch your fixtures first.")
    live = getattr(app, "live_output", None)
    if live is not None and live.running:
        raise ValueError("Turn output off before building a new show.")
    template = for_show(app)
    state = app.programmer_state()
    saved_template = getattr(app, "service_template", None)
    routes = dict(getattr(app, "integration_routes", {}) or {})
    undo, redo = list(app.history.undo_stack), list(app.history.redo_stack)
    active = (app.active_cue, app.cue_baseline, dict(app.manual_overrides))
    keys = cue_slots(len(template["segments"]))
    try:
        app.cues.clear()
        app.cue_names.clear()
        app.cue_timing.clear()
        app.cue_effects.clear()
        app.cue_stack[:] = []
        app.integration_routes = {}
        app.effects.load([])
        for key, look in zip(keys, template["segments"]):
            apply_look(app, look)
            app._record_cue(*key)
            app.cue_names[key] = look["name"]
            app.cue_timing[key] = {"fade_in": look["fade"], "fade_out": look["fade"]}
            app.effects.load([])
        app.service_template = template
        app.write_project(path, backup=False)
    finally:
        app.restore_programmer(state)
        app.service_template = saved_template
        app.integration_routes = routes
        app.history.undo_stack.clear()
        app.history.undo_stack.extend(undo)
        app.history.redo_stack.clear()
        app.history.redo_stack.extend(redo)
        app.active_cue, app.cue_baseline, app.manual_overrides = active
        app.refresh_executor_labels()
    return keys
