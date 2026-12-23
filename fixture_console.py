"""Fixture console (Figma frame 48:906) backed by the shared patch and programmer.

Everything shown comes from the patch: fixture types are worked out from patched
attributes, statuses from address overlaps and the output session. Viewing the page
never changes the programmer selection; only operator clicks do.

Layout follows the frame: Fixture library · Fixture preview · Fixture controls · Patch
inspector on top, Fixture inventory · Position presets below. Patch edits (name, universe,
address, group) need the patch permission, blackout and disarmed output; a rename updates
every show reference to the fixture in one step (fixture_rename.py).
"""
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
from fixture_controls import FixtureControls
from patch_engine import Patch
from patch_math import FIXTURE_TYPES, fixture_statuses, fixture_type
import position_presets
import selection

BORDER = "#1d3042"
MUTED = "#6f8397"
TILE = "#0f2130"
TILE_ACTIVE = "#163a44"


ID_PREFIX = {"Moving head": "MH", "Colour wash": "WASH", "Dimmer": "DIM", "Other": "FX"}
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
    frame = tk.Frame(parent, background=PANEL, highlightthickness=1, highlightbackground=BORDER,
                     padx=12, pady=10)
    head = tk.Frame(frame, background=PANEL)
    head.pack(fill="x", pady=(0, 8))
    tk.Label(head, text=title, background=PANEL, foreground=TEXT, font=("Segoe UI", 11, "bold")).pack(side="left")
    frame.tag = tk.Label(head, text=tag, background=PANEL, foreground=ACCENT, font=("Segoe UI", 8, "bold"))
    frame.tag.pack(side="right")
    frame.head = head
    title_label = head.winfo_children()[0]

    def fit_tag(event):
        # A narrow pane keeps its title; the accent tag steps aside instead of overlapping it.
        fits = title_label.winfo_reqwidth() + frame.tag.winfo_reqwidth() + 8 <= event.width
        if fits and not frame.tag.winfo_manager():
            frame.tag.pack(side="right")
        elif not fits and frame.tag.winfo_manager():
            frame.tag.pack_forget()
    head.bind("<Configure>", fit_tag, add="+")
    body = ttk.Frame(frame)
    body.pack(fill="both", expand=True)
    frame.body = body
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


TYPE_BADGE_PAD = 6           # the count's side padding while the library shows its type icons


def type_rows_need(rows):
    """Library width needed for icon, name and count. ``rows`` holds (name width, count width, the
    count's current side padding); the answer is the same whichever layout the rows are in now."""
    return max(name + badge + 2 * (TYPE_BADGE_PAD - pad) for name, badge, pad in rows) + 64


def keep_inside(widths, total, keep, minimum=120):
    """Pane widths from the Figma proportions, adjusted so the kept panes (the inspector, and the
    library on small windows) get their full requested width; the other panes give way, widest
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


def build_fixture_console(page, app, open_patch):
    density = {"compact": False}
    page.columnconfigure(0, weight=1)
    page.rowconfigure(2, weight=1)
    heading = ttk.Frame(page)
    heading.grid(row=0, column=0, sticky="ew")
    actions = workspace_header(heading, "Control / Fixture management", "Fixtures",
                               "Configure, aim and monitor the fixtures in your show.")
    add_button = ttk.Button(actions, text="+ Add fixture", style="Active.TButton", command=open_patch)
    add_button.pack(side="right")
    cue_label = ttk.Label(actions, style="Accent.TLabel", padding=(12, 6))
    cue_label.pack(side="right", padx=(0, 10))
    show_label = ttk.Label(actions, textvariable=app.show_name, padding=(12, 6)) if hasattr(app, "show_name") \
        else ttk.Label(actions)
    show_label.pack(side="right", padx=(0, 10))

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

    upper = ttk.Panedwindow(page, orient="horizontal")
    upper.grid(row=1, column=0, sticky="nsew", pady=(0, 10))
    library = card(upper, "Fixture library")
    preview = card(upper, "Fixture preview")
    details = card(upper, "Fixture controls", "CONTROL MODE")
    properties = card(upper, "Patch inspector")
    for panel, weight in ((library, 2), (preview, 3), (details, 5), (properties, 2)):
        upper.add(panel, weight=weight)

    # -- Fixture library -----------------------------------------------------------------------
    query = tk.StringVar(page)
    search = ttk.Entry(library.body, textvariable=query)
    search.pack(fill="x")
    search_hint = ttk.Label(library.body, text="Search fixtures by name or group", style="Muted.TLabel",
                            justify="left")
    search_hint.pack(anchor="w", pady=(2, 8))
    on_size(library.body, lambda event: set_wrap(search_hint, max(80, event.width - 4)))
    kind = tk.StringVar(page, value="All")
    type_buttons = {}
    icons = {"All": "▦", "Moving head": "◭", "Colour wash": "▭", "Dimmer": "◌", "Other": "▤"}
    for name in ("All", *FIXTURE_TYPES):
        row = tk.Frame(library.body, background=PANEL, highlightthickness=1, highlightbackground=PANEL,
                       padx=8, pady=6, cursor="hand2")
        row.pack(fill="x", pady=2)
        icon = tk.Label(row, text=icons[name], background=PANEL, foreground=SUBTLE, width=2)
        icon.pack(side="left")
        badge = tk.Label(row, background="#16263a", foreground=SUBTLE, font=("Segoe UI", 8), padx=6)
        badge.pack(side="right")                 # packed first: a narrow row shortens the name, not the count
        label = tk.Label(row, text=name, background=PANEL, foreground=TEXT, font=("Segoe UI", 9))
        label.pack(side="left", padx=(4, 0))
        row.parts = (row, icon, label, badge)
        for part in row.parts:
            part.bind("<Button-1>", lambda _, n=name: (kind.set(n), refresh()))
        type_buttons[name] = row
    def fit_type_rows(event):
        # A narrow library (1280 px windows) drops the type icons so the names and counts stay whole;
        # the controls pane keeps its width (its pads and dials need it).
        # The need is measured as if the icons were shown: the narrow layout also takes padding off the
        # counts, so the measured rows were 6 px smaller once narrow. In that 6 px band the rows flipped
        # between the two layouts for ever, and on macOS Tk never came back (then crashed).
        narrow = event.width < type_rows_need(
            (row.parts[2].winfo_reqwidth(), row.parts[3].winfo_reqwidth(), int(str(row.parts[3].cget("padx"))))
            for row in type_buttons.values())
        for row in type_buttons.values():
            icon, name_label, badge = row.parts[1:]
            if narrow and icon.winfo_manager():
                icon.pack_forget()
                row.configure(padx=3)
                badge.configure(padx=3)
                name_label.pack_configure(padx=(2, 0))
            elif not narrow and not icon.winfo_manager():
                icon.pack(side="left", before=name_label)
                row.configure(padx=8)
                badge.configure(padx=TYPE_BADGE_PAD)
                name_label.pack_configure(padx=(4, 0))
    on_size(library.body, fit_type_rows)
    library_total = ttk.Label(library.body, style="Muted.TLabel", justify="left")
    on_size(library.body, lambda event: set_wrap(library_total, max(80, event.width - 4)))
    library_total.pack(side="bottom", anchor="w", pady=(8, 0))
    groups = tk.StringVar(page, value="All")

    # -- Fixture preview -----------------------------------------------------------------------
    artwork_path = Path(__file__).parent / "reference_artwork" / "enterprise-moving-head.png"
    source = tk.PhotoImage(master=preview, file=artwork_path)
    if source.width() > 320:
        source = source.subsample((source.width() + 319) // 320)
    # Keep the head and lens; the frame's preview is slightly wider than tall.
    art = tk.PhotoImage(master=preview, width=source.width(), height=min(source.height(), 224))
    top = max(0, (source.height() - 224) // 2)
    art.tk.call(art, "copy", source, "-from", 0, top, source.width(), top + min(source.height(), 224))
    small = art.subsample(2)                               # compact windows
    artwork = ttk.Label(preview.body, image=art, anchor="center")
    artwork.images = {False: art, True: small}
    chip = tk.Label(preview.body, background="#0b141e", foreground=TEXT, font=("Segoe UI", 8, "bold"),
                    padx=8, pady=3)
    summary = ttk.Label(preview.body, style="Header.TLabel", wraplength=290)
    summary.pack(anchor="w", pady=(0, 2))
    subtitle = ttk.Label(preview.body, style="Muted.TLabel", wraplength=290, justify="left")
    subtitle.pack(anchor="w", pady=(0, 6))

    def wrap_preview(event):
        set_wrap(summary, max(120, min(290, event.width - 4)))
        set_wrap(subtitle, max(120, min(290, event.width - 4)))
    on_size(preview.body, wrap_preview)
    preview_actions = ttk.Frame(preview.body)

    # -- Fixture controls ----------------------------------------------------------------------
    controls = FixtureControls(details.body, app)
    controls_hint = ttk.Label(details.body, style="Muted.TLabel", justify="left", wraplength=360,
                              text="Select fixtures in the inventory to control them here.\n"
                                   "Changes go through the programmer and its permissions.")
    on_size(details.body, lambda event: set_wrap(controls_hint, max(160, event.width - 4)))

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
    entries["Universe"] = ttk.Spinbox(inspector, from_=1, to=256, textvariable=fields["Universe"], width=6)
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
            if not 1 <= candidate.universe <= 256 or not candidate.group:
                raise ValueError("Enter a universe from 1 to 256 and a fixture group.")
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
    lower = ttk.Panedwindow(page, orient="horizontal")
    lower.grid(row=2, column=0, sticky="nsew")
    fixtures = card(lower, "Fixture inventory")
    presets = card(lower, "Position presets")
    lower.add(fixtures, weight=5)
    lower.add(presets, weight=1)
    # The rows never ask for more width than a narrow window has: on the Mac Mini at 1120 px the
    # page scrolled sideways and the inspector sat off-screen.
    upper.configure(width=640)
    lower.configure(width=640)
    inventory_count = tk.Label(fixtures.head, background=PANEL, foreground=ACCENT, font=("Segoe UI", 10, "bold"))
    inventory_count.pack(side="left", padx=(6, 18))
    chips = tk.Frame(fixtures.head, background=PANEL)
    chips.pack(side="left")
    chip_buttons = {}
    for name in ("All", *FIXTURE_TYPES):
        button = ttk.Button(chips, style="Compact.TButton", command=lambda n=name: (kind.set(n), refresh()))
        button.pack(side="left", padx=(0, 6))
        chip_buttons[name] = button
    export_button = tk.Label(fixtures.head, text="↓ Export", background="#102131", foreground=TEXT,
                             font=("Segoe UI", 8), padx=8, pady=2, cursor="hand2")
    export_button.pack(side="right")
    columns = ("Name", "Type", "Universe", "Address", "Channels", "Group", "Status")
    table = ttk.Treeview(fixtures.body, columns=columns, height=6, selectmode="extended")
    table.heading("#0", text="Fixture ID")
    table.column("#0", width=86, minwidth=70)
    for column in columns:
        table.heading(column, text="Type / model" if column == "Type" else column)
        table.column(column, width={"Type": 170, "Name": 140}.get(column, 70), minwidth=48,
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
    scrollbar = ttk.Scrollbar(fixtures.body, orient="vertical", command=table.yview)
    sideways = ttk.Scrollbar(fixtures.body, orient="horizontal", command=table.xview)
    table.configure(yscrollcommand=scrollbar.set, xscrollcommand=sideways.set)
    footer_row = ttk.Frame(fixtures.body)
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
    # temporary Highlight override. One compact row, so the inventory keeps its height.
    tools = fluid_text.flow(ttk.Frame(fixtures.body))
    tools.pack(side="top", fill="x", pady=(0, 6))
    ttk.Label(tools, text="Select", style="Muted.TLabel").pack(side="left", padx=(0, 6))
    tool_labels = {"First half": "1st ½", "Second half": "2nd ½", "Outside in": "Out→In",
                   "Centre out": "In→Out"}

    def select_with(tool):
        current = list(app.programmer_targets()) if app.programmer_selected.get() else []
        pool = [record[1] for record in paging["records"]] or list(app.patch.fixtures)
        app.set_selection(selection.apply_tool(tool, current, pool))
        refresh()

    for tool in selection.TOOLS:
        label = tool_labels.get(tool, tool)
        ttk.Button(tools, text=label, width=len(label) + 1, style="Compact.TButton",
                   command=lambda t=tool: select_with(t)).pack(side="left", padx=(0, 3))

    def clone_selected():
        chosen = list(app.programmer_targets()) if app.programmer_selected.get() else []
        if not chosen:
            status_line.configure(text="Select the fixtures to clone.")
            return
        if not app.command_allowed("patch"):
            return
        try:
            added = selection.clone(app.patch, chosen)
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

    def copy_from_first():
        chosen = list(app.programmer_targets()) if app.programmer_selected.get() else []
        if len(chosen) < 2 or not app.command_allowed("play"):
            status_line.configure(text="Select the source fixture first, then the fixtures to copy to.")
            return
        before = app.programmer_state()
        app.transition = app.hold_started = None
        selection.copy_values(app.patch, chosen[0], chosen[1:])
        import cue_playback
        cue_playback.mark_overrides(app, chosen[1:], app.patch.levels[chosen[0]])
        app.history.record(before, app.programmer_state())
        app.refresh_table()
        status_line.configure(text=f"Copied {chosen[0]}'s values to {len(chosen) - 1} fixture(s).")

    # Actions sit in the card header beside Export, so the tool row fits a 1280 px window.
    highlight_button = ttk.Button(fixtures.head, text="Highlight", width=10, style="Compact.TButton")

    def toggle_highlight():
        if getattr(app, "highlight", None):
            app.highlight = ()
        else:
            app.highlight = frozenset(app.programmer_targets()) if app.programmer_selected.get() else ()
        set_options(highlight_button, style="Active.Compact.TButton" if app.highlight else "Compact.TButton")

    highlight_button.configure(command=toggle_highlight)
    highlight_button.pack(side="right", padx=(0, 8))
    copy_button = ttk.Button(fixtures.head, text="Copy values", width=12, style="Compact.TButton",
                             command=copy_from_first)
    copy_button.pack(side="right", padx=(0, 4))
    clone_button = ttk.Button(fixtures.head, text="Clone", width=6, style="Compact.TButton",
                              command=clone_selected)
    clone_button.pack(side="right", padx=(0, 4))
    # a 1280 px window keeps every inventory action, with shorter captions
    fluid_text.short_texts(fixtures.head, {copy_button: "Copy", clone_button: "Clone",
                                           highlight_button: "Highlight"})
    fluid_text.flow(fixtures.head)          # and a second line when even those do not fit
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
                          font=("Segoe UI", 8), padx=8, pady=2, cursor="hand2")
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
        if event.widget is upper:
            # Below ~1350 px the preview gives way so the controls keep their Figma width.
            compact = width < 1350
            image = artwork.images[compact]
            if str(artwork.cget("image")) != str(image):
                artwork.configure(image=image)
            cuts = (.15, .31, .79) if compact else (.158, .395, .805)
            edges = [0, *(round(width * cut) for cut in cuts), width]
            import design_system as ds
            scale = ds.SYSTEM.scale
            keeps = [(3, properties.winfo_reqwidth())]
            if scale > 1.05:
                # Larger text on a small window: the library and preview keep a readable width
                # (their titles and type names were cut at 1280x720, 125 %); the controls give way.
                keeps += [(0, round(196 * scale)), (1, round(188 * scale))]
            widths = keep_inside([right - left for left, right in zip(edges, edges[1:])], width,
                                 keeps, minimum=round(120 * max(1.0, scale)))
        else:
            edges = [0, round(width * .805), width]
            widths = keep_inside([right - left for left, right in zip(edges, edges[1:])], width,
                                 (1, presets.winfo_reqwidth()))
        position = 0
        for index, size in enumerate(widths[:-1]):
            position += size
            if abs(event.widget.sashpos(index) - position) > 1:
                event.widget.sashpos(index, position)

    upper.bind("<Configure>", fit_panels)
    lower.bind("<Configure>", fit_panels)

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

    for text, command in (("▶ Test", lambda: flash(test_steps, 700)), ("Identify", lambda: flash(identify_steps, 300)),
                          ("⌂ Home", lambda: controls.program({"Pan": 32768, "Tilt": 32768})),
                          ("Defaults", reset_selection)):
        column = len(preview_actions.grid_slaves())
        ttk.Button(preview_actions, text=text, width=len(text), style="Active.Compact.TButton" if text == "▶ Test"
                   else "Compact.TButton", command=command).grid(row=0, column=column, sticky="ew",
                                                                   padx=(0, 4 if column < 3 else 0))
        preview_actions.columnconfigure(column, weight=1, uniform="preview")

    def fit_preview_actions(event):
        # A narrow preview (1280 px windows) clipped the four labels: two rows of two instead.
        columns = 2 if event.width < 300 else 4
        buttons = sorted(preview_actions.grid_slaves(), key=lambda w: (int(w.grid_info()["row"]),
                                                                        int(w.grid_info()["column"])))
        if preview_actions.grid_size()[0] == columns and len({int(b.grid_info()["row"]) for b in buttons}) == 4 // columns:
            return
        for index, button in enumerate(buttons):
            row, column = divmod(index, columns)
            button.grid_configure(row=row, column=column, padx=(0, 4 if column < columns - 1 else 0),
                                  pady=(0, 4 if row == 0 and columns == 2 else 0))
        for column in range(4):
            preview_actions.columnconfigure(column, weight=1 if column < columns else 0,
                                            uniform="preview" if column < columns else "")

    on_size(preview_actions, fit_preview_actions)

    signature = None
    names = []
    types = {}

    def model_of(name):
        record = getattr(app.patch, "rdm_fixtures", {}).get(name) or {}
        model = (record.get("profile") or {}).get("model")
        return f"{types[name]} – {model}" if model else types[name]

    def refresh():
        nonlocal signature, inspected
        all_fixtures = app.patch.fixtures
        available_groups = ("All", *sorted({f.group for f in all_fixtures.values()} - {"All"}))
        if tuple(entries["Group"].cget("values")) != available_groups[1:]:
            set_options(entries["Group"], values=available_groups[1:])
        layer_names = tuple(sorted({MAIN_STAGE, *getattr(app, "stage_layers", {}).values()}))
        if tuple(entries["Layer"].cget("values")) != layer_names:
            set_options(entries["Layer"], values=layer_names)
        types.clear()
        types.update({name: fixture_type(f.channels) for name, f in all_fixtures.items()})
        session = getattr(app, "installation_session", None)
        live = set(getattr(session, "last_written_frames", {})) if session else set()
        statuses = fixture_statuses(list(all_fixtures.values()), live)
        counts = {name: 0 for name in type_buttons}
        for value in types.values():
            counts[value] += 1
        counts["All"] = len(types)
        for name, row in type_buttons.items():
            active = kind.get() == name
            fill = "#122e3a" if active else PANEL
            set_options(row, background=fill, highlightbackground="#2b6f78" if active else PANEL)
            for part in row.parts[1:3]:
                set_options(part, background=fill)
            set_options(row.parts[2], foreground=ACCENT if active else TEXT)
            set_options(row.parts[3], text=f"{counts[name]:02}", foreground=ACCENT if active else SUBTLE)
        shown = [name for name in chip_buttons if name == "All" or counts[name] or kind.get() == name]
        if shown != [name for name, button in chip_buttons.items() if button.winfo_manager()]:
            for button in chip_buttons.values():
                button.pack_forget()
            for name in shown:                            # keep the library order
                chip_buttons[name].pack(side="left", padx=(0, 6))
        for name, button in chip_buttons.items():
            set_options(button, text=f"{name} {counts[name]}",
                             style="Active.Compact.TButton" if kind.get() == name else "Compact.TButton")
        type_total = sum(1 for n in FIXTURE_TYPES if counts[n])
        set_options(library.tag, text=f"{type_total} TYPE{'' if type_total == 1 else 'S'}")
        group_total = len(available_groups) - 1
        set_options(library_total, text=f"SHOW LIBRARY · {len(types)} fixtures · {group_total} groups")
        needle = query.get().strip().casefold()
        ids = fixture_ids(all_fixtures, types)
        layers = getattr(app, "stage_layers", {})
        records = [(ids[name], name, model_of(name), f.universe, f"{f.address:03}", f.footprint, f.group,
                    statuses.get(name, "Patched"))
                   for name, f in all_fixtures.items()
                   if groups.get() in ("All", f.group) and kind.get() in ("All", types[name])
                   and needle in f"{ids[name]} {name} {f.group} {layers.get(name, MAIN_STAGE)}".casefold()]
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
        set_options(page_label, text=f"Page {paging['page'] + 1} of {pages}")
        set_options(page_prev, state="normal" if paging["page"] > 0 else "disabled")
        set_options(page_next, state="normal" if paging["page"] < pages - 1 else "disabled")
        primary = all_fixtures[next(iter(selected))] if len(selected) == 1 else None
        if primary is not inspected:
            inspected = primary
            state = "normal" if primary is not None else "disabled"
            set_options(apply, state=state)
            for key, value in fields.items():
                if key == "Layer":
                    value.set(getattr(app, "stage_layers", {}).get(primary.name, MAIN_STAGE) if primary else "")
                else:
                    value.set(str(getattr(primary, key.lower())) if primary is not None else "")
                set_options(entries[key], state=state)
            say("" if primary is None or density["compact"] else
                                  "Edits need the patch permission, BLACKOUT and disarmed output.")
        set_options(properties.tag, text=(ids.get(primary.name, "") if primary else ""))
        moving_head = primary is not None and {"Pan", "Tilt"} <= primary.channels.keys()
        if moving_head and not artwork.winfo_manager():
            artwork.pack(fill="x", before=summary)
            chip.place(in_=artwork, x=8, y=8)
        elif not moving_head and artwork.winfo_manager():
            chip.place_forget()
            artwork.pack_forget()
        if primary:
            set_options(chip, text=primary.name[:24])
            set_options(summary, text=model_of(primary.name))
            set_options(subtitle, text=f"{primary.name}  /  {primary.footprint} channels · {primary.group}")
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
                set_options(summary, text="Select fixtures")
                set_options(subtitle, text=f"{len(all_fixtures)} fixtures patched. Click rows in the inventory "
                                        "to program them." if all_fixtures else "No fixtures patched yet.")
            set_options(kind_label, text="Select one fixture to edit its patch." if not selected
                                 else f"{len(selected)} fixtures selected · select one to edit")
            set_options(mode, text="—")
            footprint.grid_remove()
        if selected and not preview_actions.winfo_manager():
            preview_actions.pack(fill="x", pady=(4, 0))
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
        if hasattr(app, "active_cue"):
            active = app.active_cue
            label = getattr(app, "cue_names", {}).get(active) if active else None
            set_options(cue_label, text=(f"Cue {active[1] + 1:02}" + (f" · {label}" if label else ""))
                                if active else "No active cue")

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
    export_button.bind("<Button-1>", lambda _: export())
    query.trace_add("write", lambda *_: refresh())
    page.bind("<Map>", lambda _: refresh())
    # -- Height fitting --------------------------------------------------------------------
    # The frame is 1536 × 1024. A 1080p display at 125% scaling leaves about 20% less height, which
    # pushed the inventory below the fold. Below the frame's natural height the page tightens its
    # spacing instead (same content, same controls); it scrolls only when even that does not fit.
    header_text = heading.winfo_children()[0].winfo_children()[0]
    page_crumb, page_title, page_subtitle = header_text.winfo_children()[:3]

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
        if compact:
            page_crumb.pack_forget()
            page_subtitle.pack_forget()
        else:
            page_crumb.pack(anchor="w", before=page_title)
            page_subtitle.pack(anchor="w", after=page_title)
        for panel in (library, preview, details, properties, fixtures, presets):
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

    page.fixture_console = {"controls": controls, "tiles": tiles, "recall": recall, "apply": apply,
                            "fields": fields, "table": table, "status": status_line,
                            "preset_status": preset_status, "edit_target": edit_target, "export": export,
                            "paging": paging, "turn": turn, "flash": flash, "flashing": flashing,
                            "reset": reset_selection, "entries": entries, "header_actions": actions,
                            "add_button": add_button, "set_compact": set_compact, "density": density,
                            "inspector_tag": properties.tag,
                            "identify": lambda: flash(identify_steps, 300)}
    return refresh
