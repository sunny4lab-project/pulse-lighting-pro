"""The 3D stage for rigs of any size: every light, at once, without paging.

Up to 64 lights the stage is drawn as it always was. Above that this module takes over: colours, aim and beams of all lights are
worked out together with numpy and drawn by gpu_crowd. Without a graphics card the picture is plainer (``plain``): every light, the
spot each one throws and the outline of the room, no beams. While output is on, the picture shows the DMX
that was sent; reading it costs the show nothing. Every light is always drawn, whatever the detail: detail decides how.

DMX comes first. The picture is drawn right after a set of values was handed over, takes one fifth of the time at the most, and
in Automatic gives up sharpness before it takes more. Nothing is sent from here."""
import math
import time
from dataclasses import dataclass

import fixture_pixels
import stage3d
import color_mix
from virtual_beams import DEFAULT_CALIBRATION

try:
    import numpy as np
except ImportError:
    np = None

FROM = 65                                   # lights
HEAD, LENS, SEGMENT = .13, .16, .05         # metres
BAR_LENGTH = 1.0                            # when nobody said how long a bar is
LOOK_EVERY = .25                            # seconds between looks whether somebody moved or mounted a light
DARK = .02, .02, .025
CHOICES = ("Automatic", "Low", "Medium", "High")


@dataclass(frozen=True)
class Detail:
    name: str
    sharp: float                            # part of the canvas's own pixels
    spots: int                              # lights that light the room truly; all others throw a soft pool
    head_pixels: float                      # a head smaller than this on the screen is a dot
    beams: bool = True


LEVELS = (Detail("Lowest", .34, 0, 1e9), Detail("Low", .5, 8, 14), Detail("Medium", .75, 24, 7), Detail("High", 1.0, 64, 4))
SLOW, FAST = .024, .013                     # seconds one picture may take before Automatic goes down, and below which it goes up again


@dataclass
class Picture:
    heads: object
    dots: object
    pools: object
    beams: object
    rings: object
    lights: list
    least: float
    haze: float


def wanted(app, count):
    return np is not None and count >= FROM


class LargeStage:
    def __init__(self, app):
        self.app = app
        self.key = self.kept = None
        self.next_look = 0.0
        self.level, self.took, self.calm = 2, 0.0, 0        # Automatic starts in the middle
        self.skip = 2                                       # pictures that say nothing about the next ones: the first of a rig or of a detail
        self.screen = None                                  # (x, y) of every light on the canvas, for clicks
        self.camera = None
        self.arranged = 0
        self.item = None
        self._picked = None, np.empty(0, np.int64)
        self.bright = None                                  # of every light, 0 to 1, as in the last picture

    # ----- what rarely changes: where the lights are and how they are mounted -----
    def _signature(self, hidden):
        app = self.app
        lengths = (getattr(app, "studio_layout", None) or {}).get("lengths", {})
        return (list(app.patch.fixtures.values()), dict(app.positions), dict(app.mounts), dict(app.stage_calibrations), dict(app.stage_optics), app.stage_dims, hidden, dict(lengths))

    def _arrange(self, hidden, now):
        fixtures = list(self.app.patch.fixtures.values())
        if self.key is not None and now < self.next_look and self.key[0] == fixtures and self.key[6] == hidden:
            return
        self.next_look = now + LOOK_EVERY
        signature = self._signature(hidden)
        if signature == self.key:
            return
        import vector_look
        app, dims = self.app, self.app.stage_dims
        self.key, self.look = signature, vector_look.Look(app.patch)
        fixtures, lengths = signature[0], signature[7]
        count = len(fixtures)
        # Lights that nobody has placed yet stand in rows over the whole stage, in the order of the patch (as in the view from above).
        columns = max(1, math.ceil((count * 1.7) ** .5))
        rows = max(1, math.ceil(count / columns))
        at = np.empty((count, 3))
        yaw, limits = np.zeros(count), np.empty((count, 4))
        self.placed = 0
        for i, f in enumerate(fixtures):
            position, mount = app.positions.get(f.name), app.mounts.get(f.name)
            if position is None:
                position = (i % columns + .5) / columns, (i // columns + .5) / rows
            else:
                self.placed += 1
            at[i] = position[0] * dims[0], position[1] * dims[1], mount[0] if mount else 0
            yaw[i] = mount[1] if mount else 0
            limits[i] = app.stage_calibrations.get(f.name, DEFAULT_CALIBRATION)
        self.at, self.yaw, self.limits = at, yaw, limits
        self.shown = np.array([f.group not in hidden for f in fixtures], bool) if hidden else np.ones(count, bool)
        universes = sorted({f.universe for f in fixtures})
        line = {u: i * 512 for i, u in enumerate(universes)}
        self.universes = universes
        self.base = np.array([line[f.universe] + f.address - 1 for f in fixtures], np.int64)
        self.bars = {}
        for number, kind in enumerate(self.look.kinds):
            if kind.bars:
                own = np.array([lengths.get(name, BAR_LENGTH) for name in kind.names])
                along = (np.arange(len(kind.bars)) + .5) / len(kind.bars) - .5
                turn = np.radians(yaw[kind.order])
                place = at[kind.order][:, None, :] + (own[:, None] * along)[:, :, None] * np.stack([np.cos(turn), -np.sin(turn), np.zeros(len(turn))], 1)[:, None, :]
                self.bars[number] = place, np.maximum(SEGMENT, own / len(kind.bars) * .8)
        self.optics = []                                                 # lights whose colour wheel or shutter somebody described
        for number, kind in enumerate(self.look.kinds):
            alike = {}
            for row, name in enumerate(kind.names):
                profile = app.stage_optics.get(name)
                if profile and ("ColorWheel" in profile or "Shutter" in profile):
                    alike.setdefault(repr((profile.get("ColorWheel"), profile.get("Shutter"))), (profile, []))[1].append(row)
            for profile, rows_ in alike.values():
                self.optics.append((number, np.array(rows_), *self._tables(profile)))
        # Trusses for the lights that hang: from the first to the last of a row, and no closer than a metre, or they would close to a roof.
        self.rig, rows_ = [], {}
        for x, y, z in np.unique(np.round(at[at[:, 2] > 1.2], 1), axis=0).tolist():
            low, high = rows_.get((z, y), (x, x))
            rows_[z, y] = min(low, x), max(high, x)
        last = None
        for (z, y), (low, high) in sorted(rows_.items()):
            if last is None or z != last[0] or y - last[1] >= 1:
                self.rig += [(low, y, z), (high, y, z)]
                last = z, y
        self.arranged, self.skip = self.arranged + 1, 2
        self.static = "large", id(self), self.arranged
        self._picked = None, np.empty(0, np.int64)

    @staticmethod
    def _tables(profile):
        from virtual_beams import mapped_value
        wheel = np.ones((256, 3))
        closed = np.zeros(256, bool)
        for value in range(256):
            colour = mapped_value(profile, "ColorWheel", {"ColorWheel": value})
            if colour is not None:
                wheel[value] = np.array(colour) / 255
            closed[value] = mapped_value(profile, "Shutter", {"Shutter": value}) == "closed"
        return ("ColorWheel" in profile and wheel), ("Shutter" in profile and closed)

    # ----- what changes: the values, from the DMX that was sent or, without output, from the show -----
    def _values(self, elapsed):
        """[(kind, table of values, level)], and whether they were sent."""
        app, session = self.app, getattr(self.app, "installation_session", None)
        if session is None:
            self.look.work_out(app, elapsed)
            overlay = self._director()
            return [(kind, *overlay(kind)) for kind in self.look.kinds], False
        frames = session.last_written_frames or session.plan.safe_frames()
        dark = bytes(512)
        sent = np.frombuffer(b"".join(frames.get(u, dark) for u in self.universes), np.uint8)
        result = []
        for kind in self.look.kinds:
            base, table = self.base[kind.order], np.zeros((len(kind.names), len(kind.keys)), np.int32)
            for key, column in kind.at.items():
                offset = kind.channels[key]
                if offset:
                    table[:, column] = sent[base + offset - 1]
            level = np.full(len(kind.names), 255) if not kind.channels.get("Dimmer") else table[:, kind.at["Dimmer"]]
            result.append((kind, table, level))
        return result, True

    def _director(self):
        """The Director's look over the show, for the picture only: automation.preview_overlay."""
        app = self.app
        look = None if app.director_override.get() or app.auto_mode.get() == "Manual" else app.director_look
        if look is None or app.director.mode == "Manual":
            return lambda kind: (kind.values, kind.level)
        from group_paths import master_of
        group, weight, master = app.director_group.get(), 1 if app.director.mode == "Auto" else .35, app.master.get()

        def overlay(kind):
            fixtures = [app.patch.fixtures[name] for name in kind.names]
            mine = np.array([group in ("All preview groups", f.group) for f in fixtures], bool)
            scale = np.array([master * master_of(app.group_masters, f.group) / 10000 for f in fixtures])
            values = kind.values.copy()
            for key, value in look.items():
                if key != "Dimmer" and key in kind.at:
                    column = values[:, kind.at[key]]
                    values[:, kind.at[key]] = np.where(mine, np.rint((1 - weight) * column + weight * value), column)
            level = np.where(mine, np.rint((1 - weight) * kind.level + weight * look["Dimmer"] * scale), kind.level)
            return values, np.zeros_like(level) if app.patch.blackout else level
        return overlay

    @staticmethod
    def _colour(kind, table, cells=None):
        """Light from 0 to 1: white, amber and named emitters added. ``cells``: of each segment."""
        def get(part):
            if cells is not None:
                return table[:, kind.cells[part]] if part in kind.cells else 0
            return table[:, kind.at[part]] if part in kind.at else 0
        coloured = any(c in (kind.cells if cells is not None else kind.at) for c in ("Red", "Green", "Blue", "White", "Amber", "UV"))
        named = [key for key in kind.at if key[:8] == "Emitter " or key == "Lime"] if cells is None else ["Lime"] if "Lime" in kind.cells else []
        shape = (len(table), len(kind.bars), 3) if cells is not None else (len(table), 3)
        if not coloured and not named:
            return np.ones(shape)
        white, amber = get("White"), get("Amber")
        violet = get("UV")
        rgb = np.empty(shape)
        rgb[..., 0], rgb[..., 1], rgb[..., 2] = get("Red") + white + amber + violet / 3, get("Green") + white + amber * .6, get("Blue") + white + violet
        for key in named:
            rgb += np.asarray(get(key))[..., None] * np.array(color_mix.tint(key) or color_mix.WHITE)
        return np.minimum(rgb / 255, 1)

    def scene(self, elapsed, strobe):
        """Colour (0-1, brightness in it), direction, beam length and radius, softness of every light; and the segments of bars."""
        count = len(self.at)
        rgb, softness, width = np.zeros((count, 3)), np.zeros(count), np.empty(count)
        pan, tilt, tilts = np.full(count, 128 / 255), np.full(count, 128 / 255), np.zeros(count, bool)
        values, sent = self._values(elapsed)
        cells = []
        self.bright = np.zeros(count)
        dark = self.app.patch.blackout
        for number, (kind, table, level) in enumerate(values):
            order = kind.order

            def share(key, default):
                return table[:, kind.at[key]] / 255 if key in kind.at else default
            for axis, into in (("Pan", pan), ("Tilt", tilt)):
                if axis in kind.at:
                    into[order] = (table[:, kind.at[axis]] * 256 + table[:, kind.at[axis + "Fine"]]) / 65535 if axis + "Fine" in kind.at else table[:, kind.at[axis]] / 255
            tilts[order] = "Tilt" in kind.at
            frost = share("Frost", 0.0)
            width[order] = (.025 + .12 * share("Zoom", 80 / 255)) * (.2 + .8 * share("Iris", 1.0)) * (1 + .6 * frost)
            softness[order] = np.maximum(frost, 1 - share("Focus", 1.0))
            bright = np.zeros(len(order)) if dark else level / 255
            self.bright[order] = bright
            if strobe and "Strobe" in kind.at:
                rate = table[:, kind.at["Strobe"]] / 255 * 2
                bright = np.where((rate > 0) & ((elapsed * rate) % 1 >= .5), 0, bright)
            if kind.bars:
                dots = self._colour(kind, table, True)
                if "Dimmer" in kind.cells:
                    dots = dots * (table[:, kind.cells["Dimmer"]] / 255)[:, :, None]
                dots = dots * bright[:, None, None]
                mine = dots.mean(1)
                cells.append((number, dots))
            else:
                mine = self._colour(kind, table) * bright[:, None]
            for which, rows, wheel, closed in self.optics:
                if which == number:
                    if wheel is not False and "ColorWheel" in kind.at:
                        mine[rows] *= wheel[table[rows, kind.at["ColorWheel"]]]
                    if closed is not False and "Shutter" in kind.at:
                        mine[rows] *= ~closed[table[rows, kind.at["Shutter"]]][:, None]
            rgb[order] = mine
        heading = np.radians(self.yaw + self.limits[:, 0] + (self.limits[:, 1] - self.limits[:, 0]) * pan)
        pitch = np.radians(self.limits[:, 2] + (self.limits[:, 3] - self.limits[:, 2]) * tilt)
        pitch = np.where(tilts, pitch, math.radians(-45))                # stage3d.aim_without_tilt
        flat = np.cos(pitch)
        direction = np.stack([np.sin(heading) * flat, np.cos(heading) * flat, np.sin(pitch)], 1)
        return rgb, direction, width, softness, cells, sent

    def _reach(self, direction):
        """How far each beam goes until it meets the room, and which wall: stage_renderer.trace_stage."""
        bound = np.where(direction > 0, np.array(self.app.stage_dims, float), 0.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            far = np.where(np.abs(direction) > 1e-7, np.maximum(0, (bound - self.at) / direction), np.inf)
        axis = far.argmin(1)
        return far[np.arange(len(far)), axis], axis

    def picture(self, camera, detail, elapsed, strobe, beams_on, room, chosen, scale):
        rgb, direction, width, softness, cells, self.sent = self.scene(elapsed, strobe)
        shown, at = self.shown, self.at
        lit = shown & (rgb.max(1) > .004)
        self.lit = int(lit.sum())
        here = np.nonzero(shown)[0]
        lens = np.where(lit[:, None], rgb, np.array(DARK))
        depth = np.maximum((at - np.array(camera.eye)) @ np.array(camera.forward), .1)
        near = camera.focal * HEAD * 2 / depth >= detail.head_pixels
        bars = np.zeros(len(at), bool)
        for number, _dots in cells:
            bars[self.look.kinds[number].order] = True
        full, far = here[near[here] & ~bars[here]], here[~near[here] & ~bars[here]]
        heads = np.concatenate([at[full], direction[full], lens[full]], 1)
        dots = [np.concatenate([at[far], np.maximum(lens[far], .05), np.full((len(far), 1), LENS)], 1)]
        for number, colours in cells:
            place, size = self.bars[number]
            keep = shown[self.look.kinds[number].order]
            colours = np.maximum(colours[keep].reshape(-1, 3), .03)
            dots.append(np.concatenate([place[keep].reshape(-1, 3), colours, np.repeat(size[keep], place.shape[1])[:, None]], 1))
        on = np.nonzero(lit)[0]
        travel, wall = self._reach(direction)
        on = on[travel[on] > .05]
        radius = .05 + travel * width * .6
        lights, pools = [], np.empty((0, 12))
        if len(on):
            strong = on[np.argsort(-rgb[on].sum(1), kind="stable")]
            true, rest = strong[:detail.spots], strong[detail.spots:]
            for i in true.tolist():                                       # light the room itself, as the small stage does
                spread = math.atan(radius[i] / travel[i])
                lights.append((tuple(at[i]), tuple(direction[i]), tuple(rgb[i]), math.cos(spread * (1.15 + softness[i] * .4)), math.cos(spread * .55)))
            pools = self._pools(rest, direction, travel, wall, radius, rgb, room)
        beams = np.concatenate([at[on], direction[on], travel[on][:, None], radius[on][:, None], rgb[on] * .9], 1) if beams_on and detail.beams and len(on) else np.empty((0, 11))
        rings = at[chosen]
        rings = np.concatenate([rings, np.tile((.33, .92, .94), (len(rings), 1)), np.full((len(rings), 1), .6)], 1)
        # Thousands of beams through one another would only be white: together they carry the light of about a hundred.
        return Picture(heads, np.concatenate(dots), pools, beams, rings, lights, max(1.5, 3 * scale), min(1.0, (120 / max(1, len(on))) ** .5))

    def _pools(self, on, direction, travel, wall, radius, rgb, room):
        """The spot each beam makes where it lands: an ellipse on that wall, or on the riser."""
        end = self.at[on] + direction[on] * travel[on][:, None]
        axis, W, D = wall[on], *self.app.stage_dims[:2]
        normal = np.zeros((len(on), 3))
        normal[np.arange(len(on)), axis] = -np.sign(direction[on][np.arange(len(on)), axis])
        end = end + normal * .02
        if room:
            riser = (axis == 2) & (end[:, 0] > W * .19) & (end[:, 0] < W * .81) & (end[:, 1] > D * .26) & (end[:, 1] < D * .74)
            end[riser, 2] += .3
        slant = np.abs((direction[on] * normal).sum(1)).clip(.2, 1)
        along = direction[on] - (direction[on] * normal).sum(1)[:, None] * normal
        length = np.linalg.norm(along, axis=1, keepdims=True)
        helper = np.roll(normal, 1, axis=1)
        along = np.where(length > 1e-4, along / np.maximum(length, 1e-4), helper)
        wide = np.cross(normal, along)
        r = radius[on][:, None] * 1.25
        return np.concatenate([end, along * r / slant[:, None], wide * r, rgb[on]], 1)

    # ----- the canvas -----
    def _detail(self):
        choice = self.app.stage_detail.get()
        return LEVELS[self.level] if choice == "Automatic" else LEVELS[max(1, CHOICES.index(choice))] if choice in CHOICES else LEVELS[2]

    def _learn(self, took):
        """Automatic: sharper when there is room, plainer when a picture takes too long. Slow to change, so it does not flicker."""
        if self.skip:
            self.skip -= 1
            return
        self.took = took if not self.took else self.took + (took - self.took) * .3
        if self.app.stage_detail.get() != "Automatic":
            return
        self.calm = self.calm + 1 if self.took < FAST else 0
        if self.took > SLOW and self.level > 0:
            self.level, self.took, self.calm, self.skip = self.level - 1, 0.0, 0, 2
        elif self.calm > 40 and self.level < len(LEVELS) - 1:
            self.level, self.took, self.calm, self.skip = self.level + 1, 0.0, 0, 2

    def pause(self):
        """Seconds until the next picture may begin: this one took a fifth of the time at the most while output is on."""
        return self.took * (4 if getattr(self.app, "live_output_active", False) else 1)

    def wait_for_values(self, now=None):
        """Milliseconds to wait so that the picture is drawn just after a set of values was handed over, not just before; 0 = draw now."""
        live = getattr(self.app, "live_output", None)
        due = getattr(live, "_due", None)
        if live is None or not live.running or due is None:
            return 0
        left = due - (time.perf_counter() if now is None else now)
        return max(1, round(left * 1000) + 2) if 0 < left < min(self.took, .030) else 0

    def draw(self, c, gpu, w, h, camera, room, beams, hidden):
        """Render for this canvas. Returns True when it drew, False when nothing had changed."""
        import tkinter as tk
        import gpu_stage
        app, began = self.app, time.perf_counter()
        self._arrange(hidden, began)
        orbit, zoom, offset = camera
        strobe = app.animate_strobe.get()
        chosen = self._chosen()
        detail = self._detail()
        session = getattr(app, "installation_session", None)
        still = None
        if session is not None:                                          # the same frames as last time: nothing to draw
            sent = session.last_written_frames
            still = b"".join(sent.get(u, b"") for u in self.universes) if not strobe else None
        elif not (app.effects.animating or strobe or app.transition or getattr(app, "pixel_layer", None) is not None or app.preview_effect_name):
            still = tuple(map(tuple, map(dict.values, app.patch.levels.values()))), app.master.get(), tuple(app.group_masters.items()), tuple(app.faders.items()), \
                frozenset(app.flashes), str(app.director_look), app.auto_mode.get(), app.director_override.get(), app.director_group.get(), frozenset(getattr(app, "highlight", ()) or ())
        moving = (c, orbit, zoom, offset, w, h) != getattr(self, "_view", None)
        self._view = c, orbit, zoom, offset, w, h
        # While the camera moves the picture is plainer; when it rests one sharp picture follows.
        level = LEVELS[max(0, LEVELS.index(detail) - 1)] if moving else detail
        key = None if still is None else (still, gpu is None, app.patch.blackout, self.static, orbit, zoom, offset, w, h, room, beams, chosen.tobytes(), level.name, app.stage_screen_image, c)
        if key is not None and key == getattr(self, "_drawn", None):
            return False
        if gpu is None:
            level = Detail(level.name, min(.75, level.sharp), 0, 1e9, False)        # every light a dot, every beam its spot
        sharp = level.sharp
        sw, sh = max(100, round(w * sharp)), max(60, round(h * sharp))
        cam = stage3d.Camera(app.stage_dims, sw, sh, orbit, zoom, (offset[0] * sw / w, offset[1] * sh / h))
        picture = self.picture(cam, level, time.monotonic() - app.effect_start, strobe, beams, room, chosen, sw / w)
        if gpu is not None:
            app.sync_screen_image(gpu)
        try:
            frame = self.plain(cam, sw, sh, picture, room) if gpu is None else gpu.render(cam, sw, sh, app.stage_dims, self.rig, picture.lights, [], [], room=room, static_key=self.static, crowd=picture)
        except Exception as exc:
            gpu_stage.disable(f"GPU rendering failed: {exc}")
            app.stage_geometry_key = app.stage_render_key = None
            return True
        self._show(c, frame, sw, sh, w, h, tk)
        self.camera = stage3d.Camera(app.stage_dims, w, h, orbit, zoom, offset)
        self.screen = None                                               # worked out at the next click
        self._words(c, w, level)
        self._drawn = key
        self._learn(time.perf_counter() - began)
        return True

    def _chosen(self):
        """The numbers of the selected lights. Kept while the same selection stands: it may hold thousands."""
        app = self.app
        picked = (app.group_selection if app.group_selection is not None else app.table.selection()) if app.programmer_selected.get() else ()
        if self._picked[0] is None or self._picked[0] != (picked, app.inspected_fixture):
            names = set(picked) | ({app.inspected_fixture} if app.inspected_fixture else set())
            self._picked = (picked.copy() if isinstance(picked, set) else picked, app.inspected_fixture), \
                np.array(sorted(self.look.number[n] for n in names if n in self.look.number), np.int64)
        return self._picked[1]

    def _show(self, c, frame, sw, sh, w, h, tk):
        images = self.app.gpu_images.get(c)
        if images is None:
            images = self.app.gpu_images[c] = (tk.PhotoImage(master=c), tk.PhotoImage(master=c))
        display = images[0]
        if (sw, sh) != (w, h):
            frame = _stretch(frame, sw, sh, w, h)
        display.configure(data=frame, format="PPM")
        if self.app.stage_geometry_key != ("large", str(c)) or self.item is None or not c.type(self.item):
            c.delete("preview-beam", "preview-layout", "preview-marker", "preview-gpu", "preview-selection")
            self.item = c.create_image(0, 0, anchor="nw", image=display, tags="preview-gpu")
            self.app.stage_geometry_key = "large", str(c)
            self.app.stage_hits, self.app.stage_markers = [], {}
            self._said = None

    def _words(self, c, w, level):
        app, count = self.app, len(self.at)
        under = getattr(app, "stage_words", None) if c is app.stage else None       # the Visualizer says it under the picture
        if under is not None and not under.winfo_manager():
            under = None
        if w < 320 * app.design.scale and under is None:
            words = ""
        else:
            words = f"{int(self.shown.sum()):,} lights · {self.lit:,} lit · {'as sent' if self.sent else 'from the show'} · detail {level.name.lower()}"
            if count > self.placed:
                words += f"\n{count - self.placed:,} not placed yet: shown in rows"
        if under is not None:
            from widget_updates import set_options
            set_options(under, text=words.replace("\n", " · "))
        if (words, under) != getattr(self, "_said", None):
            c.delete("preview-layout")
            if words and under is None:
                c.create_text(w - 10, 8, anchor="ne", justify="right", text=words, fill="#8ba5bc", font=("Segoe UI", 8), tags="preview-layout")
            self._said = words, under

    # ----- without a graphics card -----
    def plain(self, camera, w, h, picture, room):
        image = np.empty((h, w, 3), np.float32)
        image[:] = 6, 12, 24

        def project(points):
            away = np.asarray(points, float) - np.array(camera.eye)
            depth = away @ np.array(camera.forward)
            ahead = np.maximum(depth, 1e-6)
            x, y = camera.cx + camera.focal * (away @ np.array(camera.right)) / ahead, camera.cy - camera.focal * (away @ np.array(camera.up)) / ahead
            return np.clip(x, -9e6, 9e6), np.clip(y, -9e6, 9e6), depth

        def spots(points, colours, metres, flat, least):
            """Soft round spots, added up; ``flat`` presses them down as they lie on the floor."""
            if not len(points):
                return
            x, y, depth = project(points)
            size = np.clip(np.rint(camera.focal * metres / np.maximum(depth, .1)), least, 5).astype(int)
            for reach in np.unique(size):
                mine = (size == reach) & (depth > camera.near) & (x >= reach) & (x < w - reach) & (y >= reach) & (y < h - reach)
                at_x, at_y, light = x[mine].astype(int), y[mine].astype(int), colours[mine]
                for dy in range(-reach, reach + 1):
                    for dx in range(-reach, reach + 1):
                        away = (dx * dx + (dy / flat) ** 2) / (reach + .5) ** 2
                        if away < 1:
                            np.add.at(image, (at_y + dy, at_x + dx), light * (255 * (1 - away)))
        W, D, H = self.app.stage_dims
        corners = [(x, y, z) for x in (0, W) for y in (0, D) for z in ((0, H) if room else (0,))]
        for a in corners:
            for b in corners:
                if a < b and sum(p != q for p, q in zip(a, b)) == 1:
                    x, y, depth = project(np.linspace(a, b, 700))
                    on = (depth > camera.near) & (x >= 0) & (x < w) & (y >= 0) & (y < h)
                    image[y[on].astype(int), x[on].astype(int)] = 54, 72, 100
        if len(picture.pools):
            spots(picture.pools[:, :3], picture.pools[:, 9:] * .55, np.linalg.norm(picture.pools[:, 6:9], axis=1), .5, 1)
        dots = picture.dots
        spots(dots[:, :3], dots[:, 3:6], dots[:, 6] * .7, 1, 1)
        if len(picture.rings):
            x, y, depth = project(picture.rings[:, :3])
            turn = np.linspace(0, 2 * np.pi, 24, endpoint=False)
            at_x, at_y = (x[:, None] + 6 * np.cos(turn)).ravel(), (y[:, None] + 6 * np.sin(turn)).ravel()
            on = (np.repeat(depth, 24) > camera.near) & (at_x >= 0) & (at_x < w) & (at_y >= 0) & (at_y < h)
            image[at_y[on].astype(int), at_x[on].astype(int)] = 85, 235, 240
        return b"P6 %d %d 255\n" % (w, h) + np.minimum(image, 255).astype(np.uint8).tobytes()

    # ----- clicks -----
    def _on_screen(self):
        if self.screen is None and self.camera is not None:
            cam = self.camera
            away = self.at - np.array(cam.eye)
            depth = away @ np.array(cam.forward)
            ahead = np.maximum(depth, 1e-6)
            x, y = cam.cx + cam.focal * (away @ np.array(cam.right)) / ahead, cam.cy - cam.focal * (away @ np.array(cam.up)) / ahead
            good = (depth > cam.near) & self.shown
            self.screen = np.where(good, x, -1e6), np.where(good, y, -1e6), depth
        return self.screen

    def pick(self, x, y, reach=12):
        """The light under the pointer: of those within reach the nearest to it, and of equals the one in front."""
        spots = self._on_screen()
        if spots is None or len(spots[0]) != len(self.look.names):
            return None
        away = (spots[0] - x) ** 2 + (spots[1] - y) ** 2
        found = np.nonzero(away <= reach * reach)[0]
        if not len(found):
            return None
        return self.look.names[found[np.lexsort((spots[2][found], np.round(away[found])))[0]]]

    def inside(self, x0, y0, x1, y1):
        """Every light in a box on the canvas, in the order of the patch."""
        spots = self._on_screen()
        if spots is None:
            return []
        (left, right), (top, bottom) = sorted((x0, x1)), sorted((y0, y1))
        found = np.nonzero((spots[0] >= left) & (spots[0] <= right) & (spots[1] >= top) & (spots[1] <= bottom))[0]
        return [self.look.names[i] for i in found.tolist()]


def _stretch(frame, sw, sh, w, h):
    """The picture at the size of the canvas: each pixel repeated."""
    data = np.frombuffer(frame, np.uint8, offset=len(frame) - sw * sh * 3).reshape(sh, sw, 3)
    across, down = np.arange(w) * sw // w, np.arange(h) * sh // h
    return b"P6 %d %d 255\n" % (w, h) + data[down][:, across].tobytes()
