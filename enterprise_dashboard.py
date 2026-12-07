"""Dashboard workspace for the shared enterprise console."""
import tkinter as tk
from tkinter import ttk


def build_dashboard(page, app):
    title = ttk.Frame(page, padding=(8, 6))
    title.pack(fill="x")
    ttk.Label(title, text="Dashboard", style="Header.TLabel").pack(side="left")
    ttk.Button(title, text="Open show control",
               command=lambda: app.select_workspace("Live Console", "Live")).pack(side="right")

    metrics = ttk.Frame(page)
    metrics.pack(fill="x", pady=(0, 6))
    summaries = []
    for index, name in enumerate(("Current cue", "Fixture inventory", "Active universes", "Output")):
        card = ttk.LabelFrame(metrics, text=name, padding=6)
        card.grid(row=0, column=index, sticky="nsew", padx=2)
        metrics.columnconfigure(index, weight=1, uniform="dashboard metrics")
        value = ttk.Label(card, style="Accent.TLabel", width=13, wraplength=125)
        value.pack(anchor="w")
        summaries.append(value)

    middle = ttk.Panedwindow(page, orient="horizontal")
    middle.pack(fill="both", expand=True, pady=(0, 6))
    stage = ttk.LabelFrame(middle, text="Live stage view", padding=5)
    cues = ttk.LabelFrame(middle, text="Cue queue", padding=5)
    middle.add(stage, weight=2)
    middle.add(cues, weight=1)
    app.dashboard_stage = tk.Canvas(stage, width=300, height=220, background="#0a1520", highlightthickness=0)
    app.dashboard_stage.pack(fill="both", expand=True)
    stage_actions = ttk.Frame(stage)
    stage_actions.pack(fill="x", pady=(4, 0))
    ttk.Button(stage_actions, text="Open Visualizer",
               command=lambda: app.select_workspace("Enterprise programmer", "Visualizer")).pack(side="right")
    ttk.Button(stage_actions, text="Edit stage (F12)",
               command=app.open_stage_view).pack(side="right", padx=(0, 4))
    queue = ttk.Treeview(cues, columns=("state",), show="tree headings", height=6)
    queue.heading("#0", text="Cue")
    queue.heading("state", text="State")
    queue.column("#0", width=110)
    queue.column("state", width=76, stretch=False)
    queue.pack(fill="both", expand=True)
    queue.tag_configure("active", background="#14323f", foreground="#55ebf0")

    lower = ttk.Panedwindow(page, orient="horizontal")
    lower.pack(fill="both", expand=True)
    universe_panel = ttk.LabelFrame(lower, text="Universe output", padding=5)
    activity_panel = ttk.LabelFrame(lower, text="Recent activity", padding=5)
    lower.add(universe_panel, weight=1)
    lower.add(activity_panel, weight=1)
    universes = ttk.Treeview(universe_panel, columns=("channels", "activity"), show="headings", height=4)
    for column, label in (("channels", "Universe"), ("activity", "Patched slots")):
        universes.heading(column, text=label)
        universes.column(column, width=100)
    universes.pack(fill="both", expand=True)
    activity = ttk.Treeview(activity_panel, show="tree", height=4)
    activity.column("#0", width=150)
    activity.pack(fill="both", expand=True)
    last_cues = last_patch = last_event = None

    def refresh():
        nonlocal last_cues, last_patch, last_event
        active = app.active_cue
        cue = app.cue_names.get(active, str(active)) if active else "No active cue"
        config = getattr(app, "installation_session", None)
        transmitted = len(config.last_written_frames) if config else 0
        output = app.output_caption()
        for widget, value in zip(summaries, (cue, str(len(app.patch.fixtures)), str(transmitted), output.title())):
            if widget.cget("text") != value:
                widget.configure(text=value)
        rows = tuple((key, app.cue_names.get(key, f"Bank {key[0]} · Cue {key[1]+1}"))
                     for key in sorted(app.cues))
        if (active, rows) != last_cues:
            last_cues = active, rows
            queue.delete(*queue.get_children())
            for key, name in rows:
                queue.insert("", "end", text=name, values=("On stage" if key == active else "Queued",),
                             tags=("active",) if key == active else ())
        counts = {}
        for fixture in app.patch.fixtures.values():
            counts[fixture.universe] = counts.get(fixture.universe, 0) + fixture.footprint
        if counts != last_patch:
            last_patch = counts
            universes.delete(*universes.get_children())
            for number, slots in sorted(counts.items()):
                universes.insert("", "end", values=(f"U{number:02}", f"{slots} / 512"))
        event = (app.show_name.get(), active, cue, output)
        if event != last_event:
            show, _, current, state = event
            if last_event is None or show != last_event[0]:
                activity.insert("", 0, text=f"Show · {show}")
            if last_event is None or state != last_event[3]:
                activity.insert("", 0, text=state.title())
            if active and (last_event is None or event[1:3] != last_event[1:3]):
                activity.insert("", 0, text=f"On stage · {current}")
            activity.delete(*activity.get_children()[20:])
            last_event = event

    return refresh
