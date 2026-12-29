"""Cue playback rules shared by Show Control, the Live decks, the timeline and remote GO.

Per-cue timing (cue_timing): fade-in, fade-out (None = the console's global fade times), delay
(wait after GO before the transition starts) and follow (seconds after the transition completes
before the next cue fires automatically; None = manual GO).

Transitions (programmer.crossfade): intensity rising uses fade-in and falling fade-out; every
other attribute uses fade-in in both directions. Effect layers recorded with the cue are recalled
with the same times (effect_layers.EffectEngine.recall): shared layers keep their phase and glide,
new layers fade in, removed layers fade out; nothing jumps.

Programmer overrides: attributes the operator sets by hand through the programmer (controls,
palettes, position presets, copy values) are marked (app.manual_overrides). GO keeps them as they
are and fades everything else; Release fades them, and any effect edits, back to the active
cue's values (the baseline) and clears the marks. Recording a cue clears them (they are in it). The Programmer's
quick effect (source "programmer") survives GO; recorded layers are replaced by the next cue's.
"""
from effect_layers import QUICK_LOOKS, EffectLayer

MAX_FADE, MAX_DELAY, MAX_FOLLOW = 600.0, 3600.0, 3600.0
QUICK_MOVEMENT, QUICK_LOOK = "movement", "look"


def validate_timing(timing):
    """{"fade_in", "fade_out", "delay", "follow"}; fades/follow may be None."""
    if not isinstance(timing, dict) or set(timing) - {"fade_in", "fade_out", "delay", "follow"}:
        raise ValueError("Invalid cue timing")
    result = {}
    for key, limit, optional in (("fade_in", MAX_FADE, True), ("fade_out", MAX_FADE, True),
                                 ("delay", MAX_DELAY, False), ("follow", MAX_FOLLOW, True)):
        value = timing.get(key, None if optional else 0.0)
        if value is None and optional:
            result[key] = None
            continue
        if type(value) not in (int, float) or value != value or not 0 <= value <= limit:
            raise ValueError(f"Cue {key.replace('_', ' ')} must be 0-{limit:g} s")
        result[key] = float(value)
    return result


def timing_for(app, key):
    """(fade_in, fade_out, delay, follow) for a cue, with the console defaults filled in."""
    timing = app.cue_timing.get(key, {})
    fade_in = timing.get("fade_in")
    fade_out = timing.get("fade_out")
    if fade_in is None:
        fade_in = max(0.0, min(60.0, float(app.fade_seconds.get())))
    if fade_out is None:
        fade_out = max(0.0, min(60.0, float(app.fade_out_seconds.get())))
    return fade_in, fade_out, timing.get("delay") or 0.0, timing.get("follow")


def edit_begins(app):
    """A hand edit is about to change values. A cue fade that is running, or held, goes on (hold_in_fade keeps the
    edited values out of it); a hold with nothing left to hold ends."""
    if app.transition is None:
        app.hold_started = None


def with_fine(levels, keys):
    chosen = {key for key in keys if key in levels}
    for coarse, fine in (("Pan", "PanFine"), ("Tilt", "TiltFine"), ("Dimmer", "DimmerFine")):
        if coarse in chosen and fine in levels:
            chosen.add(fine)
    return chosen


def hold_in_fade(app, names, keys):
    """Hand-set values stay exactly as set for the rest of a running fade; every other value finishes it."""
    if app.transition is None:
        return
    start, fade_in, fade_out, initial, target = app.transition
    initial, target = dict(initial), dict(target)
    for name in names:
        levels = app.patch.levels.get(name)
        if levels is None:
            continue
        held = {key: levels[key] for key in with_fine(levels, keys)}
        for side in (initial, target):
            if name in side:
                side[name] = {**side[name], **held}
    app.transition = (start, fade_in, fade_out, initial, target)


def settled_levels(app):
    """The fixture values once a running fade has finished (what undo and Release work from, never a half-faded look)."""
    levels = {name: dict(values) for name, values in app.patch.levels.items()}
    if app.transition is not None:
        for name, values in app.transition[4].items():
            if name in levels:
                levels[name].update({key: value for key, value in values.items() if key in levels[name]})
    return levels


def mark_overrides(app, names, keys):
    """Record hand-set attributes (only those the fixtures have), and keep them out of a running fade."""
    marks = app.manual_overrides
    names, keys = tuple(names), tuple(keys)
    if getattr(app, "music", None) is not None:
        app.music.touched("a value was changed by hand", names)
    hold_in_fade(app, names, keys)
    for name in names:
        levels = app.patch.levels.get(name)
        if levels is not None:
            chosen = with_fine(levels, keys)
            if chosen:
                marks.setdefault(name, set()).update(chosen)


def overrides(app):
    """{fixture: {attribute}} the operator set by hand since the last Release or recording."""
    levels = app.patch.levels
    return {name: {key for key in keys if key in levels[name]}
            for name, keys in getattr(app, "manual_overrides", {}).items() if name in levels and keys}


def keep_overrides(app, target):
    """The cue's target with the operator's overridden attributes held at their current value."""
    held = overrides(app)
    if not held:
        return target
    result = {name: dict(values) for name, values in target.items()}
    for name, keys in held.items():
        if name in result:
            for key in keys:
                result[name][key] = app.patch.levels[name][key]
    return result


def recorded_effects(app):
    """What a cue records: every effect layer except the Programmer's quick effect."""
    return [item for item in app.effects.to_data() if item.get("source") != "programmer"]


def recall_effects(app, key, fade_in, fade_out):
    """Recall a cue's effect layers, keeping the Programmer's quick effect running."""
    if key not in app.cue_effects:
        return False                       # recorded before effect layers: leave effects alone
    quick = [item for item in app.effects.to_data() if item.get("source") == "programmer"]
    used = {item["id"] for item in app.cue_effects[key]}
    quick = [item for item in quick if item["id"] not in used]
    app.effects.recall([*app.cue_effects[key], *quick], fade_in, fade_out)
    return True


def part_effects(app):
    """The effects that belong to the scene on stage when the automatic brought only a part of it (scene_part), else None."""
    key, effects = getattr(app, "part_baseline", None) or (None, None)
    return effects if key is not None and key == getattr(app, "active_cue", None) else None


def effects_overridden(app):
    key = getattr(app, "active_cue", None)
    if (part := part_effects(app)) is not None:
        return recorded_effects(app) != part
    if key not in getattr(app, "cue_effects", {}):
        return False
    return recorded_effects(app) != app.cue_effects[key]


def release_effects(app, key, fade_in, fade_out):
    """Release: back to the effects the scene on stage has."""
    part = part_effects(app)
    if part is None:
        return recall_effects(app, key, fade_in, fade_out)
    quick = [item for item in app.effects.to_data() if item.get("source") == "programmer"]
    app.effects.recall([*part, *quick], fade_in, fade_out)
    return True


def quick_settings(app, kind, count):
    """Engine settings for the Programmer page's quick effect controls."""
    rate = max(0.0, min(10.0, float(app.effect_rate.get())))
    if kind == QUICK_MOVEMENT:
        return {"shape": app.pattern.get(), "rate": rate,
                "depth": max(0.0, min(100.0, float(app.effect_depth.get()) / 127 * 100)),
                "spread": max(0.0, min(360.0, float(app.effect_spread.get()))),
                "phase": max(0.0, min(360.0, float(app.effect_phase.get()))),
                "direction": "Reverse"}         # the old generator led with later fixtures
    shape, settings = QUICK_LOOKS[app.preview_effect_name]
    settings = dict(settings)
    per_fixture = settings.pop("per_fixture", None)
    if per_fixture is not None:
        settings["spread"] = min(720.0, per_fixture * max(1, count))
    return {"shape": shape, "rate": rate, "direction": "Reverse", **settings}


def sync_quick_effect(app):
    """Keep the quick-effect layers in step with the Programmer controls (one generator only)."""
    engine = app.effects
    ids = app.quick_layer_ids
    for kind, active in ((QUICK_MOVEMENT, app.pattern.get() != "Static"),
                         (QUICK_LOOK, app.preview_effect_name in QUICK_LOOKS)):
        layer = engine.get(ids.get(kind)) if ids.get(kind) is not None else None
        if layer is not None and layer.ending:
            layer = None
        if not active:
            if layer is not None:
                layer.ending = True           # fade out, then the engine removes it
            ids.pop(kind, None)
            continue
        if kind == QUICK_MOVEMENT:
            count = len([f for f in app.patch.fixtures.values() if "Pan" in f.channels and "Tilt" in f.channels])
        else:
            count = len([f for f in app.patch.fixtures.values() if "Red" in f.channels or "Dimmer" in f.channels])
        try:
            settings = quick_settings(app, kind, count)
            if layer is None:
                layer = engine.add(source="programmer", name="Programmer", **settings)
                ids[kind] = layer.id
            else:
                changes = {k: v for k, v in settings.items() if getattr(layer, k) != v}
                if changes:
                    engine.update(layer.id, **changes)
        except (ValueError, TypeError, KeyError):
            continue


def adopt_quick_layers(app):
    """After a show opens or undo: point the Programmer controls at loaded quick layers."""
    app.quick_layer_ids = {}
    for layer in app.effects.layers:
        if layer.source == "programmer" and not layer.ending:
            kind = QUICK_MOVEMENT if layer.kind == "movement" else QUICK_LOOK
            app.quick_layer_ids[kind] = layer.id


def cue_key_text(key):
    return f"{key[0]}:{key[1]}"


def parse_cue_key(text):
    bank, slot = str(text).split(":")
    return int(bank), int(slot)


def serialise(app):
    """Show-file form of per-cue effects and timing (only cues that exist)."""
    effects = {cue_key_text(k): v for k, v in app.cue_effects.items() if k in app.cues}
    timing = {cue_key_text(k): v for k, v in app.cue_timing.items() if k in app.cues}
    return effects, timing


def deserialise(effects, timing, cues):
    cue_effects, cue_timing = {}, {}
    for text, layers in (effects or {}).items():
        key = parse_cue_key(text)
        if key in cues:
            if not isinstance(layers, list):
                raise ValueError("Cue effects must be lists")
            cue_effects[key] = [EffectLayer.from_settings(item).settings() for item in layers]
    for text, values in (timing or {}).items():
        key = parse_cue_key(text)
        if key in cues:
            cue_timing[key] = validate_timing(values)
    return cue_effects, cue_timing
