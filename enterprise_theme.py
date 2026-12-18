"""Enterprise workspace chrome for the existing Tk console."""
import time
import sys
import tkinter as tk
from tkinter import ttk
from window_layout import fit_window, window_dpi, work_area
from operator_preferences import save_preferences

BACKGROUND, PANEL, CONTROL = "#0a1119", "#0d1823", "#102131"
TEXT, SUBTLE, ACCENT = "#edf6fd", "#a1b4c6", "#55ebf0"

def configure_console_styles(root):
    """Apply shared native control styling across the console and its dialogs."""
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
    style.configure("Metric.TLabel", foreground=ACCENT, font=("Segoe UI", 18, "bold"))
    style.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor="#1a2a3a",
                    lightcolor=ACCENT, darkcolor=ACCENT, bordercolor="#1a2a3a", thickness=8)
    for tone, (fg, bg) in {"Live": ("#5de1a0", "#123a2a"), "Armed": ("#e9ba73", "#3a2c14"),
                           "Fault": ("#ff8a9a", "#45161f"), "Off": ("#a1b4c6", "#1a2836")}.items():
        style.configure(f"Badge.{tone}.TLabel", foreground=fg, background=bg, font=("Segoe UI", 9, "bold"))
        style.configure(f"Dot.{tone}.TLabel", foreground=fg, font=("Segoe UI", 9))
    style.configure("Crumb.TLabel", foreground=ACCENT, font=("Segoe UI", 8, "bold"))
    style.configure("PageTitle.TLabel", foreground=TEXT, font=("Segoe UI", 20, "bold"))
    style.configure("CardTitle.TLabel", foreground=TEXT, font=("Segoe UI", 18, "bold"))
    style.configure("Big.Go.TButton", font=("Segoe UI", 12, "bold"), padding=(10, 14),
                    background="#4fdbe3", foreground="#04222a")
    style.map("Big.Go.TButton", background=[("active", ACCENT), ("disabled", "#20414a")])
    style.configure("Status.TLabel", foreground="#e9ba73")
    style.configure("Treeview", background=BACKGROUND, fieldbackground=BACKGROUND, rowheight=24)
    style.map("Treeview", background=[("selected", "#245756")])
    style.configure("Treeview.Heading", background=CONTROL, foreground=SUBTLE,
                    bordercolor=PANEL, font=("Segoe UI", 9, "bold"), padding=(6, 4))
    style.map("Treeview.Heading", background=[("active", "#35536c")])
    style.configure("Active.Compact.TButton", background="#245756", foreground="#c8f5eb")
    style.map("Active.Compact.TButton", background=[("active", "#316764")])
    for name in ("Library.Compact.TButton", "Library.Active.Compact.TButton"):
        style.configure(name, anchor="w")
    style.configure("Footprint.TLabel", background="#163a44", foreground="#5ee0e6",
                    font=("Segoe UI", 9, "bold"), padding=(8, 5))
    style.configure("Mode.TLabel", background=CONTROL, foreground=TEXT)
    for field in ("TEntry", "TSpinbox", "TCombobox"):
        # The arrow buttons inherit light/dark bevel colours from clam, which drew
        # them as bright empty boxes on the dark theme. Match them to the field.
        style.configure(field, padding=(6, 4), insertcolor=TEXT, arrowsize=12,
                        background=CONTROL, arrowcolor=SUBTLE, lightcolor=CONTROL,
                        darkcolor=CONTROL, bordercolor=BACKGROUND)
        style.map(field, bordercolor=[("focus", ACCENT), ("!focus", BACKGROUND)],
                  background=[("active", "#35536c"), ("!active", CONTROL)],
                  arrowcolor=[("disabled", "#4b5d6e"), ("active", TEXT)])
    for orientation in ("Horizontal", "Vertical"):
        style.configure(f"{orientation}.TScale", background="#3a6f80", troughcolor="#1a2a3a",
                        lightcolor="#3a6f80", darkcolor="#3a6f80", bordercolor="#1a2a3a",
                        gripcount=0, sliderlength=16, arrowsize=14)
        style.map(f"{orientation}.TScale", background=[("active", ACCENT)])
    style.configure("TNotebook", background=BACKGROUND, bordercolor=CONTROL)
    style.configure("TNotebook.Tab", background=CONTROL, foreground=SUBTLE, padding=(10, 5))
    style.map("TNotebook.Tab", background=[("selected", PANEL)],
              foreground=[("selected", ACCENT), ("active", TEXT)])
    style.configure("TLabelframe", bordercolor=CONTROL, lightcolor=CONTROL, darkcolor=CONTROL)
    style.configure("TLabelframe.Label", foreground=ACCENT, font=("Segoe UI", 9, "bold"))
    for orientation in ("Horizontal", "Vertical"):
        style.configure(f"{orientation}.TScrollbar", background=CONTROL, troughcolor=BACKGROUND,
                        bordercolor=PANEL, lightcolor=CONTROL, darkcolor=CONTROL, arrowsize=11)
        style.map(f"{orientation}.TScrollbar", background=[("active", "#35536c")])
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", "#245756")
    root.option_add("*TCombobox*Listbox.selectForeground", TEXT)
    from depth_theme import apply_depth
    apply_depth(root, style, panel=PANEL, background=BACKGROUND, control=CONTROL, accent=ACCENT)
    return style


def set_item_width(canvas,item,width):
    try:
        current=int(float(canvas.itemcget(item,"width") or 0))
    except ValueError:
        current=-1
    if current!=int(width):
        canvas.itemconfigure(item,width=width)


def set_scrollregion(canvas,region):
    if region is None:
        return
    wanted=" ".join(str(int(v)) for v in region)
    if str(canvas.cget("scrollregion"))!=wanted:
        canvas.configure(scrollregion=region)


def scroll_column(parent,side,width,*,allow_horizontal=False):
    shell=ttk.Frame(parent)
    shell.pack(side=side,fill="y",padx=4)
    canvas=tk.Canvas(shell,width=width,background=PANEL,highlightthickness=0)
    scrollbar=ttk.Scrollbar(shell,orient="vertical",command=canvas.yview)
    scrollbar.pack(side="right",fill="y")
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side="left",fill="both",expand=True)
    content=ttk.Frame(canvas)
    item=canvas.create_window(0,0,window=content,anchor="nw")
    horizontal=None
    if allow_horizontal:
        horizontal=ttk.Scrollbar(parent,orient="horizontal",command=canvas.xview)
        canvas.configure(xscrollcommand=horizontal.set)
    def resize(_event=None):
        # Every value is applied only when it changes: on macOS each configure repaints the page,
        # and resize events re-enter this handler.
        available=canvas.winfo_width()
        natural=content.winfo_reqwidth() if horizontal is not None else 0
        set_item_width(canvas,item,max(available,natural))
        set_scrollregion(canvas,canvas.bbox(item))
        if horizontal is not None:
            if natural>available:
                if not horizontal.winfo_manager():
                    horizontal.pack(side="bottom",fill="x",before=shell)
            else:
                if horizontal.winfo_manager():
                    horizontal.pack_forget()
                if canvas.xview()[0]!=0:
                    canvas.xview_moveto(0)
    canvas.bind("<Configure>",resize)
    content.bind("<Configure>",resize)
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


def redraw_scrolled(page, nudge=None):
    """Ask every scrolling canvas on a just-shown page to redraw at its current position.

    On macOS (Tk Aqua) the content embedded in a canvas on a newly selected tab could stay blank
    until the mouse moved over it (Shows and Fixtures on the Mac Mini). Scrolling to the same
    position is a no-op there, so each embedded window is also widened by one pixel and restored
    30 ms later: a real geometry change, which makes Tk lay out and repaint the page."""
    if nudge is None:
        nudge = sys.platform == "darwin"
    try:
        stack=[page]
        while stack:
            widget=stack.pop()
            if isinstance(widget,tk.Canvas) and widget.cget("yscrollcommand"):
                widget.yview_moveto(widget.yview()[0])
                if nudge:
                    _nudge(widget)
                widget.update_idletasks()
            stack.extend(widget.winfo_children())
    except tk.TclError:
        pass


def _nudge(canvas):
    for item in canvas.find_withtag("all"):
        if canvas.type(item)!="window":
            continue
        width=canvas.itemcget(item,"width")
        try:
            width=int(float(width))
        except ValueError:
            continue
        if width<2:
            continue
        canvas.itemconfigure(item,width=width+1)

        def restore(item=item,width=width):
            try:
                if int(float(canvas.itemcget(item,"width")))==width+1:
                    canvas.itemconfigure(item,width=width)
            except (tk.TclError,ValueError):
                pass
        canvas.after(30,restore)


def scroll_workspace(tabs,caption):
    page=ttk.Frame(tabs,padding=8)
    tabs.add(page,text=caption)
    shell,content=scroll_column(page,"top",1,allow_horizontal=True)
    shell.pack_configure(fill="both",expand=True)
    return content


def workspace_header(parent, crumb, title, subtitle):
    """Figma workspace heading: breadcrumb, large title, subtitle and a right-hand action area."""
    header = ttk.Frame(parent, padding=(8, 4, 8, 8))
    header.pack(fill="x")
    text = ttk.Frame(header)
    text.pack(side="left", fill="x", expand=True)
    ttk.Label(text, text=crumb.upper(), style="Crumb.TLabel").pack(anchor="w")
    ttk.Label(text, text=title, style="PageTitle.TLabel").pack(anchor="w")
    ttk.Label(text, text=subtitle, style="Muted.TLabel").pack(anchor="w")
    actions = ttk.Frame(header)
    actions.pack(side="right", anchor="s")
    return actions


def horizontal_strip(parent):
    shell=ttk.Frame(parent)
    canvas=tk.Canvas(shell,background=PANEL,highlightthickness=0,height=1,width=1)
    scroll=ttk.Scrollbar(shell,orient="horizontal",command=canvas.xview)
    canvas.configure(xscrollcommand=scroll.set)
    canvas.pack(fill="both",expand=True)
    content=ttk.Frame(canvas)
    item=canvas.create_window(0,0,window=content,anchor="nw")
    def layout(_event=None):
        natural=content.winfo_reqwidth()
        width=max(natural,canvas.winfo_width())
        height=content.winfo_reqheight()
        set_item_width(canvas,item,width)
        if str(canvas.cget("height"))!=str(height):
            canvas.configure(height=height)
        set_scrollregion(canvas,(0,0,width,height))
        if natural>canvas.winfo_width():
            if not scroll.winfo_manager():
                scroll.pack(fill="x")
        else:
            if scroll.winfo_manager():
                scroll.pack_forget()
            if canvas.xview()[0]!=0:
                canvas.xview_moveto(0)
    content.bind("<Configure>",layout)
    canvas.bind("<Configure>",layout)
    return shell,content


def tooltip(button,text):
    tip=None
    pending=None
    def open_tip():
        nonlocal tip,pending
        pending=None
        tip=tk.Toplevel(button)
        tip.overrideredirect(True)
        ttk.Label(tip,text=text,padding=4).pack()
        tip.update_idletasks()
        left,top,right,bottom=work_area(button.winfo_toplevel())
        x=max(left,min(button.winfo_rootx(),right-tip.winfo_reqwidth()))
        y=max(top,min(button.winfo_rooty()+button.winfo_height(),bottom-tip.winfo_reqheight()))
        tip.geometry(f"+{max(0,x)}+{max(0,y)}")
    def enter(_event):
        nonlocal pending
        pending=button.after(500,open_tip)
    def leave(_event):
        nonlocal pending,tip
        if pending is not None:
            button.after_cancel(pending)
            pending=None
        if tip is not None:
            tip.destroy()
            tip=None
    button.bind("<Enter>",enter,add="+")
    button.bind("<Leave>",leave,add="+")
    button.bind("<Destroy>",leave,add="+")


def install_chrome(app, tabs, programmer, collapse):
    root = app.r
    root.configure(background=BACKGROUND)
    root.minsize(480,320)
    fit_window(root,app.operator_preferences.get("window"))
    native_scale=float(root.tk.call("tk","scaling"))
    dpi=window_dpi(root)
    scale_pct=tk.IntVar(value=app.operator_preferences.get("ui_scale",100))
    root.tk.call("tk","scaling",native_scale*scale_pct.get()/100)
    last_window=app.operator_preferences.get("window")
    def remember(event):
        nonlocal last_window,native_scale,dpi
        if event.widget is root and root.state()=="normal" and not root.attributes("-fullscreen"):
            last_window=(root.winfo_width(),root.winfo_height(),root.winfo_x(),root.winfo_y())
            changed=window_dpi(root)
            if changed and dpi and changed!=dpi:
                native_scale*=changed/dpi
                dpi=changed
                root.tk.call("tk","scaling",native_scale*scale_pct.get()/100)
    def close():
        try:
            if last_window and min(last_window[:2])>=240:
                save_preferences({**app.operator_preferences,"window":last_window})
        except OSError:
            pass
        saver=getattr(app,"save_unsaved_session",None)
        if saver is not None:
            saver()                      # an unsaved show survives quitting (offered at next start)
        live=getattr(app,"live_output",None)
        if live is not None and live.running:
            live.stop("Pulse closed")    # home frame, then the interface is released
        app.quit()
    root.bind("<Configure>",remember,add="+")
    root.protocol("WM_DELETE_WINDOW",close)
    if root.tk.call("tk","windowingsystem")=="aqua":
        root.createcommand("tk::mac::Quit",close)          # Cmd-Q and the app menu go through close() too
    app.legacy_header.pack_forget()
    style = configure_console_styles(root)
    style.layout("Workspace.TNotebook.Tab", [])
    tabs.configure(style="Workspace.TNotebook")
    tabs.pack_configure(padx=10, pady=(3, 4))
    def theme_scales(widget):
        for child in widget.winfo_children():
            if child.winfo_class()=="Scale":
                # Classic Tk paints the slider in the background colour, so the trough is
                # lighter than the panel and the slider is raised, which keeps it visible.
                child.configure(background=PANEL,foreground=TEXT,troughcolor="#2a4157",
                                activebackground=ACCENT,highlightthickness=0,borderwidth=1,
                                sliderrelief="raised",sliderlength=16,width=10)
            theme_scales(child)
    theme_scales(tabs)

    # Figma platform bar: brand mark on the left, live-output badge on the right.
    header = ttk.Frame(root, padding=(10, 6))
    header.pack(fill="x", before=tabs)
    brand = ttk.Frame(header)
    brand.pack(side="left", padx=(6, 0))
    mark = tk.Canvas(brand, width=38, height=32, background=BACKGROUND, highlightthickness=0)
    from depth_theme import bevel_canvas_box
    bevel_canvas_box(mark, 1, 1, 37, 31, "#14323f", outline="#2a6a74")
    mark.create_line(7, 17, 13, 17, 16, 9, 21, 25, 24, 14, 26, 17, 31, 17, fill=ACCENT, width=2)
    mark.pack(side="left", padx=(0, 8))
    names_box = ttk.Frame(brand)
    names_box.pack(side="left")
    ttk.Label(names_box, text="PULSE LIGHTING", style="Header.TLabel").pack(anchor="w")
    ttk.Label(names_box, text="E N T E R P R I S E", style="Crumb.TLabel").pack(anchor="w")
    output_badge = ttk.Label(header, style="Badge.Off.TLabel", padding=(12, 6))
    output_badge.pack(side="right", padx=6)

    transport = ttk.Frame(root, padding=(10, 4))
    transport.pack(fill="x", before=tabs)
    show_pill = ttk.Button(transport, textvariable=app.show_name, style="Compact.TButton",
                           command=lambda: app.select_workspace("Show Manager", "Shows"))
    show_pill.pack(side="left")
    cue_status = ttk.Button(transport, style="Active.Compact.TButton", width=22,
                            command=lambda: app.select_workspace("Show Control"))
    cue_status.pack(side="left", padx=6)

    # The legacy status line only repeats the output state, which the badge and status bar show.
    for child in root.winfo_children():
        if isinstance(child, ttk.Label) and str(child.cget("textvariable")) == str(app.status):
            child.pack_forget()
    # Figma engine status bar: dotted segments separated by thin rules, all from live state.
    footer = ttk.Frame(root, padding=(12, 5))
    footer.pack(side="bottom", fill="x", before=tabs)
    status_segments = {}
    for index, key in enumerate(("engine", "output", "routes", "universes", "fixtures", "preview")):
        if index:
            ttk.Separator(footer, orient="vertical").pack(side="left", fill="y", padx=10, pady=2)
        segment = ttk.Frame(footer)
        segment.pack(side="left")
        dot = ttk.Label(segment, text="●", style="Dot.Off.TLabel")
        dot.pack(side="left", padx=(0, 5))
        text = ttk.Label(segment, style="Muted.TLabel")
        text.pack(side="left")
        status_segments[key] = (dot, text)
    session_status = ttk.Label(footer, style="Muted.TLabel")
    session_status.pack(side="right")
    app.output_badge, app.status_segments = output_badge, status_segments

    next_cue = app.go_next_cue
    stop_playback = app.stop_playback

    # Output and blackout, the two controls an operator needs: Output starts the interfaces with an
    # automatic setup (no prompts); Blackout toggles; Esc always blacks out.
    from quick_output import LiveOutput, SIGN_IN_MESSAGE
    app.live_output = LiveOutput(app)

    def toggle_output():
        live = app.live_output
        if live.running or getattr(live, "waiting", False):
            live.stop()                 # turning output off (or ending a reconnect wait) never needs a sign-in
        elif not live.start() and live.needs_sign_in and hasattr(app, "sign_in"):
            app.sign_in(on_success=toggle_output, reason="Output needs an account that can control hardware.")
        elif live.pending_holds and not live.running:
            from quick_output import ask_service_holds
            app.service_hold_window = ask_service_holds(
                app, live.pending_holds, on_saved=lambda: (live.start(), paint_output()), parent=root)
        paint_output()

    def toggle_blackout():
        app.set_black(not app.patch.blackout)
        paint_output()

    blackout_button = ttk.Button(transport, text="BLACKOUT", style="Blackout.TButton", command=toggle_blackout)
    blackout_button.pack(side="right")
    output_button = ttk.Button(transport, text="Output: OFF", style="Compact.TButton", command=toggle_output)
    output_button.pack(side="right", padx=(0, 6))
    output_message = ttk.Label(transport, style="Muted.TLabel", width=46, anchor="e")
    output_message.pack(side="right", padx=(0, 8))

    def paint_output():
        live = app.live_output
        try:
            if not live.running and live.message == SIGN_IN_MESSAGE and getattr(app, "operators", None) \
                    and app.operators.signed_in:
                live.message = "Output off"     # the operator has signed in since
            waiting = getattr(live, "waiting", False)
            state = (live.running, waiting, app.patch.blackout, live.message)
            if state == getattr(app, "_painted_output", None):
                return                  # unchanged: no configure (each one repaints on macOS)
            app._painted_output = state
            output_button.configure(text="Output: ON" if live.running else
                                    "Output: RECONNECTING" if waiting else "Output: OFF",
                                    style="Active.Compact.TButton" if live.running else "Compact.TButton")
            blackout_button.configure(text="BLACKOUT ON · release" if app.patch.blackout else "BLACKOUT")
            text = live.message
            output_message.configure(text=text if len(text) <= 46 else text[:45] + "…")
            app.output_message_full = text
        except tk.TclError:
            return

    def output_loop():
        paint_output()
        try:
            root.after(500, output_loop)
        except tk.TclError:
            pass
    output_loop()
    app.toggle_output, app.toggle_blackout = toggle_output, toggle_blackout
    app.output_button, app.blackout_button = output_button, blackout_button
    ttk.Spinbox(transport, from_=0, to=100, textvariable=app.master, width=4,
                state="readonly").pack(side="right", padx=4)
    ttk.Label(transport, text="Master", style="Muted.TLabel").pack(side="right")
    ttk.Button(transport, text="Next cue", style="Go.TButton", command=next_cue).pack(side="left", padx=2)
    ttk.Button(transport, text="Stop playback", command=stop_playback).pack(side="left", padx=2)
    ttk.Button(transport, text="Pause / resume", command=app.hold_cue).pack(side="left", padx=2)

    settings = scroll_workspace(tabs,"Settings")
    ttk.Label(settings, text="Preview settings", style="Header.TLabel").pack(anchor="w")
    ttk.Label(settings, text="Stage refresh rate").pack(anchor="w", pady=(8, 0))
    ttk.Combobox(settings, textvariable=app.stage_fps, values=["Adaptive", "10", "20", "30"],
                 state="readonly", width=10).pack(anchor="w")
    ttk.Label(settings, text="Adaptive draws up to 15 FPS while the stage changes, checks 5 times a "
                             "second when it is still, and stops drawing while the window is minimised.",
              style="Muted.TLabel", wraplength=420).pack(anchor="w")
    ttk.Label(settings, text="3D renderer").pack(anchor="w", pady=(8, 0))
    ttk.Combobox(settings, textvariable=app.stage_renderer, values=["Auto", "GPU", "Vector"],
                 state="readonly", width=10).pack(anchor="w")
    renderer_status = ttk.Label(settings, style="Muted.TLabel", wraplength=420)
    renderer_status.pack(anchor="w")
    app.stage_renderer.trace_add("write", lambda *_: renderer_status.configure(text=app.gpu_status()))
    settings.after(1500, lambda: renderer_status.configure(text=app.gpu_status()))
    ttk.Checkbutton(settings, text="Stage grid", variable=app.stage_grid).pack(anchor="w")
    ttk.Checkbutton(settings, text="Snap fixture positions to grid", variable=app.stage_snap).pack(anchor="w")
    ttk.Checkbutton(settings, text="Animate slow strobe in preview", variable=app.animate_strobe).pack(anchor="w")
    ttk.Button(settings,text="Save operator preferences",command=app.save_operator_preferences).pack(anchor="w")
    scaling=ttk.Combobox(settings,textvariable=scale_pct,values=(80,90,100,110,125,150),
                         state="readonly",width=5)
    ttk.Label(settings,text="Interface scale (%) · reopen for all fonts").pack(anchor="w")
    scaling.pack(anchor="w")
    def apply_scale(_event):
        app.operator_preferences["ui_scale"]=scale_pct.get()
        root.tk.call("tk","scaling",native_scale*scale_pct.get()/100)
    scaling.bind("<<ComboboxSelected>>",apply_scale)
    window_buttons=ttk.Frame(settings)
    window_buttons.pack(anchor="w",pady=6)
    def fit():
        root.attributes("-fullscreen",False)
        root.state("normal")
        fit_window(root)
    def fullscreen(_event=None):
        root.attributes("-fullscreen",not bool(root.attributes("-fullscreen")))
    def maximize():
        try:
            root.state("zoomed")
        except tk.TclError:
            try:
                root.attributes("-zoomed",True)
            except tk.TclError:
                left,top,right,bottom=work_area(root)
                fit_window(root,(right-left,bottom-top,left,top))
    for index,(text,action) in enumerate((("Fit to Screen",fit),("Fullscreen",fullscreen),
                                         ("Maximize",maximize),("Restore",lambda:root.state("normal")))):
        ttk.Button(window_buttons,text=text,command=action).grid(row=index//2,column=index%2,sticky="ew")
    root.bind("<F11>",fullscreen,add="+")
    # Emergency stop from the keyboard, in every Pulse window: blackout, and an armed Installation
    # Output session is blacked out and closed (set_black). Never releases anything.
    root.bind_all("<Escape>",lambda _event: app.set_black(True),add="+")
    if hasattr(app,"undo_programming"):
        modifier="Command" if sys.platform=="darwin" else "Control"
        root.bind_all(f"<{modifier}-z>",app.undo_programming,add="+")
        root.bind_all(f"<{modifier}-Shift-Z>",app.redo_programming,add="+")
        root.bind_all(f"<{modifier}-y>",app.redo_programming,add="+")
        root.bind_all(f"<{modifier}-a>",app.select_all_fixtures,add="+")
    if hasattr(app,"operator_activity"):
        root.bind_all("<ButtonPress>",app.operator_activity,add="+")
        root.bind_all("<KeyPress>",app.operator_activity,add="+")

    from fixture_console import build_fixture_console
    fixture_page = scroll_workspace(tabs, "Fixtures")
    app.refresh_fixture_console = build_fixture_console(
        fixture_page, app, lambda: select("Patch", by_caption["Patch Manager"]))
    # Profile library and RDM import sit beside "+ Add fixture" in the page heading.
    fixture_header = fixture_page.fixture_console
    def open_library():
        from profile_dialogs import open_profile_library
        app.profile_library_dialog = open_profile_library(root, app)

    def import_rdm_fixtures():
        from rdm_import_workspace import open_rdm_import
        open_rdm_import(app)
    library_button = ttk.Button(fixture_header["header_actions"], text="Profile library…", command=open_library)
    library_button.pack(side="right", padx=(0, 6), after=fixture_header["add_button"])
    rdm_button = ttk.Button(fixture_header["header_actions"], text="Import RDM fixtures…",
                            command=import_rdm_fixtures)
    rdm_button.pack(side="right", padx=(0, 6), after=library_button)
    def test_fixtures():
        from quick_output import test_source
        from fixture_commissioning_workspace import open_fixture_commissioning
        try:
            source = test_source(app)
        except ValueError as exc:
            app.live_output.message = str(exc)
            return
        app.fixture_test_window = open_fixture_commissioning(app, source, parent=root)
    test_button = ttk.Button(fixture_header["header_actions"], text="Test fixtures…", command=test_fixtures)
    test_button.pack(side="right", padx=(0, 6), after=rdm_button)
    app.open_fixture_test = test_fixtures
    fixture_header["library_button"], fixture_header["rdm_button"] = library_button, rdm_button
    fixture_header["test_button"] = test_button

    from enterprise_dashboard import build_dashboard
    dashboard = scroll_workspace(tabs, "Dashboard")
    refresh_dashboard = build_dashboard(dashboard, app)
    from timeline_workspace import build_timeline
    build_timeline(scroll_workspace(tabs, "Timeline"), app)
    from show_control import build_show_control
    build_show_control(scroll_workspace(tabs, "Show Control"), app)
    root.bind("<F12>", lambda _event: app.open_stage_view())

    by_caption = {tabs.tab(tab, "text"): tab for tab in tabs.tabs()}
    menu = ttk.Frame(root, padding=(10, 4))
    menu.pack(fill="x", before=transport)
    names = [
        ("Dashboard", "Dashboard", "⌂"),
        ("Live", "Live Console", "▶"), ("Programmer", "Enterprise programmer", "⌘"),
        ("Patch", "Patch Manager", "#"), ("Fixtures", "Fixtures", "◈"),
        ("Scenes", "Scenes and Cues", "▣"), ("Effects", "Effects Engine", "✧"),
        ("Timeline", "Timeline", "▤"), ("Show Control", "Show Control", "▷"),
        ("Visualizer", "Enterprise programmer", "◇"),
        ("Shows", "Show Manager", "◉"), ("Settings", "Settings", "⚙"),
        ("Hardware", "Network Center", "◎"),
    ]
    buttons = {}
    compact_requested = tk.BooleanVar(value=app.operator_preferences.get("compact_navigation", False))

    def select(label, tab):
        dashboard = getattr(app, "reference_dashboard", None)
        if dashboard is not None:
            dashboard.place_forget()
        collapse(label == "Visualizer")
        tabs.select(tab)
        # macOS (Aqua) leaves a scrolled workspace blank after a tab switch until the next scroll or
        # pointer event (seen on the installed Mac build); re-scroll it in place to force the redraw.
        root.after_idle(lambda: redraw_scrolled(root.nametowidget(tab) if isinstance(tab, str) else tab))
        for name, button in buttons.items():
            button.configure(style="Active.Nav.TButton" if name == label else "Nav.TButton")

    app.select_workspace = lambda caption, label=None: select(label or caption, by_caption[caption])
    for index, (label, caption, glyph) in enumerate(names):
        button = ttk.Button(menu, text=label, command=lambda a=label, b=by_caption[caption]: select(a, b))
        button.grid(row=0, column=index, padx=1, pady=2, sticky="ew")
        menu.columnconfigure(index, weight=1)
        buttons[label] = button
        tooltip(button, label)
    app.nav_buttons = buttons

    ttk.Checkbutton(settings, text="Icon-only navigation", variable=compact_requested).pack(anchor="w")
    def adapt(_event=None):
        width = menu.winfo_width()
        compact = compact_requested.get() or width < 1150
        for name, _, glyph in names:
            label = glyph if compact else f"{glyph}  {name}" if width >= 1500 else name
            if buttons[name].cget("text") != label:
                buttons[name].configure(text=label)

    menu.bind("<Configure>",adapt)
    compact_requested.trace_add("write",lambda *_:app.operator_preferences.update(
        compact_navigation=compact_requested.get()))
    def reset():
        compact_requested.set(False)
        select("Programmer",programmer)
        fit()
    ttk.Button(settings,text="Reset Workspace Layout",command=reset).pack(anchor="w")

    def set_segment(key, tone, text):
        dot, label = status_segments[key]
        style = f"Dot.{tone}.TLabel"
        if dot.cget("style") != style:
            dot.configure(style=style)
        if label.cget("text") != text:
            label.configure(text=text)

    def update_status():
        if dashboard.winfo_ismapped():
            refresh_dashboard()
        state = app.output_caption()
        tone = ("Fault" if "FAULT" in state else "Live" if state == "OUTPUT ACTIVE"
                else "Armed" if "ARMED" in state and "DISARMED" not in state or "BENCH" in state
                or "COMMISSIONING" in state else "Off")
        badge = f"●  {'LIVE OUTPUT' if tone == 'Live' else state}"
        if output_badge.cget("text") != badge:
            output_badge.configure(text=badge, style=f"Badge.{tone}.TLabel")
        cue = f"Cue · {app.cue_names.get(app.active_cue, app.active_cue)}" if app.active_cue else "No active cue"
        if cue != cue_status.cget("text"):
            cue_status.configure(text=cue)
        counts = {}
        for fixture in app.patch.fixtures.values():
            counts[fixture.universe] = counts.get(fixture.universe, 0) + 1
        session = getattr(app, "installation_session", None)
        live = len(set(getattr(session, "last_written_frames", {})) & set(counts)) if session else 0
        protocols = " · ".join(getattr(session, "route_protocols", [])) if session else ""
        set_segment("engine", "Live", "Engine online")
        set_segment("output", tone, f"DMX · {state.title()}")
        hardware = getattr(app, "hardware", None)
        assigned = len(hardware.routes()[0]) if hardware is not None and not protocols else 0
        set_segment("routes", "Live" if protocols else "Off",
                    f"{protocols} · Active" if protocols else
                    f"{assigned} route{'s' if assigned != 1 else ''} assigned" if assigned else "No output routes")
        set_segment("universes", "Live" if live else "Off", f"Universes {live} / {len(counts)}")
        set_segment("fixtures", "Live" if counts else "Off", f"Fixtures {len(app.patch.fixtures)}")
        now=time.perf_counter()
        frames=sum(now-stamp<=1 for stamp in app.stage_frames)
        rate=f"Stage {frames} FPS" if frames>1 and (app.stage.winfo_ismapped() or dashboard.winfo_ismapped()) else ""
        if app.stage_rate.get()!=rate:
            app.stage_rate.set(rate)
        set_segment("preview", "Live" if rate else "Off", rate or "Preview idle")
        mode = "Simulation · no physical output" if app.patch.simulation_only and not session else "Physical output session"
        if session_status.cget("text") != mode:
            session_status.configure(text=mode)
        root.after(300, update_status)

    select("Programmer", programmer)
    update_status()
