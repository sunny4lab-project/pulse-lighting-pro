"""A stored scene for some of the lights only: what the automatic of music_deck may touch, and nothing else.

  Hybrid             the automatic has the groups it was given; every other light, the scene on stage and its effects stay with the person.
  Protected groups   in every mode these lights stay exactly as they are (pulpit, choir, musicians).

Pixel looks belong to the whole show, so a scene for a part of the lights never begins or ends one."""
import time


def only(app, target, names):
    """``target`` for ``names``; every other light keeps what it has, or what its running fade leads to."""
    from cue_playback import settled_levels
    now = settled_levels(app)
    return {name: dict(target[name]) if name in names and name in target else values for name, values in now.items()}


def effects(app, key, names, fade_in, fade_out):
    """The scene's effects, as far as every light of them is in ``names``. Running ones that reach any other light are left alone."""
    if key not in app.cue_effects:
        return
    from effect_layers import EffectLayer
    inside = lambda layer: bool(found := app.effects.targets_of(layer, app.patch)) and names.issuperset(found)
    layers = {layer.id: layer for layer in app.effects.layers}
    kept = [item for item in app.effects.to_data() if item.get("source") == "programmer" or not inside(layers[item["id"]])]
    held = {item["id"] for item in kept}
    new = [item for item in app.cue_effects[key] if item["id"] not in held and inside(EffectLayer.from_settings(item))]
    app.effects.recall([*new, *kept], fade_in, fade_out)


def take(app, key, names, fade):
    """Hybrid: the scene for ``names``. The active scene, its stack and its follow time stay the person's. False when nothing was done."""
    from cue_playback import effects_overridden, keep_overrides, recorded_effects
    target = app.cues.get(key)
    if target is None or not names or app.cue_advance_paused() or app.transition is not None or app.hold_started is not None:
        return False
    start = time.monotonic()
    before = {name: dict(values) for name, values in app.patch.levels.items()}
    wanted = keep_overrides(app, only(app, target, names))
    app.transition, app.part_transition = (start, fade, fade, before, wanted), True
    edited = effects_overridden(app)
    effects(app, key, names, fade, fade)
    if app.active_cue is not None and not edited:            # else Release goes on leading back to the person's own scene
        app.part_baseline = app.active_cue, recorded_effects(app)
    if app.cue_baseline is not None:                         # Release leads these lights back to the scene they now have
        app.cue_baseline = {**app.cue_baseline, **{name: dict(target[name]) for name in names if name in target}}
    app.advance_transition()
    return True
