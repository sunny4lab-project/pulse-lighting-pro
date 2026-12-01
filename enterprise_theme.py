"""Enterprise workspace chrome for the existing Tk console."""
import tkinter as tk
from tkinter import ttk

BACKGROUND, PANEL, CONTROL = "#090f17", "#192433", "#263648"
TEXT, SUBTLE, ACCENT = "#f1f6ff", "#9fb5cb", "#57d8c5"


def install_chrome(app, tabs, programmer, collapse):
    root = app.r
    root.configure(background=BACKGROUND)
    style = ttk.Style(root)
    style.configure(".", background=PANEL, foreground=TEXT, fieldbackground=CONTROL,
                    font=("Segoe UI", 10), bordercolor=BACKGROUND, troughcolor=BACKGROUND)
    style.configure("TButton", padding=(9, 5), background=CONTROL)
    style.map("TButton", background=[("active", "#35536c")])
    style.configure("Active.TButton", background="#245756", foreground="#c8f5eb")
    style.configure("Blackout.TButton", background="#a22940", foreground="#ffffff")
    style.map("Blackout.TButton", background=[("active", "#b73752")])
    style.configure("Header.TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI", 16, "bold"))
    style.configure("Accent.TLabel", foreground=ACCENT)
    style.configure("Status.TLabel", foreground="#e9ba73")
    style.configure("Treeview", background=BACKGROUND, fieldbackground=BACKGROUND, rowheight=24)
    style.map("Treeview", background=[("selected", "#245756")])
    style.layout("Workspace.TNotebook.Tab", [])
    tabs.configure(style="Workspace.TNotebook")
    tabs.pack_configure(padx=10, pady=(3, 4))

    header = ttk.Frame(root, padding=(10, 5))
    header.pack(fill="x", before=tabs)
    ttk.Label(header, text="PULSE", style="Header.TLabel").pack(side="left")
    ttk.Label(header, text="LIGHTING / ENTERPRISE", style="Accent.TLabel").pack(side="left", padx=9)
    output_status = ttk.Label(header, style="Status.TLabel")
    output_status.pack(side="right", padx=10)
    def blackout():
        app.blackout()
        app.set_black(True)

    ttk.Button(header, text="BLACKOUT", style="Blackout.TButton", command=blackout).pack(side="right")

    settings = ttk.Frame(tabs, padding=14)
    tabs.add(settings, text="Settings")
    ttk.Label(settings, text="Preview settings", style="Header.TLabel").pack(anchor="w")
    ttk.Label(settings, text="Stage refresh rate").pack(anchor="w", pady=(8, 0))
    ttk.Combobox(settings, textvariable=app.stage_fps, values=["10", "20", "30"],
                 state="readonly", width=8).pack(anchor="w")
    ttk.Checkbutton(settings, text="Stage grid", variable=app.stage_grid).pack(anchor="w")
    ttk.Checkbutton(settings, text="Snap fixture positions to grid", variable=app.stage_snap).pack(anchor="w")
    ttk.Checkbutton(settings, text="Animate slow strobe in preview", variable=app.animate_strobe).pack(anchor="w")

    by_caption = {tabs.tab(tab, "text"): tab for tab in tabs.tabs()}
    menu = ttk.Frame(root, padding=(10, 4))
    menu.pack(fill="x", before=tabs)
    names = [
        ("Live", "Live Console"), ("Programmer", "Enterprise programmer"),
        ("Patch", "Patch Manager"), ("Fixtures", "Fixture Intelligence"),
        ("Visualizer", "Enterprise programmer"), ("Timeline", "Scenes and Cues"),
        ("Director", "AI Director"), ("Network", "Network Center"), ("Settings", "Settings"),
        ("Effects", "Effects Engine"), ("Integrations", "Integrations"), ("Remote", "Remote Control"),
        ("Shows", "Show Manager"), ("Groups", "Individual / Groups"),
    ]
    buttons = {}
    active = None

    def select(label, tab):
        nonlocal active
        collapse(label == "Visualizer")
        tabs.select(tab)
        active = label
        for name, button in buttons.items():
            button.configure(style="Active.TButton" if name == active else "TButton")

    for index, (label, caption) in enumerate(names):
        if caption not in by_caption:
            continue
        button = ttk.Button(menu, text=label, command=lambda a=label, b=by_caption[caption]: select(a, b))
        button.grid(row=index // 7, column=index % 7, padx=2, pady=2, sticky="ew")
        menu.columnconfigure(index % 7, weight=1, uniform="controls")
        buttons[label] = button

    legacy = ttk.Menubutton(menu, text="Legacy")
    choices = tk.Menu(legacy, tearoff=False)
    for caption in ("Live control", "Fixture patch", "Output / integrations", "Fixture intelligence"):
        if caption in by_caption:
            choices.add_command(label=caption, command=lambda c=caption: select(c, by_caption[c]))
    legacy.configure(menu=choices)
    legacy.grid(row=0, rowspan=2, column=7, padx=(5, 0), sticky="ns")

    def update_status():
        if app.bench_connected:
            state = "USB BENCH CONNECTED"
        elif app.armed:
            state = "LEGACY OUTPUT ARMED"
        else:
            state = "SIMULATION  |  OUTPUT DISARMED"
        if output_status.cget("text") != state:
            output_status.configure(text=state)
        root.after(300, update_status)

    select("Programmer", programmer)
    update_status()
