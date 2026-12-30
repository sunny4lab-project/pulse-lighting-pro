"""Aiming and colours with the finger: one pad for each, used on the Programmer, on Fixtures, on Nocturne's Programming page and large in a window of its own.

  AimPad      drag, and the chosen heads turn while you drag. "Together": each from its own place, so a fan stays a fan. "All the same": all to one
              direction. "On stage": the pad is the floor of the stage, and the light goes where the finger is (stage_teach.py).
  ColourPad   across the colour, down from white to strong; below it the whites from warm to cool. The lights change while you drag.
What they do to the lights is live_hand.py: permission, limits, one step to undo for each drag. There is no drawing for these; they use the keys, cards and
colours the pages have (docs/phase8)."""
import colorsys
import tkinter as tk
from tkinter import ttk

import design_system as ds
import live_hand
import stage_teach
from enterprise_controls import RING, WELL, read_attribute
from enterprise_theme import ACCENT, SUBTLE, TEXT
from light_colour import LightColour

EVERY = 40                                                  # ms between two changes of the lights while the finger moves
WAYS = ("Together", "All the same", "On stage")
HINTS = {"Together": "Drag anywhere: each light moves from its own place", "All the same": "Drag: all of them point the same way",
         "On stage": "Drag to the spot you want lit"}
DOTS = 64
FACE = 1.6                                                  # metres: the face of somebody who stands there
COLOURS = (("Warm white", "#ffd2a0"), ("Cool white", "#e6f0ff"), ("Amber", "#ff9a30"), ("Red", "#ff1a10"), ("Pink", "#ff5fa8"), ("Magenta", "#ff00c8"),
           ("Purple", "#6a2bd8"), ("Blue", "#1030ff"), ("Sky blue", "#30a0ff"), ("Teal", "#00c8a0"), ("Green", "#20d060"), ("Yellow", "#ffd800"))
WARM, COOL = (255, 170, 95), (200, 222, 255)
_HUES = ((12, "red"), (38, "orange"), (52, "amber"), (68, "yellow"), (160, "green"), (195, "teal"), (215, "sky blue"), (255, "blue"), (285, "purple"), (322, "magenta"), (345, "pink"), (361, "red"))


def rgb_of(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def called(rgb):
    """A colour in words: "deep blue", "pale pink", "warm white"."""
    if rgb is None or not max(rgb):
        return "no colour"
    hue, strong, bright = colorsys.rgb_to_hsv(*(v / 255 for v in rgb))
    if strong < .12:
        return "white"
    if strong < .5 and 15 <= hue * 360 <= 55:
        return "warm white"
    if strong < .25 and 190 <= hue * 360 <= 250:
        return "cool white"
    name = next(word for end, word in _HUES if hue * 360 < end)
    return ("pale " if strong < .45 else "soft " if strong < .75 else "") + name


class _Pad(tk.Canvas):
    """What both pads share: the lights are changed at most every EVERY ms while the finger moves, and once more when it lets go."""

    def __init__(self, parent, app, hand, **options):
        super().__init__(parent, background=WELL, highlightthickness=1, highlightbackground=RING, highlightcolor=ACCENT, takefocus=1, borderwidth=0, **options)
        self.app, self.hand, self.waiting, self.job, self.seen = app, hand, None, None, None
        self.allowed = lambda: True                          # a page may lock its pad
        self.told = lambda words: None                       # the page may show what the pad says
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Button-1>", self.press)
        self.bind("<B1-Motion>", self.drag)
        self.bind("<ButtonRelease-1>", self.release)
        self.bind("<Destroy>", lambda _e: self.stop(), add="+")

    def later(self, what):
        self.waiting = what
        if self.job is None and len(self.hand.names) <= live_hand.LIVE:
            self.job = self.after(EVERY, self.flush)

    def flush(self):
        self.job = None
        what, self.waiting = self.waiting, None
        if what is not None and self.hand.busy:
            what()

    def release(self, _event=None):
        self.stop()
        self.redraw()

    def stop(self):
        if self.job is not None:
            try:
                self.after_cancel(self.job)
            except tk.TclError:
                pass
        self.flush()
        self.hand.finish()

    def redraw(self):
        self.seen = None
        self.refresh()


class AimPad(_Pad):
    def __init__(self, parent, app, height=150):
        super().__init__(parent, app, live_hand.Aim(app), height=height, width=60)
        self.way, self.fine, self.face = WAYS[0], False, False
        self.point = None                                    # on the stage: the spot in metres
        self.start = None
        for key, step in (("Left", (-1, 0)), ("Right", (1, 0)), ("Up", (0, 1)), ("Down", (0, -1))):
            self.bind(f"<{key}>", lambda e, s=step: self.nudge(s, e.state & 1) or "break")

    # ----- places on the pad -----
    def turned(self):
        settings = getattr(getattr(self.app, "joystick", None), "settings", {})
        return bool(settings.get("turn_pan")), bool(settings.get("turn_tilt"))

    def area(self):
        return max(1, self.winfo_width() - 24), max(1, self.winfo_height() - 24)

    def spot(self, pan, tilt):
        (w, h), (side, over) = self.area(), self.turned()
        x, y = pan / 65535, tilt / 65535
        return 12 + (1 - x if side else x) * w, 12 + (y if over else 1 - y) * h

    def value(self, x, y):
        (w, h), (side, over) = self.area(), self.turned()
        x, y = min(1.0, max(0.0, (x - 12) / w)), min(1.0, max(0.0, (y - 12) / h))
        return (1 - x if side else x) * 65535, (y if over else 1 - y) * 65535

    def floor(self):
        """(left, top, pixels of a metre): the stage in its own shape, the audience below."""
        width, depth, _height = self.app.stage_dims
        w, h = self.winfo_width(), self.winfo_height()
        metre = max(.5, min((w - 40) / width, (h - 44) / depth))
        return (w - width * metre) / 2, (h - depth * metre) / 2, metre

    def metres(self, x, y):
        left, top, metre = self.floor()
        width, depth, _height = self.app.stage_dims
        return max(-3.0, min(width + 3.0, (x - left) / metre)), max(-6.0, min(depth + 3.0, depth - (y - top) / metre))

    # ----- the finger -----
    def press(self, event):
        self.focus_set()
        if not self.allowed() or not self.hand.begin():
            self.start = None
            self.told("Choose lights that can move first" if not self.hand.targets() else "")
            return
        self.start = event.x, event.y
        if self.way == WAYS[2]:
            self.on_stage(*self.metres(event.x, event.y))
        elif self.way == WAYS[1] or len(self.hand.names) == 1 and not self.fine:
            self.later(lambda p=self.value(event.x, event.y): self.hand.to(*p))

    def drag(self, event):
        if self.start is None:
            return
        if self.way == WAYS[2]:
            self.on_stage(*self.metres(event.x, event.y))
        elif (self.way == WAYS[1] or len(self.hand.names) == 1) and not self.fine:
            self.later(lambda p=self.value(event.x, event.y): self.hand.to(*p))
        else:
            (w, h), (side, over), share = self.area(), self.turned(), .15 if self.fine else 1.0
            pan, tilt = (event.x - self.start[0]) / w * 65535 * share, (self.start[1] - event.y) / h * 65535 * share
            self.later(lambda p=-pan if side else pan, t=-tilt if over else tilt: self.hand.by(p, t))

    def on_stage(self, x, y):
        self.point = x, y

        def go():
            left = self.hand.at((x, y, FACE if self.face else 0.0))
            turned = len(self.hand.names) - len(left)
            self.told(f"{turned} light{'s' if turned != 1 else ''} there" + (f". Not {short(left)}: it {next(iter(left.values()))}" if len(left) == 1 else
                                                                            f". {len(left)} not: {short(left)} {next(iter(left.values()))}" if left else ""))
        self.later(go)

    def flush(self):
        super().flush()
        if self.winfo_exists():
            self.refresh()

    def release(self, event=None):
        super().release(event)
        self.start = None

    def nudge(self, step, small=False):
        """The arrow keys: half a hundredth of the whole range; with Shift, or Fine, a tenth of that."""
        if self.start is not None or not self.allowed() or not self.hand.begin():
            return
        reach, (side, over) = 33 if small or self.fine else 328, self.turned()
        self.hand.by(step[0] * reach * (-1 if side else 1), step[1] * reach * (-1 if over else 1))
        self.hand.finish()
        self.redraw()

    # ----- the picture -----
    def refresh(self):
        """Called some times a second by the page. Draws only when something is different."""
        app, names = self.app, self.hand.targets()
        levels = app.patch.levels
        if self.way == WAYS[2]:
            places = tuple(stage_teach.lands(app, n) for n in names[:DOTS])
            state = (self.way, names[:DOTS], places, self.point, app.stage_dims, tuple(app.stage_targets.items()))
        else:
            places = tuple((read_attribute(levels[n], "Pan"), read_attribute(levels[n], "Tilt")) for n in names[:DOTS])
            state = (self.way, places, self.turned())
        state += self.winfo_width(), self.winfo_height(), ds.SYSTEM.theme.name, ds.SYSTEM.scale
        if state == self.seen:
            return
        self.seen = state
        self.delete("all")
        (self.draw_stage if self.way == WAYS[2] else self.draw_ways)(places)

    def dot(self, x, y, first, r):
        if first:
            self.create_oval(x - 2 * r, y - 2 * r, x + 2 * r, y + 2 * r, outline=ACCENT, width=2)
        self.create_oval(x - r, y - r, x + r, y + r, fill=ACCENT if first else "#d3dfea", outline="")

    def draw_ways(self, places):
        w, h = self.area()
        for part in range(5):
            colour = RING if part == 2 else "#1d2d3f"
            self.create_line(12, 12 + h * part / 4, 12 + w, 12 + h * part / 4, fill=colour)
            self.create_line(12 + w * part / 4, 12, 12 + w * part / 4, 12 + h, fill=colour)
        r = ds.SYSTEM.px(5 if len(places) <= 16 else 3)
        for index in range(len(places) - 1, -1, -1):         # the first light last: on top
            pan, tilt = places[index]
            x, y = self.spot(32768 if pan is None else pan, 32768 if tilt is None else tilt)
            self.dot(x, y, index == 0, r)

    def draw_stage(self, places):
        left, top, metre = self.floor()
        width, depth, _height = self.app.stage_dims
        right, bottom, small = left + width * metre, top + depth * metre, ds.SYSTEM.font("secondary")
        self.create_rectangle(left, top, right, bottom, fill="#0d1823", outline=RING)
        for m in range(1, int(width) + 1):
            self.create_line(left + m * metre, top, left + m * metre, bottom, fill="#1d2d3f")
        for m in range(1, int(depth) + 1):
            self.create_line(left, bottom - m * metre, right, bottom - m * metre, fill="#1d2d3f")
        self.create_text((left + right) / 2, top - 2, text="Back of the stage", anchor="s", fill=SUBTLE, font=small)
        self.create_text((left + right) / 2, bottom + 2, text="Audience", anchor="n", fill=SUBTLE, font=small)
        for name, point in self.app.stage_targets.items():
            self.create_text(left + point[0] * width * metre, bottom - point[1] * depth * metre, text=name, fill=SUBTLE, font=small)
        r = ds.SYSTEM.px(4)
        for index in range(len(places) - 1, -1, -1):
            if places[index] is not None:
                self.dot(left + places[index][0] * metre, bottom - places[index][1] * metre, False, r)
        if self.point is not None:
            x, y, r = left + self.point[0] * metre, bottom - self.point[1] * metre, ds.SYSTEM.px(9)
            self.create_oval(x - r, y - r, x + r, y + r, outline=ACCENT, width=2)
            self.create_line(x - r - 4, y, x + r + 4, y, fill=ACCENT)
            self.create_line(x, y - r - 4, x, y + r + 4, fill=ACCENT)


def short(names):
    from stage3d import short_label
    return short_label(next(iter(names)))


class ColourPad(_Pad):
    def __init__(self, parent, app, height=150):
        super().__init__(parent, app, live_hand.Tint(app), height=height, width=60)
        self.picture, self.made, self.rgb, self.zone, self.at = None, None, None, None, None
        for key, step in (("Left", (-6, 0)), ("Right", (6, 0)), ("Up", (0, -6)), ("Down", (0, 6))):
            self.bind(f"<{key}>", lambda _e, s=step: self.nudge(s) or "break")

    def parts(self):
        """(width, height of the colours, top of the whites, height of the whites)."""
        w, h = max(8, self.winfo_width() - 2), max(24, self.winfo_height() - 2)
        white = max(12, min(ds.SYSTEM.px(26), h // 5))
        return w, h - white - 4, h - white, white

    @staticmethod
    def colour_at(x, y):
        """x, y 0 to 1. The top tenth is white; from three quarters on the colour is full."""
        strong = min(1.0, max(0.0, (y - .1) / .65))
        return tuple(round(v * 255) for v in colorsys.hsv_to_rgb(min(.9999, max(0.0, x)), strong, 1))

    @staticmethod
    def white_at(x):
        x = min(1.0, max(0.0, x))
        one, two, share = (WARM, (255, 255, 255), x * 2) if x < .5 else ((255, 255, 255), COOL, x * 2 - 1)
        return tuple(round(a + (b - a) * share) for a, b in zip(one, two))

    def paint(self):
        """The picture of the colours. Made once for each size, as one block of bytes."""
        w, high, top, white = self.parts()
        if self.made == (w, high, white):
            return
        self.made = w, high, white
        hues = [colorsys.hsv_to_rgb(min(.9999, x / w), 1, 1) for x in range(w)]
        rows = []
        for y in range(high):
            strong = min(1.0, max(0.0, (y / high - .1) / .65))
            rows.append(bytes(round((1 - strong + strong * v) * 255) for hue in hues for v in hue))
        rows += [bytes(w * 3)] * (top - high)
        rows += [bytes(v for x in range(w) for v in self.white_at(x / w))] * white
        self.picture = tk.PhotoImage(master=self, data=b"P6 %d %d 255\n" % (w, len(rows)) + b"".join(rows), format="ppm")

    def where(self, rgb):
        """Where a colour stands on the pad, (x, y) in pixels."""
        w, high, top, white = self.parts()
        hue, strong, _bright = colorsys.rgb_to_hsv(*(v / 255 for v in rgb))
        if strong < .42 and (15 <= hue * 360 <= 55 or 190 <= hue * 360 <= 250) or strong < .06:
            most = max(rgb)
            near = min(range(41), key=lambda i: sum((a - b * 255 / most) ** 2 for a, b in zip(self.white_at(i / 40), rgb)))
            return near / 40 * w, top + white / 2
        return hue * w, (.1 + strong * .65) * high

    def pick(self, x, y):
        w, high, top, white = self.parts()
        if self.zone is None:                                # a drag stays in the part where it began
            self.zone = "white" if y >= top - 2 else "colour"
        x = min(w, max(0, x))
        self.at = (x, top + white / 2) if self.zone == "white" else (x, min(high, max(0, y)))
        self.rgb = self.white_at(x / w) if self.zone == "white" else self.colour_at(x / w, self.at[1] / high)
        self.later(lambda c=self.rgb: self.give(c))
        self.mark()

    def give(self, rgb):
        able = self.hand.to(rgb)
        self.told("" if able else "The chosen lights make only white, from warm to cool")
        return able

    def press(self, event):
        self.focus_set()
        self.zone = None
        if not self.hand.begin():
            self.told("The chosen lights cannot mix colours" if not self.hand.targets() else "")
            return
        self.pick(event.x, event.y)

    def drag(self, event):
        if self.hand.busy:
            self.pick(event.x, event.y)

    def release(self, event=None):
        picked = self.hand.busy and self.hand.changed or self.waiting is not None
        super().release(event)
        self.zone = None
        if picked and self.rgb:
            remember(self.app, self.rgb)

    def nudge(self, step):
        if self.hand.busy or not self.hand.begin():
            return
        x, y = self.at or self.where(self.hand.now()[0] or (255, 255, 255))
        self.pick(x + step[0], y + step[1])
        self.release()

    def set(self, rgb):
        """A named colour, as one step."""
        if self.hand.begin():
            able = self.give(rgb)
            self.hand.finish()
            if able:
                remember(self.app, rgb)
            self.redraw()
            return bool(able)
        self.told("The chosen lights cannot mix colours" if not self.hand.targets() else "")
        return False

    def refresh(self):
        if self.hand.busy:
            return
        rgb, mixed = self.hand.now()
        state = rgb, mixed, self.winfo_width(), self.winfo_height()
        if state == self.seen or self.winfo_width() < 8:
            return
        self.seen, self.rgb = state, rgb
        self.paint()
        if self.find_withtag("field") == () or self.itemcget("field", "image") != str(self.picture):
            self.delete("all")
            self.create_image(1, 1, image=self.picture, anchor="nw", tags="field")
        if self.at is None or rgb is None or self.colour_of(self.at) != rgb:     # another hand changed it: show where that is
            self.at = None if rgb is None or not max(rgb) else self.where(rgb)
        self.mark()

    def colour_of(self, at):
        w, high, top, _white = self.parts()
        return self.white_at(at[0] / w) if at[1] >= top - 2 else self.colour_at(at[0] / w, at[1] / high)

    def mark(self):
        self.delete("mark")
        if self.at is not None:
            (x, y), r = self.at, ds.SYSTEM.px(8)
            self.create_oval(x - r, y - r, x + r, y + r, outline="#000000", width=4, tags="mark")
            self.create_oval(x - r, y - r, x + r, y + r, outline="#ffffff", width=2, tags="mark")


def remember(app, rgb):
    """The last colours a person chose, newest first. For this session only."""
    recent = app.recent_colours = getattr(app, "recent_colours", [])
    if rgb in recent:
        recent.remove(rgb)
    recent.insert(0, rgb)
    del recent[8:]


# ----- the cards round the pads ----------------------------------------------------------------------------------------

class AimCard(ttk.Frame):
    """The pad with its keys. ``roomy``: the large one of the window."""

    def __init__(self, parent, app, height=150, told=None):
        super().__init__(parent)
        import fluid_text
        self.app = app
        keys = fluid_text.flow(ttk.Frame(self))
        keys.pack(fill="x", pady=(0, 4))
        self.pad = AimPad(self, app, height)
        self.way_keys = {way: ttk.Button(keys, text=way, style="Compact.TButton", width=0, command=lambda w=way: self.choose(w)) for way in WAYS}
        for key in self.way_keys.values():
            key.pack(side="left", padx=(0, 6))
        self.pad.pack(fill="both", expand=True)
        self.words = ttk.Label(self, style="Muted.TLabel", justify="left")
        self.words.pack(anchor="w", fill="x", pady=(4, 0))
        self.words.bind("<Configure>", lambda e: self.words.configure(wraplength=max(120, e.width)) if int(str(self.words.cget("wraplength") or 0)) != max(120, e.width) else None)
        more = self.more = fluid_text.flow(ttk.Frame(self))
        more.pack(fill="x", pady=(4, 0))
        self.fine = tk.BooleanVar(self, False)
        ttk.Checkbutton(more, text="Fine", variable=self.fine, command=self.set_fine).pack(side="left", padx=(0, 10))
        self.middle = ttk.Button(more, text="Center", style="Compact.TButton", width=0, command=self.center)
        self.middle.pack(side="left", padx=(0, 6))
        from workspace_layout import menu_button
        self.menu = menu_button(more, "More", self.items, style="Compact.TButton")
        self.menu.configure(width=0)
        self.menu.pack(side="left")
        self.pad.told = self.say
        self.choose(getattr(app, "aim_way", WAYS[0]), quiet=True)

    def say(self, words):
        self.words.configure(text=words or HINTS[self.pad.way])

    def set_fine(self):
        self.pad.fine = self.fine.get()

    def choose(self, way, quiet=False):
        if way == WAYS[2] and not self.ready():
            if quiet:
                way = WAYS[0]
            else:
                self.say("First show Pulse the corners of the stage: More, Show the corners of the stage")
                return
        self.app.aim_way = self.pad.way = way
        for name, key in self.way_keys.items():
            key.configure(style="Active.Compact.TButton" if name == way else "Compact.TButton")
        self.say("")
        self.pad.redraw()

    def ready(self):
        """Is there a chosen head that knows the stage?"""
        for name in self.pad.hand.targets():
            try:
                stage_teach.known(self.app, name)
                return True
            except ValueError:
                pass
        return False

    def center(self):
        if self.pad.hand.begin():
            self.pad.hand.to(32768, 32768)
            self.pad.hand.finish()
            self.pad.redraw()

    def items(self):
        side, over = self.pad.turned()
        stored = sorted(self.app.palettes.get("Position") or {})
        aims = [(f"Aim  /  {name}", lambda n=name: self.recall(n)) for name in stored[:20]]
        return [*aims, *([None] if aims else []), ("Save this aim…", self.save), ("Larger window…", lambda: open_window(self.app)), ("Show the corners of the stage…", lambda: open_window(self.app, teach=True)),
                ("Light faces, not the floor" + ("  ✓" if self.pad.face else ""), self.turn_face), None,
                ("Swap left and right" + ("  ✓" if side else ""), lambda: self.swap("turn_pan", not side)),
                ("Swap up and down" + ("  ✓" if over else ""), lambda: self.swap("turn_tilt", not over))]

    def turn_face(self):
        self.pad.face = not self.pad.face
        self.say(f"On the stage the light now goes to {FACE:g} m above the floor" if self.pad.face else "On the stage the light now goes to the floor")

    def swap(self, which, on):
        self.app.joystick.change(**{which: on})              # the same setting as for a joystick: both mean the same directions
        self.pad.redraw()

    def recall(self, name):
        done = self.app.program_palette("Position", name, only=self.pad.hand.targets())
        self.say(f"{name} on {len(done)} light{'s' if len(done) != 1 else ''}" if done else f"{name} holds nothing for the chosen lights")
        self.pad.redraw()

    def save(self):
        from tkinter import simpledialog
        names = self.pad.hand.targets()
        if not names:
            return self.say("Choose lights that can move first")
        title = simpledialog.askstring("Save this aim", "A name, such as Pulpit or Choir:", parent=self.winfo_toplevel())
        if title:
            self.say(save_aim(self.app, title, names))

    def refresh(self):
        self.pad.refresh()


def save_aim(app, title, names):
    """The directions of these lights as a position palette. Returns what happened, in words. A palette with that name gets them too."""
    from programmer import capture_palette
    title = " ".join(title.split())[:40]
    if not title or not title.isprintable():
        return "Give it a name of 1 to 40 characters"
    bank = app.palettes.setdefault("Position", {})
    title = next((n for n in bank if n.casefold() == title.casefold()), title)

    def change():
        bank[title] = {**bank.get(title, {}), **capture_palette("Position", app.patch, names)}
    if not app.command_allowed("record"):
        return ""
    change()
    return f"Saved as {title}: under More, and in the palettes of the show"


class ColourCard(ttk.Frame):
    def __init__(self, parent, app, height=150, columns=6):
        super().__init__(parent)
        from widget_updates import LightSwatch
        self.app, self.columns = app, columns
        self.pad = ColourPad(self, app, height)
        self.pad.pack(fill="both", expand=True)
        self.words = ttk.Label(self, style="Muted.TLabel", justify="left")
        self.words.pack(anchor="w", fill="x", pady=(4, 4))
        self.grid_of = ttk.Frame(self)
        self.grid_of.pack(fill="x")
        self.swatches = {}
        for index, (name, colour) in enumerate(COLOURS):
            swatch = self.swatches[name] = LightSwatch(self.grid_of, colour, lambda c=colour: self.take(rgb_of(c)), width=2, height=1, highlightthickness=2, highlightbackground=WELL, highlightcolor=ACCENT)
            swatch.grid(row=index // columns, column=index % columns, sticky="ew", padx=2, pady=2)
            swatch.bind("<Enter>", lambda _e, n=name: self.words.configure(text=n), add="+")
            swatch.bind("<Leave>", lambda _e: self.tell(), add="+")
        for column in range(columns):
            self.grid_of.columnconfigure(column, weight=1, uniform="colour")
        self.recent = ttk.Frame(self)
        self.recent.pack(fill="x", pady=(4, 0))
        self.shown, self.said, self.pad.told = None, ("", ()), self.say

    def say(self, words):
        self.said = words, self.app.programmer_targets()     # until other lights are chosen
        self.tell()

    def take(self, rgb):
        self.pad.set(rgb)
        self.refresh()

    def tell(self):
        rgb, mixed = (self.pad.rgb, False) if self.pad.hand.busy else self.pad.hand.now()
        names = self.app.programmer_targets()
        able = len(self.pad.hand.names) if self.pad.hand.busy else len(self.pad.hand.targets())
        words = self.said[0] if self.said[0] and self.said[1] == names else ("None of the chosen lights can mix colours" if names and not able else
                              called(rgb).capitalize() + (", others differ" if mixed else "") + (f"  ·  {len(names) - able} of {len(names)} cannot mix colours" if able < len(names) else ""))
        if words != self.words.cget("text"):
            self.words.configure(text=words)

    def refresh(self):
        self.pad.refresh()
        self.tell()
        recent = tuple(getattr(self.app, "recent_colours", ()))
        if recent != self.shown:
            from widget_updates import LightSwatch
            self.shown = recent
            for child in self.recent.winfo_children():
                child.destroy()
            if recent:
                ttk.Label(self.recent, text="Last", style="Muted.TLabel").grid(row=0, column=0, padx=(0, 6))
            for index, rgb in enumerate(recent, 1):
                LightSwatch(self.recent, "#%02x%02x%02x" % rgb, lambda c=rgb: self.take(c), width=2, height=1, highlightthickness=2, highlightbackground=WELL, highlightcolor=ACCENT).grid(row=0, column=index, padx=2, sticky="ew")
                self.recent.columnconfigure(index, weight=1, uniform="last")


# ----- the window --------------------------------------------------------------------------------------------------------

class Window:
    """Both pads, large, for a finger on a touch screen; and the lesson with the corners of the stage."""

    def __init__(self, app):
        self.app, self.job = app, None
        px = ds.SYSTEM.px
        window = self.window = tk.Toplevel(app.r)
        window.title("Aim and colour")
        window.transient(app.r)
        window.bind("<Escape>", lambda _e: (app.set_black(True), window.destroy()))      # Esc is blackout everywhere
        window.bind("<Destroy>", self.closed, add="+")
        wide, high = min(px(1040), window.winfo_screenwidth() - 40), min(px(640), window.winfo_screenheight() - 100)
        window.geometry(f"{wide}x{high}")
        window.minsize(min(wide, 640), min(high, 420))
        frame = ttk.Frame(window, padding=px(14))
        frame.pack(fill="both", expand=True)
        head = ttk.Frame(frame)
        head.pack(fill="x", pady=(0, px(8)))
        self.who = ttk.Label(head, style="Muted.TLabel")
        self.who.pack(side="left")
        ttk.Button(head, text="Close", style="Compact.TButton", width=0, command=window.destroy).pack(side="right")
        self.lesson_key = ttk.Button(head, text="Show the corners…", style="Compact.TButton", width=0, command=self.lesson)
        self.lesson_key.pack(side="right", padx=(0, 6))
        import ui_kit
        body = self.body = ttk.Frame(frame)
        body.pack(fill="both", expand=True)
        body.columnconfigure((0, 1), weight=1, uniform="half")
        body.rowconfigure(0, weight=1)
        left, right = ui_kit.Panel(body, text="Aim", padding=(10, 8)), ui_kit.Panel(body, text="Colour", padding=(10, 8))
        left.grid(row=0, column=0, sticky="nsew", padx=(0, px(6)))
        right.grid(row=0, column=1, sticky="nsew", padx=(px(6), 0))
        self.aim = AimCard(left, app, px(120))
        self.aim.pack(fill="both", expand=True)
        self.lessons = ttk.Frame(left)
        self.colour = ColourCard(right, app, px(120))
        self.colour.pack(fill="both", expand=True)
        row = ttk.Frame(right)
        row.pack(fill="x", pady=(px(8), 0))
        ttk.Label(row, text="Brightness", style="Muted.TLabel").pack(side="left", padx=(0, 8))
        self.level, self.level_hand = tk.DoubleVar(window, 0), live_hand.Level(app)
        self.slider = ttk.Scale(row, from_=0, to=255, variable=self.level, command=self.brightness)
        self.slider.pack(side="left", fill="x", expand=True)
        self.slider.bind("<ButtonRelease-1>", lambda _e: self.level_hand.finish(), add="+")
        self.level_words = ttk.Label(row, style="Muted.TLabel", width=5, anchor="e")
        self.level_words.pack(side="right", padx=(8, 0))
        self.beat()

    def closed(self, event):
        if event.widget is self.window:
            if self.job is not None:
                self.app.r.after_cancel(self.job)
            self.job = self.app.aim_window = None
            self.level_hand.finish()

    def brightness(self, value):
        if self.level_hand.busy or self.level_hand.begin():
            self.level_hand.to(float(value))
        self.level_words.configure(text=f"{float(value) / 255:.0%}")

    def beat(self):
        app = self.app
        names, chosen = app.programmer_targets(), app.programmer_selected.get()
        from stage3d import short_label
        listed = ", ".join(map(short_label, names[:5])) + (f" and {len(names) - 5} more" if len(names) > 5 else "")
        words = (f"{len(names)} chosen: {listed}" if chosen else f"No light is chosen: a change goes to all {len(names)}") if names else "This show has no lights yet"
        if words != self.who.cget("text"):
            self.who.configure(text=words)
        self.aim.refresh()
        self.colour.refresh()
        if not self.level_hand.busy:
            value, mixed = self.level_hand.now()
            if value is not None and round(self.level.get()) != value:
                self.level.set(value)
            words = "" if value is None else f"{value / 255:.0%}" + ("*" if mixed else "")
            if words != self.level_words.cget("text"):
                self.level_words.configure(text=words)
        if self.lessons.winfo_manager():
            self.paint_lesson()
        self.job = app.r.after(150, self.beat)

    # ----- the corners -----
    def lesson(self):
        if self.lessons.winfo_manager():
            self.lessons.pack_forget()
            self.lesson_key.configure(text="Show the corners…")
            return
        self.lesson_key.configure(text="Hide the corners")
        for child in self.lessons.winfo_children():
            child.destroy()
        wrap = max(260, self.window.winfo_width() // 2 - ds.SYSTEM.px(70))
        ttk.Label(self.lessons, justify="left", wraplength=wrap, style="Muted.TLabel",
                  text="Do this once, with the lights on. Choose hanging heads, aim each of them at the front left corner of the stage floor, then press “Front left”. Do the same for the other corners, "
                       "as seen from the audience. After three corners a head knows the stage; the fourth makes it better.").pack(anchor="w", pady=(8, 6))
        grid = ttk.Frame(self.lessons)
        grid.pack(fill="x")
        self.corner_keys = {}
        for corner, (row, column) in (("back left", (0, 0)), ("back right", (0, 1)), ("front left", (1, 0)), ("front right", (1, 1))):
            key = ttk.Button(grid, text=corner.capitalize(), style="Compact.TButton", width=0, command=lambda c=corner: self.teach(c))
            key.grid(row=row, column=column, sticky="ew", padx=2, pady=2)
            self.corner_keys[corner] = key
        grid.columnconfigure((0, 1), weight=1, uniform="corner")
        self.lesson_words = ttk.Label(self.lessons, justify="left", wraplength=wrap)
        self.lesson_words.pack(anchor="w", pady=(6, 0))
        row = ttk.Frame(self.lessons)
        row.pack(anchor="w", pady=(4, 0))
        ttk.Button(row, text="Forget these", style="Compact.TButton", width=0, command=self.forget).pack(side="left")
        width, depth, _height = self.app.stage_dims
        ttk.Label(row, text=f"Stage {width:g} x {depth:g} m", style="Muted.TLabel").pack(side="left", padx=(10, 0))
        self.lessons.pack(fill="x", side="bottom")
        self.paint_lesson()

    def heads(self):
        return self.aim.pad.hand.targets() if self.app.programmer_selected.get() else ()

    def teach(self, corner):
        names = self.heads()
        if names and self.app.command_allowed("record"):
            stage_teach.teach(self.app, names, corner)
        self.paint_lesson()

    def forget(self):
        if self.heads() and self.app.command_allowed("record"):
            stage_teach.forget(self.app, self.heads())
        if self.aim.pad.way == WAYS[2] and not self.aim.ready():
            self.aim.choose(WAYS[0])
        self.paint_lesson()

    def paint_lesson(self):
        names, store = self.heads(), stage_teach.taught(self.app)
        for corner, key in self.corner_keys.items():
            count = sum(corner in store.get(n, {}) for n in names)
            words = corner.capitalize() + (f"  ✓ {count} of {len(names)}" if count and count < len(names) else "  ✓" if count else "")
            if words != key.cget("text"):
                key.configure(text=words)
            key.state(["!disabled"] if names else ["disabled"])
        ready, off, wrong = 0, 0.0, []
        for name in names:
            if name in store:
                try:
                    found = stage_teach.known(self.app, name)
                    ready, off = ready + 1, max(off, found["error"] or 0)
                except ValueError as error:
                    if len(store[name]) >= stage_teach.LEAST:
                        wrong.append(f"{short([name])} {error}")
        words = ("Choose one or more moving heads first." if not names else wrong[0] + "." if wrong else
                 f"{ready} of {len(names)} know the stage" + (f", at most {off:.1f} m off at the corners" if ready else "") + ("" if not ready else ". Now use “On stage”." if off <= stage_teach.GOOD else
                                                                                                                          ". That is rough: aim at the corners once more."))
        if words != self.lesson_words.cget("text"):
            self.lesson_words.configure(text=words)


def open_window(app, teach=False):
    window = getattr(app, "aim_window", None)
    if window is None:
        window = app.aim_window = Window(app)
    window.window.lift()
    if teach and not window.lessons.winfo_manager():
        window.lesson()
    return window
