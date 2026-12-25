"""Pixel mapping for any number of lights: every colour light is a dot, every segment of a bar a dot of its own.

The colours are those of preview_math.pixel_values, worked out for all dots at once with numpy where it is installed and one by
one where it is not: the same numbers (test_universal_engine.py). A picture can be laid over the dots as well. No Tk, no output."""
import math

import fixture_pixels
from preview_math import pixel_values

try:
    import numpy as np
except ImportError:
    np = None

PICTURE = "Picture"
RGB = ("Red", "Green", "Blue")


def colour_lights(patch, names):
    """The lights a map can colour: with red, green and blue of their own, of all segments, or in each segment."""
    return [n for n in names if n in patch.fixtures and set(RGB) <= patch.fixtures[n].channels.keys()]


class PixelMap:
    def __init__(self, patch, names):
        self.patch, self.names = patch, colour_lights(patch, names)
        self.cells, self.first, self.points = [], {}, []
        columns = max(1, math.ceil(math.sqrt(len(self.names))))
        rows = max(1, math.ceil(len(self.names) / columns))
        self.columns, self.rows = columns, rows
        for i, name in enumerate(self.names):
            channels = patch.fixtures[name].channels
            self.first[name] = len(self.cells)
            left, y = i % columns / columns, (i // columns + .5) / rows
            found = fixture_pixels.layout(channels)
            parts = [(number, p) for number, p in (found["pixels"] if found else ()) if all(c in p for c in RGB)]
            for k, (number, p) in enumerate(parts):
                self.cells.append((name, number, tuple(p[c] for c in RGB), p.get("White")))
                self.points.append((left + (k + .5) / len(parts) / columns, y))
            if not parts:
                self.cells.append((name, 0, RGB, "White" if "White" in channels else None))
                self.points.append((left + .5 / columns, y))
        self._ends = {name: end for name, end in zip(self.names, [*(self.first[n] for n in self.names[1:]), len(self.cells)])}
        self._xy = self._picture = None

    def __len__(self):
        return len(self.cells)

    def of(self, name):
        """The dots of one light: a range of numbers."""
        return range(self.first[name], self._ends[name]) if name in self.first else range(0)

    def move(self, name, x, y):
        """Put a light somewhere else; a bar keeps its shape."""
        mine = self.of(name)
        if not mine:
            return
        middle = sum(self.points[i][0] for i in mine) / len(mine), sum(self.points[i][1] for i in mine) / len(mine)
        for i in mine:
            self.points[i] = tuple(max(0.0, min(1.0, old + goal - centre)) for old, goal, centre in zip(self.points[i], (x, y), middle))
        self._xy = None

    def place(self, name):
        mine = self.of(name)
        return sum(self.points[i][0] for i in mine) / len(mine), sum(self.points[i][1] for i in mine) / len(mine)

    def picture(self, image):
        """A PIL picture to lay over the map; None takes it away."""
        self._picture = None if image is None else image.convert("RGB").resize((max(2, min(512, image.width)), max(2, min(512, image.height))))

    def colours(self, effect, phase, energy=0.0, gain=1.0):
        """[(red, green, blue)] 0-255 for every dot, without taking the white out."""
        if effect == PICTURE:
            return self._sampled(phase, gain)
        if np is None:
            return [tuple(round(pixel_values(effect, x, y, phase, energy)[c] * gain) for c in RGB) for x, y in self.points]
        if self._xy is None:
            self._xy = np.array(self.points, dtype=float).reshape(-1, 2)
        x, y = self._xy[:, 0], self._xy[:, 1]
        if effect == "Rainbow":
            hue = (x + y * .25 - phase) % 1
            sector = (hue * 6.0).astype(int)
            f = hue * 6.0 - sector
            zero, one, q, t = np.zeros_like(f), np.ones_like(f), 1.0 - f, 1.0 - (1.0 - f)
            sector %= 6
            rgb = np.stack([np.choose(sector, (one, q, zero, zero, t, one)), np.choose(sector, (t, one, one, q, zero, zero)), np.choose(sector, (zero, zero, t, one, one, q))], 1)
        elif effect == "Gradient":
            rgb = np.stack([x, 1 - x, np.full_like(x, .6)], 1)
        else:
            position = y if effect == "Vertical chase" else np.hypot(x - .5, y - .5) if effect == "Ripple" else x
            bright = (1 + np.cos(math.tau * (position - phase))) / 2
            if effect in ("Horizontal chase", "Vertical chase"):
                bright = bright ** 8
            if effect == "Audio pulse":
                bright = np.full_like(x, max(0, min(1, energy)))
            rgb = bright[:, None] * np.array((.35, .8, 1))
        return np.rint(np.rint(255 * rgb) * gain).astype(int).tolist()

    def _sampled(self, phase, gain):
        if self._picture is None:
            return [(0, 0, 0)] * len(self.cells)
        image, (w, h) = self._picture, self._picture.size
        data = image.tobytes()
        result = []
        for x, y in self.points:
            at = 3 * (min(h - 1, int(y * h)) * w + int((x + phase) % 1 * w) % w)
            result.append(tuple(round(v * gain) for v in data[at:at + 3]))
        return result

    def values(self, effect, phase, energy=0.0, gain=1.0, only=None):
        """{light: {channel: value}} for the lighting engine. ``only``: these lights."""
        result = {}
        rows = self.colours(effect, phase, energy, 1.0)
        for (name, _number, (r, g, b), white), (red, green, blue) in zip(self.cells, rows):
            if only and name not in only:
                continue
            entry = result.get(name)
            if entry is None:
                entry = result[name] = {}
            if white:
                neutral = min(red, green, blue)
                red, green, blue = red - neutral, green - neutral, blue - neutral
                entry[white] = round(neutral * gain)
            entry[r], entry[g], entry[b] = round(red * gain), round(green * gain), round(blue * gain)
        return result
