"""Show Control workspace (Figma frame 53:1262).

One operator page for running the show: current and next cue, master output,
the cue stack and GO / Previous / Hold / Stop. It drives the same console
methods as the transport bar, so permissions, fades and blackout behave
identically. It never arms output; arming stays in Installation Output.
"""
import time
import tkinter as tk
from tkinter import ttk

from enterprise_theme import workspace_header
from timeline_math import format_clock

STATE_COLORS = {"On stage": "#5de1a0", "Next": "#e9ba73", "Complete": "#8ba5bc", "Queued": "#8ba5bc"}


def cue_label(app, key):
    return app.cue_names.get(key, f"Bank {key[0]} · Cue {key[1] + 1}")


def cue_rows(app):
    """(number, key, name, timing, state, trigger) for every cue in playback order."""
    order = app.cue_order()
    status = app.timeline_status() if app.cue_stack else None
    upcoming = app.next_cue_key()
    rows = []
    passed = True
    for index, key in enumerate(order):
        if status is not None:
            on_stage = index == status["index"] - 1 and app.active_cue == key
            state = ("On stage" if on_stage else "Next" if index == status["index"]
                     else "Complete" if index < status["index"] else "Queued")
            timing = f"{format_clock(status['starts'][index])}"
            trigger = f"Timeline · wait {app.cue_stack[index][2]:g} s"
        else:
            on_stage = key == app.active_cue
            if on_stage:
                passed = False
            state = ("On stage" if on_stage else "Next" if key == upcoming
                     else "Complete" if passed and app.active_cue in order else "Queued")
            timing = "—"
            trigger = "Manual GO"
        rows.append((index + 1, key, cue_label(app, key), timing, state, trigger))
    return rows


class ShowControl:
    def __init__(self, page, app):
        self.app = app
        self.stack_signature = None
        actions = workspace_header(page, "Playback / live operations", "Show Control",
                                   "Run the cue stack and monitor output from one workspace.")
        ttk.Button(actions, text="Open Timeline", style="Compact.TButton",
                   command=lambda: app.select_workspace("Timeline")).pack(side="right")

        self.banner = tk.Frame(page, background="#3a1820", highlightthickness=1, highlightbackground="#a8283f")
        self.banner_title = tk.Label(self.banner, background="#3a1820", foreground="#ff8a9a",
                                     font=("Segoe UI", 12, "bold"), anchor="w",
                                     text="● Output interrupted · GO paused")
        self.banner_title.pack(fill="x", padx=12, pady=(8, 0))
        self.banner_detail = tk.Label(self.banner, background="#3a1820", foreground="#e6c9cf", anchor="w",
                                      justify="left", font=("Segoe UI", 9))
        self.banner_detail.pack(fill="x", padx=12)
        tk.Label(self.banner, background="#3a1820", foreground="#f0c36a", anchor="w", justify="left",
                 font=("Segoe UI", 9, "bold"),
                 text="Physical output unknown: confirm the actual stage state with the crew. Do not assume "
                      "disconnected fixtures are off. Re-arm in Installation Output is required.").pack(
            fill="x", padx=12, pady=(2, 0))
        banner_actions = tk.Frame(self.banner, background="#3a1820")
        banner_actions.pack(fill="x", padx=12, pady=8)
        ttk.Button(banner_actions, text="Open Installation Output", style="Active.Compact.TButton",
                   command=self.open_output).pack(side="left")
        ttk.Button(banner_actions, text="Acknowledge and stay disarmed", style="Compact.TButton",
                   command=self.acknowledge).pack(side="left", padx=6)

        cards = ttk.Frame(page)
        cards.pack(fill="x", padx=8)
        self.cards_frame = cards
        for column in range(3):
            cards.columnconfigure(column, weight=1, uniform="show cards")
        self.current = self.cue_card(cards, 0, "Current cue", "ON STAGE")
        self.upcoming = self.cue_card(cards, 1, "Next cue", "STANDBY")

        master = ttk.LabelFrame(cards, text="Master output", padding=10)
        master.grid(row=0, column=2, sticky="nsew", padx=(4, 0))
        line = ttk.Frame(master)
        line.pack(fill="x")
        ttk.Label(line, text="Grand master", style="Section.TLabel").pack(side="left")
        self.master_value = ttk.Label(line, style="Metric.TLabel")
        self.master_value.pack(side="right")
        self.master_bar = ttk.Progressbar(master, maximum=100)
        self.master_bar.pack(fill="x", pady=6)
        self.output_line = ttk.Label(master, style="Muted.TLabel")
        self.output_line.pack(anchor="w")
        buttons = ttk.Frame(master)
        buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(buttons, text="BLACKOUT", style="Blackout.TButton",
                   command=lambda: app.set_black(True)).pack(side="left")
        self.restore = ttk.Button(buttons, text="Restore preview", style="Compact.TButton",
                                  command=lambda: app.set_black(False))
        self.restore.pack(side="left", padx=6)

        lower = ttk.Frame(page)
        lower.pack(fill="both", expand=True, padx=8, pady=8)
        stack = ttk.LabelFrame(lower, text="Cue stack", padding=6)
        stack.pack(side="left", fill="both", expand=True)
        self.stack_caption = ttk.Label(stack, style="Muted.TLabel")
        self.stack_caption.pack(anchor="e")
        self.table = ttk.Treeview(stack, columns=("name", "timing", "state", "trigger"), show="tree headings",
                                  height=9, selectmode="browse")
        self.table.heading("#0", text="Cue")
        self.table.column("#0", width=52, stretch=False)
        for column, label, width in (("name", "Name", 220), ("timing", "Fires at", 80),
                                     ("state", "State", 100), ("trigger", "Trigger", 170)):
            self.table.heading(column, text=label)
            self.table.column(column, width=width, stretch=column == "name")
        for state, color in STATE_COLORS.items():
            self.table.tag_configure(state, foreground=color)
        self.table.tag_configure("On stage", background="#14323f")
        self.table.pack(fill="both", expand=True)
        self.table.bind("<Double-1>", self.go_selected)
        ttk.Label(stack, text="Double-click a cue to GO to it.", style="Muted.TLabel").pack(anchor="w")

        side = ttk.Frame(lower)
        side.pack(side="right", fill="y", padx=(8, 0))
        ttk.Frame(side, width=330, height=1).pack()
        controls = ttk.LabelFrame(side, text="Playback controls", padding=8)
        controls.pack(fill="x")
        self.go = ttk.Button(controls, text="▶  GO NEXT CUE", style="Big.Go.TButton", command=app.go_next_cue)
        self.go.pack(fill="x")
        row = ttk.Frame(controls)
        row.pack(fill="x", pady=6)
        for column, (text, command) in enumerate((("|◂ Previous", app.go_previous_cue),
                                                   ("❚❚ Hold", app.hold_cue), ("■ Stop", app.stop_playback))):
            ttk.Button(row, text=text, style="Compact.TButton", command=command).grid(row=0, column=column,
                                                                                     sticky="ew", padx=1)
            row.columnconfigure(column, weight=1, uniform="playback")
        self.standby = ttk.Label(controls)
        self.standby.pack(anchor="w")
        ttk.Label(controls, text="GO follows the timeline sequence when it has cues.",
                  style="Muted.TLabel").pack(anchor="w")

        monitor = ttk.LabelFrame(side, text="Output monitor", padding=8)
        monitor.pack(fill="x", pady=(8, 0))
        self.monitor = {}
        for label in ("Output", "Universes", "Fixtures", "Preview"):
            line = ttk.Frame(monitor, padding=(2, 3))
            line.pack(fill="x")
            ttk.Label(line, text=label, style="Muted.TLabel").pack(side="left")
            self.monitor[label] = ttk.Label(line)
            self.monitor[label].pack(side="right")

        preflight = ttk.LabelFrame(side, text="Live preflight", padding=8)
        preflight.pack(fill="x", pady=(8, 0))
        self.preflight_state = ttk.Label(preflight, style="Section.TLabel")
        self.preflight_state.pack(anchor="w")
        self.preflight_rows = ttk.Frame(preflight)
        self.preflight_rows.pack(fill="x", pady=4)
        ttk.Button(preflight, text="Open output arming…", style="Compact.TButton",
                   command=self.open_output).pack(anchor="w")
        ttk.Label(preflight, text="Arming has its own confirmation.\nGO stays a separate action.",
                  style="Muted.TLabel", justify="left").pack(anchor="w", pady=(4, 0))
        self.preflight_signature = None
        self.table.bind("<Map>", lambda _e: self.table.after_idle(self.refresh_now), add="+")
        self.tick()

    def refresh_now(self):
        try:
            self.refresh()
            self.safety_at = time.monotonic()
            self.refresh_safety()
        except tk.TclError:
            pass

    def open_output(self):
        from installation_workspace import open_installation
        open_installation(self.app)

    def acknowledge(self):
        if self.app.acknowledge_output_fault():
            self.refresh_safety()

    def refresh_safety(self):
        from installation_store import load_remembered
        from output_preflight import FAIL, PASS, preflight_checks, ready_to_arm
        app = self.app
        fault = getattr(app, "installation_fault", None)
        if fault and not self.banner.winfo_manager():
            self.banner.pack(fill="x", padx=8, pady=(0, 8), before=self.cards_frame)
        elif not fault and self.banner.winfo_manager():
            self.banner.pack_forget()
        if fault:
            self.banner_detail.configure(text=f"{fault}\nShow Control has paused cue advances. "
                                              "Fixture state cannot be confirmed.")
        try:
            routes = (load_remembered() or {}).get("routes", {})
        except Exception:
            routes = {}
        cue = cue_label(app, app.active_cue) if app.active_cue else None
        checks = preflight_checks(list(app.patch.fixtures.values()), routes, cue=cue, fault=fault,
                                  armed=bool(getattr(app, "installation_active", False)),
                                  allowed=app.command_allowed("play", notify=False, audit=False))
        if checks == self.preflight_signature:
            return
        self.preflight_signature = checks
        ready = ready_to_arm(checks)
        self.preflight_state.configure(text="READY TO ARM" if ready else "NOT READY",
                                       foreground="#5de1a0" if ready else "#ff8a9a")
        for child in self.preflight_rows.winfo_children():
            child.destroy()
        colors = {PASS: "#5de1a0", FAIL: "#ff8a9a"}
        for title, detail, state in checks:
            row = ttk.Frame(self.preflight_rows, padding=(0, 2))
            row.pack(fill="x")
            ttk.Label(row, text=title).pack(side="left")
            ttk.Label(row, text=state, foreground=colors.get(state, "#f0c36a")).pack(side="right")
            ttk.Label(self.preflight_rows, text=detail, style="Muted.TLabel", wraplength=300).pack(anchor="w")

    def cue_card(self, parent, column, title, badge):
        card = ttk.LabelFrame(parent, text=f"{title} · {badge}", padding=10)
        card.grid(row=0, column=column, sticky="nsew", padx=(0, 4))
        number = ttk.Label(card, style="Crumb.TLabel")
        number.pack(anchor="w")
        name = ttk.Label(card, style="CardTitle.TLabel")
        name.pack(anchor="w")
        detail = ttk.Label(card, style="Muted.TLabel")
        detail.pack(anchor="w")
        return number, name, detail

    def tick(self):
        try:
            visible = self.table.winfo_viewable()
            if visible:
                self.refresh()
                fault = bool(getattr(self.app, "installation_fault", None))
                if time.monotonic() - getattr(self, "safety_at", 0) > 1.5 or fault != bool(self.banner.winfo_manager()):
                    self.safety_at = time.monotonic()
                    self.refresh_safety()
            busy = visible and (self.app.transition is not None or self.app.timeline_status()["running"])
        except tk.TclError:
            return
        self.table.after(250 if busy else 400, self.tick)

    def refresh(self):
        app = self.app
        rows = cue_rows(app)
        by_key = {row[1]: row for row in rows}
        try:
            fade = f"{float(app.fade_seconds.get()):g} s fade"
        except (tk.TclError, ValueError):
            fade = ""
        for widgets, key, empty in ((self.current, app.active_cue, "No cue on stage"),
                                    (self.upcoming, app.next_cue_key(), "End of the stack")):
            row = by_key.get(key)
            texts = ((f"CUE {row[0]:02}", row[2], f"Bank {key[0]} · Executor {key[1] + 1} · {fade}")
                     if row else ("", empty, "Press GO to start" if key is None and not rows else ""))
            for widget, text in zip(widgets, texts):
                if widget.cget("text") != text:
                    widget.configure(text=text)
        master = app.master.get()
        self.master_value.configure(text=f"{master}%")
        self.master_bar.configure(value=master)
        caption = app.output_caption()
        output = f"{caption} · {'Blackout' if app.patch.blackout else 'Preview live'}"
        if self.output_line.cget("text") != output:
            self.output_line.configure(text=output)
        self.restore.state(["!disabled"] if app.patch.blackout else ["disabled"])
        upcoming = by_key.get(app.next_cue_key())
        standby = f"Standby · Cue {upcoming[0]:02} {upcoming[2]}" if upcoming else "Standby · nothing queued"
        if self.standby.cget("text") != standby:
            self.standby.configure(text=standby)
        paused = self.app.cue_advance_paused() if hasattr(self.app, "cue_advance_paused") else False
        self.go.state(["!disabled"] if rows and not paused else ["disabled"])
        self.go.configure(text="❚❚  GO PAUSED" if paused else "▶  GO NEXT CUE")
        signature = tuple(rows)
        if signature != self.stack_signature:
            self.stack_signature = signature
            selected = self.table.selection()
            self.table.delete(*self.table.get_children())
            for number, key, name, timing, state, trigger in rows:
                iid = f"{number}"
                self.table.insert("", "end", iid=iid, text=f"{number:02}", values=(name, timing, state, trigger),
                                  tags=(state,))
            if selected and self.table.exists(selected[0]):
                self.table.selection_set(selected)
            mode = "Timeline sequence" if app.cue_stack else "Stored cues"
            self.stack_caption.configure(text=f"{mode} · {len(rows)} cue{'s' if len(rows) != 1 else ''}")
        counts = {}
        for fixture in app.patch.fixtures.values():
            counts[fixture.universe] = counts.get(fixture.universe, 0) + 1
        values = {"Output": caption, "Universes": f"{len(counts)} patched",
                  "Fixtures": str(len(app.patch.fixtures)),
                  "Preview": (app.stage_rate.get() if hasattr(app, "stage_rate") else "") or "Stage not drawing"}
        for label, widget in self.monitor.items():
            if widget.cget("text") != values[label]:
                widget.configure(text=values[label])

    def go_selected(self, _event=None):
        selection = self.table.selection()
        if not selection:
            return
        index = int(selection[0]) - 1
        if self.app.cue_stack:
            self.app.timeline_jump(index)
        else:
            self.app.go_cue(self.app.cue_order()[index])


def build_show_control(page, app):
    app.show_control = ShowControl(page, app)
    return app.show_control
