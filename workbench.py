"""Building blocks of the large-rig pages (Figma 90:1209 to 90:2305): the page itself, rows of choices, and a table that
draws only the lines that are seen, so eight thousand lights cost as much as twenty.

Colours are the drawn palette (design_system.DRAWN) and follow the theme; sizes are Figma pixels and follow the text size."""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import design_system as ds
import responsive
import ui_kit
from enterprise_theme import workspace_header
from workspace_layout import FitScroll, M

GOOD, WARN, BAD = M.good, M.warn, M.bad
HEAD = "#0a1520"


class Page:
    """A workspace of its own in the notebook: header with title, live line and keys, and a body that scrolls on a small window."""

    def __init__(self, tabs, caption, crumb, title, words, min_height):
        frame = self.frame = ttk.Frame(tabs, style="Page.TFrame")
        tabs.add(frame, text=caption)
        self.scroll = FitScroll(frame, min_height=min_height, sideways=False)
        self.scroll.shell.pack(fill="both", expand=True)
        self.actions = workspace_header(self.scroll.content, crumb, title, words)
        self.words = self.actions.subtitle
        self.crumb = self.words.master.winfo_children()[0]
        self.body = ttk.Frame(self.scroll.content, padding=(8, 0, 8, 8))
        self.body.pack(fill="both", expand=True)
        self.body._own_layout = True
        frame.bind("<Configure>", self._short, add="+")

    def _short(self, event):
        """Not on a short window: the page needs that line."""
        if event.widget is not self.frame or event.height < 2:
            return
        low = event.height < 700 * ds.SYSTEM.scale
        if low and self.crumb.winfo_manager():
            self.crumb.pack_forget()
        elif not low and not self.crumb.winfo_manager():
            self.crumb.pack(anchor="w", before=self.crumb.master.winfo_children()[1])

    def key(self, text, command, primary=False):
        """A key in the header; the first one made stands on the right."""
        button = ttk.Button(self.actions, text=text, style="Primary.Compact.TButton" if primary else "Compact.TButton", command=command)
        button.pack(side="right", padx=(8, 0))
        return button

    def every(self, ms, action):
        """Call ``action`` while the page is on the screen, and at once when it is opened."""
        state = {"job": None}

        def run():
            state["job"] = None
            try:
                if self.frame.winfo_viewable():
                    action()
                    state["job"] = self.frame.after(ms, run)
            except tk.TclError:
                pass

        def shown(event):
            if event.widget is self.frame and state["job"] is None:
                state["job"] = self.frame.after_idle(run)
        self.frame.bind("<Map>", shown, add="+")


def say(widget, text, **options):
    """Configure only what differs (on macOS each configure repaints)."""
    from widget_updates import set_options
    set_options(widget, text=text, **options)


def tell(label, words, **place):
    """A line that takes room only while it says something."""
    say(label, words)
    if words and not label.winfo_manager():
        label.pack(fill="x", **place)
    elif not words and label.winfo_manager():
        label.pack_forget()


def room_for(label, box, margin=26):
    """The label wraps to the width of ``box`` and never asks for more. Pack it with fill="x"."""
    label.configure(width=1)

    def fit(_event=None):
        width = max(80, box.winfo_width() - margin)
        if box.winfo_width() > 1 and str(label.cget("wraplength")) != str(width):
            label.configure(wraplength=width, justify="left")
    box.bind("<Configure>", fit, add="+")
    return label


class Choices:
    """A row of keys of which one is chosen; it wraps in a narrow card."""

    def __init__(self, parent, names, chosen, command, pady=(0, 3), gap=6):
        self.holder, self.row = responsive.shelf(parent)
        self.holder.pack(fill="x", pady=pady)
        self.keys, self.value = {}, None
        for name in names:
            key = self.keys[name] = ttk.Button(self.row, text=name, width=0, style="Compact.TButton", command=lambda n=name: command(n))
            key.pack(side="left", padx=(0, gap), pady=(0, gap))
        self.show(chosen)

    def show(self, value):
        self.value = value
        for name, key in self.keys.items():
            style = "Active.Compact.TButton" if name == value else "Compact.TButton"
            if str(key.cget("style")) != style:
                key.configure(style=style)


def field(parent, name, variable, kind=ttk.Entry, **options):
    """A name above its box (Figma "First universe")."""
    box = ttk.Frame(parent)
    ttk.Label(box, text=name, style="Fact.TLabel").pack(anchor="w", pady=(0, 3))
    control = kind(box, textvariable=variable, **options)
    control.pack(fill="x")
    control.box = box
    return control


class Table(tk.Frame):
    """Lines with a state in its own colour. ``columns``: [(title, width in Figma pixels)]; the widths are shares of the room.

    ``pick(names, more)`` hears of clicks: the lines chosen in this table, and whether lines elsewhere stay chosen (Shift, Ctrl, Command)."""
    ROW, STEP = 30, 32

    def __init__(self, parent, columns, *, rows=6, pick=None, empty=""):
        super().__init__(parent, background=M.panel, highlightthickness=0, borderwidth=0)
        self.columns, self.pick, self.empty = columns, pick, empty
        self.rows, self.chosen, self.first, self.anchor, self.at = [], set(), 0, None, None
        self._cut, self._job, self._least = {}, None, rows
        self.head = tk.Canvas(self, background=HEAD, highlightthickness=0, borderwidth=0, width=1)
        self.head.grid(row=0, column=0, sticky="ew")
        self.body = tk.Canvas(self, background=M.panel, highlightthickness=0, borderwidth=0, width=1, takefocus=pick is not None)
        self.body.grid(row=1, column=0, sticky="nsew")
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.scroll)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.resize()
        self.body.bind("<Configure>", lambda _e: self.later())
        ds.SYSTEM.listeners.append(self.changed)
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.body.bind(sequence, self.wheel)
        if pick is not None:
            self.body.bind("<Button-1>", self.click)
            for keysym, step in (("Up", -1), ("Down", 1), ("Prior", -10), ("Next", 10), ("Home", -10 ** 9), ("End", 10 ** 9)):
                self.body.bind(f"<{keysym}>", lambda e, s=step: self.walk(s, e))

    def changed(self, kind):
        try:
            if self.winfo_exists():
                self._cut.clear()
                if kind == "scale":
                    self.resize()
                self.later()
        except tk.TclError:
            pass

    def resize(self):
        self.head.configure(height=ds.px(self.ROW))
        self.body.configure(height=ds.px(self.STEP) * self._least)

    # ----- lines -----
    def show(self, rows, chosen=()):
        """``rows``: [(name, texts, {column number: colour})]. Draws only when something differs."""
        chosen = set(chosen)
        if rows == self.rows and chosen == self.chosen:
            return
        self.rows, self.chosen = rows, chosen
        self.first = max(0, min(self.first, len(rows) - self.seen()))
        self.later()

    def seen(self):
        """Whole lines that fit."""
        return max(1, self.body.winfo_height() // ds.px(self.STEP))

    def later(self):
        if self._job is None:
            self._job = self.after_idle(self.draw)

    def edges(self):
        width = max(1, self.body.winfo_width())
        share = (width - ds.px(8)) / sum(w for _t, w in self.columns)
        left, found = ds.px(8), []
        for _title, wide in self.columns:
            found.append((round(left), wide * share - ds.px(10)))
            left += wide * share
        return width, found

    def short(self, font, text, room):
        """The text, or as much of it as fits, with "…"."""
        key = str(font), text, int(room)
        kept = self._cut.get(key)
        if kept is None:
            if len(self._cut) > 4000:
                self._cut.clear()
            kept = text
            if font.measure(text) > room:
                low, high = 0, len(text)
                while low < high:
                    middle = (low + high + 1) // 2
                    low, high = (middle, high) if font.measure(text[:middle].rstrip() + "…") <= room else (low, middle - 1)
                kept = text[:low].rstrip() + "…"
            self._cut[key] = kept
        return kept

    def draw(self):
        self._job = None
        try:
            if self.body.winfo_width() < 2:
                return
            width, edges = self.edges()
            step, high = ds.px(self.STEP), ds.px(self.ROW)
            plain, bold = str(ds.font("body")), str(ds.font("secondary.bold"))
            plain_font, bold_font = tkfont.nametofont(plain, root=self), tkfont.nametofont(bold, root=self)
            self.head.delete("all")
            for (title, _w), (x, room) in zip(self.columns, edges):
                self.head.create_text(x, high // 2, anchor="w", text=self.short(bold_font, title, room), font=bold, fill=M.muted)
            body = self.body
            body.delete("all")
            fits = self.seen()
            self.first = max(0, min(self.first, len(self.rows) - fits))
            for line, (name, texts, colours) in enumerate(self.rows[self.first:self.first + fits]):
                y = line * step
                fill = M.accent_soft if name in self.chosen else M.raised if (self.first + line) % 2 == 0 else M.panel
                body.create_rectangle(0, y, width, y + high, fill=fill, outline=M.accent if name == self.at and body.focus_get() is body else "")
                for number, ((x, room), text) in enumerate(zip(edges, texts)):
                    if text:
                        body.create_text(x, y + high // 2, anchor="w", text=self.short(plain_font, str(text), room), font=plain, fill=colours.get(number, M.text))
            if not self.rows and self.empty:
                body.create_text(ds.px(8), ds.px(18), anchor="nw", text=self.empty, font=plain, fill=M.muted, width=max(60, width - ds.px(16)))
            whole = max(1, len(self.rows))
            if len(self.rows) > fits:
                self.bar.set(self.first / whole, (self.first + fits) / whole)
                if not self.bar.winfo_manager():
                    self.bar.grid(row=0, column=1, rowspan=2, sticky="ns")
            elif self.bar.winfo_manager():
                self.bar.grid_remove()
        except tk.TclError:
            pass

    # ----- moving about -----
    def scroll(self, how, number, unit=None):
        fits = self.seen()
        first = round(float(number) * len(self.rows)) if how == "moveto" else self.first + int(number) * (fits if unit == "pages" else 1)
        first = max(0, min(first, len(self.rows) - fits))
        if first != self.first:
            self.first = first
            self.later()

    def wheel(self, event):
        if len(self.rows) <= self.seen():
            return None                                      # the page scrolls instead
        up = event.num == 4 or getattr(event, "delta", 0) > 0
        self.scroll("scroll", (-1 if up else 1) * max(1, abs(getattr(event, "delta", 0)) // 120))
        return "break"

    def see(self, name):
        place = next((i for i, row in enumerate(self.rows) if row[0] == name), None)
        if place is not None and not self.first <= place < self.first + self.seen():
            self.first = max(0, min(place - self.seen() // 2, len(self.rows) - self.seen()))
            self.later()

    def click(self, event):
        self.body.focus_set()
        line = self.first + event.y // ds.px(self.STEP)
        if 0 <= line < len(self.rows):
            self.take(line, bool(event.state & 0x0001), bool(event.state & (0x0004 | 0x0008 | 0x0010 if self.tk.call("tk", "windowingsystem") == "aqua" else 0x0004)))

    def take(self, line, shift=False, more=False):
        names = [row[0] for row in self.rows]
        name = names[line]
        start = names.index(self.anchor) if shift and self.anchor in names else line
        if shift:
            chosen = set(names[min(start, line):max(start, line) + 1]) | (self.chosen & set(names) if more else set())
        elif more:
            chosen = (self.chosen & set(names)) ^ {name}
        else:
            chosen = {name}
        if not shift:
            self.anchor = name
        self.at, self.chosen = name, chosen
        self.later()
        self.pick([n for n in names if n in chosen], shift or more)

    def walk(self, step, event):
        if not self.rows:
            return "break"
        names = [row[0] for row in self.rows]
        here = names.index(self.at) if self.at in names else -1 if step > 0 else 0
        line = max(0, min(len(names) - 1, here + step))
        self.take(line, bool(event.state & 0x0001))
        self.see(names[line])
        return "break"


def side_by_side(body, boxes, steps, row=0):
    """Cards beside each other, in another order on a narrower page. ``steps``: [(least width of the page, places, columns, tall rows)],
    widest first. A place is (row, column, columnspan) of a card; a column has its width in Figma pixels, 0 shares what is left."""
    state = {"now": None}

    def arrange(width):
        now = next((step for step in steps if width >= step[0]), steps[-1])
        if now is state["now"]:
            return
        state["now"] = now
        _least, places, columns, tall = now
        for column in range(4):
            fixed = columns[column] if column < len(columns) else None
            body.columnconfigure(column, weight=1 if fixed == 0 else 0, minsize=ds.px(fixed) if fixed else 0, uniform="share" if fixed == 0 else "")
        for line in range(6):
            body.rowconfigure(row + line, weight=1 if line in tall else 0)
        gap = ds.px(12)
        for box, (line, column, span) in zip(boxes, places):
            box.grid(row=row + line, column=column, columnspan=span, sticky="nsew", padx=(gap if column else 0, 0), pady=(gap if line else 0, 0))

    def again(kind):
        if kind == "scale":
            state["now"] = None
    ds.SYSTEM.listeners.insert(0, again)
    responsive.on_room(body, arrange)
    return state


def card(parent, title):
    return ui_kit.Panel(parent, text=title, padding=(14, 12))
