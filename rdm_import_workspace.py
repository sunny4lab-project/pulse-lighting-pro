"""Import RDM-discovered fixtures into the patch, and confirm their channel mapping.

Opened from the Hardware Manager, the Patch workspace and the Fixtures page. Uses
the Hardware Manager's existing RDM results; it never sends RDM or DMX itself.
"""
import capacity
import json
import time
import tkinter as tk
import ui_kit
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from rdm_import import (READY, apply_import, confirm_mapping, identical_fixtures, mapping_state, plan_import,
                        rdm_records, remap_fixtures, responder_key, review, revoke_mapping)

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
    from fixture_catalog import load_catalog, suggestion, verified_profiles
    from profile_dialogs import channel_lines, open_fixture_report, open_profile_chooser, open_profile_editor
    from profile_library import profile_for_rdm, save_profile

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
    ttk.Spinbox(controls, from_=1, to=capacity.UNIVERSES, textvariable=universe_var, width=6,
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

    state = {"sources": {}, "rows": [], "assigned": {}, "profiles": [], "problems": [], "catalog": []}

    def reload_profiles():
        # Only your profiles are applied automatically; library profiles are suggestions.
        state["catalog"], state["problems"] = load_catalog()
        state["profiles"] = verified_profiles(state["catalog"])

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
        return value if capacity.valid_universe(value) else None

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
            summary.configure(text=capacity.universe_words() + ".")
            return
        try:
            rows = review(app.patch, device.rdm_responders, number, state["profiles"], state["assigned"])
        except ValueError as exc:
            summary.configure(text=str(exc))
            return
        state["rows"] = rows
        suggested = 0
        for row in rows:
            responder = row.responder
            row_status = row.status
            if row.profile:
                profile = f"{row.profile['manufacturer']} {row.profile['model']} · {row.match}"
            elif row.candidates:
                profile = f"{len(row.candidates)} matching"
            else:
                match = suggestion(state["catalog"], responder) if row.status == "Needs a verified profile" else None
                profile = f"Suggested: {match.entry.title} · {match.entry.mode}" if match else "—"
                if match:
                    suggested += 1
                    row_status = f"Suggestion ({match.summary}) · Choose profile…"
                elif row.status == "Needs a verified profile":
                    row_status = "No library match · Create custom profile…"
            table.insert("", "end", iid=row.uid, text=row.uid, tags=("ready" if row.ready else "blocked",),
                         values=(f"{responder.get('manufacturer', '')} {responder.get('model', '')}".strip(),
                                 f"{row.address:03d}" if type(row.address) is int else "—",
                                 row.footprint or "—", responder.get("personality", ""), profile, row_status))
        ready = sum(row.ready for row in rows)
        profile_needed = sum("profile" in row.status for row in rows)
        conflicts = sum(row.status.startswith("Overlaps") for row in rows)
        text = (f"{len(rows)} discovered · {ready} ready · {profile_needed} need a profile"
                + (f" ({suggested} with a library suggestion)" if suggested else "")
                + f" · {conflicts} address conflicts · {len(state['catalog'])} profiles available offline")
        if state["problems"]:
            text += f" · {len(state['problems'])} unreadable profile files"
        summary.configure(text=text)

    def selected_rows():
        chosen = set(table.selection())
        return [row for row in state["rows"] if row.uid in chosen]

    def select_ready():
        ready = [row.uid for row in state["rows"] if row.ready]
        if ready:
            table.selection_set(ready)
            status.configure(text=f"Selected the {len(ready)} ready fixture{'s' if len(ready) != 1 else ''}.",
                             foreground=GOOD)
        else:
            # Nothing is ready yet (usually: no profile): select everything so a profile can be chosen for all.
            table.selection_set([row.uid for row in state["rows"]])
            status.configure(text=f"None is ready yet, so all {len(state['rows'])} fixtures are selected. "
                                  "Choose or create a profile for them first.", foreground=WARN)

    def select_all(_event=None):
        table.selection_set(table.get_children())
        return "break"

    def target_row():
        rows = selected_rows()
        if not rows:
            status.configure(text="Select the fixtures first.", foreground=WARN)
            return None
        keys = {row.rdm_key() for row in rows}
        if None in keys or len(keys) != 1 or len({row.footprint for row in rows}) != 1:
            status.configure(text="Select fixtures of one RDM model and personality (the same kind of fixture).",
                             foreground=WARN)
            return None
        return rows[0]

    def apply_entry(row, entry, parent):
        """Bind a profile to the row's RDM identity, save it as yours, and use it for all identical fixtures."""
        try:
            bound = profile_for_rdm(entry.profile, row.responder)
        except ValueError as exc:
            messagebox.showerror("Fixture profile", str(exc), parent=parent)
            return False
        identical = [other for other in state["rows"] if other.rdm_key() == row.rdm_key()]
        origin = ("your profile library" if entry.origin == "yours" else
                  f"{entry.source}" + (f" ({entry.license})" if entry.license else ""))
        if not messagebox.askyesno(
                "Use this profile",
                f"{bound['manufacturer']} {bound['model']} · {bound['footprint']} channels\n\n"
                f"{channel_lines(bound)}\n\nSource: {origin}.\n\n"
                f"Use it for the {len(identical)} fixture{'s' if len(identical) != 1 else ''} reporting this RDM "
                "model and personality, and save it to your profile library so identical fixtures match it "
                "automatically? Check the channels against the fixture's manual; you will confirm the mapping on "
                "the fixtures before any physical output.", parent=parent):
            return False
        if not app.command_allowed("patch"):
            return False
        replaced = []
        try:
            save_profile(bound, replaced=replaced)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Save profile", f"Could not save to the profile library: {exc}", parent=parent)
            return False
        reload_profiles()
        state["assigned"][row.rdm_key()] = bound
        refresh()
        kept = (f" The profile it replaces was kept as superseded/{replaced[0].name}." if replaced else "")
        status.configure(text=f"{bound['manufacturer']} {bound['model']} applied to {len(identical)} identical "
                              f"fixture(s) and saved to your profile library.{kept}", foreground=GOOD)
        return True

    def open_editor(row, initial):
        return open_profile_editor(window, app, row.responder, lambda entry, dialog: apply_entry(row, entry, dialog),
                                   initial)

    def choose_profile():
        row = target_row()
        if row is not None:
            return open_profile_chooser(window, app, row.responder, state["catalog"],
                                        lambda entry, dialog: apply_entry(row, entry, dialog),
                                        lambda initial: open_editor(row, initial))

    def create_profile():
        row = target_row()
        if row is not None:
            return open_editor(row, None)

    def read_from_fixture():
        """Ask the fixture to describe its channels (read-only RDM GETs) and review the result."""
        row = target_row()
        entry = state["sources"].get(source_var.get())
        if row is None or entry is None:
            return None
        uid_value = row.responder.get("uid_value")
        if type(uid_value) is not int:
            status.configure(text="Discover again so Pulse has this fixture's RDM UID.", foreground=WARN)
            return None
        if _physical_output_busy(app):
            status.configure(text="Disarm physical output before querying fixtures.", foreground=BAD)
            return None
        if not app.command_allowed("hardware"):
            return None
        device = entry[0]
        manager.request_inspect(device.key, uid_value)
        def from_names(report):
            hints = [name["description"] for name in report["names"]]
            reference = (f"Channel names read from the fixture by RDM (SLOT_DESCRIPTION), UID {report['uid']}, "
                         f"software {report.get('software') or 'unknown'}; functions chosen by the operator")[:240]
            return open_profile_editor(window, app, row.responder,
                                       lambda entry, dialog: apply_entry(row, entry, dialog), None, hints, reference)

        return open_fixture_report(window, app, manager, device.key, row.responder,
                                   lambda profile: open_editor(row, profile), lambda: open_editor(row, None),
                                   from_names)

    def edit_profile():
        row = target_row()
        if row is None:
            return None
        current = row.profile
        if current is None:
            match = suggestion(state["catalog"], row.responder)
            current = match.entry.profile if match else None
        if current is None:
            status.configure(text="This fixture has no profile yet. Use Create custom profile… or choose one "
                                  "from the library.", foreground=WARN)
            return None
        return open_editor(row, current)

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
                                  ("Choose profile…", choose_profile, "Compact.TButton"),
                                  ("Read channels from fixture (RDM)…", read_from_fixture, "Compact.TButton"),
                                  ("Create custom profile…", create_profile, "Compact.TButton"),
                                  ("Edit profile…", edit_profile, "Compact.TButton"),
                                  ("Refresh", lambda: (reload_profiles(), load_sources(), refresh()),
                                   "Compact.TButton"),
                                  ("Import selected into patch", import_selected, "Active.Compact.TButton")):
        window.buttons[label] = ttk.Button(actions, text=label, style=style, command=command)
        window.buttons[label].pack(side="left", padx=(0, 4))
    ttk.Button(actions, text="Close", style="Compact.TButton", command=window.destroy).pack(side="right")
    source_box.bind("<<ComboboxSelected>>", choose_source)
    for sequence in ("<Command-a>", "<Control-a>"):
        try:
            table.bind(sequence, select_all)
        except tk.TclError:
            pass                                      # <Command-…> exists only on macOS
    universe_var.trace_add("write", lambda *_: refresh())
    reload_profiles()
    load_sources()
    refresh()
    window.rdm_import_state = state        # for automated verification
    window.table = table
    window.select_all = select_all
    window.group_var, window.universe_var = group_var, universe_var
    return window


# ----- channel mapping confirmation --------------------------------------------
def channel_output(function):
    """How Pulse treats a channel: driven by the programmer, or held at its reviewed safe value."""
    from commissioning import MANUAL_ATTRIBUTES
    if function in MANUAL_ATTRIBUTES:
        return "Controlled", "channel"
    if function == "Strobe":
        return "Only if reviewed", "channel"
    if function in ("PanFine", "TiltFine", "DimmerFine"):
        return "Controlled (fine)", "channel"
    return "Held at safe value", "held"


def range_text(entries):
    if not entries:
        return ""
    if len(entries) == 1 and entries[0][:2] == [0, 255]:
        return "0–255"
    return " · ".join(f"{low}–{high} {label}" for low, high, label in entries[:6]) + (" …" if len(entries) > 6 else "")


def open_mapping_review(app, focus=()):
    """Show each imported fixture's channel chart and record the operator's confirmation."""
    window = _window(app, "RDM channel mapping", "1300x800")
    body = ttk.Frame(window, padding=12)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="SETUP / PATCH", style="Section.TLabel").pack(anchor="w")
    ttk.Label(body, text="Confirm RDM channel mapping", font=("Arial", 18, "bold")).pack(anchor="w")
    ttk.Label(body, style="Muted.TLabel", wraplength=1040, justify="left",
              text="Check each fixture's channel chart against its manual and its display (mode, personality and "
                   "address). If a channel does something else on the fixture, use Correct channel mapping: the "
                   "correction applies to every identical fixture and keeps their addresses. Installation Output "
                   "refuses to arm while any imported fixture is unconfirmed, or when its address, universe or "
                   "channels change after confirmation. Channels held at their safe value (effects, macros, reset) "
                   "are never driven.").pack(anchor="w", pady=(0, 8))
    panes = ttk.Frame(body)
    panes.pack(fill="both", expand=True)
    right = ui_kit.Panel(panes, text="Channel chart", width=560)
    right.pack(side="right", fill="y", padx=(8, 0))     # packed first so the chart keeps its width
    left = ttk.Frame(panes)
    left.pack(side="left", fill="both", expand=True)
    table = _table(left, (), 10)
    columns = (("uid", "RDM UID", 120), ("patch", "Univ.slot", 80), ("profile", "Profile", 150),
               ("mapping", "Mapping", 180))
    table.configure(columns=[key for key, _l, _w in columns])
    table.heading("#0", text="Fixture")
    table.column("#0", width=190)
    for key, label, width in columns:
        table.heading(key, text=label)
        table.column(key, width=width, anchor="w")
    for key, color in STATE_COLOR.items():
        table.tag_configure(key, foreground=color)
    chart_box = ttk.Frame(right)
    chart_box.pack(fill="both", expand=True)
    chart = ttk.Treeview(chart_box, columns=("offset", "slot", "output", "values"), show="tree headings",
                         height=19, style="Hw.Treeview")
    chart.heading("#0", text="Function")
    chart.column("#0", width=130, stretch=False)
    chart.heading("offset", text="Ch")
    chart.column("offset", width=34, anchor="e", stretch=False)
    chart.heading("slot", text="Slot")
    chart.column("slot", width=44, anchor="e", stretch=False)
    chart.heading("output", text="Pulse output")
    chart.column("output", width=135, stretch=False)
    chart.heading("values", text="Documented values")
    chart.column("values", width=180)
    chart.tag_configure("channel", foreground="#e6edf8")
    chart.tag_configure("held", foreground=MUTED)
    chart_scroll = ttk.Scrollbar(chart_box, orient="vertical", command=chart.yview)
    chart.configure(yscrollcommand=chart_scroll.set)
    chart.pack(side="left", fill="both", expand=True)
    chart_scroll.pack(side="right", fill="y")
    chart_note = ttk.Label(right, style="Muted.TLabel", wraplength=540, justify="left")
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
        record = rdm_records(app.patch)[names[0]]
        for function, offset in sorted(fixture.channels.items(), key=lambda item: item[1]):
            output, tag = channel_output(function)
            chart.insert("", "end", text=function, tags=(tag,),
                         values=(offset or "–", fixture.address + offset - 1 if offset else "calculated", output,
                                 range_text((record.get("ranges") or {}).get(str(offset)))))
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

    def correct():
        """Correct the channel chart of the selected fixture and every identical fixture."""
        from profile_dialogs import open_profile_editor
        names = list(table.selection())
        if not names:
            summary.configure(text="Select the fixture whose channels you checked.")
            return None
        if _physical_output_busy(app):
            messagebox.showerror("Correct channel mapping", "Disarm physical output before changing a channel "
                                 "mapping.", parent=window)
            return None
        name = names[0]
        fixture, record = app.patch.fixtures[name], rdm_records(app.patch)[name]
        initial = dict(record.get("profile", {}), channels=dict(fixture.channels), footprint=fixture.footprint)
        if record.get("ranges"):
            initial["ranges"] = record["ranges"]
        responder = {"manufacturer_id": record["manufacturer_id"], "model_id": record["model_id"],
                     "personality": record["personality"], "personality_index": record["personality"],
                     "footprint": fixture.footprint,
                     "manufacturer": initial.get("manufacturer", ""), "model": initial.get("model", "")}

        def save(entry, dialog):
            targets = identical_fixtures(app.patch, name)
            changed = [(channel, offset) for channel, offset in sorted(entry.profile["channels"].items(),
                                                                       key=lambda item: item[1])
                       if fixture.channels.get(channel) != offset]
            lines = "\n".join(f"  ch {offset:>3}  {channel}" for channel, offset in changed[:12]) or "  (no change)"
            if not messagebox.askyesno(
                    "Correct channel mapping",
                    f"Apply this channel chart to {len(targets)} fixture{'s' if len(targets) != 1 else ''} reporting "
                    f"the same RDM model and personality?\n\nChanged channels:\n{lines}\n\nUniverses and "
                    "addresses stay as patched. Levels return to zero, blackout is engaged, and each mapping and "
                    "the Installation Output review must be confirmed again. The chart is saved to your profile "
                    "library for future imports of this model.", parent=dialog):
                return False
            if not app.command_allowed("patch"):
                return False
            try:
                from profile_library import profile_for_rdm, save_profile
                bound = profile_for_rdm(entry.profile, responder)
                remap_fixtures(app.patch, targets, bound)
            except ValueError as exc:
                messagebox.showerror("Correct channel mapping", str(exc), parent=dialog)
                return False
            replaced = []
            try:
                save_profile(bound, replaced=replaced)
            except (OSError, ValueError) as exc:
                messagebox.showwarning("Correct channel mapping", f"Applied to the patch, but not saved to the "
                                       f"profile library: {exc}", parent=dialog)
            _after_patch_change(app, [])
            table.selection_set([target for target in targets if table.exists(target)])
            refresh()
            kept = (f" The previous library profile was kept as superseded/{replaced[0].name}." if replaced else "")
            summary.configure(text=f"Channel chart corrected on {len(targets)} fixture(s). Confirm the mapping "
                                   f"again, then review Installation Output.{kept}")
            return True

        return open_profile_editor(window, app, responder, save, initial)

    window.buttons = {}
    for label, command, style in (("Confirm mapping for selected…", confirm, "Active.Compact.TButton"),
                                  ("Correct channel mapping…", correct, "Compact.TButton"),
                                  ("Mark selected not confirmed", revoke, "Compact.TButton")):
        window.buttons[label] = ttk.Button(actions, text=label, style=style, command=command)
        window.buttons[label].pack(side="left", padx=(0, 4))
    ttk.Button(actions, text="Close", style="Compact.TButton", command=window.destroy).pack(side="right")
    table.bind("<<TreeviewSelect>>", show_chart)
    refresh()
    window.refresh_mapping = refresh
    window.table, window.chart = table, chart
    return window
