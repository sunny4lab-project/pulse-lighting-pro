"""Show Control workspace (Figma frame 53:1262; Phase 4 review frame 86:2243).

One operator page for running the show: current and next cue, master output,
the cue stack and GO / Previous / Hold / Stop. It drives the same console
methods as the transport bar, so permissions, fades and blackout behave
identically. It never arms output; arming stays in Installation Output.
"""
import time
import tkinter as tk
import ui_kit
from widget_updates import set_options
from tkinter import ttk

import cue_playback
from enterprise_theme import workspace_header
from fixture_console import card
from timeline_math import format_clock

STATE_COLORS = {"On stage": "#5de1a0", "Stack position": "#9fd8c6", "Next": "#e9ba73", "Complete": "#8ba5bc",
                "Queued": "#8ba5bc"}


def cue_label(app, key):
    return app.cue_names.get(key, f"Bank {key[0]} · Cue {key[1] + 1}")


def timing_text(app, key):
    """'2 s / 0.5 s' fade in / out (global fades in brackets), delay and follow for a cue."""
    timing = app.cue_timing.get(key, {})
    try:
        fade_in, fade_out, delay, follow = cue_playback.timing_for(app, key)
    except (tk.TclError, ValueError):
        return "—", "—", "—"
    own = timing.get("fade_in") is not None or timing.get("fade_out") is not None
    fades = f"{fade_in:g} / {fade_out:g} s" if own else f"({fade_in:g} / {fade_out:g} s)"
    return fades, (f"{delay:g} s" if delay else "—"), (f"{follow:g} s" if follow is not None else "Manual")


def cue_rows(app):
    """(number, key, name, timing, state, trigger) for every cue in playback order."""
    stack = app.resolved_stack() if hasattr(app, "resolved_stack") else ("timeline" if app.cue_stack else 0)
    order = app.cue_order()
    status = app.timeline_status() if stack == "timeline" else None
    upcoming = app.next_cue_key()
    position = app.stack_position(stack) if hasattr(app, "stack_position") else app.active_cue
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
            on_stage = key == position
            if on_stage:
                passed = False
            state = ("On stage" if on_stage and key == app.active_cue else "Stack position" if on_stage
                     else "Next" if key == upcoming else "Complete" if passed and position in order else "Queued")
            timing = "—"
            trigger = "Manual GO"
        rows.append((index + 1, key, cue_label(app, key), timing, state, trigger))
    return rows


UNIVERSES_SHOWN = 12


class ShowControl:
    def __init__(self, page, app):
        self.app = app
        self.stack_signature = None
        actions = workspace_header(page, "Playback / live operations", "Show Control",
                                   "Run the cue stack and monitor output from one workspace.")
        self.actions = actions                       # "Simple view" of the Nocturne look stands here (nocturne_cues)
        ttk.Button(actions, text="Open Timeline", style="Compact.TButton",
                   command=lambda: app.select_workspace("Timeline")).pack(side="right")
        ttk.Button(actions, text="Open output arming", style="Compact.TButton",
                   command=self.open_output).pack(side="right", padx=(0, 8))

        self.banner = ui_kit.outlined(page, background="#3a1820", highlightthickness=1, highlightbackground="#a8283f")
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

        # Figma 86:2243: current cue, next cue and master output across the top.
        cards = ttk.Frame(page)
        cards.pack(fill="x", padx=8)
        self.cards_frame = cards
        for column in range(3):
            cards.columnconfigure(column, weight=1, uniform="show cards")
        self.current = self.cue_card(cards, 0, "Current cue", "ON STAGE")
        self.upcoming = self.cue_card(cards, 1, "Next cue", "STANDBY")

        master_card = card(cards, "Master output")
        master_card.tag.configure(text="GRAND MASTER")
        master_card.grid(row=0, column=2, sticky="nsew", padx=(4, 0))
        self.master_tag = master_card.tag
        import responsive
        responsive.columns_by_room(cards, sorted(cards.grid_slaves(), key=lambda c: int(c.grid_info()["column"])),
                                   [(860, 3), (0, 1)], gap=8)
        master = master_card.body
        line = ttk.Frame(master)
        line.pack(fill="x")
        self.master_value = ttk.Label(line, style="Metric.TLabel")
        self.master_value.pack(side="left")
        # Blackout is also in the top bar; here it sits beside the master, with Restore under it.
        ttk.Button(line, text="BLACKOUT", style="Blackout.TButton",
                   command=lambda: app.set_black(True)).pack(side="right")
        self.master_bar = ttk.Progressbar(master, maximum=100)
        self.master_bar.pack(fill="x", pady=4)
        status = ttk.Frame(master)
        status.pack(fill="x")
        self.output_line = ttk.Label(status, style="Muted.TLabel")
        self.output_line.pack(side="left")
        self.restore = ttk.Button(status, text="Restore preview", style="Compact.TButton",
                                  command=lambda: app.set_black(False))
        self.restore.pack(side="right")

        lower = ttk.Frame(page)
        lower.pack(fill="both", expand=True, padx=8, pady=8)
        lower.columnconfigure(0, weight=78)
        lower.columnconfigure(1, weight=38, minsize=290)
        lower.rowconfigure(0, weight=1)
        stack_card = card(lower, "Cue stack")
        stack_card.grid(row=0, column=0, sticky="nsew")
        stack = stack_card.body
        self.stack_caption = stack_card.tag
        bar = ttk.Frame(stack)
        bar.pack(fill="x", pady=(0, 6))
        self.stack_var = tk.StringVar(value="All cues")
        self.stack_box = ttk.Combobox(bar, textvariable=self.stack_var, state="readonly", width=18)
        self.stack_box.pack(side="left")
        self.stack_box.bind("<<ComboboxSelected>>", lambda _e: self.choose_stack())
        self.follow_active = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="Follow active", variable=self.follow_active).pack(side="left", padx=8)
        self.count_label = ttk.Label(bar, style="Muted.TLabel")
        self.count_label.pack(side="right")
        # Selected cue: timing and re-recording (one row, so the page keeps its height).
        inspector = ttk.Frame(stack)
        inspector.pack(fill="x", pady=(0, 6))
        self.inspect_title = ttk.Label(inspector, text="Select a cue", style="Section.TLabel", width=16)
        self.inspect_title.grid(row=0, column=0, sticky="w")
        self.timing_vars = {}
        for column, (label, key) in enumerate((("Fade in", "fade_in"), ("Fade out", "fade_out"),
                                               ("Delay", "delay"), ("Follow", "follow")), start=1):
            box = ttk.Frame(inspector)
            box.grid(row=0, column=column, padx=(6, 0), sticky="w")
            ttk.Label(box, text=label, style="Muted.TLabel").pack(anchor="w")
            var = self.timing_vars[key] = tk.StringVar()
            entry = ttk.Entry(box, textvariable=var, width=6)
            entry.pack(anchor="w")
            entry.bind("<Return>", lambda _e: self.apply_timing())
        inspector.columnconfigure(0, weight=1)
        # Cue · Name · In · Out · Delay · Follow · FX, as in the review frame. The cue's state is in
        # its row colour and after its name ("· current", "· next"); a Timeline wait is in Follow.
        self.table = ttk.Treeview(stack, columns=("name", "fade_in", "fade_out", "delay", "follow", "effects"),
                                  show="tree headings", height=5, selectmode="browse")
        self.table.heading("#0", text="Cue", anchor="w")
        self.table.column("#0", width=56, minwidth=56, stretch=False)
        for column, label, width, stretch in (("name", "Name", 150, True), ("fade_in", "In", 56, False),
                                              ("fade_out", "Out", 56, False), ("delay", "Delay", 70, False),
                                              ("follow", "Follow", 84, False), ("effects", "FX", 44, False)):
            self.table.heading(column, text=label, anchor="w")
            self.table.column(column, width=width, minwidth=width if not stretch else 100, stretch=stretch)
        for state, color in STATE_COLORS.items():
            self.table.tag_configure(state, foreground=color)
        self.table.tag_configure("On stage", background="#14323f")
        self.table.pack(fill="x")
        self.table.bind("<Double-1>", self.go_selected)
        self.table.bind("<<TreeviewSelect>>", lambda _e: self.load_inspector(), add="+")
        edits = ttk.Frame(stack)
        edits.pack(fill="x", pady=(8, 0))
        ttk.Button(edits, text="Apply timing", style="Compact.TButton", command=self.apply_timing).pack(side="left")
        ttk.Button(edits, text="Update cue", style="Compact.TButton",
                   command=self.update_selected).pack(side="left", padx=6)
        self.inspect_note = ttk.Label(edits, style="Muted.TLabel", width=1, justify="left",
                                      text="Blank = console default · double-click a cue to GO to it")
        self.inspect_note.pack(side="left", padx=(6, 0), fill="x", expand=True)
        from enterprise_theme import wrap_in
        wrap_in(self.inspect_note, self.inspect_note, margin=4)
        transport = ttk.Frame(stack)
        transport.pack(fill="x", pady=(8, 0))
        self.playback_tag = stack_card.tag                 # MANUAL GO / FOLLOW shares the stack tag line
        self.previous = ttk.Button(transport, text="Previous", style="Compact.TButton", width=0, command=app.go_previous_cue)
        self.go = ttk.Button(transport, text="GO  NEXT CUE", style="Big.Go.TButton", width=0, command=app.go_next_cue)
        self.hold = ttk.Button(transport, text="HOLD", style="Compact.TButton", width=0, command=app.hold_cue)
        self.stop = ttk.Button(transport, text="STOP", style="Compact.TButton", width=0, command=app.stop_playback)
        for column, (button, share) in enumerate(((self.previous, 12), (self.go, 26), (self.hold, 11), (self.stop, 11))):
            button.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 8, 0))
            transport.columnconfigure(column, weight=share, uniform="show transport")
        self.mode_line = ttk.Label(stack, style="Muted.TLabel")
        self.mode_line.pack(anchor="w", pady=(6, 0))
        self.standby = self.mode_line

        side = ttk.Frame(lower)
        side.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        def arrange(width):
            """Preflight beside the cue stack; under it on a narrow page, with the cue's times on their own line."""
            beside = width >= 860
            if beside == getattr(side, "_beside", None):
                return
            side._beside = beside
            side.grid(row=0 if beside else 1, column=1 if beside else 0, sticky="nsew",
                      padx=(8 if beside else 0, 0), pady=(0 if beside else 8, 0))
            lower.columnconfigure(1, weight=38 if beside else 0, minsize=290 if beside else 0)
            self.inspect_title.grid(row=0, column=0, columnspan=1 if beside else 5, sticky="w")
            for box in inspector.grid_slaves():
                if box is not self.inspect_title:
                    box.grid(row=0 if beside else 1)
        responsive.on_room(side, arrange)
        preflight_card = card(side, "Live preflight")
        preflight_card.pack(fill="x")
        preflight = preflight_card.body
        self.preflight_box = ui_kit.outlined(preflight, background="#0d1622", highlightthickness=1,
                                      highlightbackground="#2b3c52")
        self.preflight_box.pack(fill="x")
        self.preflight_state = ttk.Label(self.preflight_box, style="Section.TLabel")
        self.preflight_state.pack(anchor="w", padx=10, pady=8)
        self.preflight_rows = ttk.Frame(preflight)
        self.preflight_rows.pack(fill="x", pady=6)
        ttk.Button(preflight, text="Open output arming", style="Active.Compact.TButton",
                   command=self.open_output).pack(fill="x")
        ttk.Label(preflight, text="Arming has its own confirmation. GO stays a separate action.",
                  style="Muted.TLabel", wraplength=270, justify="left").pack(anchor="w", pady=(4, 0))
        override = ttk.Frame(preflight)
        override.pack(fill="x", pady=(12, 0))
        ttk.Label(override, text="Programmer override", style="Section.TLabel").pack(anchor="w")
        self.override_line = ttk.Label(override, style="Muted.TLabel")
        self.override_line.pack(anchor="w", pady=(2, 6))
        self.release_button = ttk.Button(override, text="Release programmer", style="Compact.TButton",
                                         command=self.release)
        self.release_button.pack(fill="x")
        ttk.Label(override, text="GO keeps hand-set values; Release returns them to the cue.",
                  style="Muted.TLabel", wraplength=270, justify="left").pack(anchor="w", pady=(4, 0))

        # Output monitor across the bottom: one line per patched universe, the real frame rate.
        monitor_card = card(page, "Output monitor")
        monitor_card.pack(fill="x", padx=8, pady=(0, 8))
        self.monitor_body = monitor_card.body
        summary = ttk.Frame(self.monitor_body)
        summary.pack(fill="x")
        self.monitor = {}
        for label in ("Output", "Universes", "Fixtures", "Effects", "Preview"):
            cell = ttk.Frame(summary)
            cell.pack(side="left", padx=(0, 18))
            ttk.Label(cell, text=label, style="Muted.TLabel").pack(side="left", padx=(0, 6))
            self.monitor[label] = ttk.Label(cell)
            self.monitor[label].pack(side="left")
        self.universe_rows = ttk.Frame(self.monitor_body)
        self.universe_rows.pack(fill="x", pady=(6, 0))
        self.universe_widgets = {}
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
        from patch_workspace import remembered_routes
        routes = remembered_routes(app)
        cue = cue_label(app, app.active_cue) if app.active_cue else None
        checks = preflight_checks(list(app.patch.fixtures.values()), routes, cue=cue, fault=fault,
                                  armed=bool(getattr(app, "installation_active", False)),
                                  allowed=app.command_allowed("play", notify=False, audit=False))
        if checks == self.preflight_signature:
            return
        self.preflight_signature = checks
        ready = ready_to_arm(checks)
        armed = bool(getattr(app, "installation_active", False)) or bool(
            getattr(getattr(app, "live_output", None), "running", False))
        state = ("Ready · output armed" if armed else "Ready to arm · output disarmed") if ready \
            else "Not ready · output disarmed"
        self.preflight_state.configure(text=state, foreground="#5de1a0" if ready else "#f0c36a")
        for child in self.preflight_rows.winfo_children():
            child.destroy()
        colors = {PASS: "#c9d6e3", FAIL: "#ff8a9a"}
        for title, detail, state in checks:
            # Passing checks are one line (as in the review frame); a problem says what is wrong.
            text = f"✓ {title}" if state == PASS else f"! {title} · {detail}"
            ttk.Label(self.preflight_rows, text=text, wraplength=270, justify="left",
                      foreground=colors.get(state, "#f0c36a")).pack(anchor="w", pady=1)

    def cue_card(self, parent, column, title, badge):
        shell = card(parent, title)
        shell.tag.configure(text=badge)
        shell.grid(row=0, column=column, sticky="nsew", padx=(0, 4))
        number = ttk.Label(shell.body, style="Crumb.TLabel")
        number.pack(anchor="w")
        name = ttk.Label(shell.body, style="CardTitle.TLabel")
        name.pack(anchor="w")
        detail = ttk.Label(shell.body, style="Muted.TLabel")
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

    def stack_choices(self):
        stacks = self.app.cue_stacks()
        timeline = [f"Timeline sequence · {len(self.app.cue_stack)} cues"] if self.app.cue_stack else []
        return ["All cues"] + timeline + [f"Stack {bank} · {count} cue{'s' if count != 1 else ''}"
                                          for bank, count in stacks.items()]

    def choose_stack(self):
        text = self.stack_var.get()
        self.app.playback_stack = (int(text.split()[1]) if text.startswith("Stack ")
                                   else "timeline" if text.startswith("Timeline") else 0)
        self.follow_active.set(False)          # the operator chose: stop following
        self.stack_signature = None
        self.refresh()

    def selected_key(self):
        selection = self.table.selection()
        if not selection:
            return None
        order = self.app.cue_order()
        index = int(selection[0]) - 1
        return order[index] if 0 <= index < len(order) else None

    def load_inspector(self):
        key = self.selected_key()
        app = self.app
        if key is None:
            set_options(self.inspect_title, text="Select a cue")
            for var in self.timing_vars.values():
                var.set("")
            return
        timing = app.cue_timing.get(key, {})
        set_options(self.inspect_title, text=cue_label(app, key)[:22])
        for name, var in self.timing_vars.items():
            value = timing.get(name)
            var.set("" if value is None or (name == "delay" and not value) else f"{value:g}")

    def apply_timing(self):
        key = self.selected_key()
        if key is None:
            set_options(self.inspect_note, text="Select a cue in the stack first.")
            return False
        values = {}
        try:
            for name, var in self.timing_vars.items():
                text = var.get().strip()
                values[name] = (0.0 if name == "delay" else None) if not text else float(text)
            self.app.set_cue_timing(key, **values)
        except ValueError as exc:
            set_options(self.inspect_note, text=str(exc) if "Cue" in str(exc) else "Times are seconds, e.g. 2.5")
            return False
        set_options(self.inspect_note, text=f"Timing saved for {cue_label(self.app, key)}.")
        self.stack_signature = None
        self.refresh()
        return True

    def update_selected(self):
        key = self.selected_key()
        if key is None or not self.app.update_cue(key):
            set_options(self.inspect_note, text="Select a stored cue to update it from the current look.")
            return False
        layers = len(self.app.cue_effects.get(key, ()))
        set_options(self.inspect_note, text=f"Updated {cue_label(self.app, key)} from the current look"
                                            f" ({layers} effect layer{'s' if layers != 1 else ''}).")
        self.stack_signature = None
        self.refresh()
        return True

    def release(self):
        count = self.app.release_overrides()
        set_options(self.override_line, text=f"Released {count} override{'s' if count != 1 else ''} to the cue"
                                             if count else "Nothing to release")

    def refresh(self):
        app = self.app
        if self.follow_active.get() and app.active_cue and getattr(app, "fired_by", None) not in (None, "timeline"):
            if getattr(app, "playback_stack", 0) not in (0, "timeline", app.fired_by):
                app.playback_stack = app.fired_by
        choices = self.stack_choices()
        set_options(self.stack_box, values=choices)
        stack = getattr(app, "playback_stack", 0)
        wanted = (next((c for c in choices if c.startswith("Timeline")), "All cues") if stack == "timeline"
                  else next((c for c in choices if c.startswith(f"Stack {stack} ")), "All cues") if stack
                  else "All cues")
        if self.stack_var.get() != wanted:
            self.stack_var.set(wanted)
        rows = cue_rows(app)
        by_key = {row[1]: row for row in rows}
        for widgets, key, empty in ((self.current, app.active_cue, "No cue on stage"),
                                    (self.upcoming, app.next_cue_key(), "End of the stack")):
            row = by_key.get(key)
            if row:
                fades, delay, follow = timing_text(app, key)
                layers = len(app.cue_effects.get(key, ()))
                detail = (f"Stack {key[0]} · fade {fades.strip('()')}"
                          + (f" · delay {delay}" if delay != "—" else "")
                          + (f" · follow {follow}" if follow != "Manual" else "")
                          + (f" · {layers} effect{'s' if layers != 1 else ''}" if layers else ""))
            texts = ((f"CUE {row[0]:02}", row[2], detail)
                     if row else ("", empty, "Press GO to start" if key is None and not rows else ""))
            for widget, text in zip(widgets, texts):
                if widget.cget("text") != text:
                    set_options(widget, text=text)
        master = app.master.get()
        set_options(self.master_value, text=f"{master}%")
        set_options(self.master_bar, value=master)
        caption = app.output_caption()
        output = f"{caption} · {'Blackout' if app.patch.blackout else 'Preview live'}"
        if self.output_line.cget("text") != output:
            set_options(self.output_line, text=output)
        self.restore.state(["!disabled"] if app.patch.blackout else ["disabled"])
        upcoming = by_key.get(app.next_cue_key())
        standby = (f"Standby · Cue {upcoming[0]:02} {upcoming[2]}" if upcoming else "Standby · nothing queued") \
            + " · Space or Return is GO in Live"
        if self.standby.cget("text") != standby:
            set_options(self.standby, text=standby)
        paused = self.app.cue_advance_paused() if hasattr(self.app, "cue_advance_paused") else False
        self.go.state(["!disabled"] if rows and not paused else ["disabled"])
        set_options(self.go, text="❚❚  GO PAUSED" if paused else "GO  NEXT CUE")
        extras = {key: (*timing_text(app, key), len(app.cue_effects.get(key, ())) if key in app.cue_effects else "—")
                  for _n, key, *_rest in rows}
        signature = (tuple(rows), tuple(sorted(extras.items())))
        if signature != self.stack_signature:
            self.stack_signature = signature
            selected = self.table.selection()
            self.table.delete(*self.table.get_children())
            marks = {"On stage": "  · current", "Stack position": "  · position", "Next": "  · next"}
            for number, key, name, timing, state, trigger in rows:
                fades, delay, follow, effects = extras[key]
                fade_in, _, fade_out = fades.partition(" / ")
                default = fade_in.startswith("(")
                fade_in, fade_out = fade_in.strip("("), fade_out.strip(")").replace(" s", "")
                if default:                       # the console default, not the cue's own timing
                    fade_in, fade_out = f"({fade_in})", f"({fade_out})"
                follow_text = trigger.replace("Timeline · ", "") if trigger.startswith("Timeline") \
                    else "—" if follow == "Manual" else follow
                self.table.insert("", "end", iid=f"{number}", text=f"{number:02}",
                                  values=(name + marks.get(state, ""), fade_in, fade_out, delay, follow_text,
                                          effects), tags=(state,))
            if selected and self.table.exists(selected[0]):
                self.table.selection_set(selected)
            resolved = app.resolved_stack()
            mode = ("TIMELINE SEQUENCE" if resolved == "timeline" else f"STACK {resolved}" if resolved
                    else "ALL STACKS")
            set_options(self.stack_caption, text=mode)
            set_options(self.count_label, text=f"{len(rows)} CUE{'S' if len(rows) != 1 else ''}")
        held = sum(len(keys) for keys in cue_playback.overrides(app).values())
        effects = cue_playback.effects_overridden(app)
        text = (f"Programmer: {held} hand-set value{'s' if held != 1 else ''}" if held else "Programmer: clear") + \
            (" · effects edited" if effects else "")
        set_options(self.override_line, text=text)
        self.release_button.state(["!disabled"] if held or effects else ["disabled"])

        counts = {}
        for fixture in app.patch.fixtures.values():
            counts[fixture.universe] = counts.get(fixture.universe, 0) + 1
        running = sum(1 for layer in app.effects.layers if layer.state == "running" and not layer.bypass)
        values = {"Output": caption, "Universes": f"{len(counts)} patched",
                  "Fixtures": str(len(app.patch.fixtures)),
                  "Effects": f"{running} running · {len(app.effects.layers)} layers",
                  "Preview": (app.stage_rate.get() if hasattr(app, "stage_rate") else "") or "Stage not drawing"}
        for label, widget in self.monitor.items():
            if widget.cget("text") != values[label]:
                set_options(widget, text=values[label])
        self.paint_universes(counts)

    def paint_universes(self, counts):
        """U1 · route · state / measured rate, and a bar of the universe's patched channels."""
        from patch_workspace import remembered_routes
        app = self.app
        live = getattr(app, "live_output", None)
        session = getattr(live, "session", None) if live is not None else None
        timing = getattr(session, "timing", None)
        summary = timing.summary() if timing is not None else None
        rate = summary.get("rate_hz") if summary else None
        try:
            routes = remembered_routes(app)
        except Exception:
            routes = {}
        used = {}
        for fixture in app.patch.fixtures.values():
            used[fixture.universe] = max(used.get(fixture.universe, 0), fixture.address + fixture.footprint - 1)
        # Twelve at a time: hundreds of bars would only be scrolled past, and drawing them takes time from everything else.
        every, first = sorted(counts), getattr(self, "universe_first", 0)
        if first >= len(every):
            first = self.universe_first = 0
        visible = every[first:first + UNIVERSES_SHOWN]
        if len(every) > UNIVERSES_SHOWN:
            if getattr(self, "universe_more", None) is None:
                self.universe_more = ttk.Button(self.universe_rows, style="Compact.TButton", command=self.more_universes)
                self.universe_more.grid(row=2 * UNIVERSES_SHOWN, column=0, columnspan=2, sticky="w", pady=(4, 0))
            set_options(self.universe_more, text=f"{first + 1}–{first + len(visible)} of {len(every)} universes · more ›")
        elif getattr(self, "universe_more", None) is not None:
            self.universe_more.destroy()
            self.universe_more = None
        for universe in list(self.universe_widgets):
            if universe not in visible:
                for widget in self.universe_widgets.pop(universe):
                    widget.destroy()
        for row, universe in enumerate(visible):
            if universe not in self.universe_widgets:
                name = ttk.Label(self.universe_rows)
                state = ttk.Label(self.universe_rows, style="Muted.TLabel")
                bar = ttk.Progressbar(self.universe_rows, maximum=512)
                self.universe_widgets[universe] = (name, state, bar)
            name, state, bar = self.universe_widgets[universe]
            name.grid(row=row * 2, column=0, sticky="w")
            state.grid(row=row * 2, column=1, sticky="e")
            bar.grid(row=row * 2 + 1, column=0, columnspan=2, sticky="ew", pady=(2, 6))
            route = routes.get(str(universe)) or routes.get(universe) or {}
            device = route.get("label") or route.get("device") or route.get("protocol") or "no reviewed route"
            text = (f"Live / {rate:.1f} Hz" if rate else "Live / starting") if session is not None \
                else "Preview only / 0 Hz"
            set_options(name, text=f"U{universe} · {device} · {counts[universe]} fixtures")
            set_options(state, text=text)
            set_options(bar, value=used.get(universe, 0))
        self.universe_rows.columnconfigure(0, weight=1)

    def more_universes(self):
        self.universe_first = getattr(self, "universe_first", 0) + UNIVERSES_SHOWN
        self.refresh()

    def go_selected(self, _event=None):
        selection = self.table.selection()
        if not selection:
            return
        index = int(selection[0]) - 1
        stack = self.app.resolved_stack()
        if stack == "timeline":
            self.app.timeline_jump(index)
        else:
            self.app.go_cue(self.app.cue_order()[index], stack=stack or None)


def build_show_control(page, app):
    app.show_control = ShowControl(page, app)
    return app.show_control
