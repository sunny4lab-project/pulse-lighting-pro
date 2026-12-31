"""The Show Control page of the Nocturne look (Figma 36:490): the cues of a stack, their times, and playback.

It drives the console's own commands: the same GO, permission, blackout and undo as everywhere. "Detailed view" opens the page the other looks have, with
output checks, the fault notice, universes and overrides; nothing of it is gone.

Different from the drawing: there is no "Import", since Pulse cannot take cues from another file. A click chooses a cue to edit, a double click plays it.
What was typed for a cue and not yet stored with "Update cue" is kept while another one is looked at."""
import time
import tkinter as tk
from tkinter import ttk

import cue_playback
import design_system as ds
from nocturne_live import ACCENT, BASE, CARD, DOCK, LINE, MUTED, RAISED, SUB, TEXT, WARN, say, words
from nocturne_record import PLACES, RecordCue, Switch, seconds
from workspace_layout import menu_button

STATES = {"Complete": ("Played", SUB), "On stage": ("On stage", ACCENT), "Next": ("Next", WARN), "Queued": ("Ready", SUB), "Stack position": ("Last played here", SUB)}
TIMES = (("fade_in", "Fade in (s)"), ("fade_out", "Fade out (s)"), ("delay", "Delay (s)"), ("follow", "Follow (s)"))
CAPTION, HINT = "Show Control", "Manage and play cue stacks with precise timing."
# Where a column begins, of 940 as drawn, and from which width of the list it is shown.
COLUMNS = (("CUE", 20, 0), ("NAME", 94, 0), ("IN", 294, 420), ("OUT", 369, 420), ("FOLLOW", 444, 560), ("LOOK / FX", 548, 690), ("STATUS", 758, 0))


def look_of(app, key):
    """What a cue brings beside the light values: its pixel look and its effects, by name. "—" when there is nothing."""
    found = [app.pixel_looks["cues"].get(f"{key[0]}:{key[1]}") or ""]
    found += [str(layer.get("name") or layer.get("shape") or "Effect").split(" · ")[-1] for layer in app.cue_effects.get(key, ())]
    found = list(dict.fromkeys(name for name in found if name))
    return ", ".join(found) or "—"


class CueList(tk.Canvas):
    """The rows. Only those in sight are drawn, so a stack of a thousand cues costs no more than one of ten."""

    def __init__(self, parent, page, row):
        super().__init__(parent, background=CARD, highlightthickness=1, highlightbackground=CARD, highlightcolor=ACCENT, borderwidth=0, width=10, height=10, takefocus=1)
        self.page, self.row, self.rows, self.chosen, self.first, self.drawn = page, row, [], None, 0.0, None
        self.bind("<Configure>", lambda _e: self.paint())
        self.bind("<Button-1>", self.press)
        self.bind("<Double-Button-1>", lambda e: self.at(e.y) is not None and page.play(self.at(e.y)))
        for key, step in (("Up", -1), ("Down", 1), ("Prior", -8), ("Next", 8), ("Home", -10 ** 6), ("End", 10 ** 6)):
            self.bind(f"<{key}>", lambda _e, s=step: self.move(s) or "break")
        self.bind("<MouseWheel>", lambda e: self.scroll((-1 if e.delta > 0 else 1) * max(1, abs(e.delta) // 120)) or "break")
        self.bind("<Button-4>", lambda _e: self.scroll(-1) or "break")
        self.bind("<Button-5>", lambda _e: self.scroll(1) or "break")

    def head(self):
        return ds.SYSTEM.px(42)

    def room(self):
        """How many rows are in sight."""
        return max(1.0, (self.winfo_height() - self.head()) / self.row)

    def show(self, rows, chosen):
        self.rows, self.chosen = rows, chosen
        self.paint()

    def scroll(self, rows):
        self.first += rows
        self.paint()

    def see(self, index):
        room = int(self.room())
        if index < self.first or index > self.first + room - 1:
            self.first = index if index < self.first else index - room + 1
            self.paint()

    def at(self, y):
        index = int((y - self.head()) / self.row + self.first)
        return index if y >= self.head() and 0 <= index < len(self.rows) else None

    def press(self, event):
        self.focus_set()
        index = self.at(event.y)
        if index is not None:
            self.page.pick(index)

    def move(self, step):
        if self.rows:
            index = max(0, min(len(self.rows) - 1, (self.chosen if self.chosen is not None else -1 if step > 0 else 0) + step))
            self.page.pick(index)
            self.see(index)

    def cut(self, text, font, most):
        measure = lambda words: int(self.tk.call("font", "measure", font, words))
        if measure(text) <= most:
            return text
        while text and measure(text + "…") > most:
            text = text[:-1]
        return text.rstrip() + "…"

    def paint(self):
        wide, high = self.winfo_width(), self.winfo_height()
        if wide <= 2:
            return
        self.first = max(0.0, min(float(self.first), len(self.rows) - self.room()))
        begin = int(self.first)
        lines = {index: self.page.line(self.rows[index]) for index in range(begin, min(len(self.rows), begin + int(self.room()) + 2))}
        now = wide, high, self.first, self.chosen, len(self.rows), lines, ds.SYSTEM.scale
        if now == self.drawn:
            return
        self.drawn = now
        self.delete("all")
        px, factor = ds.SYSTEM.px, max(.5, ds.SYSTEM.scale * ds.SYSTEM.px_factor())
        shown = [(name, start) for name, start, least in COLUMNS if wide / factor >= least]
        drawn_wide = 940.0
        if len(shown) < len(COLUMNS):                            # fewer columns: the name takes what they leave
            widths = {"CUE": 74, "NAME": 230, "IN": 66, "OUT": 66, "FOLLOW": 100, "LOOK / FX": 210, "STATUS": 150}
            at, places = 20.0, []
            for name, _start in shown:
                places.append((name, at))
                at += widths[name]
            shown, drawn_wide = places, at + 10
        places = [(name, start * wide / drawn_wide) for name, start in shown]
        ends = [start for _n, start in places[1:]] + [wide - px(8)]
        tag, plain, number = (str(ds.SYSTEM.font(role)) for role in ("figure.frame.tag", "body", "figure.frame.status"))
        for (name, x), end in zip(places, ends):
            self.create_text(x, self.head() / 2, text=self.cut(name, tag, end - x - px(6)), anchor="w", font=tag, fill=MUTED)
        self.create_line(px(16), self.head(), wide - px(16), self.head(), fill=LINE)
        if not self.rows:
            self.create_text(px(20), self.head() + px(34), anchor="w", width=wide - px(40), font=plain, fill=MUTED,
                             text="No cues here yet. Press Record cue to store the lights as they are now.")
            return
        for index, values in lines.items():
            top = self.head() + (index - self.first) * self.row
            if top + self.row > high + self.row or top < self.head() - 1:
                continue
            if index == self.chosen:
                self.create_rectangle(px(8), top + px(3), wide - px(8), top + self.row - px(3), fill=RAISED, outline="")
                self.create_rectangle(px(8), top + px(8), px(11), top + self.row - px(8), fill=ACCENT, outline="")
            for (name, x), end in zip(places, ends):
                text, colour = values[name]
                font = number if name == "CUE" else plain
                self.create_text(x, top + self.row / 2, text=self.cut(text, font, end - x - px(6)), anchor="w", font=font, fill=colour)
            self.create_line(px(20), top + self.row, wide - px(20), top + self.row, fill=LINE)
        if len(self.rows) > self.room():                         # how far down the list is
            whole = high - self.head() - px(8)
            size = max(px(24), whole * self.room() / len(self.rows))
            top = self.head() + px(4) + (whole - size) * self.first / max(1.0, len(self.rows) - self.room())
            self.create_line(wide - px(4), top, wide - px(4), top + size, width=px(4), capstyle="round", fill=LINE)


class Cues:
    def __init__(self, page, app):
        self.page, self.app, self.deck = page, app, app.performance_deck
        self.on, self.simple, self.box, self.job, self.size = False, True, None, None, None
        self.picked, self.touched, self.drafts, self.loaded = None, False, {}, None        # picked: (place in the list, cue)
        self.filling, self.message, self.until, self.recorder = False, "", 0.0, None
        self.back_key = ttk.Button(app.show_control.actions, text="Simple view", style="Compact.TButton", command=self.back)

    # ----- with the look -----
    def show(self):
        self.on = True
        if self.box is not None:
            self.build()
        if self.job is None:
            self.beat()

    def hide(self):
        self.on = False
        if self.job is not None:
            self.app.r.after_cancel(self.job)
            self.job = None
        if self.box is not None:
            self.box.destroy()
            self.box = None

    def tab(self, tab, label):
        """The page that opens for "Show Control": this one, or the detailed one."""
        detailed = self.on and not self.simple and label == CAPTION
        if detailed != bool(self.back_key.winfo_manager()):
            self.back_key.pack(side="right", padx=(0, ds.SYSTEM.px(8))) if detailed else self.back_key.pack_forget()
        if not self.on or label != CAPTION or not self.simple:
            return tab
        if self.box is None:
            self.build()
        else:
            self.refresh()
        return self.page

    def detailed(self):
        self.simple = False
        self.app.select_workspace(CAPTION)

    def back(self):
        self.simple = True
        self.app.select_workspace(CAPTION)

    def step(self):
        factor = max(.5, ds.SYSTEM.scale * ds.SYSTEM.px_factor())
        wide, high = self.page.winfo_width() / factor, self.page.winfo_height() / factor
        if wide <= 2:
            return self.size if self.size is not None else 0
        return 2 if wide < 860 or high < 530 else 1 if wide < 1230 or high < 780 else 0

    # ----- building -----
    def build(self):
        if self.box is not None:
            self.box.destroy()
        px = ds.SYSTEM.px
        self.size = small = self.step()
        self.loaded = None
        self.box = body = tk.Frame(self.page, background=BASE)
        self.box.pack(fill="both", expand=True)
        self.box._own_colours = True
        if small == 2:
            from workspace_layout import FitScroll
            self.scroll = FitScroll(self.box, min_width=300, min_height=640, sideways=False)
            self.scroll.shell.pack(fill="both", expand=True)
            body = self.scroll.content
            body.configure(background=BASE)
        body._own_layout = True
        edge, gap = px((30, 16, 8)[small]), px((16, 10, 8)[small])
        body.columnconfigure(0, weight=1)
        body.rowconfigure(2, weight=1)
        self.build_head(body, edge, small)
        self.build_stack(body, edge, gap, small)
        middle = tk.Frame(body, background=BASE)
        middle.grid(row=2, column=0, sticky="nsew", padx=edge)
        middle._own_layout = True
        middle.rowconfigure(0, weight=1)
        middle.columnconfigure(0, weight=1)
        self.list = CueList(middle, self, px((66, 46, 40)[small]))
        side = tk.Frame(middle, background=CARD)
        if small == 2:
            self.list.configure(height=px(240))
            self.list.grid(row=0, column=0, sticky="nsew")
            side.grid(row=1, column=0, sticky="ew", pady=(gap, 0))
        else:
            self.list.grid(row=0, column=0, sticky="nsew")
            side.grid(row=0, column=1, sticky="nsew", padx=(px(20 if small == 0 else 12), 0))
            middle.columnconfigure(1, minsize=px(404 if small == 0 else 330))
        self.build_side(side, small)
        self.go = self.hold = self.stop = None
        if small < 2:                                            # a very small window scrolls: there the bar below keeps GO, Hold and Stop in sight
            self.build_transport(body, edge, gap, small)
        self.refresh()
        self.app.nocturne_frame.arrange_foot()

    def playback_keys(self):
        """(GO, Hold, Stop) of this page while it is open and has them; None otherwise."""
        return (self.go, self.hold, self.stop) if self.on and self.simple and self.box is not None and self.go is not None and self.app.current_workspace() == CAPTION else None

    def build_head(self, body, edge, small):
        px = ds.SYSTEM.px
        head = tk.Frame(body, background=BASE)
        head.grid(row=0, column=0, sticky="ew", padx=edge, pady=(px((18, 10, 6)[small]), px((14, 10, 6)[small])))
        self.record = ttk.Button(head, text="Record cue", style="Primary.Compact.TButton", command=self.record_cue)
        self.record.pack(side="right")
        ttk.Button(head, text="Detailed view" if small < 2 else "Details", style="Compact.TButton", width=0, command=self.detailed).pack(side="right", padx=(0, px(10)))
        title = tk.Frame(head, background=BASE)
        title.pack(side="left", fill="x", expand=True)
        words(title, "Show control", "nocturne.page" if small == 0 else "display" if small == 1 else "subheading", anchor="w").pack(fill="x")
        self.note = words(title, "", "body", MUTED, anchor="w", width=1)
        self.note.pack(fill="x")

    def build_stack(self, body, edge, gap, small):
        px = ds.SYSTEM.px
        bar = tk.Frame(body, background=DOCK)
        bar.grid(row=1, column=0, sticky="ew", padx=edge, pady=(0, gap))
        self.stack_name = words(bar, "", "nocturne.section" if small == 0 else "section", back=DOCK)
        self.stack_name.pack(side="left", padx=(px(20 if small < 2 else 10), px(16)), pady=px((13, 9, 6)[small]))
        self.stack = menu_button(bar, "Stack", self.stack_items, style="Compact.TButton")
        self.stack.configure(width=0)
        self.stack.pack(side="left", padx=(0, px(10)))
        ttk.Button(bar, text="New stack", style="Compact.TButton", width=0, command=self.new_stack).pack(side="left", padx=(0, px(10)))
        self.where = words(bar, "", "figure.frame.status", ACCENT, DOCK)
        self.where.pack(side="right", padx=px(20 if small < 2 else 10))

    def build_side(self, side, small):
        px = ds.SYSTEM.px
        inner = self.side = tk.Frame(side, background=CARD)
        inner.pack(fill="both", expand=True, padx=px(20 if small == 0 else 14), pady=px((16, 10, 8)[small]))
        self.title = words(inner, "", "nocturne.section" if small == 0 else "section", back=CARD, anchor="w", width=1)
        self.title.pack(fill="x")
        if small == 0:
            words(inner, "Timing and playback", "secondary", MUTED, CARD, anchor="w").pack(fill="x", pady=(px(4), 0))
        self.fields, self.names, self.entries = {}, {}, {}
        grid = tk.Frame(inner, background=CARD)
        grid.pack(fill="x", pady=(px((14, 8, 6)[small]), 0))
        across = 2 if small == 0 else 4                          # smaller windows: the four times side by side, so that the keys below stay in sight
        for column in range(across):
            grid.columnconfigure(column, weight=1, uniform="field")
        places = [("name", "Cue name", 0, 0, across)] + [(key, text if small == 0 else text.removesuffix(" (s)"), 2 + 2 * (n // across), n % across, 1) for n, (key, text) in enumerate(TIMES)]
        gap = px(20 if small == 0 else 8)
        for key, text, row, column, span in places:
            room = (0, 0) if span == across else (gap * column // across, gap - gap * (column + 1) // across)
            self.names[key] = words(grid, text, "label", MUTED, CARD, anchor="w")
            self.names[key].grid(row=row, column=column, columnspan=span, sticky="ew", padx=room)
            self.fields[key] = tk.StringVar(grid)
            self.entries[key] = entry = ttk.Entry(grid, textvariable=self.fields[key], width=6 if small == 0 else 4)
            entry.grid(row=row + 1, column=column, columnspan=span, sticky="ew", padx=room, pady=(px(4), px((12, 8, 6)[small])), ipady=px(4 if small == 0 else 0))
            entry.bind("<Return>", lambda _e: self.update_cue())
            self.fields[key].trace_add("write", lambda *_a: self.typed())
        row = tk.Frame(inner, background=CARD)
        row.pack(fill="x", pady=(px((6, 2, 2)[small]), px((14, 8, 6)[small])))
        self.after = tk.BooleanVar(inner, False)
        self.after_words = words(row, "Run after previous cue", "label", back=CARD)
        self.after_words.pack(side="left")
        self.switch = Switch(row, self.after, self.run_after)
        self.switch.pack(side="right")
        self.update = ttk.Button(inner, text="Update cue", style="Primary.Compact.TButton", command=self.update_cue)
        self.update.pack(fill="x")
        keys = tk.Frame(inner, background=CARD)
        keys.pack(fill="x", pady=(px(12 if small == 0 else 8), 0))
        keys._own_layout = True
        self.double = ttk.Button(keys, text="Duplicate", style="Compact.TButton", width=1, command=self.duplicate)
        self.remove = ttk.Button(keys, text="Remove", style="Compact.TButton", width=1, command=self.remove_cue)
        for column, key in enumerate((self.double, self.remove)):
            keys.columnconfigure(column, weight=1, uniform="keys")
            key.grid(row=0, column=column, sticky="ew", padx=(0, px(10)) if column == 0 else (px(10), 0))
        self.told = words(inner, "", "secondary", MUTED, CARD, anchor="nw", justify="left", height=2)
        self.told.pack(fill="x", pady=(px(8), 0))
        self.told.bind("<Configure>", lambda e: str(self.told.cget("wraplength")) != str(max(80, e.width - 2)) and self.told.configure(wraplength=max(80, e.width - 2)))

    def build_transport(self, body, edge, gap, small):
        px = ds.SYSTEM.px
        dock = tk.Frame(body, background=DOCK)
        dock.grid(row=3, column=0, sticky="ew", padx=edge, pady=(px((20, 10, 8)[small]), px((22, 12, 6)[small])))
        inner = tk.Frame(dock, background=DOCK)
        inner.pack(fill="x", padx=px(20), pady=px((22, 10)[small]))
        inner._own_layout = True
        self.now = self.next = None
        for column, (what, tag, colour) in enumerate((("now", "ON STAGE", MUTED), ("next", "NEXT", WARN))):
            box = tk.Frame(inner, background=DOCK)
            box.grid(row=0, column=column, sticky="ew", padx=(0, px(12)))
            words(box, tag, "figure.frame.tag", colour, DOCK, anchor="w").pack(fill="x")
            name = words(box, "", "nocturne.cue" if small == 0 else "value", back=DOCK, anchor="w", width=1)
            name.pack(fill="x", pady=(px(4), 0))
            setattr(self, what, name)
        tight = "" if small == 0 else "Tight."
        self.go = ttk.Button(inner, text="GO", style="Deck.Big.Go.TButton" if small == 0 else "Tight.Big.Go.TButton", width=1, command=self.deck.go)
        self.hold = ttk.Button(inner, text="Hold", style=f"{tight}Deck.TButton", width=1, command=self.deck.hold)
        self.previous = ttk.Button(inner, text="Back", style=f"{tight}Deck.TButton", width=1, command=self.deck.previous)
        self.stop = ttk.Button(inner, text="Stop", style=f"{tight}Deck.TButton", width=1, command=self.deck.stop)
        for sequence in ("<space>", "<Return>"):
            self.go.bind(sequence, lambda _e: self.deck.go() or "break")
        for column, share in enumerate((280, 316, 270, 136, 136, 148)):        # as drawn
            inner.columnconfigure(column, weight=share, uniform="dock")
        for column, key in enumerate((self.go, self.hold, self.previous, self.stop), 2):
            key.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 2 else px(12), 0))
        inner.rowconfigure(0, minsize=px(78 if small == 0 else 58))

    # ----- choosing -----
    def stack_items(self):
        """The deck's own list, without the entry that leads here."""
        def then(command):
            return lambda: (command(), self.forget_choice())
        return [(entry[0], then(entry[1])) for entry in self.deck.stack_items() if entry is not None and not entry[0].startswith("Cue stack settings")]

    def forget_choice(self):
        self.picked, self.touched = None, False
        self.refresh()

    def order(self):
        return self.app.cue_order()

    def key(self):
        return self.picked[1] if self.picked is not None else None

    def pick(self, index):
        order = self.order()
        if 0 <= index < len(order):
            self.picked, self.touched = (index, order[index]), True
            self.refresh()

    def play(self, index):
        """Double click: the cue plays at once, as in the list of the detailed page."""
        order = self.order()
        if 0 <= index < len(order):
            stack = self.app.resolved_stack()
            self.app.timeline_jump(index) if stack == "timeline" else self.app.go_cue(order[index], stack=stack or None)
            self.refresh()

    def keep_choice(self, rows):
        """The chosen cue stays chosen when the list changes; before a person chooses, the next cue is shown, as drawn."""
        order = [row[1] for row in rows]
        if self.touched and self.picked is not None:
            index, key = self.picked
            if index < len(order) and order[index] == key:
                return
            if key in order:
                self.picked = order.index(key), key
                return
            self.touched = False
        index = next((n for n, row in enumerate(rows) if row[4] == "Next"), 0)
        self.picked = (index, order[index]) if order else None

    # ----- the fields -----
    def stored(self, key):
        timing = self.app.cue_timing.get(key, {})
        shown = {"name": self.app.cue_names.get(key, "")}
        for name, _words in TIMES:
            value = timing.get(name)
            shown[name] = ("None" if name == "follow" else "0" if name == "delay" else "") if value is None else f"{value:g}"
        return shown

    def typed(self):
        key = self.key()
        if self.filling or key is None or self.loaded is None or self.loaded[0] != key:
            return
        now = {name: variable.get() for name, variable in self.fields.items()}
        if now == self.stored(key):
            self.drafts.pop(key, None)
        else:
            self.drafts[key] = now

    def fill(self):
        """The fields of the chosen cue. What a person is typing is never written over; it is written anew only when the cue changed elsewhere (Undo)."""
        key = self.key()
        stored = self.stored(key) if key is not None else {name: "" for name in self.fields}
        now = key, stored
        if now == self.loaded:
            return
        shown = self.drafts.get(key, stored)
        self.loaded, self.filling = now, True
        try:
            for name, variable in self.fields.items():
                if variable.get() != shown[name]:
                    variable.set(shown[name])
        finally:
            self.filling = False

    def tell(self, text, bad=False):
        self.message, self.until, self.bad = text, time.monotonic() + 10, bad
        self.speak()

    bad = False

    def speak(self):
        key = self.key()
        if self.message and time.monotonic() < self.until:
            text, colour = self.message, WARN if self.bad else SUB
        elif key in self.drafts:
            text, colour = "Not stored yet. Update cue keeps the name and the times; the light stays as it was recorded.", WARN
        else:
            text, colour = "", MUTED
        say(self.told, text=text, foreground=colour)

    def name_of(self, key):
        from show_control import cue_label
        return cue_label(self.app, key)

    def before(self, key):
        """The cue whose follow time starts this one: the one before it in its own stack."""
        own = sorted(k for k in self.app.cues if k[0] == key[0])
        index = own.index(key) if key in own else 0
        return own[index - 1] if index > 0 else None

    # ----- what the keys do -----
    def change(self, action):
        """One undo step; False when this person may not. A follow that was waiting ends when its time was taken away."""
        if self.app.edit_show(action) is None:
            self.tell("Sign in with an account that can record.", bad=True)
            return False
        waiting = self.app.follow_at
        if waiting is not None and self.app.cue_timing.get(waiting[1], {}).get("follow") is None:
            self.app.follow_at = None
        return True

    def update_cue(self):
        from show_project import validate_cue_name
        app, key = self.app, self.key()
        if key not in app.cues:
            return False
        typed = {name: variable.get().strip() for name, variable in self.fields.items()}
        try:
            name = validate_cue_name(typed["name"]) if typed["name"] else ""
            timing = {}
            for what, text in TIMES:
                text = text.removesuffix(" (s)")
                timing[what] = None if what.startswith("fade") and not typed[what] else seconds(typed[what] or "0", text) if what != "follow" else seconds(typed[what], text, none=True)
            timing = cue_playback.validate_timing(timing)
        except ValueError as error:
            self.tell(str(error), bad=True)
            return False

        def action():
            app.cue_timing[key] = timing
            app.cue_names.pop(key, None)
            if name:
                app.cue_names[key] = name
            app.refresh_executor_labels()
        if not self.change(action):
            return False
        self.drafts.pop(key, None)
        self.loaded = None
        self.tell(f"{self.name_of(key)} is stored: name and times. The light is as it was recorded.")
        self.refresh()
        return True

    def run_after(self):
        """The switch: does the cue before lead into this one by itself? That is the follow time of the cue before."""
        app, key = self.app, self.key()
        before = self.before(key) if key in app.cues else None
        if before is None or app.resolved_stack() == "timeline":
            return
        on = app.cue_timing.get(before, {}).get("follow") is None

        def action():
            app.cue_timing[before] = cue_playback.validate_timing({"fade_in": None, "fade_out": None, "delay": 0.0, **app.cue_timing.get(before, {}), "follow": 0.0 if on else None})
        if self.change(action):
            if before in self.drafts:
                self.drafts[before]["follow"] = "0" if on else "None"
            self.tell(f"It begins by itself when {self.name_of(before)} has faded in. For a pause between them, set Follow there." if on else "It waits for GO.")
        self.refresh()

    def duplicate(self):
        import copy
        app, key = self.app, self.key()
        if key not in app.cues:
            return None
        slot = next((n for n in range(PLACES) if (key[0], n) not in app.cues), None)
        if slot is None:
            self.tell(f"Stack {key[0]} is full: it holds {PLACES} cues. Remove one, or record into another stack.", bad=True)
            return None
        if self.timeline_busy():
            return None
        made, sequence = (key[0], slot), app.resolved_stack() == "timeline"
        name = app.cue_names.get(key, "")

        def action():
            import timeline_model
            app.cues[made] = {light: dict(values) for light, values in app.cues[key].items()}
            for store in (app.cue_effects, app.cue_timing, app.patch.dynamic_cues):
                if key in store:
                    store[made] = copy.deepcopy(store[key])
            if name:
                app.cue_names[made] = f"{name[:35]} copy"
            look = app.pixel_looks["cues"].get(f"{key[0]}:{key[1]}")
            if look:
                app.pixel_looks["cues"][f"{made[0]}:{made[1]}"] = look
            if sequence:
                at = self.picked[0]
                app.cue_stack = timeline_model.insert(app.cue_stack, made, at + 1, 0.0)[0]
                app.timeline_refresh()
            app.refresh_executor_labels()
        if not self.change(action):
            return None
        self.tell(f"{self.name_of(made)} is cue {slot + 1} of stack {key[0]}. Undo takes it away.")
        order = self.order()
        self.picked, self.touched = (order.index(made), made) if made in order else self.picked, True
        self.refresh()
        return made

    def timeline_busy(self):
        if self.app.resolved_stack() == "timeline" and self.app.timeline_status()["running"]:
            self.tell("The timeline is playing. Stop it first.", bad=True)
            return True
        return False

    def remove_cue(self):
        app, key = self.app, self.key()
        if key not in app.cues or self.timeline_busy():
            return False
        name = self.name_of(key)
        if app.resolved_stack() == "timeline":                   # only out of the sequence: the cue may be played elsewhere
            import timeline_model
            index = self.picked[0]

            def action():
                app.cue_stack = timeline_model.remove(app.cue_stack, index)
                app.timeline_refresh()
            if not self.change(action):
                return False
            self.tell(f"{name} is out of the timeline. The cue itself stays. Undo brings it back.")
        else:
            if not app.command_allowed("record"):
                self.tell("Sign in with an account that can record.", bad=True)
                return False
            if not app.delete_cue(key):
                return False
            self.tell(f"{name} is removed; the lights stay as they are. Undo brings it back.")
        self.drafts.pop(key, None)
        self.touched = False
        self.refresh()
        return True

    def record_cue(self, bank=None):
        if self.recorder is not None and self.recorder.window.winfo_exists():
            self.recorder.window.lift()
            return self.recorder
        if not self.app.command_allowed("record"):
            return None
        stack = self.app.resolved_stack()
        self.recorder = RecordCue(self.app, self.recorded, bank or (stack if type(stack) is int and stack else None))
        return self.recorder

    def new_stack(self):
        """A stack is there as soon as it holds a cue, so its first one is recorded. What GO plays does not change by it."""
        used = {bank for bank, _slot in self.app.cues}
        return self.record_cue(next(b for b in range(1, 10000) if b not in used))

    def recorded(self, key):
        order = self.order()
        if key in order:
            self.picked, self.touched = (order.index(key), key), True
        self.loaded = None
        self.drafts.pop(key, None)
        self.tell(f"{self.name_of(key)} is recorded as cue {key[1] + 1} of stack {key[0]}." + ("" if key in order else " Choose that stack to play it."))
        self.refresh()

    # ----- what it says -----
    def beat(self):
        try:
            if self.box is not None and self.page.winfo_viewable():
                if self.step() != self.size:
                    self.build()
                self.refresh()
            self.job = self.app.r.after(150 if self.app.transition is not None else 300, self.beat)
        except tk.TclError:
            self.job = None

    def line(self, row):
        """The cells of a row: {column: (text, colour)}."""
        app, (number, key, name, _time, state, _trigger) = self.app, row
        timing = app.cue_timing.get(key, {})
        try:
            fade_in, fade_out, _delay, follow = cue_playback.timing_for(app, key)
        except (tk.TclError, ValueError):
            fade_in = fade_out = follow = None
        shown = lambda what, value: ("—", SUB) if value is None else (f"{value:.1f}", SUB if timing.get(what) is not None else MUTED)      # muted: the usual time of the console
        text, colour = STATES[state]
        wait = app.resolved_stack() == "timeline"
        return {"CUE": (f"{number:02}", TEXT), "NAME": (name, SUB), "IN": shown("fade_in", fade_in), "OUT": shown("fade_out", fade_out),
                    "FOLLOW": (f"at {_time}", MUTED) if wait else ("—" if follow is None else f"{follow:g} s", SUB), "LOOK / FX": (look_of(app, key), SUB), "STATUS": (text, colour)}

    def refresh(self):
        if self.box is None:
            return
        from show_control import cue_rows
        app = self.app
        rows = cue_rows(app)
        self.keep_choice(rows)
        for key in [key for key in self.drafts if key not in app.cues]:
            del self.drafts[key]
        now, following = (next((r for r in rows if r[4] == state), None) for state in ("On stage", "Next"))
        paused, held, timeline = app.cue_advance_paused(), app.hold_started is not None, app.resolved_stack() == "timeline"
        progress, _share = self.deck.cue_progress()
        say(self.stack_name, text=self.deck.stack_caption().replace("Cue stack", "Stack"))
        say(self.where, text="OUTPUT FAULT  /  GO PAUSED. SEE DETAILED VIEW" if paused else f"ACTIVE CUE {f'{now[0]:02}' if now else '––'}  /  NEXT {f'{following[0]:02}' if following else '––'}",
            foreground="#ff8a9a" if paused else ACCENT)
        say(self.note, text=progress or getattr(app, "show_message", "") or HINT, foreground=WARN if held else MUTED)
        self.list.show(rows, self.picked[0] if self.picked else None)
        # the chosen cue
        key = self.key()
        self.fill()
        say(self.title, text=f"Cue {rows[self.picked[0]][0]:02}  /  {rows[self.picked[0]][2]}" if key is not None else "No cue is chosen")
        usual = self.usual()
        for name, text in TIMES[:2]:
            text = text if self.size == 0 else text.removesuffix(" (s)")
            say(self.names[name], text=text if key is None or self.fields[name].get().strip() else f"{text}, usual {usual[name]}" if self.size == 0 else f"usual {usual[name]}")
        before = self.before(key) if key is not None else None
        on = before is not None and app.cue_timing.get(before, {}).get("follow") is not None
        if self.after.get() != on:
            self.after.set(on)
        can = before is not None and not timeline
        self.switch.enable(can)
        say(self.after_words, text="The timeline sets when it runs" if timeline and key is not None else "Run after previous cue", foreground=TEXT if can else MUTED)
        for widget in (self.update, self.double, self.remove, *self.entries.values()):
            widget.state(["!disabled"] if key is not None else ["disabled"])
        if timeline:
            self.entries["follow"].state(["disabled"])
        self.speak()
        if self.go is None:
            return
        label = lambda row, none: f"{row[0]:02} {row[2]}" if row else none
        say(self.now, text=label(now, "No cue running"))
        say(self.next, text=label(following, "End of stack" if rows else "No cues yet"))
        name = following[2] if following else ""
        say(self.go, text="GO PAUSED" if paused else self.go_words(name))
        self.go.state(["disabled"] if paused or not rows else ["!disabled"])
        self.previous.state(["!disabled"] if now is not None and now[0] > 1 else ["disabled"])
        tight = "" if self.size == 0 else "Tight."
        say(self.hold, text="Resume" if held else "Hold", style=f"{tight}Active.Deck.TButton" if held else f"{tight}Deck.TButton")

    def go_words(self, name):
        """GO and the name of the next cue, as much of it as the key has room for."""
        style, look = ttk.Style(self.go), str(self.go.cget("style"))
        font, padding = style.lookup(look, "font"), self.go.tk.splitlist(style.lookup(look, "padding") or 0)
        room = self.go.winfo_width() - 2 * int(float(str(padding[0]))) - ds.SYSTEM.px(4)
        measure = lambda text: int(self.go.tk.call("font", "measure", font, text))
        if room <= 1 or not name:
            return "GO"
        for between in ("  →  ", " → "):
            if measure(f"GO{between}{name}") <= room:
                return f"GO{between}{name}"
        while name and measure(f"GO → {name}…") > room:
            name = name[:-1].rstrip()
        return f"GO → {name}…" if len(name) > 2 else "GO"

    def usual(self):
        found = {}
        for name, variable in (("fade_in", self.app.fade_seconds), ("fade_out", self.app.fade_out_seconds)):
            try:
                found[name] = f"{float(variable.get()):g}"
            except (tk.TclError, ValueError):
                found[name] = "–"
        return found
