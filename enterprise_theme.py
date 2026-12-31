"""Enterprise workspace chrome for the existing Tk console."""
import time
import sys
import tkinter as tk
import fluid_text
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
    style.configure("TButton", padding=(9, 5), background=CONTROL, width=-8)
    style.configure("TButton",lightcolor=CONTROL,darkcolor=CONTROL,bordercolor=CONTROL)
    style.map("TButton", background=[("active", "#35536c")])
    style.map("TCombobox",fieldbackground=[("readonly",CONTROL)],foreground=[("readonly",TEXT)],
              selectbackground=[("readonly",CONTROL)],selectforeground=[("readonly",TEXT)])
    style.configure("Active.TButton", background="#245756", foreground="#c8f5ec")
    style.configure("Compact.TButton",padding=(4,2),font=("Segoe UI",8))
    style.configure("Nav.TButton",padding=(6,2),font=("Segoe UI",9))
    style.configure("Active.Nav.TButton",background="#245756",foreground="#c8f5eb")
    style.configure("Tile.TButton",padding=(8,6),font=str(__import__("design_system").font("button")),anchor="w",background=CONTROL)
    style.configure("Selected.Tile.TButton",background="#245756",foreground="#c8f5eb")
    style.map("Selected.Tile.TButton",background=[("active","#316764")])
    style.configure("Mixed.Tile.TButton",background="#245756",foreground="#e9ba73")
    style.map("Mixed.Tile.TButton",background=[("active","#316764")])
    style.configure("Go.TButton",background="#294f51",foreground="#c8f5eb",padding=(4,2),font=("Segoe UI",8,"bold"))
    style.map("Go.TButton",background=[("active","#386b67")])
    style.configure("Executor.TFrame",background=CONTROL)
    style.configure("Executor.TLabel",background=CONTROL,font=("Segoe UI",10))
    style.configure("Active.Executor.TLabel",background="#245756",foreground="#c8f5eb",font=("Segoe UI",10,"bold"))
    style.configure("ExecutorIndex.TLabel",background=CONTROL,foreground=ACCENT,font=("Segoe UI",10,"bold"))
    style.configure("ExecutorValue.TLabel",background=CONTROL,foreground=TEXT,font=("Segoe UI",12,"bold"))
    style.configure("Section.TLabel",foreground=TEXT,font=("Segoe UI",9,"bold"))
    style.configure("Muted.TLabel",foreground=SUBTLE,font=("Segoe UI",8))
    style.configure("Monitor.Treeview",rowheight=28)
    style.configure("Monitor.Horizontal.TProgressbar",background=PANEL,troughcolor=PANEL)
    style.configure("Blackout.TButton", background="#a22940", foreground="#ffffff")
    style.map("Blackout.TButton", background=[("active", "#b73752")])
    style.map("TCheckbutton", background=[("disabled", PANEL)], foreground=[("disabled", SUBTLE)])
    style.configure("Header.TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI", 16, "bold"))
    style.configure("Accent.TLabel", foreground=ACCENT)
    style.configure("Metric.TLabel", foreground=ACCENT, font=("Segoe UI", 18, "bold"))
    style.configure("Horizontal.TProgressbar", background=PANEL, troughcolor=PANEL, borderwidth=0, thickness=6)
    for name in ("Horizontal.TScale", "Vertical.TScale"):
        style.map(name, background=[("disabled", PANEL), ("active", PANEL)])
    style.configure("Sash", background=BACKGROUND, bordercolor=BACKGROUND, lightcolor=BACKGROUND, gripcount=0, sashthickness=8)
    for tone, (fg, bg) in {"Live": ("#5de1a0", "#123a2a"), "Armed": ("#e9ba73", "#3a2c14"),
                           "Fault": ("#ff8a9a", "#45161f"), "Off": ("#a1b4c6", "#1a2836")}.items():
        style.configure(f"Badge.{tone}.TLabel", foreground=fg, background=bg, font=("Segoe UI", 9, "bold"))
        style.configure(f"Dot.{tone}.TLabel", foreground=fg, font=("Segoe UI", 9))
    style.configure("Crumb.TLabel", foreground=ACCENT, font=str(__import__("design_system").font("tag")))
    style.configure("PageTitle.TLabel", foreground=TEXT, font=("Segoe UI", 20, "bold"))
    style.configure("CardTitle.TLabel", foreground=TEXT, font=("Segoe UI", 18, "bold"))
    style.configure("Big.Go.TButton", font=("Segoe UI", 12, "bold"), padding=(10, 14),
                    background="#4fdbe3", foreground="#04222a")
    style.map("Big.Go.TButton", background=[("active", ACCENT), ("disabled", "#20414a")])
    style.configure("Status.TLabel", foreground="#e9ba73")
    style.configure("Treeview", background=PANEL, fieldbackground=PANEL, rowheight=32, borderwidth=0)
    style.map("Treeview", background=[("selected", "#245756")], foreground=[("selected", TEXT)])
    style.configure("Treeview.Heading", background=CONTROL, foreground=SUBTLE, borderwidth=0,
                    font=("Segoe UI", 8, "bold"), padding=(6, 6))
    style.configure("Active.Compact.TButton", background="#245756", foreground="#c8f5ec")
    style.map("Active.Compact.TButton", background=[("active", "#316764")])
    for name in ("Library.Compact.TButton", "Library.Active.Compact.TButton"):
        style.configure(name, anchor="w")
    style.configure("Footprint.TLabel", background="#163a44", foreground="#5ee0e6",
                    font=("Segoe UI", 9, "bold"), padding=(8, 5))
    style.configure("Mode.TLabel", background=CONTROL, foreground=TEXT)
    for field in ("TEntry", "TSpinbox", "TCombobox"):
        # The arrow buttons inherit light/dark bevel colours from clam, which drew
        # them as bright empty boxes on the dark theme. Match them to the field.
        style.configure(field, padding=(8, 6), insertcolor=TEXT, arrowsize=14,
                        background=CONTROL, arrowcolor=SUBTLE, lightcolor=CONTROL,
                        darkcolor=CONTROL, bordercolor=BACKGROUND)
        style.map(field, bordercolor=[("focus", ACCENT), ("!focus", BACKGROUND)],
                  background=[("active", "#35536c"), ("!active", CONTROL)],
                  arrowcolor=[("disabled", "#4b5d6e"), ("active", TEXT)])
    for orientation in ("Horizontal", "Vertical"):
        style.configure(f"{orientation}.TScale", background=PANEL, troughcolor="#1a2a3a",
                        lightcolor="#3a6f80", darkcolor="#3a6f80", bordercolor="#1a2a3a",
                        gripcount=0, sliderlength=22, arrowsize=14)
    style.configure("TNotebook", background=BACKGROUND, bordercolor=CONTROL)
    style.configure("TNotebook.Tab", background=CONTROL, foreground=SUBTLE, padding=(10, 5))
    style.map("TNotebook.Tab", background=[("selected", PANEL)],
              foreground=[("selected", ACCENT), ("active", TEXT)])
    style.configure("TLabelframe", bordercolor=CONTROL, lightcolor=CONTROL, darkcolor=CONTROL)
    style.configure("TLabelframe.Label", foreground=ACCENT, font=("Segoe UI", 9, "bold"))
    for orientation in ("Horizontal", "Vertical"):
        style.configure(f"{orientation}.TScrollbar", background=BACKGROUND, troughcolor=BACKGROUND, bordercolor=BACKGROUND,
                        lightcolor=BACKGROUND, darkcolor=BACKGROUND, borderwidth=0, troughrelief="flat")
    for kind in ("TRadiobutton", "TCheckbutton"):
        style.configure(kind, indicatorbackground="#102131", indicatorforeground="#04222a",
                        indicatorcolor="#102131", upperbordercolor="#35536c", lowerbordercolor="#35536c")
        style.map(kind, indicatorcolor=[("selected", ACCENT), ("pressed", "#245756")],
                  indicatorbackground=[("selected", ACCENT)])
    # Navigation shell (Figma control bar, mode switch, sidebar). Colours are Midnight values; the
    # design system maps them to the selected theme. Fonts are type-scale roles.
    import design_system as ds
    style.configure("ExecutorValue.TLabel", font=str(ds.font("figure.value")))
    style.configure("Bar.TFrame", background="#0d1823")
    style.configure("Modes.TFrame", background="#0a1119")
    style.configure("Sidebar.TFrame", background="#0d1823")
    style.configure("Brand.TLabel", background="#0d1823", foreground=TEXT, font=str(ds.font("value")))
    style.configure("BrandSub.TLabel", background="#0d1823", foreground=ACCENT, font=str(ds.font("tag")))
    style.configure("BarMuted.TLabel", background="#0d1823", foreground=SUBTLE, font=str(ds.font("label")))
    style.configure("SidebarTitle.TLabel", background="#0d1823", foreground=TEXT, font=str(ds.font("section")))
    style.configure("SidebarGroup.TLabel", background="#0d1823", foreground=SUBTLE,
                    font=str(ds.font("tag")))
    for name in ("Bar.TButton", "Active.Bar.TButton", "Mode.TButton", "Active.Mode.TButton"):
        style.configure(name, font=str(ds.font("button")), padding=(12, 6))
    style.configure("Nav.TButton", font=str(ds.font("label")), padding=(8, 5), anchor="w", foreground=SUBTLE)
    style.configure("Active.Nav.TButton", font=str(ds.font("label.bold")), anchor="w", foreground=ACCENT)
    style.configure("Active.Bar.TButton", foreground="#c8f5ec")
    style.configure("Active.Mode.TButton", foreground="#c8f5ec")
    style.configure("Go.TButton", font=str(ds.font("button")), padding=(14, 7))
    style.configure("Blackout.TButton", font=str(ds.font("label.bold")), padding=(16, 7))
    # An active key has the size of its neighbours (Figma 88:1411), so choosing one moves nothing.
    for name in ("Compact.TButton", "Active.Compact.TButton"):
        style.configure(name, font=str(ds.font("button")), padding=(10, 5))
    for name in ("Tight.Compact.TButton", "Tight.Active.Compact.TButton"):       # a long row of keys above a table
        style.configure(name, padding=(3, 5))
    style.configure("Now.Compact.TButton", font=str(ds.font("button")), padding=(10, 5), foreground=ACCENT, width=0)
    style.configure("Active.Blackout.TButton", font=str(ds.font("label.bold")), padding=(16, 7), foreground="#ffffff")
    for name, colour in (("On.Bar.TButton", "#5de1a0"), ("Wait.Bar.TButton", "#e9ba73")):
        style.configure(name, font=str(ds.font("button")), padding=(12, 6), foreground=colour)
    for name, colour in (("ShowState.Good.TLabel", "#5de1a0"), ("ShowState.Warn.TLabel", "#e9ba73")):
        style.configure(name, foreground=colour, font=str(ds.font("label.bold")))
    style.configure("Primary.Compact.TButton", font=str(ds.font("button")), padding=(14, 7), width=0)
    # Performance Deck (Figma 80:1358): large playback keys and quick-look tiles.
    style.configure("Deck.TButton", font=str(ds.font("section")), padding=(12, 10))
    style.configure("Active.Deck.TButton", font=str(ds.font("section")), padding=(12, 10), foreground="#c8f5ec")
    style.configure("Deck.Big.Go.TButton", font=str(ds.font("page")), padding=(16, 12))
    style.configure("Look.TButton", font=str(ds.font("label.bold")), padding=(10, 10))
    # The same keys on a short window (1280 × 720, 1366 × 768): smaller type and padding, so the
    # playback keys and the quick looks fit side by side with nothing scrolled away.
    style.configure("Tight.Deck.TButton", font=str(ds.font("label.bold")), padding=(8, 6))
    style.configure("Tight.Active.Deck.TButton", font=str(ds.font("label.bold")), padding=(8, 6),
                    foreground="#c8f5ec")
    style.configure("Tight.Big.Go.TButton", font=str(ds.font("subheading")), padding=(10, 8))
    style.configure("Tight.Bar.TButton", font=str(ds.font("body.bold")), padding=(8, 6))
    style.configure("Tight.Active.Bar.TButton", font=str(ds.font("body.bold")), padding=(8, 6), foreground="#c8f5ec")
    # Live quick-access tabs (Looks / Groups / Presets): small segmented buttons in a card heading.
    style.configure("Seg.Bar.TButton", font=str(ds.font("button")), padding=(10, 5))
    # Figma 87:2237: the second playback row (Stop, Release, Cue stack settings) is small on 1280 x 720.
    style.configure("Small.Bar.TButton", font=str(ds.font("button")), padding=(6, 5))
    style.configure("Seg.Active.Bar.TButton", font=str(ds.font("button")), padding=(10, 5), foreground="#c8f5ec")
    style.configure("Tight.Look.TButton", font=str(ds.font("body.bold")), padding=(6, 6))
    style.configure("Row.Look.TButton", font=str(ds.font("button")), padding=(4, 4), justify="center")
    # Guided Setup (Figma 80:1485): primary actions, the step tabs.
    # Review frames 86:2426 and 87:1531: 36 px keys with 14 px captions.
    for name in ("Key.TButton", "Active.Key.TButton", "Primary.Key.TButton"):
        style.configure(name, font=str(ds.font("button")), padding=(12, 7), width=0)
    style.configure("Active.Key.TButton", foreground="#c8f5ec")
    style.configure("Primary.Key.TButton", foreground="#04222a")
    style.configure("CueTitle.TLabel", font=str(ds.font("subheading")), foreground=ACCENT)
    style.configure("Primary.TButton", font=str(ds.font("button")), padding=(16, 5), foreground="#04222a")
    style.configure("Primary.Big.TButton", font=str(ds.font("subheading")), padding=(16, 10), foreground="#04222a")
    style.configure("Step.TButton", font=str(ds.font("label.bold")), padding=(12, 10))
    style.configure("Active.Step.TButton", font=str(ds.font("label.bold")), padding=(12, 10), foreground="#c8f5ec")
    # Page surface, footer (engine status) and the Live rehearsal note.
    style.configure("Page.TFrame", background=BACKGROUND)
    style.configure("Footer.TFrame", background="#0d1823")
    style.configure("Footer.TLabel", background="#0d1823", foreground=TEXT, font=str(ds.font("figure.label.bold")))
    style.configure("FooterMuted.TLabel", background="#0d1823", foreground=SUBTLE, font=str(ds.font("figure.field")))
    for tone, colour in {"Live": "#5de1a0", "Armed": "#e9ba73", "Fault": "#ff8a9a", "Off": "#e9ba73"}.items():
        style.configure(f"Footer.{tone}.TLabel", background="#0d1823", foreground=colour,
                        font=str(ds.font("figure.secondary.bold")))
    style.configure("Rehearsal.TLabel", background=BACKGROUND, foreground="#e9ba73", font=str(ds.font("label.bold")))
    style.configure("Live.Rehearsal.TLabel", background=BACKGROUND, foreground="#5de1a0",
                    font=str(ds.font("label.bold")))
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", "#245756")
    root.option_add("*TCombobox*Listbox.selectForeground", TEXT)
    from depth_theme import apply_depth
    apply_depth(root, style)
    import ui_kit
    ui_kit.configure(style)
    # Captions on the strong (accent) keys, and quiet disabled ones.
    for name in ("Go.TButton", "Big.Go.TButton", "Deck.Big.Go.TButton", "Tight.Big.Go.TButton", "Primary.TButton",
                 "Primary.Big.TButton", "Primary.Key.TButton", "Primary.Compact.TButton"):
        style.configure(name, foreground="#04222a")
        style.map(name, foreground=[("disabled", "#5b7083")])
    style.map("TButton", foreground=[("disabled", "#5b7083")])
    # The frame of the Nocturne look (nocturne_frame).
    style.configure("Rail.TButton", font=str(ds.font("frame.group")), foreground="#dbe7f1", padding=(6, 6), anchor="w")
    style.configure("Active.Rail.TButton", font=str(ds.font("frame.group.on")), foreground=ACCENT, padding=(6, 6), anchor="w")
    style.configure("Sub.Rail.TButton", font=str(ds.font("frame.page")), foreground=SUBTLE, padding=(5, 3, 0, 3), anchor="w")
    style.configure("Active.Sub.Rail.TButton", font=str(ds.font("frame.page.on")), foreground=ACCENT, padding=(5, 3, 0, 3), anchor="w")
    for name in ("Frame.Blackout.TButton", "Frame.Active.Blackout.TButton"):
        style.configure(name, font=str(ds.font("frame.stop")), padding=(8, 4), foreground="#ffffff")
    for name in ("Small.Blackout.TButton", "Small.Active.Blackout.TButton"):
        style.configure(name, font=str(ds.font("button")), padding=(3, 3), foreground="#ffffff")
    style.configure("Title.TButton", font=str(ds.font("frame.title")), foreground=TEXT, padding=(0, 0), anchor="w")
    style.configure("Small.Title.TButton", font=str(ds.font("value")), foreground=TEXT, padding=(0, 0), anchor="w")
    style.configure("Foot.TButton", font=str(ds.font("frame.key")), foreground=TEXT, padding=(6, 0))
    style.configure("Go.Foot.TButton", font=str(ds.font("frame.key")), foreground="#04222a", padding=(6, 0))
    style.configure("Cue.Foot.TButton", font=str(ds.font("secondary")), foreground=SUBTLE, padding=(2, 0))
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


_EMBEDDED=[]


def hide_while_unmapped(canvas,item):
    """Unmap a canvas-embedded page while its canvas is hidden (another notebook tab is shown).

    Tk keeps a canvas's embedded windows mapped even when the canvas itself is not on screen, so
    every hidden scrolled workspace was re-laid out and redrawn after a text-size change: 4–11 s on
    Windows for the whole console. Hidden, the embedded page costs nothing until it is shown.
    Only pages of a window that is on screen are hidden (a withdrawn window keeps its layout)."""
    def show(_event=None):
        try:
            if canvas.itemcget(item,"state")!="normal":
                canvas.itemconfigure(item,state="normal")
        except tk.TclError:
            pass
    def hide(_event=None):
        try:
            if (canvas.winfo_toplevel().winfo_viewable() and not _on_shown_tab(canvas)
                    and canvas.itemcget(item,"state")!="hidden"):
                canvas.itemconfigure(item,state="hidden")
        except tk.TclError:
            pass
    canvas.bind("<Map>",show,add="+")
    canvas.bind("<Unmap>",hide,add="+")
    _EMBEDDED.append((canvas,item,hide,show))


def hide_hidden_pages(root):
    """Hide the embedded pages of every scrolled workspace that is not on screen now, and show the
    ones on the selected tab."""
    try:
        if not root.winfo_viewable():
            return
    except tk.TclError:
        return
    alive=[]
    for entry in _EMBEDDED:
        canvas,item,hide,show=entry
        try:
            if not canvas.winfo_exists():
                continue
        except tk.TclError:
            continue
        alive.append(entry)
        if _on_shown_tab(canvas):
            show()
        else:
            hide()
    _EMBEDDED[:]=alive


def _on_shown_tab(widget):
    """True when the widget's notebook page is the selected one (or it is in no notebook). Decided
    from the notebook, not from mapping, which lags behind a tab change."""
    child,parent=widget,getattr(widget,"master",None)
    while parent is not None:
        if isinstance(parent,ttk.Notebook):
            try:
                if str(parent.select())!=str(child):
                    return False
            except tk.TclError:
                return True
        child,parent=parent,getattr(parent,"master",None)
    return True


def scroll_column(parent,side,width,*,allow_horizontal=False):
    shell=ttk.Frame(parent)
    shell.pack(side=side,fill="y",padx=4)
    import design_system as ds
    # The column grows with the text size (100-200 %), so its headings and buttons are not cut off.
    canvas=tk.Canvas(shell,width=round(width*ds.SYSTEM.scale),background=BACKGROUND if allow_horizontal else PANEL,highlightthickness=0)
    def rescale(kind):
        if kind=="scale":
            try: canvas.configure(width=round(width*ds.SYSTEM.scale))
            except tk.TclError: pass
    ds.SYSTEM.listeners.append(rescale)
    scrollbar=ttk.Scrollbar(shell,orient="vertical",command=canvas.yview)
    scrollbar.pack(side="right",fill="y")
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side="left",fill="both",expand=True)
    content=ttk.Frame(canvas)
    item=canvas.create_window(0,0,window=content,anchor="nw")
    hide_while_unmapped(canvas,item)
    horizontal=None
    if allow_horizontal:
        horizontal=ttk.Scrollbar(parent,orient="horizontal",command=canvas.xview)
        canvas.configure(xscrollcommand=horizontal.set)
    def resize(_event=None):
        # Every value is applied only when it changes: on macOS each configure repaints the page,
        # and resize events re-enter this handler.
        available=canvas.winfo_width()
        if horizontal is not None and available>1 and not pending_fit:
            # long hint lines wrap so they do not widen the page past the window
            state=(available,content.winfo_reqwidth())
            if state!=fitted.get("state") and (state[1]>available or getattr(content,"_fluid_at",None)):
                # A page whose height depends on its width (rows that re-fit their table, tiles that
                # change size) can make wrapping and unwrapping feed each other at one width: after
                # a resize to 800x600 the Fixtures page did so for ever and froze the window. At most
                # a few attempts per window width; a new width starts again.
                if attempts.allow(available):
                    fitted["state"]=state
                    pending_fit.append(canvas.after(40,fit_text))
        natural=content.winfo_reqwidth() if horizontal is not None else 0
        set_item_width(canvas,item,page_width.choose(available,natural))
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
    pending_fit=[]
    fitted={}
    page_width,attempts=fluid_text.PageWidth(),fluid_text.Attempts()
    def fit_text(tries=0):
        pending_fit.clear()
        try:
            if not canvas.winfo_viewable():
                # a tab change maps the page a moment later: look again while it is the shown tab
                if tries<8 and _on_shown_tab(canvas):
                    pending_fit.append(canvas.after(120,lambda:fit_text(tries+1)))
                else:
                    fitted.pop("state",None)      # measure again when the page is shown
                return
            changed=fluid_text.follow(content,canvas.winfo_width())
            attempts.worked()
            if content._fluid_more:            # out of time: go on after Tk has served everything else
                pending_fit.append(canvas.after(15,fit_text))
            if changed:
                fitted["state"]=(canvas.winfo_width(),content.winfo_reqwidth())
                resize()
        except tk.TclError:
            pass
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
    30 ms later: a real geometry change, which makes Tk lay out and repaint the page.

    The first look at a page can take a slow Windows computer 2 s, and after 2 s without new values the output goes dark. The page is
    no hang: the output is told so between two canvases, of which there are a fixed number. (Leaving all of it to Tk's own turn was
    tried: 2.9 s in one piece instead of 1.9 s.)"""
    if nudge is None:
        nudge = sys.platform == "darwin"
    from design_system import SYSTEM
    alive=SYSTEM.alive
    try:
        stack=[page]
        while stack:
            widget=stack.pop()
            if isinstance(widget,tk.Canvas) and widget.cget("yscrollcommand"):
                widget.yview_moveto(widget.yview()[0])
                if nudge:
                    _nudge(widget)
                widget.update_idletasks()
                alive()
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


def fit_tree_headings(tree, padding=22):
    """Give every Treeview column at least the width of its heading, measured in the heading font
    at the current text size, so headings ("Universe", "Address", "Channels") are never cut off.
    Re-runs when the text size changes."""
    import tkinter.font as tkfont
    import design_system as ds

    def fit(*_):
        try:
            style = ttk.Style(tree)
            name = style.lookup(str(tree.cget("style") or "Treeview") + ".Heading", "font") \
                or style.lookup("Treeview.Heading", "font") or "TkHeadingFont"
            font = tkfont.Font(root=tree, font=name)
            for column in ("#0",) + tuple(tree["columns"]):
                if column == "#0" and "tree" not in str(tree.cget("show")):
                    continue
                # heading padding and border grow with the text size too
                need = font.measure(tree.heading(column, "text")) + round(padding * max(1.0, ds.SYSTEM.scale)) + 6
                if int(tree.column(column, "minwidth")) < need:
                    tree.column(column, minwidth=need)
                if int(tree.column(column, "width")) < need:
                    tree.column(column, width=need)
        except tk.TclError:
            pass
    tree._headings_fitted = True
    fit()
    ds.SYSTEM.listeners.append(lambda kind: kind in ("scale", "theme") and tree.winfo_exists() and fit())
    return tree


def wrap_in(label, container, margin=0):
    """Let a one-line hint wrap to its container's width instead of clipping at large text sizes
    (175-200 %) or widening the page. Width changes only when it differs, so no resize loop."""
    import design_system as ds
    label.configure(wraplength=round(360 * ds.SYSTEM.scale))

    def fit(_event=None):
        try:
            if not label.winfo_exists():
                return
            width = container.winfo_width() - margin
        except tk.TclError:
            return
        if width > 40 and str(label.cget("wraplength")) != str(width):
            label.configure(wraplength=width)
    container.bind("<Configure>", fit, add="+")
    return label


def workspace_header(parent, crumb, title, subtitle):
    """Figma workspace heading: breadcrumb, large title, subtitle and a right-hand action area."""
    header = ttk.Frame(parent, padding=(8, 8, 8, 14))
    header.pack(fill="x")
    text = ttk.Frame(header)
    text.pack(side="left", fill="x", expand=True)
    ttk.Label(text, text=crumb.upper(), style="Crumb.TLabel").pack(anchor="w")
    title_label = ttk.Label(text, text=title, style="PageTitle.TLabel")
    title_label.pack(anchor="w")
    # width=1: the subtitle takes the room the title leaves and never asks for more.
    subtitle_label = wrap_in(ttk.Label(text, text=subtitle, style="Muted.TLabel", justify="left", width=1), text)
    subtitle_label.pack(anchor="w", fill="x")
    actions = ttk.Frame(header)
    actions.subtitle = subtitle_label
    from design_system import px as design_px
    actions.pack(side="right", anchor="center")

    def fit_actions(_event=None):
        # When the title and the action buttons do not fit side by side, the buttons go on a
        # line of their own under the title instead of being squeezed (Patch at 1366 px).
        try:
            if not header.winfo_viewable():
                return                   # measured against the window only once the page is shown
            # Decided from the window and the title only. The subtitle wraps to the room it is given, so its own
            # width must not count: the keys moved, the subtitle re-wrapped and the keys moved back, for ever.
            # More keys than the window is wide (large text on a small screen): they continue on another line.
            import fluid_text
            import responsive
            room = responsive.viewport(header).winfo_width() - 48
            if hasattr(actions, "_fluid_pack"):
                if fluid_text._line_need(actions) + 8 <= room:
                    fluid_text._unwrap_row(actions)
            elif 100 < room < actions.winfo_reqwidth():
                fluid_text._wrap_lines(actions, room)
            below = actions.pack_info().get("side") == "bottom"
            width = room
            need = max(title_label.winfo_reqwidth(), design_px(230)) + actions.winfo_reqwidth() + 24
            if not below and need > width:
                actions.pack_configure(side="bottom", anchor="e", before=text)
            elif below and need + 40 <= width:
                actions.pack_configure(side="right", anchor="center", before=text)
        except tk.TclError:
            pass
    header.bind("<Configure>", fit_actions, add="+")
    header.bind("<Map>", lambda _e: header.after(60, fit_actions), add="+")
    return actions


def horizontal_strip(parent):
    shell=ttk.Frame(parent)
    canvas=tk.Canvas(shell,background=PANEL,highlightthickness=0,height=1,width=1)
    canvas._sideways_strip=True         # a fader bank: scrolls sideways by design
    scroll=ttk.Scrollbar(shell,orient="horizontal",command=canvas.xview)
    canvas.configure(xscrollcommand=scroll.set)
    canvas.pack(fill="both",expand=True)
    content=ttk.Frame(canvas)
    item=canvas.create_window(0,0,window=content,anchor="nw")
    hide_while_unmapped(canvas,item)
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


def cue_captions(app, letters=24):
    """("NOW  Worship", "NEXT  Sermon") for the bar: the cue on stage and the one GO brings."""
    def name(key):
        text = str(app.cue_names.get(key, f"Cue {key[0]}/{key[1] + 1}")) if key else ""
        return text if len(text) <= letters else text[:letters - 1].rstrip() + "…"
    try:
        upcoming = app.next_cue_key()
    except (tk.TclError, KeyError, IndexError, TypeError):
        upcoming = None
    return (f"NOW  {name(app.active_cue)}" if app.active_cue else "NOW  No cue",
            f"NEXT  {name(upcoming)}" if upcoming else "NEXT  End of stack" if app.cues else "NEXT  No cues")


def install_chrome(app, tabs, programmer, collapse):
    root = app.r
    root.configure(background=BACKGROUND)
    root.minsize(480,320)
    fit_window(root,app.operator_preferences.get("window"))
    native_scale=float(root.tk.call("tk","scaling"))
    dpi=window_dpi(root)
    import design_system
    design=design_system.SYSTEM
    scale_pct=tk.IntVar(value=design_system.normalise_scale(app.operator_preferences.get("ui_scale",100)))
    last_window=app.operator_preferences.get("window")
    def remember(event):
        nonlocal last_window,native_scale,dpi
        if event.widget is root and root.state()=="normal" and not root.attributes("-fullscreen"):
            last_window=(root.winfo_width(),root.winfo_height(),root.winfo_x(),root.winfo_y())
            changed=window_dpi(root)
            if changed and dpi and changed!=dpi:
                native_scale*=changed/dpi
                dpi=changed
                root.tk.call("tk","scaling",native_scale)   # display DPI only; text size is the design scale
                design.refresh_dpi()
    def close():
        try:
            # Always saved on close (mode, page, layout, theme), with the window only when known.
            window={"window":last_window} if last_window and min(last_window[:2])>=240 else {}
            save_preferences({**app.operator_preferences,**window})
        except OSError:
            pass
        saver=getattr(app,"save_unsaved_session",None)
        if saver is not None:
            saver()                      # an unsaved show survives quitting (offered at next start)
        live=getattr(app,"live_output",None)
        if live is not None and live.running:
            live.stop("Pulse closed")    # home frame, then the interface is released
        app.quit()
    # Window-level <Configure> handlers go on a tag only the main window carries: a binding on the
    # window itself also runs for every child widget's Configure (thousands during a text-size change).
    if "PulseWindow" not in root.bindtags():
        root.bindtags(("PulseWindow",)+root.bindtags())
    root.bind_class("PulseWindow","<Configure>",remember,add="+")
    root.protocol("WM_DELETE_WINDOW",close)
    if root.tk.call("tk","windowingsystem")=="aqua":
        root.createcommand("tk::mac::Quit",close)          # Cmd-Q and the app menu go through close() too
    app.legacy_header.pack_forget()
    style = configure_console_styles(root)
    style.layout("Workspace.TNotebook.Tab", [])
    # Pages only: the frame and focus outline round them take the page's colour.
    style.configure("Workspace.TNotebook", background=BACKGROUND, bordercolor=BACKGROUND, lightcolor=BACKGROUND,
                    darkcolor=BACKGROUND, focuscolor=BACKGROUND, borderwidth=0, padding=0)
    style.map("Workspace.TNotebook", bordercolor=[("focus", BACKGROUND)], lightcolor=[("focus", BACKGROUND)])
    tabs.configure(style="Workspace.TNotebook", takefocus=False)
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

    # Figma persistent control bar (80:1036 / 80:1358 / 80:1485): brand, current show, then Master,
    # Output and Blackout, which stay on screen whatever workspace or panel layout is shown.
    header = ttk.Frame(root, padding=(16, 10), style="Bar.TFrame")
    header.pack(fill="x", before=tabs)
    brand = ttk.Frame(header, style="Bar.TFrame")
    brand.pack(side="left")
    # The mark and two-line name of the approved frame (Figma 53:1122).
    import ui_kit
    mark = ttk.Frame(brand, style="Chosen.TFrame", padding=(8, 5))
    mark.pack(side="left", padx=(0, 11))
    mark_icon = ttk.Label(mark, style="ChosenText.TLabel", image=ui_kit.icon(header, "brand", "accent", "accent_soft"))
    mark_icon.pack()
    ui_kit.follow_scale(mark_icon, lambda: mark_icon.configure(image=ui_kit.icon(header, "brand", "accent", "accent_soft")))
    brand_text = ttk.Frame(brand, style="Bar.TFrame")
    brand_text.pack(side="left", padx=(0, 24))
    ttk.Label(brand_text, text="PULSE LIGHTING", style="Brand.TLabel").pack(anchor="w")
    brand_sub = ttk.Label(brand_text, text="P R O", style="BrandSub.TLabel")
    brand_sub.pack(anchor="w")
    from workspace_layout import menu_button

    def show_items():
        name = app.show_name.get()
        items = [(name or "Unsaved show", lambda: None, "disabled"), None,
                 ("Open show…", app.open_project), ("Save show", app.save_show),
                 ("Save show as…", app.save_project), ("Save a copy…", app.save_copy)]
        if hasattr(app, "recover_project"):
            items.append(("Recover an autosave…", app.recover_project))
        items += [None, ("Service template…", lambda: open_service_template(app))]
        items.append(("Fixture profiles…", lambda: open_profile_manager(app)))
        items.append(("Whole rig from above…", lambda: open_overview(app)))
        items.append(("Add a fixture (experimental)…", lambda: open_builder(app)))
        items.append(("LED bar segments (experimental)…", lambda: open_segments(app)))
        items.append(("Stage Studio (experimental)…", lambda: open_studio(app)))
        items.append(("Current look in Stage Studio…", lambda: open_studio(app, now=True)))
        items += [None, ("Show manager", lambda: app.select_workspace("Show Manager", "Shows"))]
        return items
    from service_editor import open_service_template
    from fixture_builder import open_builder
    from profile_manager import open_profile_manager
    from stage_overview import open_overview
    from segment_colours import open_segments
    from stage_studio import open_studio
    show_pill = menu_button(header, "Current show", show_items)
    show_pill.pack(side="left")
    output_badge = ttk.Label(header, style="Badge.Off.TLabel", padding=(12, 6))
    transport = header                    # Master, Output and Blackout live in the control bar

    # Mode switch (Figma 80:1358 / 80:1485): LIVE, PROGRAM, SETUP on the left; the right side
    # belongs to the mode: the rehearsal state and the show in Live, GO / HOLD / STOP in Program
    # (its pages have no playback keys of their own), Settings and Help in Setup.
    modes_row = ttk.Frame(root, padding=(16, 6), style="Modes.TFrame")
    modes_row.pack(fill="x", before=tabs)
    mode_sides = {mode: ttk.Frame(modes_row, style="Modes.TFrame") for mode in ("Live", "Program", "Setup")}
    program_right = mode_sides["Program"]
    cue_status = ttk.Button(program_right, style="Now.Compact.TButton", width=0,
                            command=lambda: app.select_workspace("Show Control"))
    next_status = ttk.Button(program_right, style="Compact.TButton", width=0,
                             command=lambda: app.select_workspace("Show Control"))
    app.cue_status, app.next_status = cue_status, next_status
    output_message = ttk.Label(program_right, style="Muted.TLabel", anchor="e")
    live_right = mode_sides["Live"]
    rehearsal = ttk.Label(live_right, style="Rehearsal.TLabel")
    live_show = menu_button(live_right, "Show", show_items)
    live_show.pack(side="right")
    rehearsal.pack(side="right", padx=(0, 12))
    setup_right = mode_sides["Setup"]
    ttk.Button(setup_right, text="Help", style="Bar.TButton",
               command=lambda: __import__("guided_setup").help_window(app)).pack(side="right")
    ttk.Button(setup_right, text="Settings", style="Bar.TButton",
               command=lambda: app.select_workspace("Settings")).pack(side="right", padx=(0, 10))

    show_limit = [28]

    def paint_show(*_):
        name = app.show_name.get() or "Unsaved show"
        limit = show_limit[0]
        short = name if len(name) <= limit else name[:limit - 1] + "…"
        show_pill.configure(text=f"{short}  ▾")
        live_show.configure(text=f"Show: {short}  ▾")
    app.show_name.trace_add("write", paint_show)
    paint_show()
    app.mode_row, app.mode_buttons = modes_row, {}

    # The legacy status line only repeats the output state, which the badge and status bar show.
    for child in root.winfo_children():
        if isinstance(child, ttk.Label) and str(child.cget("textvariable")) == str(app.status):
            child.pack_forget()
    # Figma engine status bar (80:1358 / 80:1485): output, blackout and interface state on the left,
    # the operator session on the right. All from live state.
    footer = ttk.Frame(root, padding=(25, 8), style="Footer.TFrame")
    footer.pack(side="bottom", fill="x", before=tabs)
    status_segments = {}
    footer_parts = {}
    for key in ("output", "blackout", "interface", "engine", "routes", "universes", "fixtures", "preview"):
        segment = ttk.Frame(footer, style="Footer.TFrame")
        if key in ("output", "blackout", "interface", "universes", "fixtures"):
            if footer.pack_slaves():                # thin rules between the parts, as in the frame
                tk.Frame(footer, background="#35536c", width=1, height=15).pack(side="left", padx=(0, 18))
            segment.pack(side="left", padx=(0, 18))
        footer_parts[key] = (None, segment)
        dot = ttk.Label(segment, text="●", style="Dot.Off.TLabel")      # state kept for tools and tests
        text = ttk.Label(segment, style="Footer.TLabel")
        text.pack(side="left")
        status_segments[key] = (dot, text)
    session_status = ttk.Label(footer, style="FooterMuted.TLabel")
    session_status.pack(side="right")
    app.output_badge, app.status_segments = output_badge, status_segments

    next_cue = app.go_next_cue
    stop_playback = app.stop_playback

    # Output and blackout, the two controls an operator needs: Output starts the interfaces with an
    # automatic setup (no prompts); Blackout toggles; Esc always blacks out.
    from quick_output import LiveOutput, SIGN_IN_MESSAGE
    app.live_output = LiveOutput(app)
    from quick_output import install_dialog_guard
    install_dialog_guard(app)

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

    blackout_button = ttk.Button(header, text="BLACKOUT", style="Blackout.TButton", command=toggle_blackout)
    blackout_button.pack(side="right")
    output_button = ttk.Button(header, text="Output: OFF", style="Bar.TButton", command=toggle_output)
    output_button.pack(side="right", padx=(0, 8))

    def paint_output():
        live = app.live_output
        try:
            if not live.running and live.message == SIGN_IN_MESSAGE and getattr(app, "operators", None) \
                    and app.operators.signed_in:
                live.message = "Output off"     # the operator has signed in since
            waiting = getattr(live, "waiting", False)
            tight = getattr(getattr(app, "memory_watch", None), "words", "")
            state = (live.running, waiting, app.patch.blackout, live.message, tight)
            if state == getattr(app, "_painted_output", None):
                return                  # unchanged: no configure (each one repaints on macOS)
            app._painted_output = state
            output_button.configure(text="●  Output: ON" if live.running else
                                    "●  Output: RECONNECTING" if waiting else "Output: OFF",
                                    style="On.Bar.TButton" if live.running else
                                    "Wait.Bar.TButton" if waiting else "Bar.TButton")
            blackout_button.configure(text="BLACKOUT ACTIVE" if app.patch.blackout else "BLACKOUT",
                                      style="Active.Blackout.TButton" if app.patch.blackout else "Blackout.TButton")
            text = f"{tight} · {live.message}" if tight else live.message
            output_message.configure(text=text if len(text) <= 60 else text[:59] + "…")
            app.output_message_full = text
            rehearsal.configure(text="Live output" if live.running else
                                "Reconnecting…" if waiting else "Rehearsal preview",
                                style="Live.Rehearsal.TLabel" if live.running else "Rehearsal.TLabel")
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
    design.keepalives.append(app.live_output.keepalive)     # theme and size changes never trip the watchdog
    design.guards.append(app.live_output.redraw_guard)
    app.output_button, app.blackout_button = output_button, blackout_button
    app.master_spin = ttk.Spinbox(header, from_=0, to=100, textvariable=app.master, width=4,
                                  state="readonly")
    app.master_spin.pack(side="right", padx=(6, 12))
    master_spin = app.master_spin             # this bar's own; app.master_spin is the one on the screen (nocturne_frame)
    master_label = ttk.Label(header, text="Master", style="BarMuted.TLabel")
    master_label.pack(side="right")
    # The Figma control bar has no separate output badge: the Output button and the footer show the
    # output state. The badge is kept (unpacked) for its state text.
    for text, mode in (("Live", "Live"), ("Program", "Program"), ("Setup", "Setup")):
        button = ttk.Button(modes_row, text=text, style="Mode.TButton", command=lambda m=mode: app.select_mode(m))
        button.pack(side="left", padx=(0, 10))
        app.mode_buttons[mode] = button
    # GO is packed first: Tk gives room in that order, so when a bar is too narrow GO is the last key to shrink.
    # (Packed after STOP and HOLD it vanished at 1280 x 720 with 200 % text.)
    keys = ttk.Frame(program_right, style="Modes.TFrame")
    keys.pack(side="right")
    go_button = ttk.Button(keys, text="GO · Next cue", style="Go.TButton", command=next_cue)
    go_button.pack(side="left")
    hold_button = ttk.Button(keys, text="HOLD", style="Bar.TButton", command=app.hold_cue)
    stop_button = ttk.Button(keys, text="STOP", style="Bar.TButton", command=stop_playback)
    for button in (hold_button, stop_button):
        button.pack(side="left", padx=(6, 0))
    app.program_keys = (go_button, hold_button, stop_button)
    # Blackout, Output and Master get their room before the brand and the show name.
    brand.pack_configure(after=master_label)
    show_pill.pack_configure(after=brand)
    next_status.pack(side="right", padx=(0, 12))
    cue_status.pack(side="right", padx=(0, 6))
    output_message.pack(side="right", padx=(0, 12))

    settings_page = scroll_workspace(tabs,"Settings")
    # Review frame 87:1531: Interface · Workstation & sign-in · Workspace layout over Window · Preview settings.
    from fixture_console import card as settings_card
    from interface_settings import (build_interface_settings, build_workstation_settings, field, hint,
                                    wrap_hints)
    workspace_header(settings_page, "System / settings", "Settings", "Personalize the console and workstation")
    settings_grid = ttk.Frame(settings_page)
    settings_grid.pack(fill="both", expand=True, padx=8, pady=(0, 8))
    settings_grid._own_layout = True             # arrange_settings picks 3, 2 or 1 cards a row
    interface_card, workstation_card, layout_card, window_card, preview_card = settings_cards = [
        settings_card(settings_grid, title) for title in
        ("Interface", "Workstation & sign-in", "Workspace layout", "Window", "Preview settings")]
    # (row, column, columnspan) of each card, on six columns: three cards over two, then two a row, then one.
    settings_layouts = {
        3: ((0, 0, 2), (0, 2, 2), (0, 4, 2), (1, 0, 3), (1, 3, 3)),
        2: ((0, 0, 3), (0, 3, 3), (1, 0, 3), (1, 3, 3), (2, 0, 6)),
        1: tuple((row, 0, 6) for row in range(5))}
    settings_across = [0]

    def arrange_settings(_event=None):
        # Measured on the notebook, which follows the window and never the cards inside it.
        width = tabs.winfo_width()
        across = 3 if width >= design.px(1080) else 2 if width >= design.px(700) else 1
        if width < 2:
            return
        for widget, (_row, _column, span) in zip(settings_cards, settings_layouts[across]):
            wrap_hints(widget, (width - design.px(60)) * span // 6 - 12)
        if across == settings_across[0]:
            return
        settings_across[0] = across
        for widget, (row, column, span) in zip(settings_cards, settings_layouts[across]):
            widget.grid(row=row, column=column, columnspan=span, sticky="nsew", pady=(0, 12),
                        padx=(6 if column else 0, 6 if column + span < 6 else 0))
        for column in range(6):
            settings_grid.columnconfigure(column, weight=1, uniform="settings")
    tabs.bind("<Configure>", arrange_settings, add="+")
    design.listeners.append(lambda _kind: arrange_settings())

    settings = preview_card.body
    choices = ttk.Frame(settings)
    choices.pack(fill="x")
    refresh_side, renderer_side = ttk.Frame(choices), ttk.Frame(choices)
    for column, side in enumerate((refresh_side, renderer_side)):
        side.grid(row=0, column=column, sticky="nsew", padx=(12 if column else 0, 0))
        choices.columnconfigure(column, weight=1, uniform="choices")
    field(refresh_side, "Stage refresh", textvariable=app.stage_fps, values=["Adaptive", "10", "20", "30"])
    hint(refresh_side, "Adaptive draws up to 15 FPS while the stage changes, checks 5 times a second when it is "
                       "still, and stops drawing while the window is minimised.", share=.5)
    field(renderer_side, "3D renderer", textvariable=app.stage_renderer, values=["Auto", "GPU", "Vector"])
    renderer_status = hint(renderer_side, share=.5)

    def show_renderer(*_):
        words = app.gpu_status()
        renderer_status.configure(text=words)
        if words.startswith("Checking"):
            settings.after(500, show_renderer)
    app.stage_renderer.trace_add("write", show_renderer)
    settings.after(1500, show_renderer)
    field(settings, "Color picker uses", textvariable=app.color_mixing, values=["Automatic", "All lamps", "Red, green and blue only"])
    field(settings, "3D detail for more than 64 lights", textvariable=app.stage_detail, values=["Automatic", "Low", "Medium", "High"])
    hint(settings, "Every light is always drawn. Automatic gives up sharpness before the picture may take time from the DMX output.", share=1)
    grid_row = ttk.Frame(settings)
    grid_row.pack(anchor="w")
    app.settings_checks = {
        "grid": ttk.Checkbutton(grid_row, text="Grid", variable=app.stage_grid),
        "snap": ttk.Checkbutton(grid_row, text="Snap to grid", variable=app.stage_snap),
        "strobe": ttk.Checkbutton(settings, text="Animate slow strobe in preview", variable=app.animate_strobe)}
    app.settings_checks["grid"].pack(side="left", padx=(0, 14))
    app.settings_checks["snap"].pack(side="left")
    app.settings_checks["strobe"].pack(anchor="w", pady=(2, 8))
    ttk.Button(settings, text="Save operator preferences", style="Key.TButton",
               command=app.save_operator_preferences).pack(anchor="w")
    build_interface_settings(interface_card.body, app, scale_pct)
    build_workstation_settings(workstation_card.body, app)
    window_buttons=fluid_text.flow(ttk.Frame(window_card.body))
    window_buttons.pack(fill="x",pady=(0,8))
    hint(window_card.body, "Use the operating system's display scaling and the interface text size above. "
                           "F11 toggles full screen.")
    from build_info import build_info
    built=build_info()
    app.version_label=hint(window_card.body, f"Pulse Lighting Pro · version {built['revision'][:7]}"
                                             + ("" if built["source"]=="packaged" else " (from source)"))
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
    for text,action in (("Fit to screen",fit),("Fullscreen",fullscreen),
                        ("Maximize",maximize),("Restore",lambda:root.state("normal"))):
        ttk.Button(window_buttons,text=text,style="Key.TButton",command=action).pack(side="left",padx=(0,8))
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
        root.bind_all(f"<{modifier}-s>",app.save_show,add="+")
        root.bind_all(f"<{modifier}-Shift-S>",app.save_project,add="+")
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
    inventory_button = ttk.Button(fixture_header["header_actions"], text="Inventory", style="Compact.TButton",
                                  command=lambda: app.select_workspace("Fixture Inventory", "Fixtures"))
    inventory_button.pack(side="right", padx=(0, 6), after=test_button)
    app.open_fixture_test = test_fixtures
    app.open_profile_library, app.import_rdm_fixtures = open_library, import_rdm_fixtures
    app.identify_selection = fixture_header["identify"]
    fixture_header["library_button"], fixture_header["rdm_button"] = library_button, rdm_button
    fixture_header["test_button"] = test_button

    from enterprise_dashboard import build_dashboard
    dashboard = scroll_workspace(tabs, "Dashboard")
    refresh_dashboard = build_dashboard(dashboard, app)
    from stage_design import build_stage_design      # Figma 88:1186, from the Visualizer
    stage_design_page = ttk.Frame(tabs, style="Page.TFrame")
    tabs.add(stage_design_page, text="Stage Design")
    build_stage_design(stage_design_page, app)
    from timeline_workspace import build_timeline
    build_timeline(scroll_workspace(tabs, "Timeline"), app)
    from show_control import build_show_control
    build_show_control(scroll_workspace(tabs, "Show Control"), app)
    root.bind("<F12>", lambda _event: app.open_stage_view())

    # Live: the Performance Deck (Figma 80:1358). Setup: Guided Setup (Figma 80:1485).
    from performance_deck import build_performance_deck
    deck_page = ttk.Frame(tabs, padding=0, style="Page.TFrame")
    tabs.add(deck_page, text="Performance Deck")
    build_performance_deck(deck_page, app)
    from guided_setup import STEPS, build_guided_setup, build_setup_header
    setup_page = ttk.Frame(tabs, padding=0, style="Page.TFrame")
    tabs.add(setup_page, text="Guided Setup")
    build_guided_setup(setup_page, app)
    from setup_steps import build_fixture_patch_step   # Figma 87:1807
    patch_step = ttk.Frame(tabs, padding=0, style="Page.TFrame")
    tabs.add(patch_step, text="Setup fixture patch")
    build_fixture_patch_step(patch_step, app)
    from setup_steps import build_dmx_monitor_step     # Figma 87:1904
    monitor_step = ttk.Frame(tabs, padding=0, style="Page.TFrame")
    tabs.add(monitor_step, text="Setup DMX monitor")
    build_dmx_monitor_step(monitor_step, app)
    from setup_steps import build_advanced_step        # Figma 87:2143
    advanced_step = ttk.Frame(tabs, padding=0, style="Page.TFrame")
    tabs.add(advanced_step, text="Setup advanced")
    build_advanced_step(advanced_step, app)

    from integration_center import build_integration_center

    def from_center(caption):
        if caption == "Joystick":
            import joystick_window                    # an import the build tool can see: else the window is not in the app
            return joystick_window.open_window(app)
        if caption == "Sync":
            import sync_window
            return sync_window.open_window(app)
        return app.select_workspace(caption, "Integrations")
    build_integration_center(scroll_workspace(tabs, "Integration Center"), app, from_center)

    # The large-rig pages (Figma 90:1209 to 90:2031): each is reached from the workspace it belongs to.
    from bulk_patch import build_bulk_patch
    from inventory_workspace import build_inventory
    from network_workspace import build_network_routing
    from pixel_workspace import build_pixel_mapping
    build_inventory(tabs, app)
    build_bulk_patch(tabs, app)
    build_pixel_mapping(tabs, app)
    build_network_routing(tabs, app)
    from music_workspace import build_music                                # Phase 8, Figma 95:1340
    build_music(tabs, app)

    programming_page = ttk.Frame(tabs, padding=0, style="Page.TFrame")      # the simple Programmer of the Nocturne look
    tabs.add(programming_page, text="Nocturne programming")
    cues_page = ttk.Frame(tabs, padding=0, style="Page.TFrame")             # the simple Show Control of the Nocturne look
    tabs.add(cues_page, text="Nocturne show control")

    by_caption = {tabs.tab(tab, "text"): tab for tab in tabs.tabs()}
    # Program sidebar (Figma 80:1036 "Workspaces"): every workspace, grouped. "Live" opens the Live
    # mode (Performance Deck). "Executors" keeps the executor fader bank of the former Live page
    # (no Figma frame draws it; it is kept so no playback feature is lost).
    groups = (
        ("OPERATE", (("Dashboard", "Dashboard", "⌂"), ("Live", "Performance Deck", "▶"),
                     ("Executors", "Live Console", "≡"), ("Automation", "Music and Automation", "♪"),
                     ("Show Control", "Show Control", "▷"), ("Timeline", "Timeline", "▤"))),
        ("PROGRAM", (("Programmer", "Enterprise programmer", "⌘"), ("Fixtures", "Fixtures", "◈"),
                     ("Scenes", "Scenes and Cues", "▣"), ("Effects", "Effects Engine", "✧"),
                     ("Visualizer", "Enterprise programmer", "◇"))),
        ("SYSTEM", (("Patch", "Patch Manager", "#"), ("Hardware", "Network Center", "◎"),
                    ("Integrations", "Integration Center", "⇆"), ("Shows", "Show Manager", "◉"),
                    ("Settings", "Settings", "⚙"))),
    )
    groups = tuple((title, tuple(e for e in entries if e[1] in by_caption)) for title, entries in groups)
    names = [entry for _title, entries in groups for entry in entries]
    caption_of = {label: caption for label, caption, _g in names}
    buttons = {}
    current = ["Programmer"]
    shell = {"mode": None, "step": "Connections"}
    compact_requested = tk.BooleanVar(value=app.operator_preferences.get("sidebar_collapsed",
                                      app.operator_preferences.get("compact_navigation", False)))
    body = ttk.Frame(root, style="Page.TFrame")
    body.pack(fill="both", expand=True, before=tabs)
    sidebar = ttk.Frame(root, style="Sidebar.TFrame", padding=(12, 12))
    main = ttk.Frame(body, style="Page.TFrame")
    main.pack(side="right", fill="both", expand=True)
    tabs.pack_forget()
    tabs.pack(in_=main, side="bottom", fill="both", expand=True)
    tabs.lift(body)                         # the notebook is older than the body frame: keep it on top
    sidebar.lift(body)
    setup_bar = ttk.Frame(main, style="Page.TFrame")

    def select_step(name):
        app.select_setup_step(name)
    _header, _steps, step_buttons, paint_steps = build_setup_header(setup_bar, app, select_step)
    app.setup_step_buttons = step_buttons
    side_head = ttk.Frame(sidebar, style="Sidebar.TFrame")
    side_head.pack(fill="x", pady=(0, 6))
    side_title = ttk.Label(side_head, text="Workspaces", style="SidebarTitle.TLabel")
    side_title.pack(side="left")
    collapse_button = ttk.Button(side_head, text="«", width=2, style="Bar.TButton",
                                 command=lambda: compact_requested.set(not compact_requested.get()))
    collapse_button.pack(side="right")
    side_tail = ttk.Frame(sidebar, style="Sidebar.TFrame")
    side_tail.pack(side="bottom", fill="x")
    # The workspace list scrolls when the window is short (1280 x 720 at large text sizes); the lock
    # buttons stay pinned at the bottom.
    nav_canvas = tk.Canvas(sidebar, background="#0d1823", highlightthickness=0, borderwidth=0, width=10)
    nav_canvas.pack(side="top", fill="both", expand=True)
    side_nav = ttk.Frame(nav_canvas, style="Sidebar.TFrame")
    nav_item = nav_canvas.create_window(0, 0, window=side_nav, anchor="nw")

    def fit_nav(_event=None):
        width = side_nav.winfo_reqwidth()
        if int(float(nav_canvas.cget("width"))) != width:
            nav_canvas.configure(width=width)
        set_item_width(nav_canvas, nav_item, width)
        set_scrollregion(nav_canvas, nav_canvas.bbox(nav_item))
    side_nav.bind("<Configure>", fit_nav, add="+")
    nav_canvas.bind("<Configure>", fit_nav, add="+")

    def nav_wheel(event):
        widget = event.widget
        while widget is not None and widget is not sidebar:
            widget = getattr(widget, "master", None)
        if widget is not sidebar or nav_canvas.yview() == (0.0, 1.0):
            return
        delta = getattr(event, "delta", 0)
        nav_canvas.yview_scroll((-1 if event.num == 4 or delta > 0 else 1) * max(1, abs(delta) // 120), "units")
        return "break"
    for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind(sequence, nav_wheel, add="+")
    group_labels = []
    for title, entries in groups:
        heading = ttk.Label(side_nav, text=title, style="SidebarGroup.TLabel")
        heading.pack(fill="x", pady=(8, 2))
        heading._title = title
        group_labels.append(heading)
        for label, caption, glyph in entries:
            button = ttk.Button(side_nav, text=label, style="Nav.TButton",
                                command=lambda a=label: app.select_workspace(caption_of[a], a))
            button.configure(compound="left", image=ui_kit.icon(root, label, "muted", "panel", gap=10))
            button.pack(fill="x", pady=1)
            buttons[label] = button
            tooltip(button, label)
    def paint_icons():
        slim = app.sidebar_collapsed() if hasattr(app, "sidebar_collapsed") else False
        for name, button in buttons.items():
            chosen = name == current[0]
            button.configure(image=ui_kit.icon(root, name, "accent" if chosen else "muted",
                                               "nav" if chosen else "panel", gap=0 if slim else 10))
    app.paint_nav_icons = paint_icons
    ui_kit.follow_scale(sidebar, paint_icons)
    lock_button = ttk.Button(side_tail, text="Lock console", style="Bar.TButton",
                             command=lambda: app.lock_console() if hasattr(app, "lock_console") else None)
    lock_button.pack(fill="x", pady=(6, 0))
    switch_button = ttk.Button(side_tail, text="Switch operator", style="Nav.TButton",
                               command=lambda: app.switch_operator() if hasattr(app, "switch_operator") else None)
    switch_button.pack(fill="x", pady=(4, 0))
    app.sidebar, app.lock_button, app.switch_button = sidebar, lock_button, switch_button

    from nocturne_frame import Frame as NocturneFrame
    frame = app.nocturne_frame = NocturneFrame(app, {
        "body": body, "blackout": toggle_blackout, "output": toggle_output, "show items": show_items,
        "go": next_cue, "hold": app.hold_cue, "stop": stop_playback, "cues": lambda letters: cue_captions(app, letters),
        "lock": lambda: app.lock_console() if hasattr(app, "lock_console") else None,
        "switch": lambda: app.switch_operator() if hasattr(app, "switch_operator") else None,
        "help": lambda: __import__("guided_setup").help_window(app), "version": built["revision"][:7],
        "caption": lambda: tabs.tab(tabs.select(), "text"), "output words": lambda: getattr(app, "output_message_full", "Output off"),
        "interface words": lambda: interface_text()[1],
        "clock": lambda: {"Audio": "Internal clock"}.get(app.sync.source, app.sync.source)})

    from nocturne_live import Live as NocturneLive
    live_page = app.nocturne_live = NocturneLive(deck_page, app)
    from nocturne_programming import Programming as NocturneProgramming
    programming = app.nocturne_programming = NocturneProgramming(programming_page, app)
    from nocturne_cues import Cues as NocturneCues
    cue_page = app.nocturne_cues = NocturneCues(cues_page, app)
    simple_pages = {"Programmer": "Enterprise programmer", "Show Control": "Show Control"}      # pages Nocturne has in a simple form too

    def dress(_kind=None):
        """The frame that belongs to the look: Nocturne has its own, all others share the older one."""
        wanted = design.theme.name == "Nocturne"
        if wanted:
            for part in (header, modes_row, sidebar, footer):
                part.pack_forget()
            frame.show()
            live_page.show()
            programming.show()
            cue_page.show()
            if current[0] in simple_pages and shell["mode"] == "Program":
                select(current[0], by_caption[simple_pages[current[0]]])
        elif frame.on:
            programming.on = cue_page.on = False
            if current[0] in simple_pages and shell["mode"] == "Program":
                select(current[0], by_caption[simple_pages[current[0]]])
            programming.hide()
            cue_page.hide()
            live_page.hide()
            frame.hide()
            header.pack(fill="x", before=body)
            modes_row.pack(fill="x", before=body)
            footer.pack(side="bottom", fill="x", before=body)
            if shell["mode"] == "Program":
                sidebar.pack(in_=body, side="left", fill="y", before=main)
    app.dress_frame = dress

    def apply_shell(mode):
        """Figma shell per mode: Live (80:1358) and Setup (80:1485) have no sidebar; Program
        (80:1036) has the Workspaces sidebar. Blackout, Output and Master never move."""
        if mode == shell["mode"]:
            return
        shell["mode"] = mode
        for name, side in mode_sides.items():
            if name == mode:
                side.pack(side="right", fill="y")
            elif side.winfo_manager():
                side.pack_forget()
        if mode == "Program":
            if not sidebar.winfo_manager() and not frame.on:
                sidebar.pack(in_=body, side="left", fill="y", before=main)
                # Coming from Live or Setup the workspace list stayed blank on macOS, like the pages below.
                if sys.platform == "darwin":
                    root.after_idle(lambda: _nudge(nav_canvas))
            tabs.pack_configure(padx=10, pady=(6, 4))
        else:
            if sidebar.winfo_manager():
                sidebar.pack_forget()
            tabs.pack_configure(padx=0, pady=0)
        if mode == "Setup":
            if not setup_bar.winfo_manager():
                setup_bar.pack(side="top", fill="x", before=tabs)
        elif setup_bar.winfo_manager():
            setup_bar.pack_forget()
        for name, button in app.mode_buttons.items():
            wanted = "Active.Mode.TButton" if name == mode else "Mode.TButton"
            if button.cget("style") != wanted:
                button.configure(style=wanted)
        app.operator_preferences["workspace_mode"] = mode

    def select(label, tab, mode=None):
        dashboard = getattr(app, "reference_dashboard", None)
        if dashboard is not None:
            dashboard.place_forget()
        if mode is None:
            mode = "Live" if label == "Live" else "Setup" if label == "Guided Setup" else "Program"
        apply_shell(mode)
        collapse(label == "Visualizer")
        tab = cue_page.tab(programming.tab(tab, label), label)
        tabs.select(tab)
        current[0] = label
        if mode == "Program":
            app.operator_preferences["workspace_page"] = label
        # macOS (Aqua) leaves a scrolled workspace blank after a tab switch until the next scroll or
        # pointer event (seen on the installed Mac build); re-scroll it in place to force the redraw.
        shown = root.nametowidget(tab) if isinstance(tab, str) else tab
        ui_kit.on_page(shown)
        root.after_idle(lambda: (ui_kit.on_page(shown), redraw_scrolled(shown)))
        for name, button in buttons.items():
            wanted = "Active.Nav.TButton" if name == label else "Nav.TButton"
            if button.cget("style") != wanted:
                button.configure(style=wanted)
        paint_icons()
        frame.paint_page()
        try:                                 # keep the active workspace visible in a scrolled sidebar
            button = buttons[label]
            total = max(1, side_nav.winfo_height())
            top, bottom = nav_canvas.yview()
            y0, y1 = button.winfo_y() / total, (button.winfo_y() + button.winfo_height()) / total
            if y0 < top or y1 > bottom:
                nav_canvas.yview_moveto(max(0.0, y1 - (bottom - top)) if y1 > bottom else y0)
        except (KeyError, tk.TclError):
            pass

    def select_setup_step(name):
        caption = dict(STEPS)[name]
        shell["step"] = name
        app.operator_preferences["setup_step"] = name
        select({"Guided Setup": "Guided Setup", "Patch Manager": "Patch", "Setup DMX monitor": "Setup DMX monitor",
                "Setup advanced": "Setup advanced", "Setup fixture patch": "Setup fixture patch",
                "Network Center": "Hardware"}[caption], by_caption[caption], mode="Setup")
        paint_steps(name)

    def select_mode(mode):
        if mode == "Live":
            select("Live", by_caption["Performance Deck"], mode="Live")
        elif mode == "Setup":
            select_setup_step(shell["step"])
        else:
            label = app.operator_preferences.get("workspace_page", "Programmer")
            if label not in caption_of or label == "Live":
                label = "Programmer"
            select(label, by_caption[caption_of[label]], mode="Program")

    app.select_mode = select_mode
    app.select_setup_step = select_setup_step
    app.current_mode = lambda: shell["mode"]
    app.current_workspace = lambda: current[0]

    def select_workspace(caption, label=None):
        if caption == "Performance Deck":
            label = "Live"
        label = label or next((l for l, c, _g in names if c == caption), caption)
        mode = "Live" if caption == "Performance Deck" else "Setup" if caption == "Guided Setup" else None
        if label == "Live" and caption != "Performance Deck":
            label = next((l for l, c, _g in names if c == caption), caption)
        select(label, by_caption[caption], mode=mode or "Program")
    app.select_workspace = select_workspace
    app.nav_buttons = buttons

    narrow = [False]

    def paint_sidebar(*_):
        # Collapsed on request, and automatically on narrow windows (under 1400 px at 100 % text),
        # so pages keep their room; the playback and Blackout controls are not in the sidebar.
        collapsed = compact_requested.get() or narrow[0]
        collapse_button.configure(text="»" if collapsed else "«")
        if collapsed:
            side_title.pack_forget()
        elif not side_title.winfo_manager():
            side_title.pack(side="left", before=collapse_button)
        for heading in group_labels:
            heading.configure(text="" if collapsed else heading._title)
        width = 3 if collapsed else ""        # ttk buttons keep an 11-character minimum otherwise
        for label, _caption, glyph in names:
            text = "" if collapsed else label
            if buttons[label].cget("text") != text:
                buttons[label].configure(text=text, width=width, compound="image" if collapsed else "left")
        lock_button.configure(text="" if collapsed else "Lock console", width=width, compound="image" if collapsed else "left",
                              image=ui_kit.icon(root, "lock", "muted", "raised", gap=0 if collapsed else 8))
        switch_button.configure(width=width)
        app.sidebar_collapsed = lambda: compact_requested.get() or narrow[0]
        paint_icons()
        root.after_idle(fit_nav)
        switch_button.configure(text="" if collapsed else "Switch operator", compound="image" if collapsed else "left",
                                image=ui_kit.icon(root, "switch", "muted", "panel", gap=0 if collapsed else 10))
        app.operator_preferences["sidebar_collapsed"] = compact_requested.get()
        app.operator_preferences["compact_navigation"] = compact_requested.get()

    app.sidebar_requested = compact_requested
    app.sidebar_collapsed = lambda: compact_requested.get() or narrow[0]
    compact_requested.trace_add("write", paint_sidebar)
    paint_sidebar()

    bar_state = {}

    def adapt_width(event=None):
        if event is not None and event.widget is not root:
            return
        width = root.winfo_width() / max(.5, design.scale)
        is_narrow = width < 1400
        if is_narrow != narrow[0]:
            narrow[0] = is_narrow
            paint_sidebar()
        # On narrow windows (or large text) the Program row keeps GO / HOLD / STOP and drops the
        # cue name and the output message, which the Live deck and the footer show.
        compact = width < 1320
        # The cue on stage and the next one stay in sight as long as there is room beside the keys.
        shown = 2 if width >= 1130 else 1 if width >= 1000 else 0
        if (compact, shown) != bar_state.get("compact"):
            bar_state["compact"], bar_state["cue_keys"] = (compact, shown), shown
            next_status.pack_forget()
            cue_status.pack_forget()
            if shown == 2:
                next_status.pack(side="right", padx=(0, 12), after=keys)
            if shown:
                cue_status.pack(side="right", padx=(0, 6 if shown == 2 else 12),
                                after=next_status if shown == 2 else keys)
            bar_state["cue_letters"] = 24 if width >= 1500 else 16 if width >= 1320 else 12
            go_button.configure(text="GO" if compact else "GO · Next cue")
        # Large text on a small screen (200 % on 1920 × 1080 is 960 Figma px): the bar keeps PULSE,
        # the show, Master, Output and Blackout; the sub-brand and the rehearsal note step aside.
        tight = width < 1150
        if tight != bar_state.get("tight"):
            bar_state["tight"] = tight
            if tight:
                brand_text.pack_forget()
                rehearsal.pack_forget()
            else:
                brand_text.pack(side="left", padx=(0, 24))
                rehearsal.pack(side="right", padx=(0, 12), after=live_show)
            show_limit[0] = 16 if tight else 28
            paint_show()
        # Smaller still (1366 x 768 at 150 %, 1280 x 720 at 200 %): keys as wide as their captions instead
        # of ttk's 11-character minimum, so GO, HOLD, STOP, Output and Blackout are whole.
        dense = width < 930
        if dense != bar_state.get("dense"):
            bar_state["dense"] = dense
            for button in (output_button, go_button, hold_button, stop_button, *app.mode_buttons.values(), *setup_right.winfo_children()):
                button.configure(width=0 if dense else "")
        tiny = width < 760
        if tiny != bar_state.get("tiny"):
            bar_state["tiny"] = tiny
            if tiny:
                brand.pack_forget()
                master_label.pack_forget()
                session_status.pack_forget()         # still shown in Settings and by Switch operator
            else:
                brand.pack(side="left", before=show_pill)
                master_label.pack(side="right", after=master_spin)
                session_status.pack(side="right")
            show_limit[0] = 9 if tiny else 16 if tight else 28
            paint_show()
        wide = width >= 1500
        if bool(output_message.winfo_manager()) != wide:
            if wide:
                output_message.pack(side="right", padx=(0, 12),
                                    after=cue_status if cue_status.winfo_manager() else keys)
            else:
                output_message.pack_forget()
    root.bind_class("PulseWindow", "<Configure>", adapt_width, add="+")
    design.listeners.append(lambda _kind: adapt_width())
    tabs.bind("<<NotebookTabChanged>>", lambda _e: root.after(50, lambda: hide_hidden_pages(root)), add="+")
    design.guards.insert(0, lambda active: hide_hidden_pages(root) if active else None)
    root.bind_all("<Control-backslash>", lambda _e: compact_requested.set(not compact_requested.get()), add="+")

    # Settings › Workspace layout: what each mode shows and which mode opens at start (remembered on
    # this workstation; shows are not changed).
    layout_box = layout_card.body
    deck = app.performance_deck
    panel_vars = {}
    start_var = tk.StringVar(layout_box, value=app.operator_preferences.get("start_mode", "Last used"))
    start_box = field(layout_box, "Open at startup", textvariable=start_var,
                      values=("Last used", "Live", "Program", "Setup"))
    ttk.Label(layout_box, text="Shown on Live", style="Muted.TLabel").pack(anchor="w")
    for key, text in (("preview", "Stage preview"), ("cue_cards", "Cue stack (current and next)"),
                      ("looks", "Quick looks")):
        var = tk.BooleanVar(layout_box, value=deck.shown_panels[key])
        ttk.Checkbutton(layout_box, text=text, variable=var,
                        command=lambda k=key, v=var: (deck.set_panels(**{k: v.get()}), save_layout())
                        ).pack(anchor="w", pady=1)
        panel_vars[key] = var
    ttk.Label(layout_box, text="Shown in Program", style="Muted.TLabel").pack(anchor="w", pady=(6, 0))
    expanded = tk.BooleanVar(layout_box, value=not compact_requested.get())
    ttk.Checkbutton(layout_box, text="Sidebar expanded", variable=expanded,
                    command=lambda: compact_requested.set(not expanded.get())).pack(anchor="w", pady=1)
    compact_requested.trace_add("write", lambda *_: expanded.set(not compact_requested.get()))

    def save_layout(*_):
        app.operator_preferences["start_mode"] = start_var.get()
        try:
            save_preferences(app.operator_preferences)
        except OSError:
            pass
    start_box.bind("<<ComboboxSelected>>", save_layout)
    compact_requested.trace_add("write", save_layout)

    def reset():
        """Reset workspace layout: Figma defaults (every panel shown, sidebar expanded, Program
        opens on the Programmer, Setup on Connections). Shows, hardware routes and accounts stay."""
        compact_requested.set(False)
        for var in panel_vars.values():
            var.set(True)
        deck.set_panels(preview=True, looks=True, cue_cards=True)
        deck.set_view("3D")
        deck.fit_stage()
        start_var.set("Last used")
        shell["step"] = "Connections"
        app.operator_preferences.pop("workspace_page", None)
        select("Programmer",programmer, mode="Program")
        fit()
        save_layout()
    ttk.Button(layout_box, text="Reset layout", style="Primary.Key.TButton",
               command=reset).pack(anchor="w", pady=(10, 0))
    app.reset_workspace_layout = reset

    def set_segment(key, tone, text):
        dot, label = status_segments[key]
        style = f"Dot.{tone}.TLabel"
        if dot.cget("style") != style:
            dot.configure(style=style)
        wanted = f"Footer.{tone}.TLabel" if key == "output" else "Footer.TLabel"
        if label.cget("style") != wanted:
            label.configure(style=wanted)
        if label.cget("text") != text:
            label.configure(text=text)

    def interface_text():
        hardware = getattr(app, "hardware", None)
        if hardware is None:
            return "Off", "No interface"
        try:
            _version, devices, _assignments, _error = hardware.snapshot()
        except (AttributeError, ValueError):
            return "Off", "No interface"
        present = [d for d in devices if getattr(d, "present", True) and not getattr(d, "unsupported", False)]
        if not present:
            return "Off", "No interface"
        first = present[0]
        maker = getattr(first, "manufacturer", "")
        name = maker.split()[0] if maker else getattr(first, "title", "Interface")
        more = f" +{len(present) - 1}" if len(present) > 1 else ""
        return "Live", f"{name} detected{more}"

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
        now_text, next_text = cue_captions(app, bar_state.get("cue_letters", 24))
        if now_text != cue_status.cget("text"):
            cue_status.configure(text=now_text, style="Now.Compact.TButton" if app.active_cue else "Compact.TButton")
        if next_text != next_status.cget("text"):
            next_status.configure(text=next_text)
        counts = {}
        for fixture in app.patch.fixtures.values():
            counts[fixture.universe] = counts.get(fixture.universe, 0) + 1
        session = getattr(app, "installation_session", None)
        live = len(set(getattr(session, "last_written_frames", {})) & set(counts)) if session else 0
        protocols = " · ".join(getattr(session, "route_protocols", [])) if session else ""
        running = bool(getattr(app.live_output, "running", False))
        set_segment("engine", "Live", "Engine online")
        set_segment("output", tone, "Output fault" if tone == "Fault" else "Output on" if running or tone == "Live"
                    else f"DMX · {state.title()}" if tone == "Armed" else "Output off")
        set_segment("blackout", "Fault" if app.patch.blackout else "Off",
                    "Blackout active" if app.patch.blackout else "Blackout off")
        set_segment("interface", *interface_text())
        hardware = getattr(app, "hardware", None)
        assigned = len(hardware.routes()[0]) if hardware is not None and not protocols else 0
        set_segment("routes", "Live" if protocols else "Off",
                    f"{protocols} · Active" if protocols else
                    f"{assigned} route{'s' if assigned != 1 else ''} assigned" if assigned else "No output routes")
        if bar_state.get("cue_keys") == 0:
            # No room for the NOW and NEXT keys (large text on a small screen): the status bar says them instead of
            # the patch size, which Hardware shows.
            now_text, next_text = cue_captions(app, 10)
            set_segment("universes", "Live", now_text)
            set_segment("fixtures", "Off", next_text)
        else:
            set_segment("universes", "Live" if live else "Off", f"Universes {live} / {len(counts)}")
            set_segment("fixtures", "Live" if counts else "Off", f"Fixtures {len(app.patch.fixtures)}")
        now=time.perf_counter()
        frames=sum(now-stamp<=1 for stamp in app.stage_frames)
        drawn = any(c is not None and c.winfo_ismapped() for c in (app.stage, dashboard, getattr(app, "deck_stage", None)))
        rate=f"Stage {frames} FPS" if frames>1 and drawn else ""
        if app.stage_rate.get()!=rate:
            app.stage_rate.set(rate)
        set_segment("preview", "Live" if rate else "Off", rate or "Preview idle")
        mode = ("Physical output session" if session or running else "Simulation · no physical output"
                if app.patch.simulation_only else "Preview only · output off")
        if hasattr(app, "session_text"):
            # Narrow windows show only the operator session; the output state is already in the bar.
            wide = root.winfo_width() / max(.5, design.scale) >= 1500
            mode = f"{mode} · {app.session_text()}" if wide else app.session_text()
        if session_status.cget("text") != mode:
            session_status.configure(text=mode)
        root.after(300, update_status)

    start = app.operator_preferences.get("start_mode", "Last used")
    if start == "Last used":
        start = app.operator_preferences.get("workspace_mode", "Program")
    shell["step"] = app.operator_preferences.get("setup_step", "Connections")
    if shell["step"] not in dict(STEPS):
        shell["step"] = "Connections"
    select("Programmer", programmer, mode="Program")
    if start in ("Live", "Setup"):
        select_mode(start)
    elif app.operator_preferences.get("workspace_page") in caption_of:
        select_mode("Program")
    dress()
    design.listeners.append(dress)
    update_status()
