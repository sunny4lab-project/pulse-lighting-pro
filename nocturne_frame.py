"""The frame of the Nocturne look (Figma Q3WOZ4nP40mqq7OaWre3Ae: 26:199, 26:432, 41:460; small windows 43:449, 43:635): the rail on the left, the
bar above and the bar below every page.

It stands in place of the control bar, the mode row, the workspace list and the status bar of the other looks while the look is Nocturne, and goes
again with it: enterprise_theme keeps those four, and nothing of them is rebuilt. No rule about lights is in here: every key calls what the
other frame's key calls.

Not in the drawing, but in Pulse, so it has a place: Automation (Perform), Lock, Operator and Help (foot of the rail), the show menu (the show's
name), what the output says (under the name), the cue on stage and the next one (beside Stop)."""
import tkinter as tk
from tkinter import ttk

import design_system as ds

# (group, ((name, label of select, caption of the page), …)); a group of one page opens it. "Setup" is the mode, not a page of the list.
GROUPS = (
    ("Perform", (("Dashboard", "Dashboard", "Dashboard"), ("Live", "Live", "Performance Deck"), ("Cues", "Show Control", "Show Control"),
                 ("Executors", "Executors", "Live Console"), ("Shows", "Shows", "Show Manager"), ("Automation", "Automation", "Music and Automation"))),
    ("Program", (("Programmer", "Programmer", "Enterprise programmer"), ("Effects", "Effects", "Effects Engine"), ("Timeline", "Timeline", "Timeline"),
                 ("Scenes", "Scenes", "Scenes and Cues"))),
    ("Stage", (("Visualizer", "Visualizer", "Enterprise programmer"), ("Design", "Visualizer", "Stage Design"))),
    ("Patch", (("Fixtures", "Fixtures", "Fixtures"), ("Universes", "Patch", "Patch Manager"))),
    ("Hardware", (("Diagnostics", "Hardware", "Network Center"), ("Setup", None, None))),
    ("Connect", (("Connect", "Integrations", "Integration Center"),)),
    ("Settings", (("Settings", "Settings", "Settings"),)),
)
FIRST = {"Perform": "Live"}                                 # what a group opens at first; later the page last used in it
BASE, RAIL, LINE = "#0a1119", "#102131", "#35536c"          # as the pages write them: base, rail and line of the look
MUTED, TEXT, ACCENT, TRACK = "#a1b4c6", "#edf6fd", "#55ebf0", "#35536c"
STEP = 5                                                    # a click beside the thumb of the master moves it so far, never all the way


def place_of(label, caption, mode):
    """(group, name) of the page that is open."""
    if mode == "Setup":
        return "Hardware", "Setup"
    entries = [(group, name, l, c) for group, items in GROUPS for name, l, c in items]
    for test in (lambda l, c: l == label and c == caption, lambda l, c: c == caption, lambda l, c: l == label):
        for group, name, l, c in entries:
            if test(l, c):
                return group, name
    return None, None


def universes(app):
    found = sorted({f.universe for f in app.patch.fixtures.values()})
    if not found:
        return "No universes"
    whole = found == list(range(found[0], found[-1] + 1))
    return f"U{found[0]}" if len(found) == 1 else f"U{found[0]}–U{found[-1]}" if whole else f"{len(found)} universes"


class Master(tk.Canvas):
    """The grand master as a slider. Beside the thumb a click only moves it a step: a slip of the hand must not make the stage jump."""

    def __init__(self, parent, variable, width):
        self.px = ds.SYSTEM.px
        super().__init__(parent, width=self.px(width), height=self.px(20), background=BASE, takefocus=True, borderwidth=0,
                         highlightthickness=1, highlightbackground=BASE, highlightcolor=ACCENT)
        self.variable, self.held = variable, None
        self.bind("<Configure>", lambda _e: self.paint())
        self.bind("<Button-1>", self.press)
        self.bind("<B1-Motion>", self.drag)
        self.bind("<ButtonRelease-1>", lambda _e: setattr(self, "held", None))
        for key, change in (("Up", 1), ("Right", 1), ("Down", -1), ("Left", -1), ("Prior", 10), ("Next", -10)):
            self.bind(f"<{key}>", lambda _e, c=change: self.move(self.value() + c))
        self.trace = variable.trace_add("write", lambda *_: self.paint())
        self.bind("<Destroy>", self.forget, add="+")

    def forget(self, _event=None):
        if self.trace is not None:
            trace, self.trace = self.trace, None
            try:
                self.variable.trace_remove("write", trace)
            except tk.TclError:
                pass

    def value(self):
        try:
            return max(0, min(100, int(self.variable.get())))
        except (tk.TclError, ValueError):
            return 100

    def move(self, value):
        value = max(0, min(100, round(value)))
        if value != self.value():
            self.variable.set(value)

    def ends(self):
        edge = self.px(8) + 3                                # the thumb and the focus line
        return edge, max(edge + 1, self.winfo_width() - edge)

    def place(self, value):
        low, high = self.ends()
        return low + (high - low) * value / 100

    def press(self, event):
        self.focus_set()
        at = self.place(self.value())
        if abs(event.x - at) <= self.px(12):
            self.held = event.x - at
        else:
            self.held = None
            self.move(self.value() + (STEP if event.x > at else -STEP))

    def drag(self, event):
        if self.held is not None:
            low, high = self.ends()
            self.move(100 * (event.x - self.held - low) / (high - low))

    def paint(self):
        try:
            self.delete("all")
        except tk.TclError:
            return
        (low, high), at, y, r = self.ends(), self.place(self.value()), self.winfo_height() / 2, self.px(8)
        wide = self.px(4)
        self.create_line(low, y, high, y, width=wide, fill=TRACK, capstyle="round")
        if at > low:
            self.create_line(low, y, at, y, width=wide, fill=ACCENT, capstyle="round")
        self.create_oval(at - r, y - r, at + r, y + r, fill=TEXT, outline=TEXT)


class Frame:
    """``do``: what the keys call, from enterprise_theme.install_chrome."""

    def __init__(self, app, do):
        self.app, self.do = app, do
        self.on, self.parts, self.job, self.size = False, (), None, None
        self.last, self.opened = {}, None
        self.old = None

    # ----- on and off -----
    def show(self):
        if self.on:
            self.build()
            return
        self.on = True
        app = self.app
        self.old = {name: getattr(app, name) for name in ("output_button", "blackout_button", "master_spin", "program_keys")}
        self.build()
        self.beat()

    def hide(self):
        if not self.on:
            return
        self.on = False
        if self.job is not None:
            self.app.r.after_cancel(self.job)
            self.job = None
        for name, value in self.old.items():
            setattr(self.app, name, value)
        for part in self.parts:
            part.destroy()
        self.parts = ()

    # ----- building -----
    def room(self):
        """Width of the bars in pixels of the drawing."""
        return self.app.r.winfo_width() / max(.5, ds.SYSTEM.scale * ds.SYSTEM.px_factor()) - 112

    def step(self):
        room = self.room()
        short = self.app.r.winfo_height() / max(.5, ds.SYSTEM.scale * ds.SYSTEM.px_factor()) < 860
        return 0 if room >= 1300 else 1 if room >= 1000 else 2 if room >= 700 else 3, short

    def build(self):
        for part in self.parts:
            part.destroy()
        root, before = self.app.r, self.do["body"]
        self.size = self.step()
        self.rail = tk.Frame(root, background=RAIL, width=ds.SYSTEM.px(112 if ds.SYSTEM.scale < 1.05 else 116))      # larger text: "Programmer", bold, with its margin
        self.top = tk.Frame(root, background=BASE, height=ds.SYSTEM.px(76 if not self.size[1] else 64))
        self.foot = tk.Frame(root, background=BASE, height=ds.SYSTEM.px(35))
        self.parts = (self.rail, self.top, self.foot)
        for part in self.parts:
            part.pack_propagate(False)
        if self.size[0] < 3:                                 # very large text on a small screen: "Menu" in the bar above instead
            self.rail.pack(side="left", fill="y", before=before)
        self.top.pack(side="top", fill="x", before=before)
        self.foot.pack(side="bottom", fill="x", before=before)
        self.build_rail()
        self.build_top()
        self.build_foot()
        # Tab goes through the frame in the order it is read, before the page.
        for part in reversed(self.parts):
            part.lower(before)
        self.painted = {}
        self.paint_page()
        self.paint()
        root.after_idle(self.paint_soon)                     # once the bars have their width: the show's name is cut to it

    def paint_soon(self):
        try:
            if self.on:
                self.app.r.update_idletasks()
                self.paint()
        except tk.TclError:
            pass

    @staticmethod
    def label(parent, text, role, colour=TEXT, back=BASE, **more):
        return tk.Label(parent, text=text, font=ds.SYSTEM.font(role), foreground=colour, background=back, borderwidth=0, padx=0, pady=0, **more)

    def key(self, parent, text, style, command, width, height, **pack):
        """A key of the drawn size. It grows with its words: they are never cut."""
        px = ds.SYSTEM.px
        button = ttk.Button(parent, text=text, style=style, command=command, width=0)
        box = tk.Frame(parent, background=str(parent.cget("background")), height=px(height), width=max(px(width), button.winfo_reqwidth()))
        box.pack_propagate(False)
        box.pack(**pack)
        button.pack(in_=box, fill="both", expand=True)
        button.lift(box)
        button.box, button.least = box, px(width)
        return button

    def say(self, button, **options):
        """Change a key only when something is different (each change draws it anew)."""
        options = {name: value for name, value in options.items() if str(button.cget(name)) != str(value)}
        if options:
            button.configure(**options)
            wanted = max(button.least, button.winfo_reqwidth())
            if int(button.box.cget("width")) != wanted:
                button.box.configure(width=wanted)

    def build_rail(self):
        px, rail, short = ds.SYSTEM.px, self.rail, self.size[1]
        self.label(rail, "PULSE", "frame.brand", back=RAIL).pack(anchor="w", padx=(px(20), 0), pady=(px(12 if short else 21), 0))
        self.label(rail, "LIGHTING PRO", "figure.frame.brand", MUTED, RAIL).pack(anchor="w", padx=(px(20), 0))
        tk.Frame(rail, background=LINE, height=1).pack(fill="x", padx=px(20), pady=(px(8 if short else 20), px(8 if short else 12)))
        self.version = self.label(rail, self.do["version"], "figure.frame.brand", MUTED, RAIL)
        self.version.pack(side="bottom", anchor="w", padx=(px(20), 0), pady=(px(2), px(8 if short else 18)))
        foot = tk.Frame(rail, background=RAIL)
        foot.pack(side="bottom", fill="x", padx=(px(17), px(9)))
        for text, name in (("Lock", "lock"), ("Operator", "switch"), ("Help", "help")):
            ttk.Button(foot, text=text, style="Sub.Rail.TButton", width=0, command=self.do[name]).pack(fill="x", pady=(0, px(1)))
        # The list scrolls when the window is short; the foot of the rail stays.
        canvas = self.canvas = tk.Canvas(rail, background=RAIL, highlightthickness=0, borderwidth=0, width=10)
        canvas.pack(fill="both", expand=True)
        self.list = tk.Frame(canvas, background=RAIL)
        item = canvas.create_window(0, 0, window=self.list, anchor="nw")

        def fit(_event=None):
            canvas.itemconfigure(item, width=canvas.winfo_width())
            canvas.configure(scrollregion=(0, 0, canvas.winfo_width(), self.list.winfo_reqheight()))
        self.list.bind("<Configure>", fit)
        canvas.bind("<Configure>", fit)
        self.groups, self.pages = {}, {}
        for group, items in GROUPS:
            button = ttk.Button(self.list, text=group, style="Rail.TButton", width=0, command=lambda g=group: self.open_group(g))
            mark = tk.Frame(button, background=ACCENT, width=px(3), height=px(26))
            subs = tk.Frame(self.list, background=RAIL)
            for name, _label, _caption in items if len(items) > 1 else ():
                sub = ttk.Button(subs, text=name, style="Sub.Rail.TButton", width=0, command=lambda g=group, n=name: self.open(g, n))
                sub.pack(fill="x", padx=(px(17), px(9)), pady=(0, px(1)))
                self.pages[group, name] = sub
            self.groups[group] = button, mark, subs
            button.pack(fill="x", padx=px(10), pady=(0, px(3 if short else 8)))

        def wheel(event):
            if canvas.yview() != (0.0, 1.0):
                delta = getattr(event, "delta", 0)
                canvas.yview_scroll((-1 if event.num == 4 or delta > 0 else 1) * max(1, abs(delta) // 120), "units")
            return "break"
        for widget in (canvas, self.list, *self.pages.values(), *(b for b, _m, _s in self.groups.values()), *(s for _b, _m, s in self.groups.values())):
            for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                widget.bind(sequence, wheel)

    def pill_picture(self, width, height):
        import depth_theme
        kept = self.app.r.__dict__.setdefault("_frame_pills", {})
        if (width, height) not in kept:
            kept[width, height] = depth_theme.picture(self.app.r, width, height, lambda c: depth_theme.rounded_pixels(
                c("panel"), c("panel"), c("bg"), width=width, height=height, radius=height / 2))
        return kept[width, height]

    def build_top(self):
        px, top, small, app = ds.SYSTEM.px, self.top, self.size[0], self.app
        tk.Frame(top, background=LINE, height=1).pack(side="bottom", fill="x")
        gap = px((18, 14, 10, 6)[small])
        self.blackout = self.key(top, "BLACKOUT", "Frame.Blackout.TButton" if small < 2 else "Small.Blackout.TButton", self.do["blackout"],
                                 (230, 190, 150, 104)[small], 46 if not self.size[1] else 42, side="right", padx=(gap, px((30, 20, 12, 8)[small])))
        meter = tk.Frame(top, background=BASE)
        meter.pack(side="right", padx=(gap, 0))
        self.percent = self.label(meter, "100%", "figure.frame.level" if small < 3 else "figure.label.bold", width=4, anchor="e")
        self.percent.pack(side="right", padx=(px(6), 0))
        slide = tk.Frame(meter, background=BASE)
        slide.pack(side="right")
        if small < 2:
            self.label(slide, "MASTER", "figure.frame.tag", MUTED).pack(anchor="w", padx=(px(8), 0))
        self.master = Master(slide, app.master, (168, 130, 96, 62)[small])
        self.master.pack()
        self.output = self.key(top, "Output: OFF", "Bar.TButton", self.do["output"], (156, 140, 112, 0)[small], 36, side="right", padx=(gap, 0))
        self.pill = None
        if small == 0:
            self.pill = self.label(top, "", "figure.frame.state", image=self.pill_picture(px(152), px(36)), compound="center")
            self.pill.pack(side="right", padx=(gap, 0))
        self.menu = None
        if small == 3:
            from workspace_layout import menu_button
            self.menu = menu_button(top, "Menu", self.menu_items, style="Bar.TButton")
            self.menu.configure(text="Menu", width=0)
            self.menu.pack(side="left", padx=(px(8), 0))
        name = tk.Frame(top, background=BASE)
        name.pack(side="left", fill="both", expand=True, padx=(px((26, 18, 10, 6)[small]), 0))
        name.pack_propagate(False)
        middle = tk.Frame(name, background=BASE)
        middle.place(x=0, rely=.5, anchor="w", relwidth=1)
        from workspace_layout import menu_button
        self.title = menu_button(middle, "", self.do["show items"], style="Title.TButton" if small < 2 else "Small.Title.TButton")
        self.title.pack(anchor="w")
        self.words = self.label(middle, "", "secondary", MUTED, anchor="w")
        self.words.pack(anchor="w", padx=(px(4), 0))
        self.name_box = name
        app.output_button, app.blackout_button, app.master_spin = self.output, self.blackout, self.master

    def build_foot(self):
        px, foot, small = ds.SYSTEM.px, self.foot, self.size[0]
        tk.Frame(foot, background=LINE, height=1).pack(side="top", fill="x")
        self.keys = tk.Frame(foot, background=BASE)
        made = [self.key(self.keys, text, style, self.do[what], width, 28, side="left", padx=(0, px(12 if small < 2 else 6)))
                for text, style, what, width in (("GO", "Go.Foot.TButton", "go", 106 if small < 3 else 70), ("Hold", "Foot.TButton", "hold", 100 if small < 3 else 62),
                                                 ("Stop", "Foot.TButton", "stop", 100 if small < 3 else 62))]
        self.app.program_keys = tuple(made)
        self.cues = ttk.Button(self.keys, text="", style="Cue.Foot.TButton", width=0, command=lambda: self.open("Perform", "Cues"))
        if small < 3:
            self.cues.pack(side="left")
        self.left = self.label(foot, "", "figure.frame.status", MUTED)
        self.right = self.label(foot, "", "figure.frame.status", MUTED)
        self.left.place(x=px(28 if small < 2 else 10), rely=.54, anchor="w")
        self.right.place(relx=1, x=-px(36 if small < 2 else 10), rely=.54, anchor="e")

    # ----- pages -----
    def menu_items(self):
        """The rail as one menu."""
        items = []
        for group, pages in GROUPS:
            for name, _label, _caption in pages:
                items.append((group if len(pages) == 1 else f"{group}  /  {name}", lambda g=group, n=name: self.open(g, n)))
            if len(pages) > 1:
                items.append(None)
        return [*items, None, ("Lock", self.do["lock"]), ("Operator", self.do["switch"]), ("Help", self.do["help"])]

    def open_group(self, group):
        items = dict((name, (label, caption)) for name, label, caption in dict(GROUPS)[group])
        name = self.last.get(group) or FIRST.get(group) or next(iter(items))
        self.open(group, name)

    def open(self, group, name):
        label, caption = next((l, c) for n, l, c in dict(GROUPS)[group] if n == name)
        self.app.select_mode("Setup") if caption is None else self.app.select_workspace(caption, label)

    def paint_page(self):
        """The rail says which page is open. Called at every change of page."""
        if not self.on:
            return
        group, name = place_of(self.app.current_workspace(), self.do["caption"](), self.app.current_mode())
        if group is not None:
            self.last[group] = name
        px = ds.SYSTEM.px
        for each, (button, mark, subs) in self.groups.items():
            chosen = each == group
            style = "Active.Rail.TButton" if chosen else "Rail.TButton"
            if button.cget("style") != style:
                button.configure(style=style)
            if chosen:
                mark.place(x=0, rely=.5, anchor="w")
                if self.pages.get((each, name)) is not None and not subs.winfo_manager():
                    subs.pack(fill="x", after=button, pady=(0, px(4)))
            else:
                mark.place_forget()
                subs.pack_forget()
        for (each, page), button in self.pages.items():
            style = "Active.Sub.Rail.TButton" if (each, page) == (group, name) else "Sub.Rail.TButton"
            if button.cget("style") != style:
                button.configure(style=style)
        self.arrange_foot()
        self.app.r.after_idle(lambda: self.see(group, name))

    def see(self, group, name):
        """The open page is in sight in a list that scrolls."""
        try:
            button = self.pages.get((group, name)) or self.groups[group][0]
            total, y = max(1, self.list.winfo_height()), button.winfo_rooty() - self.list.winfo_rooty()
            top, bottom = self.canvas.yview()
            if y / total < top or (y + button.winfo_height()) / total > bottom:
                self.canvas.yview_moveto(max(0, y / total - .1))
        except (KeyError, tk.TclError):
            pass

    def arrange_foot(self):
        """GO, Hold and Stop on every page that has none of its own: Live has a deck, Show control its keys, Setup plays nothing."""
        cues = getattr(self.app, "nocturne_cues", None)          # made after this frame
        if self.app.current_mode() == "Program" and (cues is None or cues.playback_keys() is None):
            if not self.keys.winfo_manager():
                self.keys.place(relx=.5 if self.size[0] < 2 else .42, rely=.54, anchor="center")
        else:
            self.keys.place_forget()

    # ----- what it says -----
    def beat(self):
        try:
            if self.step() != self.size:
                self.build()
            self.paint()
            self.job = self.app.r.after(250, self.beat)
        except tk.TclError:
            self.job = None

    def write(self, label, text, colour=None):
        if self.painted.get(label) != (text, colour):
            self.painted[label] = text, colour
            label.configure(text=text, **({"foreground": colour} if colour else {}))

    def cut(self, text, role, most):
        """``text`` as far as there is room, with an ellipsis."""
        measure = lambda words: int(self.app.r.tk.call("font", "measure", ds.SYSTEM.font(role), words))
        if measure(text) <= most:
            return text
        while text and measure(text + "…") > most:
            text = text[:-1]
        return text.rstrip() + "…"

    def paint(self):
        app, small = self.app, self.size[0]
        live, px = app.live_output, ds.SYSTEM.px
        waiting = bool(getattr(live, "waiting", False))
        black = app.patch.blackout
        state, colour = (("LIVE OUTPUT", "#5de1a0") if live.running else ("RECONNECTING", "#e9ba73") if waiting else ("PREVIEW ONLY", "#e9ba73"))
        if app.output_caption() == "COMMUNICATION FAULT":
            state, colour = "OUTPUT FAULT", "#ff8a9a"
        self.say(self.output, text="Output: ON" if live.running else ("Output: RECONNECTING" if small < 2 else "Output: WAIT") if waiting else "Output: OFF",
                 style="On.Bar.TButton" if live.running else "Wait.Bar.TButton" if waiting else "Bar.TButton")
        size = "Frame" if small < 2 else "Small"
        self.say(self.blackout, text="BLACKOUT" if not black else "BLACKOUT ACTIVE" if small < 2 else "BLACKOUT ON",
                 style=f"{size}.Active.Blackout.TButton" if black else f"{size}.Blackout.TButton")
        if self.pill is not None:
            self.write(self.pill, f"● {state}", colour)
        self.write(self.percent, f"{self.master.value()}%")
        room = self.name_box.winfo_width() - px(12)
        if room > px(30):
            name = app.show_name.get() or "Unsaved show"
            title = self.cut(name, "frame.title" if small < 2 else "value", room - px(26))
            if self.painted.get("title") != title:
                self.painted["title"] = title
                self.title.configure(text=f"{title}  ▾")
            words = self.do["output words"]()
            if self.pill is None:
                words = state.capitalize() if words == "Output off" else f"{state.capitalize()} · {words}"
            self.write(self.words, self.cut(words, "secondary", room))
        self.paint_foot(state)

    def paint_foot(self, state):
        app, small, px = self.app, self.size[0], ds.SYSTEM.px
        live = app.live_output.running
        first = "OUTPUT ON" if live else "OUTPUT FAULT" if state == "OUTPUT FAULT" else "RECONNECTING" if state == "RECONNECTING" else "OUTPUT OFF"
        count = len(app.patch.fixtures)
        lights = f"{count} fixture{'' if count == 1 else 's'}"
        left = [first, f"{universes(app)}{'' if live else ' preview'}", lights, self.do["interface words"]()]
        operators = app.operators
        right = app.session_text() if operators.enabled else f"25 Hz target   /   {self.do['clock']()}"
        shown = bool(self.keys.winfo_manager())
        middle = self.keys.winfo_reqwidth() if shown else 0
        whole = self.foot.winfo_width()
        if whole <= 1:
            return
        at = whole * (.5 if small < 2 else .42)
        most = (at - middle / 2 if shown else whole * .62) - px(28 if small < 2 else 10) - px(12)
        words = "   ·   ".join(left)
        measure = lambda text: int(app.r.tk.call("font", "measure", ds.SYSTEM.font("figure.frame.status"), text))
        while len(left) > 1 and measure(words) > most:
            left.pop()
            words = "   ·   ".join(left)
        self.write(self.left, self.cut(words, "figure.frame.status", most), "#ff8a9a" if first == "OUTPUT FAULT" else "#5de1a0" if live else MUTED)
        rest = whole - (at + middle / 2 if shown else px(40) + min(most, measure(words))) - px(36 if small < 2 else 10) - px(12)
        self.write(self.right, right if measure(right) <= rest else self.cut(right, "figure.frame.status", rest) if operators.enabled and rest > px(60) else "")
        if shown and small < 3:
            now, following = self.do["cues"](14 if small == 0 else 10 if small == 1 else 8)
            words = f"{now}   {following}" if small < 2 else following
            if str(self.cues.cget("text")) != words:
                self.cues.configure(text=words)
