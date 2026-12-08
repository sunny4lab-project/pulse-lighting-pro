"""Authoritative resolved lighting state: programmer + playback + running effects.

One function, resolve(), produces each fixture's attribute values and intensity.
The Visualizer draws it and Installation Output encodes it, so the stage view and
the physical DMX (USB, Art-Net, sACN) come from the same computation.

Layers, in order (no Tk; reads plain values from the console):
1. Programmer attribute values (patch.levels) and the playback intensity mix.
2. Movement effect: offsets pan/tilt from the programmed position, exactly as the
   preview always did ((m-128)/255 of the full range), written as 16-bit when the
   fixture has fine channels.
3. Intensity / colour effects (Pulse, Color Fade, Rainbow, Random).
4. Pixel Map layer while the Pixel Map is animating live.

Blackout stops every effect here, and the output session still sends the reviewed
safe frame while its blackout is latched. Automated Director looks are not part of
this state (they stay a preview aid and are removed by Manual override).
"""
import colorsys
import math

from show_engine import movement_positions

COLOR_EFFECTS = ("Color Fade", "Rainbow", "Random")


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
    hue = elapsed * rate
    if effect == "Rainbow":
        hue += index * .137
    elif effect == "Random":
        hue = math.floor(hue * 3) * .618034 + index * .381966
    return dict(zip(("Red", "Green", "Blue"),
                    (round(channel * 255) for channel in colorsys.hsv_to_rgb(hue % 1, .91, 1))))


def resolve(patch, intensities, elapsed, *, names=None, pattern="Static", rate=.5, depth=32, spread=360,
            phase=0, effect=None, pixel_layer=None):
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
    pixels = {}
    if pixel_layer is not None and not patch.blackout:
        try:
            pixels = pixel_layer() or {}
        except Exception:
            pixels = {}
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
            if effect == "Pulse":
                level = round(level * (.55 + .45 * math.cos(elapsed * math.tau * rate)))
                changed.add("Dimmer")
            elif effect in COLOR_EFFECTS and {"Red", "Green", "Blue"} <= values.keys():
                values.update(color_effect(effect, rate, order.get(name, 0), elapsed))
                changed |= {"Red", "Green", "Blue"}
            if name in pixels:
                colours = {key: value for key, value in pixels[name].items() if key in values}
                values.update(colours)
                changed |= colours.keys()
        resolved[name] = (values, max(0, min(255, int(level))), changed)
    return resolved


def resolve_app(app, intensities, elapsed, names=None):
    """resolve() with the console's current effect settings."""
    try:
        params = dict(pattern=app.pattern.get(), rate=float(app.effect_rate.get()), depth=int(app.effect_depth.get()),
                      spread=int(app.effect_spread.get()), phase=int(app.effect_phase.get()))
    except Exception:
        params = dict(pattern="Static")
    return resolve(app.patch, intensities, elapsed, names=names, effect=getattr(app, "preview_effect_name", None),
                   pixel_layer=getattr(app, "pixel_layer", None), **params)
