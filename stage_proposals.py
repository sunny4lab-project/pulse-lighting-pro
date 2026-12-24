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
ATTRIBUTES = {"Dimmer", "Red", "Green", "Blue", "White"}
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
            unknown = set(item) - {"shape", "rate", "depth", "spread", "colors", "direction", "grouping"}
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
                     list(self.order), self.recipe)

    def values(self, name, levels):
        """The channel values this scene sets on one light (never a service channel)."""
        look = dict(self.look)
        for part in self.parts:
            if name in part["names"]:
                look.update({k: part[k] for k in ("colour", "intensity") if part[k] is not None})
        values = service_template.look_values(look, levels)
        if not set(values) <= ATTRIBUTES:
            raise ProposalError(f"A suggestion may not set {sorted(set(values) - ATTRIBUTES)}")
        return values

    def effect_targets(self, shape, fixtures):
        """Lights an effect of this shape runs on, from left to right where that is known."""
        order = [n for n in self.order if n in fixtures] + [n for n in fixtures if n not in self.order]
        return [n for n in order if n not in self.still and all(a in fixtures[n].channels for a in NEEDS[KIND_OF[shape]])]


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
        service_template.recall_position(app, look["position"])
    for item in scene.effects:
        names = scene.effect_targets(item["shape"], app.patch.fixtures)
        if names:
            app.effects.add(item["shape"], names, name=f"{look['name']} · {item['shape']}",
                            **{k: v for k, v in item.items() if k != "shape"})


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


def accept(app, scene, key):
    """Record a scene as an ordinary, editable cue in an empty slot. One undo step; nothing is sent."""
    if key in app.cues:
        raise ProposalError(f"Cue {key[0]}.{key[1] + 1} already exists. Choose an empty one.")
    with preview(app, scene) as checked:
        import cue_playback
        levels = {name: dict(values) for name, values in app.patch.levels.items()}
        layers = cue_playback.recorded_effects(app)
    before = app.programmer_state()
    app.cues[key], app.cue_effects[key] = levels, layers
    app.cue_names[key] = checked.look["name"]
    app.cue_timing[key] = cue_playback.validate_timing({"fade_in": checked.look["fade"], "fade_out": checked.look["fade"]})
    app.history.record(before, app.programmer_state())
    app.refresh_executor_labels()
    return key
