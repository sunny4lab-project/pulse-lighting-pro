"""Propose a fixture's safe frame from documented evidence, and let the operator review it.

The safe frame is what Installation Output transmits while armed in blackout: every slot of
every fixture. Pulse never assumes a channel is safe at zero. A slot is prefilled only from:

* the Installation Output rule that intensity (Dimmer, DimmerFine) is 0;
* a default (home) value the fixture definition declares (OFL defaultValue, GDTF Default,
  QLC+ Default, Lightkey default value);
* a range the definition labels as inactive (no function, closed, off, stop). On protected
  command channels (reset, lamp, fans, control) only "no function" style ranges count, because
  "lamp off" or "stop" there is itself a command.

Values from a channel the definition declares as an intensity or colour-intensity component
(other than the main dimmer), the undocumented values below the first command on a protected
command channel, and any documented value on a pan or tilt channel (it moves the fixture when
output arms) are prefilled but marked unverified. Everything else is missing. Unverified and missing slots must be entered or
confirmed by the operator before the review is accepted, and Installation Output refuses to arm
a review that still has an unconfirmed slot.
"""
import re

ACCEPTED = ("rule", "documented", "confirmed")
EVIDENCE_KEYS = ("ranges", "defaults", "protected", "intensity")
STATUS_TEXT = {"rule": "Rule", "documented": "Documented", "unverified": "Confirm", "missing": "Missing",
               "confirmed": "Confirmed"}
INTENSITY_ZERO = {"Dimmer", "DimmerFine"}
COLOUR_INTENSITY = {"Red", "Green", "Blue", "White", "Amber", "UV", "Cyan", "Magenta", "Yellow", "Lime"}
MOVES = {"Pan", "PanFine", "Tilt", "TiltFine"}
NO_FUNCTION = re.compile(r"\b(no ?function|no ?feature|no ?effect|not used|unused|none|idle|nothing)\b",
                         re.IGNORECASE)
CLOSED = re.compile(r"\b(closed?|blackout|shutter closed)\b", re.IGNORECASE)
OFF = re.compile(r"\b(off|stop|stopped|disabled|inactive)\b", re.IGNORECASE)
OPEN = re.compile(r"^\s*(open|white|open\s*/\s*white)\s*$", re.IGNORECASE)
NO_GOBO = re.compile(r"^\s*open \(no gobo\)", re.IGNORECASE)
BARE_OFF = re.compile(r"^\s*(off|none|no function)\s*$", re.IGNORECASE)
COMMAND_WORDS = re.compile(r"\b(reset|lamp|fan|calibrat|reboot|firmware|display|program|macro|auto|sound)",
                           re.IGNORECASE)


def _ranges(profile, slot):
    return [entry for entry in (profile or {}).get("ranges", {}).get(str(slot), [])
            if isinstance(entry, list) and len(entry) == 3]


def _inactive(entries, protected, function):
    """(value, label, verified) from the best range the chart labels as inactive, or None."""
    best = None
    for low, high, label in entries:
        text = str(label)
        if protected:
            # On a command channel only "no function" is safe; "lamp off" / "stop" are commands.
            if NO_FUNCTION.search(text) and not COMMAND_WORDS.search(text):
                tier = 0
            elif BARE_OFF.match(text) and low == 0:
                tier = 3                 # a bare "Off" at 0 (auto run off): confirm it
            else:
                continue
        elif NO_GOBO.match(text):
            tier = 1
        elif CLOSED.search(text) and function in ("Shutter", "Strobe", None):
            tier = 0
        elif NO_FUNCTION.search(text):
            tier = 1
        elif OFF.search(text) and not COMMAND_WORDS.search(text):
            tier = 2
        elif OPEN.search(text) and function not in ("Shutter", "Strobe"):
            tier = 3                     # open wheel slot: no filter, but confirm it
        else:
            continue
        if best is None or tier < best[0]:
            best = (tier, low, high, text)
    if best is None:
        return None
    tier, low, high, text = best
    return low, f"documented range {low}–{high}: {text}", tier < 3


def _command_gap(entries):
    """(low, high) of the values below the first documented command, or None. A command channel's
    chart usually lists only what each range does; values outside every range trigger nothing that
    the profile knows of, so they are offered for confirmation, never accepted on their own."""
    if not entries:
        return None
    first = min(low for low, _high, _label in entries)
    return (0, first - 1) if first > 0 else None


def propose(fixture, profile=None, source=""):
    """One row per DMX slot: {slot, channel, value, status, evidence}.

    status: rule | documented | unverified | missing. `profile` is the definition the fixture
    was patched from (its channels must match the fixture's), `source` names it.
    """
    names = {offset: name for name, offset in fixture.channels.items()}
    usable = isinstance(profile, dict) and profile.get("channels") == fixture.channels \
        and profile.get("footprint") == fixture.footprint
    profile = profile if usable else {}
    defaults = profile.get("defaults", {})
    protected = set(profile.get("protected", []))
    intensity = set(profile.get("intensity", []))
    origin = f" ({source})" if source else ""
    rows = []
    for slot in range(1, fixture.footprint + 1):
        function = names.get(slot)
        row = {"slot": slot, "channel": function or f"Unnamed channel {slot}", "value": None,
               "status": "missing", "evidence": "No documented safe value" + (
                   ": protected command channel, a wrong value can reset or switch the fixture"
                   if slot in protected else "")}
        inactive = _inactive(_ranges(profile, slot), slot in protected, function)
        if function in INTENSITY_ZERO:
            row.update(value=0, status="rule", evidence="Intensity closed: Installation Output requires 0")
        elif str(slot) in defaults:
            row.update(value=defaults[str(slot)], status="documented",
                       evidence=f"Declared default value{origin}")
        elif inactive is not None:
            value, text, verified = inactive
            row.update(value=value, status="documented" if verified else "unverified",
                       evidence=text + origin)
        elif function in COLOUR_INTENSITY or slot in intensity:
            row.update(value=0, status="unverified",
                       evidence=f"Declared {'colour ' if function not in INTENSITY_ZERO else ''}intensity"
                                f"{origin}: 0 is no output; confirm against the chart")
        elif slot in protected and (gap := _command_gap(_ranges(profile, slot))) is not None:
            row.update(value=gap[0], status="unverified",
                       evidence=f"Values {gap[0]}–{gap[1]} carry no documented command{origin}; "
                                "confirm against the chart")
        if row["status"] == "documented" and function in MOVES:
            row.update(status="unverified", evidence=row["evidence"] + " · moves the fixture when output arms")
        rows.append(row)
    return rows


def unresolved(rows):
    """Rows the operator still has to enter or confirm."""
    return [row for row in rows if row["status"] not in ACCEPTED or type(row.get("value")) is not int]


def accept(rows):
    """(safe_slots, review) from a fully resolved review; ValueError lists what is left."""
    left = unresolved(rows)
    if left:
        raise ValueError("Enter or confirm the safe value of " + ", ".join(
            f"slot {row['slot']} ({row['channel']})" for row in left[:6]) + (" …" if len(left) > 6 else ""))
    slots = [row["value"] for row in rows]
    if any(not 0 <= value <= 255 for value in slots):
        raise ValueError("Safe values are 0–255")
    review = [{"slot": row["slot"], "value": row["value"], "status": row["status"],
               "evidence": str(row["evidence"])[:160]} for row in rows]
    return slots, review


def check_review(review, safe_slots, name):
    """Installation Output check: every slot reviewed, accepted and equal to the safe frame."""
    if review is None:
        return            # configurations reviewed before evidence was recorded: every value was typed
    if (not isinstance(review, list) or len(review) != len(safe_slots)
            or any(not isinstance(row, dict) for row in review)):
        raise ValueError(f"{name}: the safe frame review does not cover every slot")
    for index, (row, value) in enumerate(zip(review, safe_slots), start=1):
        if row.get("slot") != index or row.get("value") != value:
            raise ValueError(f"{name}: slot {index} differs from its reviewed safe value")
        if row.get("status") not in ACCEPTED:
            raise ValueError(f"{name}: slot {index} has an unconfirmed safe value. Confirm it in "
                             "Configure installation before arming.")


def profile_for(fixture, records=None, catalog=None):
    """(profile, source) for a patched fixture: its RDM import record, else the one profile in your
    library whose channel layout is identical. (None, "") when there is no single match."""
    record = (records or {}).get(fixture.name, {})
    profile = record.get("profile") if isinstance(record, dict) else None
    matches = [entry for entry in (catalog or []) if getattr(entry, "origin", "") == "yours"
               and entry.profile.get("channels") == fixture.channels
               and entry.profile.get("footprint") == fixture.footprint]
    if isinstance(profile, dict) and profile.get("channels") == fixture.channels:
        source = f"{profile.get('manufacturer', '')} {profile.get('model', '')} profile".strip()
        if not any(key in profile for key in EVIDENCE_KEYS):
            # Imported before profiles carried evidence (seen on the Mac rig): borrow it from the one
            # saved profile of the same model with the identical channel layout.
            same = [entry for entry in matches
                    if str(entry.profile.get("model", "")).casefold() == str(profile.get("model", "")).casefold()]
            if len(same) == 1:
                profile = dict(profile, **{key: same[0].profile[key] for key in EVIDENCE_KEYS
                                           if key in same[0].profile})
                source += " · evidence from your saved profile of the same model"
        return profile, source
    if len(matches) == 1:
        profile = matches[0].profile
        return profile, f"your profile {profile.get('manufacturer', '')} {profile.get('model', '')}".strip()
    return None, ""


def scripted_review(values, log=None):
    """A stand-in for the review dialog in rehearsals and tests: the operator's chart values.

    `values` is the full safe frame (list) or a callable fixture -> list. Prefilled documented and
    rule slots must agree with it; every other slot takes the scripted value and is confirmed."""
    def review(_parent, fixture, profile=None, source="", _shared=()):
        frame = values(fixture) if callable(values) else values
        if log is not None:
            log.append(("Fixture safe frame", fixture.name))
        rows = propose(fixture, profile, source)
        for row, value in zip(rows, frame):
            if row["status"] in ("rule", "documented") and row["value"] != value:
                raise ValueError(f"{fixture.name}: slot {row['slot']} is documented as {row['value']}")
            if row["status"] not in ("rule", "documented"):
                row.update(value=value, status="confirmed", evidence="Entered by the operator (scripted)")
        return accept(rows)
    return review


# ----- review dialog ------------------------------------------------------------------------
def review_dialog(parent, fixture, profile=None, source="", shared_with=()):
    """Modal review of one fixture's safe frame. Returns (safe_slots, review); raises
    ConfigurationCancelled when closed. `shared_with` lists identical fixtures the answer may cover."""
    import tkinter as tk
    from tkinter import ttk
    from installation_configuration import ConfigurationCancelled

    rows = propose(fixture, profile, source)
    dialog = tk.Toplevel(parent) if parent is not None else tk.Toplevel()
    dialog.title(f"Safe frame · {fixture.name}")
    try:
        scale = max(1.0, float(dialog.tk.call("tk", "scaling")) / 1.333)
    except (tk.TclError, ValueError):
        scale = 1.0
    dialog.geometry(f"{int(900 * scale)}x{int(560 * scale)}")
    if parent is not None:
        dialog.transient(parent)
    frame = ttk.Frame(dialog, padding=12)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=f"Safe frame for {fixture.name}", font=("Segoe UI", 13, "bold")).pack(anchor="w")
    ttk.Label(frame, wraplength=int(860 * scale), justify="left", text=(
        "Installation Output sends these values on every slot while armed in blackout. Values come only "
        "from documented evidence; nothing is assumed to be safe at 0. Enter every Missing value from the "
        "manufacturer's chart and confirm every value marked Confirm before continuing."
        + (f" Applies to {len(shared_with)} identical fixture(s) if you share the review."
           if shared_with else ""))).pack(anchor="w", pady=(2, 8))
    summary = ttk.Label(frame)
    summary.pack(anchor="w")
    box = ttk.Frame(frame)
    columns = (("slot", "Slot", 50), ("channel", "Channel", 170), ("value", "Safe value", 80),
               ("status", "Status", 100), ("evidence", "Evidence", 420))
    tree = ttk.Treeview(box, columns=[key for key, _label, _width in columns], show="headings",
                        selectmode="extended", height=12)
    for key, label, width in columns:
        tree.heading(key, text=label)
        tree.column(key, width=int(width * scale), anchor="center" if key in ("slot", "value") else "w",
                    stretch=key == "evidence")
    tree.tag_configure("missing", foreground="#ff8a9a")
    tree.tag_configure("unverified", foreground="#f5b84b")
    tree.tag_configure("ok", foreground="#5de1a0")
    scroll = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    controls = ttk.Frame(frame)
    controls.pack(side="bottom", fill="x", pady=(8, 0))
    editor = ttk.Frame(frame)
    editor.pack(side="bottom", fill="x", pady=(8, 0))
    box.pack(fill="both", expand=True, pady=(6, 0))
    scroll.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)
    ttk.Label(editor, text="Value for selected slots").pack(side="left")
    value = tk.StringVar(dialog)
    entry = ttk.Entry(editor, textvariable=value, width=6)
    entry.pack(side="left", padx=(6, 6))
    message = ttk.Label(editor, foreground="#f5b84b")
    result = {}

    def paint():
        tree.delete(*tree.get_children())
        for row in rows:
            tag = "ok" if row["status"] in ACCEPTED else row["status"]
            tree.insert("", "end", iid=str(row["slot"]), tags=(tag,), values=(
                row["slot"], row["channel"], "—" if row["value"] is None else row["value"],
                STATUS_TEXT[row["status"]], row["evidence"]))
        left = unresolved(rows)
        missing = sum(row["status"] == "missing" for row in left)
        summary.configure(text=(f"{len(rows) - len(left)} of {len(rows)} slots resolved · {missing} missing · "
                                f"{len(left) - missing} to confirm") if left else
                          f"All {len(rows)} slots resolved.",
                          foreground="#5de1a0" if not left else "#f5b84b")
        done.configure(state="normal" if not left else "disabled")

    def chosen():
        return [rows[int(iid) - 1] for iid in tree.selection()]

    def set_value(_event=None):
        text = value.get().strip()
        if not (text.isdigit() and 0 <= int(text) <= 255):
            message.configure(text="Enter a DMX value from 0 to 255 from the fixture's chart.")
            return
        picked = chosen()
        if not picked:
            message.configure(text="Select the slots to set.")
            return
        for row in picked:
            if row["status"] == "rule" and int(text) != 0:
                message.configure(text=f"Slot {row['slot']} is intensity: Installation Output requires 0.")
                return
        for row in picked:
            if row["status"] != "rule":
                row.update(value=int(text), status="confirmed", evidence="Entered by the operator from the chart")
        message.configure(text="")
        paint()

    def confirm():
        picked = [row for row in chosen() if row["status"] == "unverified"]
        if not picked:
            message.configure(text="Select prefilled values marked Confirm, check them against the chart, "
                                   "then confirm.")
            return
        for row in picked:
            row.update(status="confirmed", evidence=f"{row['evidence']} · confirmed by the operator")
        message.configure(text="")
        paint()

    def finish():
        try:
            result["value"] = accept(rows)
        except ValueError as exc:
            message.configure(text=str(exc))
            return
        dialog.destroy()

    ttk.Button(editor, text="Set value", command=set_value).pack(side="left")
    ttk.Button(editor, text="Confirm selected", command=confirm).pack(side="left", padx=(6, 0))
    message.pack(side="left", padx=(10, 0))
    entry.bind("<Return>", set_value)
    done = ttk.Button(controls, text="Use this safe frame", command=finish, style="Active.TButton")
    done.pack(side="right")
    ttk.Button(controls, text="Cancel", command=dialog.destroy).pack(side="right", padx=(0, 6))
    dialog.rows, dialog.tree, dialog.value, dialog.message = rows, tree, value, message
    dialog.set_value, dialog.confirm, dialog.finish, dialog.done = set_value, confirm, finish, done
    paint()
    hook = getattr(review_dialog, "on_open", None)
    if hook is not None:                      # tests drive the open dialog here
        hook(dialog)
    if dialog.winfo_exists():
        try:
            dialog.grab_set()
        except tk.TclError:
            pass
        dialog.wait_window()
    if "value" not in result:
        raise ConfigurationCancelled
    return result["value"]
