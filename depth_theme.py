"""Surfaces of the approved interface (Figma 53:1120, 85-88): flat fills, thin outlines, rounded corners.

ttk stretches small images over its controls (nine-slice), so each surface is drawn once, without Pillow, and
costs nothing while the console runs. A surface is described by theme roles, not by colours; a theme change
draws the same images again. Corners are anti-aliased against the surface they sit on.

The module keeps its name: it replaced an earlier bevelled look.
"""
import functools
import math
import tkinter as tk
from tkinter import ttk

CARD, CONTROL = (256, 96), (64, 32)   # sizes of the pictures ttk repeats, see surface()
SIZE = 24          # image edge in pixels; the stretched centre is SIZE - 2 * BORDER
BORDER = 9
_IMAGES = []


def _rgb(color):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(c))) for c in rgb)


@functools.lru_cache(maxsize=8192)
def mix(a, b, t):
    return _hex(tuple(x + (y - x) * t for x, y in zip(_rgb(a), _rgb(b))))


def shade(color, amount):
    """Lighten (amount > 0) towards white or darken (amount < 0) towards black."""
    return mix(color, "#ffffff" if amount > 0 else "#000000", abs(amount))


def _coverage(x, y, width, height, radius):
    """How much of pixel (x, y) lies inside a rounded rectangle (0-1), by sampling 4 x 4 points."""
    cx = min(max(x + .5, radius), width - radius)
    cy = min(max(y + .5, radius), height - radius)
    distance = math.hypot(x + .5 - cx, y + .5 - cy)
    if distance <= radius - 1:
        return 1.0
    if distance >= radius + 1:
        return 0.0
    hits = sum(math.hypot(x + (i + .5) / 4 - cx, y + (j + .5) / 4 - cy) <= radius for i in range(4) for j in range(4))
    return hits / 16


# A theme change draws about 300 pictures again. Their shapes never change, only the colours, so each shape is worked out
# once (working them all out again was nine tenths of the pause a theme change made).
@functools.lru_cache(maxsize=256)
def _rounded_shape(width, height, radius, line):
    """Rows of (coverage of the whole shape, coverage of its inside)."""
    return tuple(tuple(
        (_coverage(x, y, width, height, radius),
         _coverage(x - line, y - line, width - 2 * line, height - 2 * line, max(0, radius - line))
         if line <= x < width - line and line <= y < height - line else 0.0)
        for x in range(width)) for y in range(height))


def rounded_pixels(fill, border, backdrop, *, width=SIZE, height=SIZE, radius=6, line=1, clear=True):
    """Rows of colours for a rounded surface with an outline; None = transparent (outside the corner)."""
    known = {}

    def colour_of(outer, inner):
        if outer == 0:
            return None if clear else backdrop
        colour = mix(border, fill, inner)
        return colour if outer == 1 else mix(backdrop, colour, outer)
    rows = []
    for shape in _rounded_shape(width, height, radius, line):
        row = []
        for part in shape:
            if part not in known:
                known[part] = colour_of(*part)
            row.append(known[part])
        rows.append(row)
    return rows


# ----- roles ------------------------------------------------------------------------------------------------

def resolve(theme, token):
    """A role ("raised"), a literal "#rrggbb", or a mix ("raised", "text", .08) as a colour of this theme."""
    if isinstance(token, tuple):
        return mix(resolve(theme, token[0]), resolve(theme, token[1]), token[2])
    if token.startswith("#"):
        import design_system
        return design_system.SYSTEM.palette(token)          # a colour as the pages write it
    if token in ("chosen_line", "nav_line"):
        return getattr(theme, token[:-5]) if theme.flat_keys else theme.line()
    if token == "line":
        return theme.line()
    if token == "blackout_ready":        # on a light theme a mix is pink: the key stays full red, active adds the outline
        return theme.blackout if theme.solid_stop else mix(theme.panel, theme.blackout, .72)
    return getattr(theme, token)


def _theme():
    import design_system
    return design_system.SYSTEM.theme


def _paint(image):
    theme = _theme()
    rows = image._draw(lambda token: resolve(theme, token))
    image.put(" ".join("{" + " ".join(c or "#000000" for c in row) + "}" for row in rows), to=(0, 0))
    for y, row in enumerate(rows):
        for x, colour in enumerate(row):
            if colour is None:
                image.tk.call(image, "transparency", "set", x, y, 1)
    for grown in getattr(image, "_grown", ()):
        _spread(image, grown)


def _spread(small, large, edge=BORDER):
    """Fill ``large`` from ``small``: the corners as they are, the edges and the middle repeated."""
    w, h, W, H = small.width(), small.height(), large.width(), large.height()
    columns = ((0, edge, 0, edge), (edge, w - edge, edge, W - edge), (w - edge, w, W - edge, W))
    rows = ((0, edge, 0, edge), (edge, h - edge, edge, H - edge), (h - edge, h, H - edge, H))
    for x0, x1, X0, X1 in columns:
        for y0, y1, Y0, Y1 in rows:
            large.tk.call(large, "copy", small, "-from", x0, y0, x1, y1, "-to", X0, Y0, X1, Y1,
                          "-compositingrule", "set")


def picture(master, width, height, draw):
    """An image drawn by ``draw(colour_of) -> rows``, drawn again when the theme changes."""
    image = tk.PhotoImage(master=master, width=width, height=height)
    image._draw = draw
    _paint(image)
    _IMAGES.append(image)
    return image


def repaint_all(_palette=None, root=None):
    """Redraw the surfaces of ``root``'s interpreter in the current theme; images of earlier (possibly
    destroyed) interpreters are dropped without calling into them."""
    tk_app = getattr(root, "tk", None)
    alive = []
    for image in _IMAGES:
        if tk_app is not None and image.tk is not tk_app:
            continue
        try:
            _paint(image)
            alive.append(image)
        except tk.TclError:
            pass
    _IMAGES[:] = alive


def surface(master, fill, border, backdrop="panel", *, radius=6, size=CONTROL):
    """A card, button or field background. ttk repeats a picture's middle to fill the widget; with a small picture
    that was over a thousand pieces for one card, and macOS took more than a second to draw the Effects page after
    each change of the window's size. So the picture is large (``size``: CARD for what can fill
    a page, CONTROL for buttons and fields), and ``element`` gives the small one as its least size."""
    small = picture(master, SIZE, SIZE, lambda c: rounded_pixels(
        c(fill), c(border), c(backdrop), width=SIZE, height=SIZE, radius=radius))
    large = tk.PhotoImage(master=master, width=size[0], height=size[1])
    large._small = small
    small._grown = (large,)
    _spread(small, large)
    return large


# ----- buttons: (fill, outline) by kind ---------------------------------------------------------------------
NEUTRAL = ("raised", "border")
QUIET = ("panel", "panel")
SOFT = ("accent_soft", "line")
CHOSEN = ("chosen", "chosen_line")                           # the key of a row that is on
STRONG = ("primary", "primary")
STOP = ("blackout_ready", "blackout")                        # ready: a red key
STOPPED = ("blackout", "text")                               # blackout is on: full red with a bright outline
BUTTONS = {
    "TButton": NEUTRAL, "Bar.TButton": NEUTRAL, "Mode.TButton": NEUTRAL, "Step.TButton": NEUTRAL,
    "Nav.TButton": QUIET, "Tile.TButton": ("control", "border"),
    "Active.TButton": CHOSEN, "Active.Compact.TButton": CHOSEN, "Active.Nav.TButton": ("nav", "nav_line"), "Selected.Tile.TButton": SOFT,
    "Mixed.Tile.TButton": SOFT, "Active.Bar.TButton": CHOSEN, "Active.Mode.TButton": CHOSEN, "Active.Deck.TButton": CHOSEN,
    "Tight.Active.Deck.TButton": CHOSEN, "Active.Key.TButton": CHOSEN, "Active.Step.TButton": CHOSEN,
    "Go.TButton": STRONG, "Big.Go.TButton": STRONG, "Primary.TButton": STRONG, "Primary.Big.TButton": STRONG,
    "Primary.Key.TButton": STRONG, "Primary.Compact.TButton": STRONG,
    "Blackout.TButton": STOP, "Active.Blackout.TButton": STOPPED, "Now.Compact.TButton": SOFT,
    # The frame of the Nocturne look, on its rail and its base.
    "Rail.TButton": ("control", "control"), "Active.Rail.TButton": ("nav", "nav"), "Active.Sub.Rail.TButton": ("panel", "panel"),
    "Title.TButton": ("bg", "bg"), "Foot.TButton": ("raised", "raised"), "Go.Foot.TButton": STRONG, "Cue.Foot.TButton": ("bg", "bg"),
    "On.Bar.TButton": (("panel", "good", .22), "good"), "Wait.Bar.TButton": (("panel", "warn", .18), "warn"),
}
# The surface a button's corners are blended into.
ON_BAR = {"Bar.TButton", "Active.Bar.TButton", "Mode.TButton", "Active.Mode.TButton", "Go.TButton", "Blackout.TButton", "Active.Blackout.TButton", "On.Bar.TButton", "Wait.Bar.TButton",
          "Nav.TButton", "Active.Nav.TButton"}


BACKDROP = {"Rail.TButton": "control", "Active.Rail.TButton": "control", "Active.Sub.Rail.TButton": "control",
            "Title.TButton": "bg", "Foot.TButton": "bg", "Go.Foot.TButton": "bg", "Cue.Foot.TButton": "bg"}


def apply_depth(root, style, **_legacy):
    """Install the surfaces and ttk layouts. Safe to call more than once per root."""
    cache = getattr(root, "_depth_images", None)
    if cache is not None:
        return cache
    images = {}

    def element(name, made, border, padding=None, sticky="nsew", least=SIZE):
        images[name] = made
        spec = [made["normal"]]
        for state in ("disabled", "pressed", "active", "focus", "selected", "alternate"):
            if state in made:
                spec.append((state if state != "pressed" else "pressed !disabled", made[state]))
        options = {"border": border, "sticky": sticky}
        if hasattr(made["normal"], "_small"):
            options.update(width=least, height=least)
        if padding is not None:
            options["padding"] = padding
        style.element_create(name, "image", spec[0], *spec[1:], **options)

    for style_name, (fill, border) in BUTTONS.items():
        name = f"Surface{len(images)}.border"
        behind = BACKDROP.get(style_name, "panel")
        hover = "raised" if fill == "panel" else (fill, "text", .10)
        element(name, {"normal": surface(root, fill, border, behind),
                       "active": surface(root, hover, border if fill != "panel" else "raised", behind),
                       "pressed": surface(root, (fill if fill != "panel" else "raised", "bg", .35), border, behind),
                       "disabled": surface(root, "panel" if fill == "panel" else ("panel", "raised", .5),
                                           "panel" if fill == "panel" else ("panel", "border", .55), behind)},
                BORDER, padding=(3, 2, 3, 2))
        style.layout(style_name, [(name, {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])

    # Cards: every LabelFrame, and "Card.TFrame".
    element("SurfaceCard.border", {"normal": surface(root, "panel", "border", "bg", radius=8, size=CARD)}, BORDER)
    style.layout("TLabelframe", [("SurfaceCard.border", {"sticky": "nsew"})])
    style.layout("Card.TFrame", [("SurfaceCard.border", {"sticky": "nsew"})])
    element("SurfaceWell.border", {"normal": surface(root, "control", "border", radius=6, size=CARD)}, BORDER)
    style.layout("Well.TFrame", [("SurfaceWell.border", {"sticky": "nsew"})])
    style.layout("Executor.TFrame", [("SurfaceWell.border", {"sticky": "nsew"})])
    element("SurfaceChosen.border", {"normal": surface(root, "accent_soft", "line", radius=6, size=CARD)}, BORDER)
    element("SurfaceNote.border", {"normal": surface(root, "raised", "raised", radius=5, size=CARD)},
            BORDER)
    style.layout("Note.TFrame", [("SurfaceNote.border", {"sticky": "nsew"})])

    # Fields: one well, no separate arrow boxes; the outline is the accent while typing.
    for kind in ("Entry", "Combobox", "Spinbox"):
        name = f"Surface{kind}.field"
        element(name, {"normal": surface(root, "control", "border", radius=5),
                       "focus": surface(root, "control", "accent", radius=5),
                       "disabled": surface(root, "panel", ("panel", "border", .55), radius=5)}, BORDER, padding=(4, 1, 4, 1))
    arrows = {}
    for direction, points in (("down", ((2.5, 3.5), (6, 7), (9.5, 3.5))), ("up", ((2.5, 6.5), (6, 3), (9.5, 6.5)))):
        arrows[direction] = {"normal": line_picture(root, 12, [points], "muted", 1.3, "control"),
                             "disabled": line_picture(root, 12, [points], "border", 1.3, "control")}
    # ttk finds the parts it can click by the end of their names (".downarrow", ".uparrow", ".slider").
    element("Field.uparrow", arrows["up"], 0, sticky="")
    element("Field.downarrow", arrows["down"], 0, sticky="")
    style.layout("TEntry", [("SurfaceEntry.field", {"sticky": "nsew", "children": [
        ("Entry.padding", {"sticky": "nsew", "children": [("Entry.textarea", {"sticky": "nsew"})]})]})])
    style.layout("TCombobox", [("SurfaceCombobox.field", {"sticky": "nsew", "children": [
        ("Field.downarrow", {"side": "right", "sticky": "ns"}),
        ("Combobox.padding", {"sticky": "nsew", "children": [("Combobox.textarea", {"sticky": "nsew"})]})]})])
    style.layout("TSpinbox", [("SurfaceSpinbox.field", {"side": "top", "sticky": "nsew", "children": [
        ("null", {"side": "right", "sticky": "ns", "children": [
            ("Field.uparrow", {"side": "top", "sticky": "e"}), ("Field.downarrow", {"side": "bottom", "sticky": "e"})]}),
        ("Spinbox.padding", {"sticky": "nsew", "children": [("Spinbox.textarea", {"sticky": "nsew"})]})]})])

    # Tables: a quiet heading strip.
    element("SurfaceHeading.cell", {"normal": surface(root, "control", "control", "control", radius=0, size=CARD)}, 2, least=8)
    style.layout("Treeview.Heading", [("SurfaceHeading.cell", {"sticky": "nsew"}), ("Treeheading.padding", {
        "sticky": "nsew", "children": [("Treeheading.image", {"side": "right", "sticky": ""}),
                                       ("Treeheading.text", {"sticky": "ew"})]})])
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nsew"})])

    # Bars, sliders, tick boxes and scroll bars.
    def pill(fill, backdrop="panel", width=14, height=6):
        return picture(root, width, height, lambda c: rounded_pixels(c(fill), c(fill), c(backdrop), width=width,
                                                                     height=height, radius=height / 2))
    element("SurfaceBar.trough", {"normal": pill("border")}, (4, 0, 4, 0), sticky="ew")
    element("SurfaceBar.pbar", {"normal": pill("accent", "border")}, (4, 0, 4, 0), sticky="ew")
    style.layout("Horizontal.TProgressbar", [("SurfaceBar.trough", {"sticky": "ew", "children": [
        ("SurfaceBar.pbar", {"side": "left", "sticky": ""})]})])

    def trough(across):
        def draw(c):
            size, middle = 24, 10
            rows = [[None] * size for _ in range(size)]
            for i in range(size):
                for j in range(middle, middle + 4):
                    y, x = (j, i) if across else (i, j)
                    rows[y][x] = c("border")
            return rows
        return picture(root, 24, 24, draw)

    def knob(fill, ring):
        return picture(root, 24, 24, lambda c: rounded_pixels(c(fill), c(ring), c("panel"), width=24, height=24,
                                                              radius=12, line=2))
    for orientation in ("Horizontal", "Vertical"):
        across = orientation == "Horizontal"
        element(f"Surface{orientation}.track", {"normal": trough(across)}, (2, 0, 2, 0) if across else (0, 2, 0, 2),
                sticky="ew" if across else "ns")
        element(f"Surface{orientation}.slider", {"normal": knob("accent", "panel"), "active": knob(("accent", "text", .3), "panel"),
                                               "disabled": knob("border", "panel")}, 0, sticky="")
        style.layout(f"{orientation}.TScale", [(f"Surface{orientation}.track", {"sticky": "ew" if across else "ns"}),
                                               (f"Surface{orientation}.slider", {"side": "left" if across else "top", "sticky": ""})])

        def thumb(fill, across=across):
            w, h = (16, 8) if across else (8, 16)
            return picture(root, w, h, lambda c: rounded_pixels(c(fill), c(fill), c("bg"), width=w, height=h, radius=3))
        # Nothing to scroll (ttk calls that "disabled"): nothing to see.
        blank = picture(root, 8, 8, lambda c: [[None] * 8 for _ in range(8)])
        element(f"Surface{orientation}.thumb", {"normal": thumb("border"), "active": thumb(("border", "text", .25)),
                                                "disabled": blank}, 3)
        style.layout(f"{orientation}.TScrollbar", [(f"{orientation}.Scrollbar.trough", {"sticky": "ew" if across else "ns",
                     "children": [(f"Surface{orientation}.thumb", {"expand": "1", "sticky": "nsew"})]})])

    def box(on, radius, dim=False):
        def draw(c):
            ring = ("panel", "border", .6) if dim else "accent" if on else ("border", "text", .25)
            fill = "accent" if on and not dim else "control"
            rows = rounded_pixels(resolve(_theme(), fill), resolve(_theme(), ring), c("panel"), width=18, height=18, radius=radius)
            if on:
                ink = c("accent_text" if not dim else "muted")
                strokes = [((4.4, 9.4), (7.7, 12.6), (13.6, 5.8))] if radius < 7 else [((8.9, 9), (9.1, 9))]
                _stroke(rows, strokes, ink, 2.1 if radius < 7 else 6)
            return [[None] * 25] * 2 + [[None] + row + [None] * 6 for row in rows] + [[None] * 25] * 2
        return picture(root, 25, 22, draw)
    for kind, radius in (("Checkbutton", 5), ("Radiobutton", 9)):
        made = {"normal": box(False, radius), "selected": box(True, radius), "disabled": box(False, radius, True)}
        images[f"Surface{kind}"] = {**made, "off": box(True, radius, True)}
        style.element_create(f"Surface{kind}.indicator", "image", made["normal"],
                             ("disabled selected", images[f"Surface{kind}"]["off"]), ("disabled", made["disabled"]),
                             ("selected", made["selected"]), border=0, sticky="")
        style.layout(f"T{kind}", [(f"{kind}.padding", {"sticky": "nsew", "children": [
            (f"Surface{kind}.indicator", {"side": "left", "sticky": ""}), (f"{kind}.label", {"side": "left", "sticky": "nsew"})]})])
    root._depth_images = images
    return images


def _replace(layout, old, new):
    """Copy a ttk layout with one element renamed, keeping its options and children."""
    result = []
    for name, options in layout:
        options = dict(options)
        if "children" in options:
            options["children"] = _replace(options["children"], old, new)
        result.append((new if name == old else name, options))
    return result


# ----- line icons -------------------------------------------------------------------------------------------

def _segment_distance(px_, py, a, b):
    (ax, ay), (bx, by) = a, b
    dx, dy = bx - ax, by - ay
    length = dx * dx + dy * dy
    t = 0 if length == 0 else max(0, min(1, ((px_ - ax) * dx + (py - ay) * dy) / length))
    return math.hypot(px_ - ax - t * dx, py - ay - t * dy)


@functools.lru_cache(maxsize=512)
def _stroke_shape(width, height, lines, thickness):
    """(x, y, coverage) of every pixel the lines touch."""
    half, touched = thickness / 2, []
    for y in range(height):
        for x in range(width):
            near = min(_segment_distance(x + .5, y + .5, a, b) for line in lines for a, b in zip(line, line[1:]))
            cover = max(0, min(1, half + .5 - near))
            if cover > 0:
                touched.append((x, y, cover))
    return tuple(touched)


def _stroke(rows, lines, colour, width):
    """Draw anti-aliased round-ended lines onto rows of colours (None = clear)."""
    lines = tuple(tuple(tuple(point) for point in line) for line in lines)
    for x, y, cover in _stroke_shape(len(rows[0]), len(rows), lines, width):
        under = rows[y][x]
        if under:
            rows[y][x] = mix(under, colour, cover)
        else:
            rows[y][x] = colour if cover > .5 else None


def line_picture(master, size, lines, colour="muted", width=1.3, backdrop=None, scale=1.0):
    """A line icon. With ``backdrop`` its edges are smooth on that surface; without, they are cut out."""
    pixels = max(1, round(size * scale))

    def draw(c):
        rows = [[c(backdrop) if backdrop else None] * pixels for _ in range(pixels)]
        rows = [list(row) for row in rows]
        _stroke(rows, [[(x * scale, y * scale) for x, y in line] for line in lines], c(colour), width * scale)
        return rows
    return picture(master, pixels, pixels, draw)


# ----- rounded corners for plain frames ---------------------------------------------------------------------

def round_corners(frame, backdrop="bg", fill="panel", border="border", radius=8):
    """Round a tk.Frame that has a one-pixel outline: four small pictures cover its square corners. The frame,
    its children and its padding stay as they are."""
    root = frame._root()
    store = root.__dict__.setdefault("_corner_images", {})
    frame._corner_look = (backdrop, fill, border, radius)
    key = (backdrop, fill, border, radius)
    if key not in store:
        size = 2 * radius + 2

        def corner(ox, oy):
            return picture(root, radius, radius, lambda c: [row[ox:ox + radius] for row in rounded_pixels(
                c(fill), c(border), c(backdrop), width=size, height=size, radius=radius, clear=False)[oy:oy + radius]])
        far = size - radius
        store[key] = [corner(0, 0), corner(far, 0), corner(0, far), corner(far, far)]
    if getattr(frame, "_corners", None):                 # already round: new colours
        for cap, image in zip(frame._corners, store[key]):
            cap.configure(image=image)
        return frame
    frame._corners = []
    for image, (relx, rely, anchor) in zip(store[key], ((0, 0, "nw"), (1, 0, "ne"), (0, 1, "sw"), (1, 1, "se"))):
        cap = tk.Label(frame, image=image, borderwidth=0, highlightthickness=0, padx=0, pady=0)
        cap._is_corner = True
        frame._corners.append(cap)
        cap.place(relx=relx, rely=rely, anchor=anchor, bordermode="outside")
        cap.lift()
    return frame


def bevel_canvas_box(canvas, x0, y0, x1, y1, fill, tags=(), width=1, outline=None):
    """A flat box on a Canvas."""
    return [canvas.create_rectangle(x0, y0, x1, y1, fill=fill, outline=outline or fill, width=width, tags=tags)]
