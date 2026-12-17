"""Effects workspace (Figma frame 53:1120), driven by the console's real effect state.

The library lists the movement patterns from show_engine and the preview effects the
visualizer already renders. The graph is computed with the same functions the
visualizer uses (movement_positions and app.preview_effect), so what is plotted is
what the stage preview does. Effects are part of the authoritative resolved state
(lighting_state): the Visualizer draws it and armed output sends it, within each
fixture's reviewed range.
"""
import math
import time
import tkinter as tk
from tkinter import ttk

from enterprise_theme import workspace_header
from show_engine import MOVEMENT_PATTERNS, movement_positions

PREVIEW_EFFECTS = (("Pulse", "Intensity"), ("Intensity Chase", "Intensity"), ("Color Fade", "Color"),
                   ("Rainbow", "Color"), ("Color Chase", "Color"), ("Random", "Color"))
LIBRARY = tuple((name, "Movement") for name in MOVEMENT_PATTERNS if name != "Static") + PREVIEW_EFFECTS
KIND_COLORS = {"Movement": "#5ee0e6", "Intensity": "#5de1a0", "Color": "#7f8cff"}
PAN, TILT, GRID, CANVAS = "#5ee0e6", "#b48cff", "#1d3042", "#0a1520"
WINDOW = 4.0


def active_effect(app):
    if app.preview_effect_name:
        return app.preview_effect_name
    pattern = app.pattern.get()
    return None if pattern == "Static" else pattern


class EffectsWorkspace:
    def __init__(self, page, app, tools):
        self.app = app
        self.signature = None
        style = ttk.Style(page)
        style.configure("FX.TLabel", background="#202d3d", foreground="#8ba5bc", font=("Segoe UI", 9))
        style.configure("FXCrumb.TLabel", background="#202d3d", foreground="#5ee0e6", font=("Segoe UI", 8, "bold"))
        style.configure("FXValue.TLabel", background="#202d3d", foreground="#e6edf8", font=("Segoe UI", 15, "bold"))
        actions = workspace_header(page, "Programming / Effects engine", "Effects",
                                   "Build movement, colour and intensity effects for the stage preview.")
        for label, action in reversed(tools):
            ttk.Button(actions, text=label, style="Compact.TButton",
                       command=lambda run=action: run(app)).pack(side="right", padx=(4, 0))

        body = ttk.Frame(page)
        body.pack(fill="both", expand=True, padx=8)
        library = ttk.LabelFrame(body, text=f"Effect library · {len(LIBRARY)} effects", padding=6)
        library.pack(side="left", fill="y")
        self.library_buttons = {}
        for name, kind in LIBRARY:
            button = ttk.Button(library, text=f"●  {name}  ·  {kind}", style="Library.Compact.TButton", width=28,
                                command=lambda n=name, k=kind: self.choose(n, k))
            button.pack(fill="x", pady=1)
            self.library_buttons[name] = button
        ttk.Button(library, text="Stop effects", style="Compact.TButton",
                   command=self.stop).pack(fill="x", pady=(8, 0))

        params = ttk.LabelFrame(body, text="Parameters", padding=8)
        params.pack(side="right", fill="y")
        ttk.Frame(params, width=280, height=1).pack()
        ttk.Label(params, text="Movement pattern", style="Muted.TLabel").pack(anchor="w")
        ttk.Combobox(params, textvariable=app.pattern, values=MOVEMENT_PATTERNS,
                     state="readonly").pack(fill="x", pady=(0, 6))
        for label, var, maximum, step in (("Rate (Hz)", app.effect_rate, 4, .1), ("Depth (DMX steps)",
                                                                                 app.effect_depth, 127, 1)):
            ttk.Label(params, text=label, style="Muted.TLabel").pack(anchor="w")
            tk.Scale(params, variable=var, from_=0, to=maximum, resolution=step,
                     orient="horizontal").pack(fill="x")
        for label, var in (("Fixture spread (°)", app.effect_spread), ("Phase offset (°)", app.effect_phase)):
            row = ttk.Frame(params)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=label, style="Muted.TLabel").pack(side="left")
            ttk.Spinbox(row, from_=0, to=360, increment=15, textvariable=var, width=6).pack(side="right")
        ttk.Checkbutton(params, text="Animate slow strobe in preview",
                        variable=app.animate_strobe).pack(anchor="w", pady=(6, 0))
        ttk.Label(params, text="Effects drive the Visualizer and, when output is armed,\nthe DMX output within each fixture's reviewed range.",
                  style="Muted.TLabel", justify="left").pack(anchor="w", pady=(10, 0))

        centre = ttk.LabelFrame(body, text="Effect preview", padding=8)
        centre.pack(side="left", fill="both", expand=True, padx=8)
        self.title = ttk.Label(centre, style="Metric.TLabel")
        self.title.pack(anchor="w")
        self.graph = tk.Canvas(centre, name="movement_graph", height=300, background=CANVAS, highlightthickness=0)
        self.graph.pack(fill="both", expand=True, pady=(6, 4))
        self.legend = ttk.Label(centre, style="Muted.TLabel")
        self.legend.pack(anchor="w")
        self.target = ttk.Label(centre, style="Muted.TLabel")
        self.target.pack(anchor="w", pady=(4, 0))

        assigned = ttk.LabelFrame(page, text="Running now", padding=6)
        assigned.pack(fill="x", padx=8, pady=8)
        self.cards = {}
        for column, name in enumerate(("Movement", "Intensity / colour", "Strobe preview", "Fixtures moving")):
            card = ttk.Frame(assigned, style="Executor.TFrame", padding=8)
            card.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 6, 0))
            assigned.columnconfigure(column, weight=1, uniform="effect cards")
            ttk.Label(card, text=f"FX {column + 1:02} · {name.upper()}", style="FXCrumb.TLabel").pack(anchor="w")
            value = ttk.Label(card, style="FXValue.TLabel")
            value.pack(anchor="w")
            detail = ttk.Label(card, style="FX.TLabel")
            detail.pack(anchor="w")
            self.cards[name] = (value, detail)
        self.tick()

    # ----- actions ----------------------------------------------------
    def choose(self, name, kind):
        app = self.app
        app.effect_start = time.monotonic()
        if kind == "Movement":
            app.preview_effect_name = None
            app.pattern.set(name)
        else:
            app.pattern.set("Static")
            app.preview_effect_name = None if app.preview_effect_name == name else name
        self.refresh(force=True)

    def stop(self):
        self.app.preview_effect_name = None
        self.app.pattern.set("Static")
        self.refresh(force=True)

    # ----- drawing ----------------------------------------------------
    def tick(self):
        try:
            if self.graph.winfo_viewable():
                self.refresh()
        except tk.TclError:
            return
        self.graph.after(100, self.tick)

    def refresh(self, force=False):
        app = self.app
        try:
            params = (app.pattern.get(), app.preview_effect_name, float(app.effect_rate.get()),
                      int(app.effect_depth.get()), int(app.effect_spread.get()), int(app.effect_phase.get()),
                      bool(app.animate_strobe.get()))
        except (tk.TclError, ValueError):
            return
        size = (self.graph.winfo_width(), self.graph.winfo_height())
        if force or (params, size) != self.signature:
            self.signature = (params, size)
            try:
                self.draw_static(*params)
            except ValueError:
                self.graph.delete("all")
                self.title.configure(text="Effect parameters out of range")
        self.draw_playhead(params[2])

    def draw_static(self, pattern, preview, rate, depth, spread, phase, strobe):
        app = self.app
        active = active_effect(app)
        for name, button in self.library_buttons.items():
            button.configure(style="Library.Active.Compact.TButton" if name == active else "Library.Compact.TButton")
        kind = next((k for n, k in LIBRARY if n == active), None)
        self.title.configure(text=f"{active} · {kind}" if active else "No effect running")
        fixtures = list(app.patch.fixtures.values())
        groups = sorted({f.group for f in fixtures})
        moving = len(fixtures) if pattern != "Static" else 0
        self.target.configure(text=f"Preview target: {len(fixtures)} patched fixtures in "
                                   f"{len(groups)} group{'s' if len(groups) != 1 else ''} · "
                                   f"loop {1 / rate:.1f} s" if rate > 0 else "Rate 0: effect holds still")
        c = self.graph
        c.delete("all")
        w, h = max(240, c.winfo_width()), max(160, c.winfo_height())
        left, right, top, bottom = 52, w - 14, 14, h - 24
        mid = (top + bottom) / 2
        for frac in (0, .25, .5, .75, 1):
            y = top + frac * (bottom - top)
            c.create_line(left, y, right, y, fill=GRID)
        for second in range(int(WINDOW) + 1):
            x = left + second / WINDOW * (right - left)
            c.create_line(x, top, x, bottom, fill=GRID)
            c.create_text(x, bottom + 12, text=f"{second} s", fill="#8ba5bc", font=("Segoe UI", 8))
        self.plot = (left, right, top, bottom)
        samples = 160
        times = [i / (samples - 1) * WINDOW for i in range(samples)]
        if pattern != "Static":
            c.create_text(left - 8, top, text=f"+{depth}", anchor="e", fill="#8ba5bc", font=("Segoe UI", 8))
            c.create_text(left - 8, mid, text="0", anchor="e", fill="#8ba5bc", font=("Segoe UI", 8))
            c.create_text(left - 8, bottom, text=f"−{depth}", anchor="e", fill="#8ba5bc", font=("Segoe UI", 8))
            pan, tilt = [], []
            scale = (bottom - top) / 2 / 127
            for t in times:
                (p, q), = movement_positions(1, t, pattern, rate, depth, spread, phase, total=max(1, len(fixtures)))
                x = left + t / WINDOW * (right - left)
                pan.extend((x, mid - (p - 128) * scale))
                tilt.extend((x, mid - (q - 128) * scale))
            c.create_line(*tilt, fill=TILT, width=2, smooth=True, tags=("tilt",))
            c.create_line(*pan, fill=PAN, width=2, smooth=True, tags=("pan",))
            self.legend.configure(text="● Pan   ● Tilt   offset from centre in DMX steps, first fixture")
        elif preview:
            self.draw_preview_effect(preview, times, left, right, top, bottom)
        else:
            c.create_text((left + right) / 2, mid, text="Choose an effect from the library",
                          fill="#8ba5bc", font=("Segoe UI", 11))
            self.legend.configure(text="")
        self.fill_cards(pattern, preview, strobe, moving)

    def draw_preview_effect(self, name, times, left, right, top, bottom):
        c, app = self.graph, self.app
        base = {"Dimmer": 255, "Red": 255, "Green": 255, "Blue": 255}
        if name == "Pulse":
            c.create_text(left - 8, top, text="100%", anchor="e", fill="#8ba5bc", font=("Segoe UI", 8))
            c.create_text(left - 8, bottom, text="0%", anchor="e", fill="#8ba5bc", font=("Segoe UI", 8))
            points = []
            for t in times:
                _values, level = app.preview_effect(dict(base), 255, 0, t)
                points.extend((left + t / WINDOW * (right - left), bottom - level / 255 * (bottom - top)))
            c.create_line(*points, fill=KIND_COLORS["Intensity"], width=2, smooth=True, tags=("pan",))
            self.legend.configure(text="● Intensity of the first fixture")
            return
        lanes = 4
        lane_h = (bottom - top) / lanes
        step = (right - left) / len(times)
        for lane in range(lanes):
            y0 = top + lane * lane_h + 3
            c.create_text(left - 8, y0 + lane_h / 2 - 3, text=f"Fix {lane + 1}", anchor="e", fill="#8ba5bc",
                          font=("Segoe UI", 8))
            for i, t in enumerate(times):
                values, level = app.preview_effect(dict(base), 255, lane, t)
                rgb = tuple(max(0, min(255, int(values.get(k, 0) * level / 255))) for k in ("Red", "Green", "Blue"))
                x = left + i * step
                c.create_rectangle(x, y0, x + step + 1, y0 + lane_h - 6, fill="#%02x%02x%02x" % rgb, outline="",
                                   tags=("pan",) if lane == 0 and i == 0 else ())
        self.legend.configure(text=("Intensity" if name == "Intensity Chase" else "Colour")
                              + " over time for fixtures 1–4")

    def draw_playhead(self, rate):
        c = self.graph
        c.delete("playhead")
        if not hasattr(self, "plot") or (self.app.pattern.get() == "Static" and not self.app.preview_effect_name):
            return
        left, right, top, bottom = self.plot
        elapsed = (time.monotonic() - self.app.effect_start) % WINDOW
        x = left + elapsed / WINDOW * (right - left)
        c.create_line(x, top, x, bottom, fill="#d8e6f2", dash=(4, 3), tags=("playhead",))

    def fill_cards(self, pattern, preview, strobe, moving):
        rate = self.app.effect_rate.get()
        cards = {"Movement": (pattern if pattern != "Static" else "Off",
                              f"{rate:g} Hz · depth {self.app.effect_depth.get()}" if pattern != "Static" else "Idle"),
                 "Intensity / colour": (preview or "Off", "Preview" if preview else "Idle"),
                 "Strobe preview": ("On" if strobe else "Off", "Slow strobe animation" if strobe else "Idle"),
                 "Fixtures moving": (str(moving), "Visualizer and armed output")}
        for name, (value, detail) in cards.items():
            value_label, detail_label = self.cards[name]
            value_label.configure(text=value)
            detail_label.configure(text=detail, foreground="#5ee0e6" if value not in ("Off", "0") else "#8ba5bc")
