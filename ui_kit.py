"""Building blocks of the approved interface (Figma 53:1120 Effects, 85-88 Workbench): line icons, two-line
choice tiles, one-piece field rows, note bars, and the page surface the cards sit on.

Colours are written in the drawn palette (design_system.DRAWN) and follow the theme; sizes are Figma pixels at
100 % and follow the text size.
"""
import tkinter as tk
from tkinter import ttk

import design_system as ds
import depth_theme

M = ds.DRAWN

# ----- icons: polylines in a 19 x 19 box, 1.3 px, round ends. The first eight are the frame's own. ------------
_BOX = lambda x0, y0, x1, y1: ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))


def _circle(cx, cy, r, steps=20, start=0, end=360):
    import math
    return tuple((cx + r * math.cos(math.radians(start + (end - start) * i / steps)),
                  cy + r * math.sin(math.radians(start + (end - start) * i / steps))) for i in range(steps + 1))


ICONS = {
    "brand": [((1.6, 10.3), (4.75, 10.3), (7.1, 4.75), (9.5, 15), (12.7, 3.2), (14.25, 10.3), (17.4, 10.3))],
    "Dashboard": [_BOX(2.4, 2.4, 7.9, 7.9), _BOX(11.1, 2.4, 16.6, 7.9), _BOX(2.4, 11.1, 7.9, 16.6), _BOX(11.1, 11.1, 16.6, 16.6)],
    "Fixtures": [((9.5, .8), (9.5, 3.2)), ((9.5, 15.8), (9.5, 18.2)), ((.8, 9.5), (3.2, 9.5)), ((15.8, 9.5), (18.2, 9.5)),
                 _BOX(3.2, 3.2, 15.8, 15.8), _BOX(6.3, 6.3, 12.7, 12.7)],
    "Patch": [((6.3, 5.5), (12.7, 5.5), (15, 9.5), (12.7, 13.5), (6.3, 13.5), (4, 9.5), (6.3, 5.5)),
              ((9.5, 5.5), (9.5, 2.4)), ((9.5, 13.5), (9.5, 16.6)), ((4, 9.5), (2.4, 9.5)), ((15, 9.5), (16.6, 9.5))],
    "Visualizer": [((6.3, 16.6), (12.7, 16.6)), ((9.5, 13.5), (9.5, 16.6)), _BOX(3.2, 4, 15.8, 13.5)],
    "Effects": [((9.5, 1.6), (11.5, 7.5), (17.4, 9.5), (11.5, 11.5), (9.5, 17.4), (7.5, 11.5), (1.6, 9.5), (7.5, 7.5), (9.5, 1.6))],
    "Timeline": [((3.2, 4), (15.8, 4)), ((3.2, 9.5), (15.8, 9.5)), ((3.2, 15), (15.8, 15)), ((6.3, 2.4), (6.3, 5.5)),
                 ((12.7, 7.9), (12.7, 11.1)), ((7.9, 13.5), (7.9, 16.6))],
    "Show Control": [((2.4, 4), (2.4, 15)), ((6.3, 3.2), (16.6, 9.5), (6.3, 15.8), (6.3, 3.2))],
    "Live": [_circle(9.5, 9.5, 7.4), ((7.6, 6.4), (12.6, 9.5), (7.6, 12.6), (7.6, 6.4))],
    "Executors": [((4, 2.4), (4, 16.6)), ((9.5, 2.4), (9.5, 16.6)), ((15, 2.4), (15, 16.6)), ((2.2, 11.5), (5.8, 11.5)),
                  ((7.7, 6), (11.3, 6)), ((13.2, 9.5), (16.8, 9.5))],
    "Automation": [_circle(5.2, 14.2, 2.4), _circle(13.8, 12.4, 2.4), ((7.6, 14.2), (7.6, 4.4), (16.2, 2.6), (16.2, 12.4)), ((7.6, 7.4), (16.2, 5.6))],
    "Programmer": [_circle(9.5, 9.5, 5.4), ((9.5, 1.6), (9.5, 6)), ((9.5, 13), (9.5, 17.4)), ((1.6, 9.5), (6, 9.5)), ((13, 9.5), (17.4, 9.5))],
    "Scenes": [((9.5, 2.4), (16.6, 6.2), (9.5, 10), (2.4, 6.2), (9.5, 2.4)), ((2.4, 9.6), (9.5, 13.4), (16.6, 9.6)), ((2.4, 13), (9.5, 16.8), (16.6, 13))],
    "Hardware": [_BOX(4.6, 4.6, 14.4, 14.4), ((7.2, 2), (7.2, 4.6)), ((11.8, 2), (11.8, 4.6)), ((7.2, 14.4), (7.2, 17)), ((11.8, 14.4), (11.8, 17)),
                 ((2, 7.2), (4.6, 7.2)), ((2, 11.8), (4.6, 11.8)), ((14.4, 7.2), (17, 7.2)), ((14.4, 11.8), (17, 11.8))],
    "Integrations": [((2.4, 6.6), (15.8, 6.6)), ((12.4, 3.2), (15.8, 6.6), (12.4, 10)), ((16.6, 12.6), (3.2, 12.6)), ((6.6, 9.4), (3.2, 12.6), (6.6, 16))],
    "Shows": [((2.4, 15.4), (2.4, 4), (7.4, 4), (9.2, 6.2), (16.6, 6.2), (16.6, 15.4), (2.4, 15.4))],
    "Settings": [_circle(9.5, 9.5, 2.6), _circle(9.5, 9.5, 5.6)] + [((9.5 + 5.6 * c, 9.5 + 5.6 * s), (9.5 + 7.8 * c, 9.5 + 7.8 * s))
                 for c, s in ((1, 0), (.707, .707), (0, 1), (-.707, .707), (-1, 0), (-.707, -.707), (0, -1), (.707, -.707))],
    "lock": [_BOX(4, 8.4, 15, 16.2), ((6.3, 8.4), (6.3, 5.6), (7.4, 3.6), (9.5, 2.8), (11.6, 3.6), (12.7, 5.6), (12.7, 8.4))],
    "switch": [_circle(9.5, 6.4, 3.2), ((3.2, 16.4), (4.4, 13), (7.2, 11.6), (11.8, 11.6), (14.6, 13), (15.8, 16.4))],
}


def icon(widget, name, colour="muted", backdrop="panel", size=19, gap=0):
    """A line icon image at the present text size, drawn on ``backdrop``. ``gap`` adds room on its right."""
    root = widget._root()
    scale = ds.SYSTEM.scale * ds.SYSTEM.px_factor() * size / 19
    cache = root.__dict__.setdefault("_icon_images", {})
    key = (name, colour, backdrop, round(scale, 3), gap)
    if key not in cache:
        box, extra = round(19 * scale), round(gap * ds.SYSTEM.scale)

        def draw(c):
            rows = [[c(backdrop)] * (box + extra) for _ in range(box)]
            depth_theme._stroke(rows, [[(x * scale, y * scale) for x, y in line] for line in ICONS[name]], c(colour), 1.35 * scale)
            return rows
        cache[key] = depth_theme.picture(root, box + extra, box, draw)
    return cache[key]


def dot(widget, colour, backdrop="control", size=7):
    """The small round marker of a tile or legend. ``colour`` may be a role or a data colour."""
    root = widget._root()
    pixels = max(4, round(size * ds.SYSTEM.scale * ds.SYSTEM.px_factor()))
    cache = root.__dict__.setdefault("_dot_images", {})
    key = (colour, backdrop, pixels)
    if key not in cache:
        cache[key] = depth_theme.picture(root, pixels, pixels, lambda c: depth_theme.rounded_pixels(
            c(colour), c(colour), c(backdrop), width=pixels, height=pixels, radius=pixels / 2, clear=False))
    return cache[key]


# ----- styles ---------------------------------------------------------------------------------------------------

def configure(style):
    """ttk styles of the building blocks (called once with the console's styles)."""
    font = lambda role: str(ds.font(role))
    for name, back in (("Well", M.control), ("Chosen", M.accent_soft), ("Note", M.raised)):
        style.configure(f"{name}.TFrame", background=back)
        style.configure(f"{name}Text.TFrame", background=back)
        style.configure(f"{name}Title.TLabel", background=back, foreground=M.accent if name == "Chosen" else M.text, font=font("label.bold"))
        style.configure(f"{name}Name.TLabel", background=back, foreground=M.text, font=font("card"))
        style.configure(f"{name}Text.TLabel", background=back, foreground=M.muted, font=font("secondary"))
        style.configure(f"{name}Tag.TLabel", background=back, foreground=M.accent, font=font("tag"))
        style.configure(f"{name}Field.TLabel", background=back, foreground=M.muted, font=font("field"))
        style.configure(f"{name}Value.TLabel", background=back, foreground=M.text, font=font("label.bold"))
    style.layout("Chosen.TFrame", [("SurfaceChosen.border", {"sticky": "nsew"})])
    # Controls inside a field row: the row is the outline, the control is only its value.
    style.layout("Row.TCombobox", [("Field.downarrow", {"side": "right", "sticky": "ns"}),
                                   ("Combobox.padding", {"sticky": "nsew", "children": [("Combobox.textarea", {"sticky": "nsew"})]})])
    style.layout("Row.TSpinbox", [("null", {"side": "right", "sticky": "ns", "children": [
        ("Field.uparrow", {"side": "top", "sticky": "e"}), ("Field.downarrow", {"side": "bottom", "sticky": "e"})]}),
        ("Spinbox.padding", {"sticky": "nsew", "children": [("Spinbox.textarea", {"sticky": "nsew"})]})])
    style.layout("Row.TEntry", [("Entry.padding", {"sticky": "nsew", "children": [("Entry.textarea", {"sticky": "nsew"})]})])
    for kind in ("TCombobox", "TSpinbox", "TEntry"):
        style.configure(f"Row.{kind}", padding=(2, 0), background=M.control, fieldbackground=M.control, foreground=M.text, borderwidth=0)
        style.map(f"Row.{kind}", fieldbackground=[("readonly", M.control), ("disabled", M.control)], background=[("active", M.control)])
    style.configure("MetricName.TLabel", foreground=M.muted, font=font("field"))
    style.configure("Metric.TLabel", foreground=M.accent, font=font("metric"))
    style.configure("Fact.TLabel", foreground=M.muted, font=font("label"))
    style.configure("FactValue.TLabel", foreground=M.text, font=font("label.bold"))
    style.configure("LegendText.TLabel", foreground=M.text, font=font("field"))
    style.configure("CardTag.TLabel", foreground=M.accent, font=font("tag"))


# ----- tiles, field rows, notes -----------------------------------------------------------------------------------

class Tile(ttk.Frame):
    """A two-line choice (Figma "Sweep / Slow · Movement"): marker, name, kind; one is chosen."""

    def __init__(self, parent, title, detail="", *, colour="accent", command=None, height=56):
        super().__init__(parent, style="Well.TFrame", padding=(10, 0))
        self.colour, self.command, self.chosen, self.high = colour, command, False, height
        self.marker = ttk.Label(self, style="WellText.TLabel")
        self.marker.pack(side="left", padx=(2, 10))
        text = self.text = ttk.Frame(self, style="WellText.TFrame")
        text.pack(side="left", fill="x", expand=True)
        self.title = ttk.Label(text, text=title, style="WellTitle.TLabel")
        self.title.pack(anchor="w")
        self.detail = ttk.Label(text, text=detail, style="WellText.TLabel")
        if detail:
            self.detail.pack(anchor="w", pady=(2, 0))
        self.pack_propagate(False)
        self.resize()
        for widget in (self, self.marker, text, self.title, self.detail):
            widget.bind("<Button-1>", lambda _e: self.invoke())
        self.configure(takefocus=True)
        for sequence in ("<Return>", "<space>"):
            self.bind(sequence, lambda _e: self.invoke())
        self.show(False, force=True)

    def resize(self):
        self.configure(height=ds.px(self.high))
        self.marker.configure(image=dot(self, self.colour, "accent_soft" if self.chosen else "control"))

    def invoke(self):
        if self.command is not None:
            return self.command()

    def show(self, chosen, force=False):
        if chosen == self.chosen and not force:
            return
        self.chosen = chosen
        name = "Chosen" if chosen else "Well"
        self.configure(style=f"{name}.TFrame")
        self.text.configure(style=f"{name}Text.TFrame")
        self.marker.configure(style=f"{name}Text.TLabel", image=dot(self, self.colour, "accent_soft" if chosen else "control"))
        self.title.configure(style=f"{name}Title.TLabel")
        self.detail.configure(style=f"{name}Text.TLabel")


def field_row(parent, label, kind, *, unit="", height=39, gap=10, **options):
    """A one-piece setting (Figma "Rate ........ 0.50 Hz"): the name on the left, its value on the right.
    ``kind`` is ttk.Combobox, ttk.Spinbox or ttk.Entry; returns the control. Clicking the row uses it."""
    row = ttk.Frame(parent, style="Well.TFrame", padding=(10, 0), height=ds.px(height))
    row.pack(fill="x", pady=(0, ds.px(gap)))
    row.pack_propagate(False)
    name = ttk.Label(row, text=label, style="WellField.TLabel")
    name.pack(side="left")
    if unit:
        ttk.Label(row, text=unit, style="WellValue.TLabel").pack(side="right", padx=(2, 0))
    control = kind(row, style=f"Row.{kind.__name__ if kind.__name__.startswith('T') else 'T' + kind.__name__}",
                   justify="right", font=str(ds.font("label.bold")), **options)
    control.pack(side="right", fill="x", expand=True, padx=(8, 0))
    control.row, control.name_label = row, name
    row._high = height
    follow_scale(row, lambda: (row.configure(height=ds.px(height)), row.pack_configure(pady=(0, ds.px(gap)))) if row.winfo_manager() == "pack" else row.configure(height=ds.px(height)))
    for widget in (row, name):
        widget.bind("<Button-1>", lambda _e: (control.focus_set(), control.event_generate("<Down>")
                                              if isinstance(control, ttk.Combobox) else None))
    return control


def follow_scale(widget, action):
    """Call ``action`` after a text-size change while ``widget`` exists."""
    def changed(kind):
        if kind == "scale":
            try:
                if widget.winfo_exists():
                    action()
            except tk.TclError:
                pass
    ds.SYSTEM.listeners.append(changed)


# ----- the page under the cards -------------------------------------------------------------------------------------

def on_page(widget, _depth=0):
    """Give everything between the cards the page's own colour, so cards read as cards. Cards, tables and
    canvases are left alone. Safe to run again after a page has changed."""
    style = ttk.Style(widget)
    panel, page = ds.SYSTEM.palette(M.panel), M.bg
    done = style.master.__dict__.setdefault("_page_styles", set())
    stack = [widget]
    while stack:
        current = stack.pop()
        if getattr(current, "_own_colours", False):          # a page that is drawn in its own surfaces (nocturne_live, nocturne_programming)
            continue
        kind = current.winfo_class()
        if kind in ("TFrame", "TLabel", "TCheckbutton", "TRadiobutton"):
            name = str(current.cget("style")) or kind
            if name.startswith("Page.") or str(style.lookup(name, "background")) == panel:
                if not name.startswith("Page."):
                    name = "Page." + name
                    if name not in done:
                        style.configure(name, background=page)
                        done.add(name)
                    current.configure(style=name)
            elif kind == "TFrame":
                continue                             # a surface of its own
        elif kind in ("Frame", "Label"):
            if kind == "Frame" and int(str(current.cget("highlightthickness"))) > 0:
                continue                             # a card
            if str(current.cget("background")) == panel:
                current.configure(background=page)
        elif kind not in ("TPanedwindow",):
            continue
        stack.extend(current.winfo_children())


# ----- smooth curves --------------------------------------------------------------------------------------------------

def curve_image(widget, height, ys, colour, backdrop=M.control, width=2.0):
    """A smooth curve as a picture: ``ys`` holds its height at every pixel column. Tk rounds canvas lines to whole
    pixels, which draws a shallow curve as stairs; here each edge pixel is blended with ``backdrop``."""
    palette = ds.SYSTEM.palette
    ink, back = palette(colour), palette(backdrop)
    image = tk.PhotoImage(master=widget, width=len(ys), height=height)
    half = width / 2
    shades = [depth_theme.mix(back, ink, step / 16) for step in range(17)]
    import math
    for x, y in enumerate(ys):
        slope = (ys[min(x + 1, len(ys) - 1)] - ys[max(x - 1, 0)]) / 2
        reach = half * math.sqrt(1 + slope * slope)                 # the stroke is taller where the curve is steep
        first, last = max(0, math.floor(y - reach)), min(height - 1, math.floor(y + reach))
        column = []
        for row in range(first, last + 1):
            cover = min(row + 1, y + reach) - max(row, y - reach)
            column.append(shades[max(0, min(16, round(cover * 16)))])
        if column:
            image.put(" ".join("{" + c + "}" for c in column), to=(x, first))
    return image


# ----- cards that stand in for a ttk.LabelFrame ---------------------------------------------------------------------------

class Panel(ttk.Frame):
    """A titled card (Figma: heading, rule, content). Used like a LabelFrame: children go straight into it, and
    placing it places the whole card. ``shell`` is the card itself (for a paned window)."""

    def __init__(self, parent, text="", tag="", padding=(12, 10), **options):
        from fixture_console import card
        self.shell = card(parent, text, tag)
        self.shell.body.destroy()
        super().__init__(self.shell, padding=padding, **options)
        ttk.Frame.pack(self, fill="both", expand=True)
        self.shell.body = self
        self.head, self.title, self.tag = self.shell.head, self.shell.title, self.shell.tag

    def pack(self, *args, **options):
        self.shell.pack(*args, **{k: getattr(v, "shell", v) for k, v in options.items()})
    pack_configure = pack

    def grid(self, *args, **options):
        self.shell.grid(*args, **options)
    grid_configure = grid

    def pack_forget(self):
        self.shell.pack_forget()

    def grid_remove(self):
        self.shell.grid_remove()

    def grid_forget(self):
        self.shell.grid_forget()

    def winfo_manager(self):
        return self.shell.winfo_manager()


class Metric(tk.Frame):
    """A figure at the top of a page (Figma "Current cue / Chorus / Next: Verse 2")."""

    def __init__(self, parent, name):
        super().__init__(parent, background=M.panel, highlightthickness=1, highlightbackground=M.border,
                         highlightcolor=M.border, padx=14, pady=11)
        self.name = ttk.Label(self, text=name, style="MetricName.TLabel")
        self.name.pack(anchor="w")
        self.value = ttk.Label(self, style="Metric.TLabel")
        self.value.pack(anchor="w", pady=(3, 3))
        self.detail = ttk.Label(self, style="Muted.TLabel")
        self.detail.pack(anchor="w")
        depth_theme.round_corners(self)


def metric_row(parent, names, padx=8):
    """The row of figures; returns {name: Metric}. Values and details wrap to their share of the row."""
    row = ttk.Frame(parent)
    row.pack(fill="x", padx=padx, pady=(0, 12))
    row._own_layout = True
    made = {}
    for name in names:
        made[name] = Metric(row, name)
    import responsive
    across = responsive.columns_by_room(row, list(made.values()), [(860, len(names)), (0, 2)])

    def wrap(event):
        # From the row's width, which the text does not change: wrapping to a card's own width fed back into it.
        width = max(80, event.width // (across["columns"] or len(names)) - 44)
        for box in made.values():
            for text in (box.value, box.detail):
                if str(text.cget("wraplength")) != str(width):
                    text.configure(wraplength=width)
    row.bind("<Configure>", wrap, add="+")
    return made


def fact_row(parent, name, value=""):
    """"Protocol ........ USB · ENTTEC": returns the value label."""
    row = ttk.Frame(parent)
    row.pack(fill="x", pady=5)
    ttk.Label(row, text=name, style="Fact.TLabel").pack(side="left")
    text = ttk.Label(row, text=value, style="FactValue.TLabel")
    text.pack(side="right")
    return text


def outlined(parent, **options):
    """A tk.Frame with a one-pixel outline and round corners, on whatever its parent's colour is."""
    from workspace_layout import original
    try:
        behind = original(parent.cget("background"))
    except tk.TclError:
        behind = M.panel
    frame = tk.Frame(parent, **options)
    return depth_theme.round_corners(frame, behind, options.get("background", M.panel),
                                     options.get("highlightbackground", M.border), 6)


def slider(parent, name, variable, low, high, step=1, *, show=True, length=None):
    """A slider with its name and value (Figma: thin track, round accent knob). Returns the ttk.Scale."""
    head = ttk.Frame(parent)
    head.pack(fill="x", pady=(6, 0))
    ttk.Label(head, text=name, style="Fact.TLabel").pack(side="left")
    value = ttk.Label(head, style="FactValue.TLabel")
    if show:
        value.pack(side="right")

    def paint(*_):
        try:
            value.configure(text=f"{float(variable.get()):g}")
        except (tk.TclError, ValueError):
            pass

    def moved(raw):
        stepped = low + round((float(raw) - low) / step) * step
        variable.set(int(stepped) if isinstance(variable, tk.IntVar) else round(stepped, 4))
    scale = ttk.Scale(parent, from_=low, to=high, variable=variable, command=moved, **({"length": length} if length else {}))
    scale.pack(fill="x", pady=(2, 0))
    variable.trace_add("write", paint)
    paint()
    return scale
