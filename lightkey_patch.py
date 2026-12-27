"""Patch every light of a Lightkey project at once (Phase 8, fix 2): names, addresses and channels as they stand in the project.

Nothing is sent and nothing is asked on the cable. The operator sees the whole list first and chooses what goes in. The project
file is only read. What Pulse had to interpret is written beside the light, so it can be checked at the light itself."""
import re
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from fixture_intelligence import validate_profile
from fixture_pixels import is_colour
from patch_engine import Fixture

GOOD, WARN = "#3ddc97", "#f5b84b"
OPEN, SHUT = re.compile(r"\bopen\b", re.I), re.compile(r"\b(closed?|dark)\b", re.I)
NOTHING = re.compile(r"\bno function\b", re.I)
WHITE = re.compile(r"^(Warm ?White|Cool ?White|White)( \(ch \d+\))?$", re.I)


def ranges_of(profile, slot):
    return profile.get("ranges", {}).get(str(slot), [])


def open_value(profile, channels):
    """The value at which the shutter lets the light out, or None when the chart does not say."""
    slot = channels.get("Shutter")
    found = [(low, high) for low, high, label in ranges_of(profile, slot) if OPEN.search(str(label)) and not SHUT.search(str(label))] if slot else []
    if not found:
        return None
    low, high = max(found, key=lambda r: r[1])
    return 255 if high == 255 else low


def adapt(profile):
    """(profile, notes): the project's profile with the names Pulse drives. Only names change, never the order of the channels."""
    p, notes = dict(profile), []
    channels = dict(profile["channels"])
    slot_names = lambda: sorted(channels, key=lambda name: channels[name])

    def rename(old, new):
        channels[new] = channels.pop(old)
    # A strobe channel of the maker's own kind whose chart has an open and a dark place is the shutter.
    if "Shutter" not in channels:
        for name in slot_names():
            labels = [str(label) for _a, _b, label in ranges_of(profile, channels[name])] if channels[name] else []
            if name.casefold().startswith(("strobe", "shutter")) and any(map(OPEN.search, labels)) and any(map(SHUT.search, labels)):
                rename(name, "Shutter")
                break
    # A bar's motor for up and down is its tilt.
    for axis, words in (("Tilt", r"^y[- ]?axis( motor)?$"), ("Pan", r"^x[- ]?axis( motor)?$")):
        if axis not in channels:
            for name in slot_names():
                if channels[name] and re.match(words, name, re.I):
                    rename(name, axis)
                    notes.append(f"“{name}” is used as {axis}: check that it moves")
                    break
    # Several warm and cool whites (rings): each is a lamp colour with its own knob.
    whites = [name for name in slot_names() if channels[name] and WHITE.match(name)]
    if len(whites) > 1:
        kinds, count = {}, {}
        for name in whites:
            kind = "Warm white" if name.casefold().startswith("warm") else "Cool white"
            kinds[name] = kind
            count[kind] = count.get(kind, 0) + 1
        number = {}
        for name in whites:
            kind = kinds[name]
            number[kind] = number.get(kind, 0) + 1
            rename(name, f"Emitter {kind}" + (f" {number[kind]}" if count[kind] > 1 else ""))
    # A channel with its first choice at 0 rests there, as in Lightkey, not at a later "No Function": on the Boulder wash heads
    # that place switched every ring of LEDs off (seen at the lights on 26 December 2026).
    defaults, protected = dict(profile.get("defaults", {})), set(profile.get("protected", []))
    for name, slot in channels.items():
        found = ranges_of(profile, slot)
        if slot and slot not in protected and str(slot) not in defaults and len(found) > 1 and min(r[0] for r in found) == 0:
            first = min(found)
            if not NOTHING.search(str(first[2])) and any(NOTHING.search(str(label)) and low > 0 for low, _high, label in found):
                defaults[str(slot)] = 0
                notes.append(f"“{name}” rests at “{first[2]}”")
    if any("lamp on" in str(label).casefold() for slot in range(1, profile["footprint"] + 1) for _a, _b, label in ranges_of(profile, slot)):
        notes.append("Has a lamp that must be switched on: Hardware › Lamps")
    if channels.get("Dimmer") == 0:
        notes.append("No dimmer channel: Pulse dims its colours")
    p["channels"] = channels
    if defaults:
        p["defaults"] = defaults
    return validate_profile(p), notes


def first_levels(profile):
    """Dark, centred, and ready: raising the dimmer alone shows white. The shutter stands open where the chart says how."""
    import fixture_pixels
    channels = profile["channels"]
    levels = fixture_pixels.start_levels(channels)
    opened = open_value(profile, channels)
    if opened is not None:
        levels["Shutter"] = opened
    for name in channels:
        if channels[name] and is_colour(name) and (name == "White" or WHITE.match(name.removeprefix("Emitter ")) or re.match(r"Emitter (Warm|Cool) white", name)):
            levels[name] = 255
    if "Dimmer" in channels:
        levels["Dimmer"] = 0
    return levels


def natural(name):
    return [int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", name)]


def group_names(names):
    """{name: group}: neighbours with running numbers together, "MH1-MH4"; the rest under their first name."""
    result, run = {}, []

    def close():
        if run:
            label = run[0] if len(run) == 1 else f"{run[0]}-{run[-1]}"
            result.update(dict.fromkeys(run, label))
            run.clear()
    for name in sorted(names, key=natural):
        if run:
            a, b = re.match(r"^(.*?)(\d+)$", run[-1]), re.match(r"^(.*?)(\d+)$", name)
            if not (a and b and a.group(1) == b.group(1) and int(b.group(2)) == int(a.group(2)) + 1):
                close()
        run.append(name)
    close()
    return result


def read(path):
    """[row] of the lights patched in a project: {"fixture", "profile", "notes", "levels"}. ValueError when there are none."""
    from fixture_formats import read_profile_file
    items, _skipped = read_profile_file(path)
    rows, taken = [], set()
    for item in items:
        uses = item["meta"].get("patched", [])
        if not uses:
            continue
        profile, notes = adapt(item["profile"])
        levels = first_levels(profile)
        names = {}
        for number, use in enumerate(uses, 1):
            base = " ".join(str(use.get("name") or f"{profile['model'][:18]} {number}").split())
            name, copy = base, 2
            while name in taken:
                name, copy = f"{base} ({copy})", copy + 1
            taken.add(name)
            names[name] = use
        groups = group_names(names)
        for name, use in names.items():
            rows.append({"fixture": Fixture(name, use["universe"], use["address"], profile["footprint"], dict(profile["channels"]), groups[name]),
                         "profile": profile, "notes": notes, "levels": levels})
    if not rows:
        raise ValueError("No patched lights in this file. Save the project in Lightkey after patching the lights, then choose it again")
    return sorted(rows, key=lambda r: (r["fixture"].universe, r["fixture"].address))


def clash(patch, fixture):
    """What stands in the way in the open show, or ""."""
    if fixture.name in patch.fixtures:
        return "A light with this name is in the show"
    hit = next((f for f in patch.fixtures.values() if f.universe == fixture.universe
                and f.address < fixture.address + fixture.footprint and fixture.address < f.address + f.footprint), None)
    return f"{hit.name} uses these channels" if hit else ""


def add(app, rows):
    """All or none, dark and in blackout. The profiles go into the show; the operator's profile folder is not touched."""
    from rdm_import_workspace import _after_patch_change, _physical_output_busy
    from show_profiles import remember
    live = getattr(app, "live_output", None)
    if _physical_output_busy(app) or (live is not None and (live.running or getattr(live, "waiting", False))):
        raise ValueError("Turn Output off first. Lights cannot be added while it runs")
    if app.patch.simulation_only and app.patch.fixtures:
        raise ValueError("This show is for simulation only and can never drive lights. Open or start another show")
    if not app.command_allowed("patch"):
        raise ValueError("Sign in as somebody who may change the patch")
    if not rows:
        raise ValueError("Choose at least one light")
    for row in rows:
        problem = clash(app.patch, row["fixture"])
        if problem:
            raise ValueError(f"{row['fixture'].name}: {problem}")
    if not app.patch.fixtures:
        app.patch.simulation_only = False
    app.patch.add_many([row["fixture"] for row in rows])
    remember(app.patch, [row["profile"] for row in rows])
    for row in rows:
        app.patch.levels[row["fixture"].name].update(row["levels"])
    names = [row["fixture"].name for row in rows]
    _after_patch_change(app, names)
    return names


class LightkeyPatch:
    def __init__(self, app, path=None):
        from profile_dialogs import _fit_dialog, _scrolled_tree
        self.app, self.rows, self.boxes = app, [], {}
        window = self.window = tk.Toplevel(app.r)
        window.title("Patch from Lightkey")
        _fit_dialog(window, app.r, 1120, 700)
        window.minsize(760, 480)
        window.transient(app.r)
        outer = ttk.Frame(window, padding=12)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Patch from Lightkey", style="PageTitle.TLabel").pack(anchor="w")
        foot = ttk.Frame(outer)
        foot.pack(side="bottom", fill="x")
        head = ttk.Frame(outer)
        head.pack(fill="x", pady=(6, 8))
        ttk.Button(head, text="Choose the project…", style="Compact.TButton", command=self.choose).pack(side="left", padx=(0, 10))
        self.source = ttk.Label(head, style="Muted.TLabel", text="A copy of your Lightkey project. It is only read, never changed.")
        self.source.pack(side="left")
        self.lines = ttk.Frame(outer)
        self.lines.pack(fill="x")
        area, self.tree = _scrolled_tree(outer, (("name", "Light", 110), ("model", "Type", 250), ("universe", "Universe", 80), ("address", "Address", 80),
                                                 ("size", "Channels", 80), ("group", "Group", 120), ("note", "Check at the light", 330)), 14)
        area.pack(fill="both", expand=True, pady=(4, 0))
        self.tree.configure(selectmode="extended")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.show())
        self.status = ttk.Label(foot, wraplength=1060, justify="left")
        self.status.pack(anchor="w", pady=(8, 6))
        ends = ttk.Frame(foot)
        ends.pack(fill="x")
        self.button = ttk.Button(ends, text="Add to the show", style="Primary.Compact.TButton", command=self.add, state="disabled")
        self.button.pack(side="left")
        ttk.Button(ends, text="Close", style="Compact.TButton", command=window.destroy).pack(side="right")
        self.tell("Choose the project file. Its name ends in .lightkeyproj.", "")
        if path:
            self.load(path)

    def tell(self, words, colour=WARN):
        self.status.configure(text=words, foreground=colour)

    def choose(self):
        path = filedialog.askopenfilename(parent=self.window, title="Choose a Lightkey project", filetypes=[("Lightkey project", "*.lightkeyproj"), ("All files", "*")])
        if path:
            self.load(path)

    def load(self, path):
        try:
            self.rows = read(path)
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.rows = []
            self.fill()
            self.tell(str(error) + ".")
            return
        self.source.configure(text=Path(path).name)
        self.fill()

    def fill(self):
        for child in self.lines.winfo_children():
            child.destroy()
        self.boxes = {}
        self.tree.delete(*self.tree.get_children())
        for number, row in enumerate(self.rows):
            f = row["fixture"]
            row["clash"] = clash(self.app.patch, f)
            self.tree.insert("", "end", iid=str(number), values=(f.name, row["profile"]["model"], f.universe, f.address, f.footprint, f.group,
                                                                 row["clash"] or "; ".join(row["notes"])))
        universes = sorted({row["fixture"].universe for row in self.rows})
        if universes:
            ttk.Label(self.lines, text="DMX lines to take", style="Muted.TLabel").pack(side="left", padx=(0, 10))
        for universe in universes:
            count = sum(row["fixture"].universe == universe for row in self.rows)
            on = self.boxes[universe] = tk.BooleanVar(self.window, any(not row["clash"] for row in self.rows if row["fixture"].universe == universe))
            ttk.Checkbutton(self.lines, text=f"Universe {universe} ({count} lights)", variable=on, command=self.mark).pack(side="left", padx=(0, 14))
        self.mark()

    def mark(self):
        self.tree.selection_set([str(i) for i, row in enumerate(self.rows) if not row["clash"] and self.boxes[row["fixture"].universe].get()])
        self.show()

    def chosen(self):
        return [self.rows[int(i)] for i in self.tree.selection()]

    def show(self):
        chosen = self.chosen()
        self.button.configure(text=f"Add {len(chosen)} light{'' if len(chosen) == 1 else 's'} to the show" if chosen else "Add to the show",
                              state="normal" if chosen else "disabled")
        if not self.rows:
            return
        blocked = [row for row in chosen if row["clash"]]
        universes = {row["fixture"].universe for row in chosen}
        if blocked:
            self.tell(f"{blocked[0]['fixture'].name}: {blocked[0]['clash']}. Leave it out, or start a new show.")
        elif not chosen:
            left = sum(bool(row["clash"]) for row in self.rows)
            self.tell("These lights are in the show already." if left == len(self.rows) else "Choose a line above, or click the lights you want. Hold Command or Control to choose several.")
        else:
            self.tell(f"The highlighted lights go in with these names and addresses. They stay dark, in blackout. "
                      + (f"They need {len(universes)} DMX lines: one box with one output drives only one." if len(universes) > 1 else ""), GOOD)

    def add(self):
        try:
            names = add(self.app, self.chosen())
        except (OSError, ValueError) as error:
            self.tell(str(error) + ".")
            return
        self.fill()
        for on in self.boxes.values():                       # what was left out stays out until it is chosen again
            on.set(False)
        self.mark()
        self.tell(f"{len(names)} lights added, dark and in blackout. Save the show, then test one light at a time.", GOOD)


def open_lightkey_patch(app, path=None):
    return LightkeyPatch(app, path)
