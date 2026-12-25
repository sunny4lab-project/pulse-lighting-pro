"""Choose, import, create and edit fixture profiles for discovered RDM fixtures.

Used by the RDM import window. A chosen profile is bound to the fixture's RDM
manufacturer, model and personality and saved to the operator's profile library,
so it is applied automatically to every identical fixture from then on.
"""
import tkinter as tk
import ui_kit
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from fixture_catalog import Entry, entry_from_item, rank, search

GOOD, WARN, MUTED, BAD = "#3ddc97", "#f5b84b", "#8b9bb4", "#ff6b6b"
FUNCTION_CHOICES = ("Dimmer", "DimmerFine", "Pan", "PanFine", "Tilt", "TiltFine", "MovementSpeed", "Red", "Green",
                    "Blue", "White", "Amber", "UV", "Cyan", "Magenta", "Yellow", "Lime", "Emitter Warm white", "Emitter Cool white",
                    "Emitter Indigo", "ColorWheel",
                    "Color macro", "Strobe", "Shutter", "Zoom", "Focus", "Gobo", "GoboRotation", "Prism",
                    "Auto program", "Program speed", "Sound control", "Reset", "Control", "No function")
from profile_library import REPEATABLE, collect_profile  # noqa: E402  (re-exported for the editor)


def evidence_text(responder):
    ids = [f"RDM manufacturer {responder['manufacturer_id']:04X}" if type(responder.get("manufacturer_id")) is int
           else None,
           f"model {responder['model_id']:04X}" if type(responder.get("model_id")) is int else None,
           f"personality {responder.get('personality', '')}" if responder.get("personality") else None,
           f"{responder.get('footprint')} channels" if responder.get("footprint") else None]
    return " · ".join(part for part in ids if part)


def channel_lines(profile):
    return "\n".join(f"  {offset:>3}  {name}" for name, offset in
                     sorted(profile["channels"].items(), key=lambda item: item[1]))


def _dialog_scale(window):
    """Pixels per design pixel: the dialogs were laid out at 96 DPI (Tk scaling 1.333)."""
    try:
        return max(1.0, float(window.tk.call("tk", "scaling")) / 1.333)
    except (tk.TclError, ValueError):
        return 1.0


def _fit_dialog(dialog, parent, width, height):
    """Size a dialog for the display's DPI, kept inside the work area and centred on it."""
    from window_layout import work_area
    scale = _dialog_scale(dialog)
    try:
        left, top, right, bottom = work_area(parent.winfo_toplevel())
    except Exception:                               # pragma: no cover - platform query failed
        left, top, right, bottom = 0, 0, dialog.winfo_screenwidth(), dialog.winfo_screenheight() - 48
    w = min(int(width * scale), right - left - 24)
    h = min(int(height * scale), bottom - top - 24)
    dialog.geometry(f"{w}x{h}+{left + max(0, (right - left - w) // 2)}+{top + max(0, (bottom - top - h) // 2)}")
    return scale


def _scrolled_tree(parent, columns, height, scale=1.0):
    box = ttk.Frame(parent)
    tree = ttk.Treeview(box, columns=[key for key, _label, _width in columns], show="headings", height=height,
                        style="Hw.Treeview", selectmode="browse")
    scroll = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    for key, label, width in columns:
        tree.heading(key, text=label)
        tree.column(key, width=int(width * scale), anchor="w", stretch=key in ("model", "mode", "function"))
    tree.tag_configure("row", foreground="#e6edf8")
    tree.tag_configure("evidence", foreground=GOOD)
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    return box, tree


# ----- chooser -------------------------------------------------------------------------
def open_profile_library(parent, app):
    """Browse the offline profile library without a fixture: search, inspect channels, import files.

    Imported definitions (OFL, GDTF, QLC+, Lightkey) can be saved to your profiles. Nothing is patched
    and no output is sent from here.
    """
    from fixture_catalog import load_catalog

    entries, problems = load_catalog()
    dialog = open_profile_chooser(parent, app, {"manufacturer": "Fixture profile library", "footprint": None},
                                  entries, None, None)
    if problems:
        dialog.status.configure(text=f"{len(problems)} profile file(s) could not be read: "
                                     + "; ".join(problems[:3]), foreground=WARN)
    return dialog


def open_profile_chooser(parent, app, responder, entries, on_use, on_create):
    """Search the offline library, your profiles and imported files; hand the chosen entry to on_use.

    Without a footprint (on_use None) the chooser only browses: it lists every mode and offers
    "Save to your profiles" for imported definitions.
    """
    from fixture_formats import ProfileFormatError, read_profile_file

    footprint = responder.get("footprint")
    browsing = footprint is None
    dialog = tk.Toplevel(parent)
    dialog.title("Fixture profile library" if browsing else "Choose a fixture profile")
    scale = _fit_dialog(dialog, parent, 1180, 660)
    dialog.minsize(900, 520)
    dialog.transient(parent)
    frame = ttk.Frame(dialog, padding=12)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, font=("Arial", 15, "bold"),
              text=f"{responder.get('manufacturer', '')} {responder.get('model', '')}".strip()).pack(anchor="w")
    ttk.Label(frame, style="Muted.TLabel", text=evidence_text(responder)).pack(anchor="w")
    ttk.Label(frame, style="Muted.TLabel", wraplength=1100, justify="left",
              text="Search the offline library, your profiles and imported files. Library profiles come from Open "
                   "Fixture Library and QLC+ as their authors published them; check one against your fixture's "
                   "manual before patching with it." if browsing else
                   "Best matches come first: RDM manufacturer and model, personality, names, and always the same "
                   "channel count. Library profiles come from Open Fixture Library and QLC+ as their authors "
                   "published them; check the chosen one against your fixture's manual.").pack(anchor="w",
                                                                                             pady=(2, 8))
    bar = ttk.Frame(frame)
    bar.pack(fill="x")
    ttk.Label(bar, text="Search", style="Muted.TLabel").pack(side="left")
    query = tk.StringVar()
    ttk.Entry(bar, textvariable=query, width=40).pack(side="left", padx=(4, 10))
    same_size = tk.BooleanVar(value=not browsing)
    if not browsing:
        ttk.Checkbutton(bar, variable=same_size, text=f"Only {footprint}-channel modes").pack(side="left")
    count = ttk.Label(frame, style="Muted.TLabel", wraplength=1100, justify="left")
    count.pack(anchor="w", pady=(4, 0))

    body = ttk.Frame(frame)
    body.pack(fill="both", expand=True, pady=(6, 0))
    chart_frame = ui_kit.Panel(body, text="Channels", width=320)
    chart_frame.pack(side="right", fill="y", padx=(8, 0))
    left = ttk.Frame(body)
    left.pack(side="left", fill="both", expand=True)
    box, tree = _scrolled_tree(left, (("match", "Match", 150), ("maker", "Manufacturer", 120),
                                      ("model", "Model", 180), ("mode", "Mode", 140), ("channels", "Ch", 36),
                                      ("kind", "Type", 64), ("source", "Source", 140)), 11, scale)
    if browsing:                                    # nothing to match against without a fixture
        tree.configure(displaycolumns=("maker", "model", "mode", "channels", "kind", "source"))
    box.pack(fill="both", expand=True)
    chart_box, chart = _scrolled_tree(chart_frame, (("offset", "Ch", 40), ("function", "Function", 220)), 11,
                                      scale)
    chart_box.pack(fill="both", expand=True)
    note = ttk.Label(chart_frame, style="Muted.TLabel", wraplength=int(280 * scale), justify="left")
    note.pack(anchor="w", pady=(6, 0))
    status = ttk.Label(frame, style="Muted.TLabel", wraplength=int(1100 * scale), justify="left")
    status.pack(side="bottom", anchor="w", fill="x", pady=(6, 0), before=body)   # never clipped by the list

    state = {"entries": list(entries), "shown": {}, "files": []}

    def populate(*_):
        tree.delete(*tree.get_children())
        state["shown"] = {}
        pool = state["files"] + state["entries"]
        text = query.get().strip()
        size = footprint if same_size.get() else None
        if not text and size is not None:
            # Only real evidence (RDM identity, names, a patch in an imported show) is shown and highlighted.
            listed = [(match.entry, match.summary if match.evidence else "")
                      for match in rank(pool, responder, limit=400)]
        else:
            listed = [(entry, "") for entry in search(pool, text, footprint=size)]
        for index, (entry, why) in enumerate(listed):
            iid = f"e{index}"
            state["shown"][iid] = entry
            origin = {"yours": "Your profiles", "file": "Imported file", "example": "Pulse examples"}.get(
                entry.origin, entry.source)
            tree.insert("", "end", iid=iid, tags=("evidence" if why else "row",), values=(why or ("—" if entry.footprint == footprint or browsing else
                                                             f"{entry.footprint} channels"),
                                                    entry.profile["manufacturer"], entry.profile["model"],
                                                    entry.mode, entry.footprint, entry.kind, origin))
        evidence = any(why for _entry, why in listed)
        if not listed:
            count.configure(text=("No profile in the library or your files has this channel count. Import the "
                                  "manufacturer's file or create a custom profile from the manual."
                                  if size and not text else "Nothing matches the search."), foreground=WARN)
        elif not evidence and not text and size is not None:
            count.configure(text=f"No profile matches this fixture's manufacturer or RDM identity. These {len(listed)} "
                                 f"are other {footprint}-channel fixtures: use one only if it is this fixture's "
                                 "documented layout, otherwise create a custom profile.", foreground=WARN)
        elif browsing and not text and len(listed) < len(pool):
            count.configure(text=f"First {len(listed)} of {len(pool)} modes shown. Search by manufacturer, model or "
                                 "mode to find the rest.", foreground=MUTED)
        else:
            count.configure(text=f"{len(listed)} shown", foreground=MUTED)
        children = tree.get_children()
        if children and (evidence or text or (browsing and state["files"])):
            tree.selection_set(children[0])           # never preselect an unrelated fixture
        show()

    def selected():
        chosen = tree.selection()
        return state["shown"].get(chosen[0]) if chosen else None

    def show(_event=None):
        chart.delete(*chart.get_children())
        entry = selected()
        if entry is None:
            note.configure(text="")
            return
        for name, offset in sorted(entry.profile["channels"].items(), key=lambda item: item[1]):
            chart.insert("", "end", values=(offset or "–", name if offset else f"{name} (Pulse dims the colours)"), tags=("row",))
        license_text = f" · {entry.license}" if entry.license else ""
        note.configure(text=f"{entry.source or entry.origin}{license_text}\n{entry.profile.get('documentation', '')}")

    def use():
        entry = selected()
        if entry is None:
            return
        if entry.footprint != footprint:
            status.configure(text=f"This mode has {entry.footprint} channels; the fixture reports {footprint}.",
                             foreground=WARN)
            return
        if on_use(entry, dialog):
            dialog.destroy()

    def edit_copy():
        entry = selected()
        if entry is not None:
            dialog.destroy()
            on_create(entry.profile if entry.footprint == footprint else None)

    def import_file():
        path = filedialog.askopenfilename(parent=dialog, title="Import a fixture definition or show", filetypes=[
            ("Fixture definitions and shows", "*.json *.gdtf *.qxf *.lightkeyproj *.lightkeyfxt"),
            ("Open Fixture Library or Pulse", "*.json"), ("GDTF", "*.gdtf"), ("QLC+", "*.qxf"),
            ("Lightkey project or profile", "*.lightkeyproj *.lightkeyfxt")])
        if not path:
            return
        try:
            items, skipped = read_profile_file(path)
        except (OSError, ValueError, ProfileFormatError) as exc:
            messagebox.showerror("Import fixture definition", str(exc), parent=dialog)
            return
        imported = []
        for item in items:
            try:
                entry = entry_from_item(item, "file")
            except ValueError:
                continue
            imported.append(entry)
        state["files"] = imported + state["files"]
        fitting = [entry for entry in imported if entry.footprint == footprint]
        query.set("")
        same_size.set(True)
        populate()
        modes = ", ".join(f"{entry.mode} ({entry.footprint} ch)" for entry in imported[:8]) or "none"
        if browsing:
            status.configure(foreground=GOOD if imported else WARN, text=(
                f"Imported {len(imported)} mode{'s' if len(imported) != 1 else ''} from {Path(path).name}: {modes}. "
                "Select one and choose Save to your profiles to keep it."
                + (f" {len(skipped)} mode(s) could not be used: " + "; ".join(f"{name} ({why})" for name, why in
                                                                            skipped[:4]) if skipped else "")))
            return
        status.configure(foreground=GOOD if fitting else WARN, text=(
            f"Imported {len(imported)} mode{'s' if len(imported) != 1 else ''}: {modes}."
            + (f" {len(skipped)} mode(s) could not be used: " + "; ".join(f"{name} ({why})" for name, why in
                                                                        skipped[:4]) if skipped else "")
            + ("" if fitting else f" None has {footprint} channels; set the fixture to the matching mode or "
                                  "choose another file.")))

    def create():
        dialog.destroy()
        on_create(None)

    def keep():
        """Browse mode: save the selected imported definition to your profiles."""
        from profile_library import save_profile
        entry = selected()
        if entry is None:
            status.configure(text="Select a profile first.", foreground=WARN)
            return
        if entry.origin != "file":
            status.configure(text="This profile is already in the library; import a file to add a new one.",
                             foreground=MUTED)
            return
        allowed = getattr(app, "command_allowed", None)
        if allowed is not None and not allowed("patch"):
            return
        replaced = []
        try:
            target = save_profile(entry.profile, replaced=replaced)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            status.configure(text=f"Could not save this profile: {exc}", foreground=BAD)
            return
        note = (f" The previous profile of that name was kept as superseded/{replaced[0].name}."
                if replaced else "")
        status.configure(text=f"Saved {entry.profile['manufacturer']} {entry.profile['model']} "
                              f"({entry.mode}, {entry.footprint} ch) to your profiles as {target.name}.{note}",
                         foreground=WARN if replaced else GOOD)

    buttons = ttk.Frame(frame)
    buttons.pack(side="bottom", fill="x", pady=(8, 0), before=status)
    dialog.buttons = {}
    def identify():
        dialog.destroy()
        app.select_workspace("Fixture Intelligence", "Fixtures")

    actions = ((("Save to your profiles", keep, "Active.Compact.TButton"),
                ("Import file (OFL · GDTF · QLC+ · Lightkey)…", import_file, "Compact.TButton"),
                *((("Identify a fixture…", identify, "Compact.TButton"),)
                  if hasattr(app, "select_workspace") else ())) if browsing else
               (("Use for all identical fixtures", use, "Active.Compact.TButton"),
                ("Edit a copy…", edit_copy, "Compact.TButton"),
                ("Import file (OFL · GDTF · QLC+ · Lightkey)…", import_file, "Compact.TButton"),
                ("Create custom profile…", create, "Compact.TButton")))
    for label, command, style in actions:
        dialog.buttons[label] = ttk.Button(buttons, text=label, style=style, command=command)
        dialog.buttons[label].pack(side="left", padx=(0, 4))
    ttk.Button(buttons, text="Close" if browsing else "Cancel", style="Compact.TButton",
               command=dialog.destroy).pack(side="right")
    tree.bind("<<TreeviewSelect>>", show)
    if not browsing:
        tree.bind("<Double-1>", lambda _event: use())
    query.trace_add("write", populate)
    same_size.trace_add("write", populate)
    populate()
    dialog.tree, dialog.state, dialog.query, dialog.same_size = tree, state, query, same_size
    dialog.status, dialog.import_file = status, import_file
    return dialog


# ----- editor -------------------------------------------------------------------------------
def open_profile_editor(parent, app, responder, on_save, initial=None, hints=None, reference=""):
    """Create a profile from the manual, or edit a copy of an existing one.

    hints: the fixture's own channel names (RDM SLOT_DESCRIPTION), shown beside each channel.
    They never fill in a function; the operator chooses.
    """
    footprint = responder.get("footprint")
    dialog = tk.Toplevel(parent)
    dialog.title("Edit fixture profile" if initial else "Create custom profile")
    _fit_dialog(dialog, parent, 760, 700)
    dialog.minsize(640, 520)
    dialog.transient(parent)
    frame = ttk.Frame(dialog, padding=12)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, font=("Arial", 15, "bold"),
              text="Edit fixture profile" if initial else "Create custom profile").pack(anchor="w")
    ttk.Label(frame, style="Muted.TLabel", text=evidence_text(responder)).pack(anchor="w")
    ttk.Label(frame, style="Muted.TLabel", wraplength=720, justify="left",
              text="Enter each channel exactly as the manufacturer's DMX chart lists it for this mode. Choose a "
                   "standard function or type the manual's name. Pulse controls only the standard functions; "
                   "every other channel stays at its reviewed safe value.").pack(anchor="w", pady=(2, 8))
    fields = ttk.Frame(frame)
    fields.pack(fill="x")
    values = {}
    documentation = (initial or {}).get("documentation", "")
    for row, (key, label, default) in enumerate((
            ("manufacturer", "Manufacturer", (initial or {}).get("manufacturer") or responder.get("manufacturer", "")),
            ("model", "Model", (initial or {}).get("model") or responder.get("model", "")),
            ("mode", "Mode / personality", f"Personality {responder.get('personality', '')} "
                                           f"({footprint} channels)".replace("Personality  ", "")),
            ("reference", "Manual or chart reference", documentation if initial else reference))):
        ttk.Label(fields, text=label, style="Muted.TLabel").grid(row=row, column=0, sticky="w", pady=2)
        values[key] = tk.StringVar(value=default)
        ttk.Entry(fields, textvariable=values[key], width=60).grid(row=row, column=1, sticky="ew", padx=(8, 0))
    fields.columnconfigure(1, weight=1)

    grid_frame = ui_kit.Panel(frame, text=f"{footprint} DMX channels")
    grid_frame.pack(fill="both", expand=True, pady=(8, 0))
    canvas = tk.Canvas(grid_frame, highlightthickness=0, background="#0b1118")
    scroll = ttk.Scrollbar(grid_frame, orient="vertical", command=canvas.yview)
    inner = ttk.Frame(canvas)
    inner.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.create_window((0, 0), window=inner, anchor="nw")
    canvas.configure(yscrollcommand=scroll.set)
    canvas.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    by_offset = {offset: name for name, offset in ((initial or {}).get("channels") or {}).items() if offset}
    functions = []
    for offset in range(1, footprint + 1):
        ttk.Label(inner, text=f"Channel {offset}", width=11).grid(row=offset, column=0, sticky="w", pady=1)
        variable = tk.StringVar(value=_display_name(by_offset.get(offset, "")))
        ttk.Combobox(inner, textvariable=variable, values=FUNCTION_CHOICES, width=34).grid(
            row=offset, column=1, sticky="w", padx=(6, 0), pady=1)
        if hints is not None:
            text = hints[offset - 1] if offset - 1 < len(hints) else ""
            ttk.Label(inner, text=f"Fixture: {text}" if text else "Fixture: (no name)",
                      style="Muted.TLabel").grid(row=offset, column=2, sticky="w", padx=(10, 0))
        functions.append(variable)
    status = ttk.Label(frame, foreground=WARN, wraplength=720, justify="left")
    status.pack(anchor="w", pady=(6, 0))

    def save():
        try:
            profile = collect_profile(values["manufacturer"].get(), values["model"].get(), values["mode"].get(),
                                      values["reference"].get(), [variable.get() for variable in functions])
        except ValueError as exc:
            status.configure(text=str(exc))
            return
        # Documented ranges stay only on channels whose function the operator left unchanged:
        # they describe the source chart, not a function the operator assigned elsewhere.
        kept = {str(offset): entries for offset, entries in ((initial or {}).get("ranges") or {}).items()
                if by_offset.get(int(offset)) and
                next((name for name, at in profile["channels"].items() if at == int(offset)), None)
                == by_offset[int(offset)]}
        if kept:
            profile = dict(profile, ranges=kept)
        entry = Entry(profile, "yours", values["mode"].get().strip(), "Your profile", "",
                      "moving" if {"Pan", "Tilt"} & set(profile["channels"]) else "static")
        if on_save(entry, dialog):
            dialog.destroy()

    buttons = ttk.Frame(frame)
    buttons.pack(fill="x", pady=(8, 0))
    dialog.save_button = ttk.Button(buttons, text="Save and use for all identical fixtures",
                                    style="Active.Compact.TButton", command=save)
    dialog.save_button.pack(side="left")
    ttk.Button(buttons, text="Cancel", style="Compact.TButton", command=dialog.destroy).pack(side="right")
    dialog.values, dialog.functions, dialog.status = values, functions, status
    dialog.hints = list(hints or [])
    return dialog


def _display_name(name):
    """Show numbered placeholders ('No function (ch 7)') as the plain choice."""
    for plain in REPEATABLE:
        if name.startswith(f"{plain} (ch "):
            return plain
    return name


# ----- what the fixture reports over RDM -------------------------------------------------
def open_fixture_report(parent, app, manager, device_key, responder, on_review, on_manual, on_names=None):
    """Show the read-only RDM channel report for one fixture; offer it as a profile when complete."""
    uid = responder.get("uid", "")
    dialog = tk.Toplevel(parent)
    dialog.title("Channels reported by the fixture")
    _fit_dialog(dialog, parent, 1100, 700)
    dialog.minsize(860, 560)
    dialog.transient(parent)
    frame = ttk.Frame(dialog, padding=12)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, font=("Arial", 15, "bold"),
              text=f"{responder.get('manufacturer', '')} {responder.get('model', '')} · {uid}".strip()).pack(anchor="w")
    ttk.Label(frame, style="Muted.TLabel", text=evidence_text(responder)
              + " · read-only RDM GET requests; nothing on the fixture changes and no DMX levels are sent").pack(
        anchor="w")
    verdict = ttk.Label(frame, font=("Arial", 12, "bold"), wraplength=1060, justify="left")
    verdict.pack(anchor="w", pady=(8, 2))
    facts = ttk.Label(frame, style="Muted.TLabel", wraplength=1060, justify="left")
    facts.pack(anchor="w")
    top = ttk.Frame(frame)
    top.pack(fill="x", pady=(6, 0))
    box, parameters = _scrolled_tree(top, (("name", "RDM parameter", 260), ("result", "Result", 560)), 7)
    box.pack(fill="x")
    ttk.Label(frame, text="Channels the fixture reports (SLOT_INFO)", style="Section.TLabel").pack(anchor="w",
                                                                                                    pady=(8, 0))
    box, slots = _scrolled_tree(frame, (("channel", "Ch", 40), ("type", "Slot type", 110),
                                         ("label", "Slot label (E1.20)", 230), ("description", "Description", 230),
                                         ("default", "Default", 70), ("function", "Pulse function", 150)), 10)
    box.pack(fill="both", expand=True)
    ttk.Label(frame, text="Raw RDM parameter data (hex)", style="Section.TLabel").pack(anchor="w", pady=(6, 0))
    raw = tk.Text(frame, height=5, wrap="none", background="#0b1118", foreground="#c9d4e3",
                  font=("Menlo", 9), relief="flat")
    raw.pack(fill="x")
    buttons = ttk.Frame(frame)
    buttons.pack(fill="x", pady=(8, 0))
    dialog.state = {"report": None}
    dialog.raw = raw

    def review():
        report = dialog.state["report"]
        if report and report.get("complete"):
            dialog.destroy()
            on_review(report["profile"])

    def manual():
        dialog.destroy()
        on_manual()

    def from_names():
        report = dialog.state["report"]
        if report and report.get("names") and on_names is not None:
            dialog.destroy()
            on_names(report)

    dialog.buttons = {}
    for label, command, style in (("Review and save as profile…", review, "Active.Compact.TButton"),
                                  ("Create profile from the fixture's channel names…", from_names,
                                   "Active.Compact.TButton"),
                                  ("Create custom profile from the manual…", manual, "Compact.TButton")):
        dialog.buttons[label] = ttk.Button(buttons, text=label, style=style, command=command)
        dialog.buttons[label].pack(side="left", padx=(0, 4))
    ttk.Button(buttons, text="Close", style="Compact.TButton", command=dialog.destroy).pack(side="right")
    dialog.buttons["Review and save as profile…"].state(["disabled"])
    dialog.buttons["Create profile from the fixture's channel names…"].state(["disabled"])

    def show(report):
        dialog.state["report"] = report
        parameters.delete(*parameters.get_children())
        slots.delete(*slots.get_children())
        if report.get("state") == "failed":
            verdict.configure(text=f"Could not read the fixture: {report.get('error')}", foreground=WARN)
            return
        for name, result in report["parameters"].items():
            parameters.insert("", "end", values=(name, result),
                              tags=("evidence" if result == "Supported" else "row",))
        raw.configure(state="normal")
        raw.delete("1.0", "end")
        for item in report.get("raw", []):
            request = f" [{item['request']}]" if item["request"] else ""
            raw.insert("end", f"{item['parameter']}{request}: {item['result']}"
                              + (f" · data {item['data']}" if item["data"] else "") + "\n")
        raw.configure(state="disabled")
        usable = report.get("named", 0) > 0
        for name in ([] if report["slots"] else report.get("names", [])):
            slots.insert("", "end", tags=("row",), values=(
                name["channel"], "—", "not reported (no SLOT_INFO)",
                name["description"] or f"(no usable name: {name.get('note', 'no reply')})", "—",
                "choose in the editor" if usable else "—"))
        for slot in report["slots"]:
            slots.insert("", "end", tags=("evidence" if slot["function"] else "row",), values=(
                slot["channel"], slot["type"], f"{slot['label']} ({slot['label_id']})", slot["description"],
                "—" if slot["default"] is None else slot["default"], slot["function"] or "— (kept at safe value)"))
        details = []
        if report.get("model_description"):
            details.append(f"Model description: {report['model_description']}")
        if report.get("personalities"):
            details.append("Personalities: " + "; ".join(
                f"{p['index']}: {p['description'] or 'no description'} ({p['slots']} ch)"
                + (" — active" if p["active"] else "") for p in report["personalities"]))
        if report.get("product_details"):
            details.append("Product details: " + ", ".join(report["product_details"]))
        if report.get("supported") is not None:
            details.append(f"SUPPORTED_PARAMETERS lists {len(report['supported'])} optional parameters: "
                           + ", ".join(report["supported"][:24]) + (" …" if len(report["supported"]) > 24 else ""))
        facts.configure(text="\n".join(details))
        if report.get("complete"):
            verdict.configure(foreground=GOOD, text=(
                f"The fixture describes all {report['footprint']} channels. Review the profile built from its "
                "own SLOT_INFO and save it for all identical fixtures."))
            dialog.buttons["Review and save as profile…"].state(["!disabled"])
        elif report.get("names") and not usable:
            verdict.configure(foreground=WARN, text=(
                f"The fixture answers SLOT_DESCRIPTION for {len(report['names'])} channels, but none of the answers "
                "contains a usable name (the raw data is shown below), and it does not declare channel functions "
                "(no SLOT_INFO). Its channels cannot be identified over RDM: create the profile from the "
                "manufacturer's DMX chart."))
        elif report.get("names"):
            named = report.get("named", 0)
            verdict.configure(foreground=WARN, text=(
                f"The fixture names {named} of its {report['footprint']} channels (SLOT_DESCRIPTION) but does not "
                "declare their functions (SLOT_INFO is not supported), so Pulse will not decide them. Use "
                "'Create profile from the fixture's channel names' and choose a function for each channel, "
                "with the fixture's own name shown beside it."))
            dialog.buttons["Create profile from the fixture's channel names…"].state(["!disabled"])
        else:
            verdict.configure(foreground=WARN, text=(
                "The fixture does not report enough to build a profile. " + " ".join(report.get("problems", []))
                + " Create the profile from the manufacturer's DMX chart instead."))
            if report.get("supported") is not None:
                unsupported = [name for name, result in report["parameters"].items() if result != "Supported"]
                facts.configure(text=facts.cget("text") + "\nNot available from this fixture: " + ", ".join(unsupported))

    def poll():
        if not dialog.winfo_exists():
            return
        _version, devices, _assignments, _error = manager.snapshot()
        device = next((d for d in devices if d.key == device_key), None)
        report = (device.rdm_details.get(uid) if device is not None else None) or {"state": "reading"}
        if report.get("state") == "reading":
            verdict.configure(text="Reading the fixture over RDM…", foreground=MUTED)
            dialog.after(300, poll)
            return
        show(report)

    poll()
    dialog.show = show
    return dialog
