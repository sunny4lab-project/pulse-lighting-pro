"""Timeline workspace (Figma frame 53:1191).

Drawn from the show's cue sequence (``app.cue_stack``: bank, executor, wait before the cue fires)
and the cue engine's per-cue timing and recorded effect layers. Tracks: Cues, Fades (delay,
fade-in, fade-out), Movement / Colour / Intensity (the layers each cue records) and Triggers
(follow or the Timeline wait). Cues drag to a new time (snapped; past a neighbour reorders), a
fade resizes from its right edge, and a selected effect block can be edited or removed from its
cue. Every edit goes through timeline_model and is one undo step (app.edit_show); playback goes
through the console's go_cue (the same path as Show Control), so transitions, effects, overrides,
permissions and blackout behave the same.
"""
import tkinter as tk
from tkinter import messagebox, ttk

import cue_playback
import effect_layers as fx
import timeline_model
from enterprise_theme import workspace_header
from fixture_console import card
from timeline_math import format_clock, tick_step
from widget_updates import set_options

CANVAS, ROW, RULER, GUTTER = "#0a1520", "#0d1823", "#101c29", 112
CUE, FIRED, ACTIVE, NEXT = "#1c3446", "#14222f", "#1f5a60", "#e9ba73"
TRACKS = (("Cues", "#55ebf0"), ("Fades", "#ab8afa"), ("Movement", "#b48cff"), ("Colour", "#6f9bff"),
          ("Intensity", "#5de1a0"), ("Triggers", "#e9ba73"))
KIND_TRACK = {"movement": 2, "colour": 3, "intensity": 4}
BLOCK = {"movement": "#3a2a5c", "colour": "#1f3566", "intensity": "#1d4a3a"}
TRACK_HEIGHT, RULER_HEIGHT = 38, 30
SNAP_LABELS = {0.0: "Snap: off", .1: "Snap: 0.1 s", .5: "Snap: 0.5 s", 1.0: "Snap: 1 s", 5.0: "Snap: 5 s"}
INSPECT = (("Start (s)", "start"), ("Wait (s)", "wait"), ("Fade in (s)", "fade_in"), ("Fade out (s)", "fade_out"),
           ("Delay (s)", "delay"), ("Follow (s)", "follow"))


def cue_label(app, key):
    return app.cue_names.get(key, f"Bank {key[0]} · Cue {key[1] + 1}")


class TimelineWorkspace:
    def __init__(self, page, app):
        self.app = app
        self.zoom = 1.0
        self.selected = None
        self.selected_layer = None
        self.signature = self.marker_signature = None
        self.drag = None
        actions = workspace_header(page, "Programming / cue sequence", "Timeline",
                                   "Arrange timed cues, transitions and effects for this show.")
        ttk.Button(actions, text="＋ Add cue", style="Active.Compact.TButton", command=self.add_cue).pack(side="right")

        transport_card = card(page, "Transport")
        transport_card.pack(fill="x", padx=8)
        transport = transport_card.body
        self.transport_tag = transport_card.tag
        for text, command in (("|◂", self.reset), ("▶ Play", self.play), ("❚❚ Hold", app.hold_cue),
                              ("■ Stop", app.stop_playback)):
            ttk.Button(transport, text=text, style="Compact.TButton", width=len(text) + 2,
                       command=command).pack(side="left", padx=1)
        self.clock = ttk.Label(transport, style="Metric.TLabel")
        self.clock.pack(side="left", padx=(14, 4))
        self.length = ttk.Label(transport, style="Muted.TLabel")
        self.length.pack(side="left")
        ttk.Button(transport, text="Fit timeline", style="Compact.TButton", width=11,
                   command=lambda: self.set_zoom(1.0)).pack(side="right")
        ttk.Button(transport, text="+", width=3, command=lambda: self.set_zoom(self.zoom * 1.25)).pack(side="right")
        self.zoom_label = ttk.Label(transport, text="100%", width=6, anchor="center", style="Accent.TLabel")
        self.zoom_label.pack(side="right")
        ttk.Button(transport, text="−", width=3, command=lambda: self.set_zoom(self.zoom / 1.25)).pack(side="right")
        self.snap_var = tk.StringVar(value=SNAP_LABELS[1.0])
        snap = ttk.Combobox(transport, textvariable=self.snap_var, state="readonly", width=11,
                            values=list(SNAP_LABELS.values()))
        snap.pack(side="right", padx=6)
        snap.bind("<<ComboboxSelected>>", lambda _e: self.set_snap())
        self.loop_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(transport, text="Loop", variable=self.loop_var, command=self.set_loop).pack(side="right", padx=6)

        self.middle = ttk.Frame(page)
        self.middle.pack(fill="x", padx=8, pady=6)
        sequence_card = card(self.middle, "Timeline sequence")
        sequence_card.pack(side="left", fill="both", expand=True)
        self.summary = sequence_card.tag
        sequence = sequence_card.body
        toolbar = ttk.Frame(sequence)
        toolbar.pack(fill="x", pady=(0, 6))
        self.markers_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(toolbar, text="Markers", variable=self.markers_var, command=self.toggle_markers).pack(side="left")
        self.inspector_button = ttk.Button(toolbar, text="Hide inspector ▸", style="Compact.TButton", width=16,
                                           command=self.toggle_inspector)
        self.inspector_button.pack(side="right")
        self.hint = ttk.Label(toolbar, style="Muted.TLabel",
                              text="Drag a cue to move it · drag a fade's edge to resize · click an effect to edit")
        self.hint.pack(side="left", padx=10)
        self.canvas = tk.Canvas(sequence, height=RULER_HEIGHT + len(TRACKS) * TRACK_HEIGHT + 4, width=300,
                                background=CANVAS, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        scroll = ttk.Scrollbar(sequence, orient="horizontal", command=self.canvas.xview)
        scroll.pack(fill="x")
        self.canvas.configure(xscrollcommand=scroll.set)
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.motion)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Configure>", lambda _e: self.redraw(force=True))

        self.inspector_card = card(self.middle, "Cue inspector")
        self.inspector_card.pack(side="right", fill="y", padx=(8, 0))
        inspector = self.inspector_card.body
        self.inspector_tag = self.inspector_card.tag
        ttk.Frame(inspector, width=280, height=1).pack()
        self.inspector_title = ttk.Label(inspector, style="CardTitle.TLabel")
        self.inspector_title.pack(anchor="w")
        self.inspector_subtitle = ttk.Label(inspector, style="Muted.TLabel")
        self.inspector_subtitle.pack(anchor="w", pady=(0, 4))
        fields = ttk.Frame(inspector)
        fields.pack(fill="x")
        self.fields = {}
        for row, (label, key) in enumerate(INSPECT):
            ttk.Label(fields, text=label, style="Muted.TLabel").grid(row=row // 2, column=(row % 2) * 2, sticky="w",
                                                                     padx=(0, 4), pady=1)
            var = self.fields[key] = tk.StringVar()
            entry = ttk.Entry(fields, textvariable=var, width=7)
            entry.grid(row=row // 2, column=(row % 2) * 2 + 1, sticky="w", padx=(0, 10), pady=1)
            entry.bind("<Return>", lambda _e: self.update_cue())
        self.wait = tk.DoubleVar(value=0)          # older callers set the wait here
        self.wait.trace_add("write", lambda *_: self.fields["wait"].set(self._wait_text()))
        self.edit_buttons = []
        buttons = ttk.Frame(inspector)
        buttons.pack(fill="x", pady=(6, 0))
        for text, command in (("Apply timing", self.update_cue), ("Update cue", self.rerecord),
                              ("GO this cue", self.go_selected)):
            button = ttk.Button(buttons, text=text, style="Compact.TButton", width=12, command=command)
            button.pack(side="left", padx=(0, 3))
            self.edit_buttons.append(button)
        order = ttk.Frame(inspector)
        order.pack(fill="x", pady=(3, 0))
        for text, command in (("◂ Earlier", lambda: self.move(-1)), ("Later ▸", lambda: self.move(1)),
                              ("Remove", self.remove)):
            button = ttk.Button(order, text=text, style="Compact.TButton", width=10, command=command)
            button.pack(side="left", padx=(0, 3))
            self.edit_buttons.append(button)
        ttk.Label(inspector, text="Effects in this cue", style="Section.TLabel").pack(anchor="w", pady=(8, 2))
        self.layer_list = tk.Listbox(inspector, height=4, activestyle="none", exportselection=False,
                                     background="#0d1823", foreground="#d8e6f2", selectbackground="#1f5a60",
                                     highlightthickness=0, borderwidth=0)
        self.layer_list.pack(fill="x")
        self.layer_list.bind("<<ListboxSelect>>", lambda _e: self.choose_layer_from_list())
        layer_row = ttk.Frame(inspector)
        layer_row.pack(fill="x", pady=(3, 0))
        ttk.Label(layer_row, text="Rate", style="Muted.TLabel").pack(side="left")
        self.layer_rate = tk.StringVar()
        ttk.Entry(layer_row, textvariable=self.layer_rate, width=5).pack(side="left", padx=(2, 6))
        ttk.Label(layer_row, text="Depth", style="Muted.TLabel").pack(side="left")
        self.layer_depth = tk.StringVar()
        ttk.Entry(layer_row, textvariable=self.layer_depth, width=5).pack(side="left", padx=(2, 6))
        self.layer_buttons = []
        for text, command in (("Apply", self.apply_layer), ("Remove", self.remove_layer)):
            button = ttk.Button(layer_row, text=text, style="Compact.TButton", width=7, command=command)
            button.pack(side="left", padx=(0, 2))
            self.layer_buttons.append(button)
        self.note = ttk.Label(inspector, style="Muted.TLabel", wraplength=270, justify="left")
        self.note.pack(anchor="w", pady=(6, 0))

        self.markers_card = card(page, "Cue markers")
        self.markers_card.pack(fill="x", padx=8, pady=(0, 8))
        self.markers_tag = self.markers_card.tag
        self.markers = self.markers_card.body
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
            return f"{float(self.wait.get()):g}"
        except (tk.TclError, ValueError):
            return ""

    def load_settings(self):
        app = self.app
        self.loop_var.set(bool(app.timeline_loop))
        self.snap_var.set(SNAP_LABELS.get(float(app.timeline_snap), SNAP_LABELS[1.0]))

    def set_snap(self):
        value = next(v for v, label in SNAP_LABELS.items() if label == self.snap_var.get())
        self.app.edit_show(lambda: setattr(self.app, "timeline_snap", value))

    def set_loop(self):
        value = bool(self.loop_var.get())
        if self.app.edit_show(lambda: setattr(self.app, "timeline_loop", value) or True) is None:
            self.loop_var.set(not value)

    def set_zoom(self, zoom):
        self.zoom = max(.25, min(8.0, zoom))
        set_options(self.zoom_label, text=f"{round(self.zoom * 100)}%")
        self.redraw(force=True)

    def toggle_inspector(self):
        if self.inspector_card.winfo_manager():
            self.inspector_card.pack_forget()
            set_options(self.inspector_button, text="◂ Show inspector")
        else:
            self.inspector_card.pack(side="right", fill="y", padx=(8, 0))
            set_options(self.inspector_button, text="Hide inspector ▸")
        self.redraw(force=True)

    def toggle_markers(self):
        if self.markers_var.get():
            self.markers_card.pack(fill="x", padx=8, pady=(0, 8), after=self.middle)
        else:
            self.markers_card.pack_forget()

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
        set_options(self.clock, text=format_clock(status["position"]))
        set_options(self.length, text=f"/ {format_clock(length)}")
        state = "HELD" if status["paused"] else "PLAYING" if status["running"] else "STOPPED"
        set_options(self.transport_tag, text=f"{state} · {status['clock'].upper()} CLOCK"
                                             + (" · LOOP" if app.timeline_loop else ""))
        count = len(app.cue_stack)
        set_options(self.summary, text=f"{format_clock(length)} · {count} CUE{'S' if count != 1 else ''}")
        if self.selected is not None and self.selected >= count:
            self.selected = None
        self.redraw()
        self.refresh_inspector(status)
        self.refresh_markers(status)

    # ----- drawing ----------------------------------------------------
    def scale(self, length):
        width = max(300, self.canvas.winfo_width())
        return (width - GUTTER - 24) / max(30.0, length + 5) * self.zoom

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
        width = GUTTER + end * pps + 24
        height = max(RULER_HEIGHT + len(TRACKS) * TRACK_HEIGHT + 4, c.winfo_height())
        c.configure(scrollregion=(0, 0, width, height))
        c.create_rectangle(0, 0, width, RULER_HEIGHT, fill=RULER, outline="")
        step = tick_step(pps)
        second = 0
        while second <= end:
            x = GUTTER + second * pps
            c.create_line(x, RULER_HEIGHT - 6, x, height, fill="#1a2836")
            c.create_text(x + 3, 12, text=format_clock(second)[:5], anchor="w", fill="#8ba5bc", font=("Segoe UI", 8))
            second += step
        for row, (label, colour) in enumerate(TRACKS):
            y = RULER_HEIGHT + row * TRACK_HEIGHT
            c.create_rectangle(0, y + 2, width, y + TRACK_HEIGHT - 2, fill=ROW, outline="")
            c.create_oval(10, y + 15, 17, y + 22, fill=colour, outline="")
            c.create_text(24, y + TRACK_HEIGHT / 2, text=label, anchor="w", fill="#edf6fd", font=("Segoe UI", 9))
        self.pps, self.height, self.spans = pps, height, spans
        if not stack:
            self.playhead = None
            c.create_text(GUTTER + 12, RULER_HEIGHT + TRACK_HEIGHT / 2, anchor="w", fill="#a1b4c6",
                          width=max(160, c.winfo_width() - GUTTER - 24),
                          text="No cues in the sequence yet. Store cues, then choose ＋ Add cue.")
            return
        upcoming = status["index"] if status["index"] < len(stack) else None
        for index, (key, (start, stop)) in enumerate(zip(keys, spans)):
            self.draw_cue(index, key, start, stop, status, upcoming, names[index], timings[index])
        self.playhead = (c.create_line(0, RULER_HEIGHT - 4, 0, height, fill="#55ebf0", width=2),
                         c.create_rectangle(0, 2, 0, RULER_HEIGHT - 6, fill="#14323f", outline="#55ebf0"),
                         c.create_text(0, (RULER_HEIGHT - 4) / 2, fill="#55ebf0", font=("Segoe UI", 8, "bold")))
        self.playhead_text = None
        self.place_playhead(status["position"])

    def draw_cue(self, index, key, start, stop, status, upcoming, name, timing):
        c, pps, app = self.canvas, self.pps, self.app
        x0, x1 = GUTTER + start * pps + 1, GUTTER + stop * pps - 1
        tag = f"cue{index}"
        # Cues track
        y = RULER_HEIGHT
        active = index == status["index"] - 1 and app.active_cue == key
        fill = ACTIVE if active else FIRED if index < status["index"] else CUE
        selected = index == self.selected
        # Figma 88:1447-1453: normal, selected and running (green) blocks
        outline = "#55ebf0" if selected else "#5de1a0" if active else NEXT if index == upcoming else "#2a4157"
        c.create_rectangle(x0, y + 5, x1, y + TRACK_HEIGHT - 5, fill=fill, outline=outline,
                           width=2 if selected or active or index == upcoming else 1, tags=(tag, "cueblock"))
        self.block_text(f"{index + 1:02} · {name}", x0, x1, y, tag)
        # Fades: delay (dashed), fade-in rising edge, fade-out drop for intensity
        fade_in, fade_out, delay, follow = timing
        fy = RULER_HEIGHT + TRACK_HEIGHT
        fx0 = x0 + delay * pps
        if delay:
            c.create_line(x0, fy + TRACK_HEIGHT / 2, fx0, fy + TRACK_HEIGHT / 2, fill="#8ba5bc", dash=(3, 3),
                          tags=(tag,))
        fx1 = min(x1, fx0 + max(fade_in, .05) * pps)
        c.create_polygon(fx0, fy + TRACK_HEIGHT - 6, fx1, fy + 6, fx1, fy + TRACK_HEIGHT - 6, fill="#2a2244",
                         outline="#ab8afa", tags=(tag,))
        c.create_rectangle(fx1 - 3, fy + 6, fx1 + 3, fy + TRACK_HEIGHT - 6, fill="#ab8afa", outline="",
                           tags=(f"fade{index}", "fadehandle"))
        if fade_out:
            ox1 = min(x1, fx0 + fade_out * pps)
            c.create_line(fx0, fy + 8, ox1, fy + TRACK_HEIGHT - 8, fill="#6b5aa8", dash=(2, 2), tags=(tag,))
        label = f"{fade_in:g}/{fade_out:g} s" + (f" +{delay:g}" if delay else "")
        if fx1 - x0 > 46 or x1 - fx1 > 50:
            c.create_text((fx1 + 4) if x1 - fx1 > 50 else x0 + 4, fy + TRACK_HEIGHT / 2, text=label, anchor="w",
                          fill="#cfc4f5", font=("Segoe UI", 8), tags=(tag,))
        # Effect tracks
        for row_offset, (kind, track) in enumerate(KIND_TRACK.items()):
            layers = [l for l in self.cue_layers(key) if fx.KIND_OF.get(l["shape"]) == kind]
            if not layers:
                continue
            ty = RULER_HEIGHT + track * TRACK_HEIGHT
            lane = (TRACK_HEIGHT - 8) / len(layers)
            for number, layer in enumerate(layers):
                ly = ty + 4 + number * lane
                selected_layer = selected and self.selected_layer == layer["id"]
                fx_tag = f"fx{index}:{layer['id']}"
                c.create_rectangle(x0, ly + 1, x1, ly + lane - 1, fill=BLOCK[kind],
                                   outline="#55ebf0" if selected_layer else "#4a5f7a",
                                   width=2 if selected_layer else 1, tags=(fx_tag, "fxblock"))
                count = len(layer.get("targets", ())) or f"group {layer.get('group')}"
                text = f"{layer.get('name') or layer['shape']} · {count} · {layer.get('rate', .5):g} Hz"
                if lane >= 14:
                    self.block_text(text, x0, x1, ly - (TRACK_HEIGHT - lane) / 2, fx_tag)
        # Triggers
        ty = RULER_HEIGHT + 5 * TRACK_HEIGHT
        wait = app.cue_stack[index][2]
        trigger = f"wait {wait:g} s" if index else "start"
        if follow is not None:
            trigger += f" · follow {follow:g} s"
        tx1 = min(x1, x0 + max(52, len(trigger) * 6.2))
        c.create_rectangle(x0, ty + 8, tx1, ty + TRACK_HEIGHT - 8, fill="#3b3020", outline="#7a6a40", tags=(tag,))
        self.block_text(trigger, x0, tx1, ty, tag)

    def block_text(self, text, x0, x1, y, tag):
        """A block's caption, measured in its font: a long cue name ends in "…" inside its block
        instead of being cut mid-letter (the full name is in the Cue inspector)."""
        import tkinter.font as tkfont
        import design_system as ds
        # measured in the font the canvas really draws with (the design system remaps it), per size
        key = ds.SYSTEM.scale
        if getattr(self, "_block_font_key", None) != key:
            self._block_font = tkfont.Font(root=self.canvas, font=ds.SYSTEM.legacy_font(("Segoe UI", 8)))
            self._block_font_key = key
        font = self._block_font
        room = x1 - x0 - 10
        if room < font.measure("Ab…"):
            return
        shown = text
        if font.measure(shown) > room:
            while shown and font.measure(shown.rstrip() + "…") > room:
                shown = shown[:-1]
            shown = shown.rstrip() + "…"
        self.canvas.create_text(x0 + 6, y + TRACK_HEIGHT / 2, text=shown, anchor="w", fill="#edf6fd",
                                font=("Segoe UI", 8), tags=(tag,))

    def place_playhead(self, position):
        playhead = getattr(self, "playhead", None)
        if not playhead:
            return
        c, x = self.canvas, GUTTER + position * self.pps
        line, box, label = playhead
        if abs(c.coords(line)[0] - x) < .5:
            return
        c.coords(line, x, RULER_HEIGHT - 4, x, self.height)
        c.coords(box, x - 24, 2, x + 24, RULER_HEIGHT - 6)
        c.coords(label, x, (RULER_HEIGHT - 4) / 2)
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
        values = {"start": f"{timeline_model.starts(self.app.cue_stack)[index]:g}",
                  "wait": f"{self.app.cue_stack[index][2]:g}",
                  "fade_in": "" if own.get("fade_in") is None else f"{fade_in:g}",
                  "fade_out": "" if own.get("fade_out") is None else f"{fade_out:g}",
                  "delay": f"{delay:g}" if delay else "", "follow": "" if follow is None else f"{follow:g}"}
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
        else:
            key = app.cue_stack[index][:2]
            title = cue_label(app, key)
            state = ("On stage" if index == status["index"] - 1 and app.active_cue == key
                     else "Next" if index == status["index"] else "Fired" if index < status["index"] else "Queued")
            subtitle = f"Cue {index + 1:02} · Bank {key[0]} · Executor {key[1] + 1} · {state}"
            tag = f"CUE {index + 1:02}"
        set_options(self.inspector_title, text=title[:28])
        set_options(self.inspector_subtitle, text=subtitle)
        set_options(self.inspector_tag, text=tag)
        state = ["!disabled"] if index is not None else ["disabled"]
        for button in self.edit_buttons:
            button.state(state)
        layer_state = ["!disabled"] if index is not None and self.selected_layer is not None else ["disabled"]
        for button in self.layer_buttons:
            button.state(layer_state)

    # ----- markers ----------------------------------------------------
    def refresh_markers(self, status):
        app = self.app
        keys = [entry[:2] for entry in app.cue_stack]
        signature = (tuple(app.cue_stack), tuple(cue_label(app, key) for key in keys),
                     tuple(self.timing(key) for key in keys), status["index"], app.active_cue, self.selected)
        if signature == self.marker_signature:
            return
        self.marker_signature = signature
        for child in self.markers.winfo_children():
            child.destroy()
        set_options(self.markers_tag, text="TIMELINE SEQUENCE" if app.cue_stack else "")
        if not app.cue_stack:
            ttk.Label(self.markers, text="Cue markers appear here once the sequence has cues.",
                      style="Muted.TLabel").pack(anchor="w")
            return
        starts = timeline_model.starts(app.cue_stack)
        for index, key in enumerate(keys[:12]):
            active = index == status["index"] - 1 and app.active_cue == key
            fade_in = self.timing(key)[0]
            marker = ttk.Button(self.markers, style="Active.Compact.TButton" if active or index == self.selected
                                else "Compact.TButton",
                                text=f"CUE {index + 1:02} / {format_clock(starts[index])[:5]}\n"
                                     f"{cue_label(app, key)[:20]}\n{fade_in:g} s fade",
                                command=lambda i=index: self.select(i))
            marker.grid(row=0, column=index, sticky="nsew", padx=(0, 6))
            self.markers.columnconfigure(index, weight=1, uniform="markers")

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
        self.marker_signature = None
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
                text = var.get().strip()
                numbers[name] = None if not text else float(text)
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
            text = str(exc) if "must" in str(exc) or "apart" in str(exc) else "Times are seconds, e.g. 2.5"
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
