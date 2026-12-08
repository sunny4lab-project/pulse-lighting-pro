"""Interactive supervised hardware acceptance window (see acceptance_session).

Works with any interface or network node identified in Hardware Manager. It never
arms or sends output: arming stays in Installation Output, which refuses to arm
while this session is open and the supervisor has not authorised the armed steps.
"""
import json
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from acceptance_session import FAIL, NA, PASS, STEP_BY_ID, STEPS, AcceptanceSession, evidence_for, interface_choices

COLORS = {PASS: "#5de1a0", FAIL: "#ff8a9a", NA: "#f0c36a"}


def operator_name(app):
    session = getattr(getattr(app, "operators", None), "session", None)
    if session:
        return f"{session[0]} ({session[1]})"
    return "No operator signed in"


def open_acceptance(app, manager):
    existing = getattr(app, "acceptance_window", None)
    if existing is not None and existing.winfo_exists():
        existing.lift()
        return existing
    if not app.command_allowed("hardware"):
        return None
    session = getattr(app, "acceptance_session", None)
    if session is None or session.closed is not None:
        choices = interface_choices(manager.report())
        if not choices:
            messagebox.showinfo("Supervised acceptance", "Identify an interface or add a network node in Hardware "
                                                         "Manager first.", parent=app.r)
            return None
        engineer = simpledialog.askstring("Supervised acceptance", "Supervising engineer:", parent=app.r)
        if not engineer:
            return None
        labels = [label for _key, label, _summary in choices]
        picked = simpledialog.askinteger(
            "Supervised acceptance", "Interface to accept:\n\n" + "\n".join(f"{n + 1}. {label}" for n, label in
                                                                           enumerate(labels)),
            parent=app.r, minvalue=1, maxvalue=len(choices), initialvalue=1)
        if not picked:
            return None
        fixture = simpledialog.askstring("Supervised acceptance", "Documented fixture (manufacturer, model, mode, "
                                                                  "address):", parent=app.r) or ""
        key, _label, summary = choices[picked - 1]
        try:
            session = AcceptanceSession(engineer=engineer, interface_key=key, interface_summary=summary,
                                        fixture=fixture)
        except ValueError as exc:
            messagebox.showerror("Supervised acceptance", str(exc), parent=app.r)
            return None
        app.acceptance_session = session

    window = tk.Toplevel(app.r)
    app.acceptance_window = window
    window.title("Supervised hardware acceptance")
    window.geometry("1080x720")
    window.minsize(820, 560)
    window.configure(background="#0d1823")
    header = ttk.Frame(window, padding=10)
    header.pack(fill="x")
    ttk.Label(header, text="SETUP / HARDWARE ACCEPTANCE", style="HwCrumb.TLabel").pack(anchor="w")
    ttk.Label(header, text="Supervised acceptance session", style="HwTitle.TLabel").pack(anchor="w")
    summary_label = ttk.Label(header, style="Muted.TLabel", wraplength=1000, justify="left")
    summary_label.pack(anchor="w")
    banner = ttk.Label(header, wraplength=1000, justify="left", font=("Segoe UI", 10, "bold"))
    banner.pack(anchor="w", pady=(6, 0))

    body = ttk.Frame(window, padding=(10, 0))
    body.pack(fill="both", expand=True)
    steps_box = ttk.LabelFrame(body, text="Steps", padding=6)
    steps_box.pack(side="left", fill="both", expand=True)
    table = ttk.Treeview(steps_box, columns=("title", "result"), show="tree headings", selectmode="browse")
    table.heading("#0", text="Step")
    table.column("#0", width=60)
    table.heading("title", text="Check")
    table.column("title", width=360)
    table.heading("result", text="Result")
    table.column("result", width=90)
    for result, color in COLORS.items():
        table.tag_configure(result, foreground=color)
    table.tag_configure("locked", foreground="#56697c")
    table.pack(fill="both", expand=True)

    detail = ttk.LabelFrame(body, text="Selected step", padding=8)
    detail.pack(side="right", fill="both", padx=(8, 0))
    ttk.Frame(detail, width=440, height=1).pack()
    step_title = ttk.Label(detail, style="HwDevice.TLabel", wraplength=430, justify="left")
    step_title.pack(anchor="w")
    expected = ttk.Label(detail, style="Muted.TLabel", wraplength=430, justify="left")
    expected.pack(anchor="w", pady=(2, 6))
    ttk.Label(detail, text="Evidence captured from Hardware Manager", style="Section.TLabel").pack(anchor="w")
    evidence_text = tk.Text(detail, height=9, width=56, background="#0a1520", foreground="#c9d6e2",
                            relief="flat", font=("Consolas", 9), wrap="word")
    evidence_text.pack(fill="x", pady=(2, 6))
    ttk.Label(detail, text="What you observed on the hardware", style="Section.TLabel").pack(anchor="w")
    observed = tk.Text(detail, height=5, width=56, background="#0a1520", foreground="#e6edf8", relief="flat",
                       insertbackground="#e6edf8", wrap="word")
    observed.pack(fill="x", pady=(2, 6))
    buttons = ttk.Frame(detail)
    buttons.pack(fill="x")
    record_buttons = {}

    footer = ttk.Frame(window, padding=10)
    footer.pack(fill="x")
    progress = ttk.Label(footer, style="Muted.TLabel")
    progress.pack(side="left")

    current = [STEPS[0].id]

    def report():
        data = manager.report()
        output = getattr(app, "installation_session", None)
        if getattr(app, "installation_active", False) and output is not None:
            data["output_diagnostics"] = {str(u): w.diagnostics() for u, w in getattr(output, "usb", {}).items()}
        return data

    def refresh():
        s = app.acceptance_session
        facts = " · ".join(f"{name.replace('_', ' ')} {value}" for name, value in s.interface_summary.items()
                           if value not in (None, "", []))
        summary_label.configure(text=f"Engineer {s.engineer}  |  Interface: {facts}  |  "
                                     f"Fixture: {s.fixture or '—'}  |  Started {s.started}")
        if s.closed:
            banner.configure(text=f"Session closed at {s.closed}. Outcome: {s.outcome()}.", foreground="#8ba5bc")
        elif s.armed_steps_authorized:
            banner.configure(text=f"Armed steps authorised by {s.authorization['supervisor']} at "
                                  f"{s.authorization['time']}. Arm only from Installation Output, from blackout.",
                             foreground="#5ee0e6")
        else:
            banner.configure(text="Output is held DISARMED: Installation Output will not arm until sections A and B "
                                  "are recorded and the supervisor authorises the armed steps.", foreground="#f0c36a")
        table.delete(*table.get_children())
        for step in STEPS:
            record = s.records.get(step.id)
            locked = step.section == "C" and not s.armed_steps_authorized
            table.insert("", "end", iid=step.id, text=step.id,
                         values=(step.title, record.result if record else ("Locked" if locked else "—")),
                         tags=((record.result,) if record else ("locked",) if locked else ()))
        table.selection_set(current[0])
        done, total = s.progress()
        progress.configure(text=f"{done} of {total} steps recorded · {s.outcome()}")
        show(current[0])

    def show(step_id):
        s = app.acceptance_session
        step = STEP_BY_ID[step_id]
        step_title.configure(text=f"{step.id} · {step.title}")
        expected.configure(text="Expected: " + step.expected)
        evidence = evidence_for(step_id, s.interface_key, report())
        evidence_text.configure(state="normal")
        evidence_text.delete("1.0", "end")
        evidence_text.insert("1.0", json.dumps(evidence, indent=2, default=str) if evidence
                             else "No automatic evidence for this step: record what you see.")
        evidence_text.configure(state="disabled")
        record = s.records.get(step_id)
        observed.delete("1.0", "end")
        if record:
            observed.insert("1.0", record.observed)
        locked = (step.section == "C" and not s.armed_steps_authorized) or s.closed is not None
        for button in record_buttons.values():
            button.state(["disabled"] if locked else ["!disabled"])

    def select(_event=None):
        chosen = table.selection()
        if chosen and chosen[0] != current[0]:
            current[0] = chosen[0]
            show(current[0])

    def record(result):
        s = app.acceptance_session
        if not app.command_allowed("hardware"):
            return
        try:
            s.record(current[0], result, observed.get("1.0", "end"), operator_name(app),
                     evidence_for(current[0], s.interface_key, report()))
        except (ValueError, PermissionError) as exc:
            messagebox.showerror("Record step", str(exc), parent=window)
            return
        index = [step.id for step in STEPS].index(current[0])
        if index + 1 < len(STEPS):
            current[0] = STEPS[index + 1].id
        refresh()

    for result in (PASS, FAIL, NA):
        record_buttons[result] = ttk.Button(buttons, text=f"Record {result}", style="Compact.TButton",
                                            command=lambda r=result: record(r))
        record_buttons[result].pack(side="left", padx=(0, 4))

    def authorize():
        s = app.acceptance_session
        if not app.command_allowed("hardware"):
            return
        supervisor = simpledialog.askstring("Authorise armed steps", "Supervisor authorising armed output tests:",
                                            parent=window)
        if not supervisor:
            return
        if not messagebox.askyesno("Authorise armed steps",
                                   f"{supervisor}: confirm the rig is isolated and clear, the fixture is the "
                                   "documented one, and armed output tests may start from blackout.", parent=window):
            return
        try:
            s.authorize_armed_steps(supervisor, operator_name(app))
        except ValueError as exc:
            messagebox.showerror("Authorise armed steps", str(exc), parent=window)
            return
        refresh()

    def export():
        s = app.acceptance_session
        path = filedialog.asksaveasfilename(parent=window, title="Export acceptance record", defaultextension=".json",
                                            initialfile=f"pulse-acceptance-{s.started[:10]}.json",
                                            filetypes=(("JSON", "*.json"),))
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as target:
                json.dump({**s.to_dict(), "hardware_report": report()}, target, indent=2, default=str)
            with open(path.rsplit(".", 1)[0] + ".md", "w", encoding="utf-8") as target:
                target.write(s.to_markdown())
        except OSError as exc:
            messagebox.showerror("Export acceptance record", str(exc), parent=window)

    def close_session():
        s = app.acceptance_session
        if s.closed is None and messagebox.askyesno("Close session", "Close this acceptance session? Export the "
                                                    "record first if you need it.", parent=window):
            s.close()
            refresh()

    for label, command in (("Close session", close_session), ("Export record…", export),
                           ("Authorise armed steps…", authorize)):
        ttk.Button(footer, text=label, style="Compact.TButton", command=command).pack(side="right", padx=(4, 0))
    table.bind("<<TreeviewSelect>>", select)
    window.protocol("WM_DELETE_WINDOW", window.destroy)
    refresh()
    return window
