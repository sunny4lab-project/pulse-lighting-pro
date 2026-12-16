"""Guided commissioning window: one fixture at a time, then a group (fixture_commissioning plans).

Opened from Installation Output on a reviewed installation. Each step loads programmer values that
lie inside the review; the other fixtures sit at their safe frames. The window never arms output
and never releases blackout on an armed output: on a disarmed console the steps rehearse in the
Visualizer, and every result is tagged with the output mode it was observed on.
"""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from fixture_commissioning import (FAIL, PASS, PHYSICAL, SIMULATED, SKIP, CommissioningRecord,
                                   fixture_plan, group_plan, held_channels)
from programmer import apply_attributes


def operator_name(app):
    session = getattr(getattr(app, "operators", None), "session", None)
    return f"{session[0]} ({session[1]})" if session else ""


def output_mode(app):
    """Physical only when Installation Output is armed and its levels are enabled."""
    live = getattr(app, "live_output", None)
    if live is not None and live.running:
        return SIMULATED if app.patch.blackout else PHYSICAL
    session = getattr(app, "installation_session", None)
    if session is not None and not getattr(session, "_blackout_latched", True) and not app.patch.blackout:
        return PHYSICAL
    return SIMULATED


def protected_slots(app, fixture):
    try:
        from fixture_catalog import load_catalog
        from safe_frame import profile_for
        catalog, _problems = load_catalog(include_library=False)
    except Exception:          # the catalog is optional evidence; the review itself is enforced
        catalog = []
    try:
        profile, _source = profile_for(fixture, getattr(app.patch, "rdm_fixtures", {}), catalog)
    except (TypeError, AttributeError, KeyError):
        profile = None
    return (profile or {}).get("protected", [])


def open_fixture_commissioning(app, installation, parent=None):
    window = tk.Toplevel(parent or app.r)
    window.title("Test fixtures")
    app.fixture_commissioning_window = window
    try:
        scale = max(1.0, float(window.tk.call("tk", "scaling")) / 1.333)
    except (tk.TclError, ValueError):
        scale = 1.0
    window.geometry(f"{int(980 * scale)}x{int(620 * scale)}")
    frame = ttk.Frame(window, padding=12)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Test fixtures", font=("Segoe UI", 13, "bold")).pack(anchor="w")
    ttk.Label(frame, wraplength=int(940 * scale), justify="left", text=(
        "Pick a fixture, press Start, then Apply each step and watch the fixture: intensity, colours, "
        "movement, zoom and blackout. The other fixtures stay dark. With Output on the steps go to the "
        "real fixture; with Output off they show in the Visualizer. Esc blacks out at any time. "
        "Service channels (reset, lamp) are never driven.")).pack(anchor="w", pady=(2, 8))
    mode_banner = ttk.Label(frame, font=("Segoe UI", 10, "bold"))
    mode_banner.pack(anchor="w")

    chooser = ttk.Frame(frame)
    chooser.pack(fill="x", pady=(8, 4))
    patched = {n: app.patch.fixtures[n] for n in installation.entries if n in app.patch.fixtures}
    names = sorted(patched, key=lambda n: (patched[n].universe, patched[n].address, n))
    # The list shows the inventory ID and address (MH-001 · U1.001): fixture names are often the
    # same long model name for every head of a rig.
    try:
        from fixture_console import fixture_ids
        from patch_math import fixture_type
        ids = fixture_ids(patched, {n: fixture_type(f.channels) for n, f in patched.items()})
    except (ImportError, KeyError, AttributeError):
        ids = {}
    labels = [f"{ids.get(n, n)} · U{patched[n].universe}.{patched[n].address:03}" for n in names]
    by_label = dict(zip(labels, names))
    groups = sorted({f.group for f in patched.values()})
    kind = tk.StringVar(window, value="One fixture")
    subject = tk.StringVar(window, value=labels[0] if labels else "")
    ttk.Combobox(chooser, textvariable=kind, values=("One fixture", "Group"), state="readonly",
                 width=12).pack(side="left")
    pick = ttk.Combobox(chooser, textvariable=subject, values=labels, state="readonly", width=28)
    pick.pack(side="left", padx=6)

    def switch(_event=None):
        values = labels if kind.get() == "One fixture" else ["All reviewed fixtures", *groups]
        pick.configure(values=values)
        subject.set(values[0] if values else "")
    kind.trace_add("write", lambda *_: switch())

    body = ttk.Panedwindow(frame, orient="horizontal")
    body.pack(fill="both", expand=True, pady=(6, 0))
    left = ttk.Frame(body)
    right = ttk.Frame(body, padding=(10, 0, 0, 0))
    body.add(left, weight=3)
    body.add(right, weight=2)
    tree = ttk.Treeview(left, columns=("test", "result", "mode"), show="headings", selectmode="browse")
    for key, label, width in (("test", "Step", 300), ("result", "Result", 90), ("mode", "Observed on", 200)):
        tree.heading(key, text=label)
        tree.column(key, width=int(width * scale), stretch=key == "test")
    tree.tag_configure("held", foreground="#8b96ad")
    tree.tag_configure(PASS, foreground="#5de1a0")
    tree.tag_configure(FAIL, foreground="#ff8a9a")
    tree.pack(fill="both", expand=True)
    detail = ttk.Label(right, wraplength=int(360 * scale), justify="left")
    detail.pack(anchor="w", fill="x")
    held_label = ttk.Label(right, wraplength=int(360 * scale), justify="left", foreground="#8b96ad")
    held_label.pack(anchor="w", fill="x", pady=(8, 0))
    note = tk.StringVar(window)
    ttk.Label(right, text="Observation / note").pack(anchor="w", pady=(10, 0))
    ttk.Entry(right, textvariable=note).pack(fill="x")
    actions = ttk.Frame(right)
    actions.pack(fill="x", pady=(8, 0))
    status = ttk.Label(frame, wraplength=int(940 * scale), justify="left", foreground="#f5b84b")
    status.pack(anchor="w", fill="x", pady=(6, 0))
    state = {"record": None, "steps": [], "current": None}

    def paint_mode():
        mode = output_mode(app)
        mode_banner.configure(text=f"Output: {mode}",
                              foreground="#ff8a9a" if mode == PHYSICAL else "#7cc4ff")

    def paint():
        tree.delete(*tree.get_children())
        record = state["record"]
        for step in state["steps"]:
            result = record.results.get(step.id, {}) if record else {}
            tags = ("held",) if step.held else ((result["result"],) if result else ())
            tree.insert("", "end", iid=step.id, tags=tags, values=(
                f"{step.id} · {step.category}: {step.title}", result.get("result", "Held" if step.held else "—"),
                result.get("mode", "")))
        if state["current"]:
            tree.selection_set(state["current"])
            tree.see(state["current"])
        if record:
            status.configure(text=f"{record.subject}: {record.outcome()}")
        paint_mode()

    def current_step():
        selection = tree.selection()
        return next((s for s in state["steps"] if selection and s.id == selection[0]), None)

    def show(_event=None):
        step = current_step()
        state["current"] = step.id if step else None
        if step is None:
            detail.configure(text="")
            return
        detail.configure(text=f"{step.title}\n\nExpected: {step.expected}"
                              + ("\n\nPress Apply step, then Blackout now, and watch the fixture." if step.blackout else ""))
        held_label.configure(text=f"Held at safe value: {step.held}" if step.held else "")
    tree.bind("<<TreeviewSelect>>", show)

    def start():
        operator = operator_name(app)
        try:
            if kind.get() == "One fixture":
                fixture = app.patch.fixtures[by_label.get(subject.get(), subject.get())]
                steps = fixture_plan(fixture, installation.entries[fixture.name], installation.allowed[fixture.name],
                                     protected_slots(app, fixture))
            else:
                chosen = [app.patch.fixtures[n] for n in names
                          if subject.get() == "All reviewed fixtures" or app.patch.fixtures[n].group == subject.get()]
                steps = group_plan(chosen, installation.entries, installation.allowed)
            state["record"] = CommissioningRecord(subject.get(), steps, operator=operator)
        except (KeyError, ValueError) as exc:
            status.configure(text=str(exc) if str(exc).strip("'") else "Choose a reviewed fixture")
            return
        state["steps"], state["current"] = steps, steps[0].id
        paint()
        show()

    def solo_values(step):
        """The step's values plus every other reviewed fixture at its safe frame."""
        from fixture_commissioning import safe_levels
        values = {}
        for name in names:
            fixture = app.patch.fixtures.get(name)
            if fixture is not None and name not in step.values:
                values[name] = safe_levels(fixture, installation.entries[name], installation.allowed[name])
        values.update(step.values)
        return values

    def apply_step():
        step = current_step()
        if step is None or state["record"] is None:
            status.configure(text="Start a plan and choose a step.")
            return
        if step.held:
            status.configure(text="Nothing to apply: these channels are held at their safe values.")
            return
        values = solo_values(step)
        before = app.programmer_state()
        apply_attributes(app.patch, values, list(values))
        app.history.record(before, app.programmer_state())
        app.refresh_table()
        session = getattr(app, "installation_session", None)
        live = getattr(app, "live_output", None)
        live_on = live is not None and live.running
        if live_on and app.patch.blackout:
            status.configure(text="Loaded. Blackout is on: release it (BLACKOUT button) to see this on the fixture.")
        elif session is None and not live_on and app.patch.blackout:
            app.set_black(False)            # output off: rehearse in the Visualizer only
            status.configure(text=f"Loaded {step.id} · {output_mode(app)}")
        elif session is not None and getattr(session, "_blackout_latched", True):
            status.configure(text="Loaded. Output is armed in blackout: press Enable levels in Installation "
                                  "Output to send these values to the fixture.")
        else:
            status.configure(text=f"Loaded {step.id} · {output_mode(app)}")
        paint_mode()

    def blackout_now():
        app.set_black(True)
        status.configure(text="Blackout pressed. Record what the fixture did.")
        paint_mode()

    def record(result):
        step = current_step()
        if state["record"] is None or step is None:
            return
        try:
            state["record"].record(step.id, result, output_mode(app), note.get())
        except ValueError as exc:
            status.configure(text=str(exc))
            return
        note.set("")
        following = state["steps"][state["steps"].index(step) + 1:]
        state["current"] = following[0].id if following else step.id
        paint()
        show()

    def export():
        record_ = state["record"]
        if record_ is None:
            return
        path = filedialog.asksaveasfilename(parent=window, defaultextension=".md",
                                            initialfile=f"Commissioning {record_.subject}.md",
                                            filetypes=(("Markdown", "*.md"), ("JSON", "*.json")))
        if not path:
            return
        text = record_.to_json() if path.endswith(".json") else record_.to_markdown()
        Path(path).write_text(text, encoding="utf-8")
        status.configure(text=f"Saved {Path(path).name}")

    ttk.Button(chooser, text="Start plan", command=start).pack(side="left")
    for label, command in (("Apply step", apply_step), ("Blackout now (Esc)", blackout_now)):
        ttk.Button(actions, text=label, command=command).pack(fill="x", pady=1)
    results = ttk.Frame(right)
    results.pack(fill="x", pady=(8, 0))
    for label in (PASS, FAIL, SKIP):
        ttk.Button(results, text=label, command=lambda value=label: record(value)).pack(side="left", padx=(0, 4))
    ttk.Button(right, text="Save record…", command=export).pack(anchor="w", pady=(10, 0))

    def tick():
        if window.winfo_exists():
            paint_mode()
            window.after(500, tick)

    window.state_ = state
    window.start, window.apply_step, window.record, window.blackout_now = start, apply_step, record, blackout_now
    window.kind, window.subject, window.tree = kind, subject, tree
    window.held_channels = held_channels
    tick()
    return window
