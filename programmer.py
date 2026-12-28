"""Preview programming operations. These functions never arm DMX output."""
from collections import deque
from copy import deepcopy

import fixture_pixels

PALETTE_ATTRIBUTES = {
    "Color": {"Red", "Green", "Blue", "White", "ColorWheel"},
    "Position": {"Pan", "PanFine", "Tilt", "TiltFine"},
    "Beam": {"Zoom", "Focus", "Iris", "Frost", "Prism", "Shutter", "Strobe"},
    "Intensity": {"Dimmer", "DimmerFine"},
    "Gobo": {"Gobo", "GoboRotation"},
}


def in_palette(kind, key):
    """Does a palette of this kind keep this channel? Colour keeps every lamp colour a profile names, amber and UV as well."""
    return key in PALETTE_ATTRIBUTES[kind] or kind == "Color" and fixture_pixels.is_colour(key)


def split_palettes(palettes):
    """(as every version of Pulse can read them, the other lamps). An older Pulse refuses a whole show for a palette with a channel it
    does not know, so those stand apart in the show file, where it reads past them."""
    plain, lamps = {}, {}
    for kind, bank in palettes.items():
        plain[kind] = {title: {name: {k: v for k, v in row.items() if k in PALETTE_ATTRIBUTES[kind]} for name, row in rows.items()} for title, rows in bank.items()}
        for title, rows in bank.items():
            extra = {name: found for name, row in rows.items() if (found := {k: v for k, v in row.items() if k not in PALETTE_ATTRIBUTES[kind]})}
            if extra:
                lamps[title] = extra                              # only colour palettes have any
    return plain, lamps


def join_palettes(palettes, lamps):
    """The way back. What does not fit any more is left out; it must never stop a show from opening."""
    bank = palettes.get("Color", {})
    for title, rows in lamps.items() if isinstance(lamps, dict) else ():
        if title not in bank or not isinstance(rows, dict):
            continue
        for name, row in rows.items():
            if name in bank[title] and isinstance(row, dict):
                bank[title][name].update({k: v for k, v in row.items() if in_palette("Color", k) and type(v) is int and 0 <= v <= 255})
    return palettes


def apply_attributes(patch, values, targets=None):
    names = patch.fixtures if targets is None else targets
    for name in names:
        channels = patch.levels.get(name)
        if channels is not None:
            channels.update({key: value for key, value in values.get(name, {}).items() if key in channels})


def capture_palette(kind, patch, names):
    return {name: {key: value for key, value in patch.levels[name].items() if in_palette(kind, key)}
            for name in names if name in patch.levels}


def validate_palettes(palettes):
    if not isinstance(palettes, dict) or set(palettes) - PALETTE_ATTRIBUTES.keys():
        raise ValueError("Invalid palette categories")
    for kind, bank in palettes.items():
        if not isinstance(bank, dict):
            raise ValueError("Invalid palette bank")
        for title, fixtures in bank.items():
            if not 1 <= len(title) <= 80 or not isinstance(fixtures, dict):
                raise ValueError("Invalid palette name or fixture list")
            for attributes in fixtures.values():
                if (not isinstance(attributes, dict) or any(not in_palette(kind, key) for key in attributes)
                        or any(type(value) is not int or not 0 <= value <= 255 for value in attributes.values())):
                    raise ValueError("Invalid palette attributes")
    return palettes


def validate_timeline(timeline, cues):
    if not isinstance(timeline, list):
        raise ValueError("Invalid cue timeline")
    result = []
    for entry in timeline:
        if not isinstance(entry, (tuple, list)) or len(entry) != 3:
            raise ValueError("Invalid cue timeline entry")
        bank, slot, delay = entry
        if (type(bank) is not int or type(slot) is not int or (bank, slot) not in cues
                or type(delay) not in (int, float) or not 0 <= delay <= 3600):
            raise ValueError("Invalid cue timeline address or delay")
        result.append((bank, slot, delay))
    return result


# Cue transition timing (explicit, both directions):
#   intensity  (Dimmer, DimmerFine): rising values use the fade-in time, falling values the
#              fade-out time, so a look can fade up slowly and the old one drop quickly.
#   everything else (position, colour, beam, gobo, ...): the fade-in time in BOTH directions;
#              a head moving down or a colour channel falling is not "fading out".
INTENSITY_ATTRIBUTES = frozenset({"Dimmer", "DimmerFine"})


def transition_time(attribute, start, end, fade_in, fade_out):
    """Seconds an attribute takes to go from ``start`` to ``end`` in a cue transition."""
    if attribute in INTENSITY_ATTRIBUTES and end < start:
        return fade_out
    return fade_in


PAIRS = (("Pan", "PanFine"), ("Tilt", "TiltFine"), ("Dimmer", "DimmerFine"))


def crossfade(initial, target, elapsed, fade_in, fade_out):
    share_in = min(1, max(0, elapsed / fade_in)) if fade_in else 1            # the same for every light: worked out once
    share_out = min(1, max(0, elapsed / fade_out)) if fade_out else 1
    output = {}
    for name, attributes in initial.items():
        destination = target.get(name)
        levels = output[name] = dict(attributes)
        if not destination:
            continue
        for key, start in attributes.items():
            end = destination.get(key, start)
            if end != start:
                share = share_out if end < start and key in INTENSITY_ATTRIBUTES else share_in
                levels[key] = round(start + (end - start) * share)
        for coarse, fine in PAIRS:
            if fine in attributes and coarse in attributes:
                start = attributes[coarse] * 256 + attributes[fine]
                end = destination.get(coarse, attributes[coarse]) * 256 + destination.get(fine, attributes[fine])
                if end != start:
                    share = share_out if end < start and coarse in INTENSITY_ATTRIBUTES else share_in
                    levels[coarse], levels[fine] = divmod(round(start + (end - start) * share), 256)
    return output


def transition_length(fade_in, fade_out):
    """When a transition between any two looks is complete."""
    return max(fade_in, fade_out)


def _fade(start, end, elapsed, duration):
    proportion = min(1, max(0, elapsed / duration)) if duration else 1
    return round(start + (end - start) * proportion)


class ShowSnapshot:
    """The show's cue data for undo: cues, their effects, timing and names, the Timeline sequence
    and its settings. Cue entries are replaced, never edited in place, so references can be
    shared between snapshots: copying one is cheap whatever the size of the show."""
    __slots__ = ("cues", "cue_effects", "cue_timing", "cue_names", "cue_stack", "timeline")

    def __init__(self, cues, cue_effects, cue_timing, cue_names, cue_stack, timeline):
        self.cues, self.cue_effects, self.cue_timing = dict(cues), dict(cue_effects), dict(cue_timing)
        self.cue_names, self.cue_stack, self.timeline = dict(cue_names), tuple(cue_stack), tuple(timeline)

    def __eq__(self, other):
        return isinstance(other, ShowSnapshot) and all(
            getattr(self, key) == getattr(other, key) for key in self.__slots__)

    def __deepcopy__(self, _memo):
        return self                     # immutable by convention (see class doc)

    def renamed(self, rename_levels, rename_layers):
        copy = ShowSnapshot(self.cues, self.cue_effects, self.cue_timing, self.cue_names, self.cue_stack,
                            self.timeline)
        copy.cues = {key: rename_levels(values) for key, values in self.cues.items()}
        copy.cue_effects = {key: rename_layers(layers) for key, layers in self.cue_effects.items()}
        return copy


class ProgrammerHistory:
    """Bounded undo for programmer changes, using immutable snapshots per edit."""

    def __init__(self):
        self.undo_stack = deque(maxlen=100)
        self.redo_stack = deque(maxlen=100)

    def _kept(self, state):
        """The state as it is kept. A light that is as it was one step ago is that same table, not a copy: with thousands of lights
        a step costs what was changed. Nobody writes into a kept state (restore copies the values out)."""
        if not (isinstance(state, tuple) and state and isinstance(state[0], dict)):
            return deepcopy(state)
        last = self.undo_stack[-1] if self.undo_stack else None
        last = last[0] if isinstance(last, tuple) and last and isinstance(last[0], dict) else {}
        levels = {name: old if (old := last.get(name)) == row and old is not None else dict(row) if type(row) is dict else deepcopy(row) for name, row in state[0].items()}
        return levels, *deepcopy(state[1:])

    def record(self, before, after):
        if before != after:
            self.undo_stack.append(self._kept(before))
            self.redo_stack.clear()

    def undo(self, current):
        if self.undo_stack:
            self.redo_stack.append(self._kept(current))
            return self.undo_stack.pop()
        return None

    def redo(self, current):
        if self.redo_stack:
            self.undo_stack.append(self._kept(current))
            return self.redo_stack.pop()
        return None
