"""The Performance page of the Nocturne look (Figma 26:199, small windows 43:449, group levels 45:477): the stage, the quick looks and the cue dock.

It stands on the same page as the Performance Deck of the other looks, and everything it does is done by that deck (performance_deck): the same GO,
the same jump to a cue, the same looks, the same keyboard. So the two can never play differently.

Not in the drawing, but on the deck, so it has a place: presets and the tempo beside the quick looks, Release beside them, the front view and 3D beside
the plot, and what the show says (a message, a held fade, hand-set values) under the title."""
import tkinter as tk
from tkinter import ttk

import design_system as ds
import fluid_text
import stage3d
from stage_plot import MOST, Plot, mix
from light_colour import LightColour
from widget_updates import set_options
from workspace_layout import ScrollList, menu_button

BASE, MAP, CARD, RAISED, DOCK, LINE = "#0a1119", "#102131", "#0d1823", "#202d3d", "#102131", "#35536c"
MUTED, SUB, TEXT, ACCENT, WARN, GOOD = "#a1b4c6", "#d3dfea", "#edf6fd", "#55ebf0", "#e9ba73", "#5de1a0"
VIEWS = (("Plot", "Plot"), ("Front", "Front"), ("3D", "3D"))


def words(parent, text="", role="body", colour=TEXT, back=BASE, **more):
    return tk.Label(parent, text=text, font=ds.SYSTEM.font(role), foreground=colour, background=back, borderwidth=0, padx=0, pady=0, **more)


def say(widget, **options):
    options = {name: value for name, value in options.items() if str(widget.cget(name)) != str(value)}
    if options:
        widget.configure(**options)


class StageMap(tk.Canvas):
    """The stage of a page: the flat plot, the front view or 3D, all drawn by the console's own picture clock."""

    def __init__(self, parent, app, chosen=None):
        super().__init__(parent, background=MAP, highlightthickness=0, borderwidth=0, width=10, height=10)
        self.app, self.view = app, "Plot"
        self.plot = app.stage_plots[self] = Plot(app, self, chosen)
        self.bind("<Destroy>", self.forget, add="+")
        self.show("Plot")

    def forget(self, _event=None):
        self.app.stage_plots.pop(self, None)
        self.app.stage_canvas_override.pop(self, None)

    def show(self, view):
        if view == "Plot" and len(self.app.patch.fixtures) > MOST:
            view = "3D"                                      # thousands of lights: the 3D view draws them with the graphics card
        self.view = view
        self.delete("all")
        self.plot.shape = None
        self.app.stage_canvas_override[self] = (view, (stage3d.DEFAULT_ORBIT, 1.0, (0, 0)), frozenset(), True, True)
        self.app.stage_render_key = self.app.stage_geometry_key = None
        self.app.beam_pools.pop(self, None)


class GroupLevels:
    """Figma 45:477: four groups at a time, each with its own fader. A level only scales what the group gives; the cue stays as it is."""

    def __init__(self, page):
        self.page, self.app, self.at = page, page.app, 0
        px = ds.SYSTEM.px
        window = self.window = tk.Toplevel(page.app.r)
        window.title("Group levels")
        window.configure(background=CARD, padx=px(24), pady=px(20))
        window.transient(page.app.r)
        window.bind("<Escape>", lambda _e: (page.app.set_black(True), window.destroy()))      # Esc is blackout everywhere
        words(window, "Group levels", "display", back=CARD).pack(anchor="w")
        words(window, "Adjust group intensity independently while preserving the current cue.", "body", MUTED, CARD).pack(anchor="w", pady=(px(6), px(14)))
        tk.Frame(window, background=LINE, height=1).pack(fill="x")
        self.row = tk.Frame(window, background=CARD)
        self.row.pack(fill="both", expand=True, pady=px(16))
        foot = tk.Frame(window, background=CARD)
        foot.pack(fill="x")
        ttk.Button(foot, text="Previous", style="Key.TButton", command=lambda: self.turn(-4)).pack(side="left", padx=(0, px(12)))
        ttk.Button(foot, text="Next", style="Key.TButton", command=lambda: self.turn(4)).pack(side="left", padx=(0, px(12)))
        self.note = words(foot, "", "figure.frame.tag", MUTED, CARD)
        self.note.pack(side="left")
        ttk.Button(foot, text="Close", style="Primary.Key.TButton", command=window.destroy).pack(side="right")
        self.build()
        from window_layout import fit_dialog
        fit_dialog(window, page.app.r)

    def groups(self):
        return [g for g in self.app.groups.cget("values") if g and g != "All"]

    def turn(self, step):
        self.at = max(0, min(self.at + step, (max(0, len(self.groups()) - 1) // 4) * 4))
        self.build()

    def build(self):
        from enterprise_controls import Fader
        px = ds.SYSTEM.px
        for child in self.row.winfo_children():
            child.destroy()
        every = self.groups()
        shown = every[self.at:self.at + 4]
        self.faders = {}
        for column, group in enumerate(shown):
            box = tk.Frame(self.row, background=RAISED, padx=px(13), pady=px(14))
            box.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else px(15), 0))
            self.row.columnconfigure(column, weight=1, uniform="group", minsize=px(180))
            words(box, group.split(" > ")[-1], "label", back=RAISED, wraplength=px(160), justify="left").pack(anchor="w")
            level = tk.IntVar(box, value=round(self.app.group_masters.get(group, 100)))
            number = words(box, f"{level.get()}%", "figure.frame.level", ACCENT, RAISED)
            number.pack(anchor="w", pady=(px(6), px(8)))
            fader = Fader(box, level, px(140))
            fader.configure(background=RAISED, highlightbackground=RAISED)
            fader.pack()
            level.trace_add("write", lambda *_a, g=group, v=level, n=number: self.move(g, v, n))
            ttk.Button(box, text="Select", style="Key.TButton", command=lambda g=group: self.select(g)).pack(fill="x", pady=(px(12), 0))
            self.faders[group] = level
        if not shown:
            words(self.row, "No fixture groups in this show yet. Groups are made on the Fixtures page.", "body", MUTED, CARD).grid(row=0, column=0)
        say(self.note, text=f"Groups {self.at + 1}–{self.at + len(shown)} / {len(every)}" if shown else "")

    def move(self, group, level, number):
        value = level.get()
        was = round(self.app.group_masters.get(group, 100))
        if value == was:
            return
        self.page.deck.group_level(group, value)             # it asks for the permission to play
        now = round(self.app.group_masters.get(group, 100))
        say(number, text=f"{now}%")
        if now != value:
            level.set(now)

    def select(self, group):
        from group_paths import inside
        self.app.set_selection([f.name for f in self.app.patch.fixtures.values() if inside(f.group, group)])


class Look(tk.Frame):
    """A tile: the colour of the look as five lamps, and its name. Clicked, or with Enter and Space, it is applied."""

    def __init__(self, parent, page, look, number):
        px = ds.SYSTEM.px
        super().__init__(parent, background=CARD, highlightthickness=1, highlightbackground=CARD, highlightcolor=ACCENT, takefocus=1, cursor="hand2")
        self.page, self.look = page, look
        self.strip = tk.Canvas(self, height=px(42), width=10, background=RAISED, highlightthickness=0, borderwidth=0)
        self.strip.pack(fill="x", padx=px(12), pady=(px(12), px(8)))
        self.name = words(self, look["name"], "value", back=CARD, anchor="w")
        self.name.pack(fill="x", padx=px(12), pady=(0, px(10)))
        self.strip.bind("<Configure>", lambda _e: self.paint())
        self.name.bind("<Configure>", lambda e: self.fit(e.width))
        for widget in (self, self.strip, self.name):
            widget.bind("<Button-1>", lambda _e: self.apply())
        for key in ("<Return>", "<space>"):
            self.bind(key, lambda _e: self.apply() or "break")

    def fit(self, width):
        """A long name in a narrow tile is smaller, and then ends in "…"."""
        measure = lambda role, text: int(self.tk.call("font", "measure", ds.SYSTEM.font(role), text))
        text, role = self.look["name"], "value"
        if measure(role, text) > width - 4:
            role = "label.bold"
            while len(text) > 1 and measure(role, text) > width - 4:
                text = text.rstrip("…")[:-1].rstrip() + "…"
        say(self.name, text=text, font=ds.SYSTEM.font(role))

    def apply(self):
        self.focus_set()
        self.page.deck.quick_look(self.look["name"])
        self.page.refresh()

    def paint(self):
        strip, px, look, theme = self.strip, ds.SYSTEM.px, self.look, ds.SYSTEM.theme
        strip.delete("all")
        width, height = strip.winfo_width(), strip.winfo_height()
        colour, share = look.get("colour"), (look.get("intensity") if look.get("intensity") is not None else 100) / 100
        if colour is None:                                   # a movement, an effect or a position: it has no colour of its own
            strip.configure(background=RAISED)
            strip.create_text(width / 2, height / 2, text=str(look.get("effect") or look.get("position") or look["name"])[:22], fill=MUTED, font=ds.SYSTEM.font("secondary"))
            return
        rgb = tuple(int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5))
        strip.configure(background=mix(theme.panel, rgb, .15 + .4 * share))
        count, r = 5, min(px(10), height / 2 - 2)
        for index in range(count):
            x = width * (index + .75) / (count + .5)
            strip.create_oval(x - r, height / 2 - r, x + r, height / 2 + r, fill=mix(theme.panel, rgb, .35 + .6 * share * (.6 + .1 * index)), outline="")


class Live:
    def __init__(self, page, app):
        self.page, self.app, self.deck = page, app, app.performance_deck
        self.on, self.focus, self.first = False, False, 0
        self.box, self.job, self.rows, self.row_words, self.levels = None, None, [], None, None

    # ----- with the look -----
    def show(self):
        if self.on:
            return self.build()
        self.on = True
        self.deck.scroll.shell.pack_forget()
        self.old_stage = self.app.deck_stage
        self.build()
        self.beat()

    def hide(self):
        if not self.on:
            return
        self.on = False
        if self.job is not None:
            self.app.r.after_cancel(self.job)
            self.job = None
        if self.levels is not None and self.levels.window.winfo_exists():
            self.levels.window.destroy()
        self.box.destroy()
        self.box = None
        self.app.deck_stage, self.app.live_keys = self.old_stage, None
        self.deck.scroll.shell.pack(fill="both", expand=True)
        self.deck.paint_view()

    # ----- building -----
    def step(self):
        """0 as drawn at 1536 x 960, 1 as drawn at 1280 x 720, 2 for large text on a small window: one under the other, and it scrolls."""
        factor = max(.5, ds.SYSTEM.scale * ds.SYSTEM.px_factor())
        wide, high = self.page.winfo_width() / factor, self.page.winfo_height() / factor
        if wide <= 2:
            return self.size if self.box is not None else 0
        return 2 if wide < 860 or high < 470 else 1 if wide < 1230 or high < 740 else 0

    def build(self):
        view = self.stage.view if self.box is not None else {"Top": "Plot"}.get(self.deck.view.get(), "Plot")
        if self.box is not None:
            self.box.destroy()
        px = ds.SYSTEM.px
        self.size = small = self.step()
        self.rows, self.row_words, self.looks = [], None, None
        self.box = tk.Frame(self.page, background=BASE)
        self.box.pack(fill="both", expand=True)
        self.box._own_colours = True
        self.box._own_layout = True
        if small == 2:
            from workspace_layout import FitScroll
            self.scroll = FitScroll(self.box, min_width=300, min_height=640)
            self.scroll.shell.pack(fill="both", expand=True)
            body = self.scroll.content
            body.configure(background=BASE)
        else:
            body = tk.Frame(self.box, background=BASE)
            body.pack(fill="both", expand=True)
        edge = px((30, 20, 12)[small])
        self.dock = tk.Frame(body, background=DOCK)
        self.left = tk.Frame(body, background=BASE)
        body._own_layout = True
        if small == 2:                                       # GO first: it is on the screen without scrolling
            body.columnconfigure(0, weight=1)
            self.dock.grid(row=0, column=0, sticky="ew", padx=edge, pady=(px(8), 0))
            self.left.grid(row=1, column=0, sticky="nsew", padx=edge, pady=px(10))
            body.rowconfigure(1, weight=1)
        else:
            body.columnconfigure(0, weight=1)
            body.rowconfigure(0, weight=1)
            self.left.grid(row=0, column=0, sticky="nsew", padx=(edge, 0), pady=(px(16 if small else 20), px(16 if small else 22)))
            self.dock.grid(row=0, column=1, sticky="nsew", padx=(px(18 if small else 24), edge), pady=(px(16 if small else 22), px(16 if small else 22)))
            body.columnconfigure(1, minsize=px(330 if small else 356))
        self.build_left(view)
        self.build_dock()
        self.app.deck_stage = self.stage
        self.app.live_keys = (self.go, self.hold)
        self.refresh(fresh=True)

    def build_left(self, view):
        px, left, small = ds.SYSTEM.px, self.left, self.size
        left.columnconfigure(0, weight=1)
        left.rowconfigure(1, weight=1)
        head = tk.Frame(left, background=BASE)
        head.grid(row=0, column=0, sticky="ew", pady=(0, px(14)))
        self.keys = {}
        focus = self.focus_key = ttk.Button(head, text="Focus view", style="Compact.TButton", width=0, command=self.toggle_focus)
        focus.pack(side="right")
        for value, text in reversed(VIEWS):
            key = ttk.Button(head, text=text, style="Compact.TButton", width=0, command=lambda v=value: self.set_view(v))
            key.pack(side="right", padx=(0, px(8)))
            self.keys[value] = key
        levels = ttk.Button(head, text="Group levels" if small < 2 else "Groups", style="Compact.TButton", width=0, command=self.open_levels)
        levels.pack(side="right", padx=(0, px(12)))
        title = tk.Frame(head, background=BASE)
        title.pack(side="left", fill="x", expand=True)
        if small < 2:
            words(title, "Performance", "nocturne.page" if small == 0 else "display", anchor="w").pack(fill="x")
            fluid_text.short_texts(head, {levels: "Groups", focus: "Focus"})            # large text: the keys give way, not the name of the page
        self.note = words(title, "", "body", MUTED, anchor="w", width=1)
        self.note.pack(fill="x")
        self.stage = StageMap(left, self.app)
        self.stage.grid(row=1, column=0, sticky="nsew")
        if small == 2:
            self.stage.configure(height=px(210))
        self.lower = tk.Frame(left, background=BASE)
        self.lower.grid(row=2, column=0, sticky="ew", pady=(px((24, 14, 10)[small]), 0))
        bar = tk.Frame(self.lower, background=BASE)
        bar.pack(fill="x")
        self.release = ttk.Button(bar, text="Release", style="Compact.TButton", width=0, command=self.deck.release)
        self.release.pack(side="right")
        self.tap = ttk.Button(bar, text="Tap", style="Compact.TButton", width=0, command=self.deck.tap)
        self.tap.pack(side="right", padx=(0, px(8)))
        self.tempo = words(bar, "", "figure.frame.tag", MUTED)
        self.tempo.pack(side="right", padx=(0, px(8)))
        self.presets = menu_button(bar, "Presets", self.preset_items, style="Compact.TButton")
        self.presets.configure(width=0)
        self.presets.pack(side="right", padx=(0, px(12)))
        self.more = ttk.Button(bar, text="More looks", style="Compact.TButton", width=0, command=self.turn)
        looks = words(bar, "Quick looks", "nocturne.section" if small < 2 else "section")
        looks.pack(side="left")
        self.fit_bar = fluid_text.short_texts(bar, {self.more: "More"}, {looks: "Looks"})
        self.strip = tk.Frame(self.lower, background=BASE)
        self.strip.pack(fill="x", pady=(px(10), 0))
        self.strip._own_layout = True
        self.set_view(view)
        self.focus_now()

    def build_dock(self):
        px, dock, small = ds.SYSTEM.px, self.dock, self.size
        inner = tk.Frame(dock, background=DOCK)
        inner.pack(fill="both", expand=True, padx=px(18 if small < 2 else 10), pady=px((18, 12, 8)[small]))
        keys = tk.Frame(inner, background=DOCK)
        keys.pack(side="bottom" if small < 2 else "top", fill="x")
        self.go = ttk.Button(keys, text="GO", style=("Deck.Big.Go.TButton", "Deck.Big.Go.TButton", "Tight.Big.Go.TButton")[small], width=1, command=self.deck.go)
        go_box = tk.Frame(keys, background=DOCK, height=px((90, 78, 50)[small]))
        go_box.pack_propagate(False)
        self.hold = ttk.Button(keys, text="Hold", style="Deck.TButton" if small < 2 else "Tight.Deck.TButton", width=1, command=self.deck.hold)
        self.back = ttk.Button(keys, text="Back", style="Deck.TButton" if small < 2 else "Tight.Deck.TButton", width=1, command=self.deck.previous)
        self.stop = ttk.Button(keys, text="Stop playback" if small < 2 else "Stop", style="Deck.TButton" if small < 2 else "Tight.Deck.TButton", width=1, command=self.deck.stop)
        keys._own_layout = True
        if small == 2:
            for column, (widget, share) in enumerate(((go_box, 5), (self.hold, 2), (self.back, 2), (self.stop, 2))):
                widget.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else px(6), 0))
                keys.columnconfigure(column, weight=share, uniform="keys")
        else:
            go_box.grid(row=0, column=0, columnspan=2, sticky="ew")
            self.hold.grid(row=1, column=0, sticky="nsew", padx=(0, px(6)), pady=px(12))
            self.back.grid(row=1, column=1, sticky="nsew", padx=(px(6), 0), pady=px(12))
            self.stop.grid(row=2, column=0, columnspan=2, sticky="nsew")
            keys.rowconfigure(1, minsize=px(72 if small == 0 else 66))
            keys.rowconfigure(2, minsize=px(43 if small == 0 else 40))
            for column in (0, 1):
                keys.columnconfigure(column, weight=1, uniform="keys")
        self.go.pack(in_=go_box, fill="both", expand=True)
        self.go.lift(go_box)
        for sequence in ("<space>", "<Return>"):
            self.go.bind(sequence, lambda _e: self.deck.go() or "break")
        head = tk.Frame(inner, background=DOCK)
        head.pack(fill="x")
        self.stack = menu_button(head, "Stack", self.deck.stack_items, style="Compact.TButton")
        self.stack.configure(width=0)
        self.stack.pack(side="right", anchor="n")
        if small < 2:
            words(head, "Service cues", "nocturne.dock", back=DOCK).pack(anchor="w")
        self.stack_name = words(head, "", "body", MUTED, DOCK)
        self.stack_name.pack(anchor="w")
        if small == 0:
            tk.Frame(inner, background=LINE, height=1).pack(fill="x", pady=(px(12), px(16)))
        else:
            tk.Frame(inner, background=DOCK, height=px(8 if small == 1 else 2)).pack(fill="x")
        now = tk.Frame(inner, background=DOCK)
        now.pack(fill="x")
        if small < 2:
            words(now, "ON STAGE", "figure.frame.tag", MUTED, DOCK).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, px(6)))
        self.now_number = words(now, "", "figure.nocturne.number" if small < 2 else "figure.frame.level", ACCENT, DOCK)
        self.now_number.grid(row=1, column=0, rowspan=2, sticky="nw", padx=(0, px(16)))
        self.now_name = words(now, "", "nocturne.cue" if small < 2 else "value", back=DOCK, anchor="w", width=1)
        self.now_name.grid(row=1, column=1, sticky="ew")
        self.now_words = words(now, "", "figure.frame.status", MUTED, DOCK, anchor="w", width=1)
        self.now_words.grid(row=2, column=1, sticky="ew")
        now.columnconfigure(1, weight=1)
        self.progress = tk.Canvas(inner, height=px(4), background=DOCK, highlightthickness=0, borderwidth=0)
        self.progress.pack(fill="x", pady=(px(8), 0))
        self.bar = self.progress.create_rectangle(0, 0, 0, px(4), width=0, fill=ACCENT)
        following = self.next_box = tk.Frame(inner, background=RAISED, cursor="hand2")
        following.pack(fill="x", pady=(px((16, 8, 6)[small]), 0))
        tk.Frame(following, background=WARN, width=px(4)).pack(side="left", fill="y", pady=px(10 if small else 17))
        text = tk.Frame(following, background=RAISED)
        text.pack(side="left", fill="both", expand=True, padx=px(14), pady=px((14, 10, 6)[small]))
        if small < 2:
            words(text, "NEXT", "figure.frame.tag", WARN, RAISED, anchor="w").pack(fill="x")
        self.next_name = words(text, "", "nocturne.cue" if small < 2 else "value", back=RAISED, anchor="w", width=1)
        self.next_name.pack(fill="x", pady=(px(8 if small == 0 else 2), 0))
        self.next_words = words(text, "", "body", SUB, RAISED, anchor="w", width=1)
        self.next_words.pack(fill="x", pady=(px(8 if small == 0 else 2), 0))
        self.list = None
        if small < 2:
            words(inner, "UPCOMING", "figure.frame.tag", MUTED, DOCK, anchor="w").pack(fill="x", pady=(px(22 if small == 0 else 12), px(4)))
            self.list = ScrollList(inner, DOCK)
            self.list.frame.pack(fill="both", expand=True, pady=(0, px(12)))
        self.empty = words(inner, "No cues in this stack yet. Record cues on the Programming page.", "body", MUTED, DOCK, wraplength=px(280), justify="left")

    # ----- what can be pressed -----
    def set_view(self, view):
        self.stage.show(view)
        for value, key in self.keys.items():
            say(key, style="Active.Compact.TButton" if value == self.stage.view else "Compact.TButton")

    def toggle_focus(self):
        self.focus = not self.focus
        self.focus_now()

    def focus_now(self):
        """Focus view: the stage has the room of the quick looks too."""
        self.lower.grid_remove() if self.focus else self.lower.grid()
        say(self.focus_key, style="Active.Compact.TButton" if self.focus else "Compact.TButton")

    def open_levels(self):
        if self.levels is not None and self.levels.window.winfo_exists():
            self.levels.window.lift()
            return
        self.levels = GroupLevels(self)

    def preset_items(self):
        self.deck.build_presets()                            # the deck knows what this show offers; its own keys are pressed
        return [(text, key.invoke) for text, key in self.deck.preset_buttons.items()]

    def turn(self):
        self.first += self.per_row()
        self.looks = None
        self.refresh(fresh=True)

    def per_row(self):
        width = self.left.winfo_width() / max(.5, ds.SYSTEM.scale * ds.SYSTEM.px_factor())
        return max(2, min(5, int((width + 12) // (150 if self.size else 190)))) if width > 2 else 5

    # ----- what it says -----
    def beat(self):
        try:
            if self.page.winfo_viewable():
                if self.step() != self.size:
                    self.build()
                self.refresh()
            self.job = self.app.r.after(150 if self.app.transition is not None else 300, self.beat)
        except tk.TclError:
            self.job = None

    def refresh(self, fresh=False):
        app, deck = self.app, self.deck
        rows = deck.rows_state()
        now = next((r for r in rows if r[4] == "On stage"), None)
        following = next((r for r in rows if r[4] == "Next"), None)
        text, share = deck.cue_progress()
        held = app.hold_started is not None
        paused = app.cue_advance_paused()
        say(self.stack_name, text=deck.stack_caption())
        say(self.now_number, text=f"{now[0]:02}" if now else "––")
        say(self.now_name, text=now[2] if now else "No cue running")
        say(self.now_words, text=text or (now[3] if now else "Stopped"), foreground=WARN if held else ACCENT if text else MUTED)
        self.progress.coords(self.bar, 0, 0, self.progress.winfo_width() * (share or 0), ds.SYSTEM.px(4))
        say(self.next_name, text=f"{following[0]:02}  {following[2]}" if following else "End of stack" if rows else "No cues yet")
        say(self.next_words, text=(following[3] + ("" if "follow" in following[3] else "  ·  No follow")) if following else "")
        name = following[2] if following else ""
        say(self.go, text="GO PAUSED · OUTPUT FAULT" if paused else f"GO  →  {name if len(name) <= 14 else name[:13].rstrip() + '…'}" if name else "GO")
        self.go.state(["disabled"] if paused or not rows else ["!disabled"])
        self.back.state(["!disabled"] if now is not None and now[0] > 1 else ["disabled"])
        tight = "Tight." if self.size == 2 else ""
        say(self.hold, text="Resume" if held else "Hold", style=tight + ("Active.Deck.TButton" if held else "Deck.TButton"))
        count = sum(len(v) for v in (getattr(app, "manual_overrides", {}) or {}).values())
        effects = sum(1 for layer in app.effects.layers if getattr(layer, "state", "running") == "running")
        parts = [deck.message or getattr(app, "show_message", ""), f"{count} hand-set value{'s' if count != 1 else ''} held" if count else "",
                 f"{effects} effect{'s' if effects != 1 else ''} running" if effects else ""]
        say(self.note, text="  ·  ".join(p for p in parts if p) or "Run the show from your stage.")
        say(self.tempo, text=deck.tempo_text())
        self.release.state(["!disabled"] if count or effects else ["disabled"])
        if self.list is not None:
            self.paint_list(rows, following)
        self.paint_looks(fresh)

    def paint_list(self, rows, following):
        px = ds.SYSTEM.px
        shape = tuple(r[:4] for r in rows)
        if shape != self.row_words:
            self.row_words = shape
            for row in self.rows:
                row["frame"].destroy()
            self.rows = []
            self.list.frame.pack_forget() if not rows else self.list.frame.pack(fill="both", expand=True, pady=(0, px(12)))
            self.empty.pack(anchor="w") if not rows else self.empty.pack_forget()
            for index, (number, _key, name, fade, _state) in enumerate(rows):
                frame = tk.Frame(self.list.body, background=DOCK, highlightthickness=1, highlightbackground=DOCK, highlightcolor=ACCENT, takefocus=1, cursor="hand2")
                frame.pack(fill="x")
                line = tk.Frame(frame, background=LINE, height=1)
                line.pack(side="bottom", fill="x")
                first = words(frame, f"{number:02}", "figure.frame.group", MUTED, DOCK)
                first.pack(side="left", padx=(px(4), px(14)), pady=px(10 if self.size == 0 else 6))
                last = words(frame, fade.replace("Fade ", "").split(" · ")[0], "figure.frame.status", MUTED, DOCK)
                last.pack(side="right", padx=(0, px(8)))
                middle = words(frame, name, "value", back=DOCK, anchor="w", width=1)
                middle.pack(side="left", fill="x", expand=True)
                for widget in (frame, first, middle, last):
                    widget.bind("<Button-1>", lambda _e, i=index: self.deck.jump(i))
                for key in ("<Return>", "<space>"):
                    frame.bind(key, lambda _e, i=index: self.deck.jump(i) or "break")
                self.rows.append({"frame": frame, "name": middle, "number": first})
            self.seen = None
        at = following[0] - 1 if following else len(rows)
        for index, row in enumerate(self.rows):
            state = rows[index][4]
            say(row["name"], foreground=ACCENT if state == "On stage" else WARN if state == "Next" else TEXT if index > at else MUTED)
        if self.rows and self.seen != at:                    # what comes after the next cue is at the top; the earlier ones are a scroll away
            self.seen = at
            self.app.r.after_idle(lambda: self.see(at + 1))

    def see(self, index):
        try:
            body = self.list.body
            body.update_idletasks()
            if 0 <= index < len(self.rows) and body.winfo_height() > 1:
                self.list.canvas.yview_moveto(self.rows[index]["frame"].winfo_y() / body.winfo_height())
        except (tk.TclError, KeyError):
            pass

    def paint_looks(self, fresh):
        import service_template
        px, most = ds.SYSTEM.px, self.per_row()
        found = service_template.for_show(self.app)["looks"][:10] if fresh or self.looks is None or self.deck.looks is not self.known else None
        if found is None and self.looks[0] == most:
            return
        self.known = self.deck.looks
        found = found if found is not None else self.looks[1]
        self.looks = (most, found)
        if self.first >= len(found):
            self.first = 0
        for child in self.strip.winfo_children():
            child.destroy()
        for column in range(6):
            self.strip.columnconfigure(column, weight=1 if column < most else 0, uniform="look" if column < most else "")
        for column, look in enumerate(found[self.first:self.first + most]):
            Look(self.strip, self, look, self.first + column + 1).grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else px(12), 0))
        if len(found) > most:
            self.more.pack(side="right", padx=(0, px(8)))
        else:
            self.more.pack_forget()
        self.fit_bar()
