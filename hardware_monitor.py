"""Hardware page widgets: DMX output monitor and fixture diagnostics (Figma 68:3).

The monitor draws all 512 slots of one universe on a single canvas (1 024 items, created
once) and only reconfigures the cells whose value or owner changed, so a full universe
at 2.5 updates per second costs well under 1 % CPU. It never sends anything: values come
from dmx_monitor.MonitorSource (transmitted frames, or a labelled preview).
"""
import tkinter as tk
from tkinter import ttk

from dmx_monitor import MonitorSource, patched_universes, slot_labels
from enterprise_theme import ACCENT, PANEL, SUBTLE, TEXT
from widget_updates import set_options

BORDER = "#24394a"
CELL_EMPTY, CELL_A, CELL_B, CELL_CONFLICT = "#0e1823", "#163344", "#1d3559", "#4a2030"
GOOD, WARN, BAD = "#49e8a3", "#f1bd70", "#f0606e"
COLUMNS, ROWS, GUTTER = 32, 16, 34
SEVERITY_COLORS = {"Fault": BAD, "Warning": WARN, "Info": SUBTLE}


def card(parent, title):
    """Figma card: dark panel, 1 px border, bold title row with a right-hand action area."""
    frame = tk.Frame(parent, background=PANEL, highlightthickness=1, highlightbackground=BORDER, padx=12, pady=10)
    head = tk.Frame(frame, background=PANEL)
    head.pack(fill="x", pady=(0, 6))
    tk.Label(head, text=title, background=PANEL, foreground=TEXT, font=("Segoe UI", 11, "bold")).pack(side="left")
    frame.head = head
    frame.body = tk.Frame(frame, background=PANEL)
    frame.body.pack(fill="both", expand=True)
    return frame


class OutputMonitor:
    """512-slot monitor for one universe, with transmission statistics and a slot inspector."""

    def __init__(self, parent, app, universe_titles=lambda: {}, presence=lambda: {}):
        self.app = app
        self.source = MonitorSource(app)
        self.universe_titles, self.presence = universe_titles, presence
        self.frame = card(parent, "DMX output monitor")
        head = self.frame.head
        self.universe = tk.StringVar(self.frame)
        self.universe_box = ttk.Combobox(head, textvariable=self.universe, state="readonly", width=30)
        self.universe_box.pack(side="left", padx=(12, 0))
        self.universe_box.bind("<<ComboboxSelected>>", lambda _e: self.update(force=True))
        self.percent, self.paused = tk.BooleanVar(self.frame), tk.BooleanVar(self.frame)
        ttk.Checkbutton(head, text="Pause", variable=self.paused).pack(side="right")
        ttk.Checkbutton(head, text="Percent", variable=self.percent,
                        command=lambda: self.update(force=True)).pack(side="right", padx=(0, 10))
        self.stats = tk.Label(self.frame.body, background=PANEL, foreground=SUBTLE, anchor="w", justify="left",
                              font=("Segoe UI", 9))
        self.stats.pack(fill="x", pady=(0, 6))
        body = tk.Frame(self.frame.body, background=PANEL)
        body.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(body, background=PANEL, highlightthickness=0, height=ROWS * 17, width=600)
        self.canvas.pack(side="left", fill="both", expand=True)
        side = tk.Frame(body, background="#101e2c", padx=10, pady=8, width=270)
        side.pack(side="right", fill="y", padx=(12, 0))
        side.pack_propagate(False)
        self.slot_title = tk.Label(side, background="#101e2c", foreground=ACCENT, font=("Segoe UI", 8, "bold"),
                                   anchor="w")
        self.slot_title.pack(fill="x")
        self.slot_name = tk.Label(side, background="#101e2c", foreground=TEXT, font=("Segoe UI", 12, "bold"),
                                  anchor="w", justify="left", wraplength=250)
        self.slot_name.pack(fill="x", pady=(0, 4))
        self.slot_facts = tk.Label(side, background="#101e2c", foreground=SUBTLE, font=("Segoe UI", 9),
                                   anchor="nw", justify="left", wraplength=250)
        self.slot_facts.pack(fill="x")
        self.confirm = tk.Label(side, background="#101e2c", foreground=WARN, font=("Segoe UI", 9, "bold"),
                                anchor="w", justify="left", wraplength=250)
        self.confirm.pack(fill="x", pady=(6, 0))
        tk.Label(side, background="#101e2c", foreground=SUBTLE, font=("Segoe UI", 8), anchor="w", justify="left",
                 wraplength=250, text="DMX has no return path: values here are what the console sends. "
                                      "Only an RDM reply shows that a fixture is present.").pack(fill="x", pady=(6, 0))
        self.cells, self.texts, self.row_labels = [], [], []
        self.shown = [None] * 512          # (fill, text) per slot, to reconfigure only changes
        self.selected = 1
        self.labels, self.overlaps, self.label_key = [None] * 512, [], None
        self.values = bytes(512)
        self.mode = ("", "")
        self.layout_width = None
        self.canvas.bind("<Configure>", lambda _e: self.layout())
        self.canvas.bind("<Button-1>", self.click)

    # -- geometry
    def layout(self):
        width = max(400, self.canvas.winfo_width())
        if width == self.layout_width and self.cells:
            return
        self.layout_width = width
        cell_w = (width - GUTTER) / COLUMNS
        cell_h = 16
        if not self.cells:
            for row in range(ROWS):
                self.row_labels.append(self.canvas.create_text(0, 0, text=str(row * COLUMNS + 1), anchor="e",
                                                               fill=SUBTLE, font=("Segoe UI", 7, "bold")))
            for slot in range(512):
                self.cells.append(self.canvas.create_rectangle(0, 0, 1, 1, fill=CELL_EMPTY, width=0))
                self.texts.append(self.canvas.create_text(0, 0, text="0", fill=SUBTLE, font=("Segoe UI", 7)))
            self.marker = self.canvas.create_rectangle(0, 0, 1, 1, outline=ACCENT, width=2)
        for row in range(ROWS):
            self.canvas.coords(self.row_labels[row], GUTTER - 4, row * (cell_h + 1) + cell_h / 2)
        for slot in range(512):
            row, column = divmod(slot, COLUMNS)
            x0, y0 = GUTTER + column * cell_w, row * (cell_h + 1)
            self.canvas.coords(self.cells[slot], x0, y0, x0 + cell_w - 1, y0 + cell_h)
            self.canvas.coords(self.texts[slot], x0 + cell_w / 2, y0 + cell_h / 2)
        self.place_marker()

    def place_marker(self):
        if self.cells:
            self.canvas.coords(self.marker, *self.canvas.coords(self.cells[self.selected - 1]))

    def click(self, event):
        if not self.layout_width:
            return
        cell_w = (self.layout_width - GUTTER) / COLUMNS
        column, row = int((event.x - GUTTER) // cell_w), int(event.y // 17)
        if 0 <= column < COLUMNS and 0 <= row < ROWS:
            self.selected = row * COLUMNS + column + 1
            self.place_marker()
            self.describe()

    # -- data
    def universes(self):
        titles = self.universe_titles()
        numbers = sorted(set(patched_universes(self.app.patch)) | set(titles))
        return [f"U{u} · {titles.get(u, 'no route')}" for u in numbers], numbers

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
        set_options(self.universe_box, values=choices)
        universe = self.current_universe()
        if universe not in numbers:
            universe = numbers[0] if numbers else None
        if universe is not None:
            label = next(c for c, n in zip(choices, numbers) if n == universe)
            if self.universe.get() != label:
                self.universe.set(label)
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
        owners = {}
        conflict = {slot for slot, _names in self.overlaps}
        percent = self.percent.get()
        for slot in range(512):
            label = self.labels[slot]
            value = self.values[slot] if slot < len(self.values) else 0
            if label is None:
                fill = CELL_EMPTY
            elif slot + 1 in conflict:
                fill = CELL_CONFLICT
            else:
                index = owners.setdefault(label.fixture, len(owners))
                fill = CELL_A if index % 2 == 0 else CELL_B
            text = f"{round(value * 100 / 255)}" if percent else str(value)
            shown = (fill, text, value > 0)
            if self.shown[slot] != shown:
                self.shown[slot] = shown
                self.canvas.itemconfigure(self.cells[slot], fill=fill)
                self.canvas.itemconfigure(self.texts[slot], text=text, fill=TEXT if value else SUBTLE)
        self.describe()

    def paint_stats(self, source, note):
        timing = self.source.timing() if source == "Transmitted" else None
        if timing and timing.get("rate_hz"):
            text = (f"TRANSMITTED · {timing['rate_hz']} Hz (target {timing['target_hz']}) · frame "
                    f"{timing['interval_ms']} ms ± {timing['jitter_ms']} ms · frames {timing['frames']:,} · "
                    f"dropped {timing['dropped']} · late {timing['late']} · write errors {timing['write_errors']}"
                    + (f" · last frame {timing['last_frame_age_ms']:.0f} ms ago" if timing.get('last_frame_age_ms')
                       is not None else ""))
            color = BAD if timing["write_errors"] else GOOD
        else:
            text, color = f"{source.upper()} · {note}", (WARN if source == "Unavailable" else SUBTLE)
        set_options(self.stats, text=text, foreground=color)

    def describe(self):
        universe = self.current_universe()
        slot = self.selected
        label = self.labels[slot - 1] if universe is not None else None
        value = self.values[slot - 1] if slot - 1 < len(self.values) else 0
        set_options(self.slot_title, text=f"CHANNEL U{universe if universe is not None else '–'} · {slot}")
        source = self.mode[0]
        verb = "Transmitted" if source == "Transmitted" else "Would send" if source == "Preview" else "Value"
        if label is None:
            set_options(self.slot_name, text="Unpatched slot")
            set_options(self.slot_facts, text=f"{verb}: {value} ({round(value * 100 / 255)} %)")
            set_options(self.confirm, text="")
            return
        set_options(self.slot_name, text=f"{label.fixture} · {label.attribute}")
        set_options(self.slot_facts, text=(f"Start address {label.address} · slot {label.index} of {label.footprint}\n"
                                           f"{verb}: {value} ({round(value * 100 / 255)} %)"))
        state = self.presence().get(label.fixture, "Not checked")
        set_options(self.confirm, text=f"Fixture: {state}" + ("" if state == "RDM reply" else " · not confirmed"),
                    foreground=GOOD if state == "RDM reply" else BAD if state == "No RDM reply" else WARN)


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
