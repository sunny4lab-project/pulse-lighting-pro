"""Fixture console backed by the shared patch and programmer."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk

from enterprise_controls import AttributePanel


def build_fixture_console(page, app, open_patch):
    page.columnconfigure(0, weight=1)
    page.rowconfigure(2, weight=1)
    heading = ttk.Frame(page, padding=(8, 8))
    heading.grid(row=0, column=0, sticky="ew")
    ttk.Label(heading, text="Fixtures", style="Header.TLabel").pack(side="left")
    ttk.Button(heading, text="+ Add fixture", command=open_patch).pack(side="right")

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
    library_list = tk.Listbox(library, height=8, width=18, bg="#090f17", fg="#f1f6ff",
                              selectbackground="#245756", highlightthickness=0, exportselection=False)
    library_list.pack(fill="both", expand=True)

    artwork_path = Path(__file__).parent / "reference_artwork" / "enterprise-moving-head.png"
    source = tk.PhotoImage(master=preview, file=artwork_path)
    art = source.subsample(max(1, (source.width() + 285) // 286))
    artwork = ttk.Label(preview, image=art)
    artwork.image = art
    summary = ttk.Label(preview, style="Header.TLabel", wraplength=230)
    summary.pack(anchor="w", pady=(0, 5))
    attributes = AttributePanel(details, app)
    metadata = {}
    for row, label in enumerate(("Name", "Universe", "Address", "Footprint", "Group")):
        ttk.Label(properties, text=label, style="Muted.TLabel").grid(row=row, column=0, sticky="w", pady=5)
        metadata[label] = ttk.Label(properties, anchor="e")
        metadata[label].grid(row=row, column=1, sticky="ew", padx=(6, 0))
    properties.columnconfigure(1, weight=1)
    ttk.Button(properties, text="Open Patch Manager", command=open_patch).grid(
        row=len(metadata), column=0, columnspan=2, sticky="ew", pady=8)

    lower = ttk.Panedwindow(page, orient="horizontal")
    lower.grid(row=2, column=0, sticky="nsew")
    fixtures = ttk.LabelFrame(lower, text="FIXTURE LIST", padding=6)
    presets = ttk.LabelFrame(lower, text="POSITION PRESETS", padding=6)
    lower.add(fixtures, weight=5)
    lower.add(presets, weight=1)
    columns = ("Universe", "Address", "Channels", "Group")
    table = ttk.Treeview(fixtures, columns=columns, height=5, selectmode="extended")
    table.heading("#0", text="Name")
    table.column("#0", width=125, minwidth=78)
    for column in columns:
        table.heading(column, text=column)
        table.column(column, width=64, minwidth=48, anchor="center")
    scrollbar = ttk.Scrollbar(fixtures, orient="vertical", command=table.yview)
    table.configure(yscrollcommand=scrollbar.set)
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
    ttk.Label(presets, text="Relative pan / tilt", style="Muted.TLabel").grid(sticky="w")

    signature = None
    names = []

    def refresh():
        nonlocal signature
        available_groups = ("All", *sorted({f.group for f in app.patch.fixtures.values()} - {"All"}))
        if tuple(groups.cget("values")) != available_groups:
            groups.configure(values=available_groups)
            if groups.get() not in available_groups:
                groups.set("All")
        needle = query.get().strip().casefold()
        records = [(name, f.universe, f.address, f.footprint, f.group)
                   for name, f in app.patch.fixtures.items()
                   if (groups.get() in ("All", f.group)) and needle in f"{name} {f.group}".casefold()]
        selected = set(app.programmer_targets()) if app.programmer_selected.get() else set()
        if records != signature:
            signature = records
            names[:] = [record[0] for record in records]
            table.delete(*table.get_children())
            library_list.delete(0, "end")
            for name, *data in records:
                table.insert("", "end", iid=name, text=name, values=data)
                library_list.insert("end", name)
        visible = selected.intersection(names)
        if visible != set(table.selection()):
            table.selection_set(sorted(visible))
        primary = app.patch.fixtures[next(iter(selected))] if len(selected) == 1 else None
        moving_head = primary is not None and {"Pan", "Tilt"} <= primary.channels.keys()
        if moving_head and not artwork.winfo_manager():
            artwork.pack(fill="x", before=summary)
        elif not moving_head and artwork.winfo_manager():
            artwork.pack_forget()
        summary.configure(text=primary.name if primary else (f"{len(selected)} fixtures selected" if selected else "Select fixtures"))
        for key, widget in metadata.items():
            widget.configure(text=getattr(primary, key.lower()) if primary else "-")
        if selected:
            if not attributes.winfo_manager():
                attributes.pack(fill="x")
            attributes.refresh()
        else:
            attributes.pack_forget()

    def select_table(_event):
        visible = set(table.selection())
        actual = set(app.programmer_targets()) if app.programmer_selected.get() else set()
        if visible == actual.intersection(names):
            return
        app.group_selection = visible
        app.programmer_selected.set(bool(visible))
        refresh()

    def select_library(_event):
        selected = library_list.curselection()
        if selected:
            app.choose_programmer_fixture(names[selected[0]])
            refresh()

    table.bind("<<TreeviewSelect>>", select_table)
    library_list.bind("<<ListboxSelect>>", select_library)
    groups.bind("<<ComboboxSelected>>", lambda _: refresh())
    query.trace_add("write", lambda *_: refresh())
    page.bind("<Map>", lambda _: refresh())
    return refresh
