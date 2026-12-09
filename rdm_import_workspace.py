"""Import RDM-discovered fixtures into the patch, and confirm their channel mapping.

Opened from the Hardware Manager, the Patch workspace and the Fixtures page. Uses
the Hardware Manager's existing RDM results; it never sends RDM or DMX itself.
"""
import json
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from rdm_import import (READY, apply_import, confirm_mapping, mapping_state, plan_import, rdm_records,
                        responder_key, review, revoke_mapping)

GOOD, WARN, BAD, MUTED = "#3ddc97", "#f5b84b", "#ff6b6b", "#8b9bb4"
STATE_TEXT = {"confirmed": "Confirmed", "unconfirmed": "Not confirmed", "changed": "Patch changed · confirm again"}
STATE_COLOR = {"confirmed": GOOD, "unconfirmed": WARN, "changed": BAD}


def _window(app, title, size):
    window = tk.Toplevel(app.r)
    window.title(title)
    window.geometry(size)
    window.minsize(760, 480)
    window.transient(app.r)
    return window


def _table(parent, columns, height):
    box = ttk.Frame(parent)
    box.pack(fill="both", expand=True, pady=(4, 0))
    table = ttk.Treeview(box, columns=[key for key, _label, _width in columns], show="tree headings",
                         height=height, selectmode="extended", style="Hw.Treeview")
    scroll = ttk.Scrollbar(box, orient="vertical", command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    table.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    return table


def _operator(app):
    session = getattr(getattr(app, "operators", None), "session", None)
    return session[0] if session else ""


def _physical_output_busy(app):
    return (getattr(app, "armed", False) or getattr(app, "bench_connected", False)
            or getattr(app, "installation_active", False) or getattr(app, "commissioning_active", False))


def _after_patch_change(app, names):
    from stage_layout import place_fixture_batch
    by_group = {}
    for name in names:
        if name not in app.positions:
            by_group.setdefault(app.patch.fixtures[name].group, []).append(name)
    for group, members in by_group.items():
        app.positions.update(place_fixture_batch(members, group, app.positions))
    app.set_black(True)
    app.refresh_table()
    workspace = getattr(app, "patch_workspace", None)
    if workspace is not None:
        workspace.refresh(force=True)


# ----- import ------------------------------------------------------------------
def open_rdm_import(app, manager=None, device_key=None):
    """Bulk-import discovered RDM fixtures with profile matching and conflict checks."""
    from profile_library import load_profiles, profile_for_rdm, save_profile
    from fixture_intelligence import parse_profile

    manager = manager or getattr(app, "hardware", None)
    if manager is None:
        messagebox.showerror("Import RDM fixtures", "The Hardware Manager is not available.", parent=app.r)
        return None
    window = _window(app, "Import RDM fixtures", "1180x700")
    body = ttk.Frame(window, padding=12)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="SETUP / PATCH", style="Section.TLabel").pack(anchor="w")
    ttk.Label(body, text="Import RDM fixtures", font=("Arial", 18, "bold")).pack(anchor="w")
    ttk.Label(body, style="Muted.TLabel", wraplength=1100, justify="left",
              text="Fixtures found by RDM discovery in the Hardware Manager. Each one needs a verified profile, "
                   "because RDM does not report what its channels do. Imported fixtures stay out of physical "
                   "control until their channel mapping is confirmed.").pack(anchor="w", pady=(0, 8))

    controls = ttk.Frame(body)
    controls.pack(fill="x")
    ttk.Label(controls, text="Interface", style="Muted.TLabel").grid(row=0, column=0, sticky="w")
    source_var = tk.StringVar()
    source_box = ttk.Combobox(controls, textvariable=source_var, state="readonly", width=48)
    source_box.grid(row=1, column=0, sticky="w", padx=(0, 12))
    ttk.Label(controls, text="Universe", style="Muted.TLabel").grid(row=0, column=1, sticky="w")
    universe_var = tk.StringVar(value="1")
    ttk.Spinbox(controls, from_=1, to=256, textvariable=universe_var, width=6,
                command=lambda: refresh()).grid(row=1, column=1, sticky="w", padx=(0, 12))
    ttk.Label(controls, text="Group", style="Muted.TLabel").grid(row=0, column=2, sticky="w")
    group_var = tk.StringVar(value="RDM")
    ttk.Entry(controls, textvariable=group_var, width=20).grid(row=1, column=2, sticky="w", padx=(0, 12))
    universe_note = ttk.Label(controls, style="Muted.TLabel")
    universe_note.grid(row=1, column=3, sticky="w")

    summary = ttk.Label(body, style="Muted.TLabel")
    summary.pack(anchor="w", pady=(8, 0))
    table = _table(body, (), 12)
    columns = (("model", "Fixture", 210), ("address", "Address", 70), ("footprint", "Channels", 70),
               ("personality", "Personality", 80), ("profile", "Profile", 240), ("status", "Status", 330))
    table.configure(columns=[key for key, _l, _w in columns])
    table.heading("#0", text="UID")
    table.column("#0", width=130)
    for key, label, width in columns:
        table.heading(key, text=label)
        table.column(key, width=width, anchor="w")
    table.tag_configure("ready", foreground=GOOD)
    table.tag_configure("blocked", foreground=WARN)

    actions = ttk.Frame(body)
    actions.pack(fill="x", pady=(8, 0))
    status = ttk.Label(body, style="Muted.TLabel", wraplength=1100, justify="left")
    status.pack(anchor="w", pady=(6, 0))

    state = {"sources": {}, "rows": [], "assigned": {}, "profiles": [], "problems": []}

    def reload_profiles():
        state["profiles"], state["problems"] = load_profiles()

    def load_sources():
        _version, devices, assignments, _error = manager.snapshot()
        universes = {a.key: u for u, a in assignments.items()}
        sources = {}
        for device in devices:
            if device.rdm_responders:
                label = f"{device.title} · {device.port}"
                sources[label] = (device, universes.get(device.key))
        state["sources"] = sources
        source_box.configure(values=list(sources))
        if sources and source_var.get() not in sources:
            preferred = next((label for label, (device, _u) in sources.items() if device.key == device_key),
                             next(iter(sources)))
            source_var.set(preferred)
            choose_source()

    def choose_source(_event=None):
        entry = state["sources"].get(source_var.get())
        if entry and entry[1] is not None:
            universe_var.set(str(entry[1]))
        refresh()

    def universe():
        try:
            value = int(universe_var.get())
        except (ValueError, tk.TclError):
            return None
        return value if 1 <= value <= 256 else None

    def refresh():
        entry = state["sources"].get(source_var.get())
        number = universe()
        table.delete(*table.get_children())
        state["rows"] = []
        if entry is None:
            summary.configure(text="No RDM results yet. In the Hardware Manager, select an RDM-capable interface "
                                   "and use Discover RDM devices, then return here.")
            return
        device, assigned_universe = entry
        universe_note.configure(text=(f"{device.title} is assigned to universe {assigned_universe}"
                                      if assigned_universe else "This interface has no universe assigned yet"),
                                foreground=MUTED if number == assigned_universe else WARN)
        if number is None:
            summary.configure(text="Enter a universe from 1 to 256.")
            return
        try:
            rows = review(app.patch, device.rdm_responders, number, state["profiles"], state["assigned"])
        except ValueError as exc:
            summary.configure(text=str(exc))
            return
        state["rows"] = rows
        for row in rows:
            responder = row.responder
            profile = (f"{row.profile['manufacturer']} {row.profile['model']} · {row.match}" if row.profile
                       else f"{len(row.candidates)} matching" if row.candidates else "—")
            table.insert("", "end", iid=row.uid, text=row.uid, tags=("ready" if row.ready else "blocked",),
                         values=(f"{responder.get('manufacturer', '')} {responder.get('model', '')}".strip(),
                                 f"{row.address:03d}" if type(row.address) is int else "—",
                                 row.footprint or "—", responder.get("personality", ""), profile, row.status))
        ready = sum(row.ready for row in rows)
        profile_needed = sum("profile" in row.status for row in rows)
        conflicts = sum(row.status.startswith("Overlaps") for row in rows)
        text = f"{len(rows)} discovered · {ready} ready · {profile_needed} need a profile · {conflicts} address conflicts"
        if state["problems"]:
            text += f" · {len(state['problems'])} unreadable profile files"
        summary.configure(text=text)

    def selected_rows():
        chosen = set(table.selection())
        return [row for row in state["rows"] if row.uid in chosen]

    def select_ready():
        table.selection_set([row.uid for row in state["rows"] if row.ready])

    def choose_profile():
        rows = selected_rows()
        if not rows:
            status.configure(text="Select the fixtures that need a profile first.", foreground=WARN)
            return
        keys = {row.rdm_key() for row in rows}
        footprints = {row.footprint for row in rows}
        if None in keys or len(keys) != 1 or len(footprints) != 1:
            status.configure(text="Choose a profile for fixtures of one RDM model and personality at a time.",
                             foreground=WARN)
            return
        _choose_profile_dialog(rows[0])

    def _choose_profile_dialog(row):
        dialog = tk.Toplevel(window)
        dialog.title("Choose a verified profile")
        dialog.transient(window)
        frame = ttk.Frame(dialog, padding=12)
        frame.pack(fill="both", expand=True)
        responder = row.responder
        manufacturer_id, model_id, personality = row.rdm_key()
        ttk.Label(frame, font=("Arial", 13, "bold"),
                  text=f"{responder.get('manufacturer', '')} {responder.get('model', '')}").pack(anchor="w")
        ttk.Label(frame, style="Muted.TLabel", wraplength=560, justify="left",
                  text=f"RDM manufacturer {manufacturer_id:04X} · model {model_id:04X} · personality "
                       f"{responder.get('personality', personality)} · {row.footprint} channels. Choose the profile "
                       "written from this fixture's manual for this personality.").pack(anchor="w", pady=(0, 6))
        same = [p for p in state["profiles"] if p["footprint"] == row.footprint and not p.get("preview_only")]
        listing = tk.Listbox(frame, height=8, width=70, exportselection=False)
        for profile in same:
            listing.insert("end", f"{profile['manufacturer']} {profile['model']} ({profile['footprint']} ch)")
        listing.pack(fill="both", expand=True)
        if not same:
            ttk.Label(frame, style="Muted.TLabel",
                      text=f"No {row.footprint}-channel profile in the library yet. Load the profile file.").pack(anchor="w")
        remember = tk.BooleanVar(value=True)
        ttk.Checkbutton(frame, variable=remember,
                        text="Use it automatically for every fixture reporting this RDM model and personality"
                        ).pack(anchor="w", pady=(6, 0))
        chosen = {"profile": None}

        def load_file():
            path = filedialog.askopenfilename(parent=dialog, filetypes=[("Pulse fixture profile", "*.json")])
            if not path:
                return
            try:
                if Path(path).stat().st_size > 256 * 1024:
                    raise ValueError("Fixture profile exceeds 256 KiB")
                chosen["profile"] = parse_profile(Path(path).read_text(encoding="utf-8"))
                use()
            except (OSError, ValueError, TypeError, KeyError) as exc:
                messagebox.showerror("Fixture profile", str(exc), parent=dialog)

        def use():
            profile = chosen["profile"]
            if profile is None:
                picked = listing.curselection()
                if not picked:
                    return
                profile = same[picked[0]]
            try:
                bound = profile_for_rdm(profile, responder)
            except ValueError as exc:
                messagebox.showerror("Fixture profile", str(exc), parent=dialog)
                chosen["profile"] = None
                return
            channels = "\n".join(f"  {offset:>3}  {name}" for name, offset in
                                 sorted(bound["channels"].items(), key=lambda item: item[1]))
            if not messagebox.askyesno(
                    "Use this profile",
                    f"{bound['manufacturer']} {bound['model']} · {bound['footprint']} channels\n\n{channels}\n\n"
                    "Use this profile for the selected fixtures? You will still confirm the mapping on the "
                    "fixtures before any physical control.", parent=dialog):
                chosen["profile"] = None
                return
            if remember.get():
                if not app.command_allowed("patch"):
                    return
                try:
                    save_profile(bound)
                except (OSError, ValueError) as exc:
                    messagebox.showerror("Save profile", f"Could not save to the profile library: {exc}",
                                         parent=dialog)
                    return
                reload_profiles()
            state["assigned"][row.rdm_key()] = bound
            dialog.destroy()
            refresh()

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(buttons, text="Use selected profile", style="Active.Compact.TButton",
                   command=use).pack(side="left", padx=(0, 4))
        ttk.Button(buttons, text="Load profile file…", style="Compact.TButton", command=load_file).pack(side="left")
        ttk.Button(buttons, text="Cancel", style="Compact.TButton", command=dialog.destroy).pack(side="right")

    def import_selected():
        rows = selected_rows()
        number = universe()
        if not rows or number is None:
            status.configure(text="Select ready fixtures and a universe.", foreground=WARN)
            return
        if not app.command_allowed("patch"):
            return
        if _physical_output_busy(app):
            status.configure(text="Disarm and disconnect physical output before changing the patch.",
                             foreground=BAD)
            return
        try:
            planned = plan_import(app.patch, state["rows"], [row.uid for row in rows], number, group_var.get())
        except ValueError as exc:
            status.configure(text=str(exc), foreground=BAD)
            return
        incoming = planned[0]
        lines = "\n".join(f"  {name}: universe {f.universe}, slots {f.address}–{f.address + f.footprint - 1}"
                          for name, f in list(incoming.items())[:10])
        more = f"\n  … and {len(incoming) - 10} more" if len(incoming) > 10 else ""
        if not messagebox.askyesno(
                "Import RDM fixtures",
                f"Add {len(incoming)} fixtures at their discovered addresses?\n\n{lines}{more}\n\n"
                "Blackout stays on. Physical control remains blocked until you confirm each fixture's "
                "channel mapping.", parent=window):
            return
        try:
            names = apply_import(app.patch, planned)
        except ValueError as exc:
            status.configure(text=str(exc), foreground=BAD)
            return
        _after_patch_change(app, names)
        refresh()
        status.configure(text=f"Imported {len(names)} fixtures. Next: confirm their channel mapping.",
                         foreground=GOOD)
        if messagebox.askyesno("Confirm channel mapping",
                               "Review and confirm the channel mapping of the imported fixtures now?",
                               parent=window):
            open_mapping_review(app, names)

    window.buttons = {}
    for label, command, style in (("Select all ready", select_ready, "Compact.TButton"),
                                  ("Choose profile for selection…", choose_profile, "Compact.TButton"),
                                  ("Refresh", lambda: (reload_profiles(), load_sources(), refresh()),
                                   "Compact.TButton"),
                                  ("Import selected into patch", import_selected, "Active.Compact.TButton")):
        window.buttons[label] = ttk.Button(actions, text=label, style=style, command=command)
        window.buttons[label].pack(side="left", padx=(0, 4))
    ttk.Button(actions, text="Close", style="Compact.TButton", command=window.destroy).pack(side="right")
    source_box.bind("<<ComboboxSelected>>", choose_source)
    universe_var.trace_add("write", lambda *_: refresh())
    reload_profiles()
    load_sources()
    refresh()
    window.rdm_import_state = state        # for automated verification
    window.table = table
    window.group_var, window.universe_var = group_var, universe_var
    return window


# ----- channel mapping confirmation --------------------------------------------
def open_mapping_review(app, focus=()):
    """Show each imported fixture's channel chart and record the operator's confirmation."""
    window = _window(app, "RDM channel mapping", "1100x620")
    body = ttk.Frame(window, padding=12)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="SETUP / PATCH", style="Section.TLabel").pack(anchor="w")
    ttk.Label(body, text="Confirm RDM channel mapping", font=("Arial", 18, "bold")).pack(anchor="w")
    ttk.Label(body, style="Muted.TLabel", wraplength=1040, justify="left",
              text="Check each fixture's channel chart against its manual and its display (mode, personality and "
                   "address). Installation Output refuses to arm while any imported fixture is unconfirmed, or "
                   "when its address, universe or channels change after confirmation.").pack(anchor="w", pady=(0, 8))
    panes = ttk.Frame(body)
    panes.pack(fill="both", expand=True)
    right = ttk.LabelFrame(panes, text="Channel chart", padding=8, width=340)
    right.pack(side="right", fill="y", padx=(8, 0))     # packed first so the chart keeps its width
    left = ttk.Frame(panes)
    left.pack(side="left", fill="both", expand=True)
    table = _table(left, (), 10)
    columns = (("uid", "RDM UID", 120), ("patch", "Univ.slot", 80), ("profile", "Profile", 150),
               ("mapping", "Mapping", 180))
    table.configure(columns=[key for key, _l, _w in columns])
    table.heading("#0", text="Fixture")
    table.column("#0", width=130)
    for key, label, width in columns:
        table.heading(key, text=label)
        table.column(key, width=width, anchor="w")
    for key, color in STATE_COLOR.items():
        table.tag_configure(key, foreground=color)
    chart_box = ttk.Frame(right)
    chart_box.pack(fill="both", expand=True)
    chart = ttk.Treeview(chart_box, columns=("offset", "slot"), show="tree headings", height=10,
                         style="Hw.Treeview")
    chart.heading("#0", text="Function")
    chart.column("#0", width=140, stretch=False)
    chart.heading("offset", text="Channel")
    chart.column("offset", width=70, anchor="e", stretch=False)
    chart.heading("slot", text="DMX slot")
    chart.column("slot", width=80, anchor="e", stretch=False)
    chart.tag_configure("channel", foreground="#e6edf8")
    chart_scroll = ttk.Scrollbar(chart_box, orient="vertical", command=chart.yview)
    chart.configure(yscrollcommand=chart_scroll.set)
    chart.pack(side="left", fill="both", expand=True)
    chart_scroll.pack(side="right", fill="y")
    chart_note = ttk.Label(right, style="Muted.TLabel", wraplength=310, justify="left")
    chart_note.pack(anchor="w", pady=(6, 0))
    summary = ttk.Label(body, style="Muted.TLabel")
    summary.pack(anchor="w", pady=(6, 0))
    actions = ttk.Frame(body)
    actions.pack(fill="x", pady=(6, 0))

    def refresh():
        selection = table.selection()
        table.delete(*table.get_children())
        records = rdm_records(app.patch)
        counts = {"confirmed": 0, "unconfirmed": 0, "changed": 0}
        for name in sorted(records, key=lambda n: (app.patch.fixtures[n].universe, app.patch.fixtures[n].address)):
            record, fixture = records[name], app.patch.fixtures[name]
            mapping = mapping_state(app.patch, name)
            counts[mapping] += 1
            profile = record.get("profile", {})
            detail = STATE_TEXT[mapping]
            if mapping == "confirmed":
                detail += f" · {record['confirmed']['by']}"
            table.insert("", "end", iid=name, text=name, tags=(mapping,),
                         values=(record["uid"], f"{fixture.universe}.{fixture.address:03d}",
                                 f"{profile.get('manufacturer', '')} {profile.get('model', '')}".strip(), detail))
        keep = [name for name in selection if table.exists(name)] or [name for name in focus if table.exists(name)]
        if keep:
            table.selection_set(keep)
        summary.configure(text=(f"{counts['confirmed']} confirmed · {counts['unconfirmed']} not confirmed · "
                                f"{counts['changed']} changed since confirmation" if records else
                                "No imported RDM fixtures in this show."))
        show_chart()

    def show_chart(_event=None):
        chart.delete(*chart.get_children())
        names = table.selection()
        if not names:
            chart_note.configure(text="Select a fixture to see its channels.")
            return
        fixture = app.patch.fixtures[names[0]]
        for function, offset in sorted(fixture.channels.items(), key=lambda item: item[1]):
            chart.insert("", "end", text=function, values=(offset, fixture.address + offset - 1), tags=("channel",))
        record = rdm_records(app.patch)[names[0]]
        reference = record.get("profile", {}).get("documentation", "")
        chart_note.configure(text=f"{names[0]} · {fixture.footprint} channels from slot {fixture.address}, "
                                  f"RDM personality {record['personality']}."
                                  + (f"\nReference: {reference}" if reference else ""))

    def confirm():
        names = list(table.selection())
        if not names:
            summary.configure(text="Select the fixtures you checked.")
            return
        if not app.command_allowed("hardware"):
            return
        operator = _operator(app)
        if not messagebox.askyesno(
                "Confirm channel mapping",
                f"Confirm the channel mapping of {len(names)} fixture{'s' if len(names) != 1 else ''}?\n\n"
                "Only confirm if you checked, for each one, that the fixture is in the personality shown, at the "
                "address shown, and that each listed channel controls the listed function according to its "
                f"manual.\n\nRecorded as: {operator or 'unknown operator'}", parent=window):
            return
        try:
            confirm_mapping(app.patch, names, operator, time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        except ValueError as exc:
            messagebox.showerror("Confirm channel mapping", str(exc), parent=window)
            return
        refresh()

    def revoke():
        names = list(table.selection())
        if names and app.command_allowed("patch"):
            revoke_mapping(app.patch, names)
            refresh()

    window.buttons = {}
    for label, command, style in (("Confirm mapping for selected…", confirm, "Active.Compact.TButton"),
                                  ("Mark selected not confirmed", revoke, "Compact.TButton")):
        window.buttons[label] = ttk.Button(actions, text=label, style=style, command=command)
        window.buttons[label].pack(side="left", padx=(0, 4))
    ttk.Button(actions, text="Close", style="Compact.TButton", command=window.destroy).pack(side="right")
    table.bind("<<TreeviewSelect>>", show_chart)
    refresh()
    window.refresh_mapping = refresh
    window.table, window.chart = table, chart
    return window
