"""3D interface look for the console: bevelled buttons, raised cards, inset fields.

Every surface is a small nine-slice image drawn once at start-up with plain
Tk PhotoImage (no Pillow) and stretched by ttk. Nothing is redrawn per frame,
so the depth costs no CPU while the console runs and only a few kilobytes of
memory in total. Pressed buttons are drawn inset, so presses read as physical.
"""
import tkinter as tk
from tkinter import ttk

SIZE = 24          # image edge in pixels; the stretched centre is SIZE - 2 * BORDER
BORDER = 6


def _rgb(color):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(c))) for c in rgb)


def shade(color, amount):
    """Lighten (amount > 0) towards white or darken (amount < 0) towards black."""
    r, g, b = _rgb(color)
    target = 255 if amount > 0 else 0
    a = abs(amount)
    return _hex((r + (target - r) * a, g + (target - g) * a, b + (target - b) * a))


def bevel_pixels(base, width=SIZE, height=SIZE, *, inset=False, rim=None, shadow_rows=0,
                 backdrop=None, radius=2, band=BORDER, flat_body=False):
    """Rows of hex colours (None = transparent) for a bevelled surface.

    Raised: light top edge, vertical gradient, dark lower edge.
    Inset:  dark top edge and a lighter lower lip, as a surface pressed in.
    ttk tiles the centre of an image element instead of stretching it, so the
    gradient lives only in the top and bottom ``band`` rows and the centre is
    flat; otherwise stretched widgets would show stripes. ``flat_body`` keeps
    the whole body the base colour (cards, so their contents blend in).
    ``shadow_rows`` adds a soft drop shadow under the surface, blended into ``backdrop``.
    """
    top, bottom = (shade(base, -.16), shade(base, .06)) if inset else (shade(base, .16), shade(base, -.14))
    rim = rim or shade(base, -.5)
    light, dark = shade(base, .38), shade(base, -.38)
    body = height - shadow_rows
    rows = []
    for y in range(height):
        if y >= body:
            fade = (y - body + 1) / (shadow_rows + 1)
            color = _hex(tuple(s + (b - s) * fade for s, b in zip(_rgb("#020508"), _rgb(backdrop or "#0a1119"))))
            rows.append([None if x < radius or x >= width - radius else color for x in range(width)])
            continue
        if flat_body or band <= y < body - band:
            fill = base
        elif y < band:
            t = y / max(1, band)
            fill = _hex(tuple(a + (b - a) * t for a, b in zip(_rgb(top), _rgb(base))))
        else:
            t = (y - (body - band)) / max(1, band - 1)
            fill = _hex(tuple(a + (b - a) * t for a, b in zip(_rgb(base), _rgb(bottom))))
        row = []
        for x in range(width):
            edge = x in (0, width - 1) or y in (0, body - 1)
            corner = (min(x, width - 1 - x) + min(y, body - 1 - y)) < radius
            if corner:
                row.append(None)
            elif edge:
                row.append(rim)
            elif y == 1:
                row.append(dark if inset else light)
            elif y == body - 2:
                row.append(light if inset else dark)
            elif x == 1 and not flat_body:
                row.append(shade(fill, -.12) if inset else shade(fill, .08))
            elif x == width - 2 and not flat_body:
                row.append(shade(fill, .04) if inset else shade(fill, -.12))
            else:
                row.append(fill)
        rows.append(row)
    return rows


def photo(master, rows):
    height, width = len(rows), len(rows[0])
    image = tk.PhotoImage(master=master, width=width, height=height)
    data = " ".join("{" + " ".join(c or "#000000" for c in row) + "}" for row in rows)
    image.put(data, to=(0, 0))
    for y, row in enumerate(rows):
        for x, color in enumerate(row):
            if color is None:
                image.transparency_set(x, y, True)
    image._legacy_rows = rows          # Midnight pixels, re-mapped when the theme changes
    try:
        import design_system
        if design_system.SYSTEM._serves(image):
            _IMAGES.append(image)
            if design_system.SYSTEM.theme.name != "Midnight":
                repaint(image, design_system.SYSTEM.palette)
    except ImportError:
        pass
    return image


_IMAGES = []


def repaint(image, palette):
    """Redraw a depth image in the theme's colours (same shape, same transparency)."""
    rows = [[palette(c) if c else None for c in row] for row in image._legacy_rows]
    data = " ".join("{" + " ".join(c or "#000000" for c in row) + "}" for row in rows)
    image.put(data, to=(0, 0))
    for y, row in enumerate(rows):
        for x, color in enumerate(row):
            if color is None:
                image.transparency_set(x, y, True)


def repaint_all(palette, root=None):
    """Repaint the depth images of ``root``'s interpreter only; images of earlier (possibly
    destroyed) interpreters are dropped without calling into them."""
    tk_app = getattr(root, "tk", None)
    alive = []
    for image in _IMAGES:
        if tk_app is not None and image.tk is not tk_app:
            continue
        try:
            repaint(image, palette)
            alive.append(image)
        except tk.TclError:
            pass
    _IMAGES[:] = alive


# style name -> (normal, hover, disabled) base colours
BUTTONS = {
    "TButton": ("#1b3146", "#26425d", "#121c27"),
    "Nav.TButton": ("#14283a", "#21384f", "#121c27"),
    "Tile.TButton": ("#16293b", "#22394f", "#121c27"),
    "Active.TButton": ("#25615f", "#2f716e", "#1b3a3c"),
    "Active.Compact.TButton": ("#25615f", "#2f716e", "#1b3a3c"),
    "Active.Nav.TButton": ("#25615f", "#2f716e", "#1b3a3c"),
    "Selected.Tile.TButton": ("#25615f", "#2f716e", "#1b3a3c"),
    "Mixed.Tile.TButton": ("#25615f", "#2f716e", "#1b3a3c"),
    "Go.TButton": ("#2b5a5b", "#386b67", "#1b3a3c"),
    "Big.Go.TButton": ("#47d3dc", "#6aeef4", "#20414a"),
    "Blackout.TButton": ("#a8283f", "#bd3a54", "#4a2029"),
    "Bar.TButton": ("#1b3146", "#26425d", "#121c27"),
    "Mode.TButton": ("#14283a", "#21384f", "#121c27"),
    "Active.Bar.TButton": ("#25615f", "#2f716e", "#1b3a3c"),
    "Active.Mode.TButton": ("#25615f", "#2f716e", "#1b3a3c"),
    "Active.Deck.TButton": ("#25615f", "#2f716e", "#1b3a3c"),
    "Tight.Active.Deck.TButton": ("#25615f", "#2f716e", "#1b3a3c"),
    "Primary.TButton": ("#47d3dc", "#6aeef4", "#20414a"),
    "Primary.Big.TButton": ("#47d3dc", "#6aeef4", "#20414a"),
    "Primary.Key.TButton": ("#47d3dc", "#6aeef4", "#20414a"),
    "Active.Key.TButton": ("#25615f", "#2f716e", "#1b3a3c"),
    "Step.TButton": ("#14283a", "#21384f", "#121c27"),
    "Active.Step.TButton": ("#25615f", "#2f716e", "#1b3a3c"),
}


def apply_depth(root, style, *, panel="#0d1823", background="#0a1119", control="#102131", accent="#55ebf0"):
    """Install the 3D element images and layouts. Safe to call more than once per root."""
    cache = getattr(root, "_depth_images", None)
    if cache is not None:
        return cache
    images = {}

    def element(name, rows_by_state, border, padding=None, sticky="nsew"):
        made = {state: photo(root, rows) for state, rows in rows_by_state.items()}
        images[name] = made
        spec = [made["normal"]]
        for state in ("disabled", "pressed", "active", "focus", "selected"):
            if state in made:
                spec.append((state if state != "pressed" else "pressed !disabled", made[state]))
        options = {"border": border, "sticky": sticky}
        if padding is not None:
            options["padding"] = padding
        style.element_create(name, "image", spec[0], *spec[1:], **options)

    for style_name, (normal, hover, disabled) in BUTTONS.items():
        name = f"Depth{len(images)}.border"
        element(name, {"normal": bevel_pixels(normal), "active": bevel_pixels(hover),
                       "pressed": bevel_pixels(shade(normal, -.08), inset=True),
                       "disabled": bevel_pixels(disabled, rim=shade(disabled, -.3))}, BORDER,
                padding=(3, 2, 3, 2))
        style.layout(style_name, [(name, {"sticky": "nsew", "children": [
            ("Button.focus", {"sticky": "nsew", "children": [
                ("Button.padding", {"sticky": "nsew", "children": [
                    ("Button.label", {"sticky": "nsew"})]})]})]})])
    style.configure("TButton", focuscolor=accent)

    # Raised cards for every LabelFrame, with a drop shadow onto the page.
    element("DepthCard.border", {"normal": bevel_pixels(panel, 32, 34, shadow_rows=3, backdrop=panel,
                                                         radius=3, rim="#1d3043", flat_body=True)},
            (8, 8, 8, 11))
    style.layout("TLabelframe", [("DepthCard.border", {"sticky": "nsew"})])

    # Inset entry fields; the rim lights up in the accent colour on focus.
    field = {"normal": bevel_pixels(control, inset=True, rim="#060c12", band=4),
             "focus": bevel_pixels(control, inset=True, rim=accent, band=4),
             "disabled": bevel_pixels(shade(control, -.2), inset=True, rim="#060c12", band=4)}
    for kind in ("Entry", "Combobox", "Spinbox"):
        name = f"Depth{kind}.field"
        element(name, field, (5, 5, 5, 5), padding=(2, 1, 2, 1))
        layout = style.layout(f"T{kind}")
        style.layout(f"T{kind}", _replace(layout, f"{kind}.field", name))

    # Gradient table headings.
    element("DepthHeading.cell", {"normal": bevel_pixels(control, radius=0, band=4),
                                  "active": bevel_pixels("#22394f", radius=0, band=4)}, (4, 4, 4, 4))
    style.layout("Treeview.Heading", _replace(style.layout("Treeview.Heading"), "Treeheading.cell",
                                              "DepthHeading.cell"))

    # Rounded progress bars: inset trough, glossy accent fill.
    element("DepthBar.trough", {"normal": bevel_pixels("#14212e", 16, 12, inset=True, rim="#060c12",
                                                        radius=2, band=4)}, (5, 4, 5, 4), padding=(2, 2, 2, 2))
    element("DepthBar.pbar", {"normal": bevel_pixels(accent, 16, 12, rim=shade(accent, -.35), radius=3, band=4)},
            (5, 4, 5, 4))
    style.layout("Horizontal.TProgressbar", [("DepthBar.trough", {"sticky": "nsew", "children": [
        ("DepthBar.pbar", {"side": "left", "sticky": "ns"})]})])

    # Raised scrollbar thumbs.
    for orientation in ("Vertical", "Horizontal"):
        name = f"Depth{orientation}.thumb"
        element(name, {"normal": bevel_pixels("#22384d", 14, 14, radius=3, band=4),
                        "active": bevel_pixels("#2d4a64", 14, 14, radius=3, band=4)}, (4, 4, 4, 4))
        style.layout(f"{orientation}.TScrollbar", _replace(style.layout(f"{orientation}.TScrollbar"),
                                                           f"{orientation}.Scrollbar.thumb", name))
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


def bevel_canvas_box(canvas, x0, y0, x1, y1, fill, tags=(), width=1, outline=None):
    """Draw a raised box on a Canvas: body, top highlight, lower shade. Three items."""
    items = [canvas.create_rectangle(x0, y0, x1, y1, fill=fill, outline=outline or shade(fill, -.45),
                                     width=width, tags=tags)]
    if x1 - x0 > 4 and y1 - y0 > 4:
        items.append(canvas.create_line(x0 + 1, y0 + 1, x1 - 1, y0 + 1, fill=shade(fill, .28), tags=tags))
        items.append(canvas.create_line(x0 + 1, y1 - 1, x1 - 1, y1 - 1, fill=shade(fill, -.3), tags=tags))
    return items
