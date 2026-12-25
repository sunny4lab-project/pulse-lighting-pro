"""Colours of the single segments of LED bars (Phase 6G): one swatch for each segment, gradients, mirrored. Set through the Programmer.

Bars with one shared colour control have no segments: they stay ordinary colour lights and are not listed here."""
import tkinter as tk
from tkinter import colorchooser, ttk

import fixture_pixels

PRESETS = {"Blue to pink": ((0, 60, 255), (255, 0, 140)), "Sunrise": ((255, 40, 0), (255, 170, 20)), "Sea": ((0, 40, 255), (0, 255, 190)),
           "Rainbow": ((255, 0, 0), (255, 160, 0), (60, 255, 0), (0, 200, 255), (60, 0, 255), (255, 0, 160))}


def bars(app):
    """Bars with segments among the chosen lights, else all of them."""
    fixtures = app.patch.fixtures
    everyone = [n for n, f in fixtures.items() if fixture_pixels.segments(f.channels)]
    chosen = set(app.programmer_targets())
    return [n for n in everyone if n in chosen] or everyone


def values_for(channels, colours):
    """{channel: value} that puts one (r, g, b) on each segment, in order. The whole-bar colours go out, so they do not shine through."""
    found = fixture_pixels.layout(channels)
    values = {c: 0 for c in fixture_pixels.COLOURS if c in channels}
    for (_number, parts), colour in zip(found["pixels"] if found else (), colours):
        white = min(colour) if "White" in parts else 0
        for part, name in parts.items():
            if part == "Dimmer":
                values[name] = 255
            elif part in ("Red", "Green", "Blue"):
                values[name] = colour[("Red", "Green", "Blue").index(part)] - white
            else:
                values[name] = white if part == "White" else 0
        if not {"Red", "Green", "Blue"} & set(parts) and "White" in parts:
            values[parts["White"]] = max(colour)                   # a white-only bar: its brightness
    return values


def gradient(count, colours, mirrored=False):
    """``count`` colours evenly from the first to the last; mirrored: from the middle outwards."""
    steps = [abs(2 * i / max(1, count - 1) - 1) for i in range(count)] if mirrored else [i / max(1, count - 1) for i in range(count)]
    result = []
    for at in steps:
        at *= len(colours) - 1
        low = min(int(at), max(0, len(colours) - 2))
        a, b = colours[low], colours[min(low + 1, len(colours) - 1)]
        result.append(tuple(round(x + (y - x) * (at - low)) for x, y in zip(a, b)))
    return result


def set_segments(app, names, colours, mirrored=False, together=False):
    """A still picture on the bars. ``together``: one picture runs through all bars, else the same on each. Returns the bars set."""
    fixtures = app.patch.fixtures
    counts = [len(fixture_pixels.segments(fixtures[n].channels)) for n in names]
    whole = gradient(sum(counts), colours, mirrored) if together else None
    at, made = 0, {}
    for name, count in zip(names, counts):
        picture = whole[at:at + count] if together else gradient(count, colours, mirrored)
        at += count
        made.setdefault(tuple(sorted(values_for(fixtures[name].channels, picture).items())), []).append(name)
    for values, same in made.items():
        app.program_attributes(dict(values), names=same)
    return names


class SegmentWindow:
    def __init__(self, app):
        self.app, self.first, self.last = app, (0, 60, 255), (255, 0, 140)
        window = self.window = tk.Toplevel(app.r)
        window.title("LED bar segments (experimental)")
        window.geometry("760x460")
        window.minsize(560, 380)
        body = ttk.Frame(window, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="LED bar segments", style="PageTitle.TLabel").pack(anchor="w")
        self.words = ttk.Label(body, style="Muted.TLabel", wraplength=700, justify="left")
        self.words.pack(anchor="w", pady=(0, 8))
        self.canvas = tk.Canvas(body, height=150, background="#0b1118", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.click)
        self.canvas.bind("<Configure>", lambda _e: self.draw())
        self.mirrored, self.together = tk.BooleanVar(window), tk.BooleanVar(window, True)
        import fluid_text
        row = fluid_text.flow(ttk.Frame(body))
        row.pack(fill="x", pady=(10, 0))
        for words, end in (("First colour…", "first"), ("Last colour…", "last")):
            ttk.Button(row, text=words, style="Compact.TButton", command=lambda e=end: self.choose(e)).pack(side="left", padx=(0, 8), pady=3)
        ttk.Button(row, text="Set gradient", style="Primary.Compact.TButton", command=lambda: self.put((self.first, self.last))).pack(side="left", padx=(0, 8), pady=3)
        for name, colours in PRESETS.items():
            ttk.Button(row, text=name, style="Compact.TButton", command=lambda c=colours: self.put(c)).pack(side="left", padx=(0, 8), pady=3)
        row = ttk.Frame(body)
        row.pack(fill="x", pady=(6, 0))
        ttk.Checkbutton(row, text="From the middle outwards", variable=self.mirrored).pack(side="left", padx=(0, 14))
        ttk.Checkbutton(row, text="One picture through all bars", variable=self.together).pack(side="left", padx=(0, 14))
        ttk.Button(row, text="Segments off", style="Compact.TButton", command=self.off).pack(side="right")
        self.timer = None
        self.tick()

    def tick(self):
        if not self.window.winfo_exists():
            return
        self.draw()
        self.timer = self.window.after(400, self.tick)

    def draw(self):
        names, canvas = bars(self.app), self.canvas
        self.words.configure(text="Click a segment to choose its colour. The bars you selected are used; without a selection, all of them. "
                             "For moving colours use Effects with “Through the segments”." if names else
                             "No bar with segments in this show. A bar that shows one colour at a time is set like any other light.")
        shown = names[:12]
        picture = [(n, [c for c, _l in fixture_pixels.segment_colours(self.app.patch.levels[n], 255, self.app.patch.fixtures[n].channels)]) for n in shown]
        state = (canvas.winfo_width(), canvas.winfo_height(), picture)
        if state == getattr(self, "state", None):
            return
        self.state, self.boxes = state, []
        canvas.delete("all")
        height = max(18, min(44, (state[1] - 8) / max(1, len(shown))))
        for line, (name, colours) in enumerate(picture):
            top = 6 + line * height
            canvas.create_text(8, top + height / 2, text=name[:18], anchor="w", fill="#d5e0ec")
            wide = (state[0] - 150) / max(1, len(colours))
            for index, colour in enumerate(colours):
                left = 140 + index * wide
                canvas.create_rectangle(left, top + 3, left + wide - 2, top + height - 5, fill="#%02x%02x%02x" % tuple(colour), outline="#3a4656")
                self.boxes.append((left, top, left + wide, top + height, name, index))

    def click(self, event):
        for left, top, right, bottom, name, index in getattr(self, "boxes", ()):
            if left <= event.x < right and top <= event.y < bottom:
                picked = colorchooser.askcolor(parent=self.window, title=f"{name}, segment {index + 1}")[0]
                if picked:
                    self.one(name, index, tuple(int(c) for c in picked))
                return

    def one(self, name, index, colour):
        fixture = self.app.patch.fixtures[name]
        now = [c for c, _l in fixture_pixels.segment_colours(self.app.patch.levels[name], 255, fixture.channels)]
        now[index] = colour
        self.app.program_attributes(values_for(fixture.channels, now), names=[name])
        self.draw()

    def choose(self, end):
        picked = colorchooser.askcolor(color="#%02x%02x%02x" % getattr(self, end), parent=self.window)[0]
        if picked:
            setattr(self, end, tuple(int(c) for c in picked))

    def put(self, colours):
        set_segments(self.app, bars(self.app), colours, self.mirrored.get(), self.together.get())
        self.draw()

    def off(self):
        self.put(((0, 0, 0), (0, 0, 0)))


def open_segments(app):
    held = getattr(app, "segment_window", None)
    if held is None or not held.window.winfo_exists():
        held = app.segment_window = SegmentWindow(app)
    held.window.lift()
    return held
