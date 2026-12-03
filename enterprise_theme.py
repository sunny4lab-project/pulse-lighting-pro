"""Enterprise workspace chrome for the existing Tk console."""
import time
import tkinter as tk
from tkinter import ttk

BACKGROUND, PANEL, CONTROL = "#090f17", "#151e2a", "#263648"
TEXT, SUBTLE, ACCENT = "#f1f6ff", "#9fb5cb", "#57d8c5"

def scroll_column(parent,side,width):
    shell=ttk.Frame(parent)
    shell.pack(side=side,fill="y",padx=4)
    canvas=tk.Canvas(shell,width=width,background=PANEL,highlightthickness=0)
    scrollbar=ttk.Scrollbar(shell,orient="vertical",command=canvas.yview)
    scrollbar.pack(side="right",fill="y")
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side="left",fill="both",expand=True)
    content=ttk.Frame(canvas)
    item=canvas.create_window(0,0,window=content,anchor="nw")
    canvas.bind("<Configure>",lambda event:canvas.itemconfigure(item,width=event.width))
    content.bind("<Configure>",lambda _:canvas.configure(scrollregion=canvas.bbox(item)))
    def wheel(event):
        widget=event.widget
        if isinstance(widget,(ttk.Treeview,tk.Listbox,tk.Text,ttk.Spinbox,ttk.Combobox)):
            return
        while widget is not None and widget is not shell:
            widget=getattr(widget,"master",None)
        if widget is not shell or canvas.yview()==(0.0,1.0):
            return
        delta=getattr(event,"delta",0)
        step=-1 if event.num==4 or delta>0 else 1
        canvas.yview_scroll(step*max(1,abs(delta)//120),"units")
        return "break"
    root=shell.winfo_toplevel()
    for sequence in ("<MouseWheel>","<Button-4>","<Button-5>"):
        root.bind(sequence,wheel,add="+")
    return shell,content


def install_chrome(app, tabs, programmer, collapse):
    root = app.r
    root.configure(background=BACKGROUND)
    width=min(1536,root.winfo_screenwidth()-36)
    height=min(850,root.winfo_screenheight()-90)
    root.minsize(min(940,width),min(600,height))
    position="+12+8" if root.tk.call("tk","windowingsystem")=="win32" else ""
    root.geometry(f"{width}x{height}{position}")
    app.legacy_header.pack_forget()
    style = ttk.Style(root)
    style.configure(".", background=PANEL, foreground=TEXT, fieldbackground=CONTROL,
                    font=("Segoe UI", 10), bordercolor=BACKGROUND, troughcolor=BACKGROUND)
    style.configure("TButton", padding=(9, 5), background=CONTROL)
    style.configure("TButton",lightcolor=CONTROL,darkcolor=CONTROL,bordercolor=CONTROL)
    style.map("TButton", background=[("active", "#35536c")])
    style.map("TCombobox",fieldbackground=[("readonly",CONTROL)],foreground=[("readonly",TEXT)],
              selectbackground=[("readonly",CONTROL)],selectforeground=[("readonly",TEXT)])
    style.configure("Active.TButton", background="#245756", foreground="#c8f5eb")
    style.configure("Compact.TButton",padding=(4,2),font=("Segoe UI",8))
    style.configure("Nav.TButton",padding=(6,2),font=("Segoe UI",9))
    style.configure("Active.Nav.TButton",background="#245756",foreground="#c8f5eb")
    style.configure("Tile.TButton",padding=(1,1),font=("Segoe UI",7),anchor="w",background=CONTROL)
    style.configure("Selected.Tile.TButton",background="#245756",foreground="#c8f5eb")
    style.map("Selected.Tile.TButton",background=[("active","#316764")])
    style.configure("Go.TButton",background="#294f51",foreground="#c8f5eb",padding=(4,2),font=("Segoe UI",8,"bold"))
    style.map("Go.TButton",background=[("active","#386b67")])
    style.configure("Executor.TFrame",background="#202d3d")
    style.configure("Executor.TLabel",background="#202d3d",font=("Segoe UI",8))
    style.configure("Active.Executor.TLabel",background="#245756",foreground="#c8f5eb")
    style.configure("ExecutorIndex.TLabel",background="#202d3d",foreground=ACCENT,font=("Segoe UI",8,"bold"))
    style.configure("Section.TLabel",foreground=TEXT,font=("Segoe UI",9,"bold"))
    style.configure("Muted.TLabel",foreground=SUBTLE,font=("Segoe UI",8))
    style.configure("Monitor.Treeview",background="#202d3d",fieldbackground="#202d3d",rowheight=17)
    style.configure("Monitor.Horizontal.TProgressbar",background=ACCENT,troughcolor="#263648",bordercolor=PANEL)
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
    def theme_scales(widget):
        for child in widget.winfo_children():
            if child.winfo_class()=="Scale":
                child.configure(background=PANEL,foreground=TEXT,troughcolor=CONTROL,
                                activebackground="#477176",highlightthickness=0,borderwidth=1)
            theme_scales(child)
    theme_scales(tabs)

    header = ttk.Frame(root, padding=(10, 5))
    header.pack(fill="x", before=tabs)
    ttk.Button(header,text="Dashboard",command=app.open_dashboard).pack(side="right")
    ttk.Label(header, text="PULSE", style="Header.TLabel").pack(side="left")
    ttk.Label(header, text="LIGHTING / ENTERPRISE", style="Accent.TLabel").pack(side="left", padx=9)
    ttk.Label(header,textvariable=app.show_name,style="Muted.TLabel").pack(side="left",padx=12)
    output_status = ttk.Label(header, style="Status.TLabel")
    output_status.pack(side="right", padx=10)
    ttk.Label(header,textvariable=app.stage_rate,style="Accent.TLabel").pack(side="right",padx=5)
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
    ttk.Button(settings,text="Easy Mode · disarmed rehearsal",command=app.open_easy_mode).pack(anchor="w",pady=4)
    ttk.Button(settings,text="Save operator preferences",command=app.save_operator_preferences).pack(anchor="w")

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
    legacy_captions = ("Live control", "Fixture patch", "Output / integrations", "Fixture intelligence")

    def select(label, tab):
        collapse(label == "Visualizer")
        tabs.select(tab)
        if label in legacy_captions:
            app.legacy_header.pack(fill="x", before=menu)
        else:
            app.legacy_header.pack_forget()
        for name, button in buttons.items():
            button.configure(style="Active.Nav.TButton" if name == label else "Nav.TButton")

    for index, (label, caption) in enumerate(names):
        if caption not in by_caption:
            continue
        button = ttk.Button(menu, text=label, command=lambda a=label, b=by_caption[caption]: select(a, b))
        button.grid(row=index // 7, column=index % 7, padx=2, pady=2, sticky="ew")
        menu.columnconfigure(index % 7, weight=1, uniform="controls")
        buttons[label] = button

    legacy = ttk.Menubutton(menu, text="Legacy")
    choices = tk.Menu(legacy, tearoff=False)
    for caption in legacy_captions:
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
        now=time.perf_counter()
        frames=sum(now-stamp<=1 for stamp in app.stage_frames)
        rate=f"{frames} FPS / PREVIEW" if frames>1 and app.stage.winfo_ismapped() else "PREVIEW"
        if app.stage_rate.get()!=rate:
            app.stage_rate.set(rate)
        root.after(300, update_status)

    select("Programmer", programmer)
    update_status()
