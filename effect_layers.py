"""Layered effects engine (no Tk, no output).

An EffectLayer runs one movement, colour or intensity shape on its own ordered fixtures, with its
own speed, depth, phase, spread, direction, grouping and offset. Any number of layers run at once;
lighting_state.resolve applies them after the programmer values and the quick Programmer effect,
so the Visualizer and DMX output receive the same resolved values.

How overlapping layers combine (deterministic, by layer order FX 01, FX 02 ...):
  movement   offsets add up (two layers on one head move it by both), then clamp to the DMX range;
  colour     each layer blends towards its colour by its depth; a later layer at full depth wins;
  intensity  factors multiply (a 50 % pulse under a chase dims the lit step by half).
So no layer silently replaces another of a different kind, and same-kind overlaps are reported by
``overlaps()`` for the assignments strip.

Parameters
  rate       cycles per second (0-10); changing it keeps the phase continuous.
  depth      0-100 % of the attribute's range (movement: of 127 coarse steps either side).
  phase      start phase, degrees.
  spread     phase spread across the layer's fixtures, degrees (0 = all together).
  direction  Forward, Reverse (the chase runs the other way) or Bounce (back and forth).
  grouping   Sequential, Odd/Even (two interleaved groups) or Mirror (fixture i and n-1-i together,
             symmetrical from the outside in).
  offset     phase offset of the second Odd/Even group, degrees (180 = alternating).
Start, stop and bypass fade over FADE seconds; depth, spread, phase and offset glide to new values
over the same time, so live edits never jump. Pause freezes the phase and holds the look.
"""
from group_paths import inside
import colorsys
import itertools
import math
from dataclasses import asdict, dataclass, field, fields

import fixture_pixels
from lighting_state import CHASE_COLORS

FADE = 1.0
SHAPES = {
    "movement": ("Circle", "Figure eight", "Wave", "Sweep", "Fan", "Tilt sweep", "Chase", "Random movement"),
    "colour": ("Color Chase", "Rainbow", "Color Wave", "Gradient", "Alternate Colors", "Random"),
    "intensity": ("Intensity Chase", "Pulse", "Alternate Intensity"),
}
KIND_OF = {shape: kind for kind, shapes in SHAPES.items() for shape in shapes}
KIND_LABEL = {"movement": "Movement", "colour": "Colour", "intensity": "Intensity"}
DIRECTIONS = ("Forward", "Reverse", "Bounce")
GROUPINGS = ("Sequential", "Odd/Even", "Mirror")
STATES = ("running", "paused", "stopped")
MOVEMENT_ATTRIBUTES = ("Pan", "Tilt")
COLOUR_ATTRIBUTES = ("Red", "Green", "Blue")
COLOUR_SET = frozenset(COLOUR_ATTRIBUTES)
LIMITS = {"rate": (0.0, 10.0), "depth": (0.0, 100.0), "phase": (0.0, 360.0), "spread": (0.0, 720.0),
          "offset": (0.0, 360.0)}
GLIDE = ("depth", "spread", "phase", "offset")


def _clamp(value, low, high):
    return max(low, min(high, value))


@dataclass
class EffectLayer:
    id: int
    shape: str
    targets: tuple = ()               # ordered fixture names (selection order drives the chase)
    group: str = ""                   # or a fixture group, followed live in patch order
    name: str = ""
    rate: float = .5
    depth: float = 50.0
    phase: float = 0.0
    spread: float = 360.0
    direction: str = "Forward"
    grouping: str = "Sequential"
    offset: float = 180.0
    colors: tuple = ((255, 0, 0), (0, 0, 255))
    state: str = "running"
    bypass: bool = False
    source: str = ""                  # "programmer": the quick effect of the Programmer page
    pixels: bool = False              # run through the segments of LED bars; a light without segments counts as one
    # runtime (not saved)
    cycles: float = field(default=0.0, compare=False, repr=False)
    amount: float = field(default=0.0, compare=False, repr=False)
    shown: dict = field(default_factory=dict, compare=False, repr=False)
    fade_in: float = field(default=FADE, compare=False, repr=False)     # cue timing, seconds
    fade_out: float = field(default=FADE, compare=False, repr=False)
    ending: bool = field(default=False, compare=False, repr=False)      # removed once faded out

    @property
    def kind(self):
        return KIND_OF[self.shape]

    @property
    def label(self):
        return self.name or self.shape

    def validate(self):
        if self.shape not in KIND_OF:
            raise ValueError(f"Unknown effect shape {self.shape!r}")
        if self.direction not in DIRECTIONS or self.grouping not in GROUPINGS or self.state not in STATES:
            raise ValueError("Unknown effect direction, grouping or state")
        for key, (low, high) in LIMITS.items():
            value = float(getattr(self, key))
            if not low <= value <= high or math.isnan(value):
                raise ValueError(f"Effect {key} must be {low:g}-{high:g}")
            setattr(self, key, value)
        colors = tuple(tuple(int(c) for c in colour) for colour in self.colors)
        if not 1 <= len(colors) <= 12 or any(len(c) != 3 or not all(0 <= v <= 255 for v in c) for c in colors):
            raise ValueError("Effect colours must be 1-12 RGB triples of 0-255")
        self.colors = colors
        self.targets = tuple(str(name) for name in self.targets)
        self.group = str(self.group or "")
        self.name = str(self.name or "")[:40]
        self.bypass = bool(self.bypass)
        self.pixels = bool(self.pixels) and self.kind != "movement"
        if self.source not in ("", "programmer"):
            raise ValueError("Unknown effect layer source")
        return self

    def settings(self):
        """The saved part (show files, presets, undo)."""
        data = {f.name: getattr(self, f.name) for f in fields(self) if f.compare}
        data["targets"], data["colors"] = list(self.targets), [list(c) for c in self.colors]
        if not self.pixels:
            del data["pixels"]             # shows without segment effects stay byte for byte as they were
        return data

    @classmethod
    def from_settings(cls, data):
        known = {f.name for f in fields(cls) if f.compare}
        layer = cls(**{k: v for k, v in dict(data).items() if k in known})
        layer.targets, layer.colors = tuple(layer.targets), tuple(tuple(c) for c in layer.colors)
        return layer.validate()


def fixture_slots(count, grouping):
    """(position, positions, group) for each of ``count`` ordered fixtures."""
    if grouping == "Odd/Even":
        per_group = max(1, (count + 1) // 2)
        return [(i // 2, per_group, i % 2) for i in range(count)]
    if grouping == "Mirror":
        half = max(1, (count + 1) // 2)
        return [(min(i, count - 1 - i), half, 0) for i in range(count)]
    return [(i, max(1, count), 0) for i in range(count)]


def local_phase(layer, cycles, position, positions, group):
    """The fixture's phase in cycles (period 1)."""
    if layer.direction == "Bounce":
        t = cycles % 2.0
        cycles = t if t < 1 else 2.0 - t
    delay = layer.shown.get("spread", layer.spread) / 360.0 * position / positions
    sign = -1.0 if layer.direction == "Reverse" else 1.0
    return (cycles - sign * delay + layer.shown.get("phase", layer.phase) / 360.0
            + group * layer.shown.get("offset", layer.offset) / 360.0)


def movement(layer, u, position, positions):
    """(dx, dy) in -1..1 for one fixture: the show_engine.movement_positions shapes (which the
    quick Programmer effect uses), computed directly because this runs per fixture per frame."""
    a = u * math.tau
    shape = layer.shape
    if shape == "Circle":
        return math.cos(a), math.sin(a)
    if shape == "Figure eight":
        return math.sin(a), math.sin(2 * a)
    if shape == "Wave":
        return math.sin(a), math.cos(a) * .5
    if shape == "Sweep":
        return math.sin(a), 0.0
    if shape == "Tilt sweep":
        return 0.0, math.sin(a)
    if shape == "Chase":
        return (1.0 if (u % 1.0) < .25 else -1.0), 0.0
    if shape == "Random movement":
        return (math.sin(a * .73 + position * 2.399) * math.cos(a * .19 + position),
                math.cos(a * .47 + position * 1.618) * math.sin(a * .27 + position))
    separation = (2 * position / (positions - 1) - 1) if positions > 1 else 0.0          # Fan
    return separation, .45 * math.sin(a) * abs(separation)


def colour(layer, u):
    colors = layer.colors
    frac = u % 1.0
    if layer.shape == "Rainbow":
        return tuple(round(v * 255) for v in colorsys.hsv_to_rgb(frac, 1, 1))
    if layer.shape == "Color Chase":
        steps = colors if len(colors) > 2 else CHASE_COLORS
        return steps[int(frac * len(steps)) % len(steps)]
    if layer.shape == "Color Wave":
        a, b = colors[0], colors[1 % len(colors)]
        mix = .5 - .5 * math.cos(frac * math.tau)
        return tuple(round(x + (y - x) * mix) for x, y in zip(a, b))
    if layer.shape == "Gradient":
        # From the first colour to the last and back, evenly: a still picture at speed 0, a rolling one otherwise.
        at = (1 - abs(2 * frac - 1)) * (len(colors) - 1)
        low = min(int(at), max(0, len(colors) - 2))
        a, b = colors[low], colors[min(low + 1, len(colors) - 1)]
        return tuple(round(x + (y - x) * (at - low)) for x, y in zip(a, b))
    if layer.shape == "Random":
        # A new saturated colour each step, the same for everyone looking at that step.
        step = int(math.floor(u)) & 0xFFFF
        hue = ((step * 2654435761 + 97) % 997) / 997.0
        return tuple(round(v * 255) for v in colorsys.hsv_to_rgb(hue, 1, 1))
    return colors[0] if frac < .5 else colors[1 % len(colors)]            # Alternate Colors


def intensity(layer, u, positions):
    frac = u % 1.0
    if layer.shape == "Pulse":
        wave = .5 + .5 * math.cos(frac * math.tau)
    elif layer.shape == "Intensity Chase":
        wave = 1.0 if frac < 1.0 / max(1, positions) else 0.0
    else:                                                                    # Alternate Intensity
        wave = 1.0 if frac < .5 else 0.0
    depth = layer.shown.get("depth", layer.depth) / 100.0
    return 1.0 - depth * (1.0 - wave)


class EffectEngine:
    """The console's effect layers. ``step(now)`` advances them; ``contributions`` gives each
    fixture's movement offsets, colour blends and intensity factor."""

    def __init__(self):
        self.layers = []
        self.last = None
        self.next_id = 1          # never goes back: cues refer to layers by id

    # ----- editing -------------------------------------------------------------------------
    def add(self, shape, targets=(), group="", **settings):
        layer = EffectLayer(id=self.next_id, shape=shape, targets=tuple(targets), group=group,
                            **settings).validate()
        self.next_id += 1
        self.layers.append(layer)
        return layer

    def reserve(self, highest):
        """Ids up to ``highest`` are taken (by cues or a loaded show); new layers come after."""
        self.next_id = max(self.next_id, int(highest) + 1)

    def get(self, layer_id):
        return next((layer for layer in self.layers if layer.id == layer_id), None)

    def update(self, layer_id, **settings):
        """Live edit: rate keeps the phase (integrated); depth, spread, phase, offset glide."""
        layer = self.get(layer_id)
        if layer is None:
            raise KeyError(layer_id)
        backup = layer.settings()
        try:
            for key, value in settings.items():
                if key not in backup or key == "id":
                    raise ValueError(f"Unknown effect setting {key!r}")
                setattr(layer, key, tuple(value) if key in ("targets", "colors") else value)
            layer.validate()
        except (ValueError, TypeError):
            for key, value in backup.items():
                setattr(layer, key, tuple(value) if key in ("targets",) else value)
            layer.colors = tuple(tuple(c) for c in layer.colors)
            raise
        return layer

    def remove(self, layer_id):
        self.layers = [layer for layer in self.layers if layer.id != layer_id]

    def start(self, layer_id):
        self.update(layer_id, state="running", bypass=False)

    def stop(self, layer_id):
        self.update(layer_id, state="stopped")

    def pause(self, layer_id):
        layer = self.get(layer_id)
        self.update(layer_id, state="running" if layer.state == "paused" else "paused")

    def toggle_bypass(self, layer_id):
        layer = self.get(layer_id)
        self.update(layer_id, bypass=not layer.bypass)

    # ----- persistence / undo -----------------------------------------------------------------
    def to_data(self):
        """Saved / recorded layers (layers fading out after a cue change are already gone)."""
        return [layer.settings() for layer in self.layers if not layer.ending]

    def load(self, data, keep_runtime=False):
        """Replace the layers (show open, undo). ``keep_runtime`` keeps phase and fade of layers
        that still exist, so undo does not restart running effects."""
        old = {layer.id: layer for layer in self.layers}
        layers = [EffectLayer.from_settings(item) for item in (data or [])]
        if len({layer.id for layer in layers}) != len(layers):
            raise ValueError("Duplicate effect layer ids")
        if keep_runtime:
            for layer in layers:
                if layer.id in old:
                    layer.cycles, layer.amount = old[layer.id].cycles, old[layer.id].amount
                    layer.shown = dict(old[layer.id].shown)
        self.layers = layers
        self.reserve(max((layer.id for layer in layers), default=0))

    def recall(self, data, fade_in=FADE, fade_out=FADE):
        """Cue recall: crossfade from the running layers to the cue's layers, deterministically.

        A layer in both (same id) keeps its phase and glides to the cue's settings and state;
        a layer only in the cue starts at zero and fades in over ``fade_in``; a running layer the
        cue does not have fades out over ``fade_out`` and is then removed. The cue's order wins.
        Nothing jumps, and a later recall during a fade continues from where things are.
        """
        incoming = [EffectLayer.from_settings(item) for item in (data or [])]
        current = {layer.id: layer for layer in self.layers}
        result = []
        for layer in incoming:
            old = current.pop(layer.id, None)
            if old is not None:
                layer.cycles, layer.amount, layer.shown = old.cycles, old.amount, dict(old.shown)
            layer.fade_in, layer.fade_out = fade_in, fade_out
            result.append(layer)
        for old in self.layers:
            if old.id in current:                       # not in the cue: fade out, then remove
                old.ending, old.fade_out = True, fade_out
                result.append(old)
        self.layers = result
        self.reserve(max((layer.id for layer in self.layers), default=0))

    # ----- running ----------------------------------------------------------------------------
    def step(self, now):
        """Advance phases, fades and glides to ``now`` (seconds, monotonic). Idempotent for the
        same ``now``; several views may sample it."""
        dt = 0.0 if self.last is None else max(0.0, min(1.0, now - self.last))
        if self.last is None or now >= self.last:
            self.last = now
        pace = getattr(self, "pace", None)                    # music_deck: the speed that fits the tempo, or the layer's own
        for layer in self.layers:
            target = 1.0 if layer.state != "stopped" and not layer.bypass and not layer.ending else 0.0
            rising = layer.amount < target
            seconds = layer.fade_in if rising else layer.fade_out
            change = dt / seconds if seconds > 0 else 1.0
            layer.amount = min(target, layer.amount + change) if rising else max(target, layer.amount - change)
            change = dt / layer.fade_in if layer.fade_in > 0 else 1.0     # parameter glide time
            if layer.state == "running" or (layer.state == "stopped" and layer.amount > 0):
                layer.cycles += dt * (layer.rate if pace is None else pace(layer))
            for key in GLIDE:
                goal = getattr(layer, key)
                current = layer.shown.get(key, goal)
                span = LIMITS[key][1] * change
                layer.shown[key] = goal if abs(goal - current) <= span else current + math.copysign(span, goal - current)
        # Layers a cue no longer uses leave once they have faded out.
        self.layers = [layer for layer in self.layers if not (layer.ending and layer.amount <= 0)]

    @property
    def animating(self):
        """True while any layer changes the look (running, or fading in or out)."""
        return any(layer.amount > 0 or (layer.state == "running" and not layer.bypass) for layer in self.layers)

    def targets_of(self, layer, patch):
        """The lights of a layer, in order. Kept until the patch or the layer's choice changes: sorting thousands takes time."""
        held, names = getattr(self, "_targets", (None, {}))
        fixtures = list(patch.fixtures.values())
        if held != fixtures:                                 # the same objects compare at once
            held, names = fixtures, {}
            self._targets = held, names
        key = (layer.source, layer.kind, layer.group, tuple(layer.targets))
        if key not in names:
            if len(names) > 200:
                names.clear()
            names[key] = self._find_targets(layer, patch)
        return names[key]

    def _find_targets(self, layer, patch):
        if layer.source == "programmer" and not layer.targets and not layer.group:
            needs = MOVEMENT_ATTRIBUTES if layer.kind == "movement" else \
                COLOUR_ATTRIBUTES if layer.kind == "colour" else ()
            names = [n for n, f in patch.fixtures.items() if all(a in f.channels for a in needs)]
            return sorted(names, key=lambda n: (patch.fixtures[n].universe, patch.fixtures[n].address, n))
        if layer.group:
            names = [n for n, f in patch.fixtures.items() if inside(f.group, layer.group)]
            return sorted(names, key=lambda n: (patch.fixtures[n].universe, patch.fixtures[n].address, n))
        return [name for name in layer.targets if name in patch.fixtures]

    def contributions(self, patch):
        """{fixture: {"move": [dx, dy] coarse steps, "colour": [(rgb, weight)...], "factor": f}}"""
        result = {}
        for layer in self.layers:
            if layer.amount <= 0:
                continue
            names = self.targets_of(layer, patch)
            if layer.pixels:
                names = [(name, number) for name in names for number in (fixture_pixels.segments(patch.fixtures[name].channels) or (0,))]
            slots = fixture_slots(len(names), layer.grouping)
            shown = layer.shown
            depth = shown.get("depth", layer.depth) / 100.0 * layer.amount
            # local_phase(), with the per-layer parts worked out once
            cycles = layer.cycles
            if layer.direction == "Bounce":
                t = cycles % 2.0
                cycles = t if t < 1 else 2.0 - t
            spread = shown.get("spread", layer.spread) / 360.0
            sign = -1.0 if layer.direction == "Reverse" else 1.0
            base = cycles + shown.get("phase", layer.phase) / 360.0
            group_offset = shown.get("offset", layer.offset) / 360.0
            kind, amount = layer.kind, layer.amount
            scale = 127 * depth
            for name, (position, positions, group) in zip(names, slots):
                u = base - sign * spread * position / positions + group * group_offset
                number = 0
                if layer.pixels:
                    name, number = name
                entry = result.get(name)
                if entry is None:
                    entry = result[name] = {"move": [0.0, 0.0], "colour": [], "factor": 1.0}
                if number:                     # one segment of a bar
                    entry = entry.setdefault("pixels", {}).setdefault(number, {"colour": [], "factor": 1.0})
                if kind == "movement":
                    dx, dy = movement(layer, u, position, positions)
                    move = entry["move"]
                    move[0] += dx * scale
                    move[1] += dy * scale
                elif kind == "colour":
                    entry["colour"].append((colour(layer, u), depth))
                else:
                    entry["factor"] *= 1.0 - amount * (1.0 - intensity(layer, u, positions))
        return result

    def overlaps(self, patch):
        """[(earlier id, later id, kind, shared fixture count)] for layers of the same kind."""
        found = []
        for a, b in itertools.combinations(self.layers, 2):
            if a.kind == b.kind:
                shared = set(self.targets_of(a, patch)) & set(self.targets_of(b, patch))
                if shared:
                    found.append((a.id, b.id, a.kind, len(shared)))
        return found


def apply(values, level, entry, offset_axis):
    """Apply one fixture's contributions to its resolved values and level. Only attributes the
    fixture has are touched; ``offset_axis`` is lighting_state's coarse/fine-aware offset."""
    changed = set()
    dx, dy = entry["move"]
    if (dx or dy) and "Pan" in values and "Tilt" in values:
        offset_axis(values, "Pan", round(dx))
        offset_axis(values, "Tilt", round(dy))
        changed |= {"Pan", "Tilt", "PanFine", "TiltFine"} & values.keys()
    if entry["colour"] and "Red" in values and "Green" in values and "Blue" in values:
        red, green, blue = values["Red"], values["Green"], values["Blue"]
        for (r, g, b), weight in entry["colour"]:
            red, green, blue = red + (r - red) * weight, green + (g - green) * weight, blue + (b - blue) * weight
        for key, v in (("Red", round(red)), ("Green", round(green)), ("Blue", round(blue))):
            values[key] = 0 if v < 0 else 255 if v > 255 else v
        changed |= COLOUR_SET
    if entry["factor"] != 1.0:
        level = level * entry["factor"]
        changed.add("Dimmer")
    return level, changed


# Built-in library: one entry per shape, with sensible starting settings.
LIBRARY = {
    "Circle": {"rate": .25, "depth": 25}, "Figure eight": {"rate": .2, "depth": 25},
    "Wave": {"rate": .3, "depth": 20, "spread": 360}, "Sweep": {"rate": .2, "depth": 30, "spread": 0},
    "Fan": {"rate": .15, "depth": 35, "spread": 360}, "Tilt sweep": {"rate": .2, "depth": 20},
    "Color Chase": {"rate": .5, "depth": 100}, "Rainbow": {"rate": .1, "depth": 100},
    "Color Wave": {"rate": .2, "depth": 100, "colors": ((0, 80, 255), (255, 0, 180))},
    "Gradient": {"rate": 0.0, "depth": 100, "spread": 180, "colors": ((0, 60, 255), (255, 0, 140))},
    "Alternate Colors": {"rate": .5, "depth": 100, "grouping": "Odd/Even", "offset": 180,
                         "colors": ((255, 60, 0), (0, 120, 255))},
    "Intensity Chase": {"rate": 1.0, "depth": 100, "spread": 360},
    "Pulse": {"rate": .5, "depth": 60, "spread": 0},
    "Alternate Intensity": {"rate": 1.0, "depth": 100, "grouping": "Odd/Even", "offset": 180, "spread": 0},
    "Random": {"rate": .5, "depth": 100, "spread": 360},
    "Chase": {"rate": .5, "depth": 25, "spread": 360},
    "Random movement": {"rate": .2, "depth": 20, "spread": 360},
}

# The Programmer page's quick effect (pattern / preview effect names) as engine layers.
QUICK_LOOKS = {   # preview effect name -> (shape, settings); spread per fixture is scaled by count
    "Pulse": ("Pulse", {"depth": 90.0, "spread": 0.0}),
    "Intensity Chase": ("Intensity Chase", {"depth": 100.0, "spread": 360.0}),
    "Color Fade": ("Rainbow", {"depth": 100.0, "spread": 0.0}),
    "Rainbow": ("Rainbow", {"depth": 100.0, "per_fixture": 49.32}),
    "Color Chase": ("Color Chase", {"depth": 100.0, "per_fixture": 60.0}),
    "Random": ("Random", {"depth": 100.0, "spread": 360.0}),
}


def preset_settings(layer):
    """What a reusable preset keeps: the look, not the fixtures."""
    data = layer.settings()
    for key in ("id", "targets", "group", "state", "bypass", "source"):
        data.pop(key, None)
    return data


# ----- operator presets (user library, shared by every show) --------------------------------------
def presets_path():
    from operator_preferences import preferences_path
    return preferences_path().parent / "effect-presets.json"


def load_presets(path=None):
    """{name: settings}; unreadable or invalid entries are skipped, never fatal."""
    import json
    try:
        data = json.loads((path or presets_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    presets = {}
    for name, settings in (data.items() if isinstance(data, dict) else ()):
        try:
            EffectLayer.from_settings({"id": 1, **settings})
        except (TypeError, ValueError):
            continue
        presets[str(name)[:40]] = settings
    return presets


def save_preset(name, layer, path=None):
    import json, os, tempfile
    name = " ".join(str(name).split())[:40]
    if not name:
        raise ValueError("Name the preset")
    if name in LIBRARY:
        raise ValueError("Built-in effects keep their names; choose another")
    path = path or presets_path()
    presets = load_presets(path)
    presets[name] = {**preset_settings(layer), "name": name}
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".effect-presets-")
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        json.dump(presets, out, indent=2)
    os.replace(tmp, path)
    return name


def delete_preset(name, path=None):
    import json
    path = path or presets_path()
    presets = load_presets(path)
    if presets.pop(name, None) is not None:
        path.write_text(json.dumps(presets, indent=2), encoding="utf-8")


def preset_layer_settings(name, presets=None):
    """Settings to start a layer from a built-in effect or an operator preset."""
    if name in LIBRARY:
        return {"shape": name, **dict(LIBRARY[name])}
    settings = dict((presets if presets is not None else load_presets())[name])
    settings["name"] = settings.get("name") or name
    return settings
