"""Layout pieces shared by the Figma workspaces (80:1358 Performance Deck, 80:1485 Guided Setup,
80:1036 Studio Workbench).

Colours are the Midnight role colours; the design system maps them to the selected theme. Sizes
are Figma pixels at 100 % and go through ``design_system.px`` so they follow the text size.
"""
import tkinter as tk
import fluid_text
from tkinter import ttk

import design_system as ds
from enterprise_theme import _on_shown_tab, hide_while_unmapped, set_item_width, set_scrollregion

M = ds.DRAWN      # role colours (mapped one-to-one to the selected theme)


def px(value):
    return ds.px(value)


def font(role):
    return str(ds.font(role))


class FitScroll:
    """A page that fills its viewport when there is room and scrolls (both ways) when there is not.

    Figma frames are 1536 × 1024; on a smaller window (or at a large text size) the layout keeps its
    minimum size and scrolls instead of clipping or squeezing controls."""

    def __init__(self, parent, *, min_width=0, min_height=0, background=None, sideways=True):
        """``sideways=False``: the page is always as wide as the window (it arranges itself) and scrolls only down."""
        self.min_width, self.min_height, self.sideways = min_width, min_height, sideways
        background = background or M.bg
        self.shell = tk.Frame(parent, background=background, highlightthickness=0, borderwidth=0)
        self.canvas = tk.Canvas(self.shell, background=background, highlightthickness=0, borderwidth=0,
                                width=1, height=1)
        self.vbar = ttk.Scrollbar(self.shell, orient="vertical", command=self.canvas.yview)
        self.hbar = ttk.Scrollbar(self.shell, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.vbar.set, xscrollcommand=self.hbar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.shell.rowconfigure(0, weight=1)
        self.shell.columnconfigure(0, weight=1)
        self.content = tk.Frame(self.canvas, background=background, highlightthickness=0, borderwidth=0)
        self.item = self.canvas.create_window(0, 0, window=self.content, anchor="nw")
        hide_while_unmapped(self.canvas, self.item)
        self.canvas.bind("<Configure>", self.layout, add="+")
        self.content.bind("<Configure>", self.layout, add="+")
        root = self.shell.winfo_toplevel()
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>", "<Shift-MouseWheel>"):
            root.bind(sequence, self.wheel, add="+")
        self._requested = None
        self.page_width, self.attempts = fluid_text.PageWidth(), fluid_text.Attempts()
        self.shell.after(100, self.watch)

    def watch(self):
        """The content's requested size can shrink without a <Configure> (the canvas item keeps its
        size): follow it while the page is shown."""
        try:
            if self.shell.winfo_viewable() and not self.canvas.winfo_ismapped():
                # Tk's grid can leave the canvas unmapped after the page was shown at 1 × 1 during a
                # tab change; put it back.
                self.canvas.grid_remove()
                self.canvas.grid()
            if self.canvas.winfo_viewable():
                requested = (self.content.winfo_reqwidth(), self.content.winfo_reqheight())
                if requested != self._requested:
                    self._requested = requested
                    self.layout()
            self.shell.after(250, self.watch)
        except tk.TclError:
            pass

    def set_minimum(self, height):
        """A page that changed its arrangement needs another least height (design pixels)."""
        if height != self.min_height:
            self.min_height = height
            self.layout()

    def room(self):
        """Width and height a page can lay itself out for, whether or not the scroll bars show now. A
        page that chose its layout from the canvas's own size could flip for ever: a scroll bar made
        it "short", the short layout needed no scroll bar (Live at 1344 x 1000, 125 %)."""
        width, height = self.shell.winfo_width(), self.shell.winfo_height()
        return (width if width <= 1 else width - self.vbar.winfo_reqwidth()), height

    def layout(self, _event=None):
        canvas, content = self.canvas, self.content
        try:
            view_w, view_h = canvas.winfo_width(), canvas.winfo_height()
            if view_w <= 1:
                return
            state = (view_w, content.winfo_reqwidth())
            if self.sideways and state != getattr(self, "_fit_state", None) and not getattr(self, "_fit_pending", None) and (
                    state[1] > max(view_w, px(self.min_width)) or getattr(content, "_fluid_at", None)) \
                    and self.attempts.allow(view_w):
                self._fit_state = state
                self._fit_pending = canvas.after(40, self._fit_text)
            need_w = max(px(self.min_width), content.winfo_reqwidth() if self.sideways else 0)
            need_h = max(px(self.min_height), content.winfo_reqheight())
            width, height = self.page_width.choose(view_w, need_w), max(view_h, need_h)
            set_item_width(canvas, self.item, width)
            if str(canvas.itemcget(self.item, "height")) != str(height):
                canvas.itemconfigure(self.item, height=height)
            set_scrollregion(canvas, (0, 0, width, height))
            self._bar(self.vbar, need_h > view_h, row=0, column=1, sticky="ns")
            self._bar(self.hbar, need_w > view_w, row=1, column=0, sticky="ew")
        except tk.TclError:
            pass

    def _fit_text(self, tries=0):
        self._fit_pending = None
        try:
            if not self.canvas.winfo_viewable() and tries < 8 and _on_shown_tab(self.canvas):
                self._fit_pending = self.canvas.after(120, lambda: self._fit_text(tries + 1))
                return
            if self.canvas.winfo_viewable():
                changed = fluid_text.follow(self.content, max(self.canvas.winfo_width(), px(self.min_width)))
                self.attempts.worked()
                if self.content._fluid_more:   # out of time: go on after Tk has served everything else
                    self._fit_pending = self.canvas.after(15, self._fit_text)
                if changed:
                    self._fit_state = (self.canvas.winfo_width(), self.content.winfo_reqwidth())
                    self.layout()
            else:
                self._fit_state = None
        except tk.TclError:
            pass

    def _bar(self, bar, wanted, **grid):
        if wanted and not bar.winfo_manager():
            bar.grid(**grid)
        elif not wanted and bar.winfo_manager():
            bar.grid_remove()
            if grid["sticky"] == "ns" and self.canvas.yview()[0]:
                self.canvas.yview_moveto(0)
            if grid["sticky"] == "ew" and self.canvas.xview()[0]:
                self.canvas.xview_moveto(0)

    def wheel(self, event):
        widget = event.widget
        if isinstance(widget, (ttk.Treeview, tk.Listbox, tk.Text, ttk.Spinbox, ttk.Combobox)):
            return None
        while widget is not None and widget is not self.shell:
            if getattr(widget, "_own_wheel", False):
                return None              # an inner scrolling list takes the wheel first
            widget = getattr(widget, "master", None)
        if widget is not self.shell:
            return None
        horizontal = bool(event.state & 0x1)       # Shift + wheel scrolls sideways
        view = self.canvas.xview() if horizontal else self.canvas.yview()
        if view == (0.0, 1.0):
            return None
        delta = getattr(event, "delta", 0)
        step = -1 if event.num == 4 or delta > 0 else 1
        units = step * max(1, abs(delta) // 120)
        (self.canvas.xview_scroll if horizontal else self.canvas.yview_scroll)(units, "units")
        return "break"


class ScrollList:
    """A vertically scrolling list inside a card (the cue stack). Rows fill the width."""

    def __init__(self, parent, background):
        self.frame = tk.Frame(parent, background=background, highlightthickness=0, borderwidth=0)
        self.frame._own_wheel = True
        self.canvas = tk.Canvas(self.frame, background=background, highlightthickness=0, borderwidth=0,
                                width=1, height=1)
        self.bar = ttk.Scrollbar(self.frame, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._scrolled)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, background=background, highlightthickness=0, borderwidth=0)
        self.item = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        hide_while_unmapped(self.canvas, self.item)
        self.canvas.bind("<Configure>", self.layout, add="+")
        self.body.bind("<Configure>", self.layout, add="+")
        root = self.frame.winfo_toplevel()
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            root.bind(sequence, self.wheel, add="+")

    def _scrolled(self, first, last):
        self.bar.set(first, last)
        wanted = (float(first), float(last)) != (0.0, 1.0)
        if wanted and not self.bar.winfo_manager():
            self.bar.pack(side="right", fill="y", padx=(px(6), 0))
        elif not wanted and self.bar.winfo_manager():
            self.bar.pack_forget()

    def layout(self, _event=None):
        try:
            width = self.canvas.winfo_width()
            if width <= 1:
                return
            set_item_width(self.canvas, self.item, width)
            set_scrollregion(self.canvas, (0, 0, width, self.body.winfo_reqheight()))
        except tk.TclError:
            pass

    def wheel(self, event):
        widget = event.widget
        while widget is not None and widget is not self.frame:
            widget = getattr(widget, "master", None)
        if widget is not self.frame or self.canvas.yview() == (0.0, 1.0):
            return None
        delta = getattr(event, "delta", 0)
        step = -1 if event.num == 4 or delta > 0 else 1
        self.canvas.yview_scroll(step * max(1, abs(delta) // 120), "units")
        return "break"

    def see(self, widget):
        """Scroll so ``widget`` (a row of the list) is visible."""
        try:
            total = max(1, self.body.winfo_height())
            top, bottom = self.canvas.yview()
            y0, y1 = widget.winfo_y() / total, (widget.winfo_y() + widget.winfo_height()) / total
            if y0 < top:
                self.canvas.yview_moveto(y0)
            elif y1 > bottom:
                self.canvas.yview_moveto(max(0.0, y1 - (bottom - top)))
        except tk.TclError:
            pass


def card(parent, *, background=None, border=None):
    """A Figma panel: page-raised surface with a one-pixel outline and round corners."""
    from depth_theme import round_corners
    fill, line = background or M.panel, border or M.border
    try:
        behind = original(parent.cget("background"))
    except tk.TclError:                        # a ttk frame has no colour of its own to ask for
        behind = M.bg
    frame = tk.Frame(parent, background=fill, highlightthickness=1, highlightbackground=line, highlightcolor=line,
                     borderwidth=0)
    return round_corners(frame, behind if str(behind).startswith("#") else M.bg, fill, line, 8 if fill == M.panel else 6)


def ruled(head, *, space=True):
    """The line under a card's title, from edge to edge (Figma 53:1120). ``head`` is the title, or the row that
    holds it, already packed or gridded straight into its card. The line is placed, so it never changes a size.
    ``space=False``: the page sets the room under the title itself (at least 19 px)."""
    box = head.master
    rule = tk.Frame(box, background=M.border, height=1)
    rule._card_rule = True

    def follow(_event=None):
        try:
            pad = int(float(str(box.cget("padx"))))
            rule.place(x=-pad, y=head.winfo_y() - int(float(str(box.cget("pady")))) - 1 + head.winfo_height() + px(9),
                       relwidth=1, width=2 * pad, height=1)
        except tk.TclError:
            pass
    if space:
        def room():
            (head.pack_configure if head.winfo_manager() == "pack" else head.grid_configure)(pady=(0, px(19)))
        from ui_kit import follow_scale
        room()
        follow_scale(head, room)
    head.bind("<Configure>", follow, add="+")
    return head


def original(colour):
    """The Midnight value of a colour read back from a widget (widgets report the mapped colour)."""
    try:
        return ds.SYSTEM.palette.original(str(colour))
    except (AttributeError, KeyError, ValueError):
        return str(colour)


def label(parent, text="", *, role="body", fg=None, bg=None, **options):
    return tk.Label(parent, text=text, font=font(role), foreground=fg or M.text,
                    background=bg or original(parent.cget("background")), anchor=options.pop("anchor", "w"),
                    justify=options.pop("justify", "left"), **options)


def menu_button(parent, text, items, *, style="Bar.TButton"):
    """A Figma "Name ▾" pill: a button that opens a menu of ``items()`` -> [(label, command) | None]."""
    button = ttk.Button(parent, text=f"{text}  ▾", style=style)

    def open_menu():
        menu = tk.Menu(button, tearoff=False, font=font("body"), background=M.panel, foreground=M.text,
                       activebackground=M.accent_soft, activeforeground=M.accent_soft_text)
        for entry in items():
            if entry is None:
                menu.add_separator()
            else:
                text_, command = entry[:2]
                state = entry[2] if len(entry) > 2 else "normal"
                menu.add_command(label=text_, command=command, state=state)
        try:
            menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
        finally:
            menu.grab_release()
    button.configure(command=open_menu)
    button.open_menu = open_menu
    return button


def set_text(widget, text):
    """Configure only on change (each configure repaints on macOS)."""
    try:
        if widget.cget("text") != text:
            widget.configure(text=text)
    except tk.TclError:
        pass


def set_colours(widget, **colours):
    try:
        mapped = ds.SYSTEM.palette
        changes = {key: value for key, value in colours.items() if str(widget.cget(key)) != mapped(value)}
        if changes:
            widget.configure(**changes)
            look = getattr(widget, "_corner_look", None)
            if look is not None and changes.keys() & {"background", "highlightbackground"}:
                from depth_theme import round_corners
                round_corners(widget, look[0], changes.get("background", look[1]),
                              changes.get("highlightbackground", look[2]), look[3])
    except tk.TclError:
        pass
