"""Authoritative resolved lighting state: programmer + playback + running effects.

One function, resolve(), produces each fixture's attribute values and intensity.
The Visualizer draws it and Installation Output encodes it, so the stage view and
the physical DMX (USB, Art-Net, sACN) come from the same computation.

Layers, in order (no Tk; reads plain values from the console):
1. Programmer attribute values (patch.levels) and the playback intensity mix.
2. Movement effect: offsets pan/tilt from the programmed position, exactly as the
   preview always did ((m-128)/255 of the full range), written as 16-bit when the
   fixture has fine channels.
3. Intensity / colour effects (Pulse, Intensity Chase, Color Fade, Rainbow, Random,
   Color Chase).

Effect timing (EffectClock): the phase is integrated, so changing the rate never makes
heads jump, and movement fades in and out over MOVEMENT_FADE seconds instead of
snapping by the full depth when a pattern starts, stops or changes.
4. Pixel Map layer while the Pixel Map is animating live.

Blackout stops every effect here, and the output session still sends the reviewed
safe frame while its blackout is latched. Automated Director looks are not part of
this state (they stay a preview aid and are removed by Manual override).
"""
import colorsys
import math

import fixture_pixels

from show_engine import movement_positions

COLOR_EFFECTS = ("Color Fade", "Rainbow", "Random", "Color Chase")
INTENSITY_EFFECTS = ("Pulse", "Intensity Chase")
# Saturated steps for Color Chase (RGB; a White channel keeps its programmed value).
CHASE_COLORS = ((255, 0, 0), (255, 140, 0), (0, 255, 0), (0, 200, 255), (0, 0, 255), (200, 0, 255))
MOVEMENT_FADE = 1.0


def dt_ok(last, elapsed):
    return last is not None and elapsed >= last - .25


class EffectClock:
    """Effect phase and movement amount for one console.

    ``cycles`` is the integral of rate over time, so a rate change keeps the phase continuous.
    The movement pattern fades out before it changes and fades in after, so heads never jump
    by the effect depth. A restart (effect_start reset) begins a fresh fade-in at time zero.
    """
    def __init__(self):
        self.last = None
        self.started = None
        self.cycles = 0.0
        self.shown = "Static"
        self.amount = 0.0

    def step(self, elapsed, pattern, rate):
        elapsed = max(0.0, float(elapsed))
        # Several views sample this clock with their own "now", a few milliseconds apart; only a
        # clear step back (effect_start was reset) counts as a restart.
        if self.last is None or elapsed < self.last - .25:
            # First use or a restart: as if the pattern started when the effect clock started.
            self.cycles = elapsed * rate
            self.shown = pattern
            self.amount = 0.0 if pattern == "Static" else min(1.0, elapsed / MOVEMENT_FADE)
        else:
            dt = max(0.0, elapsed - self.last)
            self.cycles += dt * rate
            change = dt / MOVEMENT_FADE
            if pattern != self.shown and self.shown != "Static":
                self.amount = max(0.0, self.amount - change)
                if self.amount == 0.0:
                    self.shown = pattern
            else:
                self.shown = pattern
                self.amount = 0.0 if pattern == "Static" else min(1.0, self.amount + change)
        self.last = max(elapsed, self.last or 0.0) if dt_ok(self.last, elapsed) else elapsed
        return self.cycles, self.shown, self.amount


def intensity_effect(effect, level, cycles, index, count):
    """Intensity effects. ``cycles`` is effect time multiplied by rate (see EffectClock)."""
    if effect == "Pulse":
        return round(level * (.55 + .45 * math.cos(cycles * math.tau)))
    if effect == "Intensity Chase":
        count = max(1, count)
        return level if int(math.floor(cycles * count)) % count == index % count else 0
    return level


def effect_order(patch):
    """Stable index of every fixture in the whole patch (not one Visualizer page)."""
    return {name: index for index, name in enumerate(patch.fixtures)}


def _offset_axis(values, axis, offset):
    fine = axis + "Fine"
    if fine in values:
        value = max(0, min(65535, values.get(axis, 128) * 256 + values[fine] + offset * 257))
        values[axis], values[fine] = value >> 8, value & 0xFF
    else:
        values[axis] = max(0, min(255, values.get(axis, 128) + offset))


def color_effect(effect, rate, index, elapsed):
    if effect == "Color Chase":
        step = int(math.floor(elapsed * rate * len(CHASE_COLORS))) + index
        return dict(zip(("Red", "Green", "Blue"), CHASE_COLORS[step % len(CHASE_COLORS)]))
    hue = elapsed * rate
    if effect == "Rainbow":
        hue += index * .137
    elif effect == "Random":
        hue = math.floor(hue * 3) * .618034 + index * .381966
    return dict(zip(("Red", "Green", "Blue"),
                    (round(channel * 255) for channel in colorsys.hsv_to_rgb(hue % 1, .91, 1))))


HIGHLIGHT = {"Red": 255, "Green": 255, "Blue": 255, "White": 255, "Amber": 255}


def apply_layers(values, level, entry, offset_axis):
    from effect_layers import apply
    globals()["apply_layers"] = apply          # import once, then call directly
    return apply(values, level, entry, offset_axis)


def resolve(patch, intensities, elapsed, *, names=None, pattern="Static", rate=.5, depth=32, spread=360,
            phase=0, effect=None, pixel_layer=None, highlight=(), layers=None):
    """{name: (values, level, effect_attributes)} for the requested fixtures.

    effect_attributes is the set of attributes an effect changed this frame, so the
    output can keep effect values inside reviewed ranges.
    """
    names = list(patch.fixtures) if names is None else list(names)
    order = effect_order(patch)
    moving = pattern != "Static" and not patch.blackout
    motion = {}
    if moving:
        movable = [name for name in patch.fixtures if {"Pan", "Tilt"} <= patch.levels[name].keys()]
        rank = {name: i for i, name in enumerate(movable)}
        for name in names:
            if name in rank:
                try:
                    (motion[name],) = movement_positions(1, elapsed, pattern, rate, depth, spread, phase,
                                                         start=rank[name], total=len(movable))
                except ValueError:
                    motion.clear()   # out-of-range effect settings: no movement rather than a fault
                    break
    pixels, fade = {}, None
    if pixel_layer is not None and not patch.blackout:
        owner = getattr(pixel_layer, "__self__", None)
        try:
            if hasattr(owner, "over"):                    # pixel_looks.Fade: it mixes with the colours below, light by light
                pixels, fade = owner.parts(), owner
            else:
                pixels = pixel_layer() or {}
        except Exception:
            pixels, fade = {}, None
    resolved = {}
    for name in names:
        values = dict(patch.levels[name])
        level = intensities.get(name, 0)
        changed = set()
        if not patch.blackout:
            if name in motion:
                pan, tilt = motion[name]
                _offset_axis(values, "Pan", pan - 128)
                _offset_axis(values, "Tilt", tilt - 128)
                changed |= {"Pan", "Tilt", "PanFine", "TiltFine"} & values.keys()
            if effect in INTENSITY_EFFECTS:
                level = intensity_effect(effect, level, elapsed * rate, order.get(name, 0), len(order))
                changed.add("Dimmer")
            elif effect in COLOR_EFFECTS and {"Red", "Green", "Blue"} <= values.keys():
                values.update(color_effect(effect, rate, order.get(name, 0), elapsed))
                changed |= {"Red", "Green", "Blue"}
            if fade is not None:
                colours = fade.over(pixels, name, values)
                values.update(colours)
                changed |= colours.keys()
            elif name in pixels:
                colours = {key: value for key, value in pixels[name].items() if key in values}
                values.update(colours)
                changed |= colours.keys()
            if layers and name in layers:
                # Effect layers (effect_layers.py): movement adds, colour blends, intensity
                # multiplies, in layer order; only attributes the fixture has are touched.
                level, touched = apply_layers(values, level, layers[name], _offset_axis)
                changed |= touched
        if name in highlight and not patch.blackout:
            # Highlight: a temporary live override (full intensity, open white) that is never
            # recorded into the programmer or a cue; releasing it returns the fixture's look.
            values.update({key: value for key, value in HIGHLIGHT.items() if key in values})
            level = 255
            changed |= {"Dimmer", *(HIGHLIGHT.keys() & values.keys())}
        special = fixture_pixels.layout(patch.fixtures[name].channels) if name in patch.fixtures else None
        if special is not None and special["pixels"]:
            entry = layers.get(name) if layers and not patch.blackout and name not in highlight else None
            changed |= fixture_pixels.merge(values, special, entry.get("pixels") if entry else None)
            changed |= {key for _n, parts in special["pixels"] for key in parts.values()} if changed else set()
        resolved[name] = (values, max(0, min(255, int(level))), changed)
    return resolved


def resolve_app(app, intensities, elapsed, names=None):
    """resolve() with the console's current effect settings and effect layers."""
    raw_elapsed = elapsed
    engine = getattr(app, "effects", None)
    try:
        if engine is not None:
            # The console's quick effect is an engine layer (cue_playback.sync_quick_effect): the
            # old generator below only serves headless callers that have no engine.
            params = dict(pattern="Static")
        else:
            params = dict(pattern=app.pattern.get(), rate=float(app.effect_rate.get()),
                          depth=int(app.effect_depth.get()), spread=int(app.effect_spread.get()),
                          phase=int(app.effect_phase.get()))
    except Exception:
        params = dict(pattern="Static")
    clock = getattr(app, "effect_clock", None)
    if clock is None:
        clock = EffectClock()
        try:
            app.effect_clock = clock
        except AttributeError:
            pass
    started = getattr(app, "effect_start", None)
    if getattr(clock, "started", None) != started:
        # effect_start was reset (an effect started or restarted): a fresh fade-in from zero,
        # however soon after the previous one (a time comparison alone missed quick restarts).
        clock.last, clock.started = None, started
    rate = params.get("rate", .5)
    if 0 <= rate <= 10:
        cycles, shown, amount = clock.step(elapsed, params["pattern"], rate)
        params.update(pattern=shown, rate=1.0, depth=round(params.get("depth", 32) * amount))
        elapsed = cycles
    layers = None
    if engine is not None and engine.layers:
        now = (started if isinstance(started, (int, float)) else 0.0) + raw_elapsed
        engine.step(now)                       # timing runs on in blackout; blackout wins below
        if not app.patch.blackout:
            layers = engine.contributions(app.patch)
    legacy_effect = None if engine is not None else getattr(app, "preview_effect_name", None)
    highlight = getattr(app, "highlight", ()) or ()
    resolved = resolve(app.patch, intensities, elapsed, names=names, effect=legacy_effect,
                       pixel_layer=getattr(app, "pixel_layer", None), highlight=highlight, layers=layers, **params)
    if getattr(app, "music", None) is not None and not app.patch.blackout:
        from music_deck import share_of
        found = share_of(app)                  # with the music: light is only taken away, last of all
        for lights, left, lowest in found or ():
            for name in lights:
                if name in resolved and name not in highlight:
                    values, level, changed = resolved[name]
                    resolved[name] = values, max(int(level * left), min(level, lowest)), changed | {"Dimmer"}
    return resolved
