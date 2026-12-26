"""Add lights by hand: for bars, PARs, front lights and heads that cannot tell over the cable (RDM) what they are.

Setup > Patch > "+ Add lights": choose a profile (yours, the library, a maker's file, or one typed from the manual's DMX chart),
say how many and where, and they join the show, dark and in blackout. Nothing is sent and nothing is asked on the cable.
Two lights never share a channel. A profile you corrected yourself is never replaced by one from the library."""
import capabilities
import capacity
import group_paths
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from patch_engine import Fixture

GOOD, WARN = "#3ddc97", "#f5b84b"


def plan(patch, profile, name, count, universe, address, group, gap=0):
    """The fixtures asked for, one after another; a line that is full goes on at the next universe. ValueError says what is in the way.

    ``gap``: channels left free between two lights."""
    name, group, size = " ".join(name.split()), " ".join(group.split()), profile["footprint"]
    if not name or not group or type(count) is not int or count < 1:
        raise ValueError("Give a name, a group and how many lights")
    group = group_paths.tidy(group)
    if type(gap) is not int or not 0 <= gap < capacity.SLOTS:
        raise ValueError(f"The gap is 0 to {capacity.SLOTS - 1} channels")
    if count > (capacity.UNIVERSES + 1 - max(1, universe)) * per_universe(size, gap):
        raise ValueError(f"There are not enough universes for {count:,} lights")
    taken, made, number = set(patch.fixtures), [], 1
    used = capacity.occupancy(patch.fixtures.values())
    for _ in range(count):
        if address + size - 1 > 512 and made:
            universe, address = universe + 1, 1
        if not capacity.valid_universe(universe) or address < 1 or address + size - 1 > 512:
            raise ValueError(f"A light with {size} channels does not fit there. Universe is 1 to {capacity.UNIVERSES}, first address 1 to {513 - size}")
        line = used.get(universe)
        if line is not None and any(line[address - 1:address - 1 + size]):
            hit = next(f for f in patch.fixtures.values() if f.universe == universe and address < f.address + f.footprint and f.address < address + size)
            raise ValueError(f"Universe {universe}, channels {address} to {address + size - 1}: {hit.name} is already there "
                             f"({hit.address} to {hit.address + hit.footprint - 1}). Two lights on the same channels would copy each other")
        label = name if count == 1 and name not in taken else None
        while label is None or label in taken:
            label, number = f"{name} {number}", number + 1
        taken.add(label)
        made.append(Fixture(label, universe, address, size, dict(profile["channels"]), group))
        address += size + gap
    return made


def per_universe(size, gap=0):
    """How many lights of this size fit in one universe; a light never crosses into the next."""
    return (capacity.SLOTS + gap) // (size + gap)


def corrected(profile, yours):
    """The operator's own profile of the same light and size with other channels, or None: that one was corrected, and wins."""
    same = [p for p in yours if (p["manufacturer"].casefold(), p["model"].casefold(), p["footprint"]) ==
            (profile["manufacturer"].casefold(), profile["model"].casefold(), profile["footprint"])]
    return next((p for p in same if p["channels"] != profile["channels"]), None) if not any(p["channels"] == profile["channels"] for p in same) else None


def add(app, profile, fixtures):
    """Put planned fixtures into the show, all or none: dark, centred, in blackout. ValueError when that is not possible now."""
    from profile_library import load_profiles, save_profile, user_directory
    from rdm_import_workspace import _after_patch_change, _physical_output_busy
    live = getattr(app, "live_output", None)
    if _physical_output_busy(app) or (live is not None and (live.running or getattr(live, "waiting", False))):
        raise ValueError("Turn Output off first. Lights cannot be added while it runs")
    if app.patch.simulation_only and app.patch.fixtures:
        raise ValueError("This show is for simulation only and can never drive lights. Open or start another show")
    if not app.command_allowed("patch"):
        raise ValueError("Sign in as somebody who may change the patch")
    yours = load_profiles((user_directory(),))[0]
    if corrected(profile, yours):
        raise ValueError(f"You already have your own, corrected profile for {profile['manufacturer']} {profile['model']}. Choose that one: it is marked “yours”")
    if not any(p["channels"] == profile["channels"] and p["footprint"] == profile["footprint"] for p in yours):
        save_profile(profile)                              # Output takes the resting values of each channel from it
    if not app.patch.fixtures:
        app.patch.simulation_only = False
    fixtures = list(fixtures)
    app.patch.add_many(fixtures)                           # all or none
    done = [fixture.name for fixture in fixtures]
    _after_patch_change(app, done)
    return done


class AddLights:
    def __init__(self, app):
        from fixture_catalog import load_catalog
        from profile_dialogs import _fit_dialog, _scrolled_tree
        self.app, self.files = app, []
        self.entries = load_catalog()[0]
        window = self.window = tk.Toplevel(app.r)
        window.title("Add lights")
        _fit_dialog(window, app.r, 1040, 680)
        window.minsize(760, 520)
        window.transient(app.r)
        outer = ttk.Frame(window, padding=12)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Add lights", style="PageTitle.TLabel").pack(anchor="w")
        foot = ttk.Frame(outer)
        foot.pack(side="bottom", fill="x")
        head = ttk.Frame(outer)
        head.pack(fill="x", pady=(6, 4))
        ttk.Label(head, text="1  Which light?", style="Section.TLabel").pack(side="left", padx=(0, 10))
        self.query = tk.StringVar(window)
        box = ttk.Entry(head, textvariable=self.query, width=34)
        box.pack(side="left", padx=(0, 10))
        ttk.Button(head, text="Import the maker's file…", style="Compact.TButton", command=self.import_file).pack(side="left", padx=(0, 6))
        ttk.Button(head, text="Type the channels from the manual…", style="Compact.TButton", command=self.manual).pack(side="left")
        middle = ttk.Frame(outer)
        middle.pack(fill="both", expand=True)
        area, self.tree = _scrolled_tree(middle, (("model", "Light", 330), ("mode", "Mode", 170), ("size", "Channels", 90), ("from", "From", 90)), 9)
        area.pack(side="left", fill="both", expand=True)
        area, self.chart = _scrolled_tree(middle, (("n", "Ch", 40), ("function", "Function", 190)), 9)
        area.pack(side="left", fill="y", padx=(8, 0))
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.chosen())
        ttk.Label(foot, text="2  How many, and where?", style="Section.TLabel").pack(anchor="w", pady=(10, 4))
        row = ttk.Frame(foot)
        row.pack(fill="x")
        self.fields = {}
        for key, words, width in (("count", "Lights", 4), ("name", "Name", 20), ("group", "Group", 16), ("universe", "Universe", 4), ("address", "First address", 5)):
            ttk.Label(row, text=words, style="Muted.TLabel").pack(side="left", padx=(0, 4))
            self.fields[key] = tk.StringVar(window, "1" if key in ("count", "universe", "address") else "")
            ttk.Entry(row, textvariable=self.fields[key], width=width).pack(side="left", padx=(0, 12))
            self.fields[key].trace_add("write", lambda *_: self.show_plan())
        self.status = ttk.Label(foot, wraplength=980, justify="left", text="Choose a light in the list. Its number of channels must be the one set in its own menu.")
        self.status.pack(anchor="w", pady=(8, 6))
        ends = ttk.Frame(foot)
        ends.pack(fill="x")
        self.button = ttk.Button(ends, text="Add to the show", style="Primary.Compact.TButton", command=self.add)
        self.button.pack(side="left")
        ttk.Button(ends, text="Close", style="Compact.TButton", command=window.destroy).pack(side="right")
        self.query.trace_add("write", lambda *_: self.populate())
        self.populate()
        box.focus_set()

    def tell(self, words, colour=WARN):
        self.status.configure(text=words, foreground=colour)

    def populate(self):
        from fixture_catalog import search
        self.shown = search(sorted([*self.files, *self.entries], key=lambda e: (e.origin == "library", e.title.casefold(), e.footprint)), self.query.get(), limit=300)
        self.tree.delete(*self.tree.get_children())
        for number, e in enumerate(self.shown):
            self.tree.insert("", "end", iid=str(number), tags=("evidence" if e.origin == "yours" else "row",),
                             values=(e.title, e.mode, e.footprint, {"yours": "yours", "file": "file"}.get(e.origin, "library")))

    def entry(self):
        chosen = self.tree.selection()
        return self.shown[int(chosen[0])] if chosen else None

    def chosen(self):
        entry = self.entry()
        self.chart.delete(*self.chart.get_children())
        if entry is None:
            return
        by_slot = {offset: name for name, offset in entry.profile["channels"].items() if offset}
        for slot in range(1, entry.footprint + 1):
            self.chart.insert("", "end", values=(slot, by_slot.get(slot, "not known: never driven")))
        from selection import free_address
        name = entry.profile["model"].split(" (")[0][:24].strip()
        try:
            universe, address = free_address(self.app.patch, 1, entry.footprint)
        except ValueError:
            universe, address = 1, 1
        for key, value in (("name", name), ("group", name), ("universe", universe), ("address", address)):
            self.fields[key].set(str(value))

    def planned(self):
        entry = self.entry()
        if entry is None:
            raise ValueError("Choose a light in the list first")
        try:
            count, universe, address = (int(self.fields[k].get()) for k in ("count", "universe", "address"))
        except ValueError:
            raise ValueError("How many, universe and first address are whole numbers") from None
        return plan(self.app.patch, entry.profile, self.fields["name"].get(), count, universe, address, self.fields["group"].get())

    def show_plan(self):
        try:
            made = self.planned()
        except ValueError as error:
            self.tell(str(error) + ".")
            return
        profile = self.entry().profile
        dimmer = " " + capabilities.sentence(profile["channels"], profile.get("kind"))
        self.tell(f"Set each light's own menu to {self.entry().footprint} channels and to its address: "
                  + ", ".join(f"{f.name} = {f.address}" + (f" on universe {f.universe}" if f.universe != 1 else "") for f in made[:10])
                  + (" …" if len(made) > 10 else ".") + dimmer, GOOD)

    def add(self):
        try:
            done = add(self.app, self.entry().profile if self.entry() else None, self.planned())
        except (OSError, ValueError) as error:
            self.tell(str(error) + ".")
            return
        self.app.patch_workspace.refresh(force=True)
        self.tell(f"{len(done)} added: {', '.join(done[:6])}{' …' if len(done) > 6 else ''}. They are dark and the show is in blackout. "
                  "Save the show, then test one light at a time.", GOOD)

    def take(self, entry):
        """A profile from a file or typed by hand: on top of the list, chosen."""
        self.files.insert(0, entry)
        self.query.set("")
        self.populate()
        place = str(self.shown.index(entry))
        self.tree.selection_set(place)
        self.tree.see(place)
        self.chosen()

    def import_file(self):
        path = filedialog.askopenfilename(parent=self.window, title="Import a fixture definition", filetypes=[
            ("Fixture definitions", "*.json *.gdtf *.qxf *.lightkeyproj *.lightkeyfxt"), ("All files", "*")])
        if path:
            self.read(path)

    def read(self, path):
        from fixture_catalog import entry_from_item
        from fixture_formats import read_profile_file
        try:
            items, skipped = read_profile_file(path)
            entries = [entry_from_item(item, "file") for item in items]
        except (OSError, ValueError, KeyError, TypeError) as error:
            messagebox.showerror("Import a fixture definition", str(error), parent=self.window)
            return
        for entry in reversed(entries):
            self.take(entry)
        left = f" {len(skipped)} could not be used: {skipped[0][0]} ({skipped[0][1]})." if skipped else ""
        if len(entries) > 1 or (entries and left):
            self.tell(f"Read: {len(entries)}. Choose the mode with the number of channels set in the light's own menu.{left}", GOOD)
        elif not entries:
            self.tell(f"No mode of that file can be used.{left}")

    def manual(self):
        from tkinter import simpledialog
        from profile_dialogs import open_profile_editor
        size = simpledialog.askinteger("Channels", "How many DMX channels does the light use in the mode set in its menu?", parent=self.window, minvalue=1, maxvalue=512)
        if size:
            def use(entry, _dialog):
                self.take(entry)
                return True
            self.editor = open_profile_editor(self.window, self.app, {"footprint": size}, use)


def open_add_lights(app):
    held = getattr(app, "add_lights", None)
    if held is not None and held.window.winfo_exists():
        held.window.destroy()                              # opened again: with the show and the profiles as they are now
    app.add_lights = AddLights(app)
    return app.add_lights
