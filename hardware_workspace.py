"""Hardware Manager workspace: universal USB DMX interface configuration.

Built in the approved Figma workspace language (header, summary cards, table with an
inspector, routing table). Device work happens on the HardwareManager worker thread;
this module only draws snapshots and sends operator requests. Hardware actions need
an operator allowed to use hardware. Nothing here sends DMX levels: Installation
Output arms the assigned routes, and the isolated dimmer bench keeps its own checks.
"""
import time
import tkinter as tk
from widget_updates import set_options
from tkinter import messagebox, ttk

from usb_dmx import (BUSY, CONNECTED, FAULT, IN_OUTPUT, MAX_UNIVERSE, NO_RESPONSE, NOT_CONNECTED, UNPLUGGED,
                     UNSUPPORTED, AssignmentStore, HardwareManager)

GOOD, WARN, BAD, MUTED, ACCENT = "#5de1a0", "#f0c36a", "#ff8a9a", "#8ba5bc", "#5ee0e6"
STATUS_COLORS = {CONNECTED: GOOD, IN_OUTPUT: ACCENT, NOT_CONNECTED: MUTED, NO_RESPONSE: WARN, BUSY: WARN,
                 UNPLUGGED: BAD, FAULT: BAD, UNSUPPORTED: MUTED, "Answering": GOOD, "Not answering": BAD,
                 "Not checked": MUTED, "Other source": WARN}
RDM_COLORS = {"Supported": GOOD, "Firmware update needed": WARN, "Device capable": WARN}


def build_hardware_manager(page, app, *, manager=None):
    manager = manager or HardwareManager(store=AssignmentStore())
    app.hardware = manager
    style = ttk.Style(page)
    style.configure("HwTitle.TLabel", font=("Segoe UI", 22, "bold"))
    style.configure("HwCrumb.TLabel", foreground=ACCENT, font=("Segoe UI", 8, "bold"))
    style.configure("HwDevice.TLabel", font=("Segoe UI", 15, "bold"))
    style.configure("Hw.Treeview", rowheight=24)

    # ----- header -------------------------------------------------------
    header = ttk.Frame(page)
    header.pack(fill="x", padx=8, pady=(4, 6))
    titles = ttk.Frame(header)
    titles.pack(side="left")
    ttk.Label(titles, text="SETUP / DMX HARDWARE", style="HwCrumb.TLabel").pack(anchor="w")
    ttk.Label(titles, text="Hardware & Diagnostics", style="HwTitle.TLabel").pack(anchor="w")
    intro = ttk.Label(titles, text="Interfaces, universe routes, live DMX monitor and fixture diagnostics. "
                                   "Interfaces are found and assigned automatically; physical output stays off "
                                   "until Output is pressed.",
                      style="Muted.TLabel")
    intro.pack(anchor="w")
    actions = ttk.Frame(header)
    actions.pack(side="right", anchor="s")

    def open_output():
        from installation_workspace import open_installation
        open_installation(app)

    def toggle_blackout():
        if hasattr(app, "toggle_blackout"):
            app.toggle_blackout()
        else:
            app.set_black(not getattr(app.patch, "blackout", True))
        refresh(force=True)

    def toggle_output():
        if hasattr(app, "toggle_output"):
            app.toggle_output()
        refresh(force=True)

    # Output and Blackout are the same commands as the header's: always one click away here too.
    blackout_button = ttk.Button(actions, text="BLACKOUT", style="Blackout.TButton", command=toggle_blackout)
    blackout_button.pack(side="right", padx=(4, 0))
    output_button = ttk.Button(actions, text="Output: OFF", style="Compact.TButton", command=toggle_output)
    output_button.pack(side="right", padx=(4, 0))
    ttk.Button(actions, text="⟳ Scan now", style="Compact.TButton",
               command=manager.request_scan).pack(side="right")

    cards_row = ttk.Frame(page)
    cards_row.pack(fill="x", padx=8)
    cards = {}
    for column, name in enumerate(("Interfaces", "Universes", "Output", "Fixtures")):
        card = ttk.LabelFrame(cards_row, text=name, padding=8)
        card.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 6, 0))
        cards_row.columnconfigure(column, weight=1, uniform="hw cards")
        value = ttk.Label(card, style="Metric.TLabel")
        value.pack(anchor="w")
        detail = ttk.Label(card, style="Muted.TLabel")
        detail.pack(anchor="w")
        cards[name] = (value, detail)

    # ----- devices + inspector ------------------------------------------
    from hardware_monitor import DiagnosticsPanel, OutputMonitor
    middle = ttk.Frame(page)
    middle.pack(fill="x", padx=8, pady=8)
    devices_box = ttk.LabelFrame(middle, text="Interfaces and universe routes", padding=6)
    devices_box.pack(side="left", fill="both", expand=True)

    def run_rdm_check():
        """Discovery on every assigned RDM-capable line (operator-approved, never while output runs)."""
        if getattr(app, "installation_active", False) or getattr(app, "live_output_active", False):
            messagebox.showinfo("Run RDM check", "Output is on. RDM and DMX output never share an interface: "
                                "turn Output off, run the check, then turn Output on again.", parent=app.r)
            return
        if not allowed():
            return
        _version, devices, assignments, _error = snapshot()
        lines = [d for d in devices if d.present and d.rdm == "Supported" and d.key in {a.key for a in
                                                                                       assignments.values()}]
        if not lines:
            lines = [d for d in devices if d.present and d.rdm == "Supported"]
        if not lines:
            messagebox.showinfo("Run RDM check", "No connected interface supports RDM discovery. Fixture "
                                "presence cannot be checked; transmitted values are still shown.", parent=app.r)
            return
        names = ", ".join(d.title for d in lines)
        if not messagebox.askyesno(
                "Run RDM check",
                f"Send RDM discovery and GET requests on the line of {names}?\n\nFixtures are only queried "
                "(no settings change and no DMX levels are sent), but some older fixtures flicker while RDM "
                "traffic is on the line. Run it before the show, not during it.", parent=app.r):
            return
        for device in lines:
            manager.request("rdm_discover", device.key)
        refresh(force=True)

    diagnostics = DiagnosticsPanel(middle, run_rdm_check)
    diagnostics.frame.pack(side="right", fill="both", padx=(8, 0))
    diagnostics.frame.configure(width=480)

    def universe_titles():
        _version, devices, assignments, _error = snapshot()
        by_key = {d.key: d for d in devices}
        titles = {}
        for universe, assignment in assignments.items():
            if assignment.key.startswith("net:"):
                _net, protocol, host = assignment.key.split(":", 2)
                titles[universe] = f"{protocol} {host}"
            else:
                device = by_key.get(assignment.key)
                titles[universe] = device.title if device else "interface not plugged in"
        return titles

    presence_cache = [{}]
    monitor = OutputMonitor(page, app, universe_titles, lambda: presence_cache[0])
    monitor.frame.pack(fill="x", padx=8, pady=(0, 8))
    app.dmx_monitor = monitor

    # ----- advanced settings (collapsed by default) -------------------------------
    advanced = tk.Frame(page, background="#0d1823", highlightthickness=1, highlightbackground="#24394a",
                        padx=10, pady=6)
    advanced.pack(fill="x", padx=8, pady=(0, 8))
    advanced_bar = tk.Frame(advanced, background="#0d1823")
    advanced_bar.pack(fill="x")
    advanced_open = tk.BooleanVar(page, value=False)
    advanced_summary = tk.Label(advanced_bar, background="#0d1823", foreground="#a1b4c6", font=("Segoe UI", 9),
                                anchor="w", justify="left", wraplength=620)
    advanced_body = ttk.Frame(advanced)

    def toggle_advanced():
        advanced_open.set(not advanced_open.get())
        if advanced_open.get():
            advanced_body.pack(fill="x", pady=(8, 0))
        else:
            advanced_body.pack_forget()
        advanced_button.configure(text=("▾  Advanced settings" if advanced_open.get() else "▸  Advanced settings"))

    advanced_button = ttk.Button(advanced_bar, text="▸  Advanced settings", style="Compact.TButton",
                                 command=toggle_advanced)
    advanced_button.pack(side="left")
    advanced_summary.pack(side="left", padx=(12, 0))
    ttk.Button(advanced_bar, text="Advanced output review…", style="Compact.TButton",
               command=open_output).pack(side="right")
    app.toggle_hardware_advanced = toggle_advanced
    advanced_top = ttk.Frame(advanced_body)
    advanced_top.pack(fill="x")
    inspector = ttk.LabelFrame(advanced_top, text="Interface inspector", padding=10)
    inspector.pack(side="right", fill="y", padx=(8, 0))
    ttk.Frame(inspector, width=300, height=1).pack()
    columns = (("identity", "Identity", 120), ("universe", "Universes", 64), ("route", "Route", 110),
               ("comms", "Status", 140), ("link", "Link · RDM", 110))
    table = ttk.Treeview(devices_box, columns=[c[0] for c in columns], show="tree headings", height=6,
                         selectmode="browse", style="Hw.Treeview")
    table.heading("#0", text="Interface")
    table.column("#0", width=170, minwidth=120)
    for key, label, width in columns:
        table.heading(key, text=label)
        table.column(key, width=width, minwidth=50, anchor="w")
    for status, color in STATUS_COLORS.items():
        table.tag_configure(status, foreground=color)
    table.pack(fill="both", expand=True)
    scan_note = ttk.Label(devices_box, style="Muted.TLabel")
    scan_note.pack(anchor="w", pady=(4, 0))
    rdm_box = ttk.LabelFrame(advanced_top, text="RDM devices on the selected interface's line", padding=6)
    rdm_box.pack(side="left", fill="both", expand=True)
    rdm_bar = ttk.Frame(rdm_box)
    rdm_bar.pack(fill="x")
    rdm_status = ttk.Label(rdm_bar, style="Muted.TLabel")
    rdm_status.pack(side="left")
    # Automatic RDM discovery sends RDM requests on the DMX line; the operator's choice is kept across
    # restarts and upgrades. USB interface detection is separate and always automatic.
    from operator_preferences import load_preferences, save_preferences
    preferences = getattr(app, "operator_preferences", None) or load_preferences()
    auto_rdm = tk.BooleanVar(value=preferences.get("auto_rdm_discovery", True))

    def remember_auto_rdm(*_):
        current = getattr(app, "operator_preferences", None) or load_preferences()
        current = {**current, "auto_rdm_discovery": bool(auto_rdm.get())}
        try:
            save_preferences(current)
        except OSError:
            pass
        if hasattr(app, "operator_preferences"):
            app.operator_preferences = current
    auto_rdm.trace_add("write", remember_auto_rdm)
    ttk.Checkbutton(rdm_bar, text="Discover automatically", variable=auto_rdm).pack(side="right")
    rdm_table = ttk.Treeview(rdm_box, columns=("manufacturer", "model", "address", "footprint", "personality",
                                               "software"), show="tree headings", height=4, style="Hw.Treeview")
    rdm_table.heading("#0", text="UID")
    rdm_table.column("#0", width=130)
    for key, label, width in (("manufacturer", "Manufacturer", 130), ("model", "Model", 170), ("address", "Address", 70),
                              ("footprint", "Footprint", 70), ("personality", "Personality", 80),
                              ("software", "Software", 110)):
        rdm_table.heading(key, text=label)
        rdm_table.column(key, width=width, anchor="w")
    rdm_scroll = ttk.Scrollbar(rdm_box, orient="vertical", command=rdm_table.yview)
    rdm_table.configure(yscrollcommand=rdm_scroll.set)
    rdm_scroll.pack(side="right", fill="y", pady=(4, 0))
    rdm_table.pack(fill="x", pady=(4, 0))

    title = ttk.Label(inspector, style="HwDevice.TLabel", wraplength=290, justify="left")
    title.pack(anchor="w")
    subtitle = ttk.Label(inspector, style="Muted.TLabel", wraplength=290, justify="left")
    subtitle.pack(anchor="w", pady=(0, 6))
    facts = ttk.Frame(inspector)
    facts.pack(fill="x")
    fact_labels = {}
    for row, label in enumerate(("Manufacturer", "Model", "Protocol family", "USB ID", "USB serial", "Case serial",
                                 "Firmware", "Identity", "RDM", "Communication")):
        ttk.Label(facts, text=label, style="Muted.TLabel").grid(row=row, column=0, sticky="nw", pady=2)
        value = ttk.Label(facts, wraplength=200, justify="right", anchor="e")
        value.grid(row=row, column=1, sticky="e", padx=(8, 0), pady=2)
        fact_labels[label] = value
    facts.columnconfigure(1, weight=1)

    config = ttk.Frame(inspector)
    config.pack(fill="x", pady=(10, 0))
    ttk.Label(config, text="Driver", style="Muted.TLabel").grid(row=0, column=0, sticky="w")
    driver_var = tk.StringVar(page)
    driver_box = ttk.Combobox(config, textvariable=driver_var, state="readonly", width=26)
    driver_box.grid(row=0, column=1, columnspan=2, sticky="ew", pady=2)
    ttk.Label(config, text="Universe", style="Muted.TLabel").grid(row=1, column=0, sticky="w")
    universe_var = tk.StringVar(page, value="1")
    ttk.Spinbox(config, from_=1, to=MAX_UNIVERSE, textvariable=universe_var, width=6).grid(
        row=1, column=1, sticky="w", pady=2)
    config.columnconfigure(2, weight=1)
    assign_row = ttk.Frame(inspector)
    assign_row.pack(fill="x", pady=(4, 0))
    connect_row = ttk.Frame(inspector)
    connect_row.pack(fill="x", pady=(6, 0))
    hint = ttk.Label(inspector, style="Muted.TLabel", wraplength=290, justify="left")
    hint.pack(anchor="w", pady=(8, 0))

    # ----- network nodes ------------------------------------------------
    network_box = ttk.LabelFrame(advanced_body, text="Network DMX nodes (Art-Net · sACN)", padding=6)
    network_box.pack(fill="x", padx=8, pady=(0, 8))
    network_bar = ttk.Frame(network_box)
    network_bar.pack(fill="x")
    network_status = ttk.Label(network_bar, style="Muted.TLabel")
    network_status.pack(side="right")
    node_table = ttk.Treeview(network_box, columns=("protocol", "host", "outputs", "assigned", "source"),
                              show="tree headings", height=4, selectmode="browse", style="Hw.Treeview")
    node_table.heading("#0", text="Node")
    node_table.column("#0", width=200)
    for key, label, width in (("protocol", "Protocol", 80), ("host", "IP address", 120),
                              ("outputs", "Output universes", 160), ("assigned", "Assigned universes", 150),
                              ("source", "Source", 140)):
        node_table.heading(key, text=label)
        node_table.column(key, width=width, anchor="w")
    node_table.pack(fill="x", pady=(4, 0))
    node_assign = ttk.Frame(network_box)
    node_assign.pack(fill="x", pady=(4, 0))
    ttk.Label(node_assign, text="Universe", style="Muted.TLabel").pack(side="left")
    node_universe = tk.StringVar(page, value="1")
    ttk.Spinbox(node_assign, from_=1, to=MAX_UNIVERSE, textvariable=node_universe, width=6).pack(side="left", padx=4)

    def network_allowed():
        return allowed()

    def discover_nodes():
        if network_allowed():
            manager.request_network_discovery()
            refresh(force=True)

    def add_node(protocol):
        if not network_allowed():
            return
        from tkinter import simpledialog
        host = simpledialog.askstring(f"Add {protocol} receiver", f"Unicast IPv4 address of the {protocol} receiver:",
                                      parent=app.r)
        if not host:
            return
        try:
            key = manager.add_network_node(protocol, host)
        except ValueError as exc:
            messagebox.showerror(f"Add {protocol} receiver", str(exc), parent=app.r)
            return
        refresh(force=True)
        if node_table.exists(key):
            node_table.selection_set(key)

    def assign_node():
        chosen = node_table.selection()
        if not chosen or not network_allowed():
            return
        try:
            manager.assign(chosen[0], int(node_universe.get()))
        except (ValueError, tk.TclError) as exc:
            messagebox.showerror("Assign universe", str(exc), parent=app.r)
        refresh(force=True)

    def clear_node():
        chosen = node_table.selection()
        if not chosen or not network_allowed():
            return
        try:
            number = int(node_universe.get())
        except (ValueError, tk.TclError):
            return
        assignment = manager.assignments.get(number)
        if assignment is not None and assignment.key == chosen[0]:
            manager.unassign(number)
        refresh(force=True)

    for label, command in (("Discover Art-Net / sACN", discover_nodes),
                           ("Add Art-Net node…", lambda: add_node("Art-Net")),
                           ("Add sACN receiver…", lambda: add_node("sACN"))):
        ttk.Button(network_bar, text=label, style="Compact.TButton", command=command).pack(side="left", padx=(0, 4))
    for label, command in (("Assign universe", assign_node), ("Clear universe", clear_node)):
        ttk.Button(node_assign, text=label, style="Compact.TButton", command=command).pack(side="left", padx=(0, 4))

    def draw_nodes(assignments):
        nodes, note = manager.network_snapshot()
        chosen = node_table.selection()
        node_table.delete(*node_table.get_children())
        for node in sorted(nodes, key=lambda n: (n.protocol, tuple(int(p) for p in n.host.split(".")))):
            assigned = sorted(u for u, a in assignments.items() if a.key == node.key)
            node_table.insert("", "end", iid=node.key, text=node.name or node.long_name or node.host,
                              values=(node.protocol, node.host,
                                      ", ".join(f"U{u:02}" for u in node.universes) or "—",
                                      ", ".join(f"U{u:02}" for u in assigned) or "—", node.source))
        if chosen and node_table.exists(chosen[0]):
            node_table.selection_set(chosen[0])
        network_status.configure(text=note or "Discover Art-Net nodes, or add a receiver by its IP address")

    # ----- routing + engineering tools ----------------------------------
    lower = ttk.Frame(advanced_body)
    lower.pack(fill="x", pady=(0, 4))
    routing = ttk.LabelFrame(lower, text="Universe routing", padding=6)
    routing.pack(side="left", fill="both", expand=True)
    route_table = ttk.Treeview(routing, columns=("fixtures", "interface", "driver", "port", "state"),
                               show="headings", height=5, style="Hw.Treeview")
    for key, label, width in (("fixtures", "Universe · fixtures", 120), ("interface", "Interface", 200),
                              ("driver", "Driver", 130), ("port", "Port", 70), ("state", "Route", 300)):
        route_table.heading(key, text=label)
        route_table.column(key, width=width, anchor="w")
    route_table.tag_configure("ready", foreground=GOOD)
    route_table.tag_configure("problem", foreground=WARN)
    route_table.pack(fill="both", expand=True)
    tools = ttk.LabelFrame(lower, text="Engineering tools", padding=8)
    tools.pack(side="right", fill="y", padx=(8, 0))
    ttk.Frame(tools, width=300, height=1).pack()

    selected = [None]
    last_version = [None]
    last_extra = [None]

    def snapshot():
        return manager.snapshot()

    def selected_device():
        _version, devices, _assignments, _error = snapshot()
        return next((d for d in devices if d.key == selected[0]), None)

    def allowed():
        if getattr(app, "installation_active", False):
            messagebox.showerror("Hardware Manager", "Disarm Installation Output before changing hardware.",
                                 parent=app.r)
            return False
        if getattr(app, "bench_connected", False):
            messagebox.showerror("Hardware Manager", "Disconnect the isolated USB bench first.", parent=app.r)
            return False
        return app.command_allowed("hardware")

    def act(action):
        device = selected_device()
        if device is None or not allowed():
            return
        if action == "probe_now" and not messagebox.askyesno(
                "Probe identity",
                f"{device.port} is not named as a widget interface. Probing sends read-only identity requests; "
                "on a raw FTDI or Open DMX interface those bytes reach the DMX line.\n\n"
                "Disconnect fixtures or confirm the line is safe, then continue.", parent=app.r):
            return
        if action == "rdm_discover" and not messagebox.askyesno(
                "Discover RDM devices",
                f"Send RDM discovery and GET requests on the line of {device.title}?\n\n"
                "Fixtures are only queried (no settings are changed and no DMX levels are sent), but some "
                "older fixtures flicker while RDM traffic is on the line. Run it before the show, not during it.",
                parent=app.r):
            return
        manager.request(action, device.key)

    def import_rdm():
        from rdm_import_workspace import open_rdm_import
        device = selected_device()
        open_rdm_import(app, manager, device.key if device else None)

    def assign():
        device = selected_device()
        if device is None or not allowed():
            return
        try:
            manager.assign(device.key, int(universe_var.get()), driver_var.get() or None)
        except (ValueError, tk.TclError) as exc:
            messagebox.showerror("Assign universe", str(exc), parent=app.r)
        refresh(force=True)

    def unassign():
        device = selected_device()
        if device is None or not allowed():
            return
        number = manager.universe_of(device.key)
        if number is not None:
            manager.unassign(number)
        refresh(force=True)

    def choose_driver(_event=None):
        device = selected_device()
        if device is None or driver_var.get() == device.driver:
            return
        if not allowed():
            driver_var.set(device.driver)
            return
        try:
            manager.set_driver(device.key, driver_var.get())
        except ValueError as exc:
            messagebox.showerror("Driver", str(exc), parent=app.r)
        refresh(force=True)

    driver_box.bind("<<ComboboxSelected>>", choose_driver)
    buttons = {}
    for parent, label, command in ((assign_row, "Assign universe", assign), (assign_row, "Clear", unassign),
                                   (connect_row, "Connect", lambda: act("connect")),
                                   (connect_row, "Disconnect", lambda: act("disconnect")),
                                   (connect_row, "Probe identity", lambda: act("probe_now")),
                                   (rdm_bar, "Discover RDM devices", lambda: act("rdm_discover")),
                                   (rdm_bar, "Import into patch…", import_rdm)):
        button = ttk.Button(parent, text=label, style="Compact.TButton", command=command)
        button.pack(side="left", padx=(0, 4))
        buttons[label] = button
    buttons["Assign universe"].configure(style="Active.Compact.TButton")

    # ----- drawing ------------------------------------------------------
    def output_state():
        session = getattr(app, "installation_session", None)
        if not getattr(app, "installation_active", False) or session is None:
            return set(), {}
        ports, stats = set(), {}
        for universe, writer in getattr(session, "usb", {}).items():
            port_name = getattr(getattr(writer, "port", None), "port", None) or getattr(writer.port, "name", None)
            if port_name:
                ports.add(port_name)
                stats[port_name] = writer.diagnostics()
        return ports, stats

    def comms_text(device, stats):
        if device.status == IN_OUTPUT and device.port in stats:
            data = stats[device.port]
            rate = f" · {data['host_write_hz']} Hz" if data.get("host_write_hz") else ""
            errors = data.get("write_errors") or 0
            return f"Sending DMX{rate}" + (f" · {errors} errors" if errors else "")
        if device.status == CONNECTED and device.latency_ms is not None:
            return f"Connected · {device.latency_ms:g} ms"
        return device.status

    def refresh(force=False):
        ports, stats = output_state()
        if ports != manager.output_ports:
            manager.mark_output(ports)
        version, devices, assignments, error = snapshot()
        patched = {}
        for fixture in app.patch.fixtures.values():
            patched[fixture.universe] = patched.get(fixture.universe, 0) + 1
        live_now = getattr(app, "live_output", None)
        timing_now = monitor.source.timing()
        extra = (tuple(sorted(patched.items())), getattr(app, "installation_active", False),
                 bool(live_now and live_now.running), bool(live_now and getattr(live_now, "waiting", False)),
                 getattr(app.patch, "blackout", True), getattr(live_now, "message", ""),
                 (timing_now or {}).get("frames", 0) // 25, tuple(manager.node_state(k) for k in sorted(
                     a.key for a in manager.assignments.values() if a.key.startswith("net:"))),
                 tuple(sorted((p, s.get("packets_written"), s.get("write_errors")) for p, s in stats.items())))
        if not force and version == last_version[0] and extra == last_extra[0]:
            return
        last_version[0], last_extra[0] = version, extra
        by_key = {d.key: d for d in devices}
        universe_of = {a.key: u for u, a in assignments.items()}

        # cards
        present = [d for d in devices if d.present and not d.unsupported]
        identified = [d for d in present if d.identified and d.drivers]
        unsupported = [d for d in devices if d.unsupported]
        attention = [d for d in present if not (d.identified and d.drivers)]
        nodes, _note = manager.network_snapshot()
        node_keys = {a.key for a in assignments.values() if a.key.startswith("net:")}
        faults = [d for d in devices if d.status in (FAULT, NO_RESPONSE, UNPLUGGED) and d.key in universe_of]
        silent = [k for k in node_keys if manager.node_state(k) == "Not answering"]
        value, detail = cards["Interfaces"]
        if faults or silent:
            set_options(value, text=f"{len(faults) + len(silent)} fault{'s' if len(faults) + len(silent) != 1 else ''}",
                        foreground=BAD)
            set_options(detail, text=(f"{faults[0].title}: {faults[0].status.lower()}" if faults
                                      else f"Art-Net node {silent[0].split(':', 2)[2]} not answering ArtPoll"))
        else:
            set_options(value, text=f"{len(identified)} ready" if devices or node_keys else "0",
                        foreground=GOOD if identified or node_keys else ACCENT)
            set_options(detail, text=(f"{len(identified)} USB · {len(node_keys)} network"
                                      + (f" · {len(attention)} need attention" if attention else "")
                                      + (f" · {len(unsupported)} unsupported" if unsupported else ""))
                        if devices or node_keys else "Plug in a USB DMX interface or add a network node")
        routes, problems = manager.routes()
        needed = sorted(patched)
        covered = [u for u in needed if str(u) in routes]
        set_options(cards["Universes"][0], text=f"{len(covered)} / {len(needed)} routed" if needed
                    else f"{len(routes)} routed")
        missing = [u for u in needed if str(u) not in routes]
        set_options(cards["Universes"][1],
            text=("Without a route: " + ", ".join(f"U{u}" for u in missing[:6]))
            if missing else "Every patched universe has a route" if needed else "No fixtures patched")
        armed = getattr(app, "installation_active", False)
        live_out = getattr(app, "live_output", None)
        timing = monitor.source.timing()
        if live_out is not None and live_out.running:
            rate = f"{timing['rate_hz']} Hz" if timing and timing.get("rate_hz") else "Starting"
            set_options(cards["Output"][0], text=rate + (" · BLACKOUT" if app.patch.blackout else ""),
                        foreground=ACCENT)
            set_options(cards["Output"][1], text=(f"{timing['dropped']} dropped · {timing['late']} late · "
                                                  f"{timing['write_errors']} errors · {live_out.message}"
                                                  if timing else live_out.message), wraplength=260)
        elif live_out is not None and getattr(live_out, "waiting", False):
            set_options(cards["Output"][0], text="Reconnecting", foreground=WARN)
            set_options(cards["Output"][1], text=live_out.message, wraplength=260)
        else:
            set_options(cards["Output"][0], text="ARMED" if armed else "Off", foreground=ACCENT if armed else WARN)
            set_options(cards["Output"][1], text="Installation Output owns the assigned ports" if armed
                                         else (live_out.message if live_out is not None and live_out.message != "Output off"
                                               else "Press Output to control your fixtures"),
                                         wraplength=260)
        # Output and Blackout mirror the header controls.
        running = live_out is not None and live_out.running
        set_options(output_button, text="Output: ON" if running else "Output: RECONNECTING"
                    if live_out is not None and getattr(live_out, "waiting", False) else "Output: OFF",
                    style="Active.Compact.TButton" if running else "Compact.TButton")
        set_options(blackout_button, text="BLACKOUT ON · release" if getattr(app.patch, "blackout", True)
                    else "BLACKOUT")

        # diagnostics
        from fixture_diagnostics import diagnose, line_scans, presence
        from rdm_import import rdm_records
        records = rdm_records(app.patch)
        scans = line_scans(devices, assignments)
        findings = diagnose(app.patch, scans, routes, problems, records, diagnostics_catalog(),
                            manager.sacn_sources)
        presence_cache[0] = presence(app.patch, scans, records)
        answered = sum(1 for state in presence_cache[0].values() if state == "RDM reply")
        checked = sum(1 for state in presence_cache[0].values() if state != "Not checked")
        fixtures_total = len(app.patch.fixtures)
        set_options(cards["Fixtures"][0], text=(f"{answered} / {checked} responding" if checked
                                                else f"{fixtures_total} patched"),
                    foreground=GOOD if checked and answered == checked else WARN if checked else ACCENT)
        serious = [f for f in findings if f.severity != "Info"]
        set_options(cards["Fixtures"][1], text=(f"{len(serious)} need attention" if serious else "No problems found")
                    + (" · RDM checked on " + ", ".join(f"U{u}" for u in sorted(scans)) if scans
                       else " · no RDM check yet"))
        scanning = any(d.rdm_scan.endswith("…") for d in devices)
        output_on = armed or getattr(app, "live_output_active", False)
        diagnostics.run.state(["disabled"] if scanning or output_on else ["!disabled"])
        diagnostics.show(findings, ("RDM discovery running…" if scanning else
                                    "Turn Output off to run an RDM check (RDM and output never share a port) · "
                                    if output_on else "")
                         + (f"{len(findings)} finding{'s' if len(findings) != 1 else ''}"
                            + (f" · patch compared with RDM on {', '.join(f'U{u}' for u in sorted(scans))}"
                               if scans else " · patch and routes checked; run an RDM check to compare fixtures")))

        # interfaces and routes table: USB interfaces, network nodes, other sACN sources
        table.delete(*table.get_children())
        order = sorted(devices, key=lambda d: (d.unsupported, not d.present, not d.identified, d.port))
        for device in order:
            numbers = sorted(u for u, a in assignments.items() if a.key == device.key)
            identity = (" · ".join(part for part in (device.case_serial or device.usb_serial,
                                                     f"fw {device.firmware}" if device.firmware else "") if part)
                        or device.probe_note)
            route = (f"USB · {device.driver}" if device.driver else "—") if not device.unsupported else "—"
            link = (device.status_detail if device.unsupported else
                    (f"RDM {device.rdm.lower()}" + (f" · {device.rdm_scan}" if device.rdm_scan else "")))
            table.insert("", "end", iid=device.key, text=device.title,
                         values=(identity, ", ".join(f"U{u}" for u in numbers) or "—", route,
                                 comms_text(device, stats), link),
                         tags=(device.status,))
        for node in sorted(nodes, key=lambda n: (n.protocol, n.host)):
            numbers = sorted(u for u, a in assignments.items() if a.key == node.key)
            state = manager.node_state(node.key) if numbers else "Not checked"
            table.insert("", "end", iid=node.key, text=node.name or node.long_name or f"{node.protocol} node {node.host}",
                         values=(f"{node.host} · {node.source}", ", ".join(f"U{u}" for u in numbers) or "—",
                                 f"{node.protocol} unicast",
                                 ("Transmitting · " if output_on and numbers else "") + state,
                                 "Outputs " + (", ".join(f"U{u}" for u in node.universes) or "—")),
                         tags=(state,))
        for index, source in enumerate(manager.sacn_sources):
            table.insert("", "end", iid=f"sacn-source:{index}", text=source.name or "sACN source",
                         values=(f"{source.host} · {source.long_name}",
                                 ", ".join(f"U{u}" for u in source.universes[:8]) or "—", "Other sACN source",
                                 "Other source", "Another console sending sACN"), tags=("Other source",))
        if selected[0] not in by_key and not (selected[0] and table.exists(selected[0])):
            selected[0] = order[0].key if order else None
        if selected[0] and table.exists(selected[0]):
            table.selection_set(selected[0])
        set_options(advanced_summary, text=(
            f"Refresh 25 Hz · sACN priority 100, fixed source ID · Art-Net and sACN unicast only · automatic RDM on "
            f"new interfaces: {'on' if auto_rdm.get() else 'off'} (paused while output is on) · reconnect: "
            "blackout held"))
        stamp = time.strftime("%H:%M:%S")
        set_options(scan_note, text=(f"Scan error: {error}" if error else
                                  f"Automatic discovery every few seconds · last update {stamp}"))

        # routing table
        route_table.delete(*route_table.get_children())
        for universe in sorted(set(needed) | set(assignments)):
            assignment = assignments.get(universe)
            device = by_key.get(assignment.key) if assignment else None
            if assignment is not None and assignment.key.startswith("net:"):
                _net, protocol, host = assignment.key.split(":", 2)
                route_table.insert("", "end", values=(f"U{universe:02} · {patched.get(universe, 0)}", host, protocol,
                                                       "network", "Ready · unicast to this node"), tags=("ready",))
                continue
            if str(universe) in routes:
                state, tag = "Ready · routes come from this interface", "ready"
            elif universe in problems:
                state, tag = problems[universe], "problem"
            else:
                state, tag = "No interface or network node assigned", "problem"
            route_table.insert("", "end", values=(f"U{universe:02} · {patched.get(universe, 0)}",
                                                   device.title if device else "—",
                                                   assignments[universe].driver if universe in assignments else "—",
                                                   device.port if device else "—", state), tags=(tag,))
        draw_nodes(assignments)
        show_inspector(by_key.get(selected[0]), universe_of, stats)

    def show_inspector(device, universe_of, stats):
        if device is None:
            set_options(title, text="No interface selected")
            from usb_dmx_families import FAMILIES
            set_options(subtitle, text="Plug in a USB DMX interface. Recognised protocol families: "
                                    + ", ".join(family.name for family in FAMILIES) + ".")
            for value in fact_labels.values():
                set_options(value, text="—", foreground="")
            for button in buttons.values():
                button.state(["disabled"])
            set_options(driver_box, values=())
            driver_var.set("")
            rdm_table.delete(*rdm_table.get_children())
            set_options(rdm_status, text="Select an interface")
            set_options(hint, text="")
            return
        set_options(title, text=device.title)
        set_options(subtitle, text=f"{device.port} · {device.probe_note}")
        usb_id = f"{device.vid:04X}:{device.pid:04X}" if device.vid is not None and device.pid is not None else "—"
        values = {"Manufacturer": device.manufacturer or "—", "Model": device.model or "Not identified",
                  "Protocol family": device.family or "—",
                  "USB ID": usb_id, "USB serial": device.usb_serial or "—", "Case serial": device.case_serial or "—",
                  "Firmware": device.firmware or "—",
                  "Identity": "Verified" if device.identified else "Not verified",
                  "RDM": f"{device.rdm}\n{device.rdm_detail}" if device.rdm_detail else device.rdm,
                  "Communication": comms_text(device, stats) + (f"\n{device.status_detail}" if device.status_detail else "")}
        for name, value in values.items():
            color = ""
            if name == "Communication":
                color = STATUS_COLORS.get(device.status, "")
            elif name == "RDM":
                color = RDM_COLORS.get(device.rdm, MUTED)
            elif name == "Identity":
                color = GOOD if device.identified else WARN
            set_options(fact_labels[name], text=value, foreground=color)
        rdm_table.delete(*rdm_table.get_children())
        for index, responder in enumerate(device.rdm_responders):
            rdm_table.insert("", "end", iid=f"r{index}", text=responder["uid"],
                             values=(responder["manufacturer"],
                                     responder["model"] + (" · not seen in last scan" if responder.get("seen") is False
                                                           else ""),
                                     f"{responder['address']:03}" if responder["address"] else "—",
                                     responder["footprint"] or "—", responder["personality"], responder["software"]))
        set_options(rdm_status, text=device.rdm_scan or (
            "Discover the fixtures on this line with RDM" if device.rdm == "Supported"
            else f"RDM discovery: {device.rdm.lower()}" + (f" ({device.rdm_detail})" if device.rdm_detail else "")))
        set_options(driver_box, values=device.drivers or ("No supported driver",))
        driver_var.set(device.driver or ("No supported driver" if not device.drivers else device.drivers[0]))
        number = universe_of.get(device.key)
        if number is not None and page.focus_get() is None:
            universe_var.set(str(number))
        ready = device.identified and bool(device.drivers) and device.present
        for label, enabled in (("Assign universe", ready), ("Clear", number is not None),
                               ("Connect", device.present and device.identified and device.status not in (CONNECTED, IN_OUTPUT)),
                               ("Disconnect", device.status == CONNECTED),
                               ("Probe identity", device.present and not device.identified and not device.auto_probe),
                               ("Discover RDM devices", device.present and device.rdm == "Supported"
                                and device.status != IN_OUTPUT and not device.rdm_scan.endswith("…")),
                               ("Import into patch…", bool(device.rdm_responders))):
            buttons[label].state(["!disabled"] if enabled else ["disabled"])
        if not device.present:
            set_options(hint, text="Unplugged. Plug it back in: the assignment follows the case serial to any port.")
        elif not device.identified:
            set_options(hint, text="Identity not verified. Only interfaces that report their serial and firmware "
                                "can be assigned.")
        elif not device.drivers:
            set_options(hint, text="Identified, but this build has no validated driver for it.")
        elif number is None:
            set_options(hint, text=f"Driver {device.driver} was selected automatically"
                                f"{'' if device.driver_auto else ' (changed by operator)'}. Choose a universe and "
                                "assign: Installation Output uses the identity this interface reported, "
                                "so nothing needs to be typed or imported.")
        else:
            set_options(hint, text=f"Assigned to universe {number:02}. Output stays disarmed until you arm it in "
                                "Installation Output.")

    def select(_event=None):
        chosen = table.selection()
        if chosen and chosen[0] != selected[0]:
            selected[0] = chosen[0]
            number = manager.universe_of(chosen[0])
            universe_var.set(str(number) if number else universe_var.get())
            refresh(force=True)

    table.bind("<<TreeviewSelect>>", select)

    def tick():
        try:
            visible = table.winfo_viewable()
        except tk.TclError:
            return
        # Automatic RDM discovery runs once per interface, never alongside physical output.
        manager.auto_rdm = auto_rdm.get() and not (
            getattr(app, "installation_active", False) or getattr(app, "armed", False)
            or getattr(app, "bench_connected", False) or getattr(app, "commissioning_active", False))
        if visible or manager.connections or getattr(app, "installation_active", False):
            manager.tick()
        elif manager.last_scan is None:
            # Find and identify interfaces once at launch, so Output and the footer know the saved
            # route without the operator opening this page. Identification only queries the USB
            # interface itself; nothing is sent on the DMX line and no RDM runs.
            manager.last_scan = manager.clock()
            manager.request_scan()
        if visible:
            refresh()
            try:
                monitor.update()
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                set_options(monitor.stats, text=f"Monitor paused: {exc}")
        page.after(400 if visible else 2000, tick)

    # Responsive layout: side by side on wide windows, stacked below 1250 px so every
    # control stays reachable without horizontal scrolling (down to 800 x 600).
    layout_mode = [None]

    def relayout(_event=None):
        try:
            width = page.master.winfo_width() if page.master.winfo_width() > 1 else page.winfo_width()
        except tk.TclError:
            return
        mode = ("wide" if width >= 1250 else "medium" if width >= 900 else "narrow")
        if mode == layout_mode[0]:
            return
        layout_mode[0] = mode
        stacked = mode != "wide"
        devices_box.pack_forget()
        inspector.pack_forget()
        rdm_box.pack_forget()
        if stacked:
            devices_box.pack(side="top", fill="both", expand=True)
            rdm_box.pack(side="top", fill="x")
            inspector.pack(side="top", fill="x", pady=(8, 0))
        else:
            devices_box.pack(side="left", fill="both", expand=True)
            inspector.pack(side="right", fill="y", padx=(8, 0))
            rdm_box.pack(side="left", fill="both", expand=True)
        routing.pack_forget()
        tools.pack_forget()
        if stacked:
            routing.pack(side="top", fill="both", expand=True)
            tools.pack(side="top", fill="x", pady=(8, 0))
        else:
            tools.pack(side="right", fill="y", padx=(8, 0))
            routing.pack(side="left", fill="both", expand=True)
        all_columns = [c[0] for c in columns]
        table.configure(displaycolumns=all_columns if not stacked else
                        [c for c in all_columns if c != "link"]
                        if mode == "medium" else ["universe", "comms"])
        diagnostics.frame.pack_forget()
        if stacked:
            diagnostics.frame.pack(in_=middle, side="bottom", fill="x", pady=(8, 0))
        else:
            diagnostics.frame.pack(in_=middle, side="right", fill="both", padx=(8, 0))
        compact = {"#0": 165, "identity": 130, "universe": 60, "route": 110, "comms": 150, "link": 120}
        table.column("#0", width=compact["#0"] if stacked else 170)
        for key, _label, wide in columns:
            table.column(key, width=compact.get(key, wide) if stacked else wide)
        for key, narrow_width, wide in (("fixtures", 96, 120), ("interface", 160, 200), ("driver", 110, 130),
                                        ("port", 58, 70), ("state", 220, 300)):
            route_table.column(key, width=narrow_width if stacked else wide)
        actions.pack_forget()
        if stacked:
            actions.pack(in_=titles, anchor="w", pady=(6, 0))
        else:
            actions.pack(in_=header, side="right", anchor="s")
        intro.configure(wraplength=0 if not stacked else max(300, width - 80))
        per_row = 4 if mode == "wide" else 2
        for index, name in enumerate(cards):
            card = cards[name][0].master
            card.grid_configure(row=index // per_row, column=index % per_row,
                                padx=(0 if index % per_row == 0 else 6, 0), pady=(0, 6 if per_row == 2 else 0))
        for column in range(4):
            cards_row.columnconfigure(column, weight=1 if column < per_row else 0,
                                      uniform="hw cards" if column < per_row else "")
        wrap = 290 if not stacked else max(300, min(900, width - 80))
        advanced_summary.configure(wraplength=max(300, width - 420))
        monitor.stats.configure(wraplength=max(400, width - 120))
        for label in (title, subtitle, hint):
            label.configure(wraplength=wrap)

    page.master.bind("<Configure>", relayout, add="+")
    page.bind("<Map>", relayout, add="+")

    def shown(_event=None):
        # Opened: draw the current show at once instead of waiting for the next slow tick.
        refresh(force=True)
        try:
            monitor.update(force=True)
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
    page.bind("<Map>", shown, add="+")
    ancestor = page.master
    while ancestor is not None and not isinstance(ancestor, ttk.Notebook):
        ancestor = ancestor.master
    if ancestor is not None:
        # A notebook tab switch does not send <Map> to widgets inside a scrolled page.
        ancestor.bind("<<NotebookTabChanged>>",
                      lambda _e: page.after(60, lambda: shown() if table.winfo_viewable() else None), add="+")

    build_bench_tools(tools, app, manager, selected_device)
    app.r.bind("<Destroy>", lambda e: manager.close() if e.widget is app.r else None, add="+")
    refresh(force=True)
    tick()
    return manager


_CATALOG = [None]


def diagnostics_catalog():
    """Fixture profiles for RDM identity matching, loaded once (the library is not re-read each refresh)."""
    if _CATALOG[0] is None:
        try:
            from fixture_catalog import load_catalog
            _CATALOG[0], _problems = load_catalog(include_library=False)
        except (OSError, ValueError, ImportError):
            _CATALOG[0] = []
    return _CATALOG[0]


def time_stamp_name():
    import time as _time
    return _time.strftime("pulse-hardware-report-%Y%m%d-%H%M%S.json")


def build_bench_tools(tools, app, manager, selected_device):
    """Diagnostics, commissioning, accounts and the isolated dimmer-only bench."""
    from bench_output import BenchSession
    session = [None]
    last_bench = [None]
    app.bench_connected = False

    def bench_diagnostics():
        active = session[0]
        if active is None:
            return last_bench[0]
        return {"source": "Isolated USB bench host writes; receiver timing unverified",
                "connected": True, **active.controller.transport.diagnostics()}

    def diagnostics_center():
        from hardware_diagnostics import open_diagnostics
        return open_diagnostics(app, bench_diagnostics)

    def commissioning():
        from commissioning_workspace import open_commissioning
        open_commissioning(app)

    def export_report():
        import json
        from tkinter import filedialog
        report = manager.report()
        session = getattr(app, "installation_session", None)
        if getattr(app, "installation_active", False) and session is not None:
            report["output_diagnostics"] = {str(u): w.diagnostics() for u, w in getattr(session, "usb", {}).items()}
        bench = bench_diagnostics()
        if bench:
            report["bench_diagnostics"] = bench
        path = filedialog.asksaveasfilename(parent=app.r, title="Export hardware report", defaultextension=".json",
                                            initialfile=time_stamp_name(), filetypes=(("JSON", "*.json"),))
        if path:
            try:
                with open(path, "w", encoding="utf-8") as target:
                    json.dump(report, target, indent=2, default=str)
            except OSError as exc:
                messagebox.showerror("Export hardware report", str(exc), parent=app.r)

    def acceptance():
        from acceptance_workspace import open_acceptance
        open_acceptance(app, manager)

    for label, command in (("Supervised acceptance session…", acceptance),
                           ("Export hardware report…", export_report),
                           ("Open Hardware Diagnostics Center", diagnostics_center),
                           ("Hardware Commissioning", commissioning),
                           ("Local operator accounts", app.operator_accounts)):
        ttk.Button(tools, text=label, style="Compact.TButton", command=command).pack(fill="x", pady=1)
    ttk.Label(tools, text="Isolated dimmer bench (single-channel dimmers only)",
              style="Section.TLabel").pack(anchor="w", pady=(8, 0))
    output_status = ttk.Label(tools, text="USB bench output disconnected", style="Muted.TLabel", wraplength=290)
    output_status.pack(anchor="w")

    def blackout_bench():
        if session[0] is not None:
            session[0].blackout()
    app.blackout_bench = blackout_bench

    def disconnect(*, update_status=True, reason=None):
        old, session[0] = session[0], None
        status_text = reason or "USB bench output disconnected"
        if old:
            try:
                old.close()
            except Exception as exc:
                if not update_status:
                    raise
                status_text = (status_text + " | " if reason else "") + "Disconnect fault: " + str(exc)
            last_bench[0] = {"source": "Previous isolated USB bench host writes; receiver timing unverified",
                             "connected": False, "status": status_text, **old.controller.transport.diagnostics()}
        if update_status:
            output_status.configure(text=status_text)
        app.bench_connected = False
        if old and update_status:
            app.set_black(True)

    def connect():
        if getattr(app, "installation_active", False):
            messagebox.showerror("USB bench", "Disarm installation output first.", parent=app.r)
            return
        if getattr(app, "commissioning_active", False):
            messagebox.showerror("USB bench", "Close the engineering session first.", parent=app.r)
            return
        if session[0]:
            return
        if not app.command_allowed("hardware"):
            return
        if app.external_preview_active():
            messagebox.showerror("USB bench", "Stop external preview controls before connecting the bench.",
                                 parent=app.r)
            return
        port = None
        candidate = None
        try:
            if not app.patch.blackout:
                raise ValueError("Enable preview blackout before connecting")
            device = selected_device()
            if device is None or not device.present:
                raise ValueError("Select a plugged-in interface in the table.")
            if not device.identified or not device.drivers:
                raise ValueError("The selected interface has no verified identity and supported driver.")
            from usb_dmx_families import family_named
            family = family_named(device.family)
            if family is None or not family.widget_dmx:
                raise ValueError("The isolated bench needs an interface that takes widget DMX packets.")
            universe = manager.universe_of(device.key) or 1
            BenchSession.verify_patch(app.patch, universe)
            if not messagebox.askyesno(
                    "Isolated bench only",
                    f"Interface: {device.title} · {device.port} · serial {device.case_serial}\n\n"
                    "Confirm only an isolated analyzer or verified single-channel dimmer is attached.",
                    parent=app.r):
                return
            manager.release_for_output({device.port})
            from usb_dmx import open_serial
            port = open_serial(device.port)
            candidate = BenchSession(app.patch, port, universe)
            candidate.start(bench_confirmed=True)
            session[0] = candidate
            last_bench[0] = None
            app.bench_connected = True
            output_status.configure(text=f"USB bench armed on universe {universe} — unverified hardware")
        except Exception as exc:
            fault = str(exc)
            try:
                if candidate is not None:
                    candidate.close()
                elif port is not None:
                    port.close()
            except Exception as close_error:
                fault += " | " + str(close_error)
            session[0] = None
            app.bench_connected = False
            messagebox.showerror("USB bench", fault, parent=app.r)

    def output_tick():
        if session[0]:
            if not app.command_allowed("hardware", notify=False, audit=False):
                disconnect(reason="Output stopped: operator session locked or expired")
                app.r.after(40, output_tick)
                return
            try:
                session[0].submit(app.patch, app.master.get())
            except Exception as exc:
                disconnect(reason="Output stopped: " + str(exc))
        app.r.after(40, output_tick)

    def enable_test_levels():
        if session[0] is not None and app.command_allowed("hardware") and messagebox.askyesno(
                "Enable isolated test levels",
                "Confirm the isolated dimmer rig is clear and its test levels may become visible.", parent=app.r):
            app.set_black(False, bench_confirmed=True)

    for label, command in (("Connect isolated USB bench", connect), ("Enable isolated test levels", enable_test_levels),
                           ("Blackout USB bench", lambda: app.set_black(True)), ("Disconnect USB", disconnect)):
        ttk.Button(tools, text=label, style="Compact.TButton", command=command).pack(fill="x", pady=1)
    app.r.bind("<Destroy>", lambda e: disconnect(update_status=False) if e.widget is app.r else None, add="+")
    output_tick()
