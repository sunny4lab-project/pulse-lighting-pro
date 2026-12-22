"""Dashboard workspace for the shared enterprise console."""
import tkinter as tk
from tkinter import ttk


def build_dashboard(page, app):
    title = ttk.Frame(page, padding=(8, 6))
    title.pack(fill="x")
    ttk.Label(title, text="Dashboard", style="Header.TLabel").pack(side="left")
    ttk.Button(title, text="Open show control",
               command=lambda: app.select_workspace("Show Control")).pack(side="right")

    metrics = ttk.Frame(page)
    metrics.pack(fill="x", pady=(0, 6))
    summaries = []
    for index, name in enumerate(("Current cue", "Fixture inventory", "Active universes", "Output")):
        card = ttk.LabelFrame(metrics, text=name, padding=6)
        card.grid(row=0, column=index, sticky="nsew", padx=2)
        metrics.columnconfigure(index, weight=1, uniform="dashboard metrics")
        value = ttk.Label(card, style="Metric.TLabel")
        value.pack(anchor="w")
        detail = ttk.Label(card, style="Muted.TLabel")
        detail.pack(anchor="w")

        summaries.append((value, detail))

    def wrap_metrics(event):
        # "Output Disarmed" wraps in a narrow card instead of being clipped. The width comes from
        # the row, which the labels do not change: wrapping to each card's own width fed back into
        # the card width and never settled (found by the show compatibility check).
        width = max(80, event.width // 4 - 30)
        for value, detail in summaries:
            for label in (value, detail):
                if str(label.cget("wraplength")) != str(width):
                    label.configure(wraplength=width)
    metrics.bind("<Configure>", wrap_metrics, add="+")

    middle = ttk.Panedwindow(page, orient="horizontal")
    middle.pack(fill="both", expand=True, pady=(0, 6))
    stage = ttk.LabelFrame(middle, text="Live stage preview · Main stage · 3D", padding=5)
    cues = ttk.LabelFrame(middle, text="Cue queue", padding=5)
    middle.add(stage, weight=2)
    middle.add(cues, weight=1)
    app.dashboard_stage = tk.Canvas(stage, width=300, height=340, background="#0a1520", highlightthickness=0)
    app.dashboard_stage.pack(fill="both", expand=True)
    stage_actions = ttk.Frame(stage)
    stage_actions.pack(fill="x", pady=(4, 0))
    ttk.Button(stage_actions, text="Open Visualizer",
               command=lambda: app.select_workspace("Enterprise programmer", "Visualizer")).pack(side="right")
    ttk.Button(stage_actions, text="Edit stage (F12)",
               command=app.open_stage_view).pack(side="right", padx=(0, 4))
    queue = ttk.Treeview(cues, columns=("state",), show="tree headings", height=10)
    queue.heading("#0", text="Cue")
    queue.heading("state", text="State")
    queue.column("#0", width=140)
    import design_system as ds
    queue.column("state", width=round(96 * max(1.0, ds.SYSTEM.scale)), minwidth=80, stretch=False)

    def size_state(kind=None):
        if kind not in (None, "scale"):
            return
        try:
            queue.column("state", width=round(96 * max(1.0, ds.SYSTEM.scale)))
        except tk.TclError:
            pass
    ds.SYSTEM.listeners.append(size_state)
    queue.pack(fill="both", expand=True)
    queue.tag_configure("active", background="#14323f", foreground="#55ebf0")
    queue.tag_configure("next", foreground="#e9ba73")

    lower = ttk.Panedwindow(page, orient="horizontal")
    lower.pack(fill="both", expand=True)
    universe_panel = ttk.LabelFrame(lower, text="Universe output", padding=5)
    activity_panel = ttk.LabelFrame(lower, text="Recent activity", padding=5)
    lower.add(universe_panel, weight=1)
    lower.add(activity_panel, weight=1)
    universes = tk.Canvas(universe_panel, height=110, background="#0d1823", highlightthickness=0)
    universes.pack(fill="both", expand=True)
    universe_rows = []

    def draw_universes(_event=None):
        """One row per universe: label, fill bar of patched slots, and count (Figma Dashboard)."""
        universes.delete("all")
        width = max(200, universes.winfo_width())
        colors = ("#55ebf0", "#76a9fa", "#ab8afa", "#5de1a0")
        if not universe_rows:
            universes.create_text(8, 14, text="No universes patched", anchor="w", fill="#a1b4c6",
                                  font=("Segoe UI", 9))
        for row, (number, slots, live) in enumerate(universe_rows[:8]):
            y = 14 + row * 24
            color = colors[row % len(colors)]
            universes.create_text(8, y, text=f"U{number:02}", anchor="w", fill=color,
                                  font=("Segoe UI", 9, "bold"))
            universes.create_text(48, y, text="live" if live else "idle", anchor="w",
                                  fill="#5de1a0" if live else "#a1b4c6", font=("Segoe UI", 8))
            left, right = 92, width - 96
            universes.create_rectangle(left, y - 3, right, y + 3, fill="#1a2a3a", outline="")
            universes.create_rectangle(left, y - 3, left + (right - left) * slots / 512, y + 3,
                                       fill=color, outline="")
            universes.create_text(width - 8, y, text=f"{slots} / 512 ch", anchor="e", fill="#a1b4c6",
                                  font=("Segoe UI", 8))

    universes.bind("<Configure>", draw_universes)
    activity = ttk.Treeview(activity_panel, show="tree", height=4)
    activity.column("#0", width=150)
    activity.pack(fill="both", expand=True)
    last_cues = last_patch = last_event = None

    def refresh():
        nonlocal last_cues, last_patch, last_event
        active = app.active_cue
        cue = app.cue_names.get(active, str(active)) if active else "No active cue"
        config = getattr(app, "installation_session", None)
        live = set(config.last_written_frames) if config else set()
        output = app.output_caption()
        counts = {}
        for fixture in app.patch.fixtures.values():
            counts[fixture.universe] = counts.get(fixture.universe, 0) + fixture.footprint
        groups = {fixture.group for fixture in app.patch.fixtures.values()}
        cards = (
            (cue, app.show_name.get() or "No show open"),
            (str(len(app.patch.fixtures)), f"Across {len(groups)} group{'s' if len(groups) != 1 else ''}"),
            (f"{len(live & set(counts))} / {len(counts)}", "Transmitting / patched"),
            (output.title(), "Simulation only" if app.patch.simulation_only else "Physical output routes"),
        )
        for (value_label, detail_label), (value, detail) in zip(summaries, cards):
            if value_label.cget("text") != value:
                value_label.configure(text=value)
            if detail_label.cget("text") != detail:
                detail_label.configure(text=detail)
        keys = sorted(app.cues)
        rows = tuple((key, app.cue_names.get(key, f"Bank {key[0]} · Cue {key[1]+1}")) for key in keys)
        upcoming = keys[keys.index(active) + 1] if active in keys and keys.index(active) + 1 < len(keys) else None
        if (active, rows) != last_cues:
            last_cues = active, rows
            queue.delete(*queue.get_children())
            for number, (key, name) in enumerate(rows, 1):
                state, tags = (("On stage", ("active",)) if key == active else
                               ("Next", ("next",)) if key == upcoming else ("Queued", ()))
                queue.insert("", "end", text=f"{number:02}   {name}", values=(state,), tags=tags)
        patch_state = (tuple(sorted(counts.items())), frozenset(live))
        if patch_state != last_patch:
            last_patch = patch_state
            universe_rows[:] = [(number, slots, number in live) for number, slots in sorted(counts.items())]
            draw_universes()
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
