"""One colour, made with every lamp a light has: red, green, blue, white, warm and cool white, amber, lime. No Tk, no output.

The part of a colour that one of the light's own lamps can make goes to that lamp, and red, green and blue make the rest. A warm
colour comes from the warm white lamp instead of three coloured ones: fuller, and truer on faces.

What it never touches: UV and lamps whose colour a name does not tell ("Emitter Indigo"), because nobody can say what they add to a
colour one sees; and cyan, magenta and yellow, which are lamps in one light and filters in another. Those keep what was set by hand.
How the lamps look (TINTS) is a usual value for each kind, not a measurement of one light."""
import re

RGB = ("Red", "Green", "Blue")
WHITE, WARM, COOL = (1.0, 1.0, 1.0), (1.0, .78, .52), (.86, .93, 1.0)
TINTS = {"White": WHITE, "Amber": (1.0, .55, 0.0), "Lime": (.7, 1.0, 0.0)}
MODES = ("Automatic", "All lamps", "Red, green and blue only")
_WORDS = ((re.compile(r"\bwarm\b", re.I), WARM), (re.compile(r"\b(cool|cold)\b", re.I), COOL), (re.compile(r"\bamber\b", re.I), TINTS["Amber"]),
          (re.compile(r"\blime\b", re.I), TINTS["Lime"]), (re.compile(r"\bwhite\b", re.I), WHITE))
_known = {}


def tint(name):
    """The colour of a lamp beside red, green and blue; None when its name does not tell."""
    if name in TINTS:
        return TINTS[name]
    if name[:8] != "Emitter ":
        return None
    if name not in _known:
        if len(_known) > 2000:
            _known.clear()
        _known[name] = next((found for word, found in _WORDS if word.search(name[8:])), None)
    return _known[name]


def lamps(channels):
    """{tint: [channel names]} of the lamps that are mixed in."""
    found = {}
    for name in channels:
        colour = tint(name)
        if colour is not None:
            found.setdefault(colour, []).append(name)
    return found


def _warmth(colour):
    return (colour[0] - colour[2]) / max(colour)


def tunable(channels):
    """A white light with two or more kinds of white and no red, green and blue: it goes from cool to warm."""
    return not set(RGB) & set(channels) and len(lamps(channels)) > 1


def can(channels, mode="Automatic"):
    """Does the colour picker do something for this light?"""
    return set(RGB) <= set(channels) or mode != MODES[2] and tunable(channels)


def mixes(channels, mode="Automatic"):
    """Are other lamps mixed in? Automatic leaves lights with red, green, blue and plain white as they always were: there the white is
    a knob of its own."""
    if mode == MODES[2]:
        return False
    if tunable(channels):
        return True
    return set(RGB) <= set(channels) and any(mode == "All lamps" or colour != WHITE or names != ["White"] for colour, names in lamps(channels).items())


def _between_whites(rgb, found):
    """Two neighbouring whites, as warm as the colour asked for, the stronger one full. {} for a colour that is no white."""
    most = max(rgb)
    if not most:
        return {name: 0 for names in found.values() for name in names}
    wanted = _warmth(rgb)
    if rgb[1] < min(rgb[0], rgb[2]) * .97 or wanted < -.3 or rgb[1] < .5 * most or rgb[1] > max(rgb[0], rgb[2]) * 1.05:
        return {}
    order = sorted(found, key=_warmth)
    wanted = min(max(wanted, _warmth(order[0])), _warmth(order[-1]))
    shares = dict.fromkeys(order, 0.0)
    for low, high in zip(order, order[1:]):
        a, b = _warmth(low), _warmth(high)
        if a <= wanted <= b:
            part = (wanted - a) / (b - a)
            shares[low], shares[high] = 1 - part, part
            break
    full = max(shares.values())
    return {name: round(most * share / full) for colour, share in shares.items() for name in found[colour]}


def mix(channels, rgb, mode="All lamps"):
    """{channel: 0-255} that makes the colour (r, g, b) on a light with these channels; {} when it cannot."""
    if not mixes(channels, mode):
        return dict(zip(RGB, rgb)) if set(RGB) <= set(channels) else {}
    found = lamps(channels)
    if tunable(channels):
        return _between_whites(rgb, found)
    left, result, waiting = [float(v) for v in rgb], {}, dict(found)
    while waiting:
        reach = {colour: min(255.0, *(have / part for have, part in zip(left, colour) if part)) for colour in waiting}
        best = max(waiting, key=lambda colour: reach[colour] * sum(colour))     # the lamp that makes the largest part of what is left
        for name in waiting.pop(best):
            result[name] = round(reach[best])
        left = [max(0.0, have - reach[best] * part) for have, part in zip(left, best)]
    result.update(zip(RGB, map(round, left)))
    return result


def seen(values):
    """(r, g, b), 0-255, that the lamps of a light make together: the way back from ``mix``."""
    total = [values.get(key, 0) for key in RGB]
    for name, value in values.items():
        colour = tint(name) if value else None
        if colour is not None:
            total = [have + value * part for have, part in zip(total, colour)]
    return tuple(min(255, round(v)) for v in total)
