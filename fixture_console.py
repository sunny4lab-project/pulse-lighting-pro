"""Fixture console (Figma frame 48:906) backed by the shared patch and programmer.

Everything shown comes from the patch: fixture types are worked out from patched
attributes, statuses from address overlaps and the output session. Viewing the page
never changes the programmer selection; only operator clicks do.
"""
from dataclasses import replace
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

from enterprise_controls import AttributePanel
from enterprise_theme import workspace_header
from patch_engine import Patch
from patch_math import FIXTURE_TYPES, fixture_statuses, fixture_type


def build_fixture_console(page, app, open_patch):
    page.columnconfigure(0, weight=1)
    page.rowconfigure(2, weight=1)
    heading = ttk.Frame(page)
    heading.grid(row=0, column=0, sticky="ew")
    actions = workspace_header(heading, "Control / Fixture management", "Fixtures",
                               "Configure, aim and monitor the fixtures in your show.")
    ttk.Button(actions, text="+ Add fixture", style="Active.Compact.TButton", command=open_patch).pack(side="right")

    upper = ttk.Panedwindow(page, orient="horizontal")
    upper.grid(row=1, column=0, sticky="nsew", pady=(0, 6))
    library = ttk.LabelFrame(upper, text="FIXTURE LIBRARY", padding=8)
    preview = ttk.LabelFrame(upper, text="FIXTURE PREVIEW", padding=8)
    details = ttk.LabelFrame(upper, text="FIXTURE CONTROLS", padding=8)
    properties = ttk.LabelFrame(upper, text="PATCH INSPECTOR", padding=8)
    for panel, weight in ((library, 2), (preview, 3), (details, 5), (properties, 2)):
        upper.add(panel, weight=weight)

    query = tk.StringVar(page)
    ttk.Entry(library, textvariable=query, width=18).pack(fill="x")
    ttk.Label(library, text="Search by name or group", style="Muted.TLabel").pack(anchor="w")
    groups = ttk.Combobox(library, state="readonly", width=18)
    groups.pack(fill="x", pady=6)
    groups.set("All")
    kind = tk.StringVar(page, value="All")
    type_buttons = {}
    for name in ("All", *FIXTURE_TYPES):
        button = ttk.Button(library, style="Library.Compact.TButton",
                            command=lambda n=name: (kind.set(n), refresh()))
        button.pack(fill="x", pady=1)
        type_buttons[name] = button
    library_total = ttk.Label(library, style="Muted.TLabel")
    library_total.pack(anchor="w", pady=(6, 0))

    artwork_path = Path(__file__).parent / "reference_artwork" / "enterprise-moving-head.png"
    source = tk.PhotoImage(master=preview, file=artwork_path)
    art = source.subsample(max(1, (source.width() + 285) // 286))
    artwork = ttk.Label(preview, image=art)
    artwork.image = art
    summary = ttk.Label(preview, style="Header.TLabel", wraplength=230)
    summary.pack(anchor="w", pady=(0, 2))
    subtitle = ttk.Label(preview, style="Muted.TLabel", wraplength=230, justify="left")
    subtitle.pack(anchor="w", pady=(0, 6))
    preview_actions = ttk.Frame(preview)
    attributes = AttributePanel(details, app)
    controls_hint = ttk.Label(details, style="Muted.TLabel", justify="left",
                              text="Select fixtures in the inventory to show their attributes here.\n"
                                   "Changes go through the programmer and its permissions.")
    metadata = {}
    fields = {}
    entries = {}
    inspected = None
    for row, label in enumerate(("Name", "Type", "Universe", "Address", "Footprint", "Group", "Status")):
        ttk.Label(properties, text=label, style="Muted.TLabel").grid(row=row, column=0, sticky="w", pady=4)
        if label in ("Universe", "Address", "Group"):
            value = fields[label] = tk.StringVar(page)
            entry = entries[label] = ttk.Entry(properties, textvariable=value, width=12, state="disabled")
            entry.grid(row=row, column=1, sticky="ew", padx=(6, 0))
            continue
        metadata[label] = ttk.Label(properties, anchor="e")
        metadata[label].grid(row=row, column=1, sticky="ew", padx=(6, 0))
    properties.columnconfigure(1, weight=1)
    footprint = ttk.Label(properties, style="Footprint.TLabel", anchor="center")
    footprint.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(6, 0))

    def apply_changes():
        if inspected is None or not app.command_allowed("patch"):
            return
        if not app.patch.blackout:
            messagebox.showerror("Patch inspector", "Enable blackout before editing the patch.", parent=page)
            return
        if app.patch.fixtures.get(inspected.name) is not inspected:
            refresh()
            return
        try:
            candidate = replace(inspected, universe=int(fields["Universe"].get()),
                                address=int(fields["Address"].get()), group=fields["Group"].get().strip())
            if not 1 <= candidate.universe <= 256 or not candidate.group:
                raise ValueError("Enter a universe from 1 to 256 and a fixture group.")
            staged = Patch()
            for fixture in app.patch.fixtures.values():
                staged.add(candidate if fixture is inspected else fixture)
        except ValueError as exc:
            messagebox.showerror("Patch inspector", str(exc), parent=page)
            return
        app.patch.fixtures[candidate.name] = candidate
        app.refresh_table()

    apply = ttk.Button(properties, text="Apply patch changes", command=apply_changes, state="disabled")
    apply.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(6, 0))
    ttk.Button(properties, text="Open Patch Manager", command=open_patch).grid(
        row=9, column=0, columnspan=2, sticky="ew", pady=8)

    lower = ttk.Panedwindow(page, orient="horizontal")
    lower.grid(row=2, column=0, sticky="nsew")
    fixtures = ttk.LabelFrame(lower, text="FIXTURE INVENTORY", padding=6)
    presets = ttk.LabelFrame(lower, text="POSITION PRESETS", padding=6)
    lower.add(fixtures, weight=5)
    lower.add(presets, weight=1)
    columns = ("Type", "Universe", "Address", "Channels", "Group", "Status")
    table = ttk.Treeview(fixtures, columns=columns, height=9, selectmode="extended")
    table.heading("#0", text="Name")
    table.column("#0", width=125, minwidth=78)
    for column in columns:
        table.heading(column, text=column)
        table.column(column, width=64, minwidth=48, anchor="center")
    table.tag_configure("conflict", foreground="#ff8a9a")
    table.tag_configure("live", foreground="#5de1a0")
    scrollbar = ttk.Scrollbar(fixtures, orient="vertical", command=table.yview)
    table.configure(yscrollcommand=scrollbar.set)
    footer = ttk.Label(fixtures, style="Muted.TLabel")
    footer.pack(side="bottom", anchor="w", pady=(4, 0))
    scrollbar.pack(side="right", fill="y")
    table.pack(fill="both", expand=True)

    def fit_panels(event):
        # Preserve operator-adjusted dividers until the pane's available size changes.
        width = event.width
        if width < 2:
            return
        if event.widget is upper:
            upper.sashpos(0, round(width * .155))
            upper.sashpos(1, round(width * .385))
            upper.sashpos(2, round(width * .805))
        else:
            lower.sashpos(0, round(width * .80))

    upper.bind("<Configure>", fit_panels)
    lower.bind("<Configure>", fit_panels)

    def position(target):
        if not app.programmer_selected.get():
            return
        supported = any({"Pan", "Tilt"} <= app.patch.levels[name].keys()
                        for name in app.programmer_targets())
        if supported:
            app.program_attributes({"Pan": target, "Tilt": 32768})

    for row, (label, value) in enumerate((("Center", 32768), ("Stage Left", 24576), ("Stage Right", 40960))):
        ttk.Button(presets, text=label, command=lambda target=value: position(target)).grid(
            row=row, column=0, sticky="ew", pady=2)
    ttk.Label(presets, text="Relative pan / tilt for the\nselected moving heads",
              style="Muted.TLabel", justify="left").grid(sticky="w")

    def clear_selection():
        app.group_selection = set()
        app.programmer_selected.set(False)
        refresh()

    ttk.Button(preview_actions, text="Home", style="Compact.TButton",
               command=lambda: position(32768)).pack(side="left", padx=(0, 4))
    ttk.Button(preview_actions, text="Clear selection", style="Compact.TButton",
               command=clear_selection).pack(side="left")

    signature = None
    names = []
    types = {}

    def refresh():
        nonlocal signature, inspected
        all_fixtures = app.patch.fixtures
        available_groups = ("All", *sorted({f.group for f in all_fixtures.values()} - {"All"}))
        if tuple(groups.cget("values")) != available_groups:
            groups.configure(values=available_groups)
            if groups.get() not in available_groups:
                groups.set("All")
        types.clear()
        types.update({name: fixture_type(f.channels) for name, f in all_fixtures.items()})
        session = getattr(app, "installation_session", None)
        live = set(getattr(session, "last_written_frames", {})) if session else set()
        statuses = fixture_statuses(list(all_fixtures.values()), live)
        counts = {name: 0 for name in type_buttons}
        for value in types.values():
            counts[value] += 1
        counts["All"] = len(types)
        for name, button in type_buttons.items():
            button.configure(text=f"{name}  ·  {counts[name]}",
                             style="Library.Active.Compact.TButton" if kind.get() == name
                             else "Library.Compact.TButton")
        library_total.configure(text=f"{len(types)} fixtures · {len(available_groups) - 1} groups")
        needle = query.get().strip().casefold()
        records = [(name, types[name], f.universe, f.address, f.footprint, f.group, statuses.get(name, "Patched"))
                   for name, f in all_fixtures.items()
                   if (groups.get() in ("All", f.group)) and kind.get() in ("All", types[name])
                   and needle in f"{name} {f.group}".casefold()]
        selected = set(app.programmer_targets()) if app.programmer_selected.get() else set()
        if records != signature:
            signature = records
            names[:] = [record[0] for record in records]
            table.delete(*table.get_children())
            for name, *data in records:
                tag = ("conflict",) if data[-1] == "Address conflict" else ("live",) if data[-1] == "Output live" else ()
                table.insert("", "end", iid=name, text=name, values=data, tags=tag)
        fixtures.configure(text=f"FIXTURE INVENTORY · {len(records)}")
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
        moving_head = primary is not None and {"Pan", "Tilt"} <= primary.channels.keys()
        if moving_head and not artwork.winfo_manager():
            artwork.pack(fill="x", before=summary)
        elif not moving_head and artwork.winfo_manager():
            artwork.pack_forget()
        if primary:
            summary.configure(text=primary.name)
            subtitle.configure(text=f"{types[primary.name]} · {primary.footprint} channels · {primary.group}")
        elif selected:
            summary.configure(text=f"{len(selected)} fixtures selected")
            chosen = sorted({types[n] for n in selected if n in types})
            subtitle.configure(text=", ".join(chosen))
        else:
            summary.configure(text="Select fixtures")
            subtitle.configure(text=f"{len(all_fixtures)} fixtures patched. Click rows in the inventory "
                                    "to program them." if all_fixtures else "No fixtures patched yet.")
        if selected and not preview_actions.winfo_manager():
            preview_actions.pack(anchor="w", pady=(4, 0))
        elif not selected and preview_actions.winfo_manager():
            preview_actions.pack_forget()
        for key, widget in metadata.items():
            if not primary:
                widget.configure(text="-", foreground="")
            elif key == "Type":
                widget.configure(text=types[primary.name])
            elif key == "Status":
                status = statuses.get(primary.name, "Patched")
                widget.configure(text=status, foreground="#ff8a9a" if status == "Address conflict"
                                 else "#5de1a0" if status == "Output live" else "")
            else:
                widget.configure(text=getattr(primary, key.lower()))
        if primary:
            end = primary.address + primary.footprint - 1
            footprint.configure(text=f"DMX footprint  {primary.address:03}–{end:03} · {primary.footprint} ch")
            if not footprint.winfo_manager():
                footprint.grid()
        else:
            footprint.grid_remove()
        if selected:
            controls_hint.pack_forget()
            if not attributes.winfo_manager():
                attributes.pack(fill="x")
            attributes.refresh()
        else:
            attributes.pack_forget()
            if not controls_hint.winfo_manager():
                controls_hint.pack(anchor="w")

    def select_table(_event):
        visible = set(table.selection())
        actual = set(app.programmer_targets()) if app.programmer_selected.get() else set()
        if visible == actual.intersection(names):
            return
        app.group_selection = visible
        app.programmer_selected.set(bool(visible))
        refresh()

    table.bind("<<TreeviewSelect>>", select_table)
    groups.bind("<<ComboboxSelected>>", lambda _: refresh())
    query.trace_add("write", lambda *_: refresh())
    page.bind("<Map>", lambda _: refresh())
    return refresh
