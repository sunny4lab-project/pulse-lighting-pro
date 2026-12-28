"""Profile-aware fixture controls for the Fixtures workspace (Figma 48:906, "Fixture controls").

Every control writes through the shared programmer (``app.program_attributes``): its
permission check, movement limits, undo and the shared patch levels the output and the
Visualizer read. A control is enabled only when at least one selected fixture patches its
attribute; values shown are the first selected fixture's, marked "mixed" when they differ.
Gobo, shutter and prism positions use the fixture's documented ranges (optics mapping or the
imported channel chart); without them the control falls back to the plain 0–255 value.
"""
import colorsys
import math
import tkinter as tk
from widget_updates import LightSwatch, set_options
from tkinter import ttk

from enterprise_controls import AttributePanel, read_attribute
from enterprise_theme import ACCENT, CONTROL, PANEL, SUBTLE, TEXT

CARD = PANEL
WELL = "#0b141e"
RING = "#30485f"
DISABLED = "#4b5d6e"
SWATCHES = (("Cyan", "#55ebf0"), ("White", "#f1f4fb"), ("Blue", "#3d6ef0"),
            ("Purple", "#a45cf0"), ("Red", "#f05561"), ("Amber", "#f0b54f"))
TABS = ("Control", "Attributes", "DMX Map", "Macros", "Limits", "Advanced")
# Programmer macros (Macros tab): applied to the selection's patched attributes only.
MACROS = (("Open white", {"Dimmer": 255, "Red": 255, "Green": 255, "Blue": 255, "White": 255}),
          ("Full", {"Dimmer": 255}),
          ("Knockout", {"Dimmer": 0}),
          ("Home position", {"Pan": 32768, "Tilt": 32768}))
HELD = ("PanFine", "TiltFine", "DimmerFine")


def documented_ranges(app, name, attribute):
    """[(low, high, label)] for a fixture channel: the reviewed optics mapping first, then the
    ranges of the imported channel chart. Empty when nothing is documented."""
    optics = getattr(app, "stage_optics", {}).get(name, {})
    if optics.get(attribute):
        return [(low, high, str(value)) for low, high, value in optics[attribute]]
    fixture = app.patch.fixtures.get(name)
    record = getattr(app.patch, "rdm_fixtures", {}).get(name) or {}
    if fixture is None or attribute not in fixture.channels:
        return []
    return [tuple(entry) for entry in (record.get("ranges") or {}).get(str(fixture.channels[attribute]), [])]


def _value_of(app, names, attribute):
    """(value of the first fixture that has it, mixed?) or (None, False)."""
    values = [read_attribute(app.patch.levels[name], attribute) for name in names
              if attribute in app.patch.levels.get(name, {})]
    if not values:
        return None, False
    return values[0], len(set(values)) > 1


class Card(tk.Frame):
    """A titled control card. Disabled cards dim and say why."""

    def __init__(self, parent, title, attribute=None, stacked=False):
        super().__init__(parent, background=CARD, highlightthickness=1, highlightbackground="#1d3042",
                         padx=8, pady=8)
        self.attribute = attribute
        top = tk.Frame(self, background=CARD)
        top.pack(fill="x")
        self.title = tk.Label(top, text=title, background=CARD, foreground=TEXT, font=("Segoe UI", 10, "bold"))
        self.title.pack(side="top" if stacked else "left", anchor="w")
        self.value = tk.Label(top, background=CARD, foreground=ACCENT, font=("Segoe UI", 10, "bold"))
        self.value.pack(side="top" if stacked else "right", anchor="w" if stacked else "e")
        self.body = tk.Frame(self, background=CARD)
        self.body.pack(fill="both", expand=True, pady=(6, 0))
        self.enabled = True

    def set_enabled(self, enabled, reason="Not in selection"):
        if enabled == self.enabled and (enabled or self.value.cget("text") == reason):
            return
        self.enabled = enabled
        set_options(self.title, foreground=TEXT if enabled else DISABLED)
        if not enabled:
            set_options(self.value, text=reason, foreground=DISABLED, font=("Segoe UI", 8))
        else:
            set_options(self.value, foreground=ACCENT, font=("Segoe UI", 10, "bold"))
        for widget in self.walk(self.body):
            state = ("readonly" if isinstance(widget, ttk.Combobox) else "normal") if enabled else "disabled"
            try:
                set_options(widget, state=state)
            except tk.TclError:
                pass

    def walk(self, widget):
        for child in widget.winfo_children():
            yield child
            yield from self.walk(child)

    def show(self, text):
        if self.enabled and self.value.cget("text") != text:
            set_options(self.value, text=text)


class Slider(Card):
    """A horizontal 0–255 attribute slider that commits on release or keyboard steps."""

    def __init__(self, parent, title, attribute, controls, unit="%"):
        super().__init__(parent, title, attribute)
        self.controls, self.unit = controls, unit
        self.variable = tk.DoubleVar(self, 0)
        self.scale = ttk.Scale(self.body, from_=0, to=255, variable=self.variable,
                               command=lambda _: self.show(self.text(self.variable.get())))
        self.scale.pack(fill="x")
        self.scale.bind("<ButtonRelease-1>", lambda _: self.commit())
        for key in ("<Left>", "<Right>", "<Up>", "<Down>"):
            self.scale.bind(key, lambda _: self.after_idle(self.commit), add="+")

    def text(self, value):
        return f"{round(value / 255 * 100)}%"

    def commit(self):
        if self.enabled:
            self.controls.program({self.attribute: round(self.variable.get())})

    def update_from(self, value, mixed):
        if value is not None:
            self.variable.set(value)
            self.show(self.text(value) + (" · mixed" if mixed else ""))


class FixtureControls(ttk.Frame):
    def fit_tabs(self, event):
        """Six tabs on one row when their captions fit, else two rows of three (1280 px windows),
        so no caption is cut."""
        buttons = list(self.tab_buttons.values())
        need = sum(b.winfo_reqwidth() for b in buttons) + 6 * len(buttons)      # as wide as each caption
        columns = len(buttons) if event.width >= need else 3
        if getattr(self, "_tab_columns", None) == columns:
            return
        self._tab_columns = columns
        for index, button in enumerate(buttons):
            button.grid_configure(row=index // columns, column=index % columns, pady=(0, 4 if columns < 6 else 0))
        for index in range(len(buttons)):
            self.tab_bar.columnconfigure(index, weight=1 if index < columns else 0,
                                         uniform="tab" if index < columns < 6 else "")

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.tab_buttons = {}
        self.compact = self.stacked = False
        self.gobo_note = None
        bar = self.tab_bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 8))
        for index, name in enumerate(TABS):
            button = ttk.Button(bar, text=name, style="Compact.TButton", width=0, command=lambda n=name: self.show_tab(n))
            button.grid(row=0, column=index, sticky="ew", padx=(0, 6))
            bar.columnconfigure(index, weight=1)
            self.tab_buttons[name] = button
        bar.bind("<Configure>", self.fit_tabs, add="+")
        self.pages = {name: ttk.Frame(self) for name in TABS}
        self.cards = {}
        self.build_control(self.pages["Control"])
        self.attributes = AttributePanel(self.pages["Attributes"], app)
        self.attributes.pack(fill="x")
        self.build_map(self.pages["DMX Map"])
        self.limits = ttk.Label(self.pages["Limits"], justify="left", style="Muted.TLabel")
        self.limits.pack(anchor="w")
        self.build_macros(self.pages["Macros"])
        self.build_advanced(self.pages["Advanced"])
        self.tab = None
        self.show_tab("Control")

    # -- shared programmer -------------------------------------------------------------------
    def names(self):
        app = self.app
        return list(app.programmer_targets()) if app.programmer_selected.get() else []

    def program(self, values):
        if self.names():
            self.app.program_attributes(values)

    def program_colour(self, rgb):
        if self.names():
            self.app.program_colour(rgb)

    def mixing(self):
        return self.app.color_mixing.get() if hasattr(self.app, "color_mixing") else "Automatic"

    def colour_now(self, names):
        """What the picker shows: red, green and blue, with the other lamps of a light whose colours are mixed."""
        import color_mix
        levels = self.app.patch.levels
        mixed = [levels[n] for n in names if color_mix.mixes(levels[n], self.mixing())]
        if not mixed:
            return tuple(_value_of(self.app, names, key)[0] for key in ("Red", "Green", "Blue"))
        shown = {color_mix.seen(levels[n]) for n in names if color_mix.can(levels[n], self.mixing())}
        return shown.pop() if len(shown) == 1 else (None, None, None)

    # -- layout ------------------------------------------------------------------------------
    def show_tab(self, name):
        if self.tab == name:
            return
        if self.tab:
            self.pages[self.tab].pack_forget()
        self.tab = name
        self.pages[name].pack(fill="both", expand=True)
        for key, button in self.tab_buttons.items():
            set_options(button, style="Active.Compact.TButton" if key == name else "Compact.TButton")
        self.refresh()

    def build_control(self, page):
        for column in range(6):
            page.columnconfigure(column, weight=1, uniform="control")
        # Row 1: intensity, pan/tilt, colour (Figma proportions 1 : 2.6 : 2.4).
        row = self.top_row = ttk.Frame(page)
        row.grid(row=0, column=0, columnspan=6, sticky="nsew")
        row.columnconfigure(0, weight=10, uniform="top")
        row.columnconfigure(1, weight=26, uniform="top")
        row.columnconfigure(2, weight=24, uniform="top")
        intensity = self.cards["Dimmer"] = Card(row, "Intensity", "Dimmer", stacked=True)
        intensity.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.fader = tk.Canvas(intensity.body, width=46, height=96, background=CARD, highlightthickness=0,
                               takefocus=True)
        self.fader.pack(fill="both", expand=True)
        self.fader.bind("<Configure>", lambda _: self.draw_fader())
        self.fader.bind("<Button-1>", self.fader_pointer)
        self.fader.bind("<B1-Motion>", self.fader_pointer)
        self.fader.bind("<ButtonRelease-1>", lambda _: self.fader_commit())
        self.fader.bind("<Up>", lambda _: self.fader_step(13))
        self.fader.bind("<Down>", lambda _: self.fader_step(-13))
        self.fader_value = None
        self.fader_pending = None

        position = self.cards["Pan"] = Card(row, "Pan / Tilt", "Pan")
        position.grid(row=0, column=1, sticky="nsew", padx=(0, 6))
        position.body.columnconfigure(0, weight=1)
        self.pad = tk.Canvas(position.body, height=104, background=WELL, highlightthickness=0, takefocus=True)
        self.pad.grid(row=0, column=0, rowspan=3, sticky="nsew", padx=(0, 8))
        self.pad.bind("<Configure>", lambda _: self.draw_pad())
        self.pad.bind("<Button-1>", self.pad_pointer)
        self.pad.bind("<B1-Motion>", self.pad_pointer)
        self.pad.bind("<ButtonRelease-1>", lambda _: self.pad_commit())
        self.pad_values = (None, None)
        self.pad_pending = None
        self.readouts = {}
        self.readout_boxes = []
        for index, axis in enumerate(("Pan", "Tilt")):
            box = tk.Frame(position.body, background=WELL, padx=8, pady=3)
            self.readout_boxes.append(box)
            box.grid(row=index, column=1, sticky="ew", pady=(0, 4))
            tk.Label(box, text=axis, background=WELL, foreground=SUBTLE, font=("Segoe UI", 7)).pack(anchor="w")
            self.readouts[axis] = tk.Label(box, text="—", width=7, anchor="w", background=WELL, foreground=TEXT,
                                           font=("Segoe UI", 10, "bold"))
            self.readouts[axis].pack(anchor="w")
        ttk.Button(position.body, text="⊙ Center", style="Compact.TButton",
                   command=lambda: self.program({"Pan": 32768, "Tilt": 32768})).grid(row=2, column=1, sticky="ew")

        color = self.cards["Red"] = Card(row, "Color", "Red")
        color.grid(row=0, column=2, sticky="nsew")
        self.wheel_size = 96
        self.wheel = tk.Canvas(color.body, width=self.wheel_size, height=self.wheel_size, background=CARD,
                               highlightthickness=0)
        self.wheel.pack(side="left")
        self.wheel_image = self.paint_wheel(self.wheel_size)      # corners stay clear: any theme shows through
        self.wheel.create_image(0, 0, image=self.wheel_image, anchor="nw")
        self.wheel_marker = self.wheel.create_oval(0, 0, 0, 0, outline="white", width=2)
        self.wheel.bind("<Button-1>", self.wheel_pick)
        swatches = tk.Frame(color.body, background=CARD)
        swatches.pack(side="left", padx=(10, 0))
        self.swatch_buttons = []
        for index, (label, value) in enumerate(SWATCHES):
            swatch = LightSwatch(swatches, value, lambda v=value: self.program_colour(tuple(self.rgb(v).values())), width=3, height=1,
                                 highlightthickness=1, highlightbackground=CARD)
            swatch.bind("<Enter>", lambda _event, s=swatch: set_options(s, highlightbackground=ACCENT))
            swatch.bind("<Leave>", lambda _event, s=swatch: set_options(s, highlightbackground=CARD))
            self.swatch_buttons.append(swatch)
            swatch.grid(row=index // 2, column=index % 2, padx=2, pady=2)
        self.color_name = tk.Label(swatches, background=CARD, foreground=ACCENT, font=("Segoe UI", 8))
        self.color_name.grid(row=3, column=0, columnspan=2, sticky="w")

        # Row 2: beam, focus, zoom.
        for index, (title, attribute) in enumerate((("Beam", "Beam"), ("Focus", "Focus"), ("Zoom", "Zoom"))):
            card = self.cards[attribute] = Slider(page, title, attribute, self)
            card.grid(row=1, column=index * 2, columnspan=2, sticky="nsew", pady=(6, 0),
                      padx=(0, 6 if index < 2 else 0))
        # Row 3: gobo and prism.
        gobo = self.cards["Gobo"] = Card(page, "Gobo", "Gobo")
        gobo.grid(row=2, column=0, columnspan=4, sticky="nsew", pady=(6, 0), padx=(0, 6))
        self.gobo_slots = tk.Frame(gobo.body, background=CARD)
        self.gobo_slots.pack(fill="x")
        self.gobo_signature = None
        self.gobo_scale = None
        prism = self.cards["Prism"] = Slider(page, "Prism", "Prism", self)
        prism.grid(row=2, column=4, columnspan=2, sticky="nsew", pady=(6, 0))
        # Row 4: frost, iris, shutter.
        frost = self.cards["Frost"] = Card(page, "Frost", "Frost")
        frost.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(6, 0), padx=(0, 6))
        self.frost = ttk.Button(frost.body, text="● Off", style="Compact.TButton", command=self.toggle_frost)
        self.frost.pack(anchor="w")
        iris = self.cards["Iris"] = Slider(page, "Iris", "Iris", self)
        iris.grid(row=3, column=2, columnspan=2, sticky="nsew", pady=(6, 0), padx=(0, 6))
        shutter = self.cards["Shutter"] = Card(page, "Shutter", "Shutter")
        shutter.grid(row=3, column=4, columnspan=2, sticky="nsew", pady=(6, 0))
        self.shutter = ttk.Combobox(shutter.body, state="readonly", width=12)
        self.shutter.bind("<<ComboboxSelected>>", lambda _: self.choose_shutter())
        self.shutter_value = tk.DoubleVar(self, 0)
        self.shutter_scale = ttk.Scale(shutter.body, from_=0, to=255, variable=self.shutter_value)
        self.shutter_scale.bind("<ButtonRelease-1>",
                                lambda _: self.program({"Shutter": round(self.shutter_value.get())}))
        self.shutter_ranges = None

    def build_map(self, page):
        self.dmx = ttk.Treeview(page, columns=("slot", "value", "percent"), show="tree headings", height=12)
        for column, title, width in (("#0", "Attribute", 130), ("slot", "DMX slot", 80),
                                     ("value", "Value", 70), ("percent", "Level", 70)):
            self.dmx.heading(column, text=title)
            self.dmx.column(column, width=width, anchor="w" if column == "#0" else "e")
        self.dmx.pack(fill="both", expand=True)
        self.map_note = ttk.Label(page, style="Muted.TLabel")
        self.map_note.pack(anchor="w", pady=(4, 0))

    # -- macros ----------------------------------------------------------------------------------
    def build_macros(self, page):
        ttk.Label(page, text="PROGRAMMER MACROS", style="Muted.TLabel").pack(anchor="w")
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(4, 10))
        self.macro_buttons = {}
        for index, (label, values) in enumerate(MACROS):
            button = ttk.Button(row, text=label, style="Compact.TButton",
                                command=lambda v=values: self.run_macro(v))
            button.grid(row=0, column=index, sticky="ew", padx=(0, 6))
            row.columnconfigure(index, weight=1, uniform="macro")
            self.macro_buttons[label] = button
        ttk.Label(page, text="FIXTURE CHANNELS PULSE HOLDS AT THEIR SAFE VALUE", style="Muted.TLabel").pack(
            anchor="w")
        self.held = ttk.Treeview(page, columns=("slot", "documented"), show="tree headings", height=8)
        for column, title, width in (("#0", "Channel", 150), ("slot", "Ch", 50), ("documented", "Documented", 320)):
            self.held.heading(column, text=title)
            self.held.column(column, width=width, anchor="e" if column == "slot" else "w")
        self.held.pack(fill="both", expand=True, pady=(4, 4))
        ttk.Label(page, style="Muted.TLabel", wraplength=520, justify="left",
                  text="Fixture macros, built-in effects and reset commands are never sent by Pulse. Trigger them "
                       "from the fixture's own menu, or review them for output in Installation Output.").pack(
            anchor="w")

    def run_macro(self, values):
        names = self.names()
        supported = set().union(*(self.app.patch.fixtures[n].channels for n in names)) if names else set()
        chosen = {key: value for key, value in values.items() if key in supported}
        if chosen:
            self.program(chosen)

    def refresh_macros(self, names):
        supported = set().union(*(self.app.patch.fixtures[n].channels for n in names)) if names else set()
        for label, values in MACROS:
            set_options(self.macro_buttons[label], state="normal" if supported & values.keys() else "disabled")
        rows = []
        if names:
            from commissioning import MANUAL_ATTRIBUTES
            name = names[0]
            fixture = self.app.patch.fixtures[name]
            for channel, offset in sorted(fixture.channels.items(), key=lambda item: item[1]):
                if channel in MANUAL_ATTRIBUTES or channel in HELD or channel == "Strobe":
                    continue
                ranges = documented_ranges(self.app, name, channel)
                rows.append((channel, offset, " · ".join(f"{lo}–{hi} {label}" for lo, hi, label in ranges[:4])
                             or "not documented"))
        current = [(self.held.item(i, "text"), *map(str, self.held.item(i, "values"))) for i in self.held.get_children()]
        if [tuple(map(str, row)) for row in rows] != current:
            self.held.delete(*self.held.get_children())
            for channel, *values in rows:
                self.held.insert("", "end", text=channel, values=values)

    # -- advanced: stage mounting and pan/tilt calibration ----------------------------------------
    def build_advanced(self, page):
        ttk.Label(page, style="Muted.TLabel", wraplength=520, justify="left",
                  text="Mounting and pan/tilt calibration place the selected fixtures for the Visualizer and "
                       "aim position presets. Take the angles from the fixture manual.").pack(anchor="w")
        grid = ttk.Frame(page)
        grid.pack(fill="x", pady=(8, 0))
        self.advanced = {}
        fields = (("Height (m)", "height"), ("Yaw (°)", "yaw"), ("Mounting", "kind"),
                  ("Pan start (°)", "pan_start"), ("Pan end (°)", "pan_end"),
                  ("Tilt start (°)", "tilt_start"), ("Tilt end (°)", "tilt_end"))
        places = {"height": (0, 0), "yaw": (0, 1), "kind": (0, 2), "pan_start": (1, 0), "pan_end": (1, 1),
                  "tilt_start": (2, 0), "tilt_end": (2, 1)}
        for label, key in fields:
            row, column = places[key]
            ttk.Label(grid, text=label, style="Muted.TLabel").grid(row=row * 2, column=column, sticky="w",
                                                                    padx=(0, 8))
            variable = tk.StringVar(self)
            widget = (ttk.Combobox(grid, textvariable=variable, state="readonly",
                                   values=("Truss", "Ceiling", "Floor", "Wall"))
                      if key == "kind" else ttk.Entry(grid, textvariable=variable, width=10))
            widget.grid(row=row * 2 + 1, column=column, sticky="ew", padx=(0, 8), pady=(0, 6))
            grid.columnconfigure(column, weight=1, uniform="advanced")
            self.advanced[key] = variable
        self.advanced_apply = ttk.Button(page, text="Apply to selected fixtures", style="Compact.TButton",
                                         command=self.apply_advanced)
        self.advanced_apply.pack(anchor="w", pady=(4, 0))
        self.advanced_status = ttk.Label(page, style="Muted.TLabel", wraplength=520, justify="left")
        self.advanced_status.pack(anchor="w", pady=(6, 0))
        self.advanced_for = None

    def apply_advanced(self):
        """Mounting and calibration for every selected fixture (calibration only where it has pan/tilt)."""
        from stage_layout import mounting
        from virtual_beams import calibration
        app, names = self.app, self.names()
        if not names or not app.command_allowed("patch"):
            return
        values = {key: variable.get().strip() for key, variable in self.advanced.items()}
        try:
            mount = mounting(values["height"], values["yaw"], values["kind"], app.stage_dims[2])
            angles = None
            if any(values[key] for key in ("pan_start", "pan_end", "tilt_start", "tilt_end")):
                angles = calibration(values["pan_start"], values["pan_end"], values["tilt_start"], values["tilt_end"])
                if angles[0] == angles[1] or angles[2] == angles[3]:
                    raise ValueError("Pan and tilt each need two different angles")
        except (ValueError, TypeError) as exc:
            set_options(self.advanced_status, text=str(exc) or "Enter numbers for height and angles.")
            return
        movers = [n for n in names if {"Pan", "Tilt"} <= app.patch.fixtures[n].channels.keys()]
        for name in names:
            app.mounts[name] = mount
        if angles is not None:
            for name in movers:
                app.stage_calibrations[name] = angles
        if hasattr(app, "stage_render_key"):
            app.stage_render_key = None
        note = f"Mounting set on {len(names)} fixture{'s' if len(names) != 1 else ''}"
        if angles is not None:
            note += f"; calibration on {len(movers)} moving fixture{'s' if len(movers) != 1 else ''}"
        set_options(self.advanced_status, text=note + ".")
        self.advanced_for = None
        app.refresh_table()

    def refresh_advanced(self, names):
        if not names:
            set_options(self.advanced_apply, state="disabled")
            return
        set_options(self.advanced_apply, state="normal")
        primary = names[0]
        if self.advanced_for == primary:
            return
        self.advanced_for = primary
        height, yaw, kind = getattr(self.app, "mounts", {}).get(primary, ("", "", "Truss"))
        angles = getattr(self.app, "stage_calibrations", {}).get(primary, ("", "", "", ""))
        for key, value in zip(("height", "yaw", "kind", "pan_start", "pan_end", "tilt_start", "tilt_end"),
                              (height, yaw, kind, *angles)):
            self.advanced[key].set("" if value == "" else (f"{value:g}" if isinstance(value, float) else str(value)))
        missing = [label for label, present in (("mounting", primary in getattr(self.app, "mounts", {})),
                                                ("calibration", primary in getattr(self.app, "stage_calibrations", {})))
                   if not present]
        set_options(self.advanced_status, text=f"{primary}: no {' or '.join(missing)} set yet." if missing
                                       else f"Showing {primary}. Apply writes these to all {len(names)} selected.")

    # -- intensity -----------------------------------------------------------------------------
    def fader_pointer(self, event):
        if not self.cards["Dimmer"].enabled:
            return
        self.fader.focus_set()
        height = max(1, self.fader.winfo_height() - 16)
        self.fader_pending = round(255 * min(1, max(0, 1 - (event.y - 8) / height)))
        self.draw_fader()

    def fader_commit(self):
        if self.fader_pending is not None:
            value, self.fader_pending = self.fader_pending, None
            self.program({"Dimmer": value})

    def fader_step(self, delta):
        if self.fader_value is not None and self.cards["Dimmer"].enabled:
            self.program({"Dimmer": max(0, min(255, self.fader_value + delta))})
        return "break"

    def draw_fader(self):
        c = self.fader
        c.delete("all")
        w, h = c.winfo_width() or 46, c.winfo_height() or 104
        value = self.fader_pending if self.fader_pending is not None else self.fader_value
        x = w / 2
        c.create_rectangle(x - 9, 8, x + 9, h - 8, fill=WELL, outline=RING)
        if value is not None:
            y = 8 + (1 - value / 255) * (h - 16)
            c.create_rectangle(x - 2, y, x + 2, h - 10, fill=ACCENT, outline="")
            c.create_rectangle(x - 13, y - 5, x + 13, y + 5, fill="#dfe7ee", outline=RING)
            self.cards["Dimmer"].show(f"{round(value / 255 * 100)}%")

    # -- pan / tilt ----------------------------------------------------------------------------
    def degrees(self, name, axis, value):
        calibration = getattr(self.app, "stage_calibrations", {}).get(name)
        if calibration is None or value is None:
            return None
        start, end = calibration[:2] if axis == "Pan" else calibration[2:]
        return start + (end - start) * value / 65535

    def pad_pointer(self, event):
        if None in self.pad_values or not self.cards["Pan"].enabled:
            return
        self.pad.focus_set()
        w, h = max(1, self.pad.winfo_width() - 16), max(1, self.pad.winfo_height() - 16)
        self.pad_pending = tuple(round(65535 * min(1, max(0, f))) for f in ((event.x - 8) / w, 1 - (event.y - 8) / h))
        self.draw_pad()

    def pad_commit(self):
        if self.pad_pending is not None:
            (pan, tilt), self.pad_pending = self.pad_pending, None
            self.program({"Pan": pan, "Tilt": tilt})

    def draw_pad(self):
        c = self.pad
        w, h = c.winfo_width(), c.winfo_height()
        c.delete("all")
        for i in range(1, 6):
            c.create_line(8 + (w - 16) * i / 6, 8, 8 + (w - 16) * i / 6, h - 8, fill="#16283a")
            c.create_line(8, 8 + (h - 16) * i / 6, w - 8, 8 + (h - 16) * i / 6, fill="#16283a")
        c.create_line(8, h / 2, w - 8, h / 2, fill=RING)
        c.create_line(w / 2, 8, w / 2, h - 8, fill=RING)
        pan, tilt = self.pad_pending if self.pad_pending is not None else self.pad_values
        if pan is not None and tilt is not None:
            x, y = 8 + pan / 65535 * (w - 16), 8 + (1 - tilt / 65535) * (h - 16)
            c.create_oval(x - 8, y - 8, x + 8, y + 8, outline=ACCENT, width=2)
            c.create_oval(x - 4, y - 4, x + 4, y + 4, fill=ACCENT, outline="")

    # -- colour --------------------------------------------------------------------------------
    @staticmethod
    def rgb(value):
        return {key: int(value[i:i + 2], 16) for key, i in zip(("Red", "Green", "Blue"), (1, 3, 5))}

    def paint_wheel(self, size):
        image = tk.PhotoImage(master=self, width=size, height=size)
        radius = size / 2 - 1
        rows, clear = [], []
        for y in range(size):
            row = []
            for x in range(size):
                dx, dy = x - size / 2, y - size / 2
                distance = math.hypot(dx, dy)
                if distance > radius:
                    row.append("#000000")
                    clear.append((x, y))
                    continue
                hue = (math.atan2(dy, dx) / math.tau) % 1
                r, g, b = colorsys.hsv_to_rgb(hue, distance / radius, 1)
                row.append("#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255)))
            rows.append("{" + " ".join(row) + "}")
        image.put(" ".join(rows))
        for x, y in clear:
            image.transparency_set(x, y, True) if hasattr(image, "transparency_set") else \
                image.tk.call(image, "transparency", "set", x, y, 1)
        return image

    def wheel_pick(self, event):
        if not self.cards["Red"].enabled:
            return
        size = self.wheel_size
        dx, dy = event.x - size / 2, event.y - size / 2
        saturation = min(1, math.hypot(dx, dy) / (size / 2 - 1))
        hue = (math.atan2(dy, dx) / math.tau) % 1
        r, g, b = colorsys.hsv_to_rgb(hue, saturation, 1)
        self.program_colour((round(r * 255), round(g * 255), round(b * 255)))

    def show_color(self, rgb):
        if None in rgb:
            if any(self.wheel.coords(self.wheel_marker)):
                self.wheel.coords(self.wheel_marker, 0, 0, 0, 0)
            set_options(self.color_name, text="")
            return
        hue, saturation, value = colorsys.rgb_to_hsv(*(part / 255 for part in rgb))
        radius = (self.wheel_size / 2 - 1) * saturation
        x = self.wheel_size / 2 + math.cos(hue * math.tau) * radius
        y = self.wheel_size / 2 + math.sin(hue * math.tau) * radius
        marker = [round(v, 1) for v in (x - 6, y - 6, x + 6, y + 6)]
        if [round(v, 1) for v in self.wheel.coords(self.wheel_marker)] != marker:
            self.wheel.coords(self.wheel_marker, *marker)
        nearest = min(SWATCHES, key=lambda item: sum((a - b) ** 2 for a, b in
                                                      zip(rgb, self.rgb(item[1]).values())))
        set_options(self.color_name, text=nearest[0])
        self.cards["Red"].show(f"R{rgb[0]} G{rgb[1]} B{rgb[2]}")

    # -- gobo, frost, shutter ------------------------------------------------------------------
    def build_gobo(self, ranges):
        for child in self.gobo_slots.winfo_children():
            child.destroy()
        self.gobo_scale = None
        if ranges:
            for index, (low, high, label) in enumerate(ranges[:9]):
                button = ttk.Button(self.gobo_slots, text=str(index + 1), width=3, style="Compact.TButton",
                                    command=lambda value=low: self.program({"Gobo": value}))
                button.grid(row=0, column=index, padx=(0, 4))
                button.range = (low, high, label)
        else:
            variable = tk.DoubleVar(self, 0)
            scale = ttk.Scale(self.gobo_slots, from_=0, to=255, variable=variable)
            scale.pack(fill="x")
            scale.bind("<ButtonRelease-1>", lambda _: self.program({"Gobo": round(variable.get())}))
            self.gobo_note = ttk.Label(self.gobo_slots, style="Muted.TLabel",
                                       text="Slots not documented for this fixture: exact value 0–255")
            self.gobo_scale = variable
        self.place_gobo_note()

    def place_gobo_note(self):
        note = self.gobo_note
        if note is not None and not note.winfo_exists():
            note = self.gobo_note = None
        undocumented = note is not None
        set_options(self.cards["Gobo"].title, text="Gobo · raw 0–255" if undocumented and self.compact else "Gobo")
        if note is None:
            return
        if self.compact:
            note.pack_forget()
        else:
            note.pack(anchor="w")

    def stack_top(self, width):
        """Colour goes under intensity and pan/tilt while the pane is too narrow for the three side by side
        (1280 x 720 at 125 %), where the pan/tilt pad shrank to a sliver and swatches were cut. The page calls
        this with the pane's width, and only while it is shown: a hidden pane follows its content's width, so
        the two layouts replaced each other for ever and froze the console (with fixtures selected)."""
        import design_system as ds
        stacked = 1 < width < 440 * ds.SYSTEM.scale
        if width <= 1 or stacked == self.stacked:
            return
        self.stacked = stacked
        self.top_row.columnconfigure(2, weight=0 if stacked else 24, uniform="" if stacked else "top")
        self.cards["Pan"].grid_configure(padx=(0, 0 if stacked else 6))
        self.cards["Red"].grid_configure(row=1 if stacked else 0, column=0 if stacked else 2,
                                         columnspan=2 if stacked else 1, pady=(6 if stacked else 0, 0))
        self.arrange_swatches()

    def arrange_swatches(self):
        columns = 6 if self.stacked else 3 if self.compact else 2
        for index, button in enumerate(self.swatch_buttons):
            set_options(button, width=2 if self.compact or self.stacked else 3)
            button.grid_configure(row=index // columns, column=index % columns)
        self.color_name.grid_configure(row=3, column=0, columnspan=columns)

    def set_compact(self, compact):
        """Tighter spacing for short windows; every card and control stays."""
        if compact == self.compact:
            return
        self.compact = compact
        pad, gap, inner = (4, 3, 2) if compact else (8, 6, 6)
        self.tab_bar.pack_configure(pady=(0, 4 if compact else 8))
        for card in set(self.cards.values()):
            set_options(card, padx=pad, pady=pad)
            card.body.pack_configure(pady=(inner, 0))
            info = card.grid_info()
            if info and int(info.get("row", 0)) > 0:
                card.grid_configure(pady=(gap, 0))
        self.place_gobo_note()
        # Swatches 3 × 2 instead of 2 × 3 and slimmer pan/tilt readouts lower the top row.
        self.arrange_swatches()
        for box in self.readout_boxes:
            set_options(box, pady=1 if compact else 3)
            box.grid_configure(pady=(0, 2 if compact else 4))

    def toggle_frost(self):
        value, _mixed = _value_of(self.app, self.names(), "Frost")
        self.program({"Frost": 0 if value else 255})

    def choose_shutter(self):
        index = self.shutter.current()
        if self.shutter_ranges and 0 <= index < len(self.shutter_ranges):
            self.program({"Shutter": self.shutter_ranges[index][0]})

    # -- refresh -------------------------------------------------------------------------------
    def refresh(self):
        app = self.app
        names = self.names()
        supported = set().union(*(app.patch.fixtures[n].channels for n in names)) if names else set()
        for attribute, card in self.cards.items():
            needed = {"Pan", "Tilt"} if attribute == "Pan" else {"Red", "Green", "Blue"} if attribute == "Red" \
                else {attribute}
            usable = needed <= supported
            if attribute == "Red" and not usable:                   # white lights that go from cool to warm
                import color_mix
                usable = any(color_mix.can(app.patch.fixtures[n].channels, self.mixing()) for n in names)
            card.set_enabled(bool(names) and usable,
                             "Select fixtures" if not names else "Not in selection")
        if self.tab == "Attributes":
            self.attributes.refresh()
        elif self.tab == "DMX Map":
            self.refresh_map(names)
        elif self.tab == "Limits":
            self.refresh_limits(names)
        elif self.tab == "Macros":
            self.refresh_macros(names)
        elif self.tab == "Advanced":
            self.refresh_advanced(names)
        if self.tab != "Control" or not names:
            return
        primary = names[0]
        value, mixed = _value_of(app, names, "Dimmer")
        if value != self.fader_value:
            self.fader_value = value
            self.draw_fader()
        values = (_value_of(app, names, "Pan")[0], _value_of(app, names, "Tilt")[0])
        if values != self.pad_values:
            self.pad_values = values
            self.draw_pad()
        holder = next((n for n in names if "Pan" in app.patch.fixtures[n].channels), primary)
        for axis, value in zip(("Pan", "Tilt"), values):
            angle = self.degrees(holder, axis, value)
            text = "—" if value is None else (f"{angle:.1f}°" if angle is not None else f"{value / 655.35:.0f}%")
            if self.readouts[axis].cget("text") != text:
                set_options(self.readouts[axis], text=text)
        if self.cards["Pan"].enabled:
            calibrated = holder in getattr(app, "stage_calibrations", {})
            self.cards["Pan"].show("" if calibrated else "%")
        self.show_color(self.colour_now(names))
        for attribute in ("Beam", "Focus", "Zoom", "Prism", "Iris"):
            if self.cards[attribute].enabled:
                self.cards[attribute].update_from(*_value_of(app, names, attribute))
        if self.cards["Gobo"].enabled:
            holder = next(n for n in names if "Gobo" in app.patch.fixtures[n].channels)
            ranges = documented_ranges(app, holder, "Gobo")
            signature = (holder, tuple(ranges))
            if signature != self.gobo_signature:
                self.gobo_signature = signature
                self.build_gobo(ranges)
            value, mixed = _value_of(app, names, "Gobo")
            for button in self.gobo_slots.winfo_children():
                if hasattr(button, "range"):
                    low, high, _label = button.range
                    set_options(button, style="Active.Compact.TButton" if low <= value <= high else "Compact.TButton")
            current = next((b.range[2] for b in self.gobo_slots.winfo_children()
                            if hasattr(b, "range") and b.range[0] <= value <= b.range[1]), None)
            if self.gobo_scale is not None:
                self.gobo_scale.set(value)
            self.cards["Gobo"].show((current or str(value)) + (" · mixed" if mixed else ""))
        if self.cards["Frost"].enabled:
            value, _mixed = _value_of(app, names, "Frost")
            set_options(self.frost, text="● On" if value else "● Off")
            self.cards["Frost"].show(f"{round(value / 255 * 100)}%")
        if self.cards["Shutter"].enabled:
            holder = next(n for n in names if "Shutter" in app.patch.fixtures[n].channels)
            ranges = documented_ranges(app, holder, "Shutter")
            value, _mixed = _value_of(app, names, "Shutter")
            if ranges != self.shutter_ranges:
                self.shutter_ranges = ranges
                self.shutter.pack_forget()
                self.shutter_scale.pack_forget()
                if ranges:
                    set_options(self.shutter, values=[f"{label} ({low}–{high})" for low, high, label in ranges])
                    self.shutter.pack(fill="x")
                else:
                    self.shutter_scale.pack(fill="x")
            if ranges:
                index = next((i for i, (low, high, _l) in enumerate(ranges) if low <= value <= high), -1)
                if index >= 0 and self.shutter.current() != index:
                    self.shutter.current(index)
                label = ranges[index][2] if index >= 0 else str(value)
            else:
                self.shutter_value.set(value)
                label = str(value)
            self.cards["Shutter"].show(label)

    def refresh_map(self, names):
        rows = []
        if names:
            fixture = self.app.patch.fixtures[names[0]]
            levels = self.app.patch.levels[names[0]]
            for attribute, offset in sorted(fixture.channels.items(), key=lambda item: item[1]):
                value = levels[attribute]
                rows.append((attribute, f"{fixture.universe}.{fixture.address + offset - 1:03}" if offset else "calculated", value,
                             f"{round(value / 255 * 100)}%"))
        current = [(self.dmx.item(i, "text"), *self.dmx.item(i, "values")) for i in self.dmx.get_children()]
        if [tuple(map(str, row)) for row in rows] != [tuple(map(str, row)) for row in current]:
            self.dmx.delete(*self.dmx.get_children())
            for attribute, *values in rows:
                self.dmx.insert("", "end", text=attribute, values=values)
        set_options(self.map_note, text=f"{names[0]} · programmer levels (blackout and output review apply on "
                                     "output)" if names else "Select a fixture to see its DMX map.")

    def refresh_limits(self, names):
        from position_presets import limits_for
        if not names:
            set_options(self.limits, text="Select fixtures to see their movement limits.")
            return
        lines = []
        for name in names[:8]:
            if not {"Pan", "Tilt"} <= self.app.patch.fixtures[name].channels.keys():
                lines.append(f"{name}: no pan/tilt")
                continue
            limits = limits_for(self.app, name)
            reviewed = (getattr(self.app, "reviewed_ranges", None) or {}).get(name)
            lines.append(f"{name}: pan {limits['Pan'][0]}–{limits['Pan'][1]}, tilt {limits['Tilt'][0]}–"
                         f"{limits['Tilt'][1]} (16-bit)" + (" · from the output review" if reviewed else ""))
        if len(names) > 8:
            lines.append(f"… and {len(names) - 8} more")
        lines.append("\nPositions outside these limits are clamped by the programmer; position presets that "
                     "would leave them are not sent.")
        set_options(self.limits, text="\n".join(lines))
