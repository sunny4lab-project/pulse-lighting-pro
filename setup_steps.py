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
from workspace_layout import FitScroll, M, card, label, px, set_colours, set_text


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
        self.scroll = FitScroll(page, min_width=900, min_height=640)
        self.scroll.shell.pack(fill="both", expand=True)
        body = self.body = self.scroll.content
        head = self.head = tk.Frame(body, background=M.bg)
        head.pack(fill="x")
        titles = tk.Frame(head, background=M.bg)
        titles.pack(side="left", anchor="w")
        label(titles, "DMX monitor", role="page", bg=M.bg).pack(anchor="w")
        label(titles, "Review transmitted or preview channel values", role="label", fg=M.muted,
              bg=M.bg).pack(anchor="w")
        self.next_button = ttk.Button(head, text="Next step", style="Primary.TButton",
                                      command=lambda: app.select_setup_step("Advanced"))
        self.next_button.pack(side="right")
        self.pause_button = ttk.Button(head, text="Pause", style="Bar.TButton", command=self.toggle_pause)
        self.pause_button.pack(side="right", padx=(0, px(10)))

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

    def relayout(self):
        try:
            self.body.configure(padx=px(17), pady=px(14))
            self.head.pack_configure(pady=(0, px(14)))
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
        self.scroll = FitScroll(page, min_width=900, min_height=640)
        self.scroll.shell.pack(fill="both", expand=True)
        body = self.body = self.scroll.content
        head = self.head = tk.Frame(body, background=M.bg)
        head.pack(fill="x")
        titles = tk.Frame(head, background=M.bg)
        titles.pack(side="left", anchor="w")
        label(titles, "Advanced setup", role="page", bg=M.bg).pack(anchor="w")
        label(titles, "Engineering preferences and supervised acceptance", role="label", fg=M.muted,
              bg=M.bg).pack(anchor="w")
        ttk.Button(head, text="Done", style="Primary.TButton",
                   command=lambda: app.select_mode("Program")).pack(side="right")
        ttk.Button(head, text="Back to Connections", style="Bar.TButton",
                   command=lambda: app.select_setup_step("Connections")).pack(side="right", padx=(0, px(10)))

        top = self.top = tk.Frame(body, background=M.bg)
        top.pack(fill="x")
        top.columnconfigure(0, weight=1, uniform="advanced-setup")
        top.columnconfigure(1, weight=1, uniform="advanced-setup")
        timing = self.timing_card = card(top)
        timing.grid(row=0, column=0, sticky="nsew")
        label(timing, "Driver and output timing", role="subheading").pack(anchor="w")
        self.driver = field(timing, "USB driver", "")
        field(timing, "Refresh rate", "25 Hz")
        field(timing, "sACN priority", "100 (fixed source ID)")
        label(timing, "Network output remains unicast.", role="body", fg=M.muted).pack(anchor="w", pady=(px(12), 0))
        ttk.Button(timing, text="Interfaces and routes…", style="Bar.TButton",
                   command=self.routes).pack(anchor="w", pady=(px(12), 0))

        rdm = self.rdm_card = card(top)
        rdm.grid(row=0, column=1, sticky="nsew", padx=(px(12), 0))
        label(rdm, "RDM discovery", role="subheading").pack(anchor="w")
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
        label(engineering, "Engineering and acceptance", role="subheading").pack(anchor="w")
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

    def relayout(self):
        try:
            self.body.configure(padx=px(17), pady=px(14))
            self.head.pack_configure(pady=(0, px(14)))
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
    return app.setup_advanced
