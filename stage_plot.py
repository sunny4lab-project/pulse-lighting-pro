"""The stage from above, flat, as the Nocturne pages draw it (Figma 26:199, 26:432): a grid of whole metres, every light at its own place, and on
the floor what it gives now, in its own colour, where it points.

Nothing here is invented: places, stage size and stage targets are those of the show; where a target is not set, no name is drawn. The light is the
same resolved state the other views and the output use. It is an aid, not a measurement: how a head hangs in the church decides where it really points.

Up to ALL lights get a beam and, where there is room, a name. More, up to MOST, are dots with their colour, looked at PART by PART, so that DMX
always comes first: all 1,024 at once held it up by 10 ms. Beyond that the 3D view is the one to use."""
import time

import design_system as ds
import fixture_pixels
import stage3d
from light_colour import LightColour
from stage_renderer import trace_stage

ALL, MOST = 64, 1024
PART = 96                                                   # so many of many lights are looked at in one go
SLOW = .1                                                   # seconds between two parts
STANDARD = ("Center", "Stage Left", "Stage Right", "Audience")          # places of the whole stage, not of somebody
MAP, GRID, FLOOR, LINE, MUTED, NAME, CHOSEN = "#0f1a26", "#1d2d3f", "#0d1823", "#35536c", "#a1b4c6", "#d3dfea", "#55ebf0"


def kind(fixture):
    """"head", "bar" or "wash", from what the channels say."""
    if "Pan" in fixture.channels or "Tilt" in fixture.channels:
        return "head"
    return "bar" if len(fixture_pixels.segments(fixture.channels)) > 1 else "wash"


def counted(fixtures):
    """"8 moving heads   ·   4 LED bars   ·   4 other lights"."""
    found = {"head": 0, "bar": 0, "wash": 0}
    for fixture in fixtures:
        found[kind(fixture)] += 1
    words = {"head": ("moving head", "moving heads"), "bar": ("LED bar", "LED bars"),
             "wash": ("light", "lights") if not (found["head"] or found["bar"]) else ("other light", "other lights")}
    return "   ·   ".join(f"{n} {words[k][n != 1]}" for k, n in found.items() if n) or "No lights in this show"


def mix(back, colour, share):
    """``colour`` (0 to 1 each) laid over the "#rrggbb" ``back``: Tk knows no see-through colours."""
    ground = [int(back[i:i + 2], 16) for i in (1, 3, 5)]
    return LightColour("#%02x%02x%02x" % tuple(max(0, min(255, round(g + (c * 255 - g) * share))) for g, c in zip(ground, colour)))


class Plot:
    """The drawing on one canvas. ``chosen``: names of the lights with a frame round them, or None."""

    def __init__(self, app, canvas, chosen=None):
        self.app, self.canvas, self.chosen = app, canvas, chosen
        self.shape, self.lights, self.hits, self.shown, self.looked, self.framed = None, [], [], {}, 0.0, None
        self.next = 0

    # ----- places -----
    def places(self, fixtures):
        rows = max(1, (len(fixtures) + 7) // 8)
        at = self.app.positions
        return [at.get(f.name) or ((i % 8 + .5) / 8, .12 + .76 * (i // 8) / max(1, rows - 1)) for i, f in enumerate(fixtures)]

    def floor(self, w, h):
        """(left, top, pixels of a metre) with room round the stage for the words. Its shape is the shape of the real stage."""
        width, depth, _height = self.app.stage_dims
        px = ds.SYSTEM.px
        side, above, below = px(40), px(46), px(52)
        metre = max(1.0, min((w - 2 * side) / width, (h - above - below) / depth))
        return (w - width * metre) / 2, above + (h - above - below - depth * metre) / 2, metre

    def on(self, fx, fy):
        """Upstage, the far side, is at the top."""
        left, top, metre = self.frame
        width, depth, _height = self.app.stage_dims
        return left + fx * width * metre, top + (1 - fy) * depth * metre

    # ----- drawing -----
    def draw(self, w, h):
        """True when something changed. Called by the console's own picture clock."""
        app = self.app
        fixtures = list(app.patch.fixtures.values())[:MOST]
        whole = len(app.patch.fixtures)
        places = self.places(fixtures)
        shape = (w, h, app.stage_dims, ds.SYSTEM.theme.name, ds.SYSTEM.scale, whole, tuple(app.stage_targets.items()), tuple(f.name for f in fixtures), tuple(places),
                 tuple(app.mounts.get(f.name) for f in fixtures) if whole <= ALL else None)
        fresh = shape != self.shape
        if fresh:
            self.shape = shape
            self.build(w, h, fixtures, places, whole)
        self.frame_chosen(fresh)
        now = time.monotonic()
        if whole > ALL and not fresh and now - self.looked < SLOW:
            return fresh
        self.looked = now
        if whole <= ALL:
            return self.light(fixtures, whole, 0) or fresh
        start = 0 if fresh else self.next
        self.next = start + PART if start + PART < len(fixtures) else 0
        return self.light(fixtures[start:start + PART], whole, start) or fresh

    def build(self, w, h, fixtures, places, whole):
        c, px, app = self.canvas, ds.SYSTEM.px, self.app
        c.delete("all")
        self.frame = left, top, metre = self.floor(w, h)
        width, depth, _height = app.stage_dims
        right, bottom = left + width * metre, top + depth * metre
        small, plain = ds.SYSTEM.font("figure.frame.tag"), ds.SYSTEM.font("secondary")
        c.create_rectangle(left, top, right, bottom, fill=FLOOR, outline="")
        step = metre if metre >= px(14) else metre * 2 if metre >= px(7) else metre * 5
        metres = round(step / metre)
        x, y = left - step * int(left / step), top - step * int(top / step)
        while x < w:
            c.create_line(x, 0, x, h, fill=GRID)
            x += step
        while y < h:
            c.create_line(0, y, w, y, fill=GRID)
            y += step
        c.create_rectangle(left, top, right, bottom, outline=LINE)
        c.create_text(left, top - px(12), text="UPSTAGE", anchor="sw", fill=MUTED, font=small)
        c.create_text(w - px(20), top - px(12) if w - right > px(90) else px(12), text=f"{metres} m grid", anchor="se" if w - right > px(90) else "ne", fill=MUTED, font=small)
        c.create_text(left, bottom + px(26), text="AUDIENCE", anchor="nw", fill=MUTED, font=small)
        words = counted(app.patch.fixtures.values())
        if fixtures and not any(f.name in app.positions for f in fixtures):
            words += "   ·   not placed yet, shown in order"
        c.create_text(left + px(92), bottom + px(26), text=words, anchor="nw", fill=MUTED, font=plain)
        for name, point in app.stage_targets.items():
            if name in STANDARD:
                continue
            x, y = self.on(point[0], point[1])
            words = c.create_text(x, y, text=name.upper(), fill=MUTED, font=small)
            box = c.bbox(words)
            c.create_rectangle(box[0] - px(14), box[1] - px(5), box[2] + px(14), box[3] + px(5), outline=LINE, tags="place")
        self.lights, self.hits, self.shown = [], [], {}
        spread = [c.create_oval(-9, -9, -9, -9, outline="", state="hidden") for _ in fixtures] if whole <= ALL else []
        core = [c.create_oval(-9, -9, -9, -9, outline="", state="hidden") for _ in fixtures] if whole <= ALL else []
        line = [c.create_line(-9, -9, -9, -9, width=px(2), state="hidden") for _ in fixtures] if whole <= ALL else []
        taken, words = [], []
        for index, (fixture, (fx, fy)) in enumerate(zip(fixtures, places)):
            x, y = self.on(fx, fy)
            self.hits.append((fixture.name, x, y))
            what = kind(fixture)
            if whole > ALL:
                r = px(4 if whole <= 256 else 2.5)
                body = [c.create_oval(x - r, y - r, x + r, y + r, fill="#263648", outline="")]
                self.lights.append((fixture, None, body[0], None, None, None))
                continue
            if what == "bar":
                a, b = px(24), px(3)
                body = [c.create_rectangle(x - a, y - b, x + a, y + b, fill="#263648", outline=LINE)]
            elif what == "wash":
                a, b = px(11), px(6)
                body = [c.create_rectangle(x - a, y - b, x + a, y + b, fill="#263648", outline=LINE)]
            else:
                a = b = px(11)
                c.create_oval(x - a, y - a, x + a, y + a, fill=MAP, outline=LINE, width=max(1, px(1.5)), tags=f"ring{index}")
                r = px(5)
                body = [c.create_oval(x - r, y - r, x + r, y + r, fill="#263648", outline="")]
            taken.append((x - a, y - b, x + a, y + b))
            words.append((x, y + b + px(4), stage3d.short_label(fixture.name)))
            self.lights.append((fixture, what, body[0], spread[index], core[index], line[index]))
        for x, y, text in words:
            item = c.create_text(x, y, text=text, anchor="n", fill=NAME, font=small, tags="name")
            box = c.bbox(item)
            if box is None or any(box[0] < t[2] and t[0] < box[2] and box[1] < t[3] and t[1] < box[3] for t in taken):
                c.delete(item)                               # it would lie over another light or name
            else:
                taken.append(box)

    def light(self, fixtures, whole, start):
        """The present light of these fixtures, the first of them being number ``start``. Only what changed is touched."""
        from lighting_state import resolve_app
        from playback_mix import mix_levels
        from stage_renderer import physical_stage_values
        from virtual_beams import DEFAULT_CALIBRATION, aim_angles, beam_state
        app, c, changed = self.app, self.canvas, False
        if not fixtures:
            return False
        physical = physical_stage_values(app, fixtures) if whole <= ALL else None
        if physical is None:
            mixed = mix_levels(app.patch, app.cues, app.faders, app.flashes, app.group_masters, app.master.get(), fixtures=fixtures)
            resolved = resolve_app(app, mixed, time.monotonic() - app.effect_start, names=[f.name for f in fixtures])
        theme = ds.SYSTEM.theme
        dark = theme.panel
        width, depth, _height = app.stage_dims
        metre = self.frame[2]
        for index, (fixture, what, body, spread, core, line) in enumerate(self.lights[start:start + len(fixtures)], start):
            if physical is None:
                values, level, _changed = resolved[fixture.name]
            else:
                values = physical.get(fixture.name, {})
                level = values.get("Dimmer", 0)
            if app.patch.blackout:
                level = 0
            mount = app.mounts.get(fixture.name, (0, 0, "Floor"))
            limits = app.stage_calibrations.get(fixture.name, DEFAULT_CALIBRATION)
            _angle, _length, wide, bright, rgb, _soft = beam_state(values, level, None, view="Top", yaw=mount[1], limits=limits, optics=app.stage_optics.get(fixture.name))
            if not level or not any(rgb):
                bright = 0
            key = (round(bright, 2), tuple(round(v, 2) for v in rgb))
            if what == "head":
                heading, pitch = aim_angles(values, None, mount[1], limits)
                pitch = stage3d.aim_without_tilt("Tilt" in fixture.channels, pitch)
                key += round(heading, 2), round(pitch, 2), round(wide, 3)
            if self.shown.get(index) == key:
                continue
            self.shown[index], changed = key, True
            c.itemconfigure(body, fill=mix(theme.raised, rgb, .35 + .65 * bright) if bright else "#263648")
            if what != "head":
                continue
            c.itemconfigure(f"ring{index}", outline=mix(theme.border, rgb, .3 + .7 * bright) if bright else LINE)
            reached = None
            if bright:
                fx, fy = self.places_of(index)
                ex, ey, _ez, floor, travel = trace_stage(fx, fy, mount[0], heading, pitch, app.stage_dims)
                reached = (ex, ey, floor, travel)
            if reached is None or not reached[2]:                    # dark, or the light does not come down on the stage
                for item in (spread, core, line):
                    c.itemconfigure(item, state="hidden")
                continue
            (x, y), (sx, sy) = self.on(reached[0], reached[1]), self.on(fx, fy)
            r = max(ds.SYSTEM.px(12), min(ds.SYSTEM.px(60), (.05 + reached[3] * wide * .6) * metre))
            for item, share, size in ((spread, .22, 1.0), (core, .45, .45)):
                c.coords(item, x - r * size, y - r * size * .64, x + r * size, y + r * size * .64)
                c.itemconfigure(item, fill=mix(dark, rgb, share * (.3 + .7 * bright)), state="normal")
            c.coords(line, sx, sy, x, y)
            c.itemconfigure(line, fill=mix(dark, rgb, .4 * (.3 + .7 * bright)), state="normal")
        return changed

    def places_of(self, index):
        name, x, y = self.hits[index]
        left, top, metre = self.frame
        width, depth, _height = self.app.stage_dims
        return (x - left) / (width * metre), 1 - (y - top) / (depth * metre)

    def frame_chosen(self, fresh):
        names = frozenset(self.chosen()) if self.chosen is not None else frozenset()
        if names == self.framed and not fresh:
            return
        self.framed = names
        c, px = self.canvas, ds.SYSTEM.px
        c.delete("chosen")
        r = px(17) if len(self.lights) <= ALL else px(6)
        if len(self.hits) <= ALL:                            # lights that stand close together: the frames stay apart
            near = min((max(abs(x - u), abs(y - v)) for i, (_n, x, y) in enumerate(self.hits) for _m, u, v in self.hits[:i]), default=2 * r)
            r = max(px(12), min(r, near / 2))
        for name, x, y in self.hits:
            if name in names:
                c.create_rectangle(x - r, y - r, x + r, y + r, outline=CHOSEN, width=px(2) if r > px(10) else 1, tags="chosen")

    # ----- pointing -----
    def metres(self, x, y):
        """(across, deep) of a place on the picture, in metres; a little beside the stage counts too."""
        left, top, metre = self.frame
        width, depth, _height = self.app.stage_dims
        return max(-3.0, min(width + 3.0, (x - left) / metre)), max(-6.0, min(depth + 3.0, depth - (y - top) / metre))

    def light_at(self, x, y):
        """The nearest light within reach of a finger, or None."""
        near = min(self.hits, key=lambda hit: (hit[1] - x) ** 2 + (hit[2] - y) ** 2, default=None)
        return near[0] if near is not None and (near[1] - x) ** 2 + (near[2] - y) ** 2 <= ds.SYSTEM.px(20) ** 2 else None

    def lights_in(self, x0, y0, x1, y1):
        (x0, x1), (y0, y1) = sorted((x0, x1)), sorted((y0, y1))
        return [name for name, x, y in self.hits if x0 <= x <= x1 and y0 <= y <= y1]
