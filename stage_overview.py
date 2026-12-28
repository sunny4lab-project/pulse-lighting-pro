"""The whole rig from above, every light at once: for shows with more lights than the stage picture draws.

The stage page draws a few dozen lights well, one page after another. Here each light is a dot in its colour and brightness, thousands
in one picture. While output is on the dots show what was sent. Click a dot to select the light. Nothing is sent from here."""
import math
import time
import tkinter as tk
from tkinter import ttk

from color_mix import WHITE, tint

BACK = (10, 17, 26)
DARK = (44, 58, 74)
PAUSE_MS, SHARE = 120, 4                                    # between pictures: at least this, and four times what one took


def colour_of(values):
    """The light of these values, 0-255: white and named emitters light all three, amber and UV as they look. Lamps without colours: warm white."""
    get = values.get
    named = [(v, tint(k) or WHITE) for k, v in values.items() if k[:8] == "Emitter " or k == "Lime"]
    if not named and not any(k in values for k in ("Red", "Green", "Blue", "White", "Amber", "UV")):
        return 255, 242, 224
    white, amber, violet = get("White", 0), get("Amber", 0), get("UV", 0)
    extra = [sum(v * colour[i] for v, colour in named) for i in range(3)]
    return (min(255, round(get("Red", 0) + white + amber + violet // 3 + extra[0])), min(255, round(get("Green", 0) + white + round(amber * .6) + extra[1])),
            min(255, round(get("Blue", 0) + white + violet + extra[2])))


def dots(app):
    """([name], [(x, depth)], [(red, green, blue)]) of every light, as the show or the output has it now."""
    from playback_mix import mix_levels
    from stage_renderer import physical_stage_values
    patch = app.patch
    fixtures = list(patch.fixtures.values())
    names, places = [f.name for f in fixtures], []
    # Lights that nobody has placed yet stand in rows over the whole picture, in the order of the patch.
    columns = max(1, math.ceil((len(fixtures) * 1.7) ** .5))
    rows = max(1, math.ceil(len(fixtures) / columns))
    for i, f in enumerate(fixtures):
        places.append(app.positions.get(f.name) or ((i % columns + .5) / columns, (i // columns + .5) / rows))
    sent = physical_stage_values(app, fixtures)
    if sent is None:
        from lighting_state import resolve_app
        master = app.master.get()
        mixed = mix_levels(patch, app.cues, app.faders, app.flashes, app.group_masters, master)
        resolved = resolve_app(app, mixed, time.monotonic() - app.effect_start)
        found = [(resolved[n][0], 0 if patch.blackout else resolved[n][1]) for n in names]
    else:
        found = [(sent.get(n, {}), sent.get(n, {}).get("Dimmer", 0)) for n in names]
    return names, places, [tuple(c * level // 255 for c in colour_of(values)) if level else (0, 0, 0) for values, level in found]


def picture(places, colours, width, height, size, chosen=()):
    """A PPM picture: a dim square for every light, its light on top. The brightest wins where lights lie on each other."""
    import numpy as np
    image = np.empty((height, width, 3), np.uint8)
    image[:] = BACK
    if places:
        at = np.asarray(places, float).reshape(-1, 2)
        x = np.clip((at[:, 0] * (width - 40) + 20).astype(int), size, width - size - 1)
        y = np.clip((at[:, 1] * (height - 40) + 20).astype(int), size, height - size - 1)
        light = np.maximum(np.asarray(colours, np.uint8).reshape(-1, 3), np.array(DARK, np.uint8))
        if len(chosen):
            for dy in range(-size, size + 1):
                for dx in range(-size, size + 1):
                    if max(abs(dx), abs(dy)) == size:
                        image[y[chosen] + dy, x[chosen] + dx] = 255
        inner = max(0, size - 1)
        for dy in range(-inner, inner + 1):
            for dx in range(-inner, inner + 1):
                np.maximum.at(image, (y + dy, x + dx), light)
    return b"P6 %d %d 255\n" % (width, height) + image.tobytes()


class Overview:
    def __init__(self, app):
        self.app, self.names, self.places, self.took, self.job = app, [], [], 0.0, None
        window = self.window = tk.Toplevel(app.r)
        window.title("Whole rig from above")
        window.geometry("1000x620")
        window.minsize(420, 300)
        self.words = ttk.Label(window, padding=(10, 6))
        self.words.pack(fill="x")
        self.canvas = tk.Canvas(window, background="#0a111a", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.item = self.canvas.create_image(0, 0, anchor="nw")
        self.canvas.bind("<Button-1>", self.pick)
        window.bind("<Destroy>", self.closed, add="+")
        self.job = window.after(30, self.draw)

    def closed(self, event):
        if event.widget is self.window:
            self.job = None

    def draw(self):
        if self.job is None or not self.window.winfo_exists():
            return
        if self.window.winfo_viewable():
            began = time.perf_counter()
            width, height = max(80, self.canvas.winfo_width()), max(80, self.canvas.winfo_height())
            try:
                self.names, self.places, colours = dots(self.app)
                self.size = max(1, min(9, int(.32 * (width * height / max(1, len(self.names))) ** .5)))
                selected = set(self.app.programmer_targets()) if self.app.programmer_selected.get() else set()
                chosen = [i for i, n in enumerate(self.names) if n in selected]
                self.image = tk.PhotoImage(master=self.window, data=picture(self.places, colours, width, height, self.size, chosen), format="PPM")
                self.canvas.itemconfigure(self.item, image=self.image)
                lit = sum(any(c) for c in colours)
                self.words.configure(text=f"{len(self.names):,} lights · {lit:,} lit · {len(selected):,} selected · stage front at the bottom · click a light to select it")
            except ImportError:
                self.words.configure(text="This picture needs numpy, which is not installed here.")
                return
            self.took = (time.perf_counter() - began) * 1000
        self.job = self.window.after(max(PAUSE_MS, round(self.took * SHARE)), self.draw)

    def pick(self, event):
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        near = [((x * (width - 40) + 20 - event.x) ** 2 + (y * (height - 40) + 20 - event.y) ** 2, n) for n, (x, y) in zip(self.names, self.places)]
        if near and min(near)[0] < 20 ** 2 and min(near)[1] in self.app.patch.fixtures:
            self.app.set_selection([min(near)[1]])


def open_overview(app):
    held = getattr(app, "stage_overview", None)
    if held is None or not held.window.winfo_exists():
        held = app.stage_overview = Overview(app)
    held.window.lift()
    return held
