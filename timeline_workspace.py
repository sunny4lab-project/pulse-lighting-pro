"""Timeline workspace (Figma frame 53:1191).

Drawn from the show's real cue sequence (``app.cue_stack``: bank, executor,
wait in seconds before the cue fires). Tracks the data model does not have,
such as movement or colour lanes, are not drawn. Every GO goes through the
console's ``go_cue`` path, so operator permissions and blackout still apply.
"""
import tkinter as tk
from widget_updates import set_options
from tkinter import messagebox, ttk

from depth_theme import bevel_canvas_box
from enterprise_theme import workspace_header
from timeline_math import block_spans, format_clock, tick_step

CANVAS, ROW, RULER, GUTTER = "#0a1520", "#0d1823", "#101c29", 118
CUE, FIRED, ACTIVE, NEXT, FADE = "#1c3446", "#14222f", "#1f5a60", "#e9ba73", "#2a2244"
TRACK_HEIGHT, RULER_HEIGHT = 46, 30


def cue_label(app, key):
    return app.cue_names.get(key, f"Bank {key[0]} · Cue {key[1] + 1}")


class TimelineWorkspace:
    def __init__(self, page, app):
        self.app = app
        self.zoom = 1.0
        self.selected = None
        self.signature = None
        self.marker_signature = None
        actions = workspace_header(page, "Programming / cue sequence", "Timeline",
                                   "Arrange the cue sequence, its timing and playback for this show.")
        ttk.Button(actions, text="＋ Add cue", style="Active.Compact.TButton", command=self.add_cue).pack(side="right")

        transport = ttk.Frame(page, padding=(8, 6))
        transport.pack(fill="x", padx=8)
        for text, command in (("|◂", self.reset), ("▶ Play", self.play), ("❚❚ Hold", app.hold_cue),
                              ("■ Stop", app.stop_playback)):
            ttk.Button(transport, text=text, style="Compact.TButton", command=command).pack(side="left", padx=1)
        self.clock = ttk.Label(transport, style="Metric.TLabel")
        self.clock.pack(side="left", padx=(14, 4))
        self.length = ttk.Label(transport, style="Muted.TLabel")
        self.length.pack(side="left")
        ttk.Button(transport, text="Fit timeline", style="Compact.TButton",
                   command=lambda: self.set_zoom(1.0)).pack(side="right")
        ttk.Button(transport, text="+", width=3, command=lambda: self.set_zoom(self.zoom * 1.25)).pack(side="right")
        self.zoom_label = ttk.Label(transport, text="100%", width=6, anchor="center", style="Accent.TLabel")
        self.zoom_label.pack(side="right")
        ttk.Button(transport, text="−", width=3, command=lambda: self.set_zoom(self.zoom / 1.25)).pack(side="right")
        self.source = ttk.Label(transport, style="Muted.TLabel")
        self.source.pack(side="right", padx=10)

        middle = ttk.Frame(page)
        middle.pack(fill="x", padx=8, pady=6)
        sequence = ttk.LabelFrame(middle, text="Sequence", padding=6)
        sequence.pack(side="left", fill="both", expand=True)
        self.summary = ttk.Label(sequence, style="Muted.TLabel")
        self.summary.pack(anchor="e")
        self.canvas = tk.Canvas(sequence, height=RULER_HEIGHT + 2 * TRACK_HEIGHT + 12, background=CANVAS,
                                highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        scroll = ttk.Scrollbar(sequence, orient="horizontal", command=self.canvas.xview)
        scroll.pack(fill="x")
        self.canvas.configure(xscrollcommand=scroll.set)
        self.canvas.bind("<Button-1>", self.click)
        self.canvas.bind("<Configure>", lambda _e: self.redraw(force=True))

        inspector = ttk.LabelFrame(middle, text="Cue inspector", padding=8)
        inspector.pack(side="right", fill="y", padx=(8, 0))
        ttk.Frame(inspector, width=290, height=1).pack()
        self.inspector_title = ttk.Label(inspector, style="CardTitle.TLabel")
        self.inspector_title.pack(anchor="w")
        self.inspector_subtitle = ttk.Label(inspector, style="Muted.TLabel")
        self.inspector_subtitle.pack(anchor="w", pady=(0, 6))
        self.rows = {}
        for label in ("Fires at", "State", "Console fade", "Trigger"):
            row = ttk.Frame(inspector, padding=(6, 4))
            row.pack(fill="x", pady=1)
            ttk.Label(row, text=label, style="Muted.TLabel").pack(side="left")
            self.rows[label] = ttk.Label(row)
            self.rows[label].pack(side="right")
        wait_row = ttk.Frame(inspector, padding=(6, 4))
        wait_row.pack(fill="x", pady=1)
        ttk.Label(wait_row, text="Wait before (s)", style="Muted.TLabel").pack(side="left")
        self.wait = tk.DoubleVar(value=0)
        self.wait_box = ttk.Spinbox(wait_row, from_=0, to=3600, increment=.5, textvariable=self.wait, width=7)
        self.wait_box.pack(side="right")
        buttons = ttk.Frame(inspector)
        buttons.pack(fill="x", pady=(8, 0))
        self.edit_buttons = []
        for text, command in (("Update cue", self.update_cue), ("GO this cue", self.go_selected)):
            button = ttk.Button(buttons, text=text, style="Compact.TButton", command=command)
            button.pack(side="left", padx=(0, 4))
            self.edit_buttons.append(button)
        order = ttk.Frame(inspector)
        order.pack(fill="x", pady=(4, 0))
        for text, command in (("◂ Earlier", lambda: self.move(-1)), ("Later ▸", lambda: self.move(1)),
                              ("Remove", self.remove)):
            button = ttk.Button(order, text=text, style="Compact.TButton", command=command)
            button.pack(side="left", padx=(0, 4))
            self.edit_buttons.append(button)

        markers = ttk.LabelFrame(page, text="Cue markers", padding=6)
        markers.pack(fill="x", padx=8, pady=(0, 8))
        self.markers = ttk.Frame(markers)
        self.markers.pack(fill="x")
        self.tick()

    # ----- state ------------------------------------------------------
    def status(self):
        return self.app.timeline_status()

    def set_zoom(self, zoom):
        self.zoom = max(.25, min(8.0, zoom))
        self.zoom_label.configure(text=f"{round(self.zoom * 100)}%")
        self.redraw(force=True)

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
        status = self.status()
        set_options(self.clock, text=format_clock(status["position"]))
        length_text = f"/ {format_clock(status['length'])}"
        if self.length.cget("text") != length_text:
            set_options(self.length, text=length_text)
        state = "Held" if status["paused"] else "Playing" if status["running"] else "Stopped"
        set_options(self.source, text=f"{state} · {status['clock']} clock")
        count = len(self.app.cue_stack)
        set_options(self.summary, text=f"{format_clock(status['length'])} · {count} cue{'s' if count != 1 else ''}")
        if self.selected is not None and self.selected >= count:
            self.selected = None
        self.redraw()
        self.refresh_inspector(status)
        self.refresh_markers(status)

    # ----- drawing ----------------------------------------------------
    def scale(self, length):
        width = max(300, self.canvas.winfo_width())
        return (width - GUTTER - 24) / max(30.0, length + 5) * self.zoom

    def redraw(self, force=False):
        app, c = self.app, self.canvas
        status = self.status()
        try:
            fade = float(app.fade_seconds.get())
        except (tk.TclError, ValueError):
            fade = 0.0
        stack = tuple(app.cue_stack)
        names = tuple(cue_label(app, (b, s)) for b, s, _ in stack)
        signature = (stack, names, status["index"], app.active_cue,
                     self.selected, fade, c.winfo_width(), c.winfo_height(), self.zoom, round(status["length"], 3))
        if signature == self.signature and not force:
            # Only the playhead moved: shift its three items instead of redrawing everything.
            self.place_playhead(status["position"])
            return
        self.signature = signature
        c.delete("all")
        starts = status["starts"]
        pps = self.scale(status["length"])
        spans = block_spans(starts, fade)
        end = max([e for _, e in spans] + [30.0])
        width = GUTTER + end * pps + 24
        height = max(RULER_HEIGHT + 2 * TRACK_HEIGHT + 8, c.winfo_height())
        c.configure(scrollregion=(0, 0, width, height))
        c.create_rectangle(0, 0, width, RULER_HEIGHT, fill=RULER, outline="")
        step = tick_step(pps)
        second = 0
        while second <= end:
            x = GUTTER + second * pps
            c.create_line(x, RULER_HEIGHT - 6, x, height, fill="#1a2836")
            c.create_text(x + 3, 12, text=format_clock(second)[:5], anchor="w", fill="#8ba5bc",
                          font=("Segoe UI", 8))
            second += step
        for row, label in enumerate(("Cues", "Console fade")):
            y = RULER_HEIGHT + row * TRACK_HEIGHT
            c.create_rectangle(0, y + 2, width, y + TRACK_HEIGHT - 2, fill=ROW, outline="")
            c.create_oval(10, y + 19, 17, y + 26, fill="#55ebf0" if row == 0 else "#ab8afa", outline="")
            c.create_text(24, y + TRACK_HEIGHT / 2, text=label, anchor="w", fill="#edf6fd", font=("Segoe UI", 9))
        if not stack:
            self.playhead = None
            c.create_text(GUTTER + 12, RULER_HEIGHT + TRACK_HEIGHT / 2, anchor="w", fill="#a1b4c6",
                          text="No cues in the sequence yet. Store cues, then choose ＋ Add cue.")
            return
        upcoming = status["index"] if status["index"] < len(stack) else None
        for index, ((b, s, _), (start, stop)) in enumerate(zip(stack, spans)):
            x0, x1 = GUTTER + start * pps + 1, GUTTER + stop * pps - 1
            y = RULER_HEIGHT
            active = index == status["index"] - 1 and app.active_cue == (b, s)
            fill = ACTIVE if active else FIRED if index < status["index"] else CUE
            outline = "#55ebf0" if index == self.selected else NEXT if index == upcoming else "#2a4157"
            bevel_canvas_box(c, x0, y + 6, x1, y + TRACK_HEIGHT - 6, fill, tags=(f"cue{index}",),
                             width=2 if index in (self.selected, upcoming) else 1, outline=outline)
            label = f"{index + 1:02} · {names[index]}"
            room = max(0, int((x1 - x0 - 10) / 6.2))
            if room >= 3:
                c.create_text(x0 + 6, y + TRACK_HEIGHT / 2, text=label[:room], anchor="w", fill="#edf6fd",
                              font=("Segoe UI", 8), tags=(f"cue{index}",))
            if fade > 0:
                fy = RULER_HEIGHT + TRACK_HEIGHT
                fx1 = min(x1, x0 + fade * pps)
                c.create_polygon(x0, fy + TRACK_HEIGHT - 8, fx1, fy + 8, fx1, fy + TRACK_HEIGHT - 8,
                                 fill=FADE, outline="#6b5aa8", tags=(f"cue{index}",))
        self.pps, self.height = pps, height
        self.playhead = (c.create_line(0, RULER_HEIGHT - 4, 0, height, fill="#55ebf0", width=2),
                         c.create_rectangle(0, 2, 0, RULER_HEIGHT - 6, fill="#14323f", outline="#55ebf0"),
                         c.create_text(0, (RULER_HEIGHT - 4) / 2, fill="#55ebf0", font=("Segoe UI", 8, "bold")))
        self.playhead_text = None
        self.place_playhead(status["position"])

    def place_playhead(self, position):
        playhead = getattr(self, "playhead", None)
        if not playhead:
            return
        c, x = self.canvas, GUTTER + position * self.pps
        line, box, label = playhead
        c.coords(line, x, RULER_HEIGHT - 4, x, self.height)
        c.coords(box, x - 24, 2, x + 24, RULER_HEIGHT - 6)
        c.coords(label, x, (RULER_HEIGHT - 4) / 2)
        text = format_clock(position)[:5]
        if text != self.playhead_text:
            c.itemconfigure(label, text=text)
            self.playhead_text = text

    def click(self, event):
        x = self.canvas.canvasx(event.x)
        for item in self.canvas.find_overlapping(x, event.y, x, event.y):
            for tag in self.canvas.gettags(item):
                if tag.startswith("cue"):
                    self.select(int(tag[3:]))
                    return

    def select(self, index):
        self.selected = index
        self.wait.set(self.app.cue_stack[index][2])
        self.redraw(force=True)
        self.refresh_inspector(self.status())

    # ----- inspector --------------------------------------------------
    def refresh_inspector(self, status):
        app = self.app
        index = self.selected
        if index is None:
            title, subtitle = "No cue selected", "Click a cue on the sequence to edit its timing."
            rows = {}
        else:
            b, s, wait = app.cue_stack[index]
            fixtures = len(app.cues.get((b, s), {}))
            title = cue_label(app, (b, s))
            subtitle = f"Cue {index + 1:02} · Bank {b} · Executor {s + 1} · {fixtures} fixtures"
            state = ("On stage" if index == status["index"] - 1 and app.active_cue == (b, s)
                     else "Next" if index == status["index"] else "Fired" if index < status["index"] else "Queued")
            try:
                fade = f"{float(app.fade_seconds.get()):g} s"
            except (tk.TclError, ValueError):
                fade = "—"
            rows = {"Fires at": format_clock(status["starts"][index]), "State": state, "Console fade": fade,
                    "Trigger": f"Timeline · {status['clock']}"}
        for widget, text in ((self.inspector_title, title), (self.inspector_subtitle, subtitle)):
            if widget.cget("text") != text:
                widget.configure(text=text)
        for label, widget in self.rows.items():
            text = rows.get(label, "—")
            if widget.cget("text") != text:
                widget.configure(text=text)
        state = ["!disabled"] if index is not None else ["disabled"]
        for button in self.edit_buttons:
            button.state(state)
        self.wait_box.state(state)

    # ----- markers ----------------------------------------------------
    def refresh_markers(self, status):
        app = self.app
        signature = (tuple(app.cue_stack), tuple(cue_label(app, (b, s)) for b, s, _ in app.cue_stack),
                     status["index"], app.active_cue, self.selected)
        if signature == self.marker_signature:
            return
        self.marker_signature = signature
        for child in self.markers.winfo_children():
            child.destroy()
        if not app.cue_stack:
            ttk.Label(self.markers, text="Cue markers appear here once the sequence has cues.",
                      style="Muted.TLabel").pack(anchor="w")
            return
        for index, (b, s, wait) in enumerate(app.cue_stack[:12]):
            active = index == status["index"] - 1 and app.active_cue == (b, s)
            card = ttk.Button(self.markers, style="Active.Compact.TButton" if active or index == self.selected
                              else "Compact.TButton",
                              text=f"CUE {index + 1:02} / {format_clock(status['starts'][index])[:5]}\n"
                                   f"{cue_label(app, (b, s))[:22]}\nwait {wait:g} s",
                              command=lambda i=index: self.select(i))
            card.grid(row=0, column=index, sticky="nsew", padx=(0, 6))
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

    def edited(self):
        self.app.timeline_stop()
        self.app.timeline_refresh()
        self.redraw(force=True)
        self.marker_signature = None

    def update_cue(self):
        if self.selected is None:
            return
        try:
            wait = float(self.wait.get())
            if not 0 <= wait <= 3600:
                raise ValueError
        except (tk.TclError, ValueError):
            messagebox.showerror("Update cue", "Enter a wait from 0 to 3600 seconds.", parent=self.canvas)
            return
        b, s, _ = self.app.cue_stack[self.selected]
        self.app.cue_stack[self.selected] = (b, s, wait)
        self.edited()

    def move(self, direction):
        index = self.selected
        other = None if index is None else index + direction
        if other is None or not 0 <= other < len(self.app.cue_stack):
            return
        stack = self.app.cue_stack
        stack[index], stack[other] = stack[other], stack[index]
        self.selected = other
        self.edited()

    def remove(self):
        if self.selected is None:
            return
        del self.app.cue_stack[self.selected]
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
        ttk.Label(frame, text=f"Adds the cue {position} of the sequence.", style="Muted.TLabel").grid(
            row=2, column=0, columnspan=2, sticky="w")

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
            app.cue_stack.insert(at, (*key, seconds))
            self.selected = at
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
