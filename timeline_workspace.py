"""Timeline workspace (Figma frame 86:2426).

Drawn from the show's cue sequence (``app.cue_stack``: bank, executor, wait before the cue fires)
and the cue engine's per-cue timing and recorded effect layers. Tracks: Cues, Fades (delay,
fade-in, fade-out), Movement / Color / Intensity (the layers each cue records) and Markers (when
each cue fires, and by what: the Timeline wait or a follow). Cues drag to a new time (snapped; past a neighbour reorders), a
fade resizes from its right edge, and a selected effect block can be edited or removed from its
cue. Every edit goes through timeline_model and is one undo step (app.edit_show); playback goes
through the console's go_cue (the same path as Show Control), so transitions, effects, overrides,
permissions and blackout behave the same.
"""
import tkinter as tk
from tkinter import messagebox, ttk

import cue_playback
import design_system as ds
import effect_layers as fx
import fluid_text
import timeline_model
from enterprise_theme import workspace_header, wrap_in
from fixture_console import card
from timeline_math import format_clock, tick_step
from widget_updates import set_options

CANVAS, ROW, RULER = "#0d1823", "#0a1119", "#0d1823"
CUE, FIRED, ACTIVE, NEXT = "#1c3446", "#14222f", "#1f5a60", "#e9ba73"
TRACKS = (("Cues", "#55ebf0"), ("Fades", "#ab8afa"), ("Movement", "#b48cff"), ("Color", "#6f9bff"),
          ("Intensity", "#5de1a0"), ("Markers", "#e9ba73"))
KIND_TRACK = {"movement": 2, "colour": 3, "intensity": 4}
BLOCK = {"movement": "#3a2a5c", "colour": "#15294a", "intensity": "#1d4a3a"}
LOW_ROW, FULL_ROW = 44, 74            # a track in a 720 px and a 1024 px high window (Figma: 66 + 8)
TALL_WINDOW = 960                     # from here the inspector stacks its fields, as in the frame
SNAP_LABELS = {0.0: "Snap off", .1: "Snap 0.1 s", .5: "Snap 0.5 s", 1.0: "Snap 1 s", 5.0: "Snap 5 s"}
INSPECT = (("Start", "start"), ("Wait", "wait"), ("Fade in", "fade_in"), ("Fade out", "fade_out"),
           ("Delay", "delay"), ("Follow", "follow"))
NONE = "—"


def cue_label(app, key):
    return app.cue_names.get(key, f"Bank {key[0]} · Cue {key[1] + 1}")


def number(value):
    return f"{round(value, 3):.3f}".rstrip("0").rstrip(".")


def seconds_text(value):
    return f"{number(value)} s"


def start_text(value):
    """00:12.0, with as many decimals as the time has, so applying it unchanged never moves a cue."""
    minutes = int(value // 60)
    rest = number(value - minutes * 60)
    whole, _, part = rest.partition(".")
    return f"{minutes:02}:{int(whole):02}.{part or '0'}"


def parse_time(text):
    """Seconds from "2.5", "2.5 s" or "01:12.5"; None for a blank field, a dash or the default."""
    text = text.strip().lower()
    if not text or text in (NONE, "-") or text.startswith("default"):
        return None
    if text.endswith("s"):
        text = text[:-1].strip()
    minutes, colon, rest = text.partition(":")
    if colon:
        if not minutes.isdigit() or not 0 <= float(rest) < 60:
            raise ValueError("time")
        return int(minutes) * 60 + float(rest)
    return float(text)


def split_caption(text, room, measure, lines, cut=False):
    """``text`` on at most ``lines`` lines of ``room`` pixels, broken between words. None when it does not
    fit, or with ``cut`` the last line ends in "…". A no-break space keeps a number with its unit."""
    done, words = [], [word for word in text.split(" ") if word]
    while words and len(done) < lines:
        last = len(done) == lines - 1
        line = words.pop(0)
        while words and measure(f"{line} {words[0]}") <= room:
            line += " " + words.pop(0)
        if measure(line) > room or (last and words):
            if not cut:
                return None
            line = " ".join([line] + words)
            words = []
            while line and measure(line.rstrip(" ·") + "…") > room:
                line = line[:-1]
            line = line.rstrip(" ·") + "…"
        done.append(line.rstrip(" ·"))
    return "\n".join(done).replace("\u00a0", " ")


class TimelineWorkspace:
    def __init__(self, page, app):
        self.app = app
        self.zoom = 1.0
        self.selected = None
        self.selected_layer = None
        self.signature = None
        self.drag = None
        self.row, self.ruler, self.gutter = LOW_ROW, 30, 112
        self.low, self.inset = LOW_ROW, 7
        actions = workspace_header(page, "Programming / cue sequence", "Timeline", "Sequence")
        self.subtitle = actions.subtitle
        self.inspector_button = ttk.Button(actions, text="Hide inspector", style="Key.TButton",
                                           command=self.toggle_inspector)
        self.inspector_button.pack(side="right")
        ttk.Button(actions, text="＋ Add cue", style="Primary.Key.TButton",
                   command=self.add_cue).pack(side="right", padx=(0, 10))

        transport_card = card(page, "00:00.0")
        transport_card.pack(fill="x", padx=8)
        self.clock = transport_card.title
        self.transport_tag = transport_card.tag
        transport = fluid_text.flow(ttk.Frame(transport_card.body))
        transport.pack(fill="x")

        def key(text, command, style="Key.TButton"):
            button = ttk.Button(transport, text=text, style=style, command=command)
            button.pack(side="left", padx=(0, 8))
            return button
        key("Play", self.play, "Primary.Key.TButton")
        key("Hold", app.hold_cue)
        key("Stop", app.stop_playback)
        key("Start", self.reset)
        self.loop_var = tk.BooleanVar(value=False)
        self.loop_button = key("Loop", lambda: (self.loop_var.set(not self.loop_var.get()), self.set_loop()))
        self.snap_var = tk.StringVar(value=SNAP_LABELS[1.0])
        snap = ttk.Combobox(transport, textvariable=self.snap_var, state="readonly", width=10,
                            values=list(SNAP_LABELS.values()))
        snap.pack(side="left", padx=(0, 8))
        snap.bind("<<ComboboxSelected>>", lambda _e: self.set_snap())
        key("−", lambda: self.set_zoom(self.zoom / 1.25))
        self.zoom_label = ttk.Label(transport, text="100%", width=6, anchor="center", style="Accent.TLabel")
        self.zoom_label.pack(side="left", padx=(0, 8))
        key("+", lambda: self.set_zoom(self.zoom * 1.25))
        key("Fit timeline", lambda: self.set_zoom(1.0))

        self.middle = ttk.Frame(page)
        self.middle.pack(fill="both", expand=True, padx=8, pady=(12, 8))
        sequence_card = card(self.middle, "Sequence")
        sequence_card.pack(side="left", fill="both", expand=True)
        self.summary = sequence_card.tag
        sequence = sequence_card.body
        self.hint = ttk.Label(sequence, style="Muted.TLabel", justify="left",
                              text="Drag blocks to move · drag fade handles to resize · click an effect to edit")
        wrap_in(self.hint, sequence).pack(side="bottom", anchor="w", pady=(6, 0))
        scroll = ttk.Scrollbar(sequence, orient="horizontal")
        scroll.pack(side="bottom", fill="x")
        self.canvas = tk.Canvas(sequence, height=self.ruler + len(TRACKS) * self.row, width=300,
                                background=CANVAS, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        scroll.configure(command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=scroll.set)
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.motion)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Configure>", lambda _e: self.redraw(force=True))

        self.sequence_card = sequence_card
        self.inspector_card = card(self.middle, "Cue inspector")
        self.inspector_card.pack(side="right", fill="y", padx=(12, 0), before=sequence_card)
        inspector = self.inspector_card.body
        self.inspector_tag = self.inspector_card.tag
        ttk.Frame(inspector, width=290, height=1).pack()
        self.inspector_title = ttk.Label(inspector, style="CueTitle.TLabel", justify="left")
        self.inspector_title.pack(anchor="w")
        self.inspector_subtitle = ttk.Label(inspector, style="Muted.TLabel", justify="left")
        self.inspector_subtitle.pack(anchor="w", pady=(0, 4))
        fields = self.field_grid = ttk.Frame(inspector)
        fields.pack(fill="x")
        fields._own_layout = True                  # fit_height picks one or two columns
        self.fields, self.field_cells, self.stacked = {}, [], None
        for label, name in INSPECT:
            cell = ttk.Frame(fields)
            ttk.Label(cell, text=label, style="Muted.TLabel").pack(anchor="w")
            var = self.fields[name] = tk.StringVar()
            entry = ttk.Entry(cell, textvariable=var, width=10)
            entry.pack(fill="x")
            entry.bind("<Return>", lambda _e: self.update_cue())
            self.field_cells.append(cell)
        self.wait = tk.DoubleVar(value=0)          # older callers set the wait here
        self.wait.trace_add("write", lambda *_: self.fields["wait"].set(self._wait_text()))
        self.edit_buttons = []
        rows = ((("Apply timing", self.update_cue, "Primary.Key.TButton"), ("Update cue", self.rerecord, "Key.TButton")),
                (("GO this cue", self.go_selected, "Key.TButton"),),
                (("Earlier", lambda: self.move(-1), "Key.TButton"), ("Later", lambda: self.move(1), "Key.TButton"),
                 ("Remove", self.remove, "Key.TButton")))
        for index, row in enumerate(rows):
            holder = ttk.Frame(inspector)
            holder.pack(fill="x", pady=(8 if not index else 6, 0))
            for column, (text, command, style) in enumerate(row):
                button = ttk.Button(holder, text=text, style=style, command=command)
                button.grid(row=0, column=column, sticky="ew", padx=(0 if not column else 6, 0))
                holder.columnconfigure(column, weight=1)
                self.edit_buttons.append(button)
        # Only a cue that recorded effects shows this part (the frame's cue has none).
        self.layer_box = ttk.Frame(inspector)
        ttk.Label(self.layer_box, text="Effects in this cue", style="Section.TLabel").pack(anchor="w", pady=(8, 2))
        self.layer_list = tk.Listbox(self.layer_box, height=3, activestyle="none", exportselection=False,
                                     background="#0d1823", foreground="#d8e6f2", selectbackground="#1f5a60",
                                     highlightthickness=0, borderwidth=0)
        self.layer_list.pack(fill="x")
        self.layer_list.bind("<<ListboxSelect>>", lambda _e: self.choose_layer_from_list())
        layer_row = ttk.Frame(self.layer_box)
        layer_row.pack(fill="x", pady=(3, 0))
        ttk.Label(layer_row, text="Rate", style="Muted.TLabel").pack(side="left")
        self.layer_rate = tk.StringVar()
        ttk.Entry(layer_row, textvariable=self.layer_rate, width=4).pack(side="left", padx=(2, 6))
        ttk.Label(layer_row, text="Depth", style="Muted.TLabel").pack(side="left")
        self.layer_depth = tk.StringVar()
        ttk.Entry(layer_row, textvariable=self.layer_depth, width=4).pack(side="left", padx=(2, 6))
        layer_row = ttk.Frame(self.layer_box)
        layer_row.pack(fill="x", pady=(4, 0))
        self.layer_buttons = []
        for text, command in (("Apply", self.apply_layer), ("Remove", self.remove_layer)):
            button = ttk.Button(layer_row, text=text, style="Compact.TButton", width=0, command=command)
            button.pack(side="left", padx=(0, 2))
            self.layer_buttons.append(button)
        self.note = ttk.Label(inspector, style="Muted.TLabel", justify="left")
        self.note.pack(anchor="w", pady=(6, 0))
        self.fit_height()
        import responsive
        responsive.on_room(page, self.fit_room)
        self.load_settings()
        self.tick()

    # ----- state ------------------------------------------------------
    def status(self):
        return self.app.timeline_status()

    def timing(self, key):
        try:
            return cue_playback.timing_for(self.app, key)
        except (tk.TclError, ValueError):
            return 0.0, 0.0, 0.0, None

    def _wait_text(self):
        try:
            return seconds_text(float(self.wait.get()))
        except (tk.TclError, ValueError):
            return ""

    def load_settings(self):
        app = self.app
        self.loop_var.set(bool(app.timeline_loop))
        self.paint_loop()
        self.snap_var.set(SNAP_LABELS.get(float(app.timeline_snap), SNAP_LABELS[1.0]))

    def set_snap(self):
        value = next(v for v, label in SNAP_LABELS.items() if label == self.snap_var.get())
        self.app.edit_show(lambda: setattr(self.app, "timeline_snap", value))

    def set_loop(self):
        value = bool(self.loop_var.get())
        if self.app.edit_show(lambda: setattr(self.app, "timeline_loop", value) or True) is None:
            self.loop_var.set(not value)
        self.paint_loop()

    def paint_loop(self):
        set_options(self.loop_button, style="Active.Key.TButton" if self.loop_var.get() else "Key.TButton")

    def set_zoom(self, zoom):
        self.zoom = max(.25, min(8.0, zoom))
        set_options(self.zoom_label, text=f"{round(self.zoom * 100)}%")
        self.redraw(force=True)

    def toggle_inspector(self):
        if self.inspector_card.winfo_manager():
            self.inspector_card.pack_forget()
            set_options(self.inspector_button, text="Show inspector")
        else:
            self.place_inspector()
            set_options(self.inspector_button, text="Hide inspector")
        self.redraw(force=True)

    def place_inspector(self):
        """Beside the sequence; under it on a narrow page (large text on a small screen)."""
        under = getattr(self, "inspector_under", False)
        self.inspector_card.pack(side="bottom" if under else "right", fill="x" if under else "y",
                                 padx=(0 if under else 12, 0), pady=(12 if under else 0, 0),
                                 before=self.sequence_card)

    def fit_room(self, width):
        under = width < 860
        if under != getattr(self, "inspector_under", False):
            self.inspector_under = under
            if self.inspector_card.winfo_manager():
                self.place_inspector()

    def fit_height(self):
        """Track height and inspector layout for the window's height. They depend on the window and the
        text size only, never on this page's own size, so they cannot chase each other."""
        height = self.canvas.winfo_toplevel().winfo_height()
        low, full, tall = ds.SYSTEM.px(LOW_ROW), ds.SYSTEM.px(FULL_ROW), ds.SYSTEM.px(TALL_WINDOW)
        self.low = max(low, min(full, (height - ds.SYSTEM.px(580)) // len(TRACKS)))
        self.ruler, self.gutter = ds.SYSTEM.px(30), ds.SYSTEM.px(112)
        set_options(self.canvas, height=self.ruler + len(TRACKS) * self.low)
        for label in (self.inspector_title, self.inspector_subtitle, self.note):
            set_options(label, wraplength=ds.SYSTEM.px(290))      # a long cue name must not widen the card
        stacked = height >= tall
        if stacked == self.stacked:
            return
        self.stacked = stacked
        columns = 1 if stacked else 2
        for index, cell in enumerate(self.field_cells):
            cell.grid(row=index // columns, column=index % columns, sticky="ew", pady=(0, 4),
                      padx=(8 if index % columns else 0, 0))
        self.field_grid.columnconfigure(0, weight=1, uniform="" if stacked else "fields")
        self.field_grid.columnconfigure(1, weight=0 if stacked else 1, uniform="" if stacked else "fields")

    def tick(self):
        try:
            visible = self.canvas.winfo_viewable()
            if visible:
                self.refresh()
            playing = visible and self.status()["running"] and not self.status()["paused"]
        except tk.TclError:
            return
        # Smooth playhead while playing; a slow check otherwise keeps CPU near zero.
        self.canvas.after(100 if playing else 300 if visible else 700, self.tick)

    def refresh(self):
        app = self.app
        status = self.status()
        if self.loop_var.get() != bool(app.timeline_loop) or self.snap_var.get() != SNAP_LABELS.get(
                float(app.timeline_snap), SNAP_LABELS[1.0]):
            self.load_settings()                    # undo / show open changed them
        length = timeline_model.length(app.cue_stack, self.timing)
        clock = str(status["clock"])
        set_options(self.clock, text=f"{format_clock(status['position'])} / {format_clock(length)}  ·  "
                                     f"{clock[:1].upper()}{clock[1:]} clock")
        state = "HELD" if status["paused"] else "PLAYING" if status["running"] else "STOPPED"
        set_options(self.transport_tag, text=state + (" · LOOP" if app.timeline_loop else ""))
        count = len(app.cue_stack)
        set_options(self.summary, text=f"{format_clock(length)} · {count} CUE{'S' if count != 1 else ''}")
        if self.selected is not None and self.selected >= count:
            self.selected = None
        if self.selected is None and self.layer_box.winfo_manager():
            self.layer_box.pack_forget()
        self.fit_height()
        self.redraw()
        self.refresh_inspector(status)

    # ----- drawing ----------------------------------------------------
    def scale(self, length):
        width = max(300, self.canvas.winfo_width())
        return (width - self.gutter - 24) / max(30.0, length + 5) * self.zoom

    def cue_layers(self, key):
        return self.app.cue_effects.get(key, [])

    def redraw(self, force=False):
        app, c = self.app, self.canvas
        if self.drag and self.drag.get("moved"):
            return                                   # the drag preview owns the canvas
        status = self.status()
        stack = tuple(app.cue_stack)
        keys = [entry[:2] for entry in stack]
        timings = tuple(self.timing(key) for key in keys)
        layers = tuple(tuple((l["id"], l["shape"], l.get("rate"), len(l.get("targets", ())) or l.get("group", ""))
                             for l in self.cue_layers(key)) for key in keys)
        names = tuple(cue_label(app, key) for key in keys)
        signature = (stack, names, timings, layers, status["index"], app.active_cue, self.selected,
                     self.selected_layer, c.winfo_width(), c.winfo_height(), self.zoom)
        if signature == self.signature and not force:
            # Only the playhead moved: shift its three items instead of redrawing everything.
            self.place_playhead(status["position"])
            return
        self.signature = signature
        c.delete("all")
        length = timeline_model.length(stack, self.timing)
        pps = self.scale(length)
        spans = timeline_model.spans(stack, self.timing)
        end = max([e for _, e in spans] + [30.0])
        width = self.gutter + end * pps + 24
        # The tracks share the canvas: the inspector beside it may make the card taller.
        self.row = max(self.low, min(ds.SYSTEM.px(FULL_ROW + 16), (c.winfo_height() - self.ruler) // len(TRACKS)))
        self.inset = max(7, round(self.row * .15))
        height = max(self.ruler + len(TRACKS) * self.row, c.winfo_height())
        c.configure(scrollregion=(0, 0, width, height))
        c.create_rectangle(0, 0, width, self.ruler, fill=RULER, outline="")
        bottom = self.ruler + len(TRACKS) * self.row
        for row, (label, colour) in enumerate(TRACKS):
            y = self.ruler + row * self.row
            c.create_rectangle(self.gutter - 6, y + 4, width - 2, y + self.row - 4, fill=ROW, outline="#2a4157")
            c.create_oval(4, y + self.row / 2 - 4, 12, y + self.row / 2 + 4, fill=colour, outline="")
            c.create_text(20, y + self.row / 2, text=label, anchor="w", fill="#a1b4c6", font=("Segoe UI", 9))
        step = tick_step(pps, ds.SYSTEM.px(56))
        second = 0
        while second <= end:
            x = self.gutter + second * pps
            c.create_line(x, self.ruler - 5, x, bottom - 4, fill="#1a2836")
            c.create_text(x + 3, self.ruler / 2, text=f"{second:02}s" if end < 100 else format_clock(second)[:5],
                          anchor="w", fill="#a1b4c6", font=("Segoe UI", 8))
            second += step
        self.pps, self.height, self.spans = pps, bottom, spans
        if not stack:
            self.playhead = None
            c.create_text(self.gutter + 12, self.ruler + self.row / 2, anchor="w", fill="#a1b4c6",
                          width=max(160, c.winfo_width() - self.gutter - 24),
                          text="No cues in the sequence yet. Store cues, then choose ＋ Add cue.")
            return
        upcoming = status["index"] if status["index"] < len(stack) else None
        for index, (key, (start, stop)) in enumerate(zip(keys, spans)):
            self.draw_cue(index, key, start, stop, status, upcoming, names[index], timings[index])
        self.playhead = (c.create_line(0, self.ruler - 4, 0, height, fill="#55ebf0", width=2),
                         c.create_rectangle(0, 2, 0, self.ruler - 6, fill="#14323f", outline="#55ebf0"),
                         c.create_text(0, (self.ruler - 4) / 2, fill="#55ebf0", font=("Segoe UI", 8, "bold")))
        self.playhead_text = None
        self.place_playhead(status["position"])

    def draw_cue(self, index, key, start, stop, status, upcoming, name, timing):
        c, pps, app = self.canvas, self.pps, self.app
        x0, x1 = self.gutter + start * pps + 1, self.gutter + stop * pps - 1
        tag = f"cue{index}"
        # Cues track
        y = self.ruler
        active = index == status["index"] - 1 and app.active_cue == key
        fill = ACTIVE if active else FIRED if index < status["index"] else CUE
        selected = index == self.selected
        # Figma 88:1447-1453: normal, selected and running (green) blocks
        outline = "#55ebf0" if selected else "#5de1a0" if active else NEXT if index == upcoming else "#2a4157"
        c.create_rectangle(x0, y + self.inset, x1, y + self.row - self.inset, fill=fill, outline=outline,
                           width=2 if selected or active or index == upcoming else 1, tags=(tag, "cueblock"))
        self.block_text((name,), x0, x1, y, tag, lines=2)
        # Fades: delay (dashed), fade-in rising edge, fade-out drop for intensity
        fade_in, fade_out, delay, follow = timing
        fy, foot = self.ruler + self.row + self.inset, self.ruler + 2 * self.row - self.inset
        c.create_rectangle(x0, fy, x1, foot, fill="#161f33", outline="#2a4157", tags=(tag,))
        fx0 = min(x1, x0 + delay * pps)
        if delay:
            c.create_line(x0, (fy + foot) / 2, fx0, (fy + foot) / 2, fill="#8ba5bc", dash=(3, 3), tags=(tag,))
        fx1 = min(x1 - 3, fx0 + max(fade_in, .05) * pps)
        c.create_polygon(fx0, foot - 1, fx1, fy + 1, fx1, foot - 1, fill="#263648", outline="#ab8afa", tags=(tag,))
        if fade_out:
            ox1 = min(x1, fx0 + fade_out * pps)
            c.create_line(fx0, fy + 2, ox1, foot - 2, fill="#6b5aa8", dash=(2, 2), tags=(tag,))
        c.create_rectangle(fx1 - 3, fy + 1, fx1 + 3, foot - 1, fill="#ab8afa", outline="",
                           tags=(f"fade{index}", "fadehandle"))
        full = f"{fade_in:g}/{fade_out:g} s" + (f" +{delay:g}" if delay else "")
        captions = (full, f"{fade_in:g} s") if fade_in != fade_out or delay else (f"{fade_in:g} s",)
        after = (fx1 + 4, x1) if x1 - fx1 >= fx1 - x0 else (fx0, fx1 - 4)
        self.block_text(captions, *after, self.ruler + self.row, tag, whole=True)
        # Effect tracks
        for kind, track in KIND_TRACK.items():
            layers = [l for l in self.cue_layers(key) if fx.KIND_OF.get(l["shape"]) == kind]
            if not layers:
                continue
            ty = self.ruler + track * self.row
            lane = (self.row - 2 * self.inset + 2) / len(layers)
            for lane_index, layer in enumerate(layers):
                ly = ty + self.inset - 1 + lane_index * lane
                selected_layer = selected and self.selected_layer == layer["id"]
                fx_tag = f"fx{index}:{layer['id']}"
                c.create_rectangle(x0, ly + 1, x1, ly + lane - 1, fill=BLOCK[kind],
                                   outline="#55ebf0" if selected_layer else "#4a5f7a",
                                   width=2 if selected_layer else 1, tags=(fx_tag, "fxblock"))
                count = len(layer.get("targets", ())) or f"group {layer.get('group')}"
                name_ = layer.get("name") or layer["shape"]
                if lane >= ds.SYSTEM.px(18):
                    self.block_text((f"{name_} · {count} · {layer.get('rate', .5):g} Hz", name_), x0, x1,
                                    ly - (self.row - lane) / 2, fx_tag)
        # Markers: when the cue fires, and what fires it
        ty = self.ruler + 5 * self.row
        at = format_clock(start)
        wait = f"wait\u00a0{app.cue_stack[index][2]:g}\u00a0s" if index else "start"
        then = "" if follow is None else f"follow\u00a0{follow:g}\u00a0s"
        c.create_rectangle(x0, ty + self.inset, x1, ty + self.row - self.inset, fill="#3b3020", outline="#7a6a40", tags=(tag,))
        self.block_text((" · ".join(filter(None, (at, wait, then))), f"{at} · {wait}", at), x0, x1, ty, tag, lines=2)

    def caption_font(self):
        import tkinter.font as tkfont
        # measured in the font the canvas really draws with (the design system remaps it), per size
        key = ds.SYSTEM.scale
        if getattr(self, "_block_font_key", None) != key:
            self._block_font = tkfont.Font(root=self.canvas, font=ds.SYSTEM.legacy_font(("Segoe UI", 8)))
            self._block_font_key = key
        return self._block_font

    def block_text(self, captions, x0, x1, y, tag, lines=1, whole=False):
        """A block's caption, centred and measured in its font. ``captions`` go from the longest wording to
        the shortest: the first that fits is used, on two lines where the track is high enough. Only
        when none fits does the last one end in "…" (never with ``whole``), instead of being cut
        mid-letter; the full name is in the Cue inspector."""
        font = self.caption_font()
        room = x1 - x0 - 10
        if room < font.measure("0" if whole else "Ab…"):
            return
        if (self.row - 2 * self.inset - 4) < 2 * font.metrics("linespace"):
            lines = 1
        shown = None
        for text in captions:
            shown = split_caption(text, room, font.measure, 1) or split_caption(text, room, font.measure, lines)
            if shown:
                break
        if not shown:
            if whole:
                return
            shown = split_caption(captions[-1], room, font.measure, lines, cut=True)
        self.canvas.create_text((x0 + x1) / 2, y + self.row / 2, text=shown, anchor="center", justify="center",
                                fill="#edf6fd", font=("Segoe UI", 8), tags=(tag,))

    def place_playhead(self, position):
        playhead = getattr(self, "playhead", None)
        if not playhead:
            return
        c, x = self.canvas, self.gutter + position * self.pps
        line, box, label = playhead
        if abs(c.coords(line)[0] - x) < .5:
            return
        c.coords(line, x, self.ruler - 4, x, self.height)
        half = ds.SYSTEM.px(24)
        c.coords(box, x - half, 2, x + half, self.ruler - 6)
        c.coords(label, x, (self.ruler - 4) / 2)
        text = format_clock(position)[:5]
        if text != self.playhead_text:
            c.itemconfigure(label, text=text)
            self.playhead_text = text

    # ----- mouse: select, drag cues, resize fades, pick effects ---------------------
    def hit(self, event):
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        found = {}
        for item in self.canvas.find_overlapping(x - 2, y - 2, x + 2, y + 2):
            for tag in self.canvas.gettags(item):
                if tag.startswith("fade") and tag[4:].isdigit():
                    found.setdefault("fade", int(tag[4:]))
                elif tag.startswith("fx") and ":" in tag:
                    index, layer = tag[2:].split(":")
                    found.setdefault("fx", (int(index), int(layer)))
                elif tag.startswith("cue") and tag[3:].isdigit():
                    found.setdefault("cue", int(tag[3:]))
        return x, found

    def press(self, event):
        x, found = self.hit(event)
        if "fade" in found:
            index = found["fade"]
            self.select(index)
            self.drag = {"kind": "fade", "index": index, "x": x, "moved": False}
        elif "fx" in found:
            index, layer = found["fx"]
            self.select(index, layer=layer)
            self.drag = {"kind": "cue", "index": index, "x": x, "moved": False}
        elif "cue" in found:
            self.select(found["cue"])
            self.drag = {"kind": "cue", "index": found["cue"], "x": x, "moved": False}
        else:
            self.drag = None

    def motion(self, event):
        drag = self.drag
        if not drag:
            return
        x = self.canvas.canvasx(event.x)
        dx = x - drag["x"]
        if abs(dx) < 3 and not drag["moved"]:
            return
        drag["moved"] = True
        tag = f"cue{drag['index']}" if drag["kind"] == "cue" else f"fade{drag['index']}"
        moved = drag.get("shown", 0.0)
        items = list(self.canvas.find_withtag(tag))
        if drag["kind"] == "cue":
            items += [i for i in self.canvas.find_withtag("fxblock")
                      if any(t.startswith(f"fx{drag['index']}:") for t in self.canvas.gettags(i))]
            items += list(self.canvas.find_withtag(f"fade{drag['index']}"))
        for item in set(items):
            self.canvas.move(item, dx - moved, 0)
        drag["shown"] = dx
        seconds = dx / self.pps
        if drag["kind"] == "cue":
            start = timeline_model.starts(self.app.cue_stack)[drag["index"]] + seconds
            set_options(self.note, text=f"Move to {format_clock(timeline_model.snap(max(0, start), self.app.timeline_snap))}")
        else:
            key = self.app.cue_stack[drag["index"]][:2]
            fade_in = max(0.0, self.timing(key)[0] + seconds)
            set_options(self.note, text=f"Fade in {timeline_model.snap(fade_in, min(self.app.timeline_snap, .5) or 0):g} s")

    def release(self, event):
        drag, self.drag = self.drag, None
        if not drag or not drag["moved"]:
            return
        seconds = drag.get("shown", 0.0) / self.pps
        app = self.app
        if drag["kind"] == "cue":
            index = drag["index"]
            start = timeline_model.starts(app.cue_stack)[index] + seconds
            try:
                stack, new_index = timeline_model.move(app.cue_stack, index, start, app.timeline_snap)
            except (ValueError, IndexError) as exc:
                set_options(self.note, text=str(exc))
                self.redraw(force=True)
                return
            if app.edit_show(lambda: setattr(app, "cue_stack", stack)) is not None or app.cue_stack == stack:
                self.selected = new_index
                set_options(self.note, text=f"Moved to {format_clock(timeline_model.starts(stack)[new_index])}")
        else:
            key = app.cue_stack[drag["index"]][:2]
            fade_in = timeline_model.snap(max(0.0, self.timing(key)[0] + seconds), min(app.timeline_snap, .5))
            try:
                app.set_cue_timing(key, fade_in=min(fade_in, cue_playback.MAX_FADE))
                set_options(self.note, text=f"Fade in {fade_in:g} s")
            except ValueError as exc:
                set_options(self.note, text=str(exc))
        self.edited(stop=drag["kind"] == "cue")

    def click(self, event):                # kept for callers that only select
        _x, found = self.hit(event)
        if "cue" in found:
            self.select(found["cue"])

    def select(self, index, layer=None):
        self.selected = index
        self.selected_layer = layer
        key = self.app.cue_stack[index][:2]
        self.wait.set(self.app.cue_stack[index][2])
        fade_in, fade_out, delay, follow = self.timing(key)
        own = self.app.cue_timing.get(key, {})
        default = lambda name, value: f"Default · {seconds_text(value)}" if own.get(name) is None else seconds_text(value)
        values = {"start": start_text(timeline_model.starts(self.app.cue_stack)[index]),
                  "wait": seconds_text(self.app.cue_stack[index][2]),
                  "fade_in": default("fade_in", fade_in), "fade_out": default("fade_out", fade_out),
                  "delay": seconds_text(delay) if delay else NONE,
                  "follow": NONE if follow is None else seconds_text(follow)}
        for name, var in self.fields.items():
            var.set(values[name])
        self.fill_layers(key)
        self.redraw(force=True)
        self.refresh_inspector(self.status())

    def fill_layers(self, key):
        self.layer_list.delete(0, tk.END)
        self.layer_ids = []
        for layer in self.cue_layers(key):
            count = len(layer.get("targets", ())) or f"group {layer.get('group')}"
            self.layer_list.insert(tk.END, f"FX {layer['id']:02} · {layer.get('name') or layer['shape']} · "
                                           f"{count} · {layer.get('rate', .5):g} Hz")
            self.layer_ids.append(layer["id"])
        if self.layer_ids:
            self.layer_box.pack(fill="x", before=self.note)
        else:
            self.layer_box.pack_forget()
        if self.selected_layer in self.layer_ids:
            row = self.layer_ids.index(self.selected_layer)
            self.layer_list.selection_set(row)
            layer = self.cue_layers(key)[row]
            self.layer_rate.set(f"{layer.get('rate', .5):g}")
            self.layer_depth.set(f"{layer.get('depth', 50):g}")
        else:
            self.layer_rate.set("")
            self.layer_depth.set("")

    def choose_layer_from_list(self):
        selection = self.layer_list.curselection()
        if selection and self.selected is not None:
            self.select(self.selected, layer=self.layer_ids[selection[0]])

    # ----- inspector --------------------------------------------------
    def refresh_inspector(self, status):
        app = self.app
        index = self.selected
        if index is None:
            title, subtitle, tag = "No cue selected", "Click a cue on the timeline to edit it.", ""
            heading = "Sequence · no cue selected"
        else:
            key = app.cue_stack[index][:2]
            title = f"{index + 1:02} · {cue_label(app, key)}"
            state = ("On stage" if index == status["index"] - 1 and app.active_cue == key
                     else "Next" if index == status["index"] else "Fired" if index < status["index"] else "Queued")
            subtitle = f"Bank {key[0]} · Executor {key[1] + 1} · {state}"
            tag = state.upper()
            heading = f"Sequence · cue {index + 1:02} {cue_label(app, key)} selected"
        set_options(self.inspector_title, text=title)
        set_options(self.subtitle, text=heading)
        set_options(self.inspector_subtitle, text=subtitle)
        set_options(self.inspector_tag, text=tag)
        state = ["!disabled"] if index is not None else ["disabled"]
        for button in self.edit_buttons:
            button.state(state)
        layer_state = ["!disabled"] if index is not None and self.selected_layer is not None else ["disabled"]
        for button in self.layer_buttons:
            button.state(layer_state)

    # ----- actions ----------------------------------------------------
    def reset(self):
        self.app.timeline_stop()

    def play(self):
        if self.app.command_allowed("play"):
            self.app.timeline_play()

    def go_selected(self):
        if self.selected is not None:
            self.app.timeline_jump(self.selected)

    def edited(self, stop=True):
        if stop:
            self.app.timeline_stop()
        self.app.timeline_refresh()
        self.redraw(force=True)
        if self.selected is not None and self.selected < len(self.app.cue_stack):
            self.select(self.selected, layer=self.selected_layer)

    def update_cue(self):
        """Apply the inspector: start/wait move the cue in the sequence; fades, delay and follow are
        the cue's own timing (blank fades = console defaults, blank follow = manual)."""
        if self.selected is None:
            return False
        app = self.app
        index = self.selected
        key = app.cue_stack[index][:2]
        try:
            numbers = {}
            for name, var in self.fields.items():
                numbers[name] = parse_time(var.get())
            old_start = timeline_model.starts(app.cue_stack)[index]
            old_wait = app.cue_stack[index][2]
            if numbers["wait"] is not None and numbers["wait"] != old_wait:
                start = old_start - old_wait + numbers["wait"]
            elif numbers["start"] is not None:
                start = numbers["start"]
            else:
                start = old_start
            if not 0 <= start <= 36000:
                raise ValueError("Start must be 0-36000 s")
            stack, new_index = timeline_model.move(app.cue_stack, index, start)
            timing = {"fade_in": numbers["fade_in"], "fade_out": numbers["fade_out"],
                      "delay": numbers["delay"] or 0.0, "follow": numbers["follow"]}
            checked = cue_playback.validate_timing(timing)
        except ValueError as exc:
            text = str(exc) if "must" in str(exc) or "apart" in str(exc) else "Times are seconds, e.g. 2.5, or minutes and seconds, e.g. 01:12.5"
            set_options(self.note, text=text)
            if self.note.winfo_ismapped() is False:
                messagebox.showerror("Update cue", text, parent=self.canvas)
            return False

        def change():
            app.cue_stack = stack
            app.cue_timing[key] = checked
            return True

        if app.edit_show(change) is None:
            return False
        self.selected = new_index
        set_options(self.note, text=f"Updated {cue_label(app, key)}.")
        self.edited()
        return True

    def rerecord(self):
        """Update cue: re-record the selected cue from the current look and effects."""
        if self.selected is None:
            return False
        key = self.app.cue_stack[self.selected][:2]
        if self.app.update_cue(key):
            set_options(self.note, text=f"Re-recorded {cue_label(self.app, key)} from the current look.")
            self.edited(stop=False)
            return True
        return False

    def apply_layer(self):
        """Edit a recorded layer's rate and depth in the selected cue (live layers glide on recall)."""
        if self.selected is None or self.selected_layer is None:
            return False
        app = self.app
        key = app.cue_stack[self.selected][:2]
        try:
            rate, depth = float(self.layer_rate.get()), float(self.layer_depth.get())
            layers = []
            for layer in self.cue_layers(key):
                if layer["id"] == self.selected_layer:
                    layer = fx.EffectLayer.from_settings({**layer, "rate": rate, "depth": depth}).settings()
                layers.append(layer)
        except ValueError as exc:
            set_options(self.note, text=str(exc) if "must" in str(exc) else "Rate and depth are numbers")
            return False
        if app.edit_show(lambda: app.cue_effects.__setitem__(key, layers) or True) is None:
            return False
        if app.active_cue == key and app.effects.get(self.selected_layer) is not None:
            app.effects.update(self.selected_layer, rate=rate, depth=depth)   # live: glides, no restart
        self.edited(stop=False)
        return True

    def remove_layer(self):
        if self.selected is None or self.selected_layer is None:
            return False
        app = self.app
        key = app.cue_stack[self.selected][:2]
        layers = [layer for layer in self.cue_layers(key) if layer["id"] != self.selected_layer]
        if app.edit_show(lambda: app.cue_effects.__setitem__(key, layers) or True) is None:
            return False
        self.selected_layer = None
        self.edited(stop=False)
        return True

    def move(self, direction):
        index = self.selected
        if index is None:
            return
        app = self.app
        stack, other = timeline_model.reorder(app.cue_stack, index, direction)
        if other == index:
            return
        if app.edit_show(lambda: setattr(app, "cue_stack", stack) or True) is None:
            return
        self.selected = other
        self.edited()

    def remove(self):
        if self.selected is None:
            return
        app = self.app
        index = self.selected
        stack = timeline_model.remove(app.cue_stack, index)
        if app.edit_show(lambda: setattr(app, "cue_stack", stack) or True) is None:
            return
        self.selected = None
        self.edited()

    def add_cue(self):
        app = self.app
        keys = sorted(app.cues)
        if not keys:
            messagebox.showinfo("Add cue", "Store a cue first, then add it to the sequence.", parent=self.canvas)
            return
        if len(app.cue_stack) >= 1000:
            messagebox.showerror("Add cue", "Cue sequence limit reached.", parent=self.canvas)
            return
        dialog = tk.Toplevel(self.canvas)
        dialog.title("Add cue")
        dialog.transient(self.canvas.winfo_toplevel())
        frame = ttk.Frame(dialog, padding=12)
        frame.pack(fill="both", expand=True)
        labels = [f"{cue_label(app, key)}  (Bank {key[0]} · Executor {key[1] + 1})" for key in keys]
        choice = tk.StringVar(value=labels[0])
        wait = tk.DoubleVar(value=5.0)
        ttk.Label(frame, text="Stored cue").grid(row=0, column=0, sticky="w")
        ttk.Combobox(frame, textvariable=choice, values=labels, state="readonly", width=40).grid(row=0, column=1)
        ttk.Label(frame, text="Wait before (s)").grid(row=1, column=0, sticky="w", pady=6)
        ttk.Spinbox(frame, from_=0, to=3600, increment=.5, textvariable=wait, width=8).grid(row=1, column=1, sticky="w")
        position = "after the selected cue" if self.selected is not None else "at the end"
        ttk.Label(frame, text=f"Adds the cue {position} of the sequence; later cues keep their times.",
                  style="Muted.TLabel").grid(row=2, column=0, columnspan=2, sticky="w")

        def confirm():
            try:
                seconds = float(wait.get())
                if not 0 <= seconds <= 3600:
                    raise ValueError
            except (tk.TclError, ValueError):
                messagebox.showerror("Add cue", "Enter a wait from 0 to 3600 seconds.", parent=dialog)
                return
            key = keys[labels.index(choice.get())]
            at = len(app.cue_stack) if self.selected is None else self.selected + 1
            stack, index = timeline_model.insert(app.cue_stack, key, at, seconds)
            if app.edit_show(lambda: setattr(app, "cue_stack", stack) or True) is None:
                return
            self.selected = index
            dialog.destroy()
            self.edited()

        buttons = ttk.Frame(frame)
        buttons.grid(row=3, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="right")
        ttk.Button(buttons, text="Add cue", style="Active.Compact.TButton", command=confirm).pack(side="right", padx=4)
        self.add_dialog = dialog
        self.add_confirm = confirm
        self.add_choice = choice
        self.add_wait = wait


def build_timeline(page, app):
    app.timeline_workspace = TimelineWorkspace(page, app)
    return app.timeline_workspace
