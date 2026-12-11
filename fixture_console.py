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
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from enterprise_theme import ACCENT, PANEL, SUBTLE, TEXT, workspace_header
from fixture_controls import FixtureControls
from patch_engine import Patch
from patch_math import FIXTURE_TYPES, fixture_statuses, fixture_type
import position_presets

BORDER = "#1d3042"
MUTED = "#6f8397"
TILE = "#0f2130"
TILE_ACTIVE = "#163a44"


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
        cx, top = w / 2, 9
        spread = {"Stage Left": -9, "Stage Right": 9, "Cross Left": -12, "Cross Right": 12}.get(self.name, 0)
        if self.name == "Fan Out":
            for dx in (-10, 0, 10):
                self.create_line(cx, top, cx + dx, top + 20, fill=tone, width=2)
        else:
            self.create_polygon(cx, top, cx + spread - 6, top + 20, cx + spread + 6, top + 20,
                                fill="", outline=tone, width=2)
        self.create_line(cx - 14, top + 21, cx + 14, top + 21, fill=tone)
        self.create_text(cx, h - 12, text=self.name, fill=TEXT if ready else MUTED, font=("Segoe UI", 8))
        if not ready:
            self.create_text(w - 8, 9, text="!", fill="#e9ba73", font=("Segoe UI", 8, "bold"))


def build_fixture_console(page, app, open_patch):
    page.columnconfigure(0, weight=1)
    page.rowconfigure(2, weight=1)
    heading = ttk.Frame(page)
    heading.grid(row=0, column=0, sticky="ew")
    actions = workspace_header(heading, "Control / Fixture management", "Fixtures",
                               "Configure, aim and monitor the fixtures in your show.")
    ttk.Button(actions, text="+ Add fixture", style="Active.TButton", command=open_patch).pack(side="right")
    cue_label = ttk.Label(actions, style="Accent.TLabel", padding=(12, 6))
    cue_label.pack(side="right", padx=(0, 10))
    show_label = ttk.Label(actions, textvariable=app.show_name, padding=(12, 6)) if hasattr(app, "show_name") \
        else ttk.Label(actions)
    show_label.pack(side="right", padx=(0, 10))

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
    ttk.Label(library.body, text="Search fixtures by name or group", style="Muted.TLabel").pack(anchor="w",
                                                                                             pady=(2, 8))
    kind = tk.StringVar(page, value="All")
    type_buttons = {}
    icons = {"All": "▦", "Moving head": "◭", "Colour wash": "▭", "Dimmer": "◌", "Other": "▤"}
    for name in ("All", *FIXTURE_TYPES):
        row = tk.Frame(library.body, background=PANEL, highlightthickness=1, highlightbackground=PANEL,
                       padx=8, pady=6, cursor="hand2")
        row.pack(fill="x", pady=2)
        icon = tk.Label(row, text=icons[name], background=PANEL, foreground=SUBTLE, width=2)
        icon.pack(side="left")
        label = tk.Label(row, text=name, background=PANEL, foreground=TEXT, font=("Segoe UI", 9))
        label.pack(side="left", padx=(4, 0))
        badge = tk.Label(row, background="#16263a", foreground=SUBTLE, font=("Segoe UI", 8), padx=6)
        badge.pack(side="right")
        row.parts = (row, icon, label, badge)
        for part in row.parts:
            part.bind("<Button-1>", lambda _, n=name: (kind.set(n), refresh()))
        type_buttons[name] = row
    library_total = ttk.Label(library.body, style="Muted.TLabel")
    library_total.pack(side="bottom", anchor="w", pady=(8, 0))
    groups = tk.StringVar(page, value="All")

    # -- Fixture preview -----------------------------------------------------------------------
    artwork_path = Path(__file__).parent / "reference_artwork" / "enterprise-moving-head.png"
    source = tk.PhotoImage(master=preview, file=artwork_path)
    if source.width() > 320:
        source = source.subsample((source.width() + 319) // 320)
    # Keep the head and lens; the frame's preview is slightly wider than tall.
    art = tk.PhotoImage(master=preview, width=source.width(), height=min(source.height(), 250))
    top = max(0, (source.height() - 250) // 2)
    art.tk.call(art, "copy", source, "-from", 0, top, source.width(), top + min(source.height(), 250))
    small = art.subsample(2)                               # compact windows
    artwork = ttk.Label(preview.body, image=art, anchor="center")
    artwork.images = {False: art, True: small}
    chip = tk.Label(preview.body, background="#0b141e", foreground=TEXT, font=("Segoe UI", 8, "bold"),
                    padx=8, pady=3)
    summary = ttk.Label(preview.body, style="Header.TLabel", wraplength=290)
    summary.pack(anchor="w", pady=(0, 2))
    subtitle = ttk.Label(preview.body, style="Muted.TLabel", wraplength=290, justify="left")
    subtitle.pack(anchor="w", pady=(0, 6))
    preview_actions = ttk.Frame(preview.body)

    # -- Fixture controls ----------------------------------------------------------------------
    controls = FixtureControls(details.body, app)
    controls_hint = ttk.Label(details.body, style="Muted.TLabel", justify="left",
                              text="Select fixtures in the inventory to control them here.\n"
                                   "Changes go through the programmer and its permissions.")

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
    kind_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 10))
    ttk.Label(inspector, text="Universe", style="Muted.TLabel").grid(row=2, column=0, sticky="w")
    ttk.Label(inspector, text="DMX address", style="Muted.TLabel").grid(row=2, column=1, sticky="w", padx=(8, 0))
    entries = {"Name": name_entry}
    entries["Universe"] = ttk.Spinbox(inspector, from_=1, to=256, textvariable=fields["Universe"], width=6)
    entries["Universe"].grid(row=3, column=0, sticky="ew", pady=(2, 10))
    entries["Address"] = ttk.Spinbox(inspector, from_=1, to=512, textvariable=fields["Address"], width=6)
    entries["Address"].grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=(2, 10))
    ttk.Label(inspector, text="Personality / mode", style="Muted.TLabel").grid(row=4, column=0, columnspan=2,
                                                                               sticky="w")
    mode = ttk.Label(inspector, padding=(8, 5), style="Mode.TLabel")
    mode.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(2, 10))
    footprint = ttk.Label(inspector, style="Footprint.TLabel", anchor="center")
    footprint.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(0, 10))
    ttk.Label(inspector, text="Fixture group", style="Muted.TLabel").grid(row=7, column=0, columnspan=2,
                                                                          sticky="w")
    entries["Group"] = ttk.Combobox(inspector, textvariable=fields["Group"])
    entries["Group"].grid(row=8, column=0, columnspan=2, sticky="ew", pady=(2, 10))
    status_line = ttk.Label(inspector, style="Muted.TLabel", wraplength=250, justify="left")
    status_line.grid(row=9, column=0, columnspan=2, sticky="w")
    inspected = None

    def blocked():
        reasons = position_presets_blockers()
        if reasons:
            messagebox.showerror("Patch inspector", " ".join(reasons), parent=page)
            status_line.configure(text=" ".join(reasons))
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
            staged = Patch()
            for fixture in app.patch.fixtures.values():
                staged.add(candidate if fixture is inspected else fixture)
            if new != old:
                rename_fixture(app, old, new)                 # every reference, or nothing
        except (ValueError, OSError) as exc:
            messagebox.showerror("Patch inspector", str(exc), parent=page)
            status_line.configure(text=str(exc))
            return
        app.patch.fixtures[new] = replace(candidate, name=new)
        changed = [label for label, before, after in (
            ("name", old, new), ("universe", inspected.universe, candidate.universe),
            ("address", inspected.address, candidate.address), ("group", inspected.group, candidate.group))
            if before != after]
        inspected = None
        reload = getattr(app, "installation_reload", None)
        if reload:
            reload()
        app.refresh_table()
        status_line.configure(text=f"Updated {', '.join(changed)}." if changed else "No changes.")

    apply = ttk.Button(inspector, text="Apply patch changes", command=apply_changes, state="disabled")
    apply.grid(row=10, column=0, columnspan=2, sticky="ew", pady=(6, 0))
    ttk.Button(inspector, text="Open Patch Manager", command=open_patch).grid(
        row=11, column=0, columnspan=2, sticky="ew", pady=(6, 0))
    for widget in (name_entry, entries["Universe"], entries["Address"], entries["Group"]):
        widget.bind("<Return>", lambda _: apply_changes())

    # -- Fixture inventory ---------------------------------------------------------------------
    lower = ttk.Panedwindow(page, orient="horizontal")
    lower.grid(row=2, column=0, sticky="nsew")
    fixtures = card(lower, "Fixture inventory")
    presets = card(lower, "Position presets")
    lower.add(fixtures, weight=5)
    lower.add(presets, weight=1)
    inventory_count = tk.Label(fixtures.head, background=PANEL, foreground=ACCENT, font=("Segoe UI", 10, "bold"))
    inventory_count.pack(side="left", padx=(6, 18))
    chips = tk.Frame(fixtures.head, background=PANEL)
    chips.pack(side="left")
    chip_buttons = {}
    for name in ("All", *FIXTURE_TYPES):
        button = ttk.Button(chips, style="Compact.TButton", command=lambda n=name: (kind.set(n), refresh()))
        button.pack(side="left", padx=(0, 6))
        chip_buttons[name] = button
    columns = ("Type", "Universe", "Address", "Channels", "Group", "Status")
    table = ttk.Treeview(fixtures.body, columns=columns, height=6, selectmode="extended")
    table.heading("#0", text="Name")
    table.column("#0", width=150, minwidth=90)
    for column in columns:
        table.heading(column, text="Type / model" if column == "Type" else column)
        table.column(column, width=170 if column == "Type" else 70, minwidth=48,
                     anchor="w" if column in ("Type", "Group", "Status") else "center")
    table.tag_configure("conflict", foreground="#ff8a9a")
    table.tag_configure("live", foreground="#5de1a0")
    scrollbar = ttk.Scrollbar(fixtures.body, orient="vertical", command=table.yview)
    table.configure(yscrollcommand=scrollbar.set)
    footer = ttk.Label(fixtures.body, style="Muted.TLabel")
    footer.pack(side="bottom", anchor="w", pady=(4, 0))
    scrollbar.pack(side="right", fill="y")
    table.pack(fill="both", expand=True)

    # -- Position presets ----------------------------------------------------------------------
    def edit_target():
        """Set or clear a preset's stage target, in metres on the stage plan."""
        if not app.command_allowed("patch"):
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

    def fit_panels(event):
        # Figma proportions; operator-adjusted dividers are kept until the pane's size changes.
        width = event.width
        if width < 2:
            return
        if event.widget is upper:
            # Below ~1350 px the preview gives way so the controls keep their Figma width.
            compact = width < 1350
            artwork.configure(image=artwork.images[compact])
            upper.sashpos(0, round(width * (.15 if compact else .158)))
            upper.sashpos(1, round(width * (.31 if compact else .395)))
            upper.sashpos(2, round(width * (.79 if compact else .805)))
        else:
            lower.sashpos(0, round(width * .805))

    upper.bind("<Configure>", fit_panels)
    lower.bind("<Configure>", fit_panels)

    def clear_selection():
        app.group_selection = set()
        app.programmer_selected.set(False)
        refresh()

    ttk.Button(preview_actions, text="⌂ Home", style="Compact.TButton",
               command=lambda: controls.program({"Pan": 32768, "Tilt": 32768})).pack(side="left", padx=(0, 6))
    ttk.Button(preview_actions, text="Clear", style="Compact.TButton",
               command=clear_selection).pack(side="left")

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
            entries["Group"].configure(values=available_groups[1:])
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
            row.configure(background=fill, highlightbackground="#2b6f78" if active else PANEL)
            for part in row.parts[1:3]:
                part.configure(background=fill)
            row.parts[2].configure(foreground=ACCENT if active else TEXT)
            row.parts[3].configure(text=f"{counts[name]:02}", foreground=ACCENT if active else SUBTLE)
        shown = [name for name in chip_buttons if name == "All" or counts[name] or kind.get() == name]
        if shown != [name for name, button in chip_buttons.items() if button.winfo_manager()]:
            for button in chip_buttons.values():
                button.pack_forget()
            for name in shown:                            # keep the library order
                chip_buttons[name].pack(side="left", padx=(0, 6))
        for name, button in chip_buttons.items():
            button.configure(text=f"{name} {counts[name]}",
                             style="Active.Compact.TButton" if kind.get() == name else "Compact.TButton")
        library.tag.configure(text=f"{sum(1 for n in FIXTURE_TYPES if counts[n])} TYPES")
        group_total = len(available_groups) - 1
        library_total.configure(text=f"SHOW LIBRARY · {len(types)} fixtures · {group_total} groups")
        needle = query.get().strip().casefold()
        records = [(name, model_of(name), f.universe, f"{f.address:03}", f.footprint, f.group,
                    statuses.get(name, "Patched"))
                   for name, f in all_fixtures.items()
                   if groups.get() in ("All", f.group) and kind.get() in ("All", types[name])
                   and needle in f"{name} {f.group}".casefold()]
        selected = set(app.programmer_targets()) if app.programmer_selected.get() else set()
        if records != signature:
            signature = records
            names[:] = [record[0] for record in records]
            table.delete(*table.get_children())
            for name, *data in records:
                tag = ("conflict",) if data[-1] == "Address conflict" else ("live",) if data[-1] == "Output live" else ()
                table.insert("", "end", iid=name, text=name, values=data, tags=tag)
        inventory_count.configure(text=str(len(all_fixtures)))
        visible = selected.intersection(names)
        if visible != set(table.selection()):
            table.selection_set(sorted(visible))
        footer.configure(text=f"Showing {len(records)} of {len(all_fixtures)} fixtures · {len(selected)} selected")
        primary = all_fixtures[next(iter(selected))] if len(selected) == 1 else None
        if primary is not inspected:
            inspected = primary
            state = "normal" if primary is not None else "disabled"
            apply.configure(state=state)
            for key, value in fields.items():
                value.set(str(getattr(primary, key.lower())) if primary is not None else "")
                entries[key].configure(state=state)
            status_line.configure(text="" if primary is None else
                                  "Edits need the patch permission, BLACKOUT and disarmed output.")
        properties.tag.configure(text=(primary.name[:10].upper() if primary else ""))
        moving_head = primary is not None and {"Pan", "Tilt"} <= primary.channels.keys()
        if moving_head and not artwork.winfo_manager():
            artwork.pack(fill="x", before=summary)
            chip.place(in_=artwork, x=8, y=8)
        elif not moving_head and artwork.winfo_manager():
            chip.place_forget()
            artwork.pack_forget()
        if primary:
            chip.configure(text=primary.name[:24])
            summary.configure(text=model_of(primary.name))
            subtitle.configure(text=f"{primary.name}  /  {primary.footprint} channels · {primary.group}")
            kind_label.configure(text=model_of(primary.name))
            record = getattr(app.patch, "rdm_fixtures", {}).get(primary.name)
            personality = f" · RDM personality {record['personality']}" if record else ""
            mode.configure(text=f"{primary.footprint} ch{personality}")
            end = primary.address + primary.footprint - 1
            footprint.configure(text=f"DMX FOOTPRINT     {primary.address:03}–{end:03} · {primary.footprint} ch")
            if not footprint.winfo_manager():
                footprint.grid()
        else:
            if selected:
                summary.configure(text=f"{len(selected)} fixtures selected")
                subtitle.configure(text=", ".join(sorted({types[n] for n in selected if n in types})))
            else:
                summary.configure(text="Select fixtures")
                subtitle.configure(text=f"{len(all_fixtures)} fixtures patched. Click rows in the inventory "
                                        "to program them." if all_fixtures else "No fixtures patched yet.")
            kind_label.configure(text="Select one fixture to edit its patch." if not selected
                                 else f"{len(selected)} fixtures selected · select one to edit")
            mode.configure(text="—")
            footprint.grid_remove()
        if selected and not preview_actions.winfo_manager():
            preview_actions.pack(anchor="w", pady=(4, 0))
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
        stage_caption.configure(text=f"STAGE TARGETS · {set_up} of {len(position_presets.TARGETS)} set")
        chosen = sorted(selected)
        for name, tile in tiles.items():
            tile.set_state(position_presets.preset_state(app, name, chosen), last_preset.get() == name)
        if not preset_status.cget("text") or preset_status.cget("text").startswith("Hover"):
            preset_status.configure(text="Hover a preset to see what it needs. + Target sets stage targets.")
        if hasattr(app, "active_cue"):
            active = app.active_cue
            label = getattr(app, "cue_names", {}).get(active) if active else None
            cue_label.configure(text=(f"Cue {active[1] + 1:02}" + (f" · {label}" if label else ""))
                                if active else "No active cue")

    def describe_tile(name):
        state, note = tiles[name].state
        preset_status.configure(text=f"{name}: {note}.")

    for name, tile in tiles.items():
        tile.bind("<Enter>", lambda _, n=name: describe_tile(n))

    def select_table(_event):
        visible = set(table.selection())
        actual = set(app.programmer_targets()) if app.programmer_selected.get() else set()
        if visible == actual.intersection(names):
            return
        app.group_selection = visible
        app.programmer_selected.set(bool(visible))
        refresh()

    table.bind("<<TreeviewSelect>>", select_table)
    query.trace_add("write", lambda *_: refresh())
    page.bind("<Map>", lambda _: refresh())
    page.fixture_console = {"controls": controls, "tiles": tiles, "recall": recall, "apply": apply,
                            "fields": fields, "table": table, "status": status_line,
                            "preset_status": preset_status, "edit_target": edit_target}
    return refresh
