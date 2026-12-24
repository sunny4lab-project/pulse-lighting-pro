"""Setup steps drawn by their own Figma frames (Guided Setup 87:1904 "DMX monitor").

Built from components that already exist elsewhere in the console, so no feature is duplicated
and nothing new is sent: the channel monitor is the Hardware page's OutputMonitor (values come
from dmx_monitor.MonitorSource: transmitted frames with Output ON, a labelled preview with Output
OFF), and "Run RDM check" is the Hardware page's check (it asks first and refuses while Output is
on). Fixture presence comes only from RDM replies; DMX has no return path.
"""
import tkinter as tk
from tkinter import ttk

import design_system as ds
from hardware_monitor import OutputMonitor
from workspace_layout import FitScroll, M, card, label, px, ruled, set_colours, set_text


def output_state(app):
    """("ON", detail) while a physical session runs, else ("OFF", "Preview only")."""
    if app.physical_session_active():
        return "ON", "Transmitting to the rig"
    return "OFF", "Preview only"


def presence_summary(app, universe, presence):
    """(value, detail) for the Fixture presence card, from RDM replies on this universe."""
    names = [f.name for f in app.patch.fixtures.values() if f.universe == universe]
    if not names:
        return "No fixtures", "Nothing patched on this universe"
    states = [presence.get(name, "Not checked") for name in names]
    replied = states.count("RDM reply")
    if replied == 0 and all(state == "Not checked" for state in states):
        return "Not checked", "RDM check required"
    return f"{replied} / {len(names)}", "answered an RDM check (DMX has no return path)"


class DmxMonitorStep:
    """Figma 87:1904: header (Pause, Next step), Universe / Fixture presence / Output cards,
    the 48-channel monitor with the selected-channel inspector, and Run RDM check."""

    def __init__(self, page, app):
        self.app, self.page = app, page
        page.configure(style="Page.TFrame")
        # Fills a 1536 x 1024 window as drawn; scrolls on a smaller one instead of cutting the
        # inspector (Run RDM check) off at the bottom.
        self.scroll = FitScroll(page, min_width=600, min_height=640)
        self.scroll.shell.pack(fill="both", expand=True)
        body = self.body = self.scroll.content
        cards = self.cards = tk.Frame(body, background=M.bg)
        cards.pack(fill="x")
        self.kpis = {}
        for column, name in enumerate(("Universe", "Fixture presence", "Output")):
            box = card(cards)
            self.kpi_boxes = getattr(self, "kpi_boxes", []) + [box]
            box.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else px(12), 0))
            cards.columnconfigure(column, weight=1, uniform="setup-monitor")
            label(box, name, role="body", fg=M.muted).pack(anchor="w")
            value = label(box, role="display", fg=M.accent)
            value.pack(anchor="w")
            detail = label(box, role="secondary", fg=M.muted)
            detail.pack(anchor="w")
            self.kpis[name] = (value, detail)

        titles_of = getattr(app, "dmx_universe_titles", lambda: {})
        presence_of = getattr(app, "dmx_presence", lambda: {})
        self.presence_of, self.titles_of = presence_of, titles_of
        self.monitor = OutputMonitor(body, app, titles_of, presence_of)
        self.monitor.frame.pack(fill="both", expand=True)
        ttk.Button(self.monitor.side, text="Run RDM check", style="Bar.TButton",
                   command=self.run_rdm_check).pack(fill="x", pady=(px(12), 0))
        self.relayout()
        ds.SYSTEM.listeners.append(lambda kind: self.relayout() if kind == "scale" else None)
        page.bind("<Map>", lambda _e: self.refresh(force=True), add="+")
        self.tick()

    def head_buttons(self, parent):
        """The step's own actions, beside the Setup heading."""
        self.next_button = ttk.Button(parent, text="Next step", style="Primary.Compact.TButton",
                                      command=lambda: self.app.select_setup_step("Advanced"))
        self.next_button.pack(side="right")
        self.pause_button = ttk.Button(parent, text="Pause", style="Compact.TButton", command=self.toggle_pause)
        self.pause_button.pack(side="right", padx=(0, 10))

    def relayout(self):
        try:
            self.body.configure(padx=px(24), pady=px(16))
            self.cards.pack_configure(pady=(0, px(12)))
            for box in self.kpi_boxes:
                box.configure(padx=px(12), pady=px(10))
        except tk.TclError:
            pass

    def toggle_pause(self):
        self.monitor.toggle_pause()
        set_text(self.pause_button, "Resume" if self.monitor.paused.get() else "Pause")

    def run_rdm_check(self):
        if hasattr(self.app, "run_rdm_check"):
            self.app.run_rdm_check()

    def refresh(self, force=False):
        app = self.app
        try:
            self.monitor.update(force=force)
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
        universe = self.monitor.current_universe()
        value, detail = self.kpis["Universe"]
        set_text(value, f"U{universe}" if universe is not None else "—")
        set_text(detail, self.titles_of().get(universe, "No route") if universe is not None
                 else "Nothing patched")
        shown, note = presence_summary(app, universe, self.presence_of()) if universe is not None \
            else ("—", "Nothing patched")
        value, detail = self.kpis["Fixture presence"]
        set_text(value, shown)
        set_text(detail, note)
        state, note = output_state(app)
        value, detail = self.kpis["Output"]
        set_text(value, state)
        set_colours(value, foreground=M.good if state == "ON" else M.warn)
        set_text(detail, note)

    def tick(self):
        try:
            visible = self.page.winfo_viewable()
        except tk.TclError:
            return
        if visible:
            self.refresh()
        self.page.after(250 if visible else 1000, self.tick)


def build_dmx_monitor_step(page, app):
    app.setup_dmx_monitor = DmxMonitorStep(page, app)
    app.__dict__.setdefault("setup_steps_ui", {})["DMX monitor"] = app.setup_dmx_monitor
    return app.setup_dmx_monitor


def field(parent, title, value_text):
    """A read-only value in the Figma field style (label above, value in a field box)."""
    label(parent, title, role="body", fg=M.muted).pack(anchor="w", pady=(px(10), px(4)))
    box = tk.Label(parent, text=value_text, anchor="w", background=M.control, foreground=M.text,
                   highlightthickness=1, highlightbackground=M.border, padx=px(12), pady=px(8))
    box.pack(fill="x")
    return box


class AdvancedStep:
    """Figma 87:2143: Driver and output timing, RDM discovery, and Engineering and acceptance.

    Every control is the Hardware page's own: the automatic-RDM choice is the same saved
    preference, Run RDM check is the same check, and the three engineering buttons open the
    existing windows. Refresh rate, sACN priority and the retry policy are fixed by the output
    engine and are shown as they are, not offered as settings; the interface's driver is chosen in
    its route ("Interfaces and routes…")."""

    def __init__(self, page, app):
        self.app, self.page = app, page
        self.scroll = FitScroll(page, min_width=600, min_height=640)
        self.scroll.shell.pack(fill="both", expand=True)
        body = self.body = self.scroll.content
        top = self.top = tk.Frame(body, background=M.bg)
        top.pack(fill="x")
        top.columnconfigure(0, weight=1, uniform="advanced-setup")
        top.columnconfigure(1, weight=1, uniform="advanced-setup")
        timing = self.timing_card = card(top)
        timing.grid(row=0, column=0, sticky="nsew")
        title = label(timing, "Driver and output timing", role="section")
        title.pack(anchor="w", fill="x")
        ruled(title)
        self.driver = field(timing, "USB driver", "")
        field(timing, "Refresh rate", "25 Hz")
        field(timing, "sACN priority", "100 (fixed source ID)")
        label(timing, "Network output remains unicast.", role="body", fg=M.muted).pack(anchor="w", pady=(px(12), 0))
        ttk.Button(timing, text="Interfaces and routes…", style="Bar.TButton",
                   command=self.routes).pack(anchor="w", pady=(px(12), 0))

        rdm = self.rdm_card = card(top)
        rdm.grid(row=0, column=1, sticky="nsew", padx=(px(12), 0))

        def arrange(width, box=rdm):
            """Beside the first card; under it on a narrow page."""
            beside = width >= 820
            if beside != getattr(box, "_beside", True):
                box._beside = beside
                box.grid(row=0 if beside else 1, column=1 if beside else 0, sticky="nsew",
                         padx=(px(12) if beside else 0, 0), pady=(0 if beside else px(12), 0))
                box.master.columnconfigure(1, weight=1 if beside else 0, uniform=box.master.columnconfigure(0)["uniform"] if beside else "")
        import responsive
        responsive.on_room(rdm, arrange)
        title = label(rdm, "RDM discovery", role="section")
        title.pack(anchor="w", fill="x")
        ruled(title)
        auto = getattr(app, "hardware_auto_rdm", None)
        if auto is not None:
            tk.Checkbutton(rdm, text="Discover automatically on new interfaces", variable=auto,
                           background=M.panel, foreground=M.text, selectcolor=M.control,
                           activebackground=M.panel, activeforeground=M.text, highlightthickness=0,
                           anchor="w").pack(anchor="w", pady=(px(10), 0))
        label(rdm, "Read-only fixture discovery and identification", role="body", fg=M.muted).pack(anchor="w")
        field(rdm, "Retries", "Automatic")
        ttk.Button(rdm, text="Run RDM check", style="Bar.TButton",
                   command=self.run_rdm_check).pack(anchor="w", pady=(px(12), 0))
        self.rdm_note = label(rdm, role="body", fg=M.warn, wraplength=px(560))
        self.rdm_note.pack(anchor="w", fill="x", pady=(px(12), 0))

        engineering = self.engineering = card(body)
        engineering.pack(fill="x")
        title = label(engineering, "Engineering and acceptance", role="section")
        title.pack(anchor="w", fill="x")
        ruled(title)
        label(engineering, "Supervised fixture acceptance session", role="section").pack(anchor="w", pady=(px(10), 0))
        label(engineering, "Review physical fixture identity, channel mapping and tested output behavior.",
              role="body", fg=M.muted).pack(anchor="w", pady=(px(6), 0))
        buttons = tk.Frame(engineering, background=M.panel)
        buttons.pack(anchor="w", pady=(px(12), 0))
        for text, name, style in (("Advanced output review", "hardware_open_output_review", "Bar.TButton"),
                                  ("Commission fixtures", "hardware_commissioning", "Primary.TButton"),
                                  ("Diagnostics", "hardware_diagnostics_center", "Bar.TButton")):
            ttk.Button(buttons, text=text, style=style,
                       command=lambda n=name: getattr(app, n, lambda: None)()).pack(side="left", padx=(0, px(10)))
        self.session_note = label(engineering, role="body", fg=M.warn, wraplength=px(1100))
        self.session_note.pack(anchor="w", fill="x", pady=(px(12), 0))
        self.relayout()
        ds.SYSTEM.listeners.append(lambda kind: self.relayout() if kind == "scale" else None)
        page.bind("<Map>", lambda _e: self.refresh(), add="+")
        self.tick()

    def head_buttons(self, parent):
        ttk.Button(parent, text="Done", style="Primary.Compact.TButton",
                   command=lambda: self.app.select_mode("Program")).pack(side="right")
        ttk.Button(parent, text="Back to Connections", style="Compact.TButton",
                   command=lambda: self.app.select_setup_step("Connections")).pack(side="right", padx=(0, 10))

    def relayout(self):
        try:
            self.body.configure(padx=px(24), pady=px(16))
            self.top.pack_configure(pady=(0, px(12)))
            for box in (self.timing_card, self.rdm_card, self.engineering):
                box.configure(padx=px(14), pady=px(12))
        except tk.TclError:
            pass

    def routes(self):
        app = self.app
        app.select_workspace("Network Center", "Hardware")
        if hasattr(app, "hardware_show_advanced"):
            app.hardware_show_advanced()

    def run_rdm_check(self):
        if hasattr(self.app, "run_rdm_check"):
            self.app.run_rdm_check()

    def refresh(self):
        app = self.app
        device = None
        try:
            device = getattr(app, "hardware_selected_device", lambda: None)()
        except (tk.TclError, AttributeError, ValueError):
            device = None
        driver = getattr(device, "driver", None) if device is not None else None
        title = getattr(device, "title", "") if device is not None else ""
        set_text(self.driver, f"{driver} · {title}" if driver else "Auto · no interface selected")
        active = app.physical_session_active()
        set_text(self.rdm_note, "RDM checks are unavailable while output is active." if active
                 else "RDM checks ask first; they are refused while output is on.")
        set_text(self.session_note, "Output is on: a physical session is running." if active
                 else "The console is disarmed. Commissioning asks before it sends anything to the rig.")

    def tick(self):
        try:
            visible = self.page.winfo_viewable()
        except tk.TclError:
            return
        if visible:
            self.refresh()
        self.page.after(1000, self.tick)


def build_advanced_step(page, app):
    app.setup_advanced = AdvancedStep(page, app)
    app.__dict__.setdefault("setup_steps_ui", {})["Advanced"] = app.setup_advanced
    return app.setup_advanced


def address_problems(patch, name, universe, address):
    """Why fixture `name` cannot start at universe/address (empty list when it can)."""
    fixture = patch.fixtures[name]
    problems = []
    if not 1 <= universe <= 32767:
        problems.append("Universe must be 1–32767.")
    last = address + fixture.footprint - 1
    if not 1 <= address <= 512 or last > 512:
        problems.append(f"{fixture.footprint} channels from {address:03} run past 512.")
    for other in patch.fixtures.values():
        if other.name == name or other.universe != universe:
            continue
        if address <= other.address + other.footprint - 1 and other.address <= last:
            problems.append(f"Overlaps {other.name} ({other.address:03}–{other.address + other.footprint - 1:03}).")
    return problems


class FixturePatchStep:
    """Figma 87:1807: choose an import method, set one fixture's universe and start address, and
    the guided address check for non-RDM fixtures (one fixture at a time).

    Every action is an existing one: the profile library, RDM import and patch import windows;
    the address change goes through the same patch import (patch_exchange.apply_patch) as the
    Patch page's suggested fix, asks first and leaves the show in blackout; Identify is the
    Fixtures page's Identify (intensity and white only, never movement; on a disarmed console it is
    seen in the Visualizer only); Confirm address opens the guided commissioning window, which
    records the result with the operator and whether it was physical or simulated."""

    def __init__(self, page, app):
        self.app, self.page = app, page
        self.index = 0
        self.scroll = FitScroll(page, min_width=600, min_height=640)
        self.scroll.shell.pack(fill="both", expand=True)
        body = self.body = self.scroll.content
        top = self.top = tk.Frame(body, background=M.bg)
        top.pack(fill="x")
        top.columnconfigure(0, weight=1, uniform="fixture-patch")
        top.columnconfigure(1, weight=1, uniform="fixture-patch")
        methods = self.methods = card(top)
        methods.grid(row=0, column=0, sticky="nsew")
        title = label(methods, "Choose an import method", role="section")
        title.pack(anchor="w", fill="x")
        ruled(title)
        self.method_cards = []
        for title, detail, name in (("Profile library", "Find a fixture by manufacturer or model", "open_profile_library"),
                                    ("Import RDM fixtures", "Discover compatible equipment", "import_rdm_fixtures"),
                                    ("Lightkey / GDTF import", "Bring in saved profiles and patch data",
                                     "import_fixture_patch")):
            box = card(methods, background=M.raised)
            box.pack(fill="x", pady=(px(10), 0))
            heading = label(box, title, role="section", bg=M.raised)
            heading.pack(anchor="w")
            note = label(box, detail, role="body", fg=M.muted, bg=M.raised)
            note.pack(anchor="w")
            for widget in (box, heading, note):
                widget.bind("<Button-1>", lambda _e, n=name: self.call(n))
                widget.configure(cursor="hand2")
            self.method_cards.append(box)

        address = self.address = card(top)
        address.grid(row=0, column=1, sticky="nsew", padx=(px(12), 0))

        def arrange(width, box=address):
            """Beside the first card; under it on a narrow page."""
            beside = width >= 820
            if beside != getattr(box, "_beside", True):
                box._beside = beside
                box.grid(row=0 if beside else 1, column=1 if beside else 0, sticky="nsew",
                         padx=(px(12) if beside else 0, 0), pady=(0 if beside else px(12), 0))
                box.master.columnconfigure(1, weight=1 if beside else 0, uniform=box.master.columnconfigure(0)["uniform"] if beside else "")
        import responsive
        responsive.on_room(address, arrange)
        title = label(address, "Universe & address", role="section")
        title.pack(anchor="w", fill="x")
        ruled(title)
        label(address, "Fixture", role="body", fg=M.muted).pack(anchor="w", pady=(px(10), px(4)))
        self.fixture = tk.StringVar(page)
        self.fixture_box = ttk.Combobox(address, textvariable=self.fixture, state="readonly")
        self.fixture_box.pack(fill="x")
        self.fixture_box.bind("<<ComboboxSelected>>", lambda _e: self.load_fixture())
        self.universe, self.start = tk.IntVar(page, value=1), tk.IntVar(page, value=1)
        for title, var, top_value in (("Universe", self.universe, 32767), ("Start address", self.start, 512)):
            label(address, title, role="body", fg=M.muted).pack(anchor="w", pady=(px(10), px(4)))
            ttk.Spinbox(address, from_=1, to=top_value, textvariable=var,
                        command=self.check).pack(fill="x")
        self.result = label(address, role="body", fg=M.good, wraplength=px(560))
        self.result.pack(anchor="w", fill="x", pady=(px(12), 0))
        buttons = tk.Frame(address, background=M.panel)
        buttons.pack(anchor="w", pady=(px(12), 0))
        ttk.Button(buttons, text="Check addresses", style="Bar.TButton", command=self.check).pack(side="left")
        ttk.Button(buttons, text="Apply patch", style="Primary.TButton",
                   command=self.apply).pack(side="left", padx=(px(10), 0))

        guided = self.guided = card(body)
        guided.pack(fill="x")
        title = label(guided, "Guided address check for non-RDM fixtures", role="section")
        title.pack(anchor="w", fill="x")
        ruled(title)
        label(guided, "Confirm one fixture at a time", role="section").pack(anchor="w", pady=(px(10), 0))
        self.step_line = label(guided, role="body", fg=M.muted, width=1)
        self.step_line.bind("<Configure>", lambda e: str(e.widget.cget("wraplength")) == str(max(80, e.width - 4)) or
                            e.widget.configure(wraplength=max(80, e.width - 4)))
        self.step_line.pack(anchor="w", fill="x", pady=(px(6), 0))
        self.step_note = label(guided, role="body", fg=M.warn, wraplength=px(1100))
        self.step_note.pack(anchor="w", fill="x", pady=(px(10), 0))
        row = tk.Frame(guided, background=M.panel)
        row.pack(anchor="w", pady=(px(12), 0))
        for text, command, style in (("Previous", lambda: self.turn(-1), "Bar.TButton"),
                                     ("Identify fixture", self.identify, "Bar.TButton"),
                                     ("Confirm address", lambda: self.call("open_fixture_test"), "Primary.TButton"),
                                     ("Next", lambda: self.turn(1), "Bar.TButton")):
            ttk.Button(row, text=text, style=style, command=command).pack(side="left", padx=(0, px(10)))
        self.relayout()
        ds.SYSTEM.listeners.append(lambda kind: self.relayout() if kind == "scale" else None)
        page.bind("<Map>", lambda _e: self.refresh(), add="+")

    def head_buttons(self, parent):
        ttk.Button(parent, text="+  Add fixtures", style="Primary.Compact.TButton",
                   command=lambda: self.call("import_fixture_patch")).pack(side="right")
        ttk.Button(parent, text="Open saved show", style="Compact.TButton",
                   command=self.app.open_project).pack(side="right", padx=(0, 10))

    def relayout(self):
        try:
            self.body.configure(padx=px(24), pady=px(16))
            self.top.pack_configure(pady=(0, px(12)))
            for box in (self.methods, self.address, self.guided):
                box.configure(padx=px(14), pady=px(12))
            for box in self.method_cards:
                box.configure(padx=px(10), pady=px(10))
        except tk.TclError:
            pass

    def call(self, name):
        command = getattr(self.app, name, None)
        if command is not None:
            command()

    def names(self):
        from selection import patch_order
        patch = self.app.patch
        return patch_order(patch, list(patch.fixtures))

    def refresh(self):
        names = self.names()
        self.fixture_box.configure(values=names)
        if self.fixture.get() not in names:
            self.fixture.set(names[0] if names else "")
            self.load_fixture()
        self.index = min(self.index, max(0, len(names) - 1))
        self.paint_step()

    def load_fixture(self):
        fixture = self.app.patch.fixtures.get(self.fixture.get())
        if fixture is not None:
            self.universe.set(fixture.universe)
            self.start.set(fixture.address)
        self.check()

    def wanted(self):
        try:
            return int(self.universe.get()), int(self.start.get())
        except (tk.TclError, ValueError):
            return None

    def check(self):
        name = self.fixture.get()
        target = self.wanted()
        if name not in self.app.patch.fixtures:
            set_text(self.result, "No fixtures patched yet. Add fixtures first.")
            set_colours(self.result, foreground=M.muted)
            return []
        if target is None:
            set_text(self.result, "Enter whole numbers for the universe and start address.")
            set_colours(self.result, foreground=M.warn)
            return ["number"]
        problems = address_problems(self.app.patch, name, *target)
        if problems:
            set_text(self.result, " ".join(problems))
            set_colours(self.result, foreground=M.bad)
        else:
            fixture = self.app.patch.fixtures[name]
            universe, address = target
            set_text(self.result, f"No address conflicts: {name} uses U{universe} "
                                  f"{address:03}–{address + fixture.footprint - 1:03}.")
            set_colours(self.result, foreground=M.good)
        return problems

    def apply(self):
        from dataclasses import replace
        from tkinter import messagebox
        from patch_exchange import apply_patch
        app, name, target = self.app, self.fixture.get(), self.wanted()
        if name not in app.patch.fixtures or target is None or self.check():
            return
        if not app.command_allowed("patch"):
            return
        if app.physical_session_active():
            messagebox.showerror("Apply patch", "Disarm and close physical output before changing the patch.",
                                 parent=app.r)
            return
        fixture = app.patch.fixtures[name]
        universe, address = target
        if (fixture.universe, fixture.address) == (universe, address):
            return
        if not messagebox.askyesno("Apply patch", f"Move {name} from U{fixture.universe} {fixture.address:03} to "
                                   f"U{universe} {address:03}?\n\nThe show will be in blackout afterwards.",
                                   parent=app.r):
            return
        try:
            apply_patch(app.patch, {name: replace(fixture, universe=universe, address=address)})
        except (KeyError, ValueError) as exc:
            messagebox.showerror("Apply patch", str(exc), parent=app.r)
            return
        app.set_black(True)
        app.refresh_table()
        if hasattr(app, "patch_workspace"):
            app.patch_workspace.refresh(force=True)
        self.refresh()
        self.check()

    def turn(self, step):
        names = self.names()
        if names:
            self.index = (self.index + step) % len(names)
        self.paint_step()

    def current(self):
        names = self.names()
        return names[self.index] if names else None

    def paint_step(self):
        name = self.current()
        if name is None:
            set_text(self.step_line, "No fixtures patched yet.")
        else:
            fixture = self.app.patch.fixtures[name]
            set_text(self.step_line, f"Fixture {self.index + 1} of {len(self.names())} · {name} · "
                                     f"Universe {fixture.universe} / Address {fixture.address:03}")
        set_text(self.step_note, "Output is on: Identify flashes this fixture on the rig." if
                 self.app.physical_session_active() else
                 "Physical check requires an operator at the rig. Preview only while output is off.")

    def identify(self):
        app, name = self.app, self.current()
        if name is None or not hasattr(app, "identify_selection"):
            return
        app.group_selection = {name}
        app.programmer_selected.set(True)
        app.identify_selection()


def build_fixture_patch_step(page, app):
    app.setup_fixture_patch = FixturePatchStep(page, app)
    app.__dict__.setdefault("setup_steps_ui", {})["Fixture patch"] = app.setup_fixture_patch
    return app.setup_fixture_patch
