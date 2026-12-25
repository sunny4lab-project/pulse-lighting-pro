"""LED bars with separate segments, and fixtures without a dimmer of their own (Phase 6G). No Tk, no output.

A segment is a set of ordinary channels with fixed names: "Pixel 3 Red", "Pixel 3 Green", ... "Pixel 3 Dimmer". Only these
exact names count, so an older show in which somebody called a channel "Red 2" behaves as before.

A channel with offset 0 is *calculated*: Pulse has it, the fixture has not, and it is never sent.
  Dimmer   for a fixture whose chart has none: its level dims every colour channel, so masters, fades and blackout work;
  Red ...  for a bar whose colours exist only per segment: the colour of the whole bar.
Where the whole bar and a segment are both set, the brighter one wins, colour by colour. Effects come after that.
"""
import re

COLOURS = ("Red", "Green", "Blue", "White", "Amber", "UV", "Cyan", "Magenta", "Yellow", "Lime")
# Any other lamp colour a manual names: "Emitter Warm white", "Emitter Indigo" ... It is light, so it goes dark with a calculated
# dimmer and in blackout, rests at 0, and has a knob of its own. No other name is ever taken for one.
EMITTER = re.compile(r"^Emitter [^\s].{0,39}$")
PIXEL = re.compile(r"^Pixel ([1-9]\d{0,2}) (Dimmer|" + "|".join(COLOURS) + ")$")
CALCULATED = 0
MOST_PIXELS = 170                      # RGB segments in one universe
_layouts = {}


SEGMENTS = True             # False in the production candidate: there a bar is one light, and a "Pixel 3 Red" channel is only a name


def is_colour(name):
    """Is this channel a lamp colour: one of the usual ones, or one named in the profile as an emitter?"""
    return name in COLOURS or EMITTER.match(name) is not None


def emitters(channels):
    """The named emitters among these channels, in the order of the chart."""
    return sorted((name for name in channels if name[:8] == "Emitter " and EMITTER.match(name)), key=lambda name: channels[name])


def pixel_name(number, part):
    return f"Pixel {number} {part}"


def layout(channels):
    """What is special about a channel map: None for ordinary fixtures, else
    {"pixels": [(number, {part: channel name})], "dimmer": calculated?, "colours": calculated whole-bar colours}."""
    key = id(channels)
    held = _layouts.get(key)
    if held is not None and held[0] is channels and held[1] == len(channels):
        return held[2]
    pixels = {}
    for name in channels if SEGMENTS else ():
        match = PIXEL.match(name)
        if match:
            pixels.setdefault(int(match.group(1)), {})[match.group(2)] = name
    # Only a whole, regular set is a bar: 1, 2, 3 ... with the same parts. Anything else stays what it was: named, not driven.
    if len(pixels) < 2 or len(pixels) > MOST_PIXELS or sorted(pixels) != list(range(1, len(pixels) + 1)) \
            or len({frozenset(parts) for parts in pixels.values()}) > 1:
        pixels = {}
    dimmer = channels.get("Dimmer") == CALCULATED
    colours = tuple(c for c in COLOURS if channels.get(c) == CALCULATED)
    found = None
    if pixels or dimmer or colours:
        found = {"pixels": sorted(pixels.items()), "dimmer": dimmer, "colours": colours,
                 "real": (*(c for c in COLOURS if channels.get(c, CALCULATED) != CALCULATED), *(c for c in emitters(channels) if channels[c] != CALCULATED))}
    if len(_layouts) > 20000:
        _layouts.clear()
    _layouts[key] = (channels, len(channels), found)
    return found


def segments(channels):
    """Numbers of the segments, in order; [] for a fixture without."""
    found = layout(channels)
    return [number for number, _parts in found["pixels"]] if found else []


def check_channels(channels, footprint):
    """Raise ValueError unless this is a channel map Pulse can drive without guessing."""
    if not isinstance(channels, dict) or any(type(o) is not int or not CALCULATED <= o <= footprint for o in channels.values()):
        raise ValueError("Invalid channel offsets")
    real = [offset for offset in channels.values() if offset != CALCULATED]
    if len(real) != len(set(real)) or not real:
        raise ValueError("Invalid channel offsets")
    found = layout(channels)
    calculated = {name for name, offset in channels.items() if offset == CALCULATED}
    if not calculated and not found:
        return
    pixels = found["pixels"] if found else []
    lit = {part for _n, parts in pixels for part in parts} | {c for c in channels if is_colour(c) and channels[c] != CALCULATED}
    if calculated - {"Dimmer", *COLOURS}:
        raise ValueError(f"Only a dimmer or a colour can be calculated, not {sorted(calculated - {'Dimmer', *COLOURS})[0]}")
    if "Dimmer" in calculated and not lit:
        raise ValueError("A calculated dimmer needs colour channels or segments to dim")
    in_pixels = {part for _n, parts in pixels for part in parts}
    if (calculated - {"Dimmer"}) - in_pixels:
        raise ValueError("A calculated colour needs segments that have this colour")


def complete(channels):
    """The map with the calculated channels it needs: a dimmer, and whole-bar colours for a bar that has only segments."""
    result = dict(channels)
    parts = {match.group(2) for match in map(PIXEL.match, channels) if match} if SEGMENTS else set()
    if "Dimmer" not in result and (parts or any(map(is_colour, result))):
        result["Dimmer"] = CALCULATED
    for colour in COLOURS:
        if colour in parts and colour not in result:
            result[colour] = CALCULATED
    return result


def start_levels(channels):
    """Levels of a newly patched fixture: dark and centred. A segment's own dimmer stands open: the whole bar is dark."""
    if not segments(channels):
        return {name: 128 if name in ("Pan", "Tilt") else 0 for name in channels}
    return {name: 128 if name in ("Pan", "Tilt") else 255 if (m := PIXEL.match(name)) and m.group(2) == "Dimmer" else 0 for name in channels}


def real_channels(channels):
    """{name: offset} of the channels the fixture really has."""
    return channels if layout(channels) is None else {name: offset for name, offset in channels.items() if offset != CALCULATED}


def is_segment(name):
    """Has this channel the name of a segment's colour or intensity?"""
    return SEGMENTS and PIXEL.match(name) is not None


def may_send(name, channels):
    """A segment's channels are colour and intensity, nothing else: they may be sent like the whole fixture's, when the set is whole."""
    found = layout(channels) if PIXEL.match(name) else None
    return found is not None and any(name in parts.values() for _n, parts in found["pixels"])


def merge(values, found, effects=None):
    """The segments' final values before the calculated dimmer; ``values`` is changed. Returns the names an effect changed.

    ``effects``: {number: {"colour": [((r, g, b), weight)], "factor": f}} from effect_layers."""
    changed, whole = set(), {colour: values[colour] for colour in found["colours"]}
    sums, lit = {}, 0
    for number, parts in found["pixels"]:
        for colour, level in whole.items():
            name = parts.get(colour)
            if name is not None and level > values[name]:
                values[name] = level
        entry = effects.get(number) if effects else None
        if entry:
            if entry["colour"] and "Red" in parts and "Green" in parts and "Blue" in parts:
                rgb = [values[parts[c]] for c in ("Red", "Green", "Blue")]
                for target, weight in entry["colour"]:
                    rgb = [now + (goal - now) * weight for now, goal in zip(rgb, target)]
                for colour, level in zip(("Red", "Green", "Blue"), rgb):
                    values[parts[colour]] = max(0, min(255, round(level)))
                    changed.add(parts[colour])
            if entry["factor"] != 1.0:
                dims = [parts["Dimmer"]] if "Dimmer" in parts else parts.values()
                for name in dims:
                    values[name] = max(0, min(255, round(values[name] * entry["factor"])))
                    changed.add(name)
        open_ = values[parts["Dimmer"]] / 255 if "Dimmer" in parts else 1.0
        for part, name in parts.items():
            if part != "Dimmer":
                sums[part] = sums.get(part, 0) + values[name] * open_
        lit += 1
    for colour in found["colours"]:                         # what views with one colour per fixture show: the average
        values[colour] = round(sums.get(colour, 0) / max(1, lit))
    return changed


def physical(values, level, channels):
    """The values as they are sent: a calculated dimmer dims every colour (or every segment dimmer). A copy when needed."""
    found = layout(channels)
    if found is None or not found["dimmer"]:
        return values
    values, share = dict(values), max(0, min(255, level)) / 255
    for colour in found["real"]:
        values[colour] = round(values[colour] * share)
    for _number, parts in found["pixels"]:
        for name in ([parts["Dimmer"]] if "Dimmer" in parts else parts.values()):
            values[name] = round(values[name] * share)
    return values


def segment_colours(values, level, channels):
    """[(r, g, b), brightness 0-1] of each segment, for drawing: white is added to all three, amber as amber light."""
    found = layout(channels)
    result = []
    for _number, parts in (found["pixels"] if found else ()):
        get = lambda part: values.get(parts[part], 0) if part in parts else 0
        white, amber = get("White"), get("Amber")
        colour = (get("Red") + white + amber, get("Green") + white + round(amber * .6), get("Blue") + white) if set(parts) - {"Dimmer"} else (255, 244, 229)
        own = get("Dimmer") / 255 if "Dimmer" in parts else 1.0
        result.append((tuple(min(255, c) for c in colour), own * max(0, min(255, level)) / 255))
    return result


def spread_colour(channels, colours):
    """Values for a still gradient over the segments: {channel: value} from two or more (r, g, b)."""
    found, values = layout(channels), {}
    pixels = found["pixels"] if found else []
    for index, (_number, parts) in enumerate(pixels):
        at = index / max(1, len(pixels) - 1) * (len(colours) - 1)
        low = min(int(at), len(colours) - 2) if len(colours) > 1 else 0
        one, two = colours[low], colours[min(low + 1, len(colours) - 1)]
        for part, a, b in zip(("Red", "Green", "Blue"), one, two):
            if part in parts:
                values[parts[part]] = round(a + (b - a) * (at - low))
    return values


def from_slots(channels, read):
    """{channel: value} as it stands on the line; a calculated dimmer reads as full, because the colours are dimmed already."""
    values = {name: read(offset) for name, offset in channels.items() if offset != CALCULATED}
    found = layout(channels)
    if found is not None:
        for colour in found["colours"]:
            values[colour] = 0
        merge(values, found)
        if found["dimmer"]:
            values["Dimmer"] = 255
    return values
