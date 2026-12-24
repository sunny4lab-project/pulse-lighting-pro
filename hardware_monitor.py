"""Hardware page widgets: DMX output monitor and fixture diagnostics (Figma 68:3).

The monitor draws all 512 slots of one universe on a single canvas (1 024 items, created
once) and only reconfigures the cells whose value or owner changed, so a full universe
at 2.5 updates per second costs well under 1 % CPU. It never sends anything: values come
from dmx_monitor.MonitorSource (transmitted frames, or a labelled preview).
"""
import tkinter as tk
import ui_kit
from tkinter import ttk

from dmx_monitor import MonitorSource, patched_universes, slot_labels
from enterprise_theme import ACCENT, PANEL, SUBTLE, TEXT
from widget_updates import set_options
from workspace_layout import set_colours

BORDER = "#24394a"
CELL_EMPTY, CELL_A, CELL_B, CELL_CONFLICT = "#0e1823", "#163344", "#1d3559", "#4a2030"
GOOD, WARN, BAD = "#49e8a3", "#f1bd70", "#f0606e"
COLUMNS, ROWS, GUTTER = 32, 16, 34
SEVERITY_COLORS = {"Fault": BAD, "Warning": WARN, "Info": SUBTLE}


def card(parent, title):
    """Figma card: dark panel, 1 px border, bold title row with a right-hand action area."""
    frame = ui_kit.outlined(parent, background=PANEL, highlightthickness=1, highlightbackground=BORDER, padx=12, pady=10)
    head = tk.Frame(frame, background=PANEL)
    head.pack(fill="x", pady=(0, 6))
    tk.Label(head, text=title, background=PANEL, foreground=TEXT, font=("Segoe UI", 11, "bold")).pack(side="left")
    frame.head = head
    frame.body = tk.Frame(frame, background=PANEL)
    frame.body.pack(fill="both", expand=True)
    return frame


class OutputMonitor:
    """DMX channel monitor (Figma 80:1036 "DMX channel monitor"): one universe, 48 channels a page
    (12 × 4 tiles with the channel number and value), page arrows, Pause, and a channel inspector.

    All 512 values are kept; only the shown page is drawn (48 tiles, reconfigured only on change).
    It never sends anything: values come from dmx_monitor.MonitorSource (transmitted frames, or a
    labelled preview)."""

    PAGE, COLUMNS = 48, 12

    def __init__(self, parent, app, universe_titles=lambda: {}, presence=lambda: {}):
        import design_system as ds
        from workspace_layout import M, font, label, menu_button, px, ruled
        self._px, self._ds = px, ds
        self.app = app
        self.source = MonitorSource(app)
        self.universe_titles, self.presence = universe_titles, presence
        self.frame = ui_kit.outlined(parent, background=M.panel, highlightthickness=1, highlightbackground=M.border)
        head = self.frame.head = tk.Frame(self.frame, background=M.panel)
        head.pack(fill="x")
        label(head, "DMX monitor", role="section").pack(side="left")
        self.universe = tk.StringVar(self.frame)
        self.percent, self.paused = tk.BooleanVar(self.frame), tk.BooleanVar(self.frame)
        self.universe_button = menu_button(head, "Universe", self.universe_items)
        self.universe_button.pack(side="left", padx=(px(12), 0))
        self.pause_button = ttk.Button(head, text="Pause", style="Bar.TButton", command=self.toggle_pause)
        self.pause_button.pack(side="right")
        self.next_button = ttk.Button(head, text="›", width=2, style="Bar.TButton", command=lambda: self.turn(1))
        self.next_button.pack(side="right", padx=(0, px(10)))
        self.page_label = label(head, role="label.bold")
        self.page_label.pack(side="right", padx=px(12))
        ruled(head)
        self.prev_button = ttk.Button(head, text="‹", width=2, style="Bar.TButton", command=lambda: self.turn(-1))
        self.prev_button.pack(side="right")
        body = tk.Frame(self.frame, background=M.panel)
        body.pack(fill="both", expand=True, pady=(px(10), 0))
        self.canvas = tk.Canvas(body, background=M.panel, highlightthickness=0, borderwidth=0,
                                width=px(240), height=px(250))
        self.canvas.pack(side="left", fill="both", expand=True)
        side = self.side = ui_kit.outlined(body, background=M.panel, highlightthickness=1, highlightbackground=M.border,
                                    padx=px(16), pady=px(14), width=px(272))
        side.pack(side="right", fill="y", padx=(px(14), 0))
        self.beside = True

        def arrange(width):
            """The channel's details beside the tiles; under them on a narrow page."""
            beside = width >= 760
            if beside != self.beside:
                self.beside = beside
                side.pack_forget()
                self.canvas.pack_forget()
                if beside:
                    self.canvas.pack(side="left", fill="both", expand=True)
                    side.pack(side="right", fill="y", padx=(px(14), 0))
                else:
                    self.canvas.pack(side="top", fill="x")
                    side.pack(side="top", fill="x", pady=(px(12), 0))
        import responsive
        responsive.on_room(self.frame, arrange)
        self.wrap_keys = responsive.wrap_to_room(head, 90)      # a narrow page continues the keys on a second line
        # Fixed width (the labels wrap at 240 px) but the height follows the text: a long profile
        # channel name used to push the slot facts below the panel (owner's 19-channel heads).
        self.side_width = tk.Frame(side, width=px(240), height=1, background=M.panel)
        self.side_width.pack()
        self.slot_title = label(side, role="label.bold", fg=M.accent)
        self.slot_title.pack(fill="x")
        self.slot_name = label(side, role="section", wraplength=px(240))
        self.slot_name.pack(fill="x", pady=(px(8), 0))
        self.slot_value = label(side, role="display")
        self.slot_value.pack(fill="x", pady=(px(4), px(4)))
        self.slot_facts = label(side, role="body", fg=M.muted, wraplength=px(240))
        self.slot_facts.pack(fill="x")
        self.confirm = label(side, role="body.bold", fg=M.warn, wraplength=px(240))
        self.confirm.pack(fill="x", pady=(px(4), 0))
        self.stats = label(side, role="secondary", fg=M.muted, wraplength=px(240))
        self.stats.pack(fill="x", pady=(px(8), 0))
        self.cells, self.numbers, self.texts = [], [], []
        self.shown = [None] * self.PAGE
        self.page = 0
        self.selected = 1
        self.labels, self.overlaps, self.label_key = [None] * 512, [], None
        self.values = bytes(512)
        self.mode = ("", "")
        self.layout_width = None
        self.canvas.bind("<Configure>", lambda _e: self.layout())
        self.canvas.bind("<Button-1>", self.click)
        self.frame.bind("<Configure>", lambda _e: None)
        ds.SYSTEM.listeners.append(lambda kind: self.relayout() if kind == "scale" else None)
        self.relayout()

    # -- geometry
    def relayout(self):
        px = self._px
        try:
            self.frame.configure(padx=px(17), pady=px(16))
            self.canvas.configure(height=px(250))
            self.side.configure(width=px(272), padx=px(16), pady=px(14))
            self.side_width.configure(width=px(240))
            for widget in (self.slot_name, self.slot_facts, self.confirm, self.stats):
                widget.configure(wraplength=px(240))
        except tk.TclError:
            return
        self.layout_width = None
        self.layout()

    def geometry(self):
        width = max(self._px(300), self.canvas.winfo_width())
        gap = self._px(6)
        cell_w = (width - gap * (self.COLUMNS - 1)) / self.COLUMNS
        cell_h = self._px(58)
        return width, gap, cell_w, cell_h

    def layout(self):
        from workspace_layout import M, font
        width, gap, cell_w, cell_h = self.geometry()
        if width == self.layout_width and self.cells:
            return
        self.layout_width = width
        if not self.cells:
            for index in range(self.PAGE):
                self.cells.append(self.canvas.create_rectangle(0, 0, 1, 1, fill=M.raised, outline=M.border))
                self.numbers.append(self.canvas.create_text(0, 0, text="", fill=M.muted, font=font("body")))
                self.texts.append(self.canvas.create_text(0, 0, text="0", fill=M.text, font=font("subheading")))
            self.marker = self.canvas.create_rectangle(0, 0, 1, 1, outline=M.accent, width=2)
        for index in range(self.PAGE):
            row, column = divmod(index, self.COLUMNS)
            x0, y0 = column * (cell_w + gap), row * (cell_h + gap)
            self.canvas.coords(self.cells[index], x0 + 1, y0 + 1, x0 + cell_w - 1, y0 + cell_h - 1)
            self.canvas.coords(self.numbers[index], x0 + cell_w / 2, y0 + cell_h * .27)
            self.canvas.coords(self.texts[index], x0 + cell_w / 2, y0 + cell_h * .66)
        self.place_marker()

    def place_marker(self):
        if not self.cells:
            return
        index = self.selected - 1 - self.page * self.PAGE
        if 0 <= index < self.PAGE:
            self.canvas.coords(self.marker, *self.canvas.coords(self.cells[index]))
            self.canvas.itemconfigure(self.marker, state="normal")
        else:
            self.canvas.itemconfigure(self.marker, state="hidden")

    def slot_at(self, x, y):
        """The channel (1–512) under a point of the canvas, or None."""
        if not self.layout_width:
            return None
        _width, gap, cell_w, cell_h = self.geometry()
        column, row = int(x // (cell_w + gap)), int(y // (cell_h + gap))
        if 0 <= column < self.COLUMNS and 0 <= row < self.PAGE // self.COLUMNS:
            slot = self.page * self.PAGE + row * self.COLUMNS + column + 1
            return slot if slot <= 512 else None
        return None

    def click(self, event):
        slot = self.slot_at(event.x, event.y)
        if slot is not None:
            self.select_slot(slot)

    def select_slot(self, slot):
        self.selected = max(1, min(512, int(slot)))
        self.page = (self.selected - 1) // self.PAGE
        self.paint()
        self.place_marker()
        self.describe()

    def turn(self, step):
        pages = (512 + self.PAGE - 1) // self.PAGE
        self.page = (self.page + step) % pages
        self.paint()
        self.place_marker()

    def toggle_pause(self):
        self.paused.set(not self.paused.get())
        self.pause_button.configure(text="Resume" if self.paused.get() else "Pause")
        if not self.paused.get():
            self.update(force=True)

    def cell_text(self, slot):
        """The value shown for a channel (on its page), for tools and tests."""
        if self.page != (slot - 1) // self.PAGE:
            self.page = (slot - 1) // self.PAGE
            self.paint()
        return self.canvas.itemcget(self.texts[(slot - 1) % self.PAGE], "text")

    # -- data
    def universes(self):
        titles = self.universe_titles()
        numbers = sorted(set(patched_universes(self.app.patch)) | set(titles))
        return [f"U{u} · {titles.get(u, 'no route')}" for u in numbers], numbers

    def universe_items(self):
        choices, _numbers = self.universes()
        items = [(("● " if choice == self.universe.get() else "   ") + choice,
                  lambda c=choice: (self.universe.set(c), self.update(force=True))) for choice in choices]
        if not items:
            items = [("No patched universe", lambda: None, "disabled")]
        items += [None, (("● " if self.percent.get() else "   ") + "Show values in percent",
                         lambda: (self.percent.set(not self.percent.get()), self.update(force=True)))]
        return items

    def current_universe(self):
        text = self.universe.get()
        try:
            return int(text.split(" ", 1)[0][1:])
        except (ValueError, IndexError):
            return None

    def update(self, force=False):
        if self.paused.get() and not force:
            return
        choices, numbers = self.universes()
        universe = self.current_universe()
        if universe not in numbers:
            universe = numbers[0] if numbers else None
        if universe is not None:
            label = next(c for c, n in zip(choices, numbers) if n == universe)
            if self.universe.get() != label:
                self.universe.set(label)
        short = self.universe.get()
        short = short if len(short) <= 22 else short[:21] + "…"
        set_options(self.universe_button, text=f"{short or 'No universe'}  ▾")
        source, frames, note = self.source.frames()
        self.values = frames.get(universe, bytes(512)) if universe is not None else bytes(512)
        key = (universe, tuple(sorted((f.name, f.universe, f.address, f.footprint) for f in self.app.patch.fixtures.values())))
        if key != self.label_key and universe is not None:
            self.labels, self.overlaps = slot_labels(self.app.patch, universe)
            self.label_key = key
        self.mode = (source, note)
        self.paint_stats(source, note)
        if not self.cells:
            self.layout()
        self.paint()
        self.describe()

    def paint(self):
        from workspace_layout import M
        first = self.page * self.PAGE
        last = min(512, first + self.PAGE)
        set_options(self.page_label, text=f"{first + 1}–{last} of 512")
        conflict = {slot for slot, _names in self.overlaps}
        owners = {}
        for slot in range(first):
            label = self.labels[slot]
            if label is not None:
                owners.setdefault(label.fixture, len(owners))
        percent = self.percent.get()
        for index in range(self.PAGE):
            slot = first + index
            if slot >= 512:
                shown = ("", "", "", "hidden")
            else:
                label = self.labels[slot]
                value = self.values[slot] if slot < len(self.values) else 0
                if label is None:
                    fill = M.panel
                elif slot + 1 in conflict:
                    fill = M.bad_soft
                else:
                    owner = owners.setdefault(label.fixture, len(owners))
                    # Two shades tell neighbouring fixtures apart; a channel with a level is lit.
                    fill = M.accent_soft if value else M.raised if owner % 2 == 0 else M.control
                text = f"{round(value * 100 / 255)}" if percent else str(value)
                shown = (fill, f"{slot + 1:03}", text, "normal", value > 0)
            if self.shown[index] != shown:
                self.shown[index] = shown
                state = shown[3]
                for item in (self.cells[index], self.numbers[index], self.texts[index]):
                    self.canvas.itemconfigure(item, state=state)
                if state == "normal":
                    self.canvas.itemconfigure(self.cells[index], fill=shown[0], outline=M.border)
                    self.canvas.itemconfigure(self.numbers[index], text=shown[1])
                    self.canvas.itemconfigure(self.texts[index], text=shown[2],
                                              fill=M.accent if shown[4] else M.muted)
        self.prev_button.state(["!disabled"])
        self.next_button.state(["!disabled"])

    def paint_stats(self, source, note):
        from workspace_layout import M
        timing = self.source.timing() if source == "Transmitted" else None
        if timing and timing.get("rate_hz"):
            text = (f"TRANSMITTED · {timing['rate_hz']} Hz (target {timing['target_hz']}) · frame "
                    f"{timing['interval_ms']} ms ± {timing['jitter_ms']} ms · frames {timing['frames']:,} · "
                    f"dropped {timing['dropped']} · late {timing['late']} · write errors {timing['write_errors']}"
                    + (f" · last frame {timing['last_frame_age_ms']:.0f} ms ago" if timing.get('last_frame_age_ms')
                       is not None else ""))
            color = M.bad if timing["write_errors"] else M.good
        else:
            text, color = f"{source.upper()} · {note}", (M.warn if source == "Unavailable" else M.muted)
        set_options(self.stats, text=text)
        set_colours(self.stats, foreground=color)

    def describe(self):
        from workspace_layout import M
        universe = self.current_universe()
        slot = self.selected
        label = self.labels[slot - 1] if universe is not None else None
        value = self.values[slot - 1] if slot - 1 < len(self.values) else 0
        set_options(self.slot_title, text=f"U{universe if universe is not None else '–'} / {slot:03}")
        set_options(self.slot_value, text=f"{value} / 255")
        source = self.mode[0]
        verb = "Transmitted" if source == "Transmitted" else "Would send" if source == "Preview" else "Value"
        if label is None:
            set_options(self.slot_name, text="Unpatched")
            set_options(self.slot_facts, text=f"{verb}: {value} ({round(value * 100 / 255)} %)")
            set_options(self.confirm, text="")
            return
        set_options(self.slot_name, text=f"{label.fixture} · {label.attribute}")
        set_options(self.slot_facts, text=(f"Start address {label.address} · slot {label.index} of {label.footprint}\n"
                                           f"{verb}: {value} ({round(value * 100 / 255)} %)"))
        state = self.presence().get(label.fixture, "Not checked")
        set_options(self.confirm, text=f"Fixture: {state}" + ("" if state == "RDM reply" else " · not confirmed"))
        set_colours(self.confirm, foreground=M.good if state == "RDM reply" else M.bad if state == "No RDM reply" else M.warn)


class DiagnosticsPanel:
    """Findings list with guidance for the selected finding."""

    def __init__(self, parent, run_check):
        self.frame = card(parent, "Fixture diagnostics")
        self.run = ttk.Button(self.frame.head, text="Run RDM check", style="Compact.TButton", command=run_check)
        self.run.pack(side="right")
        self.summary = tk.Label(self.frame.body, background=PANEL, foreground=SUBTLE, anchor="w", justify="left",
                                font=("Segoe UI", 9), wraplength=360)
        self.summary.pack(fill="x")
        self.table = ttk.Treeview(self.frame.body, columns=("finding", "where"), show="tree headings", height=5,
                                  selectmode="browse", style="Hw.Treeview")
        self.table.heading("#0", text="Severity")
        self.table.column("#0", width=72, minwidth=60, stretch=False)
        self.table.heading("finding", text="Finding")
        self.table.column("finding", width=130, minwidth=90, stretch=False)
        self.table.heading("where", text="Fixture · universe @ address")
        self.table.column("where", width=170, minwidth=120)
        for severity, color in SEVERITY_COLORS.items():
            self.table.tag_configure(severity, foreground=color)
        self.table.pack(fill="both", expand=True, pady=(4, 4))
        self.guidance = tk.Label(self.frame.body, background="#101e2c", foreground=TEXT, anchor="nw", justify="left",
                                 font=("Segoe UI", 9), wraplength=360, padx=8, pady=6, height=3)
        self.guidance.pack(fill="x")
        self.findings, self.shown = [], None
        self.table.bind("<<TreeviewSelect>>", lambda _e: self.explain())

    def show(self, findings, summary):
        set_options(self.summary, text=summary)
        signature = tuple(findings)
        if signature == self.shown:
            return
        self.shown, self.findings = signature, list(findings)
        chosen = self.table.selection()
        self.table.delete(*self.table.get_children())
        for index, finding in enumerate(findings):
            self.table.insert("", "end", iid=str(index), text=finding.severity,
                              values=(finding.kind, finding.where), tags=(finding.severity,))
        if findings:
            self.table.selection_set(chosen[0] if chosen and int(chosen[0]) < len(findings) else "0")
        self.explain()

    def explain(self):
        chosen = self.table.selection()
        if not chosen or not self.findings:
            set_options(self.guidance, text="No findings. Patch, routes and the last RDM check agree."
                        if not self.findings else "Select a finding to see what to check.")
            return
        finding = self.findings[int(chosen[0])]
        set_options(self.guidance, text=finding.guidance)
