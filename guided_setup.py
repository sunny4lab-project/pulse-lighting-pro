"""Setup workspace: Guided Setup (Figma 80:1485 "F · Guided Setup / Hardware").

Hardware setup in four steps: Connections, Fixture patch, DMX monitor, Advanced. Connections is
this page (80:1485: interfaces found, their route, RDM support and DMX line state, then the next
step). Fixture patch (87:1807), DMX monitor (87:1904) and Advanced (87:2143) have their own pages in
setup_steps.py, built from the console's existing windows and checks, so nothing is duplicated and
every control keeps working; the full Patch Manager and Hardware pages stay in Program.

Nothing here sends DMX or RDM by itself: Scan looks for USB interfaces; "Run RDM check" asks first
(the Hardware page's check, which refuses while Output is on).
"""
import tkinter as tk
import ui_kit
from tkinter import ttk

import design_system as ds
from workspace_layout import FitScroll, M, card, font, label, menu_button, px, set_colours, set_text

STEPS = (("Connections", "Guided Setup"), ("Fixture patch", "Setup fixture patch"),
         ("DMX monitor", "Setup DMX monitor"), ("Advanced", "Setup advanced"))


STEP_HEADINGS = {
    "Connections": ("Hardware setup", "Connect your interface, patch your fixtures and check your DMX route."),
    "Fixture patch": ("Fixture patch", "Add fixtures, set DMX addresses and confirm the patch."),
    "DMX monitor": ("DMX monitor", "Review transmitted or preview channel values."),
    "Advanced": ("Advanced setup", "Engineering preferences and supervised acceptance."),
}


def build_setup_header(parent, app, select_step):
    """The Setup header (title, Scan now, Text size) and the four-step tab row."""
    header = tk.Frame(parent, background=M.bg)
    titles = tk.Frame(header, background=M.bg)
    titles.grid(row=0, column=0, sticky="w")
    crumb = label(titles, "SETUP / CONNECTIONS", role="tag", fg=M.accent, bg=M.bg)
    crumb.pack(anchor="w")
    title = label(titles, "Hardware setup", role="page", bg=M.bg)
    title.pack(anchor="w")
    hint = label(titles, "Connect your interface, patch your fixtures and check your DMX route.",
                 role="label", fg=M.muted, bg=M.bg)
    hint.pack(anchor="w")

    def wrap_hint(_event=None):
        # beside the Scan / Text size buttons on a small window: wrap, never clip
        try:
            width = (header.winfo_width() - 2 * header.winfo_pixels(header.cget("padx"))
                     - actions.winfo_reqwidth() - 16)
            if width > 120 and str(hint.cget("wraplength")) != str(width):
                hint.configure(wraplength=width, justify="left")
        except tk.TclError:
            pass
    header.bind("<Configure>", wrap_hint, add="+")
    actions = tk.Frame(header, background=M.bg)
    actions.grid(row=0, column=1, sticky="e")
    slots = {"Connections": tk.Frame(actions, background=M.bg)}
    for name, step in getattr(app, "setup_steps_ui", {}).items():        # each step brings its own actions
        slots[name] = tk.Frame(actions, background=M.bg)
        step.head_buttons(slots[name])
    header.columnconfigure(0, weight=1)

    def scan():
        hardware = getattr(app, "hardware", None)
        if hardware is not None:
            hardware.request_scan()
            app.setup_message = "Scanning for interfaces…"

    scan_button = ttk.Button(slots["Connections"], text="Scan now", style="Primary.Compact.TButton", command=scan)
    scan_button.pack(side="left")

    def sizes():
        from interface_settings import apply_scale
        current = round(ds.SYSTEM.scale * 100)
        return [((("● " if percent == current else "   ") + f"{percent} %"),
                 lambda p=percent: apply_scale(app, p)) for percent in ds.SCALES]
    size_button = menu_button(slots["Connections"], "Text size", sizes, style="Compact.TButton")
    size_button.pack(side="left")
    steps = tk.Frame(parent, background=M.bg)
    buttons = {}
    for column, (name, _caption) in enumerate(STEPS):
        button = ttk.Button(steps, text=name, style="Step.TButton", width=0, command=lambda n=name: select_step(n))
        button.grid(row=0, column=column, sticky="nsew")
        steps.columnconfigure(column, weight=1, uniform="setup steps")
        buttons[name] = button

    def relayout():
        header.configure(padx=px(24), pady=px(0))
        header.pack_configure(pady=(px(20), px(0)))
        scan_button.pack_configure(padx=(0, px(12)))
        steps.configure(padx=px(24))
        steps.pack_configure(pady=(px(16), px(0)))
        steps.rowconfigure(0, minsize=px(38))
        for column, button in enumerate(buttons.values()):
            button.grid_configure(padx=(0 if column == 0 else px(12), 0))
    header.pack(fill="x")
    steps.pack(fill="x")
    relayout()
    ds.SYSTEM.listeners.append(lambda kind: relayout() if kind == "scale" else None)

    def paint(active):
        for name, button in buttons.items():
            wanted = "Active.Step.TButton" if name == active else "Step.TButton"
            if button.cget("style") != wanted:
                button.configure(style=wanted)
        heading, text = STEP_HEADINGS[active]
        set_text(crumb, f"SETUP / {active.upper()}")
        set_text(title, heading)
        set_text(hint, text)
        for name, slot in slots.items():
            if name == active:
                slot.pack()
            else:
                slot.pack_forget()
    return header, steps, buttons, paint


class Connections:
    """The Connections step: interfaces, their route and the next setup step."""

    def __init__(self, page, app):
        self.app, self.page = app, page
        self.signature = None
        self.scroll = FitScroll(page, min_width=600, min_height=480)
        self.scroll.shell.pack(fill="both", expand=True)
        body = self.body = self.scroll.content
        body.columnconfigure(0, weight=962)
        body.columnconfigure(1, weight=486)

        found = self.found = card(body)
        found.grid(row=0, column=0, sticky="nsew")
        found.columnconfigure(0, weight=1)
        head = tk.Frame(found, background=M.panel)
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(0, weight=1)
        self.found_title = label(head, role="section")
        self.found_title.grid(row=0, column=0, sticky="w")
        self.found_detail = label(head, role="label", fg=M.muted, wraplength=px(640))
        self.found_detail.grid(row=1, column=0, sticky="w")
        self.badge = tk.Label(head, font=font("label.bold"), background=M.accent_soft, foreground=M.accent_soft_text,
                              highlightthickness=1, highlightbackground=M.accent, padx=px(22), pady=px(8))
        self.badge.grid(row=0, column=1, rowspan=2, sticky="ne")
        self.devices = tk.Frame(found, background=M.panel)
        self.devices.grid(row=1, column=0, sticky="nsew")
        self.devices.columnconfigure(0, weight=1)
        self.device_cards = []
        buttons = self.buttons = tk.Frame(found, background=M.panel)
        buttons.grid(row=2, column=0, sticky="w")
        self.route_button = ttk.Button(buttons, text="Configure route", style="Bar.TButton", command=self.configure_route)
        self.rdm_button = ttk.Button(buttons, text="Run RDM check", style="Bar.TButton", command=self.run_rdm_check)
        self.node_button = menu_button(buttons, "+ Network node", lambda: [
            ("Discover Art-Net / sACN nodes", lambda: self.network("discover")),
            ("Add Art-Net node…", lambda: self.network("Art-Net")),
            ("Add sACN receiver…", lambda: self.network("sACN"))])
        set_text(self.node_button, "+ Network node")
        for button in (self.route_button, self.rdm_button, self.node_button):
            button.pack(side="left")
        self.found_note = label(found, "Output stays off while you configure your rig.", role="label", fg=M.muted)
        self.found_note.grid(row=3, column=0, sticky="w")

        step = self.step = card(body)
        step.grid(row=0, column=1, sticky="nsew")
        step.columnconfigure(0, weight=1)
        self.step_title = label(step, role="section")
        self.step_title.grid(row=0, column=0, sticky="w")
        self.step_detail = label(step, role="label", fg=M.muted, wraplength=px(440))
        self.step_detail.grid(row=1, column=0, sticky="w")
        self.step_box = card(step, background=M.accent_soft, border=M.accent)
        self.step_box.grid(row=2, column=0, sticky="ew")
        self.step_box_title = label(self.step_box, role="section", fg=M.accent_soft_text, bg=M.accent_soft)
        self.step_box_title.pack(anchor="w")
        self.step_box_text = label(self.step_box, role="label", bg=M.accent_soft, wraplength=px(420))
        self.step_box_text.pack(anchor="w")
        self.step_primary = ttk.Button(step, style="Primary.Big.TButton", command=lambda: self.primary())
        self.step_primary.grid(row=3, column=0, sticky="ew")
        self.step_secondary = ttk.Button(step, text="Open saved show", style="Bar.TButton",
                                         command=lambda: app.open_project())
        self.step_secondary.grid(row=4, column=0, sticky="ew")
        self.step_note = label(step, "RDM discovery supports compatible heads. Non-RDM fixtures can be added "
                                     "manually.", role="body", fg=M.muted, wraplength=px(440))
        self.step_note.grid(row=5, column=0, sticky="w")
        self.primary = lambda: None

        def arrange(width):
            """What to do next beside the interfaces; under them on a narrow page."""
            beside = width >= 900
            if beside == getattr(step, "_beside", True):
                return
            step._beside = beside
            found.grid(row=0, column=0, columnspan=1 if beside else 2, sticky="nsew", padx=(0, px(16) if beside else 0))
            step.grid(row=0 if beside else 1, column=1 if beside else 0, columnspan=1 if beside else 2, sticky="nsew",
                      pady=(0 if beside else px(16), 0))
            self.stats.grid(row=1 if beside else 2, column=0, columnspan=2, sticky="ew")
        self.arrange = arrange

        stats = self.stats = tk.Frame(body, background=M.bg)
        stats.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.stat_cards = {}
        for column, name in enumerate(("Universes", "Physical output", "Patched fixtures")):
            box = card(stats)
            box.grid(row=0, column=column, sticky="nsew")
            stats.columnconfigure(column, weight=1)
            label(box, name, role="body", fg=M.muted).pack(anchor="w")
            value = label(box, role="display")
            value.pack(anchor="w")
            detail = label(box, role="secondary", fg=M.muted)
            detail.pack(anchor="w")
            self.stat_cards[name] = (box, value, detail)
        import responsive
        responsive.on_room(step, arrange)
        self.relayout()
        ds.SYSTEM.listeners.append(lambda kind: self.relayout() if kind == "scale" else None)
        page.bind("<Map>", lambda _e: self.refresh(force=True), add="+")
        self.tick()

    def relayout(self):
        pad, gap = px(24), px(16)
        self.body.configure(padx=pad, pady=px(18))
        self.found.grid_configure(padx=(0, gap if getattr(self.step, "_beside", True) else 0))
        for box in (self.found, self.step):
            box.configure(padx=px(24), pady=px(18))
        self.found.grid_slaves(row=0)[0].grid_configure(pady=(0, px(18)))
        self.devices.grid_configure(pady=(0, px(16)))
        for index, button in enumerate((self.route_button, self.rdm_button, self.node_button)):
            button.pack_configure(padx=(0, px(12)), ipady=px(4))
        self.found_note.grid_configure(pady=(px(14), 0))
        self.step_detail.grid_configure(pady=(px(14), px(16)))
        self.step_box.configure(padx=px(16), pady=px(16))
        self.step_box.grid_configure(pady=(0, px(18)))
        self.step_primary.grid_configure(pady=(0, px(18)), ipady=px(8))
        self.step_secondary.grid_configure(pady=(0, px(18)), ipady=px(4))
        self.stats.grid_configure(pady=(px(20), 0))
        for column, (box, _value, _detail) in enumerate(self.stat_cards.values()):
            box.configure(padx=px(17), pady=px(14))
            box.grid_configure(padx=(0 if column == 0 else px(16), 0))
        for widget, width in ((self.found_detail, 640), (self.step_detail, 440), (self.step_box_text, 420),
                              (self.step_note, 440)):
            widget.configure(wraplength=px(width))
        for entry in self.device_cards:
            self.device_geometry(entry)
        self.scroll.layout()

    # ----- actions --------------------------------------------------------------------------------
    def configure_route(self):
        """Open the interface's route settings (driver and universe) on the Hardware page."""
        app = self.app
        device = self.chosen_device()
        app.select_workspace("Network Center", "Hardware")
        if device is not None and hasattr(app, "hardware_select"):
            app.hardware_select(device.key, advanced=True)

    def run_rdm_check(self):
        if hasattr(self.app, "run_rdm_check"):
            self.app.run_rdm_check()

    def network(self, kind):
        if kind == "discover":
            if hasattr(self.app, "discover_network_nodes"):
                self.app.discover_network_nodes()
        elif hasattr(self.app, "add_network_node"):
            self.app.add_network_node(kind)

    # ----- state ----------------------------------------------------------------------------------
    def snapshot(self):
        hardware = getattr(self.app, "hardware", None)
        if hardware is None:
            return [], {}, {}
        _version, devices, assignments, _error = hardware.snapshot()
        routes, problems = hardware.routes()
        return [d for d in devices if getattr(d, "present", True)], assignments, routes

    @staticmethod
    def facts(device):
        """A device record with every field this page reads (tools may pass partial records)."""
        from types import SimpleNamespace
        defaults = {"case_serial": "", "usb_serial": "", "firmware": "", "rdm": "Unknown", "unsupported": False,
                    "rdm_responders": (), "status": "", "description": "", "port": "", "title": "Interface"}
        return SimpleNamespace(**{**defaults, **{k: getattr(device, k) for k in dir(device) if not k.startswith("_")}})

    def chosen_device(self):
        devices, _assignments, _routes = self.snapshot()
        usable = [d for d in devices if not getattr(d, "unsupported", False)]
        return usable[0] if usable else (devices[0] if devices else None)

    def refresh(self, force=False):
        app = self.app
        try:
            if not force and not self.page.winfo_viewable():
                return
        except tk.TclError:
            return
        devices, assignments, routes = self.snapshot()
        universe_of = {a.key: u for u, a in assignments.items()}
        devices = [self.facts(d) for d in devices]
        rows = tuple((d.key, d.title, d.case_serial or d.usb_serial, d.firmware, d.rdm, d.unsupported,
                      universe_of.get(d.key), len(d.rdm_responders), d.status) for d in devices)
        live = getattr(app, "live_output", None)
        output_on = bool(live is not None and live.running)
        fixtures = len(app.patch.fixtures)
        universes = sorted(int(u) for u in routes)
        signature = (rows, output_on, fixtures, tuple(universes), ds.SYSTEM.scale)
        if signature == self.signature and not force:
            return
        self.signature = signature
        count = len(devices)
        usb = [d for d in devices if not d.key.startswith("net:")]
        set_text(self.found_title, "No interface found" if not count else
                 f"{count} interface{'s' if count != 1 else ''} found")
        checked = any(d.rdm_responders for d in devices)
        set_text(self.found_detail, "Plug in a USB DMX interface, or add an Art-Net / sACN node, then press Scan now."
                 if not count else ("USB device detected. " if usb else "Network node found. ") +
                 ("Fixture presence was checked with RDM." if checked else "Fixture presence has not been checked."))
        ready = [d for d in devices if not d.unsupported and universe_of.get(d.key) is not None]
        if ready:
            set_text(self.badge, "Ready · USB" if not ready[0].key.startswith("net:") else "Ready · Network")
            set_colours(self.badge, background=M.accent_soft, foreground=M.accent_soft_text, highlightbackground=M.accent)
        elif count:
            set_text(self.badge, "Needs a route")
            set_colours(self.badge, background=M.raised, foreground=M.warn, highlightbackground=M.warn)
        else:
            set_text(self.badge, "Not connected")
            set_colours(self.badge, background=M.raised, foreground=M.muted, highlightbackground=M.border)
        self.paint_devices(devices, universe_of)
        for button in (self.route_button, self.rdm_button):
            button.state(["!disabled"] if count else ["disabled"])
        self.rdm_button.state(["disabled"] if not any(d.rdm == "Supported" for d in devices) else ["!disabled"])
        # Next step
        if not count:
            title, detail = "Next: connect an interface", "No DMX interface is connected to this computer."
            box_title, box_text = "Connect hardware", "Plug in a USB DMX interface or add a network node."
            primary, action = "Scan now ›", lambda: app.hardware.request_scan() if getattr(app, "hardware", None) else None
        elif not fixtures:
            title, detail = "Next: patch fixtures", "No fixtures are patched in the current show."
            box_title, box_text = "Add fixtures", "Import a show or choose your fixture profiles."
            primary, action = "Open Fixture Patch ›", lambda: app.select_setup_step("Fixture patch")
        elif not universes:
            title, detail = "Next: route a universe", f"{fixtures} fixtures are patched, but no universe is routed."
            box_title, box_text = "Configure the route", "Assign the interface to the universe your fixtures use."
            primary, action = "Configure route ›", self.configure_route
        else:
            title, detail = "Next: check the DMX line", f"{fixtures} fixtures on universe " \
                                                         f"{', '.join(str(u) for u in universes)}."
            box_title, box_text = "Watch the DMX monitor", "See the values per channel before you turn Output on."
            primary, action = "Open DMX monitor ›", lambda: app.select_setup_step("DMX monitor")
        set_text(self.step_title, title)
        set_text(self.step_detail, detail)
        set_text(self.step_box_title, box_title)
        set_text(self.step_box_text, box_text)
        set_text(self.step_primary, primary)
        self.primary = action
        box, value, detail_label = self.stat_cards["Universes"]
        set_text(value, f"{len(universes)} routed")
        set_colours(value, foreground=M.good if universes else M.muted)
        set_text(detail_label, ", ".join(f"Universe {u}" for u in universes[:4]) or "No universe routed")
        box, value, detail_label = self.stat_cards["Physical output"]
        set_text(value, "ON" if output_on else "OFF")
        set_colours(value, foreground=M.good if output_on else M.warn)
        set_text(detail_label, "DMX is being sent" if output_on else "No levels are being sent")
        box, value, detail_label = self.stat_cards["Patched fixtures"]
        set_text(value, str(fixtures))
        set_text(detail_label, "Next: Add or import fixtures" if not fixtures else
                 f"Across {len({f.universe for f in app.patch.fixtures.values()})} universe(s)")

    def paint_devices(self, devices, universe_of):
        shown = devices[:4]
        while len(self.device_cards) > len(shown):
            self.device_cards.pop()["frame"].destroy()
        while len(self.device_cards) < len(shown):
            self.device_cards.append(self.make_device(len(self.device_cards)))
        if not shown and not hasattr(self, "no_device"):
            self.no_device = label(self.devices, "Nothing connected yet.", role="label", fg=M.muted)
        if hasattr(self, "no_device"):
            if shown:
                self.no_device.grid_remove()
            else:
                self.no_device.grid(row=0, column=0, sticky="w")
        for entry, device in zip(self.device_cards, shown):
            set_text(entry["title"], device.title)
            serial = device.case_serial or device.usb_serial
            parts = [f"Serial {serial}" if serial else "", f"Firmware {device.firmware}" if device.firmware else ""]
            if device.key.startswith("net:"):
                parts = [device.port]
            set_text(entry["subtitle"], "  ·  ".join(p for p in parts if p) or device.description or device.port)
            universe = universe_of.get(device.key)
            set_text(entry["facts"]["DMX route"][1], f"Universe {universe}" if universe else "Not assigned")
            set_colours(entry["facts"]["DMX route"][1], foreground=M.text if universe else M.warn)
            rdm = "Unsupported interface" if device.unsupported else (
                "Supported" if device.rdm == "Supported" else "Not supported" if device.rdm == "Unsupported" else device.rdm)
            set_text(entry["facts"]["RDM support"][1], rdm)
            responders = len(device.rdm_responders)
            set_text(entry["facts"]["DMX line"][1], f"{responders} fixture{'s' if responders != 1 else ''} answered"
                     if responders else "Not verified")
            set_colours(entry["facts"]["DMX line"][1], foreground=M.good if responders else M.warn)

    def make_device(self, index):
        frame = ui_kit.outlined(self.devices, background=M.raised, highlightthickness=1, highlightbackground=M.border)
        frame.grid(row=index, column=0, sticky="ew")
        title = label(frame, role="page", bg=M.raised)
        title.grid(row=0, column=0, columnspan=3, sticky="w")
        subtitle = label(frame, role="label", fg=M.muted, bg=M.raised)
        subtitle.grid(row=1, column=0, columnspan=3, sticky="w")
        facts = {}
        for column, name in enumerate(("DMX route", "RDM support", "DMX line")):
            caption = label(frame, name, role="body", fg=M.muted, bg=M.raised)
            caption.grid(row=2, column=column, sticky="w")
            value = label(frame, role="section", bg=M.raised)
            value.grid(row=3, column=column, sticky="w")
            frame.columnconfigure(column, weight=1)
            facts[name] = (caption, value)
        entry = {"frame": frame, "title": title, "subtitle": subtitle, "facts": facts, "index": index}
        self.device_geometry(entry)
        return entry

    def device_geometry(self, entry):
        entry["frame"].configure(padx=px(20), pady=px(18))
        entry["frame"].grid_configure(pady=(0 if entry["index"] == 0 else px(12), 0))
        entry["subtitle"].grid_configure(pady=(px(8), px(12)))

    def tick(self):
        try:
            visible = self.page.winfo_viewable()
        except tk.TclError:
            return
        if visible:
            self.refresh()
        self.page.after(500 if visible else 1000, self.tick)


def help_window(app):
    """Help: keyboard commands and where the user guide is. Reachable from Setup (Figma 80:1485)."""
    existing = getattr(app, "help_window", None)
    try:
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            return existing
    except tk.TclError:
        pass
    window = tk.Toplevel(app.r)
    window.title("Pulse Lighting Pro · Help")
    window.configure(background=M.panel, padx=px(24), pady=px(20))
    label(window, "Help", role="page", bg=M.panel).pack(anchor="w")
    label(window, "Keyboard commands", role="section", bg=M.panel).pack(anchor="w", pady=(px(14), px(6)))
    modifier = "⌘" if app.r.tk.call("tk", "windowingsystem") == "aqua" else "Ctrl"
    rows = (("Esc", "Blackout (always, in every window)"), ("Space / Enter on GO", "Next cue"),
            (f"{modifier} + Z / {modifier} + Shift + Z", "Undo / redo programming"),
            (f"{modifier} + A", "Select all fixtures"), (f"{modifier} + \\", "Collapse or expand the sidebar"),
            ("F11", "Full screen"), ("F12", "Stage design view"))
    grid = tk.Frame(window, background=M.panel)
    grid.pack(anchor="w", fill="x")
    for row, (keys, action) in enumerate(rows):
        label(grid, keys, role="body.bold", bg=M.panel).grid(row=row, column=0, sticky="w", padx=(0, px(24)), pady=px(2))
        label(grid, action, role="body", fg=M.muted, bg=M.panel).grid(row=row, column=1, sticky="w", pady=px(2))
    label(window, "Modes", role="section", bg=M.panel).pack(anchor="w", pady=(px(14), px(6)))
    for line in ("Live — run the show: cue stack, GO, hold, stop and quick looks.",
                 "Program — build the show: fixtures, programmer, scenes, effects, visualizer and the other "
                 "workspaces in the sidebar.",
                 "Setup — connect interfaces, patch fixtures and check the DMX route.",
                 "Blackout, Output and Master stay in the top bar in every mode."):
        label(window, line, role="body", fg=M.muted, bg=M.panel, wraplength=px(560)).pack(anchor="w", pady=px(1))
    ttk.Button(window, text="Close", style="Bar.TButton", command=window.destroy).pack(anchor="e", pady=(px(16), 0))
    window.bind("<Escape>", lambda _e: (app.set_black(True), window.destroy()))
    app.help_window = window
    return window


def build_guided_setup(page, app):
    app.guided_setup = Connections(page, app)
    return app.guided_setup
