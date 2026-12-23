"""Effects workspace (Figma frame 53:1120): a layered effects engine.

Library (built-in shapes and operator presets) · editor graph · parameters, and the Effect
assignments strip: one card per layer with its fixtures, speed and status, and Start/Stop,
Pause, Bypass and Remove. Layers live in app.effects (effect_layers.EffectEngine) and are
resolved by lighting_state for the Visualizer and DMX output alike; the graph is computed with
the same functions. Editing a selected layer is live (no restart): speed keeps its phase,
depth/spread/phase/offset glide, start/stop/bypass fade. Every change is one undo step.
"""
import math
import time
import tkinter as tk
from tkinter import colorchooser, messagebox, simpledialog, ttk

import effect_layers as fx
from enterprise_theme import workspace_header
from fixture_console import card, fixture_ids
from patch_math import fixture_type
from selection import patch_order
from widget_updates import set_options

KIND_COLORS = {"movement": "#5ee0e6", "intensity": "#5de1a0", "colour": "#7f8cff"}
PAN, TILT, GRID, CANVAS = "#5ee0e6", "#b48cff", "#1d3042", "#0a1520"
WINDOW = 4.0
SELECTION = "Current selection"
NUMBERS = (("Rate (Hz)", "rate", 0, 10, .05), ("Depth (%)", "depth", 0, 100, 5),
           ("Phase (°)", "phase", 0, 360, 15), ("Fixture spread (°)", "spread", 0, 720, 15),
           ("Group offset (°)", "offset", 0, 360, 15))
CHOICES = (("Direction", "direction", fx.DIRECTIONS), ("Grouping", "grouping", fx.GROUPINGS))
STATUS = {"running": "Running", "paused": "Paused", "stopped": "Stopped"}


def active_effect(app):
    """The quick Programmer effect (Programmer page, OSC), shown in the strip."""
    if app.preview_effect_name:
        return app.preview_effect_name
    pattern = app.pattern.get()
    return None if pattern == "Static" else pattern


class EffectsWorkspace:
    def __init__(self, page, app, tools):
        self.app = app
        self.engine = app.effects
        self.editing = None                         # layer id being edited, or None for a draft
        self.draft = fx.preset_layer_settings("Circle")
        self.signature = self.card_signature = None
        self.presets = fx.load_presets()
        style = ttk.Style(page)
        style.configure("FX.TLabel", background="#202d3d", foreground="#8ba5bc", font=("Segoe UI", 9))
        style.configure("FXCrumb.TLabel", background="#202d3d", foreground="#5ee0e6", font=("Segoe UI", 8, "bold"))
        style.configure("FXValue.TLabel", background="#202d3d", foreground="#e6edf8", font=("Segoe UI", 12, "bold"))
        style.configure("FXActive.TFrame", background="#173b44")
        style.configure("FXActive.TLabel", background="#173b44", foreground="#c8f5eb", font=("Segoe UI", 9))
        style.configure("FXActiveCrumb.TLabel", background="#173b44", foreground="#5ee0e6", font=("Segoe UI", 8, "bold"))
        style.configure("FXActiveValue.TLabel", background="#173b44", foreground="#e6edf8",
                        font=("Segoe UI", 12, "bold"))
        actions = workspace_header(page, "Programming / Effects engine", "Effects",
                                   "Build movement, colour and intensity effects for fixture groups.")
        for label, action in reversed(tools):
            ttk.Button(actions, text=label, style="Compact.TButton",
                       command=lambda run=action: run(app)).pack(side="right", padx=(4, 0))

        body = self.body = ttk.Frame(page)
        body.pack(fill="both", expand=True, padx=8)
        body._own_layout = True                     # arrange() picks the layout
        self.layout = None
        self.build_library(body)
        self.build_parameters(body)
        self.build_editor(body)
        self.arrange("wide")
        # The window decides, never the page's own width: a layout chosen from what it changes can loop.
        page.master.bind("<Configure>", lambda event: self.fit(event.width), add="+")
        self.build_assignments(page)
        self.load_editor()
        self.tick()

    # ----- layout -------------------------------------------------------------------------------
    WIDE, SIDE = 1190, 900             # window widths (Figma px) for full captions and for three columns

    def fit(self, width):
        if width <= 1:
            return
        import design_system as ds
        room = width / ds.SYSTEM.scale
        self.arrange("wide" if room >= self.WIDE else "narrow" if room >= self.SIDE else "stacked")

    def arrange(self, layout):
        """wide: library, editor, parameters (Figma 53:1120). narrow: the same with short library captions.
        stacked: the parameters under the editor (large text on a small window)."""
        if layout == self.layout:
            return
        self.layout = layout
        stacked = layout == "stacked"
        body = self.body
        self.library_frame.grid(row=0, column=0, rowspan=2 if stacked else 1, sticky="nsew")
        self.editor_frame.grid(row=0, column=1, sticky="nsew", padx=(8, 0 if stacked else 8))
        self.params_frame.grid(row=1 if stacked else 0, column=1 if stacked else 2, sticky="nsew",
                               padx=(8 if stacked else 0, 0), pady=(8 if stacked else 0, 0))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        for name, button in self.library_buttons.items():
            set_options(button, text=self.library_caption(name))

    def library_caption(self, name):
        kind = self.library_kinds[name]
        return f"● {name} · {kind}" if self.layout == "wide" else f"● {name}"

    def build_library(self, body):
        shell = card(body, "Effect library")
        library = shell.body
        self.library_frame = shell
        self.library_title = shell.tag
        self.kind_filter = tk.StringVar(value="All types")
        filter_box = ttk.Combobox(library, textvariable=self.kind_filter, state="readonly", width=18,
                                  values=("All types", "Movement", "Colour", "Intensity", "My presets"))
        filter_box.pack(fill="x", pady=(0, 4))
        filter_box.bind("<<ComboboxSelected>>", lambda _e: self.fill_library())
        self.library_list = ttk.Frame(library)
        self.library_list.pack(fill="both", expand=True)
        self.library_buttons = {}
        row = ttk.Frame(library)
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text="+ New preset", style="Compact.TButton", width=13,
                   command=self.save_as_preset).pack(side="left")
        self.delete_preset_button = ttk.Button(row, text="Delete", style="Compact.TButton", width=7,
                                               command=self.delete_preset)
        self.delete_preset_button.pack(side="right")
        self.fill_library()

    def fill_library(self):
        for child in self.library_list.winfo_children():
            child.destroy()
        self.library_buttons = {}
        wanted = self.kind_filter.get()
        entries = []
        if wanted != "My presets":
            for name in fx.LIBRARY:
                kind = fx.KIND_OF[name]
                if wanted in ("All types", fx.KIND_LABEL[kind]):
                    entries.append((name, fx.KIND_LABEL[kind]))
        for name, settings in self.presets.items():
            kind = fx.KIND_OF.get(settings.get("shape"), "movement")
            if wanted in ("All types", "My presets", fx.KIND_LABEL[kind]):
                entries.append((name, f"{fx.KIND_LABEL[kind]} preset"))
        self.library_kinds = dict(entries)
        for name, _kind in entries:
            # As wide as the longest caption: 22 characters cut "Random movement · Movement".
            button = ttk.Button(self.library_list, text=self.library_caption(name), width=0,
                                style="Library.Compact.TButton", command=lambda n=name: self.choose(n))
            button.pack(fill="x")
            self.library_buttons[name] = button
        set_options(self.library_title, text=f"{len(entries):02} EFFECTS")

    def build_editor(self, body):
        shell = card(body, "Effect")
        self.editor_frame = shell
        centre = shell.body
        self.title = shell.head.winfo_children()[0]          # the card title shows the effect
        self.kind_label = shell.tag
        bar = ttk.Frame(centre)
        bar.pack(fill="x", pady=(6, 0))
        self.apply_button = ttk.Button(bar, text="▶ Apply to selection", style="Active.Compact.TButton", width=20,
                                       command=self.apply)
        self.apply_button.pack(side="left")
        self.retarget_button = ttk.Button(bar, text="Use current selection", style="Compact.TButton", width=20,
                                          command=self.retarget)
        self.retarget_button.pack(side="left", padx=4)
        ttk.Button(bar, text="New effect", style="Compact.TButton", width=11,
                   command=self.new_draft).pack(side="left")
        ttk.Button(bar, text="Stop all", style="Compact.TButton", width=9,
                   command=self.stop_all).pack(side="right")
        # A small requested width: the canvas fills the card but never widens the page.
        self.graph = tk.Canvas(centre, name="movement_graph", width=200, height=190, background=CANVAS,
                               highlightthickness=0)
        self.graph.pack(fill="both", expand=True, pady=(6, 4))
        legend_row = ttk.Frame(centre)
        legend_row.pack(fill="x")
        self.legend = ttk.Label(legend_row, style="Muted.TLabel")
        self.legend.pack(anchor="w")
        import design_system as ds
        ttk.Label(legend_row, style="Muted.TLabel", justify="left",
                  wraplength=round(440 * ds.SYSTEM.scale),       # wraps at large text sizes, never clips
                  text="Layers: movement adds · colour blends · intensity multiplies · blackout wins"
                  ).pack(anchor="w")
        # width=1: the label asks for one character whatever it says, and fills the card. Asking for its text
        # made the page rest at two widths and go back and forth between them for ever (150 % and more).
        self.target = tk.Label(centre, background="#132637", foreground="#d8e6f2", anchor="w", padx=10, pady=6,
                               width=1, justify="left", font=("Segoe UI", 9))
        self.target.pack(fill="x", pady=(6, 0))
        from enterprise_theme import wrap_in
        wrap_in(self.target, centre, 28)

    def build_parameters(self, body):
        shell = card(body, "Parameters")
        params = shell.body
        self.params_frame = shell
        self.params_tag = shell.tag
        ttk.Frame(params, width=270, height=1).pack()
        self.vars, self.widgets = {}, {}

        def row(label):
            frame = ttk.Frame(params)
            frame.pack(fill="x", pady=1)
            ttk.Label(frame, text=label, style="Muted.TLabel").pack(side="left")
            return frame

        self.target_var = tk.StringVar(value=SELECTION)
        self.target_box = ttk.Combobox(row("Target"), textvariable=self.target_var, state="readonly", width=17)
        self.target_box.pack(side="right")
        self.target_box.bind("<<ComboboxSelected>>", lambda _e: self.changed("target"))
        self.vars["shape"] = tk.StringVar()
        shape = ttk.Combobox(row("Effect"), textvariable=self.vars["shape"], state="readonly", width=17,
                             values=[s for group in fx.SHAPES.values() for s in group])
        shape.pack(side="right")
        shape.bind("<<ComboboxSelected>>", lambda _e: self.changed("shape"))
        for label, key, low, high, step in NUMBERS:
            var = self.vars[key] = tk.DoubleVar()
            box = ttk.Spinbox(row(label), from_=low, to=high, increment=step, textvariable=var, width=8,
                              command=lambda k=key: self.changed(k))
            box.pack(side="right")
            box.bind("<Return>", lambda _e, k=key: self.changed(k))
            box.bind("<FocusOut>", lambda _e, k=key: self.changed(k))
            self.widgets[key] = box
        for label, key, values in CHOICES:
            var = self.vars[key] = tk.StringVar()
            box = ttk.Combobox(row(label), textvariable=var, values=values, state="readonly", width=13)
            box.pack(side="right")
            box.bind("<<ComboboxSelected>>", lambda _e, k=key: self.changed(k))
        colours = row("Colours")
        self.colour_buttons = []
        for index in (1, 0):
            button = tk.Button(colours, width=3, relief="flat", command=lambda i=index: self.pick_colour(i))
            button.pack(side="right", padx=(4, 0))
            self.colour_buttons.insert(0, button)
        ttk.Checkbutton(params, text="Animate slow strobe",
                        variable=self.app.animate_strobe).pack(anchor="w", pady=(4, 0))
        self.param_note = ttk.Label(params, style="Muted.TLabel", wraplength=260, justify="left")
        self.param_note.pack(anchor="w", pady=(4, 0))

    def build_assignments(self, page):
        shell = card(page, "Effect assignments")
        shell.pack(fill="x", padx=8, pady=8)
        self.strip_summary = shell.tag
        self.cards_frame = shell.body
        self.cards = {}
        self.empty_label = ttk.Label(self.cards_frame, style="Muted.TLabel",
                                     text="No effects assigned. Choose an effect, select fixtures and Apply.",
                                     justify="left")
        from enterprise_theme import wrap_in
        wrap_in(self.empty_label, self.cards_frame, 8)     # a full-width card: its width never follows the text

    # ----- editor state -------------------------------------------------------------------------
    def current(self):
        """(settings, layer or None) shown in the editor."""
        layer = self.engine.get(self.editing) if self.editing is not None else None
        if layer is None:
            self.editing = None
            return self.draft, None
        return layer.settings(), layer

    def load_editor(self):
        settings, layer = self.current()
        groups = sorted({f.group for f in self.app.patch.fixtures.values() if f.group})
        set_options(self.target_box, values=[SELECTION] + [f"Group: {g}" for g in groups])
        if layer is not None:
            self.target_var.set(f"Group: {layer.group}" if layer.group else f"{len(layer.targets)} fixtures (ordered)")
        elif not self.target_var.get().startswith("Group: "):
            self.target_var.set(SELECTION)
        for key, var in self.vars.items():
            value = settings.get(key, getattr(fx.EffectLayer(id=0, shape="Circle"), key))
            if var.get() != value:
                var.set(value)
        kind = fx.KIND_OF[settings["shape"]]
        for index, button in enumerate(self.colour_buttons):
            colors = settings.get("colors", ((255, 0, 0), (0, 0, 255)))
            rgb = tuple(colors[index % len(colors)])
            uses = settings["shape"] in ("Color Wave", "Alternate Colors") or (
                settings["shape"] == "Color Chase" and len(settings.get("colors", ())) > 2)
            set_options(button, background="#%02x%02x%02x" % rgb if uses else "#1d3042",
                        activebackground="#%02x%02x%02x" % rgb, state="normal" if uses else "disabled")
        set_options(self.apply_button, text="▶ Apply to selection" if layer is None else "Apply as new layer")
        set_options(self.retarget_button, state="normal" if layer is not None else "disabled")
        set_options(self.param_note, text=(f"Editing FX {layer.id:02} live: changes glide in without a restart."
                                           if layer is not None else
                                           "Draft: Apply runs it on the target as a new layer."))
        self.signature = None

    def read_vars(self):
        values = {}
        for key, var in self.vars.items():
            try:
                values[key] = var.get()
            except (tk.TclError, ValueError):
                raise ValueError(f"{key.capitalize()} must be a number")
        return values

    def changed(self, key):
        try:
            values = self.read_vars()
        except ValueError as exc:
            self.load_editor()
            set_options(self.param_note, text=str(exc))
            return
        settings, layer = self.current()
        if layer is None:
            if key == "shape" and values["shape"] != settings["shape"]:
                self.draft = {**fx.preset_layer_settings(values["shape"]), "colors": settings.get("colors")} \
                    if fx.KIND_OF[values["shape"]] == fx.KIND_OF[settings["shape"]] else \
                    fx.preset_layer_settings(values["shape"])
                self.draft = {k: v for k, v in self.draft.items() if v is not None}
            else:
                try:
                    fx.EffectLayer(id=0, **{**settings, **values}).validate()
                    self.draft = {**settings, **values}
                except (TypeError, ValueError) as exc:
                    set_options(self.param_note, text=str(exc))
            self.load_editor()
            return
        changes = {k: v for k, v in values.items() if settings.get(k) != v}
        if key == "target":
            target = self.target_var.get()
            if target.startswith("Group: "):
                changes["group"], changes["targets"] = target[7:], ()
            elif target == SELECTION:
                self.retarget()
                return
        if changes:
            self.edit(layer.id, **changes)
        self.load_editor()

    def edit(self, layer_id, **changes):
        app = self.app
        if not app.command_allowed("play", notify=False):
            set_options(self.param_note, text="Sign in to edit running effects.")
            return False
        before = app.programmer_state()
        try:
            self.engine.update(layer_id, **changes)
        except (ValueError, TypeError) as exc:
            set_options(self.param_note, text=str(exc))
            return False
        app.history.record(before, app.programmer_state())
        self.refresh(force=True)
        return True

    def pick_colour(self, index):
        settings, layer = self.current()
        colors = [list(c) for c in settings.get("colors", ((255, 0, 0), (0, 0, 255)))]
        while len(colors) <= index:
            colors.append(list(colors[-1]))
        chosen = colorchooser.askcolor(color="#%02x%02x%02x" % tuple(colors[index]), parent=self.graph,
                                       title="Effect colour")
        if not chosen or not chosen[0]:
            return
        colors[index] = [int(round(v)) for v in chosen[0]]
        if layer is None:
            self.draft = {**settings, "colors": tuple(tuple(c) for c in colors)}
        else:
            self.edit(layer.id, colors=tuple(tuple(c) for c in colors))
        self.load_editor()

    # ----- actions --------------------------------------------------------------------------------
    def choose(self, name):
        """Library click: start a draft from that effect (nothing runs until Apply)."""
        self.editing = None
        try:
            self.draft = fx.preset_layer_settings(name, self.presets)
        except KeyError:
            return
        self.load_editor()
        self.refresh(force=True)

    def new_draft(self):
        self.editing = None
        self.load_editor()

    def target_names(self):
        app = self.app
        target = self.target_var.get()
        if target.startswith("Group: "):
            return (), target[7:]
        chosen = list(app.programmer_targets()) if app.programmer_selected.get() else []
        return tuple(chosen), ""

    def apply(self):
        app = self.app
        settings, _layer = self.current()
        targets, group = self.target_names()
        if not targets and not group:
            set_options(self.param_note, text="Select fixtures (Fixtures page) or choose a group as the target.")
            return None
        if not app.command_allowed("play"):
            return None
        before = app.programmer_state()
        data = {k: v for k, v in settings.items() if k not in ("id", "targets", "group", "state", "bypass")}
        layer = self.engine.add(targets=targets, group=group, **data)
        app.history.record(before, app.programmer_state())
        self.editing = layer.id
        self.load_editor()
        self.refresh(force=True)
        return layer

    def retarget(self):
        settings, layer = self.current()
        targets, _group = self.target_names() if self.target_var.get() == SELECTION else ((), "")
        chosen = list(self.app.programmer_targets()) if self.app.programmer_selected.get() else []
        if layer is None or not chosen:
            set_options(self.param_note, text="Select the fixtures on the Fixtures page first.")
            return
        self.edit(layer.id, targets=tuple(chosen), group="")
        self.load_editor()

    def layer_action(self, layer_id, action):
        app = self.app
        if not app.command_allowed("play", notify=False):
            set_options(self.param_note, text="Sign in to change running effects.")
            return
        before = app.programmer_state()
        if action == "remove":
            self.engine.remove(layer_id)
            if self.editing == layer_id:
                self.editing = None
        elif action == "start_stop":
            layer = self.engine.get(layer_id)
            (self.engine.stop if layer.state != "stopped" else self.engine.start)(layer_id)
        elif action == "pause":
            self.engine.pause(layer_id)
        elif action == "bypass":
            self.engine.toggle_bypass(layer_id)
        app.history.record(before, app.programmer_state())
        self.load_editor()
        self.refresh(force=True)

    def select_layer(self, layer_id):
        self.editing = layer_id
        layer = self.engine.get(layer_id)
        if layer is not None and layer.targets and not layer.group:
            self.app.set_selection(list(layer.targets))
        self.load_editor()
        self.refresh(force=True)

    def stop_all(self):
        app = self.app
        before = app.programmer_state()
        for layer in self.engine.layers:
            if layer.state != "stopped":
                self.engine.stop(layer.id)
        app.preview_effect_name = None
        app.pattern.set("Static")
        app.history.record(before, app.programmer_state())
        self.refresh(force=True)

    def stop(self):                         # older callers (dashboard): quick effect off
        self.app.preview_effect_name = None
        self.app.pattern.set("Static")
        self.refresh(force=True)

    def save_as_preset(self):
        settings, layer = self.current()
        name = simpledialog.askstring("New effect preset", "Preset name:", parent=self.graph,
                                      initialvalue=settings.get("name") or f"My {settings['shape']}")
        if not name:
            return
        try:
            saved = fx.save_preset(name, layer or fx.EffectLayer(id=0, **{k: v for k, v in settings.items()
                                                                            if k != "id"}).validate())
        except (OSError, ValueError) as exc:
            messagebox.showerror("Effect preset", str(exc), parent=self.graph)
            return
        self.presets = fx.load_presets()
        self.fill_library()
        set_options(self.param_note, text=f"Saved preset “{saved}”. It is in the library for every show.")

    def delete_preset(self):
        settings, _layer = self.current()
        name = settings.get("name")
        if name in self.presets and messagebox.askyesno("Delete preset", f"Delete the preset “{name}”?",
                                                        parent=self.graph):
            fx.delete_preset(name)
            self.presets = fx.load_presets()
            self.fill_library()

    # ----- drawing --------------------------------------------------------------------------------
    def tick(self):
        try:
            if self.graph.winfo_viewable():
                self.refresh()
        except tk.TclError:
            return
        self.graph.after(100, self.tick)

    def refresh(self, force=False):
        settings, layer = self.current()
        size = (self.graph.winfo_width(), self.graph.winfo_height())
        signature = (tuple(sorted((k, str(v)) for k, v in settings.items())), size,
                     tuple(self.engine.targets_of(layer, self.app.patch)) if layer else self.target_names())
        if force or signature != self.signature:
            self.signature = signature
            self.draw_static(settings, layer)
        self.draw_playhead(layer)
        self.fill_cards()

    def preview_names(self, layer):
        if layer is not None:
            return self.engine.targets_of(layer, self.app.patch)
        targets, group = self.target_names()
        if group:
            return self.engine.targets_of(fx.EffectLayer(id=0, shape="Pulse", group=group), self.app.patch)
        return list(targets) or patch_order(self.app.patch)[:8]

    def short_ids(self):
        fixtures = self.app.patch.fixtures
        return fixture_ids(fixtures, {n: fixture_type(f.channels) for n, f in fixtures.items()})

    def draw_static(self, settings, layer):
        shape = settings["shape"]
        kind = fx.KIND_OF[shape]
        for name, button in self.library_buttons.items():
            active = name == (settings.get("name") or shape)
            set_options(button, style="Library.Active.Compact.TButton" if active else "Library.Compact.TButton")
        label = settings.get("name") or shape
        set_options(self.title, text=label)
        set_options(self.kind_label, text=f"{fx.KIND_LABEL[kind].upper()} EFFECT · "
                                          + (f"FX {layer.id:02} LIVE" if layer else "DRAFT"))
        set_options(self.params_tag, text=label.upper()[:22])
        names = self.preview_names(layer)
        ids = self.short_ids()
        rate = float(settings.get("rate", .5))
        shown = [ids.get(n, n[:10]) for n in names]
        set_options(self.target, text=f"Preview target: {len(names)} fixture{'s' if len(names) != 1 else ''}"
                                      + (f" ({', '.join(shown[:6])}{'…' if len(shown) > 6 else ''})" if shown else "")
                                      + (f"  ·  loop {1 / rate:.1f} s" if rate > 0 else "  ·  rate 0: holds still"))
        c = self.graph
        c.delete("all")
        w, h = max(240, c.winfo_width()), max(160, c.winfo_height())
        left, right, top, bottom = 62, w - 14, 14, h - 24
        self.plot = (left, right, top, bottom)
        for frac in (0, .25, .5, .75, 1):
            y = top + frac * (bottom - top)
            c.create_line(left, y, right, y, fill=GRID)
        for second in range(int(WINDOW) + 1):
            x = left + second / WINDOW * (right - left)
            c.create_line(x, top, x, bottom, fill=GRID)
            c.create_text(x, bottom + 12, text=f"{second} s", fill="#8ba5bc", font=("Segoe UI", 8))
        try:
            sample = fx.EffectLayer(id=0, **{k: v for k, v in settings.items() if k != "id"}).validate()
        except (TypeError, ValueError):
            return
        sample.shown = {}
        count = max(1, len(names))
        slots = fx.fixture_slots(count, sample.grouping)
        times = [i / 159 * WINDOW for i in range(160)]
        if kind == "movement":
            depth = sample.depth / 100 * 127
            mid, scale = (top + bottom) / 2, (bottom - top) / 2 / max(1.0, depth) * .92   # ±depth fills the plot
            c.create_text(left - 8, top, text=f"+{depth:.0f}", anchor="e", fill="#8ba5bc", font=("Segoe UI", 8))
            c.create_text(left - 8, mid, text="0", anchor="e", fill="#8ba5bc", font=("Segoe UI", 8))
            c.create_text(left - 8, bottom, text=f"−{depth:.0f}", anchor="e", fill="#8ba5bc", font=("Segoe UI", 8))
            pan, tilt = [], []
            position, positions, group = slots[0]
            for t in times:
                dx, dy = fx.movement(sample, fx.local_phase(sample, t * sample.rate, position, positions, group),
                                     position, positions)
                x = left + t / WINDOW * (right - left)
                pan.extend((x, mid - dx * depth * scale))
                tilt.extend((x, mid - dy * depth * scale))
            c.create_line(*tilt, fill=TILT, width=2, smooth=True, tags=("tilt",))
            c.create_line(*pan, fill=PAN, width=2, smooth=True, tags=("pan",))
            set_options(self.legend, text="● Pan   ● Tilt   offset from the programmed position (DMX steps), first fixture")
            return
        lanes = min(4, count)
        lane_h = (bottom - top) / lanes
        step = (right - left) / len(times)
        for lane in range(lanes):
            y0 = top + lane * lane_h + 3
            c.create_text(left - 8, y0 + lane_h / 2 - 3, text=(shown[lane] if lane < len(shown) else f"Fix {lane + 1}"),
                          anchor="e", fill="#8ba5bc", font=("Segoe UI", 8))
            position, positions, group = slots[lane]
            for i, t in enumerate(times):
                u = fx.local_phase(sample, t * sample.rate, position, positions, group)
                if kind == "colour":
                    rgb = tuple(round(255 + (v - 255) * sample.depth / 100) for v in fx.colour(sample, u))
                else:
                    level = round(255 * fx.intensity(sample, u, positions))
                    rgb = (level, level, level)
                x = left + i * step
                c.create_rectangle(x, y0, x + step + 1, y0 + lane_h - 6, fill="#%02x%02x%02x" % rgb, outline="")
        set_options(self.legend, text=("Colour" if kind == "colour" else "Intensity")
                                      + f" over time for the first {lanes} fixture{'s' if lanes != 1 else ''}, in target order")

    def draw_playhead(self, layer):
        c = self.graph
        if not hasattr(self, "plot") or layer is None or layer.state != "running" or layer.rate <= 0:
            c.delete("playhead")
            return
        left, right, top, bottom = self.plot
        x = left + (layer.cycles / layer.rate % WINDOW) / WINDOW * (right - left)
        if c.find_withtag("playhead"):
            if abs(c.coords("playhead")[0] - x) > .5:
                c.coords("playhead", x, top, x, bottom)
        else:
            c.create_line(x, top, x, bottom, fill="#d8e6f2", dash=(4, 3), tags=("playhead",))

    def fill_cards(self):
        """The Effect assignments strip: one card per layer (and the quick Programmer effect)."""
        app, patch = self.app, self.app.patch
        overlaps = {}
        for earlier, later, kind, count in self.engine.overlaps(patch):
            overlaps.setdefault(later, []).append(f"over FX {earlier:02}")
        quick = active_effect(app)
        rows = [(layer.id, layer.label, fx.KIND_LABEL[layer.kind], len(self.engine.targets_of(layer, patch)),
                 layer.rate, "Bypassed" if layer.bypass else STATUS[layer.state], tuple(overlaps.get(layer.id, ())),
                 layer.group, layer.state, layer.bypass) for layer in self.engine.layers]
        signature = (tuple(rows), quick, self.editing)
        if signature == self.card_signature:
            return
        self.card_signature = signature
        running = sum(1 for r in rows if r[5] == "Running")
        set_options(self.strip_summary, text=f"{len(rows)} LAYER{'S' if len(rows) != 1 else ''} · {running} RUNNING"
                                             + (f" · PROGRAMMER: {quick.upper()}" if quick else ""))
        wanted = {r[0] for r in rows}
        for layer_id in list(self.cards):
            if layer_id not in wanted:
                self.cards.pop(layer_id)[0].destroy()
        if rows:
            self.empty_label.grid_forget()
        else:
            self.empty_label.grid(row=0, column=0, sticky="w")
        for index, (layer_id, label, kind, count, rate, status, overlap, group, state, bypass) in enumerate(rows):
            card = self.cards.get(layer_id)
            if card is None:
                card = self.make_card(layer_id)
                self.cards[layer_id] = card
            frame, crumb, title, detail, state_label, buttons = card
            frame.grid(row=index // 4, column=index % 4, sticky="nsew", padx=(0 if index % 4 == 0 else 6, 0),
                       pady=(0 if index < 4 else 6, 0))
            self.cards_frame.columnconfigure(index % 4, weight=1, uniform="fx")
            selected = layer_id == self.editing
            style = "FXActive" if selected else "FX"
            set_options(frame, style="FXActive.TFrame" if selected else "Executor.TFrame")
            set_options(crumb, text=f"FX {layer_id:02}", style="FXActiveCrumb.TLabel" if selected else "FXCrumb.TLabel")
            set_options(title, text=label, style="FXActiveValue.TLabel" if selected else "FXValue.TLabel")
            set_options(detail, text=f"{kind} · {('group ' + group) if group else f'{count} fixtures'} · {rate:g} Hz",
                        style=f"{style}.TLabel")
            colour = {"Running": "#5de1a0", "Paused": "#f0c060", "Bypassed": "#8ba5bc", "Stopped": "#8ba5bc"}[status]
            set_options(state_label, text=status + (" · " + ", ".join(overlap) if overlap else ""),
                        foreground=colour, style=f"{style}.TLabel")
            set_options(buttons[0].master, style="FXActive.TFrame" if selected else "Executor.TFrame")
            start, pause, bypass_button = buttons
            set_options(start, text="■ Stop" if state != "stopped" else "▶ Start")
            set_options(pause, text="Resume" if state == "paused" else "Pause",
                        state="normal" if state != "stopped" else "disabled")
            set_options(bypass_button, text="Unbypass" if bypass else "Bypass")

    def make_card(self, layer_id):
        frame = ttk.Frame(self.cards_frame, style="Executor.TFrame", padding=8)
        crumb = ttk.Label(frame, style="FXCrumb.TLabel")
        crumb.pack(anchor="w")
        title = ttk.Label(frame, style="FXValue.TLabel")
        title.pack(anchor="w")
        detail = ttk.Label(frame, style="FX.TLabel")
        detail.pack(anchor="w")
        state_label = ttk.Label(frame, style="FX.TLabel")
        state_label.pack(anchor="w")
        row = ttk.Frame(frame, style="Executor.TFrame")
        row.pack(fill="x", pady=(6, 0))
        buttons = []
        for text, action, width in (("■ Stop", "start_stop", 7), ("Pause", "pause", 7), ("Bypass", "bypass", 9)):
            button = ttk.Button(row, text=text, width=width, style="Compact.TButton",
                                command=lambda a=action: self.layer_action(layer_id, a))
            button.pack(side="left", padx=(0, 3))
            buttons.append(button)
        ttk.Button(row, text="✕", width=3, style="Compact.TButton",
                   command=lambda: self.layer_action(layer_id, "remove")).pack(side="right")
        for widget in (frame, crumb, title, detail, state_label):
            widget.bind("<Button-1>", lambda _e: self.select_layer(layer_id))
        return frame, crumb, title, detail, state_label, tuple(buttons)
