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
from widget_updates import set_options
from tkinter import ttk

import design_system as ds
from workspace_layout import FitScroll, M, ScrollList, card, font, label, menu_button, px, set_colours, set_text

# Figma 80:1358 geometry (px at 100 %): page padding 20, gaps 14, cue stack 472 wide, stage area
# 1010, transport 906 + 576, cue rows 75 high, GO 446 × 96.
PAD, GAP, INNER = 20, 14, 17
MIN_W, MIN_H = 940, 430          # below this the page scrolls rather than clipping controls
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
        self.rows = []
        layout = getattr(app, "operator_preferences", {}).get("live_layout", {})
        self.view = tk.StringVar(page, value=layout.get("view", "3D"))
        self.shown_panels = {key: layout.get(key, True) for key in ("preview", "looks", "cue_cards")}
        self.camera = None                      # None: the default audience view (Fit stage)
        self.message = ""
        self.scroll = FitScroll(page, min_width=MIN_W, min_height=MIN_H)
        self.scroll.shell.pack(fill="both", expand=True)
        body = self.body = self.scroll.content
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        # ----- playback workspace: cue stack + preview -------------------------------------------
        top = self.top = tk.Frame(body, background=M.bg)
        top.grid(row=0, column=0, sticky="nsew")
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
        label(head, "Main stage preview", role="subheading").pack(side="left")
        fit = ttk.Button(head, text="Fit stage", style="Bar.TButton", command=self.fit_stage)
        fit.pack(side="right")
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
        self.current_caption = label(self.current_box, role="secondary.bold", fg=M.accent)
        self.current_name = label(self.current_box, role="page")
        self.next_box = card(cues)
        self.next_box.grid(row=0, column=1, sticky="nsew")
        self.next_caption = label(self.next_box, role="secondary.bold", fg=M.muted)
        self.next_name = label(self.next_box, role="page")
        for widget in (self.current_caption, self.current_name, self.next_caption, self.next_name):
            widget.pack(anchor="w")

        # ----- live transport: playback + quick looks --------------------------------------------
        transport = self.transport = tk.Frame(body, background=M.bg)
        transport.grid(row=1, column=0, sticky="ew")
        playback = self.playback_card = card(transport)
        label(playback, "Playback", role="section").grid(row=0, column=0, columnspan=3, sticky="w")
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
        actions = tk.Frame(playback, background=M.panel)
        actions.grid(row=2, column=0, sticky="ew")
        self.actions = actions
        for column in range(3):
            actions.columnconfigure(column, weight=1)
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
        label(head, "Quick looks", role="section").pack(side="left")
        self.looks_target = label(head, role="secondary", fg=M.accent)
        self.looks_target.pack(side="right")
        grid = self.looks_grid = tk.Frame(looks, background=M.panel)
        grid.grid(row=1, column=0, sticky="nsew")
        self.look_buttons = {}
        for index, (name, _values, _effect) in enumerate(QUICK_LOOKS):
            button = ttk.Button(grid, text=name, style="Look.TButton", command=lambda n=name: self.quick_look(n))
            button.grid(row=index // 3, column=index % 3, sticky="nsew")
            self.look_buttons[name] = button
        for column in range(3):
            grid.columnconfigure(column, weight=1)

        status = tk.Frame(body, background=M.bg)
        status.grid(row=2, column=0, sticky="ew")
        self.status_line = label(status, role="body", fg=M.warn)
        self.status_line.pack(side="left")
        self.status_note = label(status, role="secondary", fg=M.muted)
        self.status_note.pack(side="right")
        self.status = status

        self.wide = self.short = None
        self.relayout()
        self.set_panels()
        self.scroll.canvas.bind("<Configure>", lambda _e: self.adapt(), add="+")
        ds.SYSTEM.listeners.append(lambda kind: self.relayout() if kind == "scale" else None)
        body.bind("<Configure>", lambda _e: self.adapt(), add="+")
        page.bind("<Map>", lambda _e: self.refresh(force=True), add="+")
        for sequence, command in (("<space>", self.go), ("<Return>", self.go)):
            self.go_button.bind(sequence, lambda _e, c=command: c() or "break")
        self.tick()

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
        self.playback_card.grid_slaves(row=0)[0].grid_configure(pady=(0, px(12)))
        self.controls.rowconfigure(0, minsize=px(96))
        for column, size in ((0, 130), (1, 260), (2, 150)):
            self.controls.columnconfigure(column, minsize=px(size))
        for button, column in ((self.previous_button, 0), (self.go_button, 1), (self.hold_button, 2)):
            button.grid_configure(padx=(0 if column == 0 else px(12), 0))
        self.actions.grid_configure(pady=(px(12), 0))
        self.actions.rowconfigure(0, minsize=px(48))
        for button, column in ((self.stop_button, 0), (self.release_button, 1), (self.settings_button, 2)):
            button.grid_configure(padx=(0 if column == 0 else px(12), 0))
        self.looks_card.grid_slaves(row=0)[0].grid_configure(pady=(0, px(12)))
        for index, button in enumerate(self.look_buttons.values()):
            button.grid_configure(padx=(0 if index % 3 == 0 else px(12), 0), pady=(0 if index < 3 else px(12), 0))
        for row in range(2):
            self.looks_grid.rowconfigure(row, minsize=px(69))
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
            width = self.scroll.canvas.winfo_width()
            height = self.scroll.canvas.winfo_height()
        except tk.TclError:
            return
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
                button.configure(style=tight + "Bar.TButton")
            for button in self.look_buttons.values():
                button.configure(style=tight + "Look.TButton")
            for column, size in ((0, 130), (1, 260), (2, 150)):
                self.controls.columnconfigure(column, minsize=px(size * (.8 if short else 1)))
            self.wide = None
            self.page.after_idle(self.adapt)          # again once the new key sizes are known
            self.stage.configure(height=px(90 if short else 160))
            self.looks_grid.rowconfigure(0, minsize=px(52 if short else 69))
            self.looks_grid.rowconfigure(1, minsize=px(52 if short else 69))
            pad = px(12 if short else PAD)
            self.body.configure(padx=pad, pady=pad)
            for widget in (self.stack_card, self.preview_card, self.playback_card, self.looks_card):
                widget.configure(padx=px(12 if short else INNER), pady=px(10 if short else INNER))
            self.top.grid_configure(pady=(0, px(10 if short else GAP)))
            self.status.grid_configure(pady=(px(8 if short else 14), 0))
            self.scroll.layout()
        self.top.columnconfigure(0, weight=0, minsize=px(472) if width >= px(1300) or width <= 1 else px(380))
        pad = int(str(self.body.cget("padx")).split()[0])
        need = self.playback_card.winfo_reqwidth() + self.looks_card.winfo_reqwidth() + px(GAP) + 2 * pad
        wide = (width >= need or width <= 1) and self.shown_panels["looks"]
        if wide == self.wide:
            return
        self.wide = wide
        gap = px(GAP)
        transport = self.transport
        transport.columnconfigure(0, weight=1)
        transport.columnconfigure(1, weight=576 if wide else 0, minsize=px(460) if wide else 0)
        transport.columnconfigure(0, weight=906 if wide else 1)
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
        signature = (rows, output_on, held, app.patch.blackout, self.message, app.resolved_stack(),
                     getattr(app, "cue_advance_paused", lambda: False)(), ds.SYSTEM.scale)
        if signature == self.signature and not force:
            return
        self.signature = signature
        self.paint_rows(rows)
        set_text(self.stack_title, self.stack_caption())
        if current is not None:
            set_text(self.current_caption, f"CURRENT · {current[0]:02}")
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
        set_text(self.status_note, self.message or f"{len(rows)} cue{'s' if len(rows) != 1 else ''} · "
                                                  f"{app.show_name.get() if hasattr(app, 'show_name') else ''}")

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
            border = M.accent if current else M.border
            for widget in row["widgets"]:
                set_colours(widget, background=background)
            set_colours(row["frame"], highlightbackground=border, highlightcolor=border)
            detail = fade + ("  ·  Current" if current else "  ·  Next" if upcoming else "")
            set_text(row["detail"], detail)
            if current:
                self.cue_list.see(row["frame"])

    def make_row(self, index, number, name, fade):
        frame = tk.Frame(self.cue_list.body, background=M.raised, highlightthickness=1,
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
