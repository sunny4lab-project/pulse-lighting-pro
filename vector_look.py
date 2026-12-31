"""The look of a large rig, worked out for all lights of one kind at once.

Gives the very bytes that Installation.frames works out light by light (test_vector_look.py compares them for every effect), several
times faster, so thousands of lights keep 25 new values a second. Small rigs, and computers without numpy, keep the old way.

A kind is a channel layout: all lights with the same channels at the same places. Its values are one table, a row for each light."""
import math
from operator import itemgetter

import fixture_pixels
from group_paths import master_of
from playback_mix import mix_levels

try:
    import numpy as np
except ImportError:
    np = None

FROM = 256                          # lights; below it the old way is as quick
RGB = ("Red", "Green", "Blue")


def usable(app, count):
    """May this console's look be worked out here? Old generators without the effects engine stay with resolve()."""
    return np is not None and count >= FROM and getattr(app, "effects", None) is not None


class Kind:
    def __init__(self, channels, names, order):
        self.names, self.order = names, np.array(order, np.int64)
        self.channels, self.keys = channels, list(channels)
        self.at = {key: i for i, key in enumerate(self.keys)}
        self.read = itemgetter(*self.keys) if len(self.keys) > 1 else lambda values, key=self.keys[0]: (values[key],)
        found = fixture_pixels.layout(channels)
        self.special = found
        self.colours = tuple(self.at[c] for c in RGB) if all(c in self.at for c in RGB) else None
        self.moves = "Pan" in self.at and "Tilt" in self.at
        self.bars = found["pixels"] if found else []
        self.parts = tuple(self.bars[0][1]) if self.bars else ()
        self.cells = {part: np.array([p[part] and self.at[p[part]] for _n, p in self.bars]) for part in self.parts}
        self.values = self.level = None


class Look:
    """Compiled for one patch; ``work_out`` fills each kind's ``values`` (0-255, whole numbers) and ``level``."""

    def __init__(self, patch):
        self.patch = patch
        fixtures = list(patch.fixtures.items())
        self.count = len(fixtures)
        self.names = [name for name, _f in fixtures]
        kinds = {}
        for i, (name, f) in enumerate(fixtures):
            kinds.setdefault(tuple(sorted(f.channels.items())), (f.channels, [], []))[1].append(name)
            kinds[tuple(sorted(f.channels.items()))][2].append(i)
        self.kinds = [Kind(*found) for found in kinds.values()]
        self.kind_of, self.row = np.empty(self.count, np.int64), np.empty(self.count, np.int64)
        for number, kind in enumerate(self.kinds):
            self.kind_of[kind.order], self.row[kind.order] = number, np.arange(len(kind.order))
        self.number = {name: i for i, name in enumerate(self.names)}
        groups = sorted({f.group for _n, f in fixtures})
        where = {group: i for i, group in enumerate(groups)}
        self.groups, self.group = groups, np.array([where[f.group] for _n, f in fixtures], np.int64)
        self._slots = {}
        self._music = {}                                      # {lights of a part: their numbers}

    # ----- values as programmed -----
    def _read(self, levels):
        for kind in self.kinds:
            raw = b"".join(map(bytes, map(kind.read, map(levels.__getitem__, kind.names))))
            kind.values = np.frombuffer(raw, np.uint8).reshape(len(kind.names), len(kind.keys)).astype(np.int32)

    def _mix(self, app):
        """The intensity of every light, in the order of the patch: playback_mix.mix_levels."""
        patch, master = app.patch, app.master.get()
        gone = {**{key: 1 for key, amount in app.faders.items() if amount}, **{key: 1 for key in app.flashes}}
        if any(key in app.cues for key in gone) or not 0 <= master <= 100 or any(not 0 <= v <= 100 for v in app.group_masters.values()) \
                or any(not 0 <= v <= 100 for v in app.faders.values()):
            mixed = mix_levels(patch, app.cues, app.faders, app.flashes, app.group_masters, master)       # also says what is wrong
            return np.array([mixed[name] for name in self.names], float)
        if patch.blackout or master == 0:
            return np.zeros(self.count)
        level = np.zeros(self.count)
        for kind in self.kinds:
            if "Dimmer" in kind.at:
                level[kind.order] = kind.values[:, kind.at["Dimmer"]]
        masters = np.array([master_of(app.group_masters, group) for group in self.groups], float)
        return np.rint(level * master * masters[self.group] / 10000)

    # ----- effect layers: EffectEngine.contributions and apply -----
    def _targets(self, engine, layer):
        """(light numbers, segment numbers or None, position, positions, group) of a layer, kept until its choice or the patch changes."""
        names = engine.targets_of(layer, self.patch)
        held = self._slots.get(layer.id)
        if held is not None and held[0] is names and held[1] == (layer.grouping, layer.pixels):
            return held[2]
        from effect_layers import fixture_slots
        cells = None
        if layer.pixels:
            pairs = [(self.number[name], number) for name in names for number in (fixture_pixels.segments(self.patch.fixtures[name].channels) or (0,))]
            lights, cells = np.array([a for a, _b in pairs], np.int64), np.array([b for _a, b in pairs], np.int64)
        else:
            lights = np.array([self.number[name] for name in names], np.int64)
        slots = np.array(fixture_slots(len(lights), layer.grouping), float).reshape(-1, 3)
        found = lights, cells, slots[:, 0], slots[:, 1], slots[:, 2]
        if len(self._slots) > 64:
            self._slots.clear()
        self._slots[layer.id] = names, (layer.grouping, layer.pixels), found
        return found

    def _effects(self, engine):
        """What the running layers do: movement (coarse steps), the colour blends in order, the factor; and the same for segments."""
        move, factor, blends = None, None, []
        cells = []
        for layer in engine.layers:
            if layer.amount <= 0:
                continue
            lights, numbers, position, positions, group = self._targets(engine, layer)
            if not len(lights):
                continue
            shown = layer.shown
            depth = shown.get("depth", layer.depth) / 100.0 * layer.amount
            cycles = layer.cycles
            if layer.direction == "Bounce":
                t = cycles % 2.0
                cycles = t if t < 1 else 2.0 - t
            spread, sign = shown.get("spread", layer.spread) / 360.0, -1.0 if layer.direction == "Reverse" else 1.0
            u = (cycles + shown.get("phase", layer.phase) / 360.0) - sign * spread * position / positions + group * (shown.get("offset", layer.offset) / 360.0)
            if layer.kind == "movement":
                if move is None:
                    move = np.zeros((self.count, 2))
                dx, dy = movement(layer, u, position, positions)
                np.add.at(move, lights, np.stack([dx, dy], 1) * (127 * depth))
                continue
            if layer.kind == "colour":
                rows = colour(layer, u)
                if numbers is None:
                    blends.append((lights, rows, depth))
                else:
                    whole = numbers == 0
                    if whole.any():
                        blends.append((lights[whole], rows[whole], depth))
                    cells.append((lights[~whole], numbers[~whole], rows[~whole], depth, None))
                continue
            times = 1.0 - layer.amount * (1.0 - intensity(layer, u, positions))
            whole = slice(None) if numbers is None else numbers == 0
            if factor is None:
                factor = np.ones(self.count)
            np.multiply.at(factor, lights[whole], times[whole])
            if numbers is not None:
                cells.append((lights[~whole], numbers[~whole], None, None, times[~whole]))
        return move, blends, factor, cells

    def _by_kind(self, lights):
        """[(kind, which of ``lights``, their rows)]"""
        number = self.kind_of[lights]
        for k in np.unique(number):
            which = np.nonzero(number == k)[0]
            yield self.kinds[k], which, self.row[lights[which]]

    def work_out(self, app, elapsed):
        """As lighting_state.resolve_app: programmer, playback, effects, pixel map, highlight."""
        patch, engine = app.patch, app.effects
        self._read(patch.levels)
        level = self._mix(app)
        dark, moved, blends, factor, cells = patch.blackout, None, [], None, []
        if engine.layers:
            started = getattr(app, "effect_start", None)
            engine.step((started if isinstance(started, (int, float)) else 0.0) + elapsed)
            if not dark:
                moved, blends, factor, cells = self._effects(engine)
        if not dark:
            source = getattr(app, "pixel_layer", None)
            straight = getattr(getattr(source, "__self__", None), "into", None)       # pixel_looks.Player: no table for each light
            if straight is not None:
                try:
                    straight(self)
                except Exception:
                    pass
            elif source is not None:
                try:
                    pixels = source() or {}
                except Exception:
                    pixels = {}
                self._pixels(pixels)
            if moved is not None:
                self._move(np.rint(moved).astype(np.int64))
            self._blend(blends)
            if factor is not None:
                level = level * factor
        lit = [self.number[name] for name in (getattr(app, "highlight", ()) or ()) if name in self.number] if not dark else []
        lit = np.array(lit, np.int64)
        if len(lit):
            from lighting_state import HIGHLIGHT
            level[lit] = 255
            for kind, _which, rows in self._by_kind(lit):
                for key, value in HIGHLIGHT.items():
                    if key in kind.at:
                        kind.values[rows, kind.at[key]] = value
        level = np.clip(np.trunc(level), 0, 255).astype(np.int64)
        if not dark and getattr(app, "music", None) is not None:                      # as at the end of lighting_state.resolve_app
            from music_deck import share_of
            found = share_of(app)
            for lights, left, lowest in found or ():
                mine = self._music.get(lights)
                if mine is None:
                    if len(self._music) > 400:                # groups were chosen anew many times
                        self._music.clear()
                    mine = self._music[lights] = np.array([self.number[name] for name in lights if name in self.number], np.int64)
                if len(lit):
                    mine = np.setdiff1d(mine, lit)
                was = level[mine]
                level[mine] = np.maximum(np.trunc(was * left).astype(np.int64), np.minimum(was, lowest))
        for kind in self.kinds:
            kind.level = level[kind.order]
        self._merge(cells, lit)
        return self

    def pixel_plan(self, pixels):
        """The live pixel map: {light: {channel: value}}, lights with the same channels together. For ``put``, as long as it does not change."""
        plan = []
        alike = {}
        for name, values in pixels.items():
            number = self.number.get(name)
            if number is not None:
                alike.setdefault((self.kind_of[number], tuple(values)), []).append((self.row[number], values))
        for (kind, keys), rows in alike.items():
            kind = self.kinds[kind]
            use = [i for i, key in enumerate(keys) if key in kind.at]
            table = np.array([list(values.values()) for _row, values in rows])
            at = np.array([row for row, _values in rows])
            plan += [(kind, at, kind.at[keys[i]], table[:, i]) for i in use]
        return plan

    @staticmethod
    def put(plan):
        for kind, rows, column, values in plan:
            kind.values[rows, column] = values

    def _pixels(self, pixels):
        self.put(self.pixel_plan(pixels))

    def _move(self, steps):
        for kind in self.kinds:
            if not kind.moves:
                continue
            mine = steps[kind.order]
            going = mine.any(1)
            for axis, offset in (("Pan", mine[:, 0]), ("Tilt", mine[:, 1])):
                at, fine = kind.at[axis], kind.at.get(axis + "Fine")
                if fine is None:
                    now = np.clip(kind.values[:, at] + offset, 0, 255)
                    kind.values[:, at] = np.where(going, now, kind.values[:, at])
                else:
                    now = np.clip(kind.values[:, at] * 256 + kind.values[:, fine] + offset * 257, 0, 65535)
                    kind.values[:, at] = np.where(going, now >> 8, kind.values[:, at])
                    kind.values[:, fine] = np.where(going, now & 255, kind.values[:, fine])

    def _blend(self, blends):
        """Colours over colours, in the order of the layers; rounded once, at the end."""
        if not blends:
            return
        tables = {}
        for lights, rows, weight in blends:
            for kind, which, at in self._by_kind(lights):
                if kind.colours is None:
                    continue
                if id(kind) not in tables:
                    tables[id(kind)] = kind, kind.values[:, list(kind.colours)].astype(float), np.zeros(len(kind.names), bool)
                _kind, now, touched = tables[id(kind)]
                now[at] = now[at] + (rows[which] - now[at]) * weight
                touched[at] = True
        for kind, now, touched in tables.values():
            new = np.clip(np.rint(now), 0, 255).astype(np.int32)
            for i, at in enumerate(kind.colours):
                kind.values[touched, at] = new[touched, i]

    def _merge(self, cells, lit):
        """Segments: fixture_pixels.merge. The whole bar's colour or the segment's own, whichever is brighter; then segment effects."""
        bars = [kind for kind in self.kinds if kind.bars]
        if not bars:
            return
        for kind in bars:
            for colour_name in kind.special["colours"]:
                if colour_name in kind.cells:
                    own, whole = kind.values[:, kind.cells[colour_name]], kind.values[:, kind.at[colour_name]][:, None]
                    kind.values[:, kind.cells[colour_name]] = np.maximum(own, whole)
        work = {}
        for lights, numbers, rows, weight, times in cells:
            if len(lit):
                keep = ~np.isin(lights, lit)
                lights, numbers = lights[keep], numbers[keep]
                rows, times = rows[keep] if rows is not None else None, times[keep] if times is not None else None
            for kind, which, at in self._by_kind(lights):
                if not kind.bars:
                    continue
                if id(kind) not in work:
                    shape = len(kind.names), len(kind.bars)
                    painted = all(c in kind.cells for c in RGB)
                    now = np.stack([kind.values[:, kind.cells[c]] for c in RGB], 2).astype(float) if painted else None
                    work[id(kind)] = kind, now, np.zeros(shape, bool), np.ones(shape)
                _kind, now, touched, factor = work[id(kind)]
                cell = numbers[which] - 1
                if rows is not None and now is not None:
                    now[at, cell] = now[at, cell] + (rows[which] - now[at, cell]) * weight
                    touched[at, cell] = True
                elif times is not None:
                    factor[at, cell] *= times[which]
        for kind, now, touched, factor in work.values():
            if now is not None and touched.any():
                new = np.clip(np.rint(now), 0, 255).astype(np.int32)
                for i, c in enumerate(RGB):
                    kind.values[:, kind.cells[c]] = np.where(touched, new[:, :, i], kind.values[:, kind.cells[c]])
            if (factor != 1.0).any():
                for part in ("Dimmer",) if "Dimmer" in kind.cells else kind.parts:
                    old = kind.values[:, kind.cells[part]]
                    kind.values[:, kind.cells[part]] = np.clip(np.rint(old * factor), 0, 255).astype(np.int32)

    @staticmethod
    def as_sent(kind):
        """The values as they go out: a calculated dimmer dims every colour (fixture_pixels.physical). A new table."""
        values, found = kind.values, kind.special
        if found is None or not found["dimmer"]:
            return values
        values, share = values.copy(), kind.level / 255
        for key in found["real"]:
            values[:, kind.at[key]] = np.rint(values[:, kind.at[key]] * share)
        for part in ("Dimmer",) if "Dimmer" in kind.cells else kind.parts:
            at = kind.cells[part]
            values[:, at] = np.rint(values[:, at] * share[:, None])
        return values


# ----- the shapes of effect_layers, for many lights: the same numbers. Sine and cosine come from ``math``, light by light: numpy's own
# may differ in the last digit, and a last digit can turn a rounding. -----
def _sin(a):
    return np.fromiter(map(math.sin, a.tolist()), float, len(a))


def _cos(a):
    return np.fromiter(map(math.cos, a.tolist()), float, len(a))


def movement(layer, u, position, positions):
    a, still, shape = u * math.tau, np.zeros(len(u)), layer.shape
    if shape == "Circle":
        return _cos(a), _sin(a)
    if shape == "Figure eight":
        return _sin(a), _sin(2 * a)
    if shape == "Wave":
        return _sin(a), _cos(a) * .5
    if shape == "Sweep":
        return _sin(a), still
    if shape == "Tilt sweep":
        return still, _sin(a)
    import effect_layers
    both = np.array([effect_layers.movement(layer, *each) for each in zip(u.tolist(), position.tolist(), positions.tolist())], float).reshape(-1, 2)
    return both[:, 0], both[:, 1]


def colour(layer, u):
    frac = u % 1.0
    if layer.shape == "Rainbow":
        i = (frac * 6.0).astype(np.int64)                    # colorsys.hsv_to_rgb(frac, 1, 1)
        f = frac * 6.0 - i
        zero, one, q, t = np.zeros_like(f), np.ones_like(f), 1.0 - f, 1.0 - (1.0 - f)
        i %= 6
        rows = np.stack([np.choose(i, (one, q, zero, zero, t, one)), np.choose(i, (t, one, one, q, zero, zero)), np.choose(i, (zero, zero, t, one, one, q))], 1)
        return np.rint(rows * 255)
    if layer.shape == "Color Wave":
        a, b = layer.colors[0], layer.colors[1 % len(layer.colors)]
        mix = .5 - .5 * _cos(frac * math.tau)
        return np.stack([np.rint(x + (y - x) * mix) for x, y in zip(a, b)], 1)
    import effect_layers
    known = {}                                               # the others have few different colours
    rows = []
    for each in u.tolist():
        if each not in known:
            known[each] = effect_layers.colour(layer, each)
        rows.append(known[each])
    return np.array(rows, float).reshape(-1, 3)


def intensity(layer, u, positions):
    frac = u % 1.0
    if layer.shape == "Pulse":
        wave = .5 + .5 * _cos(frac * math.tau)
    elif layer.shape == "Intensity Chase":
        wave = np.where(frac < 1.0 / np.maximum(1, positions), 1.0, 0.0)
    else:
        wave = np.where(frac < .5, 1.0, 0.0)
    depth = layer.shown.get("depth", layer.depth) / 100.0
    return 1.0 - depth * (1.0 - wave)


class Writer:
    """From a Look to the frames of every universe, for Installation.frames."""

    def __init__(self, look, entries, allowed, home):
        self.look = look
        self.universes = sorted(home)
        at = {universe: i * 512 for i, universe in enumerate(self.universes)}
        self.home = np.frombuffer(b"".join(bytes(home[u]) for u in self.universes), np.uint8).copy()
        self.jobs = []
        for kind in look.kinds:
            base = np.array([at[entries[name].universe] + entries[name].address - 1 for name in kind.names], np.int64)
            alike = {}
            for row, name in enumerate(kind.names):                                  # reviewed limits may differ from light to light
                alike.setdefault(tuple(sorted((a, tuple(b)) for a, b in allowed[name].items())), []).append(row)
            for ranges, rows in alike.items():
                rows, steps = np.array(rows, np.int64), []
                for attribute, (low, high) in ranges:
                    fine = attribute + "Fine"
                    wide = attribute in ("Pan", "Tilt", "Dimmer") and fine in kind.channels
                    steps.append((attribute, kind.at[attribute], base[rows] + kind.channels[attribute] - 1, kind.at[fine] if wide else None,
                                  base[rows] + kind.channels[fine] - 1 if wide else None, low, high))
                self.jobs.append((kind, slice(None) if len(rows) == len(kind.names) else rows, steps))

    def frames(self):
        out = self.home.copy()
        sent = {}
        for kind, rows, steps in self.jobs:
            if id(kind) not in sent:
                sent[id(kind)] = self.look.as_sent(kind)
            values, level = sent[id(kind)][rows], kind.level[rows]
            for attribute, column, to, fine, to_fine, low, high in steps:
                if fine is not None:
                    value = level * 257 if attribute == "Dimmer" else values[:, column].astype(np.int64) * 256 + values[:, fine]
                    value = np.clip(value, low, high)
                    out[to], out[to_fine] = value >> 8, value & 255
                else:
                    value = level if attribute == "Dimmer" else values[:, column]
                    out[to] = value if low <= 0 and high >= 255 else np.clip(value, low, high)
        data = out.tobytes()
        return {universe: data[i * 512:i * 512 + 512] for i, universe in enumerate(self.universes)}
