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

Every row also carries an evidence class shown to the operator: Verified (rule or documented),
Suggested (prefilled, needs confirmation against the chart), Missing, or Operator-entered (with
the source the operator cited). On a protected service channel (reset, lamp, fan, control) a value
inside a documented command range is refused unless the operator cites the document that says it
is safe; the citation is kept in the review and checked again before arming.
"""
import re

from fixture_pixels import is_colour, is_segment

ACCEPTED = ("rule", "documented", "confirmed", "auto")
EVIDENCE_KEYS = ("ranges", "defaults", "protected", "intensity", "defaults_checked")
CLASS_TEXT = {"rule": "Verified", "documented": "Verified", "unverified": "Suggested", "missing": "Missing",
              "confirmed": "Operator-entered", "auto": "Automatic"}
STATUS_TEXT = {"rule": "Rule", "documented": "Documented", "unverified": "Confirm", "missing": "Missing",
               "confirmed": "Confirmed", "auto": "Automatic"}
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


def evidence_class(row):
    """Verified, Suggested, Missing, Operator-entered, Automatic or Unverified (a service hold)."""
    if row.get("unverified"):
        return "Unverified"
    return CLASS_TEXT.get(row.get("status"), "Missing")


def command_conflict(profile, slot, value):
    """The documented command a value would trigger on a protected slot, or None: e.g. the
    Lightkey profile of the Mac Mini rig labels the whole of slot 19 as Reset Zoom (0–244) and
    Reset (245–255)."""
    if not isinstance(profile, dict) or slot not in set(profile.get("protected", [])) or type(value) is not int:
        return None
    for low, high, label in _ranges(profile, slot):
        if low <= value <= high and not (NO_FUNCTION.search(str(label)) and not COMMAND_WORDS.search(str(label))):
            return f"{label} ({low}–{high})"
    return None


def commands_cover_channel(profile, slot):
    """True when a protected slot's documented command ranges leave no value without a command,
    e.g. the rig's Lightkey profile: slot 19 = 0–244 "Reset Zoom" + 245–255 "Reset"."""
    covered = set()
    for low, high, label in _ranges(profile, slot):
        if NO_FUNCTION.search(str(label)) and not COMMAND_WORDS.search(str(label)):
            return False
        covered.update(range(max(0, low), min(255, high) + 1))
    return len(covered) == 256


def operator_value(row, value, source="", profile=None):
    """Set an operator-entered value. A value inside a documented command range on a protected
    slot needs the cited source; ValueError otherwise."""
    if row["status"] == "rule" and value != 0:
        raise ValueError(f"Slot {row['slot']} is intensity: Installation Output requires 0.")
    if row["status"] == "rule":
        return
    source = " ".join(str(source).split())[:100]
    conflict = command_conflict(profile, row["slot"], value)
    if conflict and not source:
        raise ValueError(f"Slot {row['slot']} ({row['channel']}): {value} is documented as {conflict}. "
                         "Cite the manual page that says this value is safe, or choose another value.")
    row.update(value=value, status="confirmed", conflict=conflict or "", source=source,
               evidence=("Entered by the operator" + (f" from {source}" if source else " from the chart")
                         + (f" · overrides the profile's '{conflict}'" if conflict else "")))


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
    names = {offset: name for name, offset in fixture.channels.items() if offset}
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
        elif function in COLOUR_INTENSITY or (function and is_colour(function)) or slot in intensity or (function and is_segment(function)):
            row.update(value=0, status="unverified",
                       evidence=f"Declared {'colour ' if function not in INTENSITY_ZERO else ''}intensity"
                                f"{origin}: 0 is no output; confirm against the chart")
        elif slot in protected and (gap := _command_gap(_ranges(profile, slot))) is not None:
            row.update(value=gap[0], status="unverified",
                       evidence=f"Values {gap[0]}–{gap[1]} carry no documented command{origin}; "
                                "confirm against the chart")
        if row["status"] == "missing" and slot in protected and commands_cover_channel(profile, slot):
            row["evidence"] += (" · profile anomaly: its commands cover every value 0–255, so the profile "
                                "has no idle value; a no-function range may have been labelled as a "
                                "command. Only the fixture's own chart can resolve this")
            row["anomaly"] = True
        if row["status"] == "missing" and profile.get("defaults_checked"):
            row["evidence"] += f" · {profile['defaults_checked']}"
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
               "class": evidence_class(row), "evidence": str(row["evidence"])[:200],
               **({"conflict": row["conflict"], "source": row.get("source", "")} if row.get("conflict") else {})}
              for row in rows]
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
        if row.get("conflict") and not str(row.get("source", "")).strip():
            raise ValueError(f"{name}: slot {index} is set inside the documented command "
                             f"'{row['conflict']}' without a cited source")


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
    if len(matches) > 1:
        # Several saved copies of the same layout (seen on the Mac rig: the RDM import and the
        # Lightkey import of one fixture): use the single one that carries evidence.
        with_evidence = [entry for entry in matches if any(key in entry.profile for key in EVIDENCE_KEYS)]
        if len(with_evidence) == 1:
            matches = with_evidence
    if len(matches) == 1:
        profile = matches[0].profile
        return profile, f"your profile {profile.get('manufacturer', '')} {profile.get('model', '')}".strip()
    for entry in catalog or []:                  # no single answer of your own: the copy that came with the show
        if getattr(entry, "origin", "") == "show" and entry.profile.get("channels") == fixture.channels \
                and entry.profile.get("footprint") == fixture.footprint:
            return entry.profile, f"the show's profile {entry.profile.get('manufacturer', '')} {entry.profile.get('model', '')}".strip()
    return None, ""


def scripted_review(values, log=None, source=""):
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
                operator_value(row, value, source, profile)
                row["evidence"] = row["evidence"].replace("Entered by the operator", "Entered by the operator (scripted)", 1)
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
    dialog.geometry(f"{int(1000 * scale)}x{int(580 * scale)}")
    if parent is not None:
        dialog.transient(parent)
    frame = ttk.Frame(dialog, padding=12)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=f"Safe frame for {fixture.name}", font=("Segoe UI", 13, "bold")).pack(anchor="w")
    ttk.Label(frame, wraplength=int(860 * scale), justify="left", text=(
        "Installation Output sends these values on every slot while armed in blackout. Verified values "
        "come from the profile or the intensity rule; Suggested values are prefilled from weaker evidence "
        "and must be checked against the chart; Missing values have no evidence. Nothing is assumed to be "
        "safe at 0. Enter each Missing value with its source (manual page, chart) and confirm each "
        "Suggested value before continuing. Protected service channels (reset, lamp) are held at their "
        "safe value and never driven by controls."
        + (f" Applies to {len(shared_with)} identical fixture(s) if you share the review."
           if shared_with else ""))).pack(anchor="w", pady=(2, 8))
    summary = ttk.Label(frame)
    summary.pack(anchor="w")
    box = ttk.Frame(frame)
    columns = (("slot", "Slot", 50), ("channel", "Channel", 190), ("value", "Safe value", 80),
               ("class", "Evidence class", 120), ("evidence", "Evidence", 420))
    tree = ttk.Treeview(box, columns=[key for key, _label, _width in columns], show="headings",
                        selectmode="extended", height=12)
    for key, label, width in columns:
        tree.heading(key, text=label)
        tree.column(key, width=int(width * scale), anchor="center" if key in ("slot", "value") else "w",
                    stretch=key == "evidence")
    tree.tag_configure("missing", foreground="#ff8a9a")
    tree.tag_configure("unverified", foreground="#f5b84b")
    tree.tag_configure("ok", foreground="#5de1a0")
    tree.tag_configure("operator", foreground="#7cc4ff")
    protected = set((profile or {}).get("protected", [])) if isinstance(profile, dict) else set()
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
    ttk.Label(editor, text="Source").pack(side="left")
    source_text = tk.StringVar(dialog)
    ttk.Entry(editor, textvariable=source_text, width=22).pack(side="left", padx=(6, 6))
    message = ttk.Label(editor, foreground="#f5b84b")
    result = {}

    def paint():
        tree.delete(*tree.get_children())
        for row in rows:
            tag = {"confirmed": "operator", "rule": "ok", "documented": "ok"}.get(row["status"], row["status"])
            tree.insert("", "end", iid=str(row["slot"]), tags=(tag,), values=(
                row["slot"], row["channel"] + (" · protected" if row["slot"] in protected else ""),
                "—" if row["value"] is None else row["value"], evidence_class(row), row["evidence"]))
        left = unresolved(rows)
        counts = {name: sum(evidence_class(row) == name for row in rows)
                  for name in ("Verified", "Suggested", "Missing", "Operator-entered")}
        summary.configure(text=" · ".join(f"{count} {name.lower()}" for name, count in counts.items())
                          + (f" — {len(left)} of {len(rows)} slots still need you" if left
                             else f" — all {len(rows)} slots resolved"),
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
        trial = [dict(row) for row in picked]
        try:
            for row in trial:
                operator_value(row, int(text), source_text.get(), profile)
        except ValueError as exc:
            message.configure(text=str(exc))
            return
        for row, updated in zip(picked, trial):
            row.clear()
            row.update(updated)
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
    dialog.source, dialog.summary = source_text, summary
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
