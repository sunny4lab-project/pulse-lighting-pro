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

import design_system as ds
import effect_layers as fx
import fixture_pixels
import ui_kit
from enterprise_theme import PANEL, TEXT, workspace_header
from fixture_console import card, fixture_ids
from group_paths import all_groups
from patch_math import fixture_type
from selection import patch_order
from widget_updates import LightSwatch, set_options

KIND_COLORS = {"movement": "#55ebf0", "intensity": "#5de1a0", "colour": "#7f8cff"}
PAN, TILT, GRID, CANVAS = "#55ebf0", "#b48cff", "#2b4356", "#102131"
SOFT_TEXT = "#a1b4c6"
WINDOW = 4.0
SELECTION = "Current selection"
NUMBERS = (("Rate", "Hz", "rate", 0, 10, .05), ("Depth", "%", "depth", 0, 100, 5),
           ("Phase", "°", "phase", 0, 360, 15), ("Fixture spread", "°", "spread", 0, 720, 15),
           ("Group offset", "°", "offset", 0, 360, 15))
CHOICES = (("Direction", "direction", fx.DIRECTIONS), ("Grouping", "grouping", fx.GROUPINGS))
STATUS = {"running": "Running", "paused": "Paused", "stopped": "Stopped"}


def active_effect(app):
    """The quick Programmer effect (Programmer page, OSC), shown in the strip."""
    if app.preview_effect_name:
        return app.preview_effect_name
    pattern = app.pattern.get()
    return None if pattern == "Static" else pattern


class EffectsWorkspace:
    """The approved Effects frame (Figma 53:1120): library, movement graph and parameters over the assignments."""

    def __init__(self, page, app, tools):
        self.app = app
        self.engine = app.effects
        self.editing = None                         # layer id being edited, or None for a draft
        self.draft = fx.preset_layer_settings("Circle")
        self.signature = self.card_signature = None
        self.presets = fx.load_presets()
        # Heading: what is on stage now, and the one main action.
        actions = workspace_header(page, "Programming / Effects engine", "Effects",
                                   "Build movement, colour and intensity effects for fixture groups.")
        ttk.Button(actions, text="+  New effect", style="Primary.Compact.TButton",
                   command=self.new_draft).pack(side="right", padx=(12, 0))
        self.cue_button = ttk.Button(actions, text="No active cue", style="Active.Compact.TButton", width=0,
                                     command=lambda: app.select_workspace("Show Control"))
        self.cue_button.pack(side="right")

        body = self.body = ttk.Frame(page)
        body.pack(fill="both", expand=True, padx=8)
        body._own_layout = True                     # arrange() picks the layout
        self.layout = None
        self.build_library(body)
        self.build_parameters(body)
        self.build_editor(body, tools)
        self.arrange("wide")
        # The window decides, never the page's own width: a layout chosen from what it changes can loop.
        page.master.bind("<Configure>", lambda event: self.fit(event.width), add="+")
        self.build_assignments(page)
        self.load_editor()
        self.tick()

    # ----- layout -------------------------------------------------------------------------------
    WIDE, SIDE = 1190, 840             # window widths (Figma px) for full columns and for three columns
    COLUMNS = {"wide": (264, 336), "narrow": (220, 288), "stacked": (232, 0)}      # library, parameters

    def fit(self, width):
        if width <= 1:
            return
        room = width / ds.SYSTEM.scale
        self.arrange("wide" if room >= self.WIDE else "narrow" if room >= self.SIDE else "stacked")

    def arrange(self, layout):
        """wide and narrow: library, editor, parameters. stacked: the parameters under the editor (large text on
        a small window)."""
        key = (layout, ds.SYSTEM.scale)
        if key == getattr(self, "_arranged", None):
            return
        self._arranged, self.layout = key, layout
        stacked = layout == "stacked"
        body, gap = self.body, ds.px(16 if layout == "wide" else 10)
        library, parameters = self.COLUMNS[layout]
        self.library_frame.grid(row=0, column=0, rowspan=2 if stacked else 1, sticky="nsew")
        self.editor_frame.grid(row=0, column=1, sticky="nsew", padx=(gap, 0 if stacked else gap))
        self.params_frame.grid(row=1 if stacked else 0, column=1 if stacked else 2, sticky="nsew",
                               padx=(gap if stacked else 0, 0), pady=(gap if stacked else 0, 0))
        body.columnconfigure(0, minsize=ds.px(library))
        body.columnconfigure(1, weight=1)
        body.columnconfigure(2, minsize=ds.px(parameters) if parameters else 0)
        body.rowconfigure(0, weight=1)

    # ----- library ------------------------------------------------------------------------------
    def build_library(self, body):
        shell = self.library_frame = card(body, "Effect library")
        library = shell.body
        self.library_title = shell.tag
        self.kind_filter = tk.StringVar(value="All types")
        filter_box = ui_kit.field_row(library, "Show", ttk.Combobox, textvariable=self.kind_filter, state="readonly", width=9,
                                      gap=8, values=("All types", "Movement", "Colour", "Intensity", "My presets"))
        filter_box.bind("<<ComboboxSelected>>", lambda _e: self.fill_library())
        row = ttk.Frame(library)
        row.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Button(row, text="+  New preset", style="Compact.TButton", width=0,
                   command=self.save_as_preset).pack(side="left")
        self.delete_preset_button = ttk.Button(row, text="Delete", style="Compact.TButton", width=0,
                                               command=self.delete_preset)
        self.delete_preset_button.pack(side="left", padx=(8, 0))
        from workspace_layout import ScrollList
        self.library_scroll = ScrollList(library, PANEL)
        self.library_scroll.frame.configure(height=ds.px(376), width=1)
        self.library_scroll.frame.pack_propagate(False)
        self.library_scroll.frame.pack(fill="both", expand=True)
        self.library_list = self.library_scroll.body
        self.library_buttons = {}
        ui_kit.follow_scale(library, self.fill_library)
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
                    entries.append((name, fx.KIND_LABEL[kind], kind))
        for name, settings in self.presets.items():
            kind = fx.KIND_OF.get(settings.get("shape"), "movement")
            if wanted in ("All types", "My presets", fx.KIND_LABEL[kind]):
                entries.append((name, f"{fx.KIND_LABEL[kind]} · my preset", kind))
        for name, detail, kind in entries:
            tile = ui_kit.Tile(self.library_list, name, detail, colour=KIND_COLORS[kind],
                               command=lambda n=name: self.choose(n))
            tile.pack(fill="x", pady=(0, ds.px(8)))
            self.library_buttons[name] = tile
        self.signature = None
        set_options(self.library_title, text=f"{len(entries):02} EFFECTS")

    # ----- editor --------------------------------------------------------------------------------
    def build_editor(self, body, tools):
        shell = self.editor_frame = card(body, "Effect")
        centre = shell.body
        self.title = shell.title                             # the card title shows the effect
        self.kind_label = shell.tag
        import fluid_text
        import responsive
        shelf, bar = responsive.shelf(centre)
        shelf.pack(fill="x", pady=(0, 10))
        for label, action in tools:
            ttk.Button(bar, text=label, style="Compact.TButton", width=0,
                       command=lambda run=action: run(self.app)).pack(side="left", padx=(0, 5))
        self.retarget_button = ttk.Button(bar, text="Use selection", style="Compact.TButton", width=0,
                                          command=self.retarget)
        self.retarget_button.pack(side="left", padx=(0, 5))
        ttk.Button(bar, text="Stop all", style="Compact.TButton", width=0, command=self.stop_all).pack(side="left")
        well = ttk.Frame(centre, style="Well.TFrame", padding=(3, 3))
        well.pack(fill="both", expand=True)
        # A small requested width: the canvas fills the card but never widens the page.
        self.graph = tk.Canvas(well, name="movement_graph", width=200, height=230, background=CANVAS,
                               highlightthickness=0)
        self.graph.pack(fill="both", expand=True)
        legend = ttk.Frame(centre)
        legend.pack(fill="x", pady=(10, 10))
        self.legend_marks = []
        for colour in (PAN, TILT):
            mark = ttk.Label(legend, compound="left", style="LegendText.TLabel")
            mark.colour = colour
            mark.pack(side="left", padx=(0, 14))
            self.legend_marks.append(mark)
        self.legend = ttk.Label(legend, style="Muted.TLabel")
        self.legend.pack(side="right")
        self.paint_legend()
        ui_kit.follow_scale(legend, self.paint_legend)
        note = ttk.Frame(centre, style="Note.TFrame", padding=(12, 13))
        note.pack(fill="x")
        self.loop_label = ttk.Label(note, style="NoteValue.TLabel", foreground=PAN)
        self.loop_label.pack(side="right", padx=(12, 0))
        # width=1: the label asks for one character whatever it says, and fills the bar. Asking for its text
        # made the page rest at two widths and go back and forth between them for ever (150 % and more).
        self.target = ttk.Label(note, style="NoteField.TLabel", foreground=TEXT, anchor="w", width=1)
        self.target.pack(side="left", fill="x", expand=True)

    def paint_legend(self):
        for mark in self.legend_marks:
            mark.configure(image=ui_kit.dot(mark, mark.colour, "panel"))

    # ----- parameters ------------------------------------------------------------------------------
    def build_parameters(self, body):
        shell = self.params_frame = card(body, "Parameters")
        params = shell.body
        self.params_tag = shell.tag
        self.vars, self.widgets = {}, {}
        self.target_var = tk.StringVar(value=SELECTION)
        self.target_box = ui_kit.field_row(params, "Target", ttk.Combobox, gap=4, height=36, textvariable=self.target_var, state="readonly", width=12)
        self.target_box.bind("<<ComboboxSelected>>", lambda _e: self.changed("target"))
        self.vars["shape"] = tk.StringVar()
        shape = ui_kit.field_row(params, "Effect", ttk.Combobox, gap=4, height=36, textvariable=self.vars["shape"], state="readonly", width=12,
                                 values=[s for group in fx.SHAPES.values() for s in group])
        shape.bind("<<ComboboxSelected>>", lambda _e: self.changed("shape"))
        for label, unit, key, low, high, step in NUMBERS:
            var = self.vars[key] = tk.DoubleVar()
            box = ui_kit.field_row(params, label, ttk.Spinbox, gap=4, height=36, unit=unit, from_=low, to=high, increment=step, textvariable=var,
                                   width=6, command=lambda k=key: self.changed(k))
            box.bind("<Return>", lambda _e, k=key: self.changed(k))
            box.bind("<FocusOut>", lambda _e, k=key: self.changed(k))
            self.widgets[key] = box
        for label, key, values in CHOICES:
            var = self.vars[key] = tk.StringVar()
            box = ui_kit.field_row(params, label, ttk.Combobox, gap=4, height=36, textvariable=var, values=values, state="readonly", width=12)
            box.bind("<<ComboboxSelected>>", lambda _e, k=key: self.changed(k))
        colours = self.colour_row = ttk.Frame(params, style="Well.TFrame", padding=(10, 6))
        ttk.Label(colours, text="Colours", style="WellField.TLabel").pack(side="left")
        self.colour_buttons = []
        for index in (1, 0):
            button = LightSwatch(colours, None, lambda i=index: self.pick_colour(i), width=4, highlightthickness=0)
            button.pack(side="right", padx=(6, 0), fill="y")
            self.colour_buttons.insert(0, button)
        # Only for shows with LED bars that have segments of their own; hidden otherwise.
        through = self.vars["pixels"] = tk.BooleanVar()
        self.pixels_box = ttk.Checkbutton(params, text="Through the segments of LED bars", variable=through, command=lambda: self.changed("pixels"))
        foot = self.params_foot = ttk.Frame(params)
        foot.pack(fill="x")
        self.apply_button = ttk.Button(foot, text="Apply effect", style="Active.Compact.TButton", width=0, command=self.apply)
        self.apply_button.pack(side="left")
        ttk.Checkbutton(foot, text="Animate slow strobe", variable=self.app.animate_strobe).pack(side="left", padx=(14, 0))
        self.param_note = ttk.Label(params, style="Muted.TLabel", wraplength=280, justify="left")
        self.param_note.pack(anchor="w", pady=(8, 0))

    # ----- assignments --------------------------------------------------------------------------------
    def build_assignments(self, page):
        shell = card(page, "Effect assignments")
        shell.pack(fill="x", padx=8, pady=(16, 8))
        self.strip_summary = shell.tag
        self.cards_frame = shell.body
        self.cards = {}
        self.empty_label = ttk.Label(self.cards_frame, style="Muted.TLabel",
                                     text="No effects assigned. Choose an effect, select fixtures and Apply.",
                                     justify="left")
        from enterprise_theme import wrap_in
        wrap_in(self.empty_label, self.cards_frame, 32)     # a full-width card: its width never follows the text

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
        groups = [g for g in all_groups(self.app.patch.fixtures.values()) if g]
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
            uses = settings["shape"] in ("Color Wave", "Gradient", "Alternate Colors") or (
                settings["shape"] == "Color Chase" and len(settings.get("colors", ())) > 2)
            button.paint("#%02x%02x%02x" % rgb if uses else None)
            set_options(button, state="normal" if uses else "disabled")
        # The colour row belongs to effects that have colours of their own.
        if uses and not self.colour_row.winfo_manager():
            self.colour_row.pack(fill="x", pady=(0, 10), before=self.params_foot)
        elif not uses and self.colour_row.winfo_manager():
            self.colour_row.pack_forget()
        bars = kind != "movement" and any(fixture_pixels.segments(f.channels) for f in self.app.patch.fixtures.values())
        if bars and not self.pixels_box.winfo_manager():
            self.pixels_box.pack(anchor="w", pady=(0, 8), before=self.params_foot)
        elif not bars and self.pixels_box.winfo_manager():
            self.pixels_box.pack_forget()
        set_options(self.apply_button, text="Apply effect" if layer is None else "Apply as new layer")
        set_options(self.retarget_button, state="normal" if layer is not None else "disabled")
        set_options(self.param_note, text=(f"Editing FX {layer.id:02} live: changes glide in without a restart."
                                           if layer is not None else
                                           "Draft: Apply adds it as a new layer."))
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
        changes = {k: v for k, v in values.items() if settings.get(k, False if k == "pixels" else None) != v}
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
        size = (self.graph.winfo_width(), self.graph.winfo_height(), self.target.winfo_width())
        signature = (tuple(sorted((k, str(v)) for k, v in settings.items())), size,
                     tuple(self.engine.targets_of(layer, self.app.patch)) if layer else self.target_names())
        if force or signature != self.signature:
            self.signature = signature
            self.draw_static(settings, layer)
        self.draw_playhead(layer)
        self.fill_cards()
        active = self.app.active_cue
        number = f"Cue {active[1] + 1:02} · " if active else ""
        set_options(self.cue_button, text=number + self.app.cue_names.get(active, "Unnamed") if active else "No active cue")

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

    def fitting(self, label, *choices, room=None):
        """The longest of ``choices`` that fits the label (or ``room``) at the present text size."""
        import tkinter.font as tkfont
        room = label.winfo_width() - 4 if room is None else room
        if room <= 4:
            return choices[0]
        font = tkfont.Font(root=label, font=ttk.Style(label).lookup(str(label.cget("style")), "font"))
        return next((text for text in choices if font.measure(text) <= room), choices[-1])

    def draw_static(self, settings, layer):
        shape = settings["shape"]
        kind = fx.KIND_OF[shape]
        for name, button in self.library_buttons.items():
            active = name == (settings.get("name") or shape)
            button.show(active)
        label = settings.get("name") or shape
        set_options(self.title, text=label)
        set_options(self.kind_label, text=f"{fx.KIND_LABEL[kind].upper()} EFFECT · "
                                          + (f"FX {layer.id:02} LIVE" if layer else "DRAFT"))
        set_options(self.params_tag, text=label.upper()[:22])
        names = self.preview_names(layer)
        ids = self.short_ids()
        rate = float(settings.get("rate", .5))
        shown = [ids.get(n, n[:10]) for n in names]
        where = self.target_var.get()
        where = where[7:] if where.startswith("Group: ") else ", ".join(shown[:4]) + ("…" if len(shown) > 4 else "")
        count = f"{len(names)} fixture{'s' if len(names) != 1 else ''}"
        set_options(self.target, text=self.fitting(self.target, f"Preview target: {where or 'none'}  /  {count}",
                                                   f"Preview target: {count}", count))
        set_options(self.loop_label, text=f"Loop duration: {1 / rate:.1f} s" if rate > 0 else "Rate 0: holds still")
        c = self.graph
        c.delete("all")
        w, h = max(240, c.winfo_width()), max(160, c.winfo_height())
        unit = ds.SYSTEM.scale
        small = str(ds.font("tag.plain"))
        left, right, top, bottom = round(54 * unit), w - round(26 * unit), round(18 * unit), h - round(32 * unit)
        self.plot = (left, right, top, bottom)
        for step in range(5):
            y = top + step / 4 * (bottom - top)
            c.create_line(left, y, right, y, fill=GRID)
        for half in range(int(WINDOW) * 2 + 1):
            x = left + half / 2 / WINDOW * (right - left)
            c.create_line(x, top, x, bottom, fill=GRID)
            if half % 2 == 0:
                c.create_text(x, bottom + round(16 * unit), text=f"{half // 2} s", fill=SOFT_TEXT, font=small)
        try:
            sample = fx.EffectLayer(id=0, **{k: v for k, v in settings.items() if k != "id"}).validate()
        except (TypeError, ValueError):
            return
        sample.shown = {}
        count = max(1, len(names))
        slots = fx.fixture_slots(count, sample.grouping)
        times = [i / 159 * WINDOW for i in range(160)]
        columns = max(2, right - left + 1)
        if kind == "movement":
            depth = sample.depth / 100 * 127
            mid, scale = (top + bottom) / 2, (bottom - top) / 2 / max(1.0, depth) * .92   # ±depth fills the plot
            c.create_text(left - 8, top, text=f"+{depth:.0f}", anchor="e", fill=SOFT_TEXT, font=small)
            c.create_text(left - 8, mid, text="0", anchor="e", fill=SOFT_TEXT, font=small)
            c.create_text(left - 8, bottom, text=f"−{depth:.0f}", anchor="e", fill=SOFT_TEXT, font=small)
            pan, tilt = [], []
            position, positions, group = slots[0]
            for column in range(columns):
                t = column / (columns - 1) * WINDOW
                dx, dy = fx.movement(sample, fx.local_phase(sample, t * sample.rate, position, positions, group),
                                     position, positions)
                pan.append(mid - dx * depth * scale)
                tilt.append(mid - dy * depth * scale)
            self.plotted = {"pan": pan, "tilt": tilt}          # what the graph shows, for checks
            self.curves = [ui_kit.curve_image(c, h, tilt, TILT, CANVAS, 2 * unit), ui_kit.curve_image(c, h, pan, PAN, CANVAS, 2 * unit)]
            for image, tag in zip(self.curves, ("tilt", "pan")):
                c.create_image(left, 0, image=image, anchor="nw", tags=(tag,))
            for mark, name in zip(self.legend_marks, ("Pan", "Tilt")):
                set_options(mark, text=f"  {name}")
                if not mark.winfo_manager():
                    mark.pack(side="left", padx=(0, 14))
            room = self.graph.winfo_width() - 150 * ds.SYSTEM.scale
            set_options(self.legend, text=self.fitting(self.legend, "Offset from the programmed position, first fixture",
                                                       "Offset, first fixture", "", room=room))
            return
        lanes = min(4, count)
        lane_h = (bottom - top) / lanes
        step = (right - left) / len(times)
        for lane in range(lanes):
            y0 = top + lane * lane_h + 3
            c.create_text(left - 8, y0 + lane_h / 2 - 3, text=(shown[lane] if lane < len(shown) else f"Fix {lane + 1}"),
                          anchor="e", fill=SOFT_TEXT, font=small)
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
        for mark in self.legend_marks:
            mark.pack_forget()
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
            frame.grid(row=index // 4, column=index % 4, sticky="nsew", padx=(0 if index % 4 == 0 else 14, 0),
                       pady=(0 if index < 4 else 14, 0))
            self.cards_frame.columnconfigure(index % 4, weight=1, uniform="fx")
            selected = layer_id == self.editing
            look = "Chosen" if selected else "Well"
            colour = {"Running": KIND_COLORS["intensity"], "Paused": "#e9ba73", "Bypassed": SOFT_TEXT, "Stopped": SOFT_TEXT}[status]
            set_options(frame, style=f"{look}.TFrame")
            for inner in (frame.text, buttons[0].master):
                set_options(inner, style=f"{look}Text.TFrame")
            set_options(crumb, text=f"FX {layer_id:02}", style=f"{look}Tag.TLabel", foreground=colour)
            set_options(title, text=label, style=f"{look}Name.TLabel")
            set_options(detail, text=f"{kind} · {('group ' + group) if group else f'{count} fixtures'} · {rate:g} Hz",
                        style=f"{look}Text.TLabel")
            set_options(state_label, text=status + (" · " + ", ".join(overlap) if overlap else ""),
                        foreground=colour, style=f"{look}Text.TLabel")
            start, pause, bypass_button = buttons
            set_options(start, text="■ Stop" if state != "stopped" else "▶ Start")
            set_options(pause, text="Resume" if state == "paused" else "Pause",
                        state="normal" if state != "stopped" else "disabled")
            set_options(bypass_button, text="Unbypass" if bypass else "Bypass")

    def make_card(self, layer_id):
        frame = ttk.Frame(self.cards_frame, style="Well.TFrame", padding=(12, 10))
        text = frame.text = ttk.Frame(frame, style="WellText.TFrame")
        text.pack(fill="x")
        crumb = ttk.Label(text, style="WellTag.TLabel")
        crumb.pack(anchor="w")
        title = ttk.Label(text, style="WellName.TLabel")
        title.pack(anchor="w", pady=(3, 0))
        detail = ttk.Label(text, style="WellText.TLabel")
        detail.pack(anchor="w", pady=(3, 0))
        state_label = ttk.Label(text, style="WellText.TLabel")
        state_label.pack(anchor="w")
        row = ttk.Frame(frame, style="WellText.TFrame")
        row.pack(fill="x", pady=(10, 0))
        buttons = []
        for caption, action in (("■ Stop", "start_stop"), ("Pause", "pause"), ("Bypass", "bypass")):
            button = ttk.Button(row, text=caption, width=0, style="Compact.TButton",
                                command=lambda a=action: self.layer_action(layer_id, a))
            button.pack(side="left", padx=(0, 6))
            buttons.append(button)
        ttk.Button(row, text="✕", width=0, style="Compact.TButton",
                   command=lambda: self.layer_action(layer_id, "remove")).pack(side="right")
        for widget in (frame, text, crumb, title, detail, state_label):
            widget.bind("<Button-1>", lambda _e: self.select_layer(layer_id))
        return frame, crumb, title, detail, state_label, tuple(buttons)
