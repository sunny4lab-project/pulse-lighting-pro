"""Live workspace: Performance Deck (Figma 80:1358 "E · Performance Deck / Live operator").

The page an operator runs a show from:

- Cue stack (left): the cues of the chosen stack with their fade times; the current cue is
  highlighted, the next one is marked. Clicking a cue jumps to it (the same path as Show Control).
- Main stage preview (right): the simulated stage, drawn by the console's stage renderer, with
  Perspective / Top / Front and Fit stage. Below it the current and the next cue.
- Playback: PREVIOUS, GO · NEXT CUE, HOLD, STOP PLAYBACK, Release programmer, Cue stack settings.
- Quick looks: six one-touch looks applied through the programmer (so they are undoable, follow
  the operator's permissions and are released by "Clear look" or Release).
- A status line that says whether the preview or the physical output is being driven.

Every control calls the console's existing playback and programmer methods; nothing here touches
the output worker. Blackout, Output and Master stay in the persistent control bar above.
"""
import tkinter as tk
import tkinter.font as tkfont
import ui_kit
from widget_updates import set_options
from tkinter import ttk

import design_system as ds
from workspace_layout import FitScroll, M, ScrollList, card, font, label, menu_button, px, set_colours, set_text

# Figma 80:1358 geometry (px at 100 %): page padding 20, gaps 14, cue stack 472 wide, stage area
# 1010, transport 906 + 576, cue rows 75 high, GO 446 × 96.
PAD, GAP, INNER = 20, 14, 17
MIN_W, MIN_H = 600, 430          # below this the page scrolls rather than clipping controls
SHORT = 640                      # viewport height (Figma px) below which the deck tightens (1280 × 720)

VIEWS = (("3D", "Perspective"), ("Top", "Top"), ("Front", "Front"))

# Quick looks (Figma: Warm wash, Blue wash, White, Slow circle, Color chase, Clear look). Colour looks
# set intensity and colour on every fixture that has them; movement and colour effects run as effect
# layers named "Quick look · …" so Clear look removes exactly those.
QUICK_LOOKS = (
    ("Warm wash", {"Dimmer": 255, "Red": 255, "Green": 150, "Blue": 60, "White": 90}, None),
    ("Blue wash", {"Dimmer": 255, "Red": 0, "Green": 70, "Blue": 255, "White": 0}, None),
    ("White", {"Dimmer": 255, "Red": 255, "Green": 255, "Blue": 255, "White": 255}, None),
    ("Slow circle", {}, ("Circle", {"rate": .1, "depth": 25})),
    ("Color chase", {}, ("Color Chase", {"rate": .5, "depth": 100})),
    ("Clear look", None, None),
)
QUICK_PREFIX = "Quick look · "      # effect layers a quick look started (plain layers: shows stay compatible)


def fixtures_with(app, keys):
    levels = app.patch.levels
    return [name for name in app.patch.fixtures if any(key in levels.get(name, {}) for key in keys)]


def apply_quick_look(app, name):
    """Run one quick look. Returns a short status line (shown under the deck)."""
    look = next((entry for entry in QUICK_LOOKS if entry[0] == name), None)
    if look is None:
        raise KeyError(name)
    _name, values, effect = look
    if not app.command_allowed("play"):
        return "Quick looks need an operator who can run playback."
    if values is None:                                  # Clear look
        before = app.programmer_state()
        removed = [layer.id for layer in app.effects.layers if layer.name.startswith(QUICK_PREFIX)]
        for layer_id in removed:
            app.effects.remove(layer_id)
        if removed:
            app.history.record(before, app.programmer_state())
        released = app.release_overrides()
        return "Look cleared" if removed or released else "Nothing to clear"
    if effect is not None:
        shape, settings = effect
        keys = ("Pan", "Tilt") if shape == "Circle" else ("Red", "Green", "Blue")
        names = fixtures_with(app, keys)
        if not names:
            return f"No patched fixture can run {name.lower()}."
        before = app.programmer_state()
        for layer in [l for l in app.effects.layers if l.name.startswith(QUICK_PREFIX) and l.shape == shape]:
            app.effects.remove(layer.id)
        app.effects.add(shape, names, name=QUICK_PREFIX + name, **settings)
        app.history.record(before, app.programmer_state())
        return f"{name} running on {len(names)} fixture{'s' if len(names) != 1 else ''}"
    names = fixtures_with(app, values)
    if not names:
        return "No patched fixture has intensity or colour."
    app.program_attributes(values, names=names)
    return f"{name} on {len(names)} fixture{'s' if len(names) != 1 else ''}"


class PerformanceDeck:
    def __init__(self, page, app):
        self.app, self.page = app, page
        self.signature = self.row_signature = None
        self.short = self.wide = None
        self.rows = []
        layout = getattr(app, "operator_preferences", {}).get("live_layout", {})
        self.view = tk.StringVar(page, value=layout.get("view", "3D"))
        self.shown_panels = {key: layout.get(key, True) for key in ("preview", "looks", "cue_cards")}
        self.camera = None                      # None: the default audience view (Fit stage)
        self.message = ""
        self.scroll = FitScroll(page, min_width=MIN_W, min_height=MIN_H)
        self.scroll.shell.pack(fill="both", expand=True)
        self.scroll.shell.configure(highlightthickness=2, highlightbackground=M.bg, highlightcolor=M.bg)
        body = self.body = self.scroll.content
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        # ----- playback workspace: cue stack + preview -------------------------------------------
        top = self.top = tk.Frame(body, background=M.bg)
        top.grid(row=0, column=0, sticky="nsew")
        top._own_layout = True                  # adapt() picks the layout
        top.rowconfigure(0, weight=1)
        top.columnconfigure(1, weight=1)

        stack = self.stack_card = card(top)
        stack.grid(row=0, column=0, sticky="nsew")
        stack.columnconfigure(0, weight=1)
        stack.rowconfigure(1, weight=1)
        head = tk.Frame(stack, background=M.panel)
        head.grid(row=0, column=0, sticky="ew")
        self.stack_title = label(head, "Cue stack", role="subheading")
        self.stack_title.pack(side="left")
        self.stack_button = menu_button(head, "Select stack", self.stack_items)
        self.stack_button.pack(side="right")
        self.cue_list = ScrollList(stack, M.panel)
        self.cue_list.frame.grid(row=1, column=0, sticky="nsew")
        self.empty = label(self.cue_list.body, "No cues in this stack yet. Record cues in Program › Scenes.",
                           role="body", fg=M.muted, justify="left", wraplength=px(360))
        # the hint wraps to the stack's width (it was cut off at the card edge)
        self.cue_list.frame.bind("<Configure>", lambda e: set_options(self.empty, wraplength=max(px(160), e.width - px(24))),
                                 add="+")

        preview = self.preview_card = card(top)
        preview.grid(row=0, column=1, sticky="nsew")
        preview.columnconfigure(0, weight=1)
        preview.rowconfigure(1, weight=1)
        head = tk.Frame(preview, background=M.panel)
        head.grid(row=0, column=0, sticky="ew")
        self.preview_title = label(head, "Main stage preview", role="subheading")
        self.preview_title.pack(side="left")
        fit = ttk.Button(head, text="Fit stage", style="Bar.TButton", command=self.fit_stage)
        fit.pack(side="right")
        self.fit_button = fit
        self.view_button = menu_button(head, "Perspective", self.view_items)
        self.view_button.pack(side="right", padx=(0, px(10)))
        self.stage = tk.Canvas(preview, background="#0a1520", highlightthickness=0, borderwidth=0,
                               width=px(320), height=px(160))
        self.stage.grid(row=1, column=0, sticky="nsew")
        self.stage_tag = tk.Label(self.stage, font=font("secondary.bold"), background=M.raised,
                                  foreground=M.accent, padx=px(14), pady=px(6))
        self.stage_tag.place(x=0, y=0)
        app.deck_stage = self.stage
        self.paint_view()
        cues = tk.Frame(preview, background=M.panel)
        cues.grid(row=2, column=0, sticky="ew")
        cues.columnconfigure(0, weight=1, uniform="deck cues")
        cues.columnconfigure(1, weight=1, uniform="deck cues")
        self.current_box = card(cues, background=M.accent_soft, border=M.accent)
        self.current_box.grid(row=0, column=0, sticky="nsew")
        self.current_caption = label(self.current_box, role="label.bold", fg=M.accent)
        self.current_name = label(self.current_box, role="page")
        self.next_box = card(cues, border=M.warn)
        self.next_box.grid(row=0, column=1, sticky="nsew")
        self.next_caption = label(self.next_box, role="label.bold", fg=M.warn)
        self.next_name = label(self.next_box, role="page")
        for widget in (self.current_caption, self.current_name, self.next_caption, self.next_name):
            widget.pack(anchor="w")

        # ----- live transport: playback + quick looks --------------------------------------------
        transport = self.transport = tk.Frame(body, background=M.bg)
        transport.grid(row=1, column=0, sticky="ew")
        playback = self.playback_card = card(transport)
        playback_head = self.playback_head = tk.Frame(playback, background=M.panel)
        playback_head.grid(row=0, column=0, columnspan=3, sticky="ew")
        label(playback_head, "Playback", role="section").pack(side="left")
        # Cue progress, visible in every layout (the current / next cards fold away at 1280 x 720).
        self.countdown = label(playback_head, role="label.bold", fg=M.accent)
        self.countdown.pack(side="right")
        self.progress = tk.Canvas(playback, height=px(6), background=M.raised, highlightthickness=0, borderwidth=0)
        self.progress.grid(row=3, column=0, sticky="ew", pady=(px(10), 0))
        self.progress_bar = self.progress.create_rectangle(0, 0, 0, px(6), width=0, fill=M.accent)
        controls = tk.Frame(playback, background=M.panel)
        controls.grid(row=1, column=0, sticky="nsew")
        controls.columnconfigure(0, weight=184)
        controls.columnconfigure(1, weight=446)
        controls.columnconfigure(2, weight=220)
        self.previous_button = ttk.Button(controls, text="PREVIOUS", style="Deck.TButton",
                                          command=self.previous)
        self.go_button = ttk.Button(controls, text="GO  ·  NEXT CUE", style="Deck.Big.Go.TButton", command=self.go)
        self.hold_button = ttk.Button(controls, text="HOLD", style="Deck.TButton", command=self.hold)
        for column, button in enumerate((self.previous_button, self.go_button, self.hold_button)):
            button.grid(row=0, column=column, sticky="nsew")
        self.controls = controls
        controls._own_layout = True             # Previous, GO and HOLD always stay side by side
        actions = tk.Frame(playback, background=M.panel)
        actions.grid(row=2, column=0, sticky="ew")
        self.actions = actions
        self.stop_button = ttk.Button(actions, text="STOP PLAYBACK", style="Bar.TButton", command=self.stop)
        self.release_button = ttk.Button(actions, text="Release programmer", style="Bar.TButton",
                                         command=self.release)
        self.settings_button = ttk.Button(actions, text="Cue stack settings", style="Bar.TButton",
                                          command=lambda: app.select_workspace("Show Control"))
        for column, button in enumerate((self.stop_button, self.release_button, self.settings_button)):
            button.grid(row=0, column=column, sticky="nsew")
        playback.columnconfigure(0, weight=1)

        looks = self.looks_card = card(transport)
        looks.columnconfigure(0, weight=1)
        head = tk.Frame(looks, background=M.panel)
        head.grid(row=0, column=0, sticky="ew")
        self.access_title = label(head, "Quick looks", role="section")
        self.access_title.pack(side="left")
        self.looks_target = label(head, role="secondary", fg=M.accent)
        self.looks_target.pack(side="right")
        # Looks (the show's service template), group intensity and the show's presets, one tap each.
        switch = tk.Frame(head, background=M.panel)
        switch.pack(side="right", padx=(0, px(12)))
        self.access = "looks"
        self.access_buttons = {}
        for key, text in (("looks", "Looks"), ("groups", "Group levels"), ("presets", "Presets")):
            button = ttk.Button(switch, text=text, style="Seg.Bar.TButton", command=lambda k=key: self.show_access(k))
            button.pack(side="left", padx=(0, px(4)))
            self.access_buttons[key] = button
        grid = self.looks_grid = tk.Frame(looks, background=M.panel)
        grid.grid(row=1, column=0, sticky="nsew")
        self.groups_grid = tk.Frame(looks, background=M.panel)
        self.presets_grid = tk.Frame(looks, background=M.panel)
        self.look_buttons = {}
        self.group_rows = {}
        self.preset_buttons = {}
        self.looks = []
        self.build_looks()

        status = tk.Frame(body, background=M.bg)
        status.grid(row=2, column=0, sticky="ew")
        self.status_line = label(status, role="body.bold", fg=M.warn)
        self.status_line.pack(side="left")
        # Tempo: TAP sets the effect tempo from the operator's taps (two or more), BPM shows what runs.
        self.tap_button = ttk.Button(status, text="TAP", style="Seg.Bar.TButton", width=5, command=self.tap)
        self.tap_button.pack(side="right", padx=(px(8), 0))
        self.bpm_label = label(status, role="secondary.bold", fg=M.text)
        self.bpm_label.pack(side="right", padx=(px(8), 0))
        self.status_note = label(status, role="secondary", fg=M.muted)
        self.status_note.pack(side="right")
        self.status_below = tk.Frame(status, background=M.bg)       # the note's own line on a narrow page
        self.status = status

        self.wide = self.short = self.narrow = self.keys_first = None
        self.relayout()
        self.set_panels()
        self.scroll.canvas.bind("<Configure>", lambda _e: self.adapt(), add="+")
        ds.SYSTEM.listeners.append(lambda kind: self.relayout() if kind == "scale" else None)
        body.bind("<Configure>", lambda _e: self.adapt(), add="+")
        page.bind("<Map>", lambda _e: self.refresh(force=True), add="+")
        for sequence, command in (("<space>", self.go), ("<Return>", self.go)):
            self.go_button.bind(sequence, lambda _e, c=command: c() or "break")
        self.install_shortcuts()
        self.tick()

    # ----- keyboard (Live mode) -------------------------------------------------------------------
    SHORTCUTS = (("<space>", "go"), ("<Return>", "go"), ("<Right>", "go"), ("<Next>", "go"),
                 ("<Left>", "previous"), ("<Prior>", "previous"), ("<BackSpace>", "previous"),
                 ("<h>", "hold"), ("<H>", "hold"), ("<S>", "stop"), ("<r>", "release"), ("<R>", "release"),
                 ("<O>", "output_off"), ("<g>", "groups"), ("<l>", "looks"), ("<p>", "presets"),
                 ("<t>", "tap"), ("<T>", "tap"))

    def install_shortcuts(self):
        """Live keys: GO is Space, Enter, Right arrow or Page Down (a presentation clicker); Previous
        is Left, Page Up or Backspace; H hold / resume; Shift+S stop playback; R release programmer;
        1-9 and 0 the quick looks; T tap tempo; Shift+O Output OFF (never on); L / G / P quick-access tabs. Escape is
        Blackout everywhere and F11 fullscreen. Keys do nothing while typing in a field, on a focused
        button (Space presses that button), or outside Live."""
        root = self.page.winfo_toplevel()
        for sequence, action in self.SHORTCUTS:
            root.bind_all(sequence, lambda event, a=action: self.shortcut(event, a), add="+")
        for digit in "1234567890":
            root.bind_all(f"<Key-{digit}>", lambda event, d=digit: self.shortcut(event, f"look{d}"), add="+")

    def shortcut(self, event, action):
        widget = getattr(event, "widget", None)
        typing = (tk.Entry, ttk.Entry, tk.Text, tk.Spinbox, ttk.Spinbox, ttk.Combobox, tk.Listbox, ttk.Treeview)
        if isinstance(widget, typing):
            return None
        if action in ("go", "previous") and isinstance(widget, (ttk.Button, tk.Button)):
            return None                                  # the focused button takes Space itself (once)
        try:
            if self.app.current_mode() != "Live" or not self.page.winfo_viewable():
                return None
        except (tk.TclError, AttributeError):
            return None
        if widget is not None and str(widget.winfo_toplevel()) != str(self.page.winfo_toplevel()):
            return None                                  # a dialog has the keyboard
        if action.startswith("look") and action[4:].isdigit():
            index = (int(action[4:]) or 10) - 1
            if self.access == "looks" and 0 <= index < len(self.looks):
                self.quick_look(self.looks[index]["name"])
            return "break"
        if action in ("looks", "groups", "presets"):
            self.show_access(action)
            return "break"
        if action == "tap":
            return self.tap()
        if action == "output_off":
            live = getattr(self.app, "live_output", None)
            if live is not None and live.running:
                live.stop("Output off (Shift+O)")
                self.message = "Output OFF"
                self.refresh(force=True)
            return "break"
        if action == "go" and str(self.go_button.cget("state")) == "disabled":
            return "break"
        getattr(self, action)()
        return "break"

    # ----- quick access: looks, groups, presets ---------------------------------------------------
    def build_looks(self):
        """Quick looks come from the show's service template (show menu › Service template…)."""
        import service_template
        for widget in self.looks_grid.winfo_children():
            widget.destroy()
        self.look_buttons = {}
        self.looks = service_template.for_show(self.app)["looks"][:10]
        count = len(self.looks)
        # A short window (1280 x 720) has room for one row: every look sits side by side, names wrap.
        # Beside the playback keys, or with large text on a narrow page, it is two rows of five.
        if self.short:
            columns = max(1, count) if not (self.wide or self.narrow) or count <= 5 else (count + 1) // 2
        else:
            columns = 3 if count <= 9 else 4
        tight = "Row." if self.short else ""
        for index, look in enumerate(self.looks):
            key = f"{(index + 1) % 10}" if index < 10 else ""
            text = look["name"]
            if self.short and " " in text and len(text) > 8:
                words = text.split(" ")
                half = max(1, len(words) // 2)
                text = " ".join(words[:half]) + "\n" + " ".join(words[half:])
            button = ttk.Button(self.looks_grid, text=text, style=tight + "Look.TButton",
                                command=lambda n=look["name"]: self.quick_look(n))
            if self.short:
                button.configure(width=1)      # the grid shares the row; the button never asks for more
            gap = px(6 if self.short else 12)
            button.grid(row=index // columns, column=index % columns, sticky="nsew",
                        padx=(0 if index % columns == 0 else gap, 0), pady=(0 if index < columns else gap, 0))
            button.shortcut = key
            self.look_buttons[look["name"]] = button
        for column in range(10):
            self.looks_grid.columnconfigure(column, weight=1 if column < columns else 0, uniform="look" if column < columns else "")
        rows = (count + columns - 1) // columns
        for row in range(4):
            self.looks_grid.rowconfigure(row, minsize=px(46 if self.short else 56 if rows > 2 else 69) if row < rows else 0)

    def rebuild_looks(self):
        self.build_looks()
        self.wide = None
        self.adapt()
        self.signature = None
        self.refresh(force=True)

    def show_access(self, key):
        self.access = key
        for name, frame in (("looks", self.looks_grid), ("groups", self.groups_grid), ("presets", self.presets_grid)):
            if name == key:
                frame.grid(row=1, column=0, sticky="nsew")
            else:
                frame.grid_remove()
        for name, button in self.access_buttons.items():
            button.configure(style="Seg.Active.Bar.TButton" if name == key else "Seg.Bar.TButton")
        set_text(self.access_title, {"looks": "Quick looks", "groups": "Fixture groups", "presets": "Presets"}[key])
        if key == "groups":
            self.build_groups()
        elif key == "presets":
            self.build_presets()
        self.wide = None
        self.adapt()

    def build_groups(self):
        """One row per fixture group: Off, 50 % and Full set the group's master (a volunteer-safe
        intensity control: it scales the group's output and leaves the programming alone)."""
        for widget in self.groups_grid.winfo_children():
            widget.destroy()
        self.group_rows = {}
        every = [g for g in self.app.groups.cget("values") if g and g != "All"]
        rows = 6 if len(every) <= 6 else 5                       # more groups than rows: pages, in the sixth row
        self.group_page = min(getattr(self, "group_page", 0), max(0, (len(every) - 1) // rows))
        first = self.group_page * rows
        groups = every[first:first + rows]
        if not groups:
            label(self.groups_grid, "No fixture groups in this show yet. Groups are made in Program › Fixtures.",
                  role="body", fg=M.muted, wraplength=px(380)).grid(row=0, column=0, sticky="w")
            return
        for row, group in enumerate(groups):
            name = label(self.groups_grid, group, role="value")
            name.grid(row=row, column=0, sticky="w", pady=(0 if row == 0 else px(6), 0))
            level = label(self.groups_grid, role="secondary", fg=M.muted)
            level.grid(row=row, column=1, sticky="e", padx=px(8))
            buttons = []
            for column, (text, value) in enumerate((("Off", 0), ("50 %", 50), ("Full", 100))):
                button = ttk.Button(self.groups_grid, text=text, style="Tight.Bar.TButton",
                                    command=lambda g=group, v=value: self.group_level(g, v))
                button.grid(row=row, column=2 + column, sticky="ew", padx=(px(6), 0),
                            pady=(0 if row == 0 else px(6), 0))
                buttons.append(button)
            self.group_rows[group] = (level, buttons)
        if len(every) > rows:
            label(self.groups_grid, f"Groups {first + 1}–{first + len(groups)} of {len(every)}", role="secondary", fg=M.muted).grid(
                row=rows, column=0, columnspan=2, sticky="w", pady=(px(6), 0))
            for column, (text, step) in enumerate((("‹ Back", -1), ("More ›", 1))):
                ttk.Button(self.groups_grid, text=text, style="Tight.Bar.TButton", command=lambda s=step: self.turn_groups(s)).grid(
                    row=rows, column=2 + column, sticky="ew", padx=(px(6), 0), pady=(px(6), 0))
        self.groups_grid.columnconfigure(0, weight=1)
        self.paint_groups()

    def turn_groups(self, step):
        pages = max(1, -(-len([g for g in self.app.groups.cget("values") if g and g != "All"]) // 5))
        self.group_page = (getattr(self, "group_page", 0) + step) % pages
        self.build_groups()

    def paint_groups(self):
        for group, (level, _buttons) in self.group_rows.items():
            set_text(level, f"{self.app.group_masters.get(group, 100):.0f} %")

    def group_level(self, group, value):
        if not self.app.command_allowed("play"):
            self.message = "Group levels need an operator who can run playback."
        else:
            self.app.group_masters[group] = value
            self.message = f"{group} at {value} %"
        self.paint_groups()
        self.refresh(force=True)

    def build_presets(self):
        """Intensity steps for every fixture, the show's colour and position palettes (six standard
        service colours when it has no colour palettes yet) and its ready position presets."""
        import position_presets
        for widget in self.presets_grid.winfo_children():
            widget.destroy()
        self.preset_buttons = {}
        entries = [(f"Intensity {value} %", ("intensity", value)) for value in (100, 50, 25)]
        palettes = getattr(self.app, "palettes", {}) or {}
        if not (palettes.get("Color") or {}):
            # No colour palettes stored yet: the standard service colours, so colour is one tap away.
            for name, colour in (("White", "#ffffff"), ("Warm", "#ffc890"), ("Blue", "#2050ff"),
                                 ("Purple", "#8a3cff"), ("Red", "#ff2020"), ("Green", "#20d060")):
                entries.append((name, ("colour", colour)))
        for category in ("Color", "Position", "Intensity"):
            for name in sorted(palettes.get(category, {})):
                entries.append((name, ("palette", category, name)))
        heads = [n for n, levels in self.app.patch.levels.items() if "Pan" in levels]
        for preset in position_presets.TARGETS:
            if preset in getattr(self.app, "stage_targets", {}) and heads:
                entries.append((f"Aim · {preset}", ("position", preset)))
        for index, (text, action) in enumerate(entries[:12]):
            button = ttk.Button(self.presets_grid, text=text, style="Tight.Look.TButton",
                                command=lambda a=action, t=text: self.preset(a, t))
            button.grid(row=index // 3, column=index % 3, sticky="nsew",
                        padx=(0 if index % 3 == 0 else px(10), 0), pady=(0 if index < 3 else px(10), 0))
            self.preset_buttons[text] = button
        for column in range(3):
            self.presets_grid.columnconfigure(column, weight=1, uniform="preset")
        if len(entries) <= 3:
            label(self.presets_grid, "Colour and position palettes stored in Program › Scenes appear here.",
                  role="secondary", fg=M.muted, wraplength=px(380)).grid(row=9, column=0, columnspan=3, sticky="w",
                                                                         pady=(px(8), 0))

    def tap(self, _event=None):
        """A tap on TAP (or T) feeds the tap tempo; the first tap switches the tempo source to Tap."""
        sync = getattr(self.app, "sync", None)
        if sync is None:
            return "break"
        if sync.source != "Tap":
            sync.configure("Tap", sync.internal, sync.offset)
            self.message = "Tempo from taps: tap the beat two or more times"
        sync.tap()
        self.refresh(force=True)
        return "break"

    def tempo_text(self):
        sync = getattr(self.app, "sync", None)
        if sync is None:
            return ""
        tempo = sync.tempo(None) if sync.source != "Audio" else None
        if tempo is None:
            return f"{sync.internal:.0f} BPM · internal"
        return f"{tempo:.0f} BPM · {sync.source.lower()}"

    def preset(self, action, text):
        app = self.app
        if not app.command_allowed("play"):
            self.message = "Presets need an operator who can run playback."
        elif action[0] == "intensity":
            names = fixtures_with(app, ("Dimmer",))
            app.program_attributes({"Dimmer": round(action[1] * 255 / 100)}, names=names)
            self.message = f"Intensity {action[1]} % on {len(names)} fixtures"
        elif action[0] == "palette":
            names = app.program_palette(action[1], action[2])      # each fixture's own stored values
            self.message = f"{text} on {len(names)} fixtures" if names else f"No fixture has the attributes of {text}"
        elif action[0] == "colour":
            import service_template
            look = service_template.validate_look({"name": text, "colour": action[1]})
            groups = {}
            for name, levels in app.patch.levels.items():
                values = service_template.look_values(look, levels)
                if values:
                    groups.setdefault(tuple(sorted(values.items())), []).append(name)
            for values, names in groups.items():          # RGB and RGBW heads get their own mix
                app.program_attributes(dict(values), names=names)
            changed = sum(len(n) for n in groups.values())
            self.message = f"{text} on {changed} fixtures" if changed else "No colour fixtures in this show"
        elif action[0] == "position":
            import service_template
            self.message = service_template.recall_position(app, action[1]) or "No moving heads in this show"
        self.refresh(force=True)

    # ----- geometry -------------------------------------------------------------------------------
    def relayout(self):
        """Apply the Figma spacing at the current text size (fonts resize by themselves)."""
        pad, gap, inner = px(PAD), px(GAP), px(INNER)
        self.body.configure(padx=pad, pady=pad)
        self.top.grid_configure(pady=(0, gap))
        self.stack_card.grid_configure(padx=(0, gap))

        for widget in (self.stack_card, self.preview_card, self.playback_card, self.looks_card):
            widget.configure(padx=inner, pady=inner)
        for child in (self.stack_card.grid_slaves(row=0)[0], self.preview_card.grid_slaves(row=0)[0]):
            child.grid_configure(pady=(0, px(12)))
        self.stage.grid_configure(pady=(0, px(10)))
        self.current_box.grid_configure(padx=(0, px(12)))
        for box in (self.current_box, self.next_box):
            box.configure(padx=px(13), pady=px(11))
        self.playback_head.grid_configure(pady=(0, px(12)))
        self.controls.rowconfigure(0, minsize=px(96))
        for column, size in ((0, 130), (1, 260), (2, 150)):
            self.controls.columnconfigure(column, minsize=px(size))
        for button, column in ((self.previous_button, 0), (self.go_button, 1), (self.hold_button, 2)):
            button.grid_configure(padx=(0 if column == 0 else px(12), 0))
        # Large text: the two keys a service needs keep their margin, the third takes shorter words. Each gets room by the length of its words.
        self.settings_button.configure(text="Cue stack settings" if ds.SYSTEM.scale < 1.3 else "Stack settings")
        font = tkfont.Font(root=self.page, font=ttk.Style(self.page).lookup("Bar.TButton", "font"))
        for column, button in enumerate((self.stop_button, self.release_button, self.settings_button)):
            self.actions.columnconfigure(column, weight=font.measure(button.cget("text")) + px(40))
        self.actions.grid_configure(pady=(px(12), 0))
        self.actions.rowconfigure(0, minsize=px(48))
        for button, column in ((self.stop_button, 0), (self.release_button, 1), (self.settings_button, 2)):
            button.grid_configure(padx=(0 if column == 0 else px(12), 0))
        self.looks_card.grid_slaves(row=0)[0].grid_configure(pady=(0, px(6 if self.short else 12)))
        self.build_looks()
        self.status.grid_configure(pady=(px(14), 0))
        for row in self.rows:
            self.paint_row_geometry(row)
        self.wide = self.short = None
        self.adapt()
        self.scroll.layout()

    def adapt(self):
        """Figma layout side by side; on a narrow page the quick looks go under the playback keys.
        On a short window (1280 × 720) the current / next cards fold into the cue list, the keys are
        lower and the stage preview gives up height, so GO, HOLD and the quick looks stay on screen."""
        try:
            width, height = self.scroll.room()
        except tk.TclError:
            return
        # Large text on a small window (1280 x 720 at 150 %): the preview heading and the button minimums
        # give way and the engine note gets its own line, so nothing needs sideways scrolling.
        narrow = 1 < width < px(900)
        if narrow != self.narrow:
            self.narrow = narrow
            for button in (self.fit_button, self.view_button, self.stack_button):
                button.configure(width=0 if narrow else "")
            self.status_note.pack_forget()
            if narrow:
                self.preview_title.pack_forget()
                self.status_below.pack(side="bottom", fill="x", before=self.status_line)
                self.status_note.pack(in_=self.status_below, side="left")
                self.status_note.lift(self.status_below)
            else:
                self.preview_title.pack(side="left")
                self.status_below.pack_forget()
                self.status_note.pack(side="right", after=self.bpm_label)
            self.build_looks()
        # Very little height (1280 x 720 at 175 % and more): the playback keys come first, so GO and HOLD are
        # on screen without scrolling. The Live page has no other GO button.
        keys_first = 1 < height < px(400)
        if keys_first != self.keys_first:
            self.keys_first = keys_first
            self.transport.grid_configure(row=0 if keys_first else 1, pady=(0, px(GAP) if keys_first else 0))
            self.top.grid_configure(row=1 if keys_first else 0)
            self.body.rowconfigure(0, weight=0 if keys_first else 1)
            self.body.rowconfigure(1, weight=1 if keys_first else 0)
            # Below the keys the cue stack and the preview go one under the other, at full width.
            self.preview_card.grid_configure(row=1 if keys_first else 0, column=0 if keys_first else 1)
            self.top.columnconfigure(1, weight=0 if keys_first else 1)
            self.top.rowconfigure(0, minsize=px(190) if keys_first else 0)
            self.stack_card.grid_configure(padx=(0, 0 if keys_first else px(GAP)))
            if not self.shown_panels["preview"]:
                self.preview_card.grid_remove()
        short = 1 < height < px(SHORT)
        if short != self.short:
            self.short = short
            cues = self.current_box.master
            if short or not self.shown_panels["cue_cards"]:
                cues.grid_remove()
            else:
                cues.grid()
            self.controls.rowconfigure(0, minsize=px(70 if short else 96))
            tight = "Tight." if short else ""
            self.previous_button.configure(style=tight + "Deck.TButton")
            self.go_button.configure(style=tight + "Deck.Big.Go.TButton" if not short else "Tight.Big.Go.TButton")
            for button in (self.stop_button, self.release_button, self.settings_button):
                button.configure(style="Small.Bar.TButton" if short else "Bar.TButton")
            # Short window: the keys ask only for their grid minimum, so playback and the quick looks
            # sit side by side as in Figma 87:2237 (labels still fit; the minimums are sized for them).
            for button in (self.previous_button, self.go_button, self.hold_button,
                           self.stop_button, self.release_button, self.settings_button):
                button.configure(width=1 if short else 0)

            for column, size in ((0, 130), (1, 260), (2, 150)):
                self.controls.columnconfigure(column, minsize=px(size * (.8 if short else 1)))
            self.wide = None
            self.page.after_idle(self.adapt)          # again once the new key sizes are known
            self.stage.configure(height=px(70 if short else 160))
            self.progress.grid_configure(pady=(px(4 if short else 10), 0))
            # The "Preview / Live" word beside the tabs repeats the status line; it gives way here.
            if short:
                self.looks_target.pack_forget()
            elif not self.looks_target.winfo_manager():
                self.looks_target.pack(side="right", before=self.access_buttons["looks"].master)
            # Short window: the "Playback" heading gives its line to the keys; the fade countdown
            # moves into the status line under the deck.
            if short:
                self.playback_head.grid_remove()
            else:
                self.playback_head.grid()
            self.looks_card.grid_slaves(row=0)[0].grid_configure(pady=(0, px(6 if short else 12)))
            self.build_looks()
            pad = px(12 if short else PAD)
            self.body.configure(padx=pad, pady=pad)
            for widget in (self.stack_card, self.preview_card, self.playback_card, self.looks_card):
                widget.configure(padx=px(12 if short else INNER), pady=px(10 if short else INNER))
            self.top.grid_configure(pady=(0, px(10 if short else GAP)))
            self.status.grid_configure(pady=(px(4 if short else 14), 0))
            self.scroll.layout()
        if keys_first:
            self.playback_head.grid()            # the cue on stage is said beside the keys: its card is further down
        self.top.columnconfigure(0, weight=1 if keys_first else 0, minsize=0 if keys_first else px(472) if width >= px(1300) or width <= 1 else
                                 px(330) if narrow else px(380))
        pad = int(str(self.body.cget("padx")).split()[0])
        need = self.playback_card.winfo_reqwidth() + self.looks_card.winfo_reqwidth() + px(GAP) + 2 * pad
        wide = (width >= need or width <= 1) and self.shown_panels["looks"]
        if wide == self.wide:
            return
        self.wide = wide
        if self.short:
            # Figma 87:2237 (1280 x 720): with playback and the looks side by side there is room for
            # the "Playback" heading and the current / next cards again.
            cues = self.current_box.master
            if wide and self.shown_panels["cue_cards"]:
                cues.grid()
                self.playback_head.grid()
            else:
                cues.grid_remove()
                self.playback_head.grid_remove()
            self.build_looks()
        gap = px(GAP)
        transport = self.transport
        transport.columnconfigure(0, weight=1)
        transport.columnconfigure(1, weight=(540 if self.short else 576) if wide else 0, minsize=px(460) if wide else 0)
        transport.columnconfigure(0, weight=(700 if self.short else 906) if wide else 1)
        self.playback_card.grid(row=0, column=0, sticky="nsew", padx=(0, gap if wide else 0))
        if self.shown_panels["looks"]:
            self.looks_card.grid(row=0 if wide else 1, column=1 if wide else 0, sticky="nsew",
                                 pady=(0 if wide else gap, 0))
        else:
            self.looks_card.grid_remove()

    def set_panels(self, **shown):
        """Workspace layout (Settings › Workspace layout): show or hide the stage preview, the quick
        looks and the current / next cards. Remembered per workstation."""
        self.shown_panels.update({key: bool(value) for key, value in shown.items() if key in self.shown_panels})
        if self.shown_panels["preview"]:
            self.preview_card.grid()
            self.stack_card.grid_configure(columnspan=1)
        else:
            self.preview_card.grid_remove()
            self.stack_card.grid_configure(columnspan=2)
        self.remember()
        self.wide = self.short = None
        self.adapt()
        self.scroll.layout()

    def remember(self):
        preferences = getattr(self.app, "operator_preferences", None)
        if preferences is not None:
            preferences["live_layout"] = {"view": self.view.get(), **self.shown_panels}

    def paint_row_geometry(self, row):
        frame = row["frame"]
        frame.configure(padx=px(16), pady=px(10))
        frame.pack_configure(pady=(0, px(12)))
        row["number"].grid_configure(padx=(0, px(14)))

    # ----- menus ----------------------------------------------------------------------------------
    def stack_items(self):
        app = self.app
        items = [("All cues", lambda: self.choose_stack(0))]
        if app.cue_stack:
            items.append((f"Timeline sequence · {len(app.cue_stack)} cues", lambda: self.choose_stack("timeline")))
        for bank, count in app.cue_stacks().items():
            items.append((f"Stack {bank} · {count} cue{'s' if count != 1 else ''}",
                          lambda b=bank: self.choose_stack(b)))
        items += [None, ("Cue stack settings…", lambda: app.select_workspace("Show Control"))]
        return items

    def choose_stack(self, stack):
        self.app.playback_stack = stack
        show_control = getattr(self.app, "show_control", None)
        if show_control is not None:
            show_control.stack_signature = None
        self.refresh(force=True)

    def view_items(self):
        return [(("● " if self.view.get() == value else "   ") + text, lambda v=value: self.set_view(v))
                for value, text in VIEWS]

    def set_view(self, value):
        self.view.set(value)
        self.paint_view()
        self.remember()

    def fit_stage(self):
        self.camera = None
        self.paint_view()

    def paint_view(self):
        import stage3d
        camera = self.camera or (stage3d.DEFAULT_ORBIT, 1.0, (0, 0))
        self.app.stage_canvas_override[self.stage] = (self.view.get(), camera, frozenset(), True, True)
        self.app.stage_render_key = None
        text = dict(VIEWS)[self.view.get()]
        set_text(self.view_button, f"{text}  ▾")

    # ----- actions --------------------------------------------------------------------------------
    def go(self):
        self.app.go_next_cue()
        self.refresh(force=True)

    def previous(self):
        self.app.go_previous_cue()
        self.refresh(force=True)

    def hold(self):
        self.app.hold_cue()
        self.refresh(force=True)

    def stop(self):
        self.app.stop_playback()
        self.refresh(force=True)

    def release(self):
        released = self.app.release_overrides()
        self.message = (f"Released {released} programmer value{'s' if released != 1 else ''}" if released
                        else "Programmer is clear")
        self.refresh(force=True)

    def quick_look(self, name):
        import service_template
        look = next((entry for entry in self.looks if entry["name"] == name), None)
        if look is not None:
            self.message = service_template.apply_look(self.app, look)
        else:
            self.message = apply_quick_look(self.app, name)
        self.refresh(force=True)

    def jump(self, index):
        app = self.app
        stack = app.resolved_stack()
        if stack == "timeline":
            app.timeline_jump(index)
        else:
            order = app.cue_order()
            if 0 <= index < len(order):
                app.go_cue(order[index], stack=stack or None)
        self.refresh(force=True)

    # ----- state ----------------------------------------------------------------------------------
    def stack_caption(self):
        app = self.app
        stack = app.resolved_stack()
        if stack == "timeline":
            return "Timeline sequence"
        if stack:
            return f"Cue stack {stack}"
        return "All cues"

    def rows_state(self):
        from show_control import cue_rows
        import cue_playback
        rows = []
        for number, key, name, _timing, state, _trigger in cue_rows(self.app):
            try:
                fade_in, fade_out, delay, follow = cue_playback.timing_for(self.app, key)
                fade = f"Fade {max(fade_in, fade_out):.1f} s"
                if delay:
                    fade += f" · delay {delay:g} s"
                if follow is not None:
                    fade += f" · follow {follow:g} s"
            except (tk.TclError, ValueError):
                fade = "Fade —"
            rows.append((number, key, name, fade, state))
        return rows

    def refresh(self, force=False):
        app = self.app
        try:
            if not force and not self.page.winfo_viewable():
                return
        except tk.TclError:
            return
        rows = self.rows_state()
        live = getattr(app, "live_output", None)
        output_on = bool(live is not None and live.running)
        held = app.hold_started is not None
        current = next((r for r in rows if r[4] == "On stage"), None)
        upcoming = next((r for r in rows if r[4] == "Next"), None)
        progress = self.cue_progress()
        effects = [layer for layer in app.effects.layers if getattr(layer, "state", "running") == "running"]
        show_message = getattr(app, "show_message", "")
        signature = (rows, output_on, held, app.patch.blackout, self.message, app.resolved_stack(),
                     getattr(app, "cue_advance_paused", lambda: False)(), ds.SYSTEM.scale, progress,
                     len(effects), show_message, len(app.patch.fixtures), self.tempo_text(),
                     sum(len(v) for v in (getattr(app, "manual_overrides", {}) or {}).values()))
        if signature == self.signature and not force:
            return
        self.signature = signature
        self.paint_rows(rows)
        set_text(self.stack_title, self.stack_caption())
        if current is not None:
            set_text(self.current_caption, f"CURRENT · {current[0]:02}" + (f"  ·  {progress[0]}" if progress[0] else ""))
            set_text(self.current_name, current[2])
        else:
            set_text(self.current_caption, "CURRENT")
            set_text(self.current_name, "No cue running")
        if upcoming is not None:
            set_text(self.next_caption, f"NEXT · {upcoming[0]:02}")
            set_text(self.next_name, upcoming[2])
        else:
            set_text(self.next_caption, "NEXT")
            set_text(self.next_name, "End of stack" if rows else "—")
        paused = app.cue_advance_paused() if hasattr(app, "cue_advance_paused") else False
        set_text(self.go_button, "GO PAUSED · OUTPUT FAULT" if paused else "GO  ·  NEXT CUE")
        self.go_button.state(["disabled"] if paused or not rows else ["!disabled"])
        self.previous_button.state(["!disabled"] if current is not None and current[0] > 1 else ["disabled"])
        set_text(self.hold_button, "RESUME" if held else "HOLD")
        tight = "Tight." if self.short else ""
        self.hold_button.configure(style=tight + ("Active.Deck.TButton" if held else "Deck.TButton"))
        set_text(self.looks_target, "Live output" if output_on else "Preview")
        set_text(self.stage_tag, "LIVE OUTPUT" if output_on else "SIMULATED PREVIEW")
        if output_on:
            line = "Live — physical output is ON." + (" Blackout is active." if app.patch.blackout else "")
            set_colours(self.status_line, foreground=M.good)
        else:
            line = "Preview only — physical output is OFF."
            set_colours(self.status_line, foreground=M.warn)
        set_text(self.status_line, line)
        # Clear distinction: a green outline while the rig is driven, the normal outline in preview.
        set_colours(self.scroll.shell, highlightbackground=M.good if output_on else M.bg,
                    highlightcolor=M.good if output_on else M.border)
        self.paint_progress(progress, f"●  On stage  ·  {current[2]}" if current is not None else "Stopped  ·  no cue on stage")
        universes = sorted({f.universe for f in app.patch.fixtures.values()})
        rig = (f"{len(app.patch.fixtures)} fixture{'s' if len(app.patch.fixtures) != 1 else ''} · "
               f"{len(universes)} universe{'s' if len(universes) != 1 else ''}") if app.patch.fixtures else "No fixtures"
        if output_on:
            rig += " · output live"
        elif getattr(live, "waiting", False):
            rig += " · reconnecting, blackout held"
        fx = f"{len(effects)} effect{'s' if len(effects) != 1 else ''} running" if effects else "No effects running"
        overrides = sum(len(v) for v in (getattr(app, "manual_overrides", {}) or {}).values())
        if overrides:
            rig += f" · {overrides} manual override{'s' if overrides != 1 else ''} held (R releases)"
        set_text(self.bpm_label, self.tempo_text())
        countdown = progress[0] if self.short else ""
        set_text(self.status_note, " · ".join(part for part in (countdown, self.message or show_message, fx, rig) if part))
        if self.access == "groups":
            self.paint_groups()

    def cue_progress(self):
        """(label, fraction) for the playback header: the fade in progress, a follow countdown, or
        HOLD. Fractions are rounded so the deck repaints a few times a second, not every tick."""
        import time
        app = self.app
        now = time.monotonic()
        if app.hold_started is not None:
            return ("HOLD · fade paused", None)
        transition = app.transition
        if transition is not None:
            start, fade_in, fade_out = transition[0], transition[1], transition[2]
            length = max(fade_in, fade_out)
            if now < start:
                return (f"Delay · {start - now:.1f} s", 0.0)
            if length > 0:
                left = max(0.0, start + length - now)
                return (f"Fading · {left:.1f} s left", round(min(1.0, (now - start) / length), 2))
        follow = getattr(app, "follow_at", None)
        if follow is not None:
            at = follow[0] if isinstance(follow, tuple) else follow
            if isinstance(at, (int, float)) and at > now:
                return (f"Next cue follows in {at - now:.1f} s", None)
        return ("", None)

    def paint_progress(self, progress, idle=""):
        """The playback card always says what playback is doing: held, fading, following, on stage or stopped."""
        text, fraction = progress
        limit = 44
        set_text(self.countdown, text or (idle if len(idle) <= limit else idle[:limit - 1] + "…"))
        set_colours(self.countdown, foreground=M.warn if text.startswith("HOLD") else M.accent if text else
                    M.good if idle.startswith("●") else M.muted)
        try:
            width = self.progress.winfo_width()
        except tk.TclError:
            return
        fill = 0 if fraction is None else fraction
        self.progress.coords(self.progress_bar, 0, 0, max(0, width * fill), px(6))
        self.progress.itemconfigure(self.progress_bar, fill=M.warn if text.startswith("HOLD") else M.accent)

    def paint_rows(self, rows):
        layout = tuple((number, key, name, fade) for number, key, name, fade, _state in rows)
        if layout != self.row_signature:
            self.row_signature = layout
            for row in self.rows:
                row["frame"].destroy()
            self.rows = []
            if not rows:
                self.empty.pack(anchor="w", pady=px(6))
            else:
                self.empty.pack_forget()
            for index, (number, key, name, fade, _state) in enumerate(rows):
                self.rows.append(self.make_row(index, number, name, fade))
        for row, (_number, _key, _name, fade, state) in zip(self.rows, rows):
            current, upcoming = state == "On stage", state == "Next"
            background = M.accent_soft if current else M.raised
            border = M.accent if current else M.warn if upcoming else M.border
            set_colours(row["number"], foreground=M.warn if upcoming else M.accent)
            for widget in row["widgets"]:
                set_colours(widget, background=background)
            set_colours(row["frame"], highlightbackground=border, highlightcolor=border)
            detail = ("On stage  ·  " if current else "Next  ·  " if upcoming else "") + fade
            set_text(row["detail"], detail)
            if current:
                self.cue_list.see(row["frame"])

    def make_row(self, index, number, name, fade):
        frame = ui_kit.outlined(self.cue_list.body, background=M.raised, highlightthickness=1,
                         highlightbackground=M.border, highlightcolor=M.accent, takefocus=1, cursor="hand2")
        frame.pack(fill="x")
        number_label = label(frame, f"{number:02}", role="subheading", fg=M.accent, bg=M.raised)
        number_label.grid(row=0, column=0, rowspan=2, sticky="w")
        name_label = label(frame, name, role="value", bg=M.raised)
        name_label.grid(row=0, column=1, sticky="w")
        detail = label(frame, fade, role="body", fg=M.muted, bg=M.raised)
        detail.grid(row=1, column=1, sticky="w")
        frame.columnconfigure(1, weight=1)
        row = {"frame": frame, "number": number_label, "detail": detail,
               "widgets": (frame, number_label, name_label, detail)}
        for widget in row["widgets"]:
            widget.bind("<Button-1>", lambda _e, i=index: self.jump(i))
        frame.bind("<Return>", lambda _e, i=index: self.jump(i))
        frame.bind("<space>", lambda _e, i=index: self.jump(i))
        self.paint_row_geometry(row)
        return row

    def tick(self):
        try:
            visible = self.page.winfo_viewable()
        except tk.TclError:
            return
        if visible:
            self.refresh()
        busy = visible and (self.app.transition is not None or self.app.follow_at is not None)
        self.page.after(150 if busy else 300 if visible else 800, self.tick)


def build_performance_deck(page, app):
    app.performance_deck = PerformanceDeck(page, app)
    return app.performance_deck
