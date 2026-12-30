"""Suggestions of the Stage Studio, kept apart from the show until the operator accepts them (Phase 6).

Whatever makes a suggestion (rules, geometry or a model) ends up here as plain data and passes the same checks. The rules:
  * a suggestion changes nothing by being made; it can be edited, previewed and thrown away;
  * a preview runs only while output is off, in the visualizer, and puts the show back exactly as it was;
  * accepting a scene records it in an EMPTY cue; a cue that exists is never replaced;
  * a suggestion holds only colour, intensity, documented movement and an existing position preset: never a reset, macro,
    strobe or other service channel, and never an invented aim.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field

import service_template
from effect_layers import EffectLayer, KIND_OF

# The fastest a suggested effect may run (cycles per second): photosensitive viewers, and heads over people.
FASTEST = {"movement": .5, "colour": 1.0, "intensity": 1.0}
ATTRIBUTES = {"Dimmer", "Red", "Green", "Blue", "White", "Amber"}
NEEDS = {"movement": ("Pan", "Tilt"), "colour": ("Red", "Green", "Blue"), "intensity": ("Dimmer",)}


class ProposalError(ValueError):
    pass


@dataclass
class Placement:
    name: str
    position: tuple                 # plan fractions, like app.positions
    height: float
    uncertainty: float              # metres
    inside: bool
    note: str = ""

    def accept(self, app):
        """Place the fixture on the plan. Its address, aim and calibration are not touched."""
        require_output_off(app)
        if self.name not in app.patch.fixtures:
            raise ProposalError(f"{self.name} is not in this show")
        if not self.inside:
            raise ProposalError(f"{self.name} would stand outside the stage. Check its height.")
        from stage_layout import mounting
        _height, yaw, kind = app.mounts.get(self.name, (self.height, 0.0, "Truss"))
        try:
            mount = mounting(self.height, yaw, kind, app.stage_dims[2])
        except ValueError as error:
            raise ProposalError(f"{self.name}: {error}") from error
        app.positions[self.name], app.mounts[self.name] = tuple(self.position), mount


@dataclass
class Scene:
    look: dict                      # a service_template look
    effects: list = field(default_factory=list)     # [{"shape", "rate", "depth", "spread", "colors"}]
    reasons: list = field(default_factory=list)     # why, in the operator's words
    source: str = "rules"           # "rules", or the name of the AI model that wrote the recipe
    parts: list = field(default_factory=list)       # [{"names", "colour", "intensity"}] lights that differ from the look
    still: list = field(default_factory=list)       # lights no effect may touch
    order: list = field(default_factory=list)       # lights from stage left to right, for effects that travel
    recipe: dict = None                             # what it was made from (scene_suggest.py), to edit it again
    fixed: list = field(default_factory=list)       # heads that may not move: no room inside their limits
    left: list = field(default_factory=list)        # lights that are left alone: no value, no effect, not in the cue at all

    def checked(self):
        """A validated copy; raises ProposalError. Every suggestion passes here, whoever made it."""
        try:
            look = service_template.validate_look(self.look)
        except ValueError as error:
            raise ProposalError(str(error)) from error
        if look["effect"] not in (None, service_template.STOP_EFFECTS):
            raise ProposalError("Put effects in the effects list")
        effects = []
        if len(self.effects) > 4:
            raise ProposalError("At most four effects in a suggested scene")
        for item in self.effects:
            unknown = set(item) - {"shape", "rate", "depth", "spread", "colors", "direction", "grouping", "pixels"}
            if unknown or item.get("shape") not in KIND_OF:
                raise ProposalError(f"Unknown effect {item.get('shape')} {sorted(unknown)}")
            if item.get("rate", .1) > FASTEST[KIND_OF[item["shape"]]]:
                raise ProposalError(f"{item['shape']} is too fast for a suggested scene")
            try:
                EffectLayer(id=1, **item).validate()
            except (TypeError, ValueError) as error:
                raise ProposalError(f"{item['shape']}: {error}") from error
            effects.append(dict(item))
        parts = []
        if len(self.parts) > 512:
            raise ProposalError("Too many separate lights in one suggestion")
        for part in self.parts:
            if set(part) - {"names", "colour", "intensity"} or not part.get("names"):
                raise ProposalError("A part of the scene is damaged")
            try:
                piece = service_template.validate_look({"name": look["name"], "colour": part.get("colour"),
                                                        "intensity": part.get("intensity")})
            except ValueError as error:
                raise ProposalError(str(error)) from error
            parts.append({"names": [str(n) for n in part["names"]], "colour": piece["colour"], "intensity": piece["intensity"]})
        return Scene(look, effects, [str(r)[:160] for r in self.reasons][:8], self.source, parts, list(self.still),
                     list(self.order), self.recipe, list(self.fixed), list(self.left))

    def values(self, name, levels):
        """The channel values this scene sets on one light (never a service channel)."""
        if name in self.left:
            return {}
        look = dict(self.look)
        for part in self.parts:
            if name in part["names"]:
                look.update({k: part[k] for k in ("colour", "intensity") if part[k] is not None})
        values = service_template.look_values(look, levels)
        import color_mix
        other = sorted(k for k in values if k not in ATTRIBUTES and color_mix.tint(k) is None)      # lime, warm white: lamps that make the colour
        if other:
            raise ProposalError(f"A suggestion may not set {other}")
        return values

    def effect_targets(self, shape, fixtures):
        """Lights an effect of this shape runs on, from left to right where that is known."""
        order = [n for n in self.order if n in fixtures] + [n for n in fixtures if n not in self.order]
        held = set(self.still) | set(self.left) | (set(self.fixed) if KIND_OF[shape] == "movement" else set())
        return [n for n in order if n not in held and all(a in fixtures[n].channels for a in NEEDS[KIND_OF[shape]])]


def require_output_off(app):
    live = getattr(app, "live_output", None)
    if (live is not None and (live.running or getattr(live, "waiting", False))) or getattr(app, "armed", False) \
            or app.physical_session_active():
        raise ProposalError("Turn output off first. Suggestions are only tried in the visualizer.")


def _apply(app, scene):
    look = scene.look
    if look["position"] and look["position"] not in (app.palettes.get("Position") or {}) \
            and look["position"] not in (app.stage_targets or {}):
        raise ProposalError(f"This show has no position called {look['position']}. Aim and store it first.")
    app.effects.load([])
    app.transition = app.hold_started = None
    for name, levels in app.patch.levels.items():
        levels.update(scene.values(name, levels))
    if look["position"]:
        _recall(app, look["position"], scene.left)
    _add_effects(app, scene)


def _recall(app, position, left=()):
    """The operator's own stored aim: a palette of this show, or a preset worked out from calibration. Not for lights left alone."""
    kept = {name: dict(app.patch.levels[name]) for name in left if name in app.patch.levels}
    _aim(app, position)
    for name, levels in kept.items():
        app.patch.levels[name].update(levels)


def _aim(app, position):
    stored = (app.palettes.get("Position") or {}).get(position)
    if not stored:
        service_template.recall_position(app, position)
        return
    from fixture_attributes import set_position
    for name, values in stored.items():
        for axis in ("Pan", "Tilt") if name in app.patch.levels else ():
            if axis in values:
                fine = values.get(axis + "Fine")
                exact = values[axis] * 257 if fine is None else values[axis] * 256 + fine
                set_position(app.patch, [name], axis, exact, app.movement_limits)


def _add_effects(app, scene, prefix=""):
    count = 0
    for item in scene.effects:
        names = scene.effect_targets(item["shape"], app.patch.fixtures)
        if names:
            app.effects.add(item["shape"], names, name=f"{prefix}{scene.look['name']} · {item['shape']}",
                            **{k: v for k, v in item.items() if k != "shape"})
            count += 1
    return count


@contextmanager
def preview(app, scene):
    """Show a scene in the visualizer while output is off; afterwards the show is as it was."""
    scene = scene.checked()
    require_output_off(app)
    state = app.programmer_state()
    active = (app.active_cue, app.cue_baseline, {k: set(v) for k, v in app.manual_overrides.items()})
    undo, redo = list(app.history.undo_stack), list(app.history.redo_stack)
    try:
        _apply(app, scene)
        yield scene
    finally:
        app.restore_programmer(state)
        app.active_cue, app.cue_baseline, app.manual_overrides = active
        for stack, saved in ((app.history.undo_stack, undo), (app.history.redo_stack, redo)):
            stack.clear()
            stack.extend(saved)


def _put_back(stack, saved):
    stack.clear()
    stack.extend(saved)


def _one_step(app, change):
    """Run ``change`` as ONE undo step, whatever steps it records itself."""
    before, undo = app.programmer_state(), list(app.history.undo_stack)
    result = change()
    _put_back(app.history.undo_stack, undo)
    app.history.record(before, app.programmer_state())
    return result


def free_bank(app):
    """The first bank without a single cue."""
    used = {bank for bank, _slot in app.cues}
    return next(bank for bank in range(1, 10000) if bank not in used)


def accept_sequence(app, steps, *, follow=True, timeline=False):
    """Record a lighting sequence as ordinary cues in an EMPTY bank: [(scene, seconds it stands)]. One undo step; nothing is sent.

    ``follow``: each cue starts the next one by itself; otherwise every step waits for GO. ``timeline``: also put the cues at
    the end of the Timeline, which is never rearranged. Returns the cue keys."""
    require_output_off(app)
    if not 1 <= len(steps) <= 10:
        raise ProposalError("A sequence has one to ten steps")
    import cue_playback
    import timeline_model
    bank = free_bank(app)
    keys = [(bank, slot) for slot in range(len(steps))]

    def change():
        for index, (key, (scene, seconds)) in enumerate(zip(keys, steps)):
            accept(app, scene, key)
            fade = scene.look["fade"]
            app.cue_timing[key] = cue_playback.validate_timing({"fade_in": fade, "fade_out": fade,
                                                                "follow": float(seconds) if follow and index < len(steps) - 1 else None})
        if timeline:
            stack = list(app.cue_stack)
            at = timeline_model.length(stack, lambda key: cue_playback.timing_for(app, key)) + (1.0 if stack else 0.0)
            entries = [(b, s, t) for (b, s, _w), t in zip(stack, timeline_model.starts(stack))]
            for key, (scene, seconds) in zip(keys, steps):
                entries.append((*key, at))
                at += scene.look["fade"] + seconds
            app.cue_stack = timeline_model.from_starts(entries)
        app.refresh_executor_labels()
        if hasattr(app, "timeline_refresh"):
            app.timeline_refresh()
        return keys
    saved = app.programmer_state()
    undo = list(app.history.undo_stack)
    try:
        return _one_step(app, change)
    except Exception:
        app.restore_programmer(saved)                              # all or nothing
        _put_back(app.history.undo_stack, undo)
        raise


def to_programmer(app, scene):
    """Put a scene into the Programmer, as if the operator had set it: values and effect layers, one undo step.

    Refused while output is on, because the Programmer is what the lights would show."""
    scene = scene.checked()
    require_output_off(app)
    if not app.command_allowed("play"):
        raise ProposalError("This needs an operator who can run playback")

    def change():
        by_values = {}
        for name, levels in app.patch.levels.items():
            values = scene.values(name, levels)
            if values:
                by_values.setdefault(tuple(sorted(values.items())), []).append(name)
        for values, names in by_values.items():
            app.program_attributes(dict(values), names=names)
        if scene.look["position"]:
            _recall(app, scene.look["position"], scene.left)
        for layer in [layer.id for layer in app.effects.layers if layer.name.startswith(LAYER)]:
            app.effects.remove(layer)
        return _add_effects(app, scene, LAYER)
    count = _one_step(app, change)
    app.refresh_table()
    return count


LAYER = "Studio · "


def _new_name(name, used):
    used = {u.casefold() for u in used}
    return next(n for n in (name[:40], *(f"{name[:36]} {i}" for i in range(2, 999))) if n.casefold() not in used)


def to_palettes(app, scene):
    """Store a scene's colours and brightness as ordinary palettes of the show, under new names. Returns them in words.

    A palette is only stored, never recalled here; like everything of the studio it waits until output is off."""
    scene = scene.checked()
    require_output_off(app)
    from programmer import in_palette
    made = []
    for kind, word in (("Color", "colour"), ("Intensity", "brightness")):
        values = {name: {k: v for k, v in scene.values(name, levels).items() if in_palette(kind, k)} for name, levels in app.patch.levels.items()}
        values = {name: row for name, row in values.items() if row}
        if values:
            bank = app.palettes.setdefault(kind, {})
            title = _new_name(scene.look["name"], bank)
            bank[title] = values
            made.append(f"{word} palette “{title}”")
    if not made:
        raise ProposalError("This scene sets no colour and no brightness")
    return made


def to_effect_library(app, scene):
    """Store the scene's effects as presets in the operator's own effect library. Returns their names."""
    from effect_layers import LIBRARY, load_presets, save_preset
    scene = scene.checked()
    require_output_off(app)
    names = []
    for index, item in enumerate(scene.effects, 1):
        layer = EffectLayer(id=index, **item).validate()
        names.append(save_preset(_new_name(f"{scene.look['name']} {item['shape']}", {*LIBRARY, *load_presets()}), layer))
    if not names:
        raise ProposalError("This scene has no effects")
    return names


def accept(app, scene, key):
    """Record a scene as an ordinary, editable cue in an empty slot. One undo step; nothing is sent."""
    if key in app.cues:
        raise ProposalError(f"Cue {key[0]}.{key[1] + 1} already exists. Choose an empty one.")
    with preview(app, scene) as checked:
        import cue_playback
        levels = {name: dict(values) for name, values in app.patch.levels.items() if name not in checked.left}
        if not levels:
            raise ProposalError("Every light of this show is left alone, so there is nothing to record")
        layers = cue_playback.recorded_effects(app)
    before = app.programmer_state()
    app.cues[key], app.cue_effects[key] = levels, layers
    app.cue_names[key] = checked.look["name"]
    app.cue_timing[key] = cue_playback.validate_timing({"fade_in": checked.look["fade"], "fade_out": checked.look["fade"]})
    app.history.record(before, app.programmer_state())
    app.refresh_executor_labels()
    return key
