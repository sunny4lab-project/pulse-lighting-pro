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
