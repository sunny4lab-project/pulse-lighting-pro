"""Dashboard workspace for the shared enterprise console."""
import tkinter as tk
from tkinter import ttk


def build_dashboard(page, app):
    """Figma 85:1186: four figures, the stage beside the cue queue, universe output beside recent activity."""
    import ui_kit
    from enterprise_theme import workspace_header
    actions = workspace_header(page, "Overview / dashboard", "Dashboard", "Rehearsal preview")
    ttk.Button(actions, text="Open show control", style="Primary.Compact.TButton",
               command=lambda: app.select_workspace("Show Control")).pack(side="right")
    metrics = ui_kit.metric_row(page, ("Current cue", "Fixtures", "Universes", "Output"))
    summaries = [(box.value, box.detail) for box in metrics.values()]

    middle = ttk.Frame(page)
    middle.pack(fill="both", expand=True, padx=8, pady=(0, 12))
    middle._own_layout = True
    middle.columnconfigure(0, weight=5, uniform="dashboard")
    middle.columnconfigure(1, weight=3, uniform="dashboard")
    middle.rowconfigure(0, weight=1)
    stage = ui_kit.Panel(middle, text="Stage preview", tag="LIVE 3D")
    stage.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
    cues = ui_kit.Panel(middle, text="Cue queue")
    cues.grid(row=0, column=1, sticky="nsew")
    import responsive

    def arrange(width):
        """The queue beside the stage; under it on a narrow page (large text on a small screen)."""
        beside = width >= 900
        if beside == getattr(middle, "_beside", None):
            return
        middle._beside = beside
        stage.grid(row=0, column=0, sticky="nsew", padx=(0, 12 if beside else 0))
        cues.grid(row=0 if beside else 1, column=1 if beside else 0, sticky="nsew", pady=(0 if beside else 12, 0))
        middle.columnconfigure(1, weight=3 if beside else 0, uniform="dashboard" if beside else "")
    responsive.on_room(middle, arrange)
    stage_actions = ttk.Frame(stage)
    stage_actions.pack(side="bottom", fill="x", pady=(10, 0))
    ttk.Button(stage_actions, text="Open Visualizer", style="Compact.TButton",
               command=lambda: app.select_workspace("Enterprise programmer", "Visualizer")).pack(side="left")
    ttk.Button(stage_actions, text="Edit stage (F12)", style="Compact.TButton",
               command=app.open_stage_view).pack(side="left", padx=(8, 0))
    app.dashboard_stage = tk.Canvas(stage, width=300, height=250, background="#0a1520", highlightthickness=0)
    app.dashboard_stage.pack(fill="both", expand=True)
    cue_actions = ttk.Frame(cues)
    cue_actions.pack(side="bottom", fill="x", pady=(10, 0))
    ttk.Button(cue_actions, text="GO next", style="Primary.Compact.TButton",
               command=lambda: app.go_next_cue()).pack(side="left")
    ttk.Button(cue_actions, text="Open Timeline", style="Compact.TButton",
               command=lambda: app.select_workspace("Timeline")).pack(side="left", padx=(8, 0))
    queue = ttk.Treeview(cues, columns=("name", "state"), show="tree headings", height=6)
    for column, text, width, stretch in (("#0", "Cue", 48, False), ("name", "Name", 120, True), ("state", "State", 96, False)):
        queue.heading(column, text=text, anchor="w")
        queue.column(column, width=width, minwidth=40, stretch=stretch)
    import design_system as ds

    def size_state(kind=None):
        if kind not in (None, "scale"):
            return
        try:
            for column, width in (("#0", 48), ("state", 92)):
                queue.column(column, width=round(width * max(1.0, ds.SYSTEM.scale)))
        except tk.TclError:
            pass
    ds.SYSTEM.listeners.append(size_state)
    size_state()
    queue.pack(fill="both", expand=True)
    queue.tag_configure("odd", background="#112030")
    queue.tag_configure("active", background="#14323f", foreground="#55ebf0")
    queue.tag_configure("next", foreground="#e9ba73")

    lower = ttk.Frame(page)
    lower.pack(fill="x", padx=8, pady=(0, 8))
    lower._own_layout = True
    for column in (0, 1):
        lower.columnconfigure(column, weight=1, uniform="dashboard lower")
    universe_panel = ui_kit.Panel(lower, text="Universe output")
    universe_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
    activity_panel = ui_kit.Panel(lower, text="Recent activity")
    activity_panel.grid(row=0, column=1, sticky="nsew")
    universes = tk.Canvas(universe_panel, height=78, background="#0d1823", highlightthickness=0)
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
    activity = ttk.Treeview(activity_panel, show="tree", height=3)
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
            (f"{len(live & set(counts))} / {len(counts)}", "Sending / patched"),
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
                queue.insert("", "end", text=f"{number:02}", values=(name, state), tags=tags or (("odd",) if number % 2 else ()))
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
