"""Long one-line labels that wrap instead of widening a page.

A scrolled workspace is as wide as its widest row. On a 1280 or 1366 px window a single hint or
status line ("Drag a cue to move it · …") could push the page past the window, so its right-hand
controls were off screen. ``fit_width`` wraps the widest long labels, just enough for the page to
fit, and ``unwrap`` restores them when the window is wide again. Only labels with no wrap length
of their own are touched, and none is wrapped narrower than ``MIN_WRAP`` pixels."""
import time
import tkinter as tk
from tkinter import ttk

MIN_WRAP = 160
BUDGET = .35          # seconds of one fitting pass
_LABELS = (tk.Label, ttk.Label)


def _candidates(content):
    found, stack = [], [content]
    while stack:
        widget = stack.pop()
        try:
            children = widget.winfo_children()
        except tk.TclError:
            continue
        stack.extend(children)
        if not isinstance(widget, _LABELS) or getattr(widget, "_fixed_text", False):
            continue
        try:
            if not widget.winfo_manager() or not str(widget.cget("text")).strip():
                continue
            if "\n" in str(widget.cget("text")) and not hasattr(widget, "_fluid_wrap"):
                continue                       # deliberately broken lines keep their layout
        except tk.TclError:
            continue
        if widget.winfo_reqwidth() <= MIN_WRAP:
            continue
        found.append(widget)
    return found


def _rows(content):
    """Frames whose packed children all sit side by side (left): toolbars and field rows."""
    found, stack = [], [content]
    while stack:
        widget = stack.pop()
        try:
            stack.extend(widget.winfo_children())
            if not isinstance(widget, (tk.Frame, ttk.Frame)) or hasattr(widget, "_fluid_pack"):
                continue
            if getattr(widget, "_fluid_flow", False) or getattr(widget.master, "_fluid_flow", False):
                continue                       # flow() lays this row (and its lines) out itself
            slaves = widget.pack_slaves()
            if len(slaves) < 3 or widget.grid_slaves() or not widget.winfo_manager():
                continue
            sides = [str(child.pack_info().get("side")) for child in slaves]
            if all(side in ("left", "right") for side in sides) and (
                    sides.count("left") >= 3 or sides.count("right") >= 3):
                found.append(widget)
        except tk.TclError:
            continue
    return found


def _wrap_flow_rows(content, available):
    """Rows made with flow() wrap when they get less room than they ask for. On a page that scrolls sideways they get all of it, so
    they never learn that the window is narrower (Timeline at 700 pixels): here they are told. True when one of them wrapped."""
    changed, stack = False, [content]
    while stack:
        widget = stack.pop()
        try:
            stack.extend(widget.winfo_children())
            layout = getattr(widget, "_fluid_layout", None)
            if layout is None or hasattr(widget, "_fluid_pack") or not widget.winfo_ismapped():
                continue
            room = available - 2 * max(0, widget.winfo_rootx() - content.winfo_rootx())
            if 100 < room < widget.winfo_reqwidth():
                layout(room)
                changed = changed or hasattr(widget, "_fluid_pack")
        except tk.TclError:
            continue
    return changed


def _strips(content):
    """Frames whose gridded children form one row (cue cards, tiles)."""
    found, stack = [], [content]
    while stack:
        widget = stack.pop()
        try:
            stack.extend(widget.winfo_children())
            if not isinstance(widget, (tk.Frame, ttk.Frame)) or hasattr(widget, "_fluid_grid"):
                continue
            slaves = widget.grid_slaves()
            if len(slaves) < 3 or widget.pack_slaves() or not widget.winfo_manager():
                continue
            if len({int(c.grid_info()["row"]) for c in slaves}) == 1 and not all(
                    isinstance(c, _CARDS) for c in slaves):
                found.append(widget)
        except (tk.TclError, KeyError, ValueError):
            continue
    return found


_CARDS = (tk.Frame, ttk.Frame, ttk.Labelframe, tk.LabelFrame)


def _free_columns(grid, used, total):
    """Columns emptied by a wrap must not keep a share of the width: a uniform group would size
    them like the others, so the page would not get narrower. Originals are kept for unwrap."""
    saved = getattr(grid, "_fluid_column_options", None)
    if saved is None:
        saved = grid._fluid_column_options = {
            index: {k: grid.columnconfigure(index)[k] for k in ("weight", "uniform", "minsize")}
            for index in range(total)}
    for index in range(total):
        if index >= used:
            grid.columnconfigure(index, weight=0, uniform="", minsize=0)
        elif index in saved:
            grid.columnconfigure(index, **saved[index])
    if any(int(o["weight"]) for o in saved.values()) and not any(int(saved[i]["weight"]) for i in range(used) if i in saved):
        grid.columnconfigure(used - 1, weight=1)        # the column that filled the page is one of the emptied ones


def _restore_columns(grid):
    for index, options in getattr(grid, "_fluid_column_options", {}).items():
        try:
            grid.columnconfigure(index, **options)
        except tk.TclError:
            pass
    if hasattr(grid, "_fluid_column_options"):
        del grid._fluid_column_options


def _card_grids(content):
    """Frames whose gridded children are cards side by side in two or more columns (Settings,
    Show Control, Scenes): on a narrow window they stack in fewer columns instead of widening
    the page."""
    found, stack = [], [content]
    while stack:
        widget = stack.pop()
        try:
            stack.extend(widget.winfo_children())
            if (not isinstance(widget, (tk.Frame, ttk.Frame)) or not widget.winfo_manager()
                    or getattr(widget, "_own_layout", False)):
                continue                       # pages that arrange their own columns
            slaves = [c for c in widget.grid_slaves() if c.winfo_manager() == "grid"]
            if len(slaves) < 2 or widget.pack_slaves() or not all(isinstance(c, _CARDS) for c in slaves):
                continue
            columns = {int(c.grid_info()["column"]) for c in slaves}
            if len(columns) >= 2 or hasattr(widget, "_fluid_cards"):
                found.append(widget)
        except (tk.TclError, KeyError, ValueError):
            continue
    return found


def _wrap_cards(grid):
    """One column fewer (row by row, in reading order); a card spanning the row keeps its own row."""
    slaves = [c for c in grid.grid_slaves() if c.winfo_manager() == "grid"]
    infos = getattr(grid, "_fluid_cards", None)
    if infos is None:
        infos = [(c, dict(c.grid_info())) for c in slaves]
    order = sorted(infos, key=lambda ci: (int(ci[1]["row"]), int(ci[1]["column"])))
    now = max((int(i["column"]) + int(i.get("columnspan", 1)) for _c, i in order), default=1)
    current = getattr(grid, "_fluid_columns_now", now)
    if current <= 1:
        return False
    columns = current - 1
    grid._fluid_cards = infos
    grid._fluid_columns_now = columns
    _free_columns(grid, columns, max(now, len(getattr(grid, "_fluid_column_options", {}))))
    row = column = 0
    for child, info in order:
        span = int(info.get("columnspan", 1))
        if span > 1 or span >= columns:
            if column:
                row, column = row + 1, 0
            child.grid_configure(row=row, column=0, columnspan=columns)
            row += 1
            continue
        child.grid_configure(row=row, column=column, columnspan=1)
        column += 1
        if column >= columns:
            row, column = row + 1, 0
    return True


def _unwrap_cards(grid):
    for child, info in getattr(grid, "_fluid_cards", ()):
        try:
            child.grid_configure(row=info["row"], column=info["column"],
                                 columnspan=info.get("columnspan", 1))
        except tk.TclError:
            pass
    _restore_columns(grid)
    for name in ("_fluid_cards", "_fluid_columns_now"):
        if hasattr(grid, name):
            delattr(grid, name)


def _wrap_strip(strip, excess):
    slaves = sorted(strip.grid_slaves(), key=lambda c: int(c.grid_info()["column"]))
    infos = [(c, c.grid_info()) for c in slaves]
    widest = max(c.winfo_reqwidth() for c in slaves) + 4
    columns = max(1, (strip.winfo_reqwidth() - excess - 2) // widest)
    if columns >= len(slaves):
        return False
    strip._fluid_grid = infos
    for index, (child, info) in enumerate(infos):
        child.grid_configure(row=index // columns, column=index % columns)
    _free_columns(strip, columns, len(slaves))
    return True


def _unwrap_strip(strip):
    for child, info in getattr(strip, "_fluid_grid", ()):
        try:
            child.grid_configure(row=info["row"], column=info["column"])
        except tk.TclError:
            pass
    _restore_columns(strip)
    if hasattr(strip, "_fluid_grid"):
        del strip._fluid_grid


def _wrap_row(row, content, available, excess=0):
    """Lay a side-by-side row out in as many lines as it needs to fit."""
    try:
        left = row.winfo_rootx() - content.winfo_rootx()
    except tk.TclError:
        return False
    slaves = row.pack_slaves()
    sides = [str(c.pack_info().get("side")) for c in slaves]
    side = "left" if sides.count("left") >= 3 else "right"
    other = sum(c.winfo_reqwidth() for c, sd in zip(slaves, sides) if sd != side)
    limit = available - max(0, left) - other - 16
    if excess:
        limit = min(limit, row.winfo_reqwidth() - other - excess - 2)
    limit = max(MIN_WRAP, limit)
    infos = [(child, child.pack_info()) for child, sd in zip(slaves, sides) if sd == side]
    lines, line, used = [], [], 0
    for child, info in infos:
        pad = info.get("padx", 0)
        pad = sum(int(float(v)) for v in (pad if isinstance(pad, (tuple, list)) else str(pad).split()))
        need = child.winfo_reqwidth() + (pad if not isinstance(pad, tuple) else 0)
        if line and used + need > limit:
            lines.append(line)
            line, used = [], 0
        line.append((child, info))
        used += need
    if line:
        lines.append(line)
    if len(lines) < 2:
        return False
    row._fluid_pack = infos
    for child, _info in infos:
        child.pack_forget()
    for number, members in enumerate(lines):
        holder = _holder(row)
        holder.pack(side="top", anchor="w" if side == "left" else "e")
        holder._fluid_holder = True
        for child, info in members:
            options = {k: v for k, v in info.items() if k in ("padx", "pady", "ipadx", "ipady", "fill", "expand")}
            child.pack(in_=holder, side=side, **options)
            child.lift(holder)                 # the holder is newer: keep the control above it
    return True


def _background(widget):
    try:
        return widget.cget("background")
    except tk.TclError:
        try:
            return ttk.Style(widget).lookup(widget.cget("style") or widget.winfo_class(), "background") or None
        except tk.TclError:
            return None


def _unwrap_row(row):
    infos = getattr(row, "_fluid_pack", None)
    if infos is None:
        return
    for child, info in infos:
        options = {k: v for k, v in info.items() if k != "in"}
        child.pack_forget()
        child.pack(in_=row, **options)
    for holder in [w for w in row.winfo_children() if getattr(w, "_fluid_holder", False)]:
        holder.destroy()
    del row._fluid_pack


def _relax_widths(content):
    """Buttons and labels sized in characters (``width=20``) keep that minimum even when their
    text is short; on an overflowing page they take their natural width instead."""
    changed, stack = False, [content]
    while stack:
        widget = stack.pop()
        try:
            stack.extend(widget.winfo_children())
            if hasattr(widget, "_fluid_width"):
                continue
            if isinstance(widget, (ttk.Combobox, ttk.Entry, ttk.Spinbox)):
                width = str(widget.cget("width"))
                if width and int(float(width)) > 14 and widget.winfo_manager():
                    widget._fluid_width = width
                    widget.configure(width=14)            # long lists still open full width
                    changed = True
                continue
            if not isinstance(widget, (ttk.Button, ttk.Label, ttk.Checkbutton, ttk.Radiobutton,
                                       ttk.Menubutton)):
                continue
            width = str(widget.cget("width"))
            # width=1 is a widget that takes the room it is given and wraps in it: never let it ask for more.
            if width in ("", "0") or int(float(width)) <= 1 or not widget.winfo_manager():
                continue
            widget._fluid_width = width
            widget.configure(width=0)
            changed = True
        except (tk.TclError, ValueError):
            continue
    return changed


def _trees(content):
    found, stack = [], [content]
    while stack:
        widget = stack.pop()
        try:
            stack.extend(widget.winfo_children())
            if isinstance(widget, ttk.Treeview) and widget.winfo_manager():
                found.append(widget)
        except tk.TclError:
            continue
    return found


def _narrow_tree(tree, excess):
    """Give a table's columns a smaller total width (each column keeps at least 56 px)."""
    columns = ["#0"] + list(tree.cget("columns") or ())
    shown = [c for c in columns if c != "#0" or "tree" in str(tree.cget("show"))]
    widths = {c: int(tree.column(c, "width")) for c in shown}
    room = sum(max(0, w - 56) for w in widths.values())
    if room <= 0:
        return False
    if not hasattr(tree, "_fluid_columns"):
        tree._fluid_columns = dict(widths)
    take = min(room, excess + 2)
    for column, width in widths.items():
        cut = round(take * max(0, width - 56) / room)
        tree.column(column, width=width - cut)
    tree.configure(displaycolumns=tree.cget("displaycolumns"))   # Tk re-measures the table
    return True


def _width(content):
    content.update_idletasks()
    return content.winfo_reqwidth()


def fit_width(content, available, rounds=24):
    """Make ``content`` fit in ``available`` pixels: natural button widths, side-by-side rows on
    several lines, narrower tables and wrapped long labels, in that order of preference. A change
    that does not narrow the page is undone. Returns True when anything changed.

    Every round lays the page out again, and nothing else runs meanwhile, not even the keepalive of
    the DMX output. After BUDGET seconds the pass stops with ``content._fluid_more`` set, and the
    caller goes on with it a moment later."""
    changed = False
    began = time.monotonic()
    content._fluid_more = False
    try:
        if _width(content) > available and _relax_widths(content):
            changed = True
        if _width(content) > available and _wrap_flow_rows(content, available):
            changed = True
    except tk.TclError:
        return False
    # Controls that did not make the page narrower are not tried again when a pass goes on after a
    # break, or when the last complete pass changed nothing: Setup > Advanced laid itself out for many
    # seconds that way. After a pass that did help, everything gets another chance.
    known = getattr(content, "_fluid_stuck", None)
    if known and (known[0] != available or began - known[2] > 3):
        known = None
    stuck = known[1] if known else set()
    helped = bool(known and known[3])
    for number in range(rounds):
        if number and time.monotonic() - began > BUDGET:      # always at least one round, so it ends
            content._fluid_more = True
            break
        try:
            before = _width(content)
        except tk.TclError:
            return changed
        excess = before - available
        if excess <= 0:
            break
        options = []
        for row in _rows(content):
            if row not in stuck:
                options.append((row.winfo_reqwidth(), "row", row))
        for strip in _strips(content):
            if strip not in stuck:
                options.append((strip.winfo_reqwidth(), "strip", strip))
        for grid in _card_grids(content):
            if grid not in stuck:
                options.append((grid.winfo_reqwidth(), "cards", grid))
        for tree in _trees(content):
            if tree not in stuck:
                options.append((tree.winfo_reqwidth(), "tree", tree))
        for label in _candidates(content):
            if label not in stuck:
                options.append((label.winfo_reqwidth(), "label", label))
        if not options:
            break
        options.sort(key=lambda o: -o[0])
        _size, kind, widget = options[0]
        if kind == "row":
            done = _wrap_row(widget, content, available, excess)
        elif kind == "strip":
            done = _wrap_strip(widget, excess)
        elif kind == "cards":
            done = _wrap_cards(widget)
        elif kind == "tree":
            done = _narrow_tree(widget, excess)
        else:
            target = max(MIN_WRAP, widget.winfo_reqwidth() - excess - 2)
            done = target < widget.winfo_reqwidth()
            if done:
                previous = str(widget.cget("wraplength"))
                if not hasattr(widget, "_fluid_wrap"):
                    widget._fluid_wrap = previous            # restored by unwrap()
                widget.configure(wraplength=target)
        try:
            after = _width(content)
        except tk.TclError:
            return changed
        if not done or after >= before:
            stuck.add(widget)        # this one is not what makes the page wide; leave it be
            if done and kind == "row":
                _unwrap_row(widget)
            if done and kind == "strip":
                _unwrap_strip(widget)
            if done and kind == "cards":
                _unwrap_cards(widget)
            if done and kind == "label":
                widget.configure(wraplength=previous)
                if widget._fluid_wrap == previous and previous in ("", "0"):
                    del widget._fluid_wrap
            continue
        changed = True
    helped = helped or changed
    keep = content._fluid_more or not helped
    content._fluid_stuck = (available, stuck, time.monotonic(), helped) if keep else None
    if changed:
        content._fluid_at = available
    return changed


def unwrap(content, available):
    """Undo ``fit_width`` once the window is clearly wider than when it wrapped."""
    at = getattr(content, "_fluid_at", None)
    if at is None or available < at + 24:
        return False
    stack = [content]
    while stack:
        widget = stack.pop()
        try:
            stack.extend(widget.winfo_children())
            if hasattr(widget, "_fluid_wrap"):
                widget.configure(wraplength=widget._fluid_wrap or 0)
                del widget._fluid_wrap
            if hasattr(widget, "_fluid_pack") and not getattr(widget, "_fluid_flow", False):
                _unwrap_row(widget)
            if hasattr(widget, "_fluid_grid"):
                _unwrap_strip(widget)
            if hasattr(widget, "_fluid_cards"):
                _unwrap_cards(widget)
            if hasattr(widget, "_fluid_width"):
                widget.configure(width=widget._fluid_width)
                del widget._fluid_width
            if hasattr(widget, "_fluid_columns"):
                for column, width in widget._fluid_columns.items():
                    widget.column(column, width=width)
                widget.configure(displaycolumns=widget.cget("displaycolumns"))
                del widget._fluid_columns
        except tk.TclError:
            pass
    content._fluid_at = content._fluid_stuck = None
    return True


class Attempts:
    """Limits how often a page is fitted again at one window width. Wrapping can change the height, the
    height a row count, and that the width again, so fitting could go on for ever. After LIMIT attempts
    without a pause of QUIET seconds the page stays as it is until the window's width changes."""
    LIMIT, QUIET = 4, 3.0

    def __init__(self):
        self.available, self.count, self.last = None, 0, 0.0

    def allow(self, available, now=None):
        now = time.monotonic() if now is None else now
        if available != self.available or now - self.last > self.QUIET:
            self.available, self.count = available, 0
        if self.count >= self.LIMIT:
            return False
        self.count, self.last = self.count + 1, now
        return True

    def worked(self):
        """A fitting pass just ran: the quiet time starts now. (On a busy computer one pass can take
        longer than QUIET; counted from its start, the limit was never reached.)"""
        self.last = time.monotonic()


class PageWidth:
    """The width a scrolled page gets: the window's, or its content's when that is wider.

    Hints wrap to their card's width while the card is as wide as its widest hint, so a page can be at
    rest at two widths. Tk delivers each change one step late, and then the page alternates between the
    two inside one update_idletasks: the console freezes (Shows, Scenes, Show Control and Setup on
    macOS). After LIMIT changes at one window width, none more than SPAN seconds after the last, the
    page keeps the narrowest of them, which every hint can wrap to. A new window width, or a quiet
    moment, starts again. (Counted from change to change, not per second: on a busy computer the same
    cycle runs slowly.)"""
    LIMIT, SPAN = 10, 1.0

    def __init__(self):
        self.available, self.changes, self.held = None, [], None

    def choose(self, available, natural, now=None):
        now = time.monotonic() if now is None else now
        if available != self.available:
            self.available, self.changes, self.held = available, [], None
        width = max(available, natural)
        if self.changes and self.changes[-1][1] == width:
            return width if self.held is None else self.held
        quiet = not self.changes or now - self.changes[-1][0] >= self.SPAN
        self.changes = ([] if quiet else self.changes) + [(now, width)]
        if len(self.changes) > self.LIMIT:
            narrowest = min(w for _t, w in self.changes)
            self.held = narrowest if self.held is None else min(self.held, narrowest)
            self.changes = self.changes[-self.LIMIT - 1:]
        elif self.held is not None and len(self.changes) == 1:
            self.held = None                   # quiet since: this is new content, not the old cycle
        return width if self.held is None else self.held


def follow(content, available):
    """Wrap or unwrap for the current width; True when anything changed."""
    changed = unwrap(content, available)
    return fit_width(content, available) or changed


def short_texts(container, pairs, *more):
    """Switch buttons to shorter captions while ``container`` is narrower than the full captions
    need, and back when there is room. ``pairs`` maps each widget to its short caption; further
    mappings are applied in turn, only while the row still does not fit."""
    levels = [pairs, *more]
    widgets = [w for level in levels for w in level]
    full = {widget: str(widget.cget("text")) for widget in widgets}
    widths = {}
    for widget in widgets:
        try:
            widths[widget] = widget.cget("width")
        except tk.TclError:
            pass
    state = {"level": 0, "need": [], "short": False, "busy": False, "hold": 0}

    def apply(level):
        for index, mapping in enumerate(levels):
            for widget, text in mapping.items():
                short = index < level
                widget.configure(text=text if short else full[widget])
                if widget in widths:
                    widget.configure(width=0 if short else widths[widget])
        state["level"], state["short"] = level, level > 0

    def fit(event=None):
        # Changing a caption can change the container's own width, and update_idletasks delivers that
        # <Configure> straight back here. Nested calls used to undo each other for ever on macOS (Tk
        # never returned, then crashed), so only the outer call acts, on the width as it is now, and a
        # longer caption that failed is not tried again until the container is wider than it was then.
        if state["busy"]:
            return
        state["busy"] = True
        restored = 0
        try:
            for _ in range(4 * len(levels) + 4):
                width = container.winfo_width()
                if width <= 1:
                    return
                if state["level"] < len(levels) and container.winfo_reqwidth() > width + 1:
                    if restored:
                        state["hold"] = max(state["hold"], restored)
                    state["need"].append(container.winfo_reqwidth())
                    apply(state["level"] + 1)
                elif state["level"] > 0 and width >= state["need"][-1] and width > state["hold"]:
                    restored = width
                    state["need"].pop()
                    apply(state["level"] - 1)
                else:
                    return
                container.update_idletasks()
        except tk.TclError:
            pass
        finally:
            state["busy"] = False
    container.bind("<Configure>", fit, add="+")
    container.short_texts = state
    return fit


MOVES = 6             # of a flow() row at one width, one after the other, before it stays as it is


def longest_that_fits(label, texts):
    """The first of ``texts``, from long to short, that the label has room for; the last one when none fits. Nothing is made smaller."""
    import tkinter.font as tkfont
    room = label.winfo_width() - 2
    if room <= 1:                                               # not on the screen yet
        return texts[0]
    font = tkfont.Font(root=label, font=label.cget("font"))
    return next((text for text in texts if font.measure(text) <= room), texts[-1])


def flow(row, shown=None):
    """A side-by-side row inside a pane that may be narrower than the row: its controls continue
    on a second line instead of being squeezed, and come back to one line when there is room.

    ``shown``: for a row inside a ttk pane, whether its page is on screen. A hidden pane takes the width its
    content asks for, so the row's one-line and two-line widths moved the divider and the divider re-wrapped
    the row, for ever. The page calls ``row._fluid_refit()`` when it is shown again."""
    state = {"need": 0, "job": None, "watched": set(), "moves": {}, "moved": 0.0, "again": False}
    row._fluid_flow = True

    def may_move(width):
        """The page may answer each arrangement with another width, and then neither comes to rest: the Settings page on Windows did so
        for ever, inside one update of the window. After MOVES moves at one width with no second of quiet between them the row stays
        wrapped, where every control can be reached. It looks once more a moment later, and then only at the next change."""
        now = time.monotonic()
        if now - state["moved"] > 1.0:
            state["moves"].clear()
        if now - state["moved"] > 5.0:
            state["again"] = False
        state["moved"] = now
        if state["moves"].get(width, 0) >= MOVES:
            if not state["again"]:
                state["again"] = True
                try:
                    row.after(1300, later)
                except tk.TclError:
                    pass
            return False
        state["moves"][width] = state["moves"].get(width, 0) + 1
        return True

    def content():
        """What the controls themselves ask for, however they are arranged now."""
        return tuple(child.winfo_reqwidth() for child, _info in getattr(row, "_fluid_pack", ()))

    def layout(width):
        if width < 2 or (shown is not None and not shown()):
            return
        if not hasattr(row, "_fluid_pack"):
            need = row.winfo_reqwidth()
            if need > width + 1:
                state["need"] = need
                _wrap_lines(row, width)
        elif width >= state["need"] + 8:
            if may_move(width):
                _unwrap_row(row)
        elif (any(h.winfo_reqwidth() > width + 1 and len(h.pack_slaves()) > 1
                  for h in row.pack_slaves() if getattr(h, "_fluid_holder", False))
              or [len(line) for line in _line_split(row._fluid_pack, width)]
              != [len(h.pack_slaves()) for h in row.pack_slaves() if getattr(h, "_fluid_holder", False)]) \
                and state.get("rewrapped") != (width, content()) and may_move(width):
            # Also when the row became wider: lines chosen while the page was still narrow left one button
            # on each line (Effects at 150 %).
            # A control grew after the wrap (a count, a longer caption): lay the lines out again, once
            # per width and content. The width needed is added up here: running Tk's layout to measure
            # it (update_idletasks) came back into this function half way, and the row wrapped its own
            # lines for ever (Scenes at 200 % on macOS).
            _unwrap_row(row)
            state["need"] = _line_need(row)
            _wrap_lines(row, width)
            state["rewrapped"] = (width, content())
        watch()

    def fit(event):
        try:
            layout(event.width)
        except tk.TclError:
            pass

    def later(_event=None):
        if state["job"] is None:
            def run():
                state["job"] = None
                try:
                    layout(row.winfo_width())
                except tk.TclError:
                    pass
            try:
                state["job"] = row.after_idle(run)
            except tk.TclError:
                state["job"] = None

    def watch():
        try:
            children = row.winfo_children()
        except tk.TclError:
            return
        for child in children:
            if getattr(child, "_fluid_holder", False) or child in state["watched"]:
                continue
            state["watched"].add(child)
            child.bind("<Configure>", later, add="+")
    row.bind("<Configure>", fit, add="+")
    row._fluid_refit, row._fluid_layout = later, layout
    watch()
    return row


def _pad(info, name):
    value = info.get(name, 0)
    return sum(int(float(v)) for v in (value if isinstance(value, (tuple, list)) else str(value).split()))


def _line_need(row):
    """Width a side-by-side row needs on one line."""
    total = 0
    for child in row.pack_slaves():
        info = child.pack_info()
        padx = info.get("padx", 0)
        both = isinstance(padx, (tuple, list)) or len(str(padx).split()) > 1
        total += child.winfo_reqwidth() + _pad(info, "padx") * (1 if both else 2) + 2 * _pad(info, "ipadx")
    return total


def _holder(row):
    """The frame of one line of a wrapped row, in the row's own colour. A ttk row gives a ttk line, which
    follows the theme: its colour is a theme colour already, and a tk frame would map it to the theme
    once more (nearly black behind the buttons in Studio Light)."""
    if isinstance(row, ttk.Frame):
        return ttk.Frame(row, style=str(row.cget("style")))
    return tk.Frame(row, background=_background(row), highlightthickness=0, borderwidth=0)


def _line_split(infos, width):
    """The controls of each line when a row is laid out in ``width`` pixels."""
    lines, line, used = [], [], 0
    for child, info in infos:
        need = child.winfo_reqwidth() + _pad(info, "padx") + 4
        if line and used + need > width - 4:
            lines.append(line)
            line, used = [], 0
        line.append((child, info))
        used += need
    if line:
        lines.append(line)
    return lines


def _wrap_lines(row, width):
    """Wrap a row to ``width`` pixels (see _wrap_row, which works from a page's overflow)."""
    infos = [(child, child.pack_info()) for child in row.pack_slaves()]
    if len(infos) < 2:
        return False
    lines = _line_split(infos, width)
    if len(lines) < 2:
        return False
    row._fluid_pack = infos
    for child, _info in infos:
        child.pack_forget()
    for members in lines:
        holder = _holder(row)
        holder.pack(side="top", anchor="w", fill="x")
        holder._fluid_holder = True
        for child, info in members:
            options = {k: v for k, v in info.items() if k in ("padx", "pady", "ipadx", "ipady", "fill", "expand")}
            child.pack(in_=holder, side=str(info.get("side", "left")), **options)
            child.lift(holder)
    return True
