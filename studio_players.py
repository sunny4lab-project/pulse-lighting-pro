"""What the Stage Studio's picture plays (Phase 6): a suggested scene, a stored cue, or what the console shows now. No Tk.

A scene and a cue play on copies. "Console now" only reads. None of them can change the show or the output.
Each player gives frame(now) -> {fixture: (colour, brightness 0-1, sway x, sway y)} and levels(fixture) for where a head points.
"""
from types import SimpleNamespace

import color_mix
import fixture_pixels
import lighting_state
from effect_layers import EffectEngine


def _frame(patch, moves, now, dimmers=None, bars=None):
    """``bars``, when given, receives {fixture: [(colour, brightness) of each segment]}."""
    result = {}
    for name, levels in patch.levels.items():
        dimmer = levels.get("Dimmer", 255) if dimmers is None else dimmers[name]
        values, level, _changed = lighting_state.resolve(patch, {name: dimmer}, now, names=[name], layers=moves)[name]
        channels = patch.fixtures[name].channels
        if bars is not None and fixture_pixels.segments(channels):
            bars[name] = fixture_pixels.segment_colours(values, level, channels)
        white, amber = values.get("White", 0), values.get("Amber", 0)
        colour = tuple(min(255, round(values.get(k, 0) + white + amber * share)) for k, share in (("Red", 1), ("Green", .6), ("Blue", 0)))
        if any(k not in ("White", "Amber") for k in values if color_mix.tint(k)):
            colour = tuple(min(255, round(c)) for c in color_mix.seen(values))         # lime, warm and cool white shine too
        elif not {"Red", "Green", "Blue"} & set(levels):
            colour = (255, 244, 229)                             # a lamp without colour channels shines white
        sway = moves.get(name, {}).get("move", (0, 0))
        result[name] = (colour, level / 255, sway[0] / 127, sway[1] / 127)
    return result


class ScenePlayer:
    """Plays one suggested scene on a copy of the patch."""

    def __init__(self, patch, scene):
        levels = {name: dict(values) for name, values in patch.levels.items()}
        for name in levels:
            levels[name].update(scene.values(name, levels[name]))
        self.patch = SimpleNamespace(fixtures=dict(patch.fixtures), levels=levels, blackout=False)
        self.engine, self.moving = EffectEngine(), False
        for item in scene.effects:
            names = scene.effect_targets(item["shape"], patch.fixtures)
            if names:
                self.moving = True
                self.engine.add(item["shape"], names, **{k: v for k, v in item.items() if k != "shape"})

    def frame(self, now):
        self.engine.step(now)
        self.bars = {}
        return _frame(self.patch, self.engine.contributions(self.patch), now, bars=self.bars)

    def levels(self, name):
        return self.patch.levels.get(name, {})

    def still(self):
        """The scene without its effects: what the camera check looks at."""
        return {n: (f[0], f[1]) for n, f in _frame(self.patch, {}, 0.0).items()}


class CuePlayer(ScenePlayer):
    """Plays a stored cue of the show on a copy."""

    def __init__(self, app, key):
        levels = {name: dict(values) for name, values in app.patch.levels.items()}
        for name, values in app.cues[key].items():
            if name in levels:
                levels[name].update({k: v for k, v in values.items() if k in levels[name]})
        self.patch = SimpleNamespace(fixtures=dict(app.patch.fixtures), levels=levels, blackout=False,
                                     group=lambda name: app.patch.group(name))
        self.engine = EffectEngine()
        self.engine.load(app.cue_effects.get(key) or [])
        self.moving = bool(self.engine.layers)


class LivePlayer:
    """Follows the Programmer, the running cue and the effects as the console has them. Reads; never steps or sets anything."""

    def __init__(self, app):
        self.app, self.moving = app, True

    def frame(self, now):
        patch, self.bars = self.app.patch, {}
        if patch.blackout:
            return {}
        from playback_mix import mix_levels
        app = self.app
        mixed = mix_levels(patch, app.cues, app.faders, app.flashes, app.group_masters, app.master.get())
        return _frame(patch, app.effects.contributions(patch), now, mixed, self.bars)

    def levels(self, name):
        return self.app.patch.levels.get(name, {})
