"""Fixture profiles of a whole show at once: what is in use, another profile for many lights, a folder of makers' files.

Changing a profile is planned first and done whole or not at all. Lights keep name, place in the line, group, stage position and
every value the new profile also has; cues lose only values of channels that no longer exist, and the window says how many.
Nothing is sent, and it is refused while output is on."""
from dataclasses import dataclass, replace
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import capabilities
import capacity
import fixture_pixels

READABLE = (".json", ".gdtf", ".qxf", ".lightkeyfxt", ".lightkeyproj")


@dataclass(frozen=True)
class Use:
    title: str
    footprint: int
    channels: dict
    names: tuple
    known: bool                                             # a profile in the library has exactly these channels


def in_use(patch, entries=()):
    """[Use]: the different channel maps in the show, most lights first.

    Named after your own profile with exactly these channels. One that is only in the library may be another light with the same
    channels: it is given as "like ...", never as the light's name."""
    kinds, titles = {}, {}
    for e in entries:
        mine = getattr(e, "origin", "yours") in ("yours", "show")
        titles.setdefault((e.footprint, frozenset(e.profile["channels"].items())), e.title if mine else f"{e.footprint} channels, like {e.title}")
    for name, f in patch.fixtures.items():
        kinds.setdefault((f.footprint, frozenset(f.channels.items())), []).append(name)
    records = getattr(patch, "rdm_fixtures", {})
    found = []
    for key, names in kinds.items():
        model = ((records.get(names[0]) or {}).get("profile") or {}).get("model")
        found.append(Use(model or titles.get(key) or f"{key[0]} channel{'' if key[0] == 1 else 's'}, not in the library", key[0], patch.fixtures[names[0]].channels, tuple(names), key in titles))
    return sorted(found, key=lambda u: (-len(u.names), u.title.casefold()))


@dataclass(frozen=True)
class Plan:
    fixtures: tuple
    moved: int                                              # lights that had to take another address
    lost: tuple                                             # functions the new profile has not
    cue_values: int                                         # stored values that go with them


def plan(patch, cues, names, profile):
    """What a change would do. Lights keep their address while they fit; with ``profile`` larger than the gap they move up, in order.

    ValueError when a light of another kind is in the way of the whole row."""
    names = [n for n in names if n in patch.fixtures]
    if not names:
        raise ValueError("Choose lights of this show first")
    channels, size, mine = dict(profile["channels"]), profile["footprint"], set(names)
    fixture_pixels.check_channels(channels, size)
    used = capacity.occupancy(f for n, f in patch.fixtures.items() if n not in mine)
    made, moved = {}, 0
    for name in sorted(names, key=lambda n: (patch.fixtures[n].universe, patch.fixtures[n].address)):
        old = patch.fixtures[name]
        universe, address = capacity.free_place(used, size, old.universe, old.address)
        moved += (universe, address) != (old.universe, old.address)
        used.setdefault(universe, bytearray(capacity.SLOTS))[address - 1:address - 1 + size] = b"\1" * size
        made[name] = replace(old, universe=universe, address=address, footprint=size, channels=dict(channels))
    lost = {k for n in names for k in patch.fixtures[n].channels} - set(channels)
    values = sum(1 for levels in cues.values() for n in names if n in levels for k in levels[n] if k not in channels)
    return Plan(tuple(made[n] for n in names), moved, tuple(sorted(lost)), values)


def change(app, planned):
    """Carry out a plan. ValueError when output is on, or somebody may not change the patch."""
    live = getattr(app, "live_output", None)
    if app.physical_session_active() or (live is not None and (live.running or getattr(live, "waiting", False))):
        raise ValueError("Turn Output off first. Profiles cannot be changed while it runs")
    if not app.command_allowed("patch"):
        raise ValueError("Sign in as somebody who may change the patch")
    patch, new = app.patch, {f.name: f for f in planned.fixtures}
    fixtures, levels = {}, {}
    for name, f in patch.fixtures.items():                  # the order of the patch stays
        fixtures[name] = new.get(name, f)
        levels[name] = patch.levels[name] if name not in new else {
            **fixture_pixels.start_levels(new[name].channels), **{k: v for k, v in patch.levels[name].items() if k in new[name].channels}}
    from enterprise_pool import EnterprisePatch
    trial = EnterprisePatch()
    trial.add_many(fixtures.values())                       # every check of a new patch, before anything is changed
    patch.fixtures.clear()
    patch.fixtures.update(fixtures)
    patch.levels.clear()
    patch.levels.update(levels)
    for key, cue in list(app.cues.items()):
        if any(n in cue for n in new):
            app.cues[key] = {n: ({k: v for k, v in values.items() if k in new[n].channels} if n in new else values) for n, values in cue.items()}
    from virtual_beams import optical_profile
    for name, f in new.items():
        if name in app.stage_optics:
            try:
                optical_profile(app.stage_optics[name], f.channels)
            except ValueError:
                app.stage_optics.pop(name)
    from programmer import ProgrammerHistory
    app.history = ProgrammerHistory()                       # older steps speak of channels that are gone
    app.manual_overrides, app.cue_baseline, app.transition = {}, None, None
    from rdm_import_workspace import _after_patch_change
    _after_patch_change(app, list(new))


def read_folder(folder, save=None, found=None):
    """(saved, unchanged, problems) for every maker's file under ``folder``. One bad file never stops the others."""
    from fixture_formats import read_profile_file
    from profile_library import load_profiles, save_profile, user_directory
    save = save or save_profile
    yours = {(p["manufacturer"].casefold(), p["model"].casefold(), p["footprint"], tuple(sorted(p["channels"].items()))) for p in
             (load_profiles((user_directory(),))[0] if found is None else found)}
    saved, same, problems = [], 0, []
    for path in sorted(p for p in Path(folder).rglob("*") if p.is_file() and p.suffix.lower() in READABLE and not p.name.startswith(".")):
        try:
            items, skipped = read_profile_file(path)
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
            problems.append(f"{path.name}: {error}")
            continue
        problems += [f"{path.name}, {what}: {why}" for what, why in skipped]
        for item in items:
            profile = item["profile"] if "profile" in item else item
            key = (profile["manufacturer"].casefold(), profile["model"].casefold(), profile["footprint"], tuple(sorted(profile["channels"].items())))
            if key in yours:
                same += 1
                continue
            if any(k[:3] == key[:3] for k in yours):          # the same light with other channels: the one that is there may be corrected
                problems.append(f"{path.name}: {profile['manufacturer']} {profile['model']} is in your library with other channels; yours is kept")
                continue
            try:
                save(profile)
                yours.add(key)
                saved.append(f"{profile['manufacturer']} {profile['model']}")
            except (OSError, ValueError) as error:
                problems.append(f"{path.name}: {error}")
    return saved, same, problems


class ProfileManager:
    def __init__(self, app):
        from profile_dialogs import _fit_dialog, _scrolled_tree
        self.app = app
        window = self.window = tk.Toplevel(app.r)
        window.title("Fixture profiles")
        _fit_dialog(window, app.r, 1080, 700)
        window.minsize(780, 520)
        window.transient(app.r)
        outer = ttk.Frame(window, padding=12)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Fixture profiles", style="PageTitle.TLabel").pack(anchor="w")
        foot = ttk.Frame(outer)
        foot.pack(side="bottom", fill="x")
        ttk.Label(outer, text="1  In this show", style="Section.TLabel").pack(anchor="w", pady=(6, 2))
        area, self.uses = _scrolled_tree(outer, (("title", "Profile", 330), ("lights", "Lights", 70), ("size", "Channels", 80), ("can", "What Pulse drives", 440)), 6)
        area.pack(fill="both", expand=True)
        head = ttk.Frame(outer)
        head.pack(fill="x", pady=(10, 2))
        ttk.Label(head, text="2  Change these lights to", style="Section.TLabel").pack(side="left", padx=(0, 10))
        self.query = tk.StringVar(window)
        ttk.Entry(head, textvariable=self.query, width=34).pack(side="left")
        area, self.choices = _scrolled_tree(outer, (("model", "Light", 330), ("mode", "Mode", 200), ("size", "Channels", 80), ("from", "From", 90)), 7)
        area.pack(fill="both", expand=True)
        self.status = ttk.Label(foot, wraplength=1020, justify="left")
        self.status.pack(anchor="w", pady=(8, 6))
        ends = ttk.Frame(foot)
        ends.pack(fill="x")
        self.button = ttk.Button(ends, text="Change the profile", style="Primary.Compact.TButton", command=self.change, state="disabled")
        self.button.pack(side="left", padx=(0, 8))
        ttk.Button(ends, text="Import a folder of makers' files…", style="Compact.TButton", command=self.import_folder).pack(side="left")
        ttk.Button(ends, text="Close", style="Compact.TButton", command=window.destroy).pack(side="right")
        self.uses.bind("<<TreeviewSelect>>", lambda _e: self.show_plan())
        self.choices.bind("<<TreeviewSelect>>", lambda _e: self.show_plan())
        self.query.trace_add("write", lambda *_: self.populate())
        self.reload()

    def tell(self, words):
        self.status.configure(text=words)

    def reload(self):
        from fixture_catalog import load_catalog
        self.entries = load_catalog()[0]
        self.found = in_use(self.app.patch, self.entries)
        self.uses.delete(*self.uses.get_children())
        for number, use in enumerate(self.found):
            self.uses.insert("", "end", iid=str(number), values=(use.title, len(use.names), use.footprint, capabilities.sentence(use.channels).removeprefix("Pulse drives ")))
        self.populate()
        self.tell("Choose a row above and the right profile below." if self.found else "There are no lights in this show yet.")

    def populate(self):
        from fixture_catalog import search
        self.shown = search(sorted(self.entries, key=lambda e: (e.origin == "library", e.title.casefold(), e.footprint)), self.query.get(), limit=300)
        self.choices.delete(*self.choices.get_children())
        for number, e in enumerate(self.shown):
            self.choices.insert("", "end", iid=str(number), values=(e.title, e.mode, e.footprint, {"yours": "yours"}.get(e.origin, "library")))
        self.show_plan()

    def show_plan(self):
        self.planned = None
        self.button.configure(state="disabled")
        use, choice = self.uses.selection(), self.choices.selection()
        if not use or not choice:
            return
        use, entry = self.found[int(use[0])], self.shown[int(choice[0])]
        try:
            self.planned = plan(self.app.patch, self.app.cues, use.names, entry.profile)
        except ValueError as error:
            self.tell(str(error) + ".")
            return
        p = self.planned
        words = [f"{len(p.fixtures)} lights, now {use.footprint} channels, to {entry.title} ({entry.footprint} channels)."]
        words.append(f"{p.moved} get another address: set it on the lights too." if p.moved else "All keep their address.")
        if p.lost:
            words.append(f"Gone: {', '.join(p.lost[:8])}{' …' if len(p.lost) > 8 else ''}" + (f", with {p.cue_values} values stored in cues." if p.cue_values else "."))
        self.tell(" ".join(words))
        self.button.configure(state="normal")

    def change(self):
        if self.planned is None or not messagebox.askyesno("Change the profile", self.status.cget("text") + "\n\nSave the show under a new name first if you may want to go back. "
                                                           "The show goes into blackout. Change now?", parent=self.window):
            return
        try:
            change(self.app, self.planned)
        except ValueError as error:
            self.tell(str(error) + ".")
            return
        done = len(self.planned.fixtures)
        self.reload()
        self.tell(f"{done} lights changed. The show is in blackout; test one light before you go on.")

    def import_folder(self):
        folder = filedialog.askdirectory(parent=self.window, title="Folder with fixture files (GDTF, Open Fixture Library, QLC+, Lightkey, Pulse)")
        if folder:
            saved, same, problems = read_folder(folder)
            self.reload()
            self.tell(f"{len(saved)} profiles added to your library, {same} were there already, {len(problems)} not used"
                      + (": " + "; ".join(problems[:3]) + (" …" if len(problems) > 3 else "") if problems else "") + ".")


def open_profile_manager(app):
    held = getattr(app, "profile_manager", None)
    if held is not None and held.window.winfo_exists():
        held.window.destroy()
    app.profile_manager = ProfileManager(app)
    return app.profile_manager
