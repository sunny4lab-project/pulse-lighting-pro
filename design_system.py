"""Pulse design system: themes, type scale, interface scaling (Figma 80:1036, 80:1358, 80:1485).

One place owns colour, type and size. Pages keep working unchanged because the engine sits under
Tk:

- Fonts: every font tuple a page passes (``("Segoe UI", 9, "bold")``) and every ttk style font is
  replaced by a named font of the type scale. Named fonts are resized in place, so a scale change
  re-lays out every window at once without rebuilding a page.
- Colours: the existing pages were drawn in the Midnight palette. Each colour a page passes is
  mapped to the selected theme by its role (neutral surface or text ramp, accent, good, warning,
  fault). Saturated "data" colours (fixture colours, effect hues, beam colours) are left alone.
  Switching theme re-maps the colours of existing widgets, canvas items and ttk styles in place.
- ttk styles configured anywhere are recorded, so a theme or scale change re-applies them.

Nothing here touches the lighting engine or the output worker. A theme or scale change runs on
the Tk thread in tens of milliseconds; the output worker keeps sending its last frame meanwhile.

Sizes are Figma pixels at 100 %. On Windows and Linux they are converted with the display DPI
(Tk's pixels-per-point); on macOS a logical point is one Figma pixel and Retina doubling is done
by the system.
"""
import colorsys
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

SCALES = (100, 125, 150, 175, 200)
DEFAULT_THEME, DEFAULT_SCALE = "Midnight", 100

# Type scale, Figma pixels at 100 %: the approved Effects frame (53:1120). Larger text is the operator's
# text size (100-200 %), never a page's own choice.
TYPE = {
    "secondary": (13, "normal"), "secondary.bold": (13, "semibold"),
    "body": (14, "normal"), "body.bold": (14, "semibold"),
    "label": (14, "medium"), "label.bold": (14, "semibold"),
    "field": (14, "medium"),
    "tag": (12, "bold"), "tag.plain": (12, "medium"),
    "button": (14, "semibold"),
    "card": (16, "bold"),
    "section": (17, "bold"),
    "value": (17, "semibold"),
    "subheading": (18, "bold"),
    "metric": (24, "bold"),
    "page": (28, "bold"),
    "display": (28, "bold"),
    # Figures and the words of the status bar: as the roles without "figure.", in a look with a typeface for figures in that one.
    "figure.value": (17, "semibold"), "figure.label.bold": (14, "semibold"), "figure.secondary.bold": (13, "semibold"),
    "figure.field": (14, "medium"),
    # The frame of the Nocturne look (nocturne_frame).
    "frame.brand": (25, "bold"), "frame.title": (22, "semibold"), "frame.stop": (18, "medium"), "frame.group": (15, "normal"), "frame.group.on": (15, "semibold"),
    "frame.page": (12.5, "normal"), "frame.page.on": (12.5, "medium"), "frame.key": (15, "medium"),
    "figure.frame.brand": (10, "medium"), "figure.frame.tag": (12, "medium"), "figure.frame.state": (13, "medium"), "figure.frame.level": (20, "medium"),
    "figure.frame.status": (14, "medium"), "figure.frame.group": (16, "medium"),
    "nocturne.page": (34, "semibold"), "nocturne.dock": (24, "semibold"), "nocturne.section": (20, "semibold"), "nocturne.cue": (26, "semibold"),
    "figure.nocturne.number": (34, "medium"), "figure.nocturne.level": (24, "medium"),
}
# The Medium and Semi Bold are families of their own to Tk, which only knows normal and bold: (names it may go by, Tk weight).
FACES = {
    "Inter": {"medium": (("Inter Medium",), "normal"), "semibold": (("Inter SemiBold",), "bold")},
    "IBM Plex Sans": {"medium": (("IBM Plex Sans Medm", "IBM Plex Sans Medium"), "normal"),
                      "semibold": (("IBM Plex Sans SmBld", "IBM Plex Sans SemiBold"), "bold")},
    # Every figure is Medium in the drawing; there is no Semi Bold and no Bold of it here.
    "IBM Plex Mono": dict.fromkeys(("medium", "semibold", "bold"), (("IBM Plex Mono Medm", "IBM Plex Mono Medium"), "normal")),
}

# Font sizes the existing pages use (points) and the type role each becomes.
LEGACY_SIZE_ROLE = {6: "secondary", 7: "secondary", 8: "secondary", 9: "secondary", 10: "body", 11: "label",
                    12: "value", 13: "section", 14: "section", 15: "subheading", 16: "subheading",
                    17: "subheading", 18: "metric", 19: "metric", 20: "page", 21: "page", 22: "display"}
LEGACY_FAMILIES = {"Segoe UI", "Helvetica", "Arial", "Inter", "TkDefaultFont", "SF Pro Text"}

# Control dimensions, Figma pixels at 100 %.
SPACE = {"xs": 4, "s": 8, "m": 12, "l": 16, "xl": 24, "control_h": 44, "radius": 8, "row": 34}


class Theme:
    """Semantic colours. ``ramp`` runs from the page background to the strongest text."""

    def __init__(self, name, description, *, bg, panel, raised, control, border, muted, text,
                 accent, accent_text, accent_soft, accent_soft_text, good, warn, bad, bad_soft, blackout,
                 light=False, primary=None, chosen=None, chosen_text=None, nav=None, solid_stop=False,
                 family=None, figures=None, weights=None, exact=False):
        self.name, self.description, self.light = name, description, light
        self.bg, self.panel, self.raised, self.control, self.border = bg, panel, raised, control, border
        self.muted, self.text = muted, text
        self.accent, self.accent_text, self.accent_soft, self.accent_soft_text = (
            accent, accent_text, accent_soft, accent_soft_text)
        self.good, self.warn, self.bad, self.bad_soft, self.blackout = good, warn, bad, bad_soft, blackout
        # Keys: the main one of a page, the chosen one of a row, the page one is on. As the accent unless a look says otherwise.
        self.primary, self.chosen, self.chosen_text = primary or accent, chosen or accent_soft, chosen_text or accent_soft_text
        self.nav, self.solid_stop = nav or accent_soft, solid_stop or light
        self.exact = exact                                   # the surfaces come out exactly as named here (Palette)
        self.weights = weights or {}                         # {role of the type scale: weight} where the look differs from TYPE
        self.family, self.figures = family, figures          # typefaces of its own; else Inter for everything
        self.flat_keys = chosen is not None                  # chosen keys without an outline of their own

    def line(self):
        """Outline of an active or selected control: the accent, half as strong (Figma #39818d on Midnight)."""
        return self.accent if self.light or self.name == "High Contrast" else _hex(
            _mix(_rgb(self.panel), _rgb(self.accent), .5))

    def tokens(self):
        return {k: v for k, v in vars(self).items() if isinstance(v, str) and v.startswith("#")}


# The palette the pages' colours are written in. Every theme, Midnight included, is a mapping of it.
DRAWN = Theme("Drawn", "Colours as written in the pages",
              bg="#0a1119", panel="#0d1823", raised="#202d3d", control="#102131", border="#35536c",
              muted="#a1b4c6", text="#edf6fd", accent="#55ebf0", accent_text="#04222a",
              accent_soft="#245756", accent_soft_text="#c8f5eb", good="#5de1a0", warn="#e9ba73",
              bad="#ff8a9a", bad_soft="#45161f", blackout="#a8283f")

THEMES = {
    # The approved Effects frame (Figma 53:1120): near-black navy, thin slate outlines, cyan.
    "Midnight": Theme("Midnight", "Navy and cyan",
                      bg="#070d15", panel="#0f1c29", raised="#17293b", control="#0a141f", border="#2e475b",
                      muted="#b0c1d0", text="#f1f8fe", accent="#57e3ec", accent_text="#05202b",
                      accent_soft="#153541", accent_soft_text="#55ebf0", good="#49e8a3", warn="#f0bd76",
                      bad="#ff8a9a", bad_soft="#3d1620", blackout="#b82f4a"),
    # The Studio Workbench frames (Figma 85 to 90): slate blue with a soft blue accent.
    # (The page colour comes out as #111b2a: pages draw it a step above the darkest one.)
    "Workbench": Theme("Workbench", "Slate and soft blue",
                       bg="#01060d", panel="#19263a", raised="#24334b", control="#0b1323", border="#364864",
                       muted="#c2cfe3", text="#f4f7ff", accent="#a7c6ff", accent_text="#101827",
                       accent_soft="#2f4669", accent_soft_text="#dbe7ff", good="#78e9af", warn="#ffd28a",
                       bad="#ff8395", bad_soft="#43202f", blackout="#b82f4a"),
    # Figma 80:1036 Studio Workbench.
    "Graphite": Theme("Graphite", "Charcoal and lime",
                      bg="#181a1d", panel="#1e2125", raised="#2b3036", control="#22262b", border="#49525b",
                      muted="#c0c8d0", text="#f4f6f8", accent="#d0f477", accent_text="#1c2217",
                      accent_soft="#344529", accent_soft_text="#d9fba6", good="#a8e6a4", warn="#ffd09b",
                      bad="#ff9aa6", bad_soft="#4a1f27", blackout="#ae1d37"),
    # Figma 80:1358 Performance Deck.
    "Performance": Theme("Performance", "Dark plum and amber",
                         bg="#151217", panel="#201a22", raised="#2f2533", control="#211b24", border="#534059",
                         muted="#d4c6cd", text="#fff6ed", accent="#ffc176", accent_text="#2a1a08",
                         accent_soft="#483120", accent_soft_text="#ffd29c", good="#9fe0b0", warn="#ffd29c",
                         bad="#ff9aa6", bad_soft="#4a1d2a", blackout="#b21d37"),
    # Figma 80:1485 Guided Setup.
    "Studio Light": Theme("Studio Light", "Ivory and forest green",
                          bg="#f3f1eb", panel="#fffefa", raised="#f1f1ec", control="#ebeae3", border="#d4d7ca",
                          muted="#526256", text="#1f2d24", accent="#236647", accent_text="#ffffff",
                          accent_soft="#ddefe0", accent_soft_text="#205b3c", good="#1f6b3f", warn="#8b4b0c",
                          bad="#a01d33", bad_soft="#f6dde0", blackout="#a82036", light=True),
    # Nocturne, approved by the owner on 29 December 2026 (Figma Q3WOZ4nP40mqq7OaWre3Ae, 35:216). Its names there: base, surface, surface2,
    # rail, line, sub, text, violet, dark, ok, amber, red. Not drawn there: the dark violet behind a chosen row, and a red that can be
    # read as text (its own red is for the Blackout key).
    "Nocturne": Theme("Nocturne", "Carbon, ivory and lavender",
                      bg="#151417", panel="#211f25", raised="#29262e", control="#1b191e", border="#35323b",
                      muted="#a8a3af", text="#f2eee9", accent="#c7b8fa", accent_text="#131117",
                      accent_soft="#383149", accent_soft_text="#ddd3fc", good="#a2d6bc", warn="#ffc18a",
                      bad="#f59aa3", bad_soft="#3f1c23", blackout="#b83240",
                      primary="#f2eee9", chosen="#c7b8fa", chosen_text="#131117", nav="#29262e", solid_stop=True,
                      family="IBM Plex Sans", figures="IBM Plex Mono", weights={"button": "medium"}, exact=True),
    # Maximum contrast: black surfaces, white text and outlines, saturated status colours.
    "High Contrast": Theme("High Contrast", "Black and white",
                           bg="#000000", panel="#000000", raised="#101010", control="#141414", border="#ffffff",
                           muted="#ffffff", text="#ffffff", accent="#ffffff", accent_text="#000000",
                           accent_soft="#2e2e2e", accent_soft_text="#ffffff", good="#00ff66", warn="#ffd400",
                           bad="#ff4d4d", bad_soft="#3d0000", blackout="#d0001f"),
}

from light_colour import LightColour

COLOR_OPTIONS = frozenset((
    "background", "bg", "foreground", "fg", "fill", "outline", "activebackground", "activeforeground",
    "highlightbackground", "highlightcolor", "troughcolor", "selectbackground", "selectforeground",
    "insertbackground", "disabledforeground", "readonlybackground", "activefill", "activeoutline",
    "disabledfill", "disabledoutline", "selectcolor", "insertcolor", "fieldbackground", "bordercolor",
    "lightcolor", "darkcolor", "arrowcolor", "focuscolor"))
STYLE_SCALED = ("padding", "rowheight", "arrowsize", "sliderlength", "thickness", "borderwidth_scaled")

_MIDNIGHT = DRAWN


def _rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _hex(rgb):
    return "#" + "".join(f"{max(0, min(255, round(c * 255))):02x}" for c in rgb)


def _mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _lightness(value):
    return colorsys.rgb_to_hls(*_rgb(value))[1]


def _ramp(points, value):
    """Piecewise-linear colour from [(L, colour)] sorted by L."""
    if value <= points[0][0]:
        return points[0][1]
    for (l0, c0), (l1, c1) in zip(points, points[1:]):
        if value <= l1:
            t = 0 if l1 == l0 else (value - l0) / (l1 - l0)
            return _mix(c0, c1, t)
    return points[-1][1]


class Palette:
    """Maps a colour from the Midnight-drawn pages to the selected theme, by role."""

    FAMILY_ROLES = (("accent", "accent_soft", "accent"), ("good", "bad_soft", "good"),
                    ("warn", "bad_soft", "warn"), ("bad", "bad_soft", "bad"))

    def __init__(self, theme):
        self.theme = theme
        self.cache = {}
        self.reverse = {}
        legacy = _MIDNIGHT
        roles = ("bg", "panel", "control", "raised", "border", "muted", "text")
        self.neutral = sorted((_lightness(getattr(legacy, r)), _rgb(getattr(theme, r))) for r in roles)
        if theme.exact:
            # In the older looks the page came out a step above their darkest colour, because the ramp begins at black; they stay as they are.
            self.neutral = [(0.0, self.neutral[0][1]), *self.neutral, (1.0, self.neutral[-1][1])]
        else:
            self.neutral[0] = (0.0, self.neutral[0][1])
            self.neutral[-1] = (1.0, self.neutral[-1][1])
        soft = lambda role: _lightness(getattr(legacy, role))
        self.accent = [(0.0, _rgb(theme.bg)), (soft("accent_soft"), _rgb(theme.accent_soft)),
                       (soft("accent"), _rgb(theme.accent)), (soft("accent_soft_text"), _rgb(theme.accent_soft_text)),
                       (1.0, _rgb(theme.text))]
        self.status = {}
        for role in ("good", "warn", "bad"):
            self.status[role] = [(0.0, _rgb(theme.bg)), (soft("bad_soft"), _rgb(theme.bad_soft if role == "bad"
                                 else _hex(_mix(_rgb(theme.bg), _rgb(getattr(theme, role)), .25)))),
                                 (soft(role), _rgb(getattr(theme, role))), (1.0, _rgb(theme.text))]
        # The Midnight role colours claim their exact theme colours first, so a page colour that
        # lands on the same value is the one nudged, never a role colour.
        for role in ("bg", "panel", "raised", "control", "border", "muted", "text", "accent", "accent_soft",
                     "accent_soft_text", "good", "warn", "bad", "bad_soft", "blackout", "accent_text"):
            self(getattr(legacy, role))

    # Exact page colours with a fixed role: the Blackout button keeps the theme's blackout red.
    EXPLICIT = {"#a8283f": ("blackout", 0), "#a22940": ("blackout", 0), "#bd3a54": ("blackout", .14),
                "#b73752": ("blackout", .1), "#4a2029": ("blackout", -.55), "#47d3dc": ("accent", 0),
                "#4fdbe3": ("accent", 0), "#6aeef4": ("accent", .15), "#04222a": ("accent_text", 0),
                "#c8f5ec": ("chosen_text", 0)}

    def classify(self, value):
        """Role of a page colour: neutral ramp, accent, good, warn, bad, or data (left alone).

        Uses chroma (max - min) rather than HLS saturation, which calls near-white text saturated."""
        r, g, b = _rgb(value)
        hue, light, _sat = colorsys.rgb_to_hls(r, g, b)
        hue *= 360
        chroma = max(r, g, b) - min(r, g, b)
        if chroma < 0.10 or (185 <= hue <= 235 and chroma < 0.36):
            return "neutral", light
        if 160 <= hue < 200:
            return "accent", light
        if 120 <= hue < 160 and chroma >= 0.15:
            return "good", light
        if 25 <= hue < 55 and chroma >= 0.15:
            return "warn", light
        if (hue >= 335 or hue < 12) and chroma >= 0.15:
            return "bad", light
        return "data", light

    def __call__(self, value):
        """The theme's colour for a page colour (strings other than #rrggbb pass through)."""
        if not isinstance(value, str) or len(value) != 7 or value[0] != "#":
            return value
        key = value.lower()
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        explicit = self.EXPLICIT.get(key)
        if key in ("#ffffff", "#000000"):
            result = key                       # pure white text on coloured buttons; black canvases
        elif explicit is not None:
            role, amount = explicit
            base = _rgb(getattr(self.theme, role))
            result = _hex(_mix(base, (1, 1, 1) if amount > 0 else (0, 0, 0), abs(amount)))
        else:
            role, light = self.classify(key)
            if role == "neutral":
                result = _hex(_ramp(self.neutral, light))
            elif role == "accent":
                result = _hex(_ramp(self.accent, light))
            elif role in self.status:
                result = _hex(_ramp(self.status[role], light))
            else:
                result = key                       # data colour: fixture, beam or effect hue
        # Keep the mapping one-to-one (nudging the blue channel by a step when two page colours
        # land on the same theme colour), so widgets can be re-themed again later without drift.
        if self.reverse.get(result, key) != key:
            base = [int(result[i:i + 2], 16) for i in (1, 3, 5)]
            for step in range(1, 4096):
                channel, size = step % 3, (step + 2) // 3
                trial = list(base)
                # Move away from the nearer limit so near-black and near-white both have room.
                trial[channel] += -size if trial[channel] > 127 else size
                if not 0 <= trial[channel] <= 255:
                    continue
                candidate = "#" + "".join(f"{v:02x}" for v in trial)
                if self.reverse.get(candidate, key) == key:
                    result = candidate
                    break
        self.cache[key] = result
        self.reverse[result] = key
        return result

    def original(self, value):
        """The Midnight colour a theme colour came from (for re-theming existing widgets)."""
        if not isinstance(value, str):
            return value
        return self.reverse.get(value.lower(), value)


class DesignSystem:
    """Installed once per process (``install(root)``)."""

    def __init__(self):
        self.root = None
        self.theme = THEMES[DEFAULT_THEME]
        self.palette = Palette(self.theme)
        self.scale = DEFAULT_SCALE / 100
        self.family = None
        self.interps = {}             # Tk interpreter -> its root, where the named fonts exist
        self.styles = {}             # style -> {option: original value}
        self.maps = {}               # style -> {option: original state list}
        self.listeners = []
        self.keepalives = []          # called during long re-theming walks (the output watchdog)
        self.guards = []              # guard(True) before a theme/size change, guard(False) once laid out
        self._walked = 0
        self._style_configure = None
        self._style_map = None
        self._options = None
        self.installed = False

    # ---- sizing
    def px_factor(self):
        if self.root is None or sys.platform == "darwin":
            return 1.0
        try:
            return float(self.root.tk.call("tk", "scaling")) * 72 / 96
        except tk.TclError:
            return 1.0

    def px(self, figma_px):
        """Screen pixels for a Figma size at the current interface scale."""
        return max(1, round(figma_px * self.scale * self.px_factor()))

    def space(self, name):
        return self.px(SPACE[name])

    # ---- fonts
    def _pick_family(self):
        # The Figma typeface, Inter, is bundled (font_assets) and registered for this process.
        try:
            import font_assets
            font_assets.register_fonts()
        except ImportError:
            pass
        families = set(tkfont.families(self.root))
        if sys.platform == "darwin":
            # The console's named fonts use Inter; Aqua's standard fonts (TkDefaultFont and the other
            # Tk* fonts) keep the system UI family (re-familying them is not safe across several Tk
            # interpreters on macOS) and only follow the type scale.
            # Aqua lists a newly registered font only after a moment, so ask for the font itself too;
            # otherwise some launches would keep the system font for the whole session.
            if "Inter" in families:
                return "Inter"
            actual = self.root.tk.call("font", "actual", ("Inter", 13), "-family")
            return "Inter" if str(actual) == "Inter" else None
        for name in ("Inter", "Segoe UI", "SF Pro Text", "Helvetica Neue"):
            if name in families:
                return name
        return tkfont.nametofont("TkDefaultFont", root=self.root).actual("family")

    # Fonts are created with plain Tcl commands, never as tkinter Font objects: a Font object's
    # destructor calls into its interpreter, and an interpreter that is already destroyed (a second
    # Tk root, as in tests) crashes Tk on macOS. Each interpreter gets the fonts once.
    def _ensure_fonts(self, root):
        tk_app = getattr(root, "tk", None)
        if tk_app is None or tk_app in self.interps:
            return tk_app is not None
        try:
            existing = set(tk_app.splitlist(tk_app.call("font", "names")))
            for role, (size, weight) in TYPE.items():
                name = f"Pulse.{role}"
                family, weight = self._face(tk_app, weight, role)
                options = ("-family", family, "-size", -self.px(size), "-weight", weight)
                tk_app.call("font", "configure" if name in existing else "create", name, *options)
        except tk.TclError:
            return False
        self.interps[tk_app] = root
        self._configure_defaults(tk_app)
        return True

    def _family_for(self, tk_app):
        if self.family:
            return self.family
        try:
            return str(tk_app.call("font", "actual", "TkDefaultFont", "-family"))
        except tk.TclError:
            return "Helvetica"

    def _has(self, tk_app, family):
        """Does this system draw ``family``? macOS lists a newly registered font late, so the font itself is asked for."""
        known = self.__dict__.setdefault("_faces", {})
        if family not in known:
            try:
                known[family] = str(tk_app.call("font", "actual", (family, 13), "-family")).startswith(family.split()[0])
            except tk.TclError:
                known[family] = False
        return known[family]

    def _face(self, tk_app, weight, role="body"):
        """(family, Tk weight): the typeface of the look when this system has it, in its own Medium or Semi Bold, else the nearest."""
        weight = self.theme.weights.get(role, weight)
        base = self._family_for(tk_app)
        own = self.theme.figures if role.startswith("figure.") else self.theme.family
        if own and self._has(tk_app, own):
            base = own
        names, tk_weight = FACES.get(base, {}).get(weight, ((), None))
        for name in names:
            if self._has(tk_app, name):
                return name, tk_weight
        return base, "normal" if weight == "medium" else "bold" if weight == "semibold" else weight

    def _configure_defaults(self, tk_app):
        for name, role in (("TkDefaultFont", "body"), ("TkTextFont", "body"), ("TkMenuFont", "body"),
                           ("TkHeadingFont", "body.bold"), ("TkCaptionFont", "label.bold"),
                           ("TkSmallCaptionFont", "secondary"), ("TkTooltipFont", "secondary"),
                           ("TkIconFont", "body")):
            size, weight = TYPE[role]
            weight = "bold" if weight in ("bold", "semibold") else "normal"
            try:
                family = ("-family", self.family) if self.family and sys.platform != "darwin" else ()
                tk_app.call("font", "configure", name, *family, "-size", -self.px(size), "-weight", weight)
            except tk.TclError:
                pass
        try:
            tk_app.call("font", "configure", "TkFixedFont", "-size", -self.px(13))
        except tk.TclError:
            pass

    def font(self, role, root=None):
        """Name of the named font for a type role ('body', 'section.bold' …)."""
        self._ensure_fonts(root or self.root)
        return f"Pulse.{role if role in TYPE else 'body'}"

    def legacy_font(self, value, root=None):
        """Named font for a page font tuple, or the value unchanged."""
        if not isinstance(value, tuple) or len(value) < 2 or value[0] not in LEGACY_FAMILIES:
            return value
        try:
            size = abs(int(value[1]))
        except (TypeError, ValueError):
            return value
        bold = any(str(part) == "bold" for part in value[2:])
        role = LEGACY_SIZE_ROLE.get(size, "display" if size > 22 else "secondary")
        if bold and not role.endswith(".bold") and role in ("secondary", "body", "label"):
            role += ".bold"
        if not self._ensure_fonts(root or self.root):
            return value
        return f"Pulse.{role}"

    def _resize_fonts(self):
        for tk_app in list(self.interps):
            try:
                for role, (size, weight) in TYPE.items():
                    family, weight = self._face(tk_app, weight, role)
                    tk_app.call("font", "configure", f"Pulse.{role}", "-family", family,
                                "-size", -self.px(size), "-weight", weight)
            except tk.TclError:
                del self.interps[tk_app]          # that interpreter has gone
                continue
            self._configure_defaults(tk_app)

    # ---- hooks
    def _translate(self, cnf, root=None):
        if not cnf:
            return cnf
        changed = None
        palette = self.palette
        for key, value in cnf.items():
            name = key[:-1] if key.endswith("_") else key
            if name in COLOR_OPTIONS and isinstance(value, str) and value[:1] == "#" and not isinstance(value, LightColour):
                new = palette(value)
            elif name == "font" and isinstance(value, tuple):
                new = self.legacy_font(value, root)
            else:
                continue
            if new is not value:
                if changed is None:
                    changed = dict(cnf)
                changed[key] = new
        return changed if changed is not None else cnf

    def _install_hooks(self):
        system = self
        original_options = tk.Misc._options

        def _options(widget, cnf, kw=None):
            if kw:
                cnf = tk._cnfmerge((cnf, kw))
            elif cnf and not isinstance(cnf, dict):
                cnf = tk._cnfmerge(cnf)
            if isinstance(cnf, dict) and system._serves(widget):
                cnf = system._translate(cnf, widget)
            return original_options(widget, cnf)
        tk.Misc._options = _options
        self._options = original_options

        original_configure = ttk.Style.configure
        original_map = ttk.Style.map

        def configure(style, name, query_opt=None, **kw):
            if query_opt is not None or not kw:
                return original_configure(style, name, query_opt, **kw)
            if not system._serves(style.master):
                return original_configure(style, name, **kw)
            record = system.styles.setdefault(name, {})
            record.update(kw)
            return original_configure(style, name, **system._style_values(kw, style.master))

        def map_(style, name, query_opt=None, **kw):
            if query_opt is not None or not kw:
                return original_map(style, name, query_opt, **kw)
            if not system._serves(style.master):
                return original_map(style, name, **kw)
            system.maps.setdefault(name, {}).update(kw)
            return original_map(style, name, **system._map_values(kw, style.master))
        ttk.Style.configure = configure
        ttk.Style.map = map_
        # Table row colours do not pass through _options: without this a stripe set up under Studio Light kept
        # the dark colour the page is written in.
        original_tag = ttk.Treeview.tag_configure

        def tag_configure(tree, tagname, option=None, **kw):
            if kw and system._serves(tree):
                kw = system._translate(kw, tree)
            return original_tag(tree, tagname, option, **kw)
        ttk.Treeview.tag_configure = tag_configure
        self._style_configure, self._style_map = original_configure, original_map

    def _serves(self, widget):
        """Only the console the design system was installed for is translated; another Tk root in
        the same process (a test, a tool window of its own) is left exactly as it was written."""
        root = self.root
        return root is not None and getattr(widget, "tk", None) is root.tk

    def _scaled_padding(self, value):
        legacy = 1.33 * self.scale * (1.0 if sys.platform == "darwin" else self.px_factor())
        if isinstance(value, (tuple, list)):
            return tuple(round(v * legacy) if isinstance(v, (int, float)) else v for v in value)
        if isinstance(value, (int, float)):
            return round(value * legacy)
        return value

    def _style_values(self, kw, root=None):
        out = {}
        for key, value in kw.items():
            if key in COLOR_OPTIONS and isinstance(value, str) and value[:1] == "#":
                value = self.palette(value)
            elif key == "font":
                value = self.legacy_font(value, root) if isinstance(value, tuple) else value
            elif key in ("padding", "arrowsize", "sliderlength", "thickness", "rowheight"):
                value = self._scaled_padding(value)
            out[key] = value
        return out

    def _map_values(self, kw, root=None):
        out = {}
        for key, states in kw.items():
            if key in COLOR_OPTIONS:
                states = [tuple(part if i < len(item) - 1 else self.palette(part) for i, part in enumerate(item))
                          for item in states]
            elif key == "font":
                states = [tuple(part if i < len(item) - 1 else self.legacy_font(part, root)
                                for i, part in enumerate(item))
                          for item in states]
            out[key] = states
        return out

    # ---- install and change
    def install(self, root, theme=None, scale=None):
        if root is not self.root:
            self.listeners = []
            self.keepalives = []
            self.guards = []
            self.interps = {}          # earlier roots may be destroyed: never call into them again
        self.root = root
        try:
            root.bind("<Destroy>", lambda event, r=root: self.release(r) if event.widget is r else None, add="+")
        except (tk.TclError, AttributeError):
            pass
        if not self.installed:
            self._install_hooks()
            self.installed = True
        self.family = self._pick_family()
        if theme in THEMES:
            self.theme = THEMES[theme]
            self.palette = Palette(self.theme)
        if scale is not None:
            self.scale = normalise_scale(scale) / 100
        self.interps.pop(getattr(root, "tk", None), None)
        self._ensure_fonts(root)
        self._resize_fonts()
        self._option_defaults()
        return self

    def release(self, root):
        """Forget a destroyed root. Holding its interpreter alive (fonts, images, callbacks) made Tk
        on macOS crash when the next Tk root drew, so nothing of it is kept."""
        tk_app = getattr(root, "tk", None)
        self.interps.pop(tk_app, None)
        if root is self.root:
            self.root = None
            self.listeners, self.keepalives, self.guards = [], [], []
        try:
            import depth_theme
            depth_theme._IMAGES[:] = [image for image in depth_theme._IMAGES if image.tk is not tk_app]
        except ImportError:
            pass

    def _option_defaults(self):
        t = self.theme
        root = self.root
        if root is None:
            return
        for pattern, value in (("*TCombobox*Listbox.background", t.panel), ("*TCombobox*Listbox.foreground", t.text),
                               ("*TCombobox*Listbox.selectBackground", t.accent_soft),
                               ("*TCombobox*Listbox.selectForeground", t.accent_soft_text),
                               ("*Listbox.background", t.panel), ("*Listbox.foreground", t.text),
                               ("*Text.background", t.panel), ("*Text.foreground", t.text),
                               ("*Menu.background", t.panel), ("*Menu.foreground", t.text)):
            root.option_add(pattern, value)

    def _guard(self, active):
        """Tell the output a long redraw is in progress (10 s watchdog allowance), or that it is over."""
        for guard in list(self.guards):
            try:
                guard(active)
            except (RuntimeError, tk.TclError, AttributeError):
                pass

    def _settle(self):
        """Run Tk's re-layout and redraw now, inside the guarded window, then release the guard."""
        try:
            self.root.update_idletasks()
        except (tk.TclError, AttributeError):
            pass
        self._beat(150)
        self._guard(False)

    def set_theme(self, name):
        """Re-theme every open window in place. Returns the time taken in ms."""
        if name not in THEMES or THEMES[name] is self.theme:
            return 0.0
        self._guard(True)
        import time
        began = time.perf_counter()
        self._beat(150)
        old = self.palette
        faces = self.theme.family, self.theme.figures
        self.theme = THEMES[name]
        self.palette = Palette(self.theme)
        other_faces = faces != (self.theme.family, self.theme.figures)
        if other_faces:
            self._resize_fonts()
        self._reapply_styles()
        try:
            import depth_theme
            depth_theme.repaint_all(self.palette, self.root)
        except ImportError:
            pass
        self._recolour(self.root, old)
        self._option_defaults()
        for listener in list(self.listeners):
            try:
                listener("theme")
            except tk.TclError:
                pass
            if other_faces:                                  # words have another width: what is measured by them is measured again
                try:
                    listener("scale")
                except tk.TclError:
                    pass
        self._settle()
        return (time.perf_counter() - began) * 1000

    def set_scale(self, percent):
        import time
        began = time.perf_counter()
        self._guard(True)
        self.scale = normalise_scale(percent) / 100
        self._resize_fonts()
        self._reapply_styles()
        for listener in list(self.listeners):
            try:
                listener("scale")
            except tk.TclError:
                pass
        self._settle()
        return (time.perf_counter() - began) * 1000

    def refresh_dpi(self):
        self._resize_fonts()
        self._reapply_styles()

    def _reapply_styles(self):
        if self.root is None:
            return
        style = ttk.Style(self.root)
        for name, options in self.styles.items():
            try:
                self._style_configure(style, name, **self._style_values(options))
            except tk.TclError:
                pass
        for name, options in self.maps.items():
            try:
                self._style_map(style, name, **self._map_values(options))
            except tk.TclError:
                pass

    def _beat(self, amount=1):
        self._walked += amount
        if self._walked >= 150:
            self._walked = 0
            self.alive()

    def alive(self):
        """The window is at work, not stuck: the output's watchdog hears of it."""
        for keepalive in list(self.keepalives):
            try:
                keepalive()
            except (RuntimeError, tk.TclError, AttributeError):
                pass

    def _recolour(self, widget, old):
        if widget is None:
            return
        self._beat()
        new = self.palette
        try:
            keys = widget.keys()
        except tk.TclError:
            keys = ()
        changes = {}
        for key in keys:
            if key in ("background", "bg") and getattr(widget, "light_colour", False):
                continue                      # the colour of a light, not of the interface
            if key in COLOR_OPTIONS:
                try:
                    value = str(widget.cget(key))
                except tk.TclError:
                    continue
                if value.startswith("#") and len(value) == 7:
                    mapped = new(old.original(value))
                    if mapped != value:
                        changes[key] = mapped
        if changes:
            try:
                self._options and widget.tk.call((widget._w, "configure") + self._options(widget, changes))
            except tk.TclError:
                pass
        cls = widget.winfo_class()
        if cls == "Canvas":
            self._recolour_canvas(widget, old)
        elif cls == "Treeview":
            self._recolour_tags(widget, old, ("tag", "names"), ("tag", "configure"))
        elif cls == "Text":
            self._recolour_tags(widget, old, ("tag", "names"), ("tag", "configure"))
        for child in widget.winfo_children():
            self._recolour(child, old)

    def _recolour_canvas(self, canvas, old):
        new = self.palette
        call = canvas.tk.call
        for item in call(canvas._w, "find", "all"):
            self._beat()
            try:
                config = call(canvas._w, "itemconfigure", item)
            except tk.TclError:
                continue
            changes = []
            for entry in canvas.tk.splitlist(config):
                parts = canvas.tk.splitlist(entry)
                if len(parts) < 5:
                    continue
                key, value = str(parts[0]).lstrip("-"), str(parts[4])
                if key in COLOR_OPTIONS and value.startswith("#") and len(value) == 7:
                    mapped = new(old.original(value))
                    if mapped != value:
                        changes += ["-" + key, mapped]
            if changes:
                call(canvas._w, "itemconfigure", item, *changes)

    def _recolour_tags(self, widget, old, names_cmd, configure_cmd):
        new = self.palette
        try:
            names = widget.tk.splitlist(widget.tk.call(widget._w, *names_cmd))
        except tk.TclError:
            return
        for tag in names:
            changes = []
            for key in ("foreground", "background"):
                try:
                    value = str(widget.tk.call(widget._w, *configure_cmd, tag, "-" + key))
                except tk.TclError:
                    continue
                if value.startswith("#") and len(value) == 7:
                    mapped = new(old.original(value))
                    if mapped != value:
                        changes += ["-" + key, mapped]
            if changes:
                widget.tk.call(widget._w, *configure_cmd, tag, *changes)


def normalise_scale(percent):
    """The nearest supported interface scale (100–200 %); older settings below 100 % become 100 %."""
    try:
        value = int(percent)
    except (TypeError, ValueError):
        return DEFAULT_SCALE
    return min(SCALES, key=lambda s: (abs(s - value), s))


SYSTEM = DesignSystem()


def install(root, theme=None, scale=None):
    return SYSTEM.install(root, theme, scale)


def tokens():
    return SYSTEM.theme.tokens()


def color(role):
    return getattr(SYSTEM.theme, role)


def font(role):
    return SYSTEM.font(role)


def px(value):
    return SYSTEM.px(value)
