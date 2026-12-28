"""Fixture console (Figma frame 85:1875) backed by the shared patch and programmer.

Everything shown comes from the patch: fixture types are worked out from patched
attributes, statuses from address overlaps and the output session. Viewing the page
never changes the programmer selection; only operator clicks do.

Layout follows Figma 85:1875 (85:2149 on short windows): Fixture library with the preview ·
Fixture controls · Patch inspector on top, one Fixture inventory card with the Position presets below. Patch edits (name, universe,
address, group) need the patch permission, blackout and disarmed output; a rename updates
every show reference to the fixture in one step (fixture_rename.py).
"""
import capacity
from group_paths import all_groups, inside
from dataclasses import replace
from pathlib import Path
import time
import tkinter as tk
from types import SimpleNamespace
import fluid_text
from widget_updates import set_options
from tkinter import filedialog, messagebox, simpledialog, ttk
import csv

from enterprise_theme import ACCENT, PANEL, SUBTLE, TEXT, workspace_header
from fixture_controls import FixtureControls, _value_of
from patch_engine import Patch
from patch_math import FIXTURE_TYPES, fixture_statuses, fixture_type
import position_presets
import selection

BORDER = "#35536c"
MUTED = "#6f8397"
TILE = "#0f2130"
TILE_ACTIVE = "#163a44"


ID_PREFIX = {"Moving head": "MH", "LED bar": "BAR", "Colour wash": "WASH", "Dimmer": "DIM", "Other": "FX"}
MAIN_STAGE = "Main stage"
PRESET_HINT = {False: "Hover a preset to see what it needs. + Target sets stage targets.",
               True: "Hover a preset to see what it needs."}


def fixture_ids(fixtures, types):
    """Display IDs as in the frame (MH-001, WASH-001): numbered per fixture type in patch order
    (universe, address, name). They are derived, so they follow the patch."""
    counters, result = {}, {}
    for fixture in sorted(fixtures.values(), key=lambda f: (f.universe, f.address, f.name)):
        prefix = ID_PREFIX.get(types[fixture.name], "FX")
        counters[prefix] = counters.get(prefix, 0) + 1
        result[fixture.name] = f"{prefix}-{counters[prefix]:03}"
    return result


def card(parent, title, tag=""):
    """A Figma card: white title, accent tag on the right, content frame below."""
    import design_system as ds
    from depth_theme import round_corners
    frame = tk.Frame(parent, background=PANEL, highlightthickness=1, highlightbackground=BORDER, highlightcolor=BORDER)
    head = tk.Frame(frame, background=PANEL, padx=14)
    head.pack(fill="x")
    tk.Label(head, text=title, background=PANEL, foreground=TEXT, font=str(ds.font("card"))).pack(side="left", pady=9)
    frame.rule = tk.Frame(frame, background=BORDER, height=1)
    frame.rule.pack(fill="x")
    frame.tag = tk.Label(head, text=tag, background=PANEL, foreground=ACCENT, font=str(ds.font("tag")))
    frame.tag.pack(side="right")
    frame.head = head
    title_label = frame.title = head.winfo_children()[0]

    def fit_tag(event):
        # A narrow pane keeps its title; the accent tag steps aside instead of overlapping it.
        fits = title_label.winfo_reqwidth() + frame.tag.winfo_reqwidth() + 8 <= event.width
        if fits and not frame.tag.winfo_manager():
            frame.tag.pack(side="right")
        elif not fits and frame.tag.winfo_manager():
            frame.tag.pack_forget()
    head.bind("<Configure>", fit_tag, add="+")
    body = ttk.Frame(frame, padding=(12, 10))
    body.pack(fill="both", expand=True)
    frame.body = body
    return round_corners(frame)


def section(parent, title):
    """A titled part of a card (Figma 85:2124): heading and content, no border of its own."""
    frame = tk.Frame(parent, background=PANEL, padx=8)
    head = tk.Frame(frame, background=PANEL)
    head.pack(fill="x", pady=(0, 8))
    tk.Label(head, text=title, background=PANEL, foreground=SUBTLE, font=("Segoe UI", 10, "bold")).pack(side="left")
    frame.head = head
    frame.body = ttk.Frame(frame)
    frame.body.pack(fill="both", expand=True)
    return frame


class PresetTile(tk.Canvas):
    """A position preset tile: beam icon and label; dimmed while it needs setup."""

    def __init__(self, parent, name, command):
        super().__init__(parent, width=82, height=56, background=TILE, highlightthickness=1,
                         highlightbackground=BORDER, takefocus=True, cursor="hand2")
        self.name, self.command = name, command
        self.state = ("setup", "")
        self.active = False
        self.bind("<Configure>", lambda _: self.paint())
        for sequence in ("<Button-1>", "<Return>", "<space>"):
            self.bind(sequence, lambda _: self.invoke())

    def invoke(self):
        """Recall when ready; a preset that lacks setup is disabled and only says what it needs."""
        self.command(self.name, self.state[0] == "ready")

    def set_state(self, state, active):
        if (state, active) != (self.state, self.active):
            self.state, self.active = state, active
            self.paint()

    def paint(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        ready = self.state[0] == "ready"
        self.configure(background=TILE_ACTIVE if self.active else TILE,
                       highlightbackground=ACCENT if self.active else BORDER,
                       cursor="hand2" if ready else "arrow")
        tone = ACCENT if ready else MUTED
        short = h < 50                              # compact tiles: smaller icon, same label
        cx, top, size = w / 2, (5 if short else 9), (13 if short else 20)
        import tkinter.font as tkfont
        import design_system as ds
        font = tkfont.Font(root=self, font=ds.SYSTEM.legacy_font(("Segoe UI", 8)))   # the font Tk really draws
        line = font.metrics("linespace")
        two_lines = font.measure(self.name) > w - 16 and " " in self.name
        icon = True
        if two_lines:                               # a long name wraps; the icon makes room, the text keeps its size
            top, size = 3, min(size, h - 2 * line - 8)
            icon = size >= 8                        # no room for both: the name wins over the icon
        spread = {"Stage Left": -9, "Stage Right": 9, "Cross Left": -12, "Cross Right": 12}.get(self.name, 0)
        if short:
            spread = spread * 2 // 3
        if not icon:
            pass
        elif self.name == "Fan Out":
            for dx in (-10, 0, 10):
                self.create_line(cx, top, cx + dx * size // 20, top + size, fill=tone, width=2)
        else:
            self.create_polygon(cx, top, cx + spread - 6, top + size, cx + spread + 6, top + size,
                                fill="", outline=tone, width=2)
        if icon:
            self.create_line(cx - 14, top + size + 1, cx + 14, top + size + 1, fill=tone)
        self.create_text(cx, h - 2 if icon else h / 2, text=self.name.replace(" ", "\n", 1) if two_lines else self.name,
                         fill=TEXT if ready else MUTED, font=("Segoe UI", 8), anchor="s" if icon else "center",
                         justify="center")
        if not ready:
            self.create_text(w - 8, 9, text="!", fill="#e9ba73", font=("Segoe UI", 8, "bold"))


def set_wrap(label, width):
    """Change a label's wrap width only when it differs (each change re-lays out the page)."""
    if str(label.cget("wraplength")) != str(width):
        label.configure(wraplength=width)


def keep_inside(widths, total, keep, minimum=120):
    """Pane widths from the Figma proportions, adjusted so the kept panes (the inspector and the
    library) get their full requested width; the other panes give way, widest
    first, down to `minimum`. `keep` is (index, need) or a list of them."""
    widths = list(widths)
    keeps = [keep] if isinstance(keep, tuple) else list(keep)
    kept = {index for index, _need in keeps}
    for index, need in keeps:
        short = need - widths[index]
        order = sorted((i for i in range(len(widths)) if i not in kept), key=lambda i: -widths[i])
        for i in order:
            if short <= 0:
                break
            give = min(short, max(0, widths[i] - minimum))
            widths[i] -= give
            widths[index] += give
            short -= give
    return widths


PAGE_MIN = 536                      # Figma px


def build_fixture_console(page, app, open_patch):
    density = {"compact": False}
    page.columnconfigure(0, weight=1)
    page.rowconfigure(3, weight=1)
    heading = ttk.Frame(page)
    heading.grid(row=0, column=0, sticky="ew")
    actions = workspace_header(heading, "Control / Fixture management", "Fixtures",
                               "Configure, aim and monitor the fixtures in your show.")
    add_button = ttk.Button(actions, text="+  Add fixture", style="Primary.Compact.TButton", command=open_patch)
    add_button.pack(side="right")
    header_text = heading.winfo_children()[0].winfo_children()[0]
    page_crumb, page_title, page_subtitle = header_text.winfo_children()[:3]
    fitting = []

    def on_size(widget, handler):
        """Call ``handler`` with the widget's size when it changes, only while this page is shown.

        A ttk pane takes over its content's requested width only while it is not on screen, so on the
        hidden page wrapping a hint moved the panes and moving the panes wrapped the hint, for ever
        (a text-size change on another page froze the console). Shown again, the page catches up."""
        def fit(_event=None):
            if page.winfo_ismapped() and widget.winfo_width() > 1:
                handler(SimpleNamespace(widget=widget, width=widget.winfo_width(), height=widget.winfo_height()))
        widget.bind("<Configure>", fit, add="+")
        fitting.append(fit)

    def catch_up(event):
        if event.widget is page:
            for fit in fitting:
                fit()
    page.bind("<Map>", catch_up, add="+")

    # Below this width (1280 x 720 at 150 % and more) the page scrolls sideways: three panes squeezed into
    # the window cut every tab, slider and swatch.
    import design_system as ds
    floor = ttk.Frame(page, height=1, width=round(PAGE_MIN * ds.SYSTEM.scale))
    floor.grid(row=9, column=0, sticky="w")
    ds.SYSTEM.listeners.append(lambda kind: floor.winfo_exists() and floor.configure(
        width=round(PAGE_MIN * ds.SYSTEM.scale)))
    upper = ttk.Panedwindow(page, orient="horizontal")
    upper.grid(row=1, column=0, sticky="nsew", pady=(0, 10))
    # On a narrow page (1280 x 720 at 150 %) the controls get the full width and the library and the inspector
    # stand side by side under them, instead of three squeezed panes that scrolled sideways. They belong to the
    # page, so either row can hold them.
    aside = ttk.Panedwindow(page, orient="horizontal", width=300)
    library = card(page, "Fixture library")
    details = card(upper, "Fixture controls")
    properties = card(page, "Patch inspector")
    panes = {"narrow": None}

    def arrange_panes(_event=None):
        width = page.master.winfo_width()
        narrow = 1 < width < 900 * ds.SYSTEM.scale
        if narrow == panes["narrow"]:
            return
        first = panes["narrow"] is None
        panes["narrow"] = narrow
        for host in (upper, aside):
            for pane in host.panes():
                host.forget(pane)
        if narrow:
            upper.add(details, weight=1)
            aside.add(library, weight=1)
            aside.add(properties, weight=1)
            aside.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        else:
            aside.grid_remove()
            for panel, weight in ((library, 2), (details, 5), (properties, 3)):
                upper.add(panel, weight=weight)
        for panel in (library, properties):
            panel.lift()
        if not first:
            laid_out.clear()
            for host in (upper, aside):
                if host.winfo_width() > 1 and host.winfo_manager():
                    fit_panels(SimpleNamespace(widget=host, width=host.winfo_width()))
    arrange_panes()
    page.master.bind("<Configure>", arrange_panes, add="+")
    ds.SYSTEM.listeners.append(lambda kind: kind == "scale" and page.winfo_exists() and arrange_panes())

    controls_title = details.head.winfo_children()[0]

    # -- Fixture library -----------------------------------------------------------------------
    query = tk.StringVar(page)
    search_hint = ttk.Label(library.body, text="Name, group, maker, U3 or 3.101", style="Muted.TLabel", justify="left")
    search_hint.pack(anchor="w", pady=(0, 2))
    on_size(library.body, lambda event: set_wrap(search_hint, max(80, event.width - 4)))
    search = ttk.Entry(library.body, textvariable=query)
    search.pack(fill="x", pady=(0, 6))
    kind = tk.StringVar(page, value="All")
    # Type filters: the types in the show, with their counts. They wrap in a narrow library.
    chips = fluid_text.flow(ttk.Frame(library.body), shown=page.winfo_ismapped)
    fitting.append(chips._fluid_refit)
    chips.pack(fill="x", pady=(0, 6))
    chip_names = {"Moving head": "Moving", "Colour wash": "Wash", "LED bar": "Bars"}
    chip_buttons = {}
    for name in ("All", *FIXTURE_TYPES):
        chip_buttons[name] = ttk.Button(chips, style="Compact.TButton",
                                        command=lambda n=name: (kind.set(n), refresh()))
    chip_buttons["All"].pack(side="left", padx=(0, 6))
    groups = tk.StringVar(page, value="All")
    # One group: the list shows it and all its lights are selected, whatever was selected before.
    group_row = ttk.Frame(library.body)
    group_row.pack(fill="x", pady=(0, 6))
    ttk.Label(group_row, text="Group", style="Muted.TLabel").pack(side="left", padx=(0, 6))
    group_picker = ttk.Combobox(group_row, textvariable=groups, values=("All",), state="readonly", width=12)
    group_picker.pack(side="left", fill="x", expand=True)

    def choose_group(_event=None):
        name, paging["page"] = groups.get(), 0
        if name == "All":
            refresh()
        else:
            kind.set("All")
            query.set("")
            app.set_selection([n for n in selection.patch_order(app.patch) if inside(app.patch.fixtures[n].group, name)])
            refresh()
    group_picker.bind("<<ComboboxSelected>>", choose_group)

    # -- Fixture preview -----------------------------------------------------------------------
    artwork_path = Path(__file__).parent / "reference_artwork" / "enterprise-moving-head.png"
    source = tk.PhotoImage(master=library, file=artwork_path)
    if source.width() > 320:
        source = source.subsample((source.width() + 319) // 320)
    # Keep the head and lens; the frame's preview is slightly wider than tall.
    art = tk.PhotoImage(master=library, width=source.width(), height=min(source.height(), 224))
    top = max(0, (source.height() - 224) // 2)
    art.tk.call(art, "copy", source, "-from", 0, top, source.width(), top + min(source.height(), 224))
    # Short windows show the band across the lens (Figma 85:2149).
    small = tk.PhotoImage(master=library, width=min(art.width(), 232), height=76)
    left, upper_edge = max(0, (art.width() - small.width()) // 2), 20
    small.tk.call(small, "copy", art, "-from", left, upper_edge, left + small.width(), upper_edge + 76)
    medium = tk.PhotoImage(master=library, width=small.width(), height=min(art.height(), 124))
    medium.tk.call(medium, "copy", art, "-from", left, 12, left + medium.width(), 12 + medium.height())
    artwork = ttk.Label(library.body, image=medium, anchor="center")
    artwork.images = {False: medium, True: small}
    summary = ttk.Label(library.body, wraplength=290, justify="left")
    subtitle = ttk.Label(library.body, style="Muted.TLabel", wraplength=290, justify="left")

    def wrap_preview(event):
        set_wrap(summary, max(120, min(290, event.width - 4)))
        set_wrap(subtitle, max(120, min(290, event.width - 4)))
    on_size(library.body, wrap_preview)
    preview_actions = ttk.Frame(library.body)
    # Top to bottom as in the frame: picture, actions, what is selected.
    summary.pack(anchor="w", pady=(6, 0))
    subtitle.pack(anchor="w")

    # -- Fixture controls ----------------------------------------------------------------------
    controls = FixtureControls(details.body, app)
    controls_hint = ttk.Label(details.body, style="Muted.TLabel", justify="left", wraplength=360,
                              text="Select fixtures in the inventory to control them here.\n"
                                   "Changes go through the programmer and its permissions.")
    on_size(details.body, lambda event: set_wrap(controls_hint, max(160, event.width - 4)))
    on_size(details.body, lambda event: controls.stack_top(event.width))

    # -- Patch inspector -----------------------------------------------------------------------
    inspector = properties.body
    inspector.columnconfigure(0, weight=1, uniform="inspector")
    inspector.columnconfigure(1, weight=1, uniform="inspector")
    fields = {key: tk.StringVar(page) for key in ("Name", "Universe", "Address", "Group")}
    name_entry = tk.Entry(inspector, textvariable=fields["Name"], background=PANEL, foreground=TEXT,
                          insertbackground=TEXT, relief="flat", font=("Segoe UI", 14, "bold"),
                          highlightthickness=1, highlightbackground=PANEL, highlightcolor=ACCENT,
                          disabledbackground=PANEL, disabledforeground=TEXT)
    name_entry.grid(row=0, column=0, columnspan=2, sticky="ew")
    kind_label = ttk.Label(inspector, style="Muted.TLabel")
    kind_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 6))
    ttk.Label(inspector, text="Universe", style="Muted.TLabel").grid(row=2, column=0, sticky="w")
    ttk.Label(inspector, text="DMX address", style="Muted.TLabel").grid(row=2, column=1, sticky="w", padx=(8, 0))
    entries = {"Name": name_entry}
    entries["Universe"] = ttk.Spinbox(inspector, from_=1, to=capacity.UNIVERSES, textvariable=fields["Universe"], width=6)
    entries["Universe"].grid(row=3, column=0, sticky="ew", pady=(2, 6))
    entries["Address"] = ttk.Spinbox(inspector, from_=1, to=512, textvariable=fields["Address"], width=6)
    entries["Address"].grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=(2, 6))
    ttk.Label(inspector, text="Personality / mode", style="Muted.TLabel").grid(row=4, column=0, columnspan=2,
                                                                               sticky="w")
    mode = ttk.Label(inspector, padding=(8, 5), style="Mode.TLabel")
    mode.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(2, 6))
    footprint = ttk.Label(inspector, style="Footprint.TLabel", anchor="center")
    footprint.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(0, 6))
    ttk.Label(inspector, text="Fixture group", style="Muted.TLabel").grid(row=7, column=0, columnspan=2,
                                                                          sticky="w")
    entries["Group"] = ttk.Combobox(inspector, textvariable=fields["Group"])
    entries["Group"].grid(row=8, column=0, columnspan=2, sticky="ew", pady=(2, 6))
    fields["Layer"] = tk.StringVar(page)
    ttk.Label(inspector, text="Stage layer", style="Muted.TLabel").grid(row=9, column=0, columnspan=2, sticky="w")
    entries["Layer"] = ttk.Combobox(inspector, textvariable=fields["Layer"])
    entries["Layer"].grid(row=10, column=0, columnspan=2, sticky="ew", pady=(2, 6))
    status_line = ttk.Label(inspector, style="Muted.TLabel", wraplength=250, justify="left")
    on_size(inspector, lambda event: set_wrap(status_line, max(120, event.width - 4)))
    status_line.grid(row=11, column=0, columnspan=2, sticky="w")

    def say(text):
        status_line.configure(text=text)
        show_status_line()
    inspected = None

    def blocked():
        reasons = position_presets_blockers()
        if reasons:
            messagebox.showerror("Patch inspector", " ".join(reasons), parent=page)
            say(" ".join(reasons))
            return True
        return False

    def position_presets_blockers():
        from fixture_rename import rename_blockers
        return rename_blockers(app)

    def apply_changes():
        """Validate every edit first, then rename and re-route as one change."""
        nonlocal inspected
        if inspected is None or not app.command_allowed("patch"):
            return
        if blocked():
            return
        if app.patch.fixtures.get(inspected.name) is not inspected:
            refresh()
            return
        from fixture_rename import rename_fixture, validate_name
        old = inspected.name
        try:
            new = validate_name(fields["Name"].get(), app.patch, old)
            candidate = replace(inspected, universe=int(fields["Universe"].get()),
                                address=int(fields["Address"].get()), group=fields["Group"].get().strip())
            if not capacity.valid_universe(candidate.universe) or not candidate.group:
                raise ValueError(f"Enter a universe from 1 to {capacity.UNIVERSES} and a fixture group.")
            layer = " ".join(fields["Layer"].get().split()) or MAIN_STAGE
            if len(layer) > 40 or not layer.isprintable():
                raise ValueError("Stage layer names are 1–40 printable characters.")
            staged = Patch()
            for fixture in app.patch.fixtures.values():
                staged.add(candidate if fixture is inspected else fixture)
            if new != old:
                rename_fixture(app, old, new)                 # every reference, or nothing
        except (ValueError, OSError) as exc:
            messagebox.showerror("Patch inspector", str(exc), parent=page)
            say(str(exc))
            return
        app.patch.fixtures[new] = replace(candidate, name=new)
        layers = getattr(app, "stage_layers", {})
        old_layer = layers.get(new, MAIN_STAGE)
        if layer == MAIN_STAGE:
            layers.pop(new, None)                       # the default is not stored
        else:
            layers[new] = layer
        changed = [label for label, before, after in (
            ("name", old, new), ("universe", inspected.universe, candidate.universe),
            ("address", inspected.address, candidate.address), ("group", inspected.group, candidate.group),
            ("stage layer", old_layer, layer))
            if before != after]
        inspected = None
        reload = getattr(app, "installation_reload", None)
        if reload:
            reload()
        app.refresh_table()
        say(f"Updated {', '.join(changed)}." if changed else "No changes.")

    apply = ttk.Button(inspector, text="Apply patch changes", command=apply_changes, state="disabled")
    apply.grid(row=12, column=0, columnspan=2, sticky="ew", pady=(6, 0))
    open_patch_button = ttk.Button(inspector, text="Open Patch Manager", command=open_patch)
    open_patch_button.grid(row=13, column=0, columnspan=2, sticky="ew", pady=(6, 0))
    for widget in (name_entry, entries["Universe"], entries["Address"], entries["Group"], entries["Layer"]):
        widget.bind("<Return>", lambda _: apply_changes())

    # -- Fixture inventory ---------------------------------------------------------------------
    fixtures = card(page, "Fixture inventory")
    fixtures.grid(row=3, column=0, sticky="nsew")
    # The row is placed, so its fourteen buttons wrap in a narrow window instead of widening the page;
    # the shelf only follows its height.
    inventory_count = tk.Label(fixtures.head, background=PANEL, foreground=ACCENT, font=str(ds.font("card")))
    inventory_count.pack(side="left", padx=(8, 18))
    shelf = ttk.Frame(fixtures.head, height=30)          # on the card's title line: more rows of the table show
    shelf.pack(side="left", fill="x", expand=True)
    tools = fluid_text.flow(ttk.Frame(shelf), shown=page.winfo_ismapped)
    fitting.append(tools._fluid_refit)
    tools.place(x=0, y=0, relwidth=1)

    def follow_tools(event):
        if event.height > 1 and int(str(shelf.cget("height"))) != event.height:
            shelf.configure(height=event.height)
    tools.bind("<Configure>", follow_tools, add="+")
    lower = ttk.Panedwindow(fixtures.body, orient="horizontal")
    lower.pack(fill="both", expand=True)
    listing = ttk.Frame(lower)
    presets = section(lower, "Position presets")
    lower.add(listing, weight=5)
    lower.add(presets, weight=1)
    # The rows never ask for more width than a narrow window has: on the Mac Mini at 1120 px the
    # page scrolled sideways and the inspector sat off-screen.
    upper.configure(width=640)
    lower.configure(width=640)
    columns = ("Name", "Type", "Universe", "Address", "Channels", "Group", "Status")
    table = ttk.Treeview(listing, columns=columns, height=6, selectmode="extended")
    table.heading("#0", text="Fixture ID")
    table.column("#0", width=86, minwidth=70)
    for column in columns:
        table.heading(column, text="Type / model" if column == "Type" else column)
        table.column(column, width={"Type": 150, "Name": 140, "Group": 110, "Status": 84}.get(column, 70), minwidth=48,
                     anchor="w" if column in ("Name", "Type", "Group", "Status") else "center")
    from enterprise_theme import fit_tree_headings
    fit_tree_headings(table)
    table.tag_configure("conflict", foreground="#ff8a9a")
    table.tag_configure("live", foreground="#5de1a0")
    import design_system as ds

    def name_widths(kind="scale"):
        # long fixture names keep a readable width; the table scrolls sideways instead of clipping
        if kind != "scale":
            return
        scale = max(1.0, ds.SYSTEM.scale)
        try:
            for column in ("Name", "Type"):     # never below the heading's own width
                need = round(120 * scale)
                if int(table.column(column, "minwidth")) < need:
                    table.column(column, minwidth=need)
        except tk.TclError:
            pass
    name_widths()
    ds.SYSTEM.listeners.append(name_widths)
    scrollbar = ttk.Scrollbar(listing, orient="vertical", command=table.yview)
    sideways = ttk.Scrollbar(listing, orient="horizontal", command=table.xview)
    table.configure(yscrollcommand=scrollbar.set, xscrollcommand=sideways.set)
    footer_row = ttk.Frame(listing)
    footer_row.pack(side="bottom", fill="x", pady=(4, 0))
    sideways.pack(side="bottom", fill="x")
    footer = ttk.Label(footer_row, style="Muted.TLabel")
    footer.pack(side="left")
    page_next = ttk.Button(footer_row, text="›", width=2, style="Compact.TButton")
    page_next.pack(side="right")
    page_label = ttk.Label(footer_row, style="Muted.TLabel")
    page_label.pack(side="right", padx=6)
    page_prev = ttk.Button(footer_row, text="‹", width=2, style="Compact.TButton")
    page_prev.pack(side="right")
    paging = {"page": 0, "size": 6, "records": []}

    # Selection tools: ordered selection (odd/even, halves, mirror order), cloning and a
    # temporary Highlight override. One compact row with the inventory actions (Figma 85:2069).

    def select_with(tool):
        current = list(app.programmer_targets()) if app.programmer_selected.get() else []
        pool = [record[1] for record in paging["records"]] or list(app.patch.fixtures)
        app.set_selection(selection.apply_tool(tool, current, pool))
        refresh()

    # The five everyday choices are keys; halves and orders are one menu, so the row stays readable.
    everyday = ("All", "None", "Invert", "Odd", "Even")
    for tool in everyday:
        ttk.Button(tools, text=tool, width=0, style="Compact.TButton",
                   command=lambda t=tool: select_with(t)).pack(side="left", padx=(0, 6))
    from workspace_layout import menu_button
    order_button = menu_button(tools, "Halves & order", lambda: [
        (tool, lambda t=tool: select_with(t)) for tool in selection.TOOLS if tool not in everyday],
        style="Compact.TButton")
    order_button.configure(width=0)
    order_button.pack(side="left", padx=(0, 18))

    def clone_selected(copies=1):
        chosen = list(app.programmer_targets()) if app.programmer_selected.get() else []
        if not chosen:
            status_line.configure(text="Select the fixtures to clone.")
            return
        if not app.command_allowed("patch"):
            return
        try:
            added = selection.clone(app.patch, chosen, copies)
        except ValueError as exc:
            messagebox.showerror("Clone fixtures", str(exc), parent=page)
            return
        for source, name in added:          # stage position next to the source, same mounting
            for store in ("mounts", "movement_limits"):
                values = getattr(app, store, None)
                if isinstance(values, dict) and source in values:
                    values[name] = values[source]
        app.refresh_table()
        app.set_selection([name for _source, name in added])
        status_line.configure(text=f"Cloned {len(added)} fixture{'s' if len(added) != 1 else ''}: "
                                   + ", ".join(name for _s, name in added[:4]) + ("…" if len(added) > 4 else ""))
        refresh()

    def ask_copies():
        chosen = len(app.programmer_targets()) if app.programmer_selected.get() else 0
        copies = simpledialog.askinteger("Clone fixtures", f"How many copies of {'this light' if chosen == 1 else f'these {chosen} lights'}? Each goes to "
                                         "the next free address, dark until you use it.", initialvalue=1, minvalue=1, parent=page) if chosen else 1
        if copies:
            clone_selected(copies)

    def copy_from_first():
        chosen = list(app.programmer_targets()) if app.programmer_selected.get() else []
        if len(chosen) < 2 or not app.command_allowed("play"):
            status_line.configure(text="Select the source fixture first, then the fixtures to copy to.")
            return
        before = app.programmer_state()
        import cue_playback
        cue_playback.edit_begins(app)
        selection.copy_values(app.patch, chosen[0], chosen[1:])
        cue_playback.mark_overrides(app, chosen[1:], app.patch.levels[chosen[0]])
        app.history.record(before, app.programmer_state())
        app.refresh_table()
        status_line.configure(text=f"Copied {chosen[0]}'s values to {len(chosen) - 1} fixture(s).")

    highlight_button = ttk.Button(tools, text="Highlight", width=0, style="Compact.TButton")

    def toggle_highlight():
        if getattr(app, "highlight", None):
            app.highlight = ()
        else:
            app.highlight = frozenset(app.programmer_targets()) if app.programmer_selected.get() else ()
        set_options(highlight_button, style="Active.Compact.TButton" if app.highlight else "Compact.TButton")

    highlight_button.configure(command=toggle_highlight)
    export_button = ttk.Button(tools, text="Export", width=0, style="Compact.TButton")
    for button in (ttk.Button(tools, text="Clone", width=0, style="Compact.TButton", command=ask_copies),
                   ttk.Button(tools, text="Copy values", width=0, style="Compact.TButton",
                              command=copy_from_first),
                   highlight_button, export_button):
        button.pack(side="left", padx=(0, 6))
    app.select_with, app.clone_selected, app.copy_from_first = select_with, clone_selected, copy_from_first
    app.toggle_highlight = toggle_highlight

    scrollbar.pack(side="right", fill="y")
    table.pack(fill="both", expand=True)

    # -- Position presets ----------------------------------------------------------------------
    def edit_target():
        """Set or clear a preset's stage target, in metres on the stage plan."""
        if not app.command_allowed("record"):
            return
        choices = ", ".join(position_presets.TARGETS)
        name = simpledialog.askstring("Stage target", f"Target name ({choices}):", parent=page,
                                      initialvalue=next((t for t in position_presets.TARGETS
                                                         if t not in app.stage_targets), "Center"))
        if not name:
            return
        name = name.strip()
        W, D, H = app.stage_dims
        current = app.stage_targets.get(name)
        initial = "" if current is None else f"{current[0] * W:.2f}, {current[1] * D:.2f}, {current[2]:.2f}"
        raw = simpledialog.askstring(
            "Stage target", f"{name}: across (0–{W:g} m from the plan's left edge), depth (0–{D:g} m from "
                            f"its top edge), height (0–{H:g} m above the floor).\nLeave empty to remove it.",
            initialvalue=initial, parent=page)
        if raw is None:
            return
        targets = dict(app.stage_targets)
        if not raw.strip():
            targets.pop(name, None)
        else:
            try:
                x, y, z = (float(part) for part in raw.split(","))
                targets[name] = (x / W, y / D, z)
                targets = position_presets.validate_targets(targets, app.stage_dims)
            except ValueError as exc:
                messagebox.showerror("Stage target", str(exc) or "Enter three numbers.", parent=page)
                return
        app.stage_targets = targets
        refresh()

    add_target = tk.Label(presets.head, text="+ Target", background="#102131", foreground=TEXT,
                          font=str(ds.font("button")), padx=12, pady=5, cursor="hand2")
    add_target.pack(side="right")
    add_target.bind("<Button-1>", lambda _: edit_target())
    stage_caption = ttk.Label(presets.body, style="Muted.TLabel")
    stage_caption.pack(anchor="w", pady=(0, 6))
    tiles_frame = ttk.Frame(presets.body)
    tiles_frame.pack(fill="x")
    preset_status = ttk.Label(presets.body, style="Muted.TLabel", wraplength=270, justify="left")
    on_size(presets.body, lambda event: set_wrap(preset_status, max(120, event.width - 4)))
    preset_status.pack(anchor="w", pady=(6, 0))
    tiles = {}
    last_preset = tk.StringVar(page, value="")

    def recall(name, enabled=True):
        if not enabled:
            preset_status.configure(text=f"{name} is disabled: {tiles[name].state[1]}.")
            return
        if not app.programmer_selected.get():
            preset_status.configure(text="Select moving fixtures in the inventory first.")
            return
        try:
            moved, skipped = position_presets.recall(app, name)
        except position_presets.AimError as exc:
            preset_status.configure(text=f"{name}: {exc}")
            return
        last_preset.set(name)
        note = f"{name}: aimed {len(moved)} fixture{'s' if len(moved) != 1 else ''}."
        if skipped:
            note += " Not moved: " + "; ".join(f"{n} {why}" for n, why in list(skipped.items())[:3])
            note += " …" if len(skipped) > 3 else ""
        preset_status.configure(text=note)
        refresh()

    for index, name in enumerate(position_presets.PRESETS):
        tile = tiles[name] = PresetTile(tiles_frame, name, recall)
        tile.grid(row=index // 3, column=index % 3, sticky="ew", padx=(0, 6), pady=(0, 6))
        tiles_frame.columnconfigure(index % 3, weight=1, uniform="preset")

    laid_out = {}

    def fit_panels(event):
        # Figma proportions; operator-adjusted dividers are kept until the pane's width changes.
        # Only a width change re-lays the dividers: a height change (compact mode, the inventory
        # filling the window) used to re-set every divider and the preview photo, and on macOS
        # each of those repaints the page (measured ~20 % CPU on the Mac Mini).
        width = event.width
        if width < 2 or laid_out.get(event.widget) == width:
            return
        laid_out[event.widget] = width
        if event.widget is aside:
            edges = [0, width // 2, width]
            widths = [width // 2, width - width // 2]
        elif event.widget is upper and panes["narrow"]:
            return
        elif event.widget is upper:
            # Figma 85:1957: library 258, controls 674, inspector 332.
            image = artwork.images[width < 1150 or page.master.winfo_height() < 760 * ds.SYSTEM.scale]
            if str(artwork.cget("image")) != str(image):
                artwork.configure(image=image)
            edges = [0, round(width * .215), round(width * .737), width]
            scale = max(1.0, ds.SYSTEM.scale)
            widths = keep_inside([right - left for left, right in zip(edges, edges[1:])], width,
                                 [(2, properties.winfo_reqwidth()), (0, round(204 * scale))],
                                 minimum=round(120 * scale))
        else:
            edges = [0, round(width * .71), width]
            widths = keep_inside([right - left for left, right in zip(edges, edges[1:])], width,
                                 (1, presets.winfo_reqwidth()))
        position = 0
        for index, size in enumerate(widths[:-1]):
            position += size
            if abs(event.widget.sashpos(index) - position) > 1:
                event.widget.sashpos(index, position)

    upper.bind("<Configure>", fit_panels)
    lower.bind("<Configure>", fit_panels)
    aside.bind("<Configure>", fit_panels)

    def clear_selection():
        app.group_selection = set()
        app.programmer_selected.set(False)
        refresh()

    flashing = {"job": None, "restore": {}}

    def finish_flash():
        """Restore what Test/Identify changed, unless the operator has changed it since."""
        for (name, attribute), (before, written) in flashing["restore"].items():
            levels = app.patch.levels.get(name)
            if levels is not None and levels.get(attribute) == written:
                levels[attribute] = before
        flashing["restore"], flashing["job"] = {}, None
        app.refresh_table()

    def flash(steps, interval):
        """Briefly drive the selection's intensity and colour (never movement) through the shared
        patch; output follows only where the operator armed it. Levels are restored afterwards."""
        if flashing["job"] is not None or not app.programmer_selected.get() or not app.command_allowed("play"):
            return
        names = [name for name in app.programmer_targets() if name in app.patch.fixtures]

        def step(index):
            if index == len(steps):
                finish_flash()
                return
            for name in names:
                levels = app.patch.levels[name]
                for attribute, value in steps[index].items():
                    if attribute in levels:
                        key = (name, attribute)
                        before = flashing["restore"].get(key, (levels[attribute], None))[0]
                        levels[attribute] = value
                        flashing["restore"][key] = (before, value)
            app.refresh_table()
            flashing["job"] = page.after(interval, step, index + 1)

        step(0)

    white = {"Red": 255, "Green": 255, "Blue": 255, "White": 255}
    test_steps = [{"Dimmer": 255, "Red": 255, "Green": 0, "Blue": 0, "White": 0},
                  {"Dimmer": 255, "Red": 0, "Green": 255, "Blue": 0, "White": 0},
                  {"Dimmer": 255, "Red": 0, "Green": 0, "Blue": 255, "White": 0},
                  {"Dimmer": 255, **white}]
    identify_steps = [{"Dimmer": 255, **white}, {"Dimmer": 0}] * 3

    def reset_selection():
        """Programmer defaults for the selection: levels 0, pan/tilt centred (undoable)."""
        names = app.programmer_targets() if app.programmer_selected.get() else []
        supported = set().union(*(app.patch.fixtures[n].channels for n in names)) if names else set()
        values = {attribute: 0 for attribute in supported if attribute not in ("Pan", "Tilt", "PanFine", "TiltFine")}
        values.update({axis: 32768 for axis in ("Pan", "Tilt") if axis in supported})
        if values:
            controls.program(values)

    for index, (text, command) in enumerate((
            ("Test", lambda: flash(test_steps, 700)), ("Identify", lambda: flash(identify_steps, 300)),
            ("Home", lambda: controls.program({"Pan": 32768, "Tilt": 32768})), ("Default", reset_selection))):
        # Figma 85:1970: three actions, and Default across the card below them
        button = ttk.Button(preview_actions, text=text, width=0, style="Compact.TButton", command=command)
        button.grid(row=index // 3, column=index % 3, columnspan=3 if index == 3 else 1, sticky="ew",
                    padx=(0, 4 if index < 2 else 0), pady=(4 if index == 3 else 0, 0))
        preview_actions.columnconfigure(index % 3, weight=1)

    signature = None
    names = []
    types = {}

    def model_of(name):
        record = getattr(app.patch, "rdm_fixtures", {}).get(name) or {}
        model = (record.get("profile") or {}).get("model")
        return f"{types[name]} – {model}" if model else types[name]

    known = {}

    def found(needles, name, f, layer):
        """Every word must be somewhere: ID, name, group, layer, kind, maker's model, "u3", "3.101", or "ch24" for lights of 24 channels."""
        words = known["words"].get(name)
        if words is None:
            words = known["words"][name] = (f"{known['ids'][name]} {name} {f.group} {model_of(name)} u{f.universe} {f.universe}.{f.address} "
                                             f"{f.universe:03}.{f.address:03} ch{f.footprint} ").casefold()
        layer = layer.casefold()
        return all(n in words or n in layer for n in needles)

    def refresh():
        nonlocal signature, inspected
        all_fixtures = app.patch.fixtures
        available_groups = ("All", *(g for g in all_groups(all_fixtures.values()) if g != "All"))
        if tuple(entries["Group"].cget("values")) != available_groups[1:]:
            set_options(entries["Group"], values=available_groups[1:])
            set_options(group_picker, values=available_groups)
            if groups.get() not in available_groups:
                groups.set("All")
        layer_names = tuple(sorted({MAIN_STAGE, *getattr(app, "stage_layers", {}).values()}))
        if tuple(entries["Layer"].cget("values")) != layer_names:
            set_options(entries["Layer"], values=layer_names)
        held = list(all_fixtures.values())
        if known.get("fixtures") != held:                 # the same objects compare at once: worked out only after a change
            types.clear()
            types.update({name: fixture_type(f.channels) for name, f in all_fixtures.items()})
            known.update(fixtures=held, ids=fixture_ids(all_fixtures, types), words={})
        session = getattr(app, "installation_session", None)
        live = set(getattr(session, "last_written_frames", {})) if session else set()
        if known.get("live") != (held, live):
            known.update(live=(held, live), statuses=fixture_statuses(held, live))
        statuses = known["statuses"]
        counts = {name: 0 for name in chip_buttons}
        for value in types.values():
            counts[value] += 1
        counts["All"] = len(types)
        shown = [name for name in chip_buttons if name == "All" or counts[name] or kind.get() == name]
        if shown != [name for name, button in chip_buttons.items() if button.winfo_manager()]:
            for button in chip_buttons.values():
                button.pack_forget()
            for name in shown:                            # keep the library order
                chip_buttons[name].pack(side="left", padx=(0, 6))
        for name, button in chip_buttons.items():
            set_options(button, text=f"{chip_names.get(name, name)} ({counts[name]})",
                             width=len(chip_names.get(name, name)) + 4,
                             style="Active.Compact.TButton" if kind.get() == name else "Compact.TButton")
        needles = query.get().casefold().split()
        ids = known["ids"]
        layers = getattr(app, "stage_layers", {})
        # This runs four times a second. With thousands of lights the list is only made again when something in it can be different.
        group, wanted = groups.get(), kind.get()
        rdm = getattr(app.patch, "rdm_fixtures", {})
        same = known.get("records")
        if same is None or same[0] is not statuses or same[1] is not ids or same[2:] != (group, wanted, needles, layers, rdm, list(all_fixtures), known["rows"]):
            known["rows"] = [
                (ids[name], name, model_of(name), f.universe, f"{f.address:03}", f.footprint, f.group, statuses.get(name, "Patched"))
                for name, f in all_fixtures.items()
                if (group == "All" or inside(f.group, group)) and wanted in ("All", types[name])
                and (not needles or found(needles, name, f, layers.get(name, MAIN_STAGE)))]
            known["records"] = statuses, ids, group, wanted, needles, dict(layers), dict(rdm), list(all_fixtures), known["rows"]
        records = known["rows"]
        paging["records"] = records
        size = max(1, paging["size"])
        pages = max(1, -(-len(records) // size))
        paging["page"] = min(paging["page"], pages - 1)
        first = paging["page"] * size
        shown = records[first:first + size]
        selected = set(app.programmer_targets()) if app.programmer_selected.get() else set()
        if shown != signature:
            signature = shown
            names[:] = [record[1] for record in shown]
            table.delete(*table.get_children())
            for fixture_id, name, *data in shown:
                tag = ("conflict",) if data[-1] == "Address conflict" else ("live",) if data[-1] == "Output live" else ()
                table.insert("", "end", iid=name, text=fixture_id, values=(name, *data), tags=tag)
        set_options(inventory_count, text=str(len(all_fixtures)))
        visible = selected.intersection(names)
        if visible != set(table.selection()):
            table.selection_set(sorted(visible))
        set_options(footer, text=(f"Showing {first + 1}–{first + len(shown)} of {len(records)} fixtures"
                               if shown else f"Showing 0 of {len(records)} fixtures") + f" · {len(selected)} selected")
        set_options(page_label, text=f"{paging['page'] + 1} / {pages}" if panes["narrow"] else f"Page {paging['page'] + 1} of {pages}")
        set_options(page_prev, state="normal" if paging["page"] > 0 else "disabled")
        set_options(page_next, state="normal" if paging["page"] < pages - 1 else "disabled")
        chosen = [name for name in app.programmer_targets() if name in selected and name in all_fixtures] \
            if selected else []
        primary = all_fixtures[chosen[0]] if len(chosen) == 1 else None
        footprints = sorted({all_fixtures[name].footprint for name in chosen})
        set_options(page_subtitle, text=" · ".join(
            [f"{len(all_fixtures)} patched", f"{len(chosen)} selected"]
            + ([f"{footprints[0]}-channel mode"] if len(footprints) == 1 else ["mixed modes"] if footprints else [])))
        differs = len(chosen) > 1 and any(
            _value_of(app, chosen, attribute)[1]
            for attribute in set().union(*(all_fixtures[name].channels for name in chosen)))
        set_options(controls_title, text="Fixture controls · mixed values" if differs else "Fixture controls")
        if primary is None:
            # Several fixtures: what they share, "Mixed" where they differ. Only one can be edited.
            several = [all_fixtures[name] for name in chosen]
            shared = {key: {str(getattr(f, key.lower())) for f in several} for key in ("Universe", "Address", "Group")}
            shared["Layer"] = {getattr(app, "stage_layers", {}).get(f.name, MAIN_STAGE) for f in several}
            summary_of = {key: next(iter(found)) if len(found) == 1 else "Mixed" if found else ""
                          for key, found in shared.items()}
            summary_of["Name"] = " / ".join(chosen[:2]) + (f" +{len(chosen) - 2}" if len(chosen) > 2 else "")
            for key, value in fields.items():
                if value.get() != summary_of[key] and (inspected is not None or several or value.get()):
                    value.set(summary_of[key])
        if primary is not inspected:
            inspected = primary
            state = "normal" if primary is not None else "disabled"
            set_options(apply, state=state)
            for key, value in fields.items():
                if primary is not None:
                    value.set(getattr(app, "stage_layers", {}).get(primary.name, MAIN_STAGE) if key == "Layer"
                              else str(getattr(primary, key.lower())))
                set_options(entries[key], state=state)
            say("" if primary is None or density["compact"] else
                                  "Edits need the patch permission, BLACKOUT and disarmed output.")
        set_options(properties.tag, text=(ids.get(primary.name, "") if primary else ""))
        moving_head = bool(chosen) and all({"Pan", "Tilt"} <= all_fixtures[name].channels.keys() for name in chosen)
        if moving_head and not artwork.winfo_manager():
            artwork.pack(fill="x", pady=(0, 6), after=chips)
        elif not moving_head and artwork.winfo_manager():
            artwork.pack_forget()
        if primary:
            set_options(summary, text=primary.name if len(primary.name) <= 40 else primary.name[:39] + "…")
            set_options(subtitle, text=f"{model_of(primary.name)} · {primary.footprint}CH")
            set_options(kind_label, text=model_of(primary.name))
            record = getattr(app.patch, "rdm_fixtures", {}).get(primary.name)
            personality = f" · RDM personality {record['personality']}" if record else ""
            set_options(mode, text=f"{primary.footprint} ch{personality}")
            end = primary.address + primary.footprint - 1
            set_options(footprint, text=f"DMX FOOTPRINT     {primary.address:03}–{end:03} · {primary.footprint} ch")
            if not footprint.winfo_manager():
                footprint.grid()
        else:
            if selected:
                set_options(summary, text=f"{len(selected)} fixtures selected")
                set_options(subtitle, text=", ".join(sorted({types[n] for n in selected if n in types})))
            else:
                # Figma 88:1547 and 88:1551
                set_options(summary, text="No fixture selected" if all_fixtures else "No fixtures patched")
                set_options(subtitle, text="Select a fixture to edit attributes" if all_fixtures
                            else "Open Setup → Fixture patch")
            set_options(kind_label, text="Select one fixture to edit its patch." if not selected
                                 else f"{len(selected)} fixtures selected · select one to edit")
            set_options(mode, text=f"{footprints[0]} ch" if len(footprints) == 1 else "Mixed" if footprints else "—")
            footprint.grid_remove()
        if selected and not preview_actions.winfo_manager():
            preview_actions.pack(fill="x", before=summary)
        elif not selected and preview_actions.winfo_manager():
            preview_actions.pack_forget()
        if selected:
            if controls_hint.winfo_manager():
                controls_hint.pack_forget()
            if not controls.winfo_manager():
                controls.pack(fill="both", expand=True)
            controls.refresh()
        else:
            if controls.winfo_manager():
                controls.pack_forget()
            if not controls_hint.winfo_manager():
                controls_hint.pack(anchor="w")
        targets = getattr(app, "stage_targets", {})
        set_up = sum(1 for target in position_presets.TARGETS if target in targets)
        set_options(stage_caption, text=f"STAGE TARGETS · {set_up} of {len(position_presets.TARGETS)} set")
        chosen = sorted(selected)
        for name, tile in tiles.items():
            tile.set_state(position_presets.preset_state(app, name, chosen), last_preset.get() == name)
        if not preset_status.cget("text") or preset_status.cget("text").startswith("Hover"):
            set_options(preset_status, text=PRESET_HINT[density["compact"]])

    def describe_tile(name):
        state, note = tiles[name].state
        preset_status.configure(text=f"{name}: {note}.")

    for name, tile in tiles.items():
        tile.bind("<Enter>", lambda _, n=name: describe_tile(n))

    modifier = {"held": False}

    def press(event):
        modifier["held"] = bool(event.state & 0x0005)          # Shift or Control extends the selection

    def select_table(_event):
        visible = set(table.selection())
        actual = set(app.programmer_targets()) if app.programmer_selected.get() else set()
        if visible == actual.intersection(names):
            return
        chosen = (actual - set(names)) | visible if modifier["held"] else visible
        kept = [name for name in app.programmer_targets() if name in chosen] if app.programmer_selected.get() else []
        added = [name for name in names if name in chosen and name not in kept]    # rows in view order
        app.set_selection(kept + added)
        refresh()

    def turn(delta):
        paging["page"] = max(0, paging["page"] + delta)
        refresh()

    recent_sizes = []

    def fit_rows(event):
        row = int(ttk.Style().lookup("Treeview", "rowheight") or 24)
        size = max(3, (event.height - 28) // row)
        if size != paging["size"]:
            # A row count that changes the table's height can feed back through the page height
            # (fit_height) into another row count: after a resize to 800x600 this flipped between two
            # sizes for ever and froze the window. When a size comes back within a second, keep the
            # smaller one and stop.
            now = time.monotonic()
            recent_sizes[:] = [(t, n) for t, n in recent_sizes if now - t < 1.0]
            if any(n == size for _t, n in recent_sizes[:-1]):
                size = min(size, paging["size"])
                if size == paging["size"]:
                    return
            recent_sizes.append((now, size))
            first = paging["page"] * paging["size"]
            paging["size"] = size
            paging["page"] = first // size
            refresh()

    def export(path=None):
        """CSV of the filtered inventory (every page)."""
        path = path or filedialog.asksaveasfilename(parent=page, title="Export fixture inventory",
                                                    defaultextension=".csv", initialfile="fixture-inventory.csv",
                                                    filetypes=(("CSV", "*.csv"),))
        if not path:
            return None
        layers = getattr(app, "stage_layers", {})
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(("Fixture ID", "Name", "Type / model", "Universe", "Address", "Channels", "Group",
                             "Stage layer", "Status"))
            for fixture_id, name, model, universe, address, channels, group, status in paging["records"]:
                writer.writerow((fixture_id, name, model, universe, address, channels, group,
                                 layers.get(name, MAIN_STAGE), status))
        preset_status.configure(text=f"Exported {len(paging['records'])} fixtures to {Path(path).name}.")
        return path

    table.bind("<ButtonPress-1>", press, add="+")
    table.bind("<<TreeviewSelect>>", select_table)
    table.bind("<Configure>", fit_rows, add="+")
    table.bind("<Escape>", lambda _: clear_selection())
    page_prev.configure(command=lambda: turn(-1))
    page_next.configure(command=lambda: turn(1))
    export_button.configure(command=lambda: export())
    query.trace_add("write", lambda *_: refresh())
    page.bind("<Map>", lambda _: refresh())
    # -- Height fitting --------------------------------------------------------------------
    # The frame is 1536 × 1024. A 1080p display at 125% scaling leaves about 20% less height, which
    # pushed the inventory below the fold. Below the frame's natural height the page tightens its
    # spacing instead (same content, same controls); it scrolls only when even that does not fit.
    inspector_spacing = {}
    for widget in inspector.grid_slaves():
        if widget in (apply, open_patch_button):
            continue
        pady = widget.grid_info().get("pady", 0)
        pady = [int(float(value)) for value in (pady if isinstance(pady, (tuple, list)) else str(pady).split())]
        inspector_spacing[widget] = (pady[0], pady[-1]) if pady else (0, 0)

    def show_status_line(*_):
        # An empty status line still takes a text line; on short windows it only appears with a message.
        if density["compact"] and not status_line.cget("text"):
            status_line.grid_remove()
        else:
            status_line.grid()

    def set_compact(compact):
        if density["compact"] == compact:
            return
        density["compact"] = compact
        for panel in (library, details, properties, fixtures, presets):
            if panel is not presets:
                panel.configure(pady=6 if compact else 10)
            panel.head.pack_configure(pady=(0, 4 if compact else 8))
        upper.grid_configure(pady=(0, 6 if compact else 10))
        for widget, (top, bottom) in inspector_spacing.items():
            if compact and bottom:
                widget.grid_configure(pady=(min(top, 1), 3))
            else:
                widget.grid_configure(pady=(top, bottom))
        if compact:
            apply.configure(text="Apply", style="Compact.TButton")          # Figma 85:2149
            open_patch_button.configure(text="Patch Manager", style="Compact.TButton")
            apply.grid_configure(row=12, column=0, columnspan=1, padx=(0, 4))
            open_patch_button.grid_configure(row=12, column=1, columnspan=1, padx=0)
        else:
            apply.configure(text="Apply patch changes", style="TButton")
            open_patch_button.configure(text="Open Patch Manager", style="TButton")
            apply.grid_configure(row=12, column=0, columnspan=2, padx=0)
            open_patch_button.grid_configure(row=13, column=0, columnspan=2, padx=0)
        table.configure(height=4 if compact else 6)
        stage_caption.pack_configure(pady=(0, 3 if compact else 6))
        heading.winfo_children()[0].configure(padding=(8, 0, 8, 2) if compact else (8, 4, 8, 8))
        if compact:
            kind_label.grid_remove()
        else:
            kind_label.grid()
        for tile in tiles.values():
            tile.grid_configure(pady=(0, 3 if compact else 6))
            tile.configure(height=44 if compact else 56)
        preset_status.pack_configure(pady=(3 if compact else 6, 0))
        if not preset_status.cget("text") or preset_status.cget("text").startswith("Hover"):
            preset_status.configure(text=PRESET_HINT[compact])
        controls.set_compact(compact)
        if compact and status_line.cget("text") == "Edits need the patch permission, BLACKOUT and disarmed output.":
            status_line.configure(text="")
        show_status_line()

    viewport = page.master
    natural = {"height": 0}

    def fit_height(_event=None):
        if not density["compact"]:
            natural["height"] = max(natural["height"], page.winfo_reqheight())
        height = viewport.winfo_height()
        low = 1 < height < 700 * ds.SYSTEM.scale       # a short window: the page needs that line
        if low and page_crumb.winfo_manager():
            page_crumb.pack_forget()
        elif not low and not page_crumb.winfo_manager():
            page_crumb.pack(anchor="w", before=page_title)
        if height > 1 and natural["height"] > 1:
            if density["compact"] != (height < natural["height"]):
                set_compact(height < natural["height"])
                page.after(30, fit_height)            # re-measure once the new spacing is laid out
                return
            # Fill the visible height: the inventory takes what is left instead of a blank band.
            items = viewport.find_withtag("all")
            if items:
                target = max(height, page.winfo_reqheight())
                if int(float(viewport.itemcget(items[0], "height") or 0)) != target:
                    viewport.itemconfigure(items[0], height=target)
                    viewport.configure(scrollregion=viewport.bbox(items[0]))

    viewport.bind("<Configure>", fit_height, add="+")
    for widget in (page, upper, lower):
        widget.bind("<Configure>", fit_height, add="+")
    page.after_idle(fit_height)

    page.fixture_console = {"controls": controls, "refresh": refresh, "tiles": tiles, "recall": recall, "apply": apply,
                            "fields": fields, "table": table, "status": status_line,
                            "preset_status": preset_status, "edit_target": edit_target, "export": export,
                            "paging": paging, "turn": turn, "flash": flash, "flashing": flashing,
                            "reset": reset_selection, "entries": entries, "header_actions": actions,
                            "add_button": add_button, "set_compact": set_compact, "density": density,
                            "inspector_tag": properties.tag,
                            "identify": lambda: flash(identify_steps, 300)}
    return refresh
