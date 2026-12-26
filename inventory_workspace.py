"""Fixture inventory (Figma 90:1209): find, choose and change lights of a rig of any size.

Reached from Fixtures ("Inventory"); "Open controls" leads back there with the lights that are chosen. Looking never changes
anything: only clicks change the selection, and changes of the patch need the permission, blackout and output off."""
import csv
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import capacity
import design_system as ds
import group_paths
import selection
import ui_kit
from workbench import BAD, GOOD, WARN, Choices, Page, Table, card, field, room_for, say, side_by_side, tell
from workspace_layout import M, ScrollList

CAPTION = "Fixture Inventory"
SIZE = 200                                                  # lights on one page of the table
READY, UNPLACED, UNKNOWN, OVERLAP = "Ready", "No position", "No profile", "Overlap"
SHOWN = {"All": None, "Not placed": UNPLACED, "No profile": UNKNOWN, "Overlaps": OVERLAP}


def overlaps(fixtures):
    """The names of lights that share a channel with another one. One look at each light, however many there are."""
    found, last = set(), {}
    for f in sorted(fixtures, key=lambda f: (f.universe, f.address)):
        before = last.get(f.universe)
        if before is not None and f.address < before[0]:
            found.update((before[1], f.name))
        if before is None or f.address + f.footprint > before[0]:
            last[f.universe] = f.address + f.footprint, f.name
    return found


def describe(channels):
    """A light without a profile, by what its channels do: "LED bar · 8 segments"."""
    import fixture_pixels
    from patch_math import fixture_type
    segments = len(fixture_pixels.segments(channels))
    return fixture_type(channels) + (f" · {segments} segments" if segments else "")


class Facts:
    """What the page says about each light, worked out only after a change."""

    def __init__(self, app):
        self.app, self.entries = app, None
        self.held = self.profiles = self.unknown = self.lapped = self.words = None

    def look_again(self):
        self.entries = None

    def update(self):
        patch = self.app.patch
        held = list(patch.fixtures.values())
        if self.entries is not None and self.held == held:          # the same objects compare at once
            return False
        from fixture_catalog import load_catalog
        from profile_manager import in_use
        self.held, self.entries = held, load_catalog(include_library=False)[0]
        self.profiles, self.unknown, self.words = {}, set(), {}
        for use in in_use(patch, self.entries):
            title = use.title if use.known or use.names[0] in patch.rdm_fixtures else describe(use.channels)
            for name in use.names:
                self.profiles[name] = title
            if not use.known:
                self.unknown.update(use.names)
        self.lapped = overlaps(held)
        self.channels = sum(f.footprint for f in held)
        self.universes = len({f.universe for f in held})
        self.groups = {}
        for f in held:
            for group in (f.group, *(group_paths.above(f.group) if group_paths.BETWEEN in f.group else ())):
                self.groups[group] = self.groups.get(group, 0) + 1
        return True

    def state(self, name):
        """The first thing that needs somebody."""
        return OVERLAP if name in self.lapped else UNPLACED if name not in self.app.positions else UNKNOWN if name in self.unknown else READY

    def is_(self, name, wanted):
        return {OVERLAP: name in self.lapped, UNPLACED: name not in self.app.positions, UNKNOWN: name in self.unknown}.get(wanted, True)

    def said(self, f):
        """Everything one can search a light by: name, profile, group, "u3", "3.101", "ch24"."""
        words = self.words.get(f.name)
        if words is None:
            words = self.words[f.name] = f"{f.name} {self.profiles[f.name]} {f.group} u{f.universe} {f.universe}.{f.address} {f.universe}/{f.address:03} ch{f.footprint} ".casefold()
        return words


class Inventory:
    def __init__(self, tabs, app):
        self.app, self.facts = app, Facts(app)
        self.group, self.only, self.at, self.found, self.seen = "", "All", 0, [], None
        page = self.page = Page(tabs, CAPTION, "Program / fixtures", "Fixture inventory", "", 560)
        page.key("+  Add lights", self.add, primary=True)
        page.key("Profile library", lambda: app.open_profile_library())
        page.key("Export list", self.export)
        body = page.body
        left, middle, right = self.cards = card(body, "Find lights"), card(body, "Lights"), card(body, "Selected")
        beside = (0, 0, 1), (0, 1, 1), (0, 2, 1)
        side_by_side(body, self.cards, [(1240, beside, (268, 0, 276), (0,)), (1000, beside, (228, 0, 244), (0,)), (0, ((1, 0, 1), (0, 0, 2), (1, 1, 1)), (0, 0), (0,))])

        # Find lights
        self.query = tk.StringVar(body)
        self.search = field(left, "Name, profile, group or address", self.query, width=10)
        self.search.box.pack(fill="x", pady=(0, 9))
        ttk.Label(left, text="Show only", style="Fact.TLabel").pack(anchor="w", pady=(0, 4))
        self.choices = Choices(left, SHOWN, "All", self.show_only)
        ttk.Label(left, text="Groups", style="Fact.TLabel").pack(anchor="w", pady=(0, 4))
        hint = room_for(ttk.Label(left, style="Muted.TLabel", text="A group's master also works on every group inside it."), left)
        hint.pack(side="bottom", fill="x", pady=(8, 0))
        self.tree = ScrollList(left, M.panel)
        self.tree.frame.configure(height=ds.px(230), width=1)
        self.tree.frame.pack_propagate(False)
        self.tree.frame.pack(fill="both", expand=True)
        self.group_rows = {}

        # Lights
        import responsive
        holder, tools = responsive.shelf(middle)
        holder.pack(fill="x", pady=(0, 4))
        for text, tool in (("All", "All"), ("None", "None"), ("Invert", "Invert"), ("Odd", "Odd"), ("Even", "Even"), ("1st ½", "First half"), ("2nd ½", "Second half")):
            ttk.Button(tools, text=text, width=0, style="Tight.Compact.TButton", command=lambda t=tool: self.choose(t)).pack(side="left", padx=(0, 5), pady=(0, 5))
        for text, command in (("Clone", self.clone), ("Copy values", self.copy)):
            ttk.Button(tools, text=text, width=0, style="Tight.Compact.TButton", command=command).pack(side="left", padx=(0, 5), pady=(0, 5))
        self.highlight = ttk.Button(tools, text="Highlight", width=0, style="Tight.Compact.TButton", command=self.light_up)
        self.highlight.pack(side="left", pady=(0, 5))
        pages = ttk.Frame(middle)
        pages.pack(side="bottom", fill="x", pady=(9, 0))
        self.next = ttk.Button(pages, text="›", width=3, style="Compact.TButton", command=lambda: self.turn(1))
        self.next.pack(side="right")
        self.where = ttk.Label(pages, style="FactValue.TLabel", anchor="center", width=10)
        self.where.pack(side="right", padx=8)
        self.back = ttk.Button(pages, text="‹", width=3, style="Compact.TButton", command=lambda: self.turn(-1))
        self.back.pack(side="right")
        self.count = ttk.Label(pages, style="Fact.TLabel")
        self.count.pack(side="left")
        self.table = Table(middle, [("Light", 114), ("Profile", 170), ("Group", 108), ("U / address", 98), ("Channels", 86), ("State", 100)], rows=8, pick=self.picked,
                           empty="No light fits. Clear the search or choose another group.")
        self.table.pack(fill="both", expand=True)

        # Selected
        self.about = {name: ui_kit.fact_row(right, name) for name in ("Name", "Profile", "Universes", "Channels each", "Position")}
        for value in self.about.values():
            value.configure(width=16, anchor="e")
        self.group_name = tk.StringVar(body)
        self.group_box = field(right, "Group", self.group_name, ttk.Combobox, width=8)
        self.group_box.box.pack(fill="x", pady=(4, 9))
        self.group_box.bind("<Return>", lambda _e: self.regroup())
        self.group_box.bind("<<ComboboxSelected>>", lambda _e: self.regroup())
        self.keys = []
        for text, command, look in (("Change profile…", self.change_profile, "Compact.TButton"), ("Rename in order…", self.rename, "Compact.TButton"),
                                    ("Show on the stage", self.on_stage, "Compact.TButton"), ("Open controls", self.controls, "Primary.Compact.TButton")):
            key = ttk.Button(right, text=text, style=look, command=command)
            key.pack(fill="x", pady=(0, 9))
            self.keys.append(key)
        self.note = room_for(ttk.Label(right, style="Muted.TLabel", text="Values both profiles know are kept in the programmer and in every cue."), right)
        self.note.pack(fill="x", pady=(0, 9))
        self.keys.append(ttk.Button(right, text="Remove lights…", style="Compact.TButton", command=self.remove))
        self.keys[-1].pack(fill="x")
        self.status = room_for(ttk.Label(right, style="Muted.TLabel"), right)

        self.query.trace_add("write", lambda *_: self.go_to(0))
        ds.SYSTEM.listeners.append(self.scaled)
        page.frame.bind("<Map>", lambda e: self.facts.look_again() if e.widget is page.frame else None, add="+")
        page.every(400, self.refresh)

    # ----- what is shown -----
    def scaled(self, kind):
        if kind == "scale" and self.tree.frame.winfo_exists():
            self.tree.frame.configure(height=ds.px(230))

    def chosen(self):
        return list(self.app.programmer_targets()) if self.app.programmer_selected.get() else []

    def refresh(self):
        app, facts = self.app, self.facts
        fresh = facts.update()
        chosen = self.chosen()
        unplaced = sum(1 for f in facts.held if f.name not in app.positions)
        seen = (tuple(chosen), unplaced, self.query.get(), self.only, self.group, self.at)
        if not fresh and seen == self.seen:
            self.light_state()
            return
        self.seen = seen
        if fresh:
            if self.group not in facts.groups:
                self.group = ""
            self.draw_groups()
        needles, wanted = self.query.get().casefold().split(), SHOWN[self.only]
        self.found = [f for f in facts.held if (not self.group or group_paths.inside(f.group, self.group)) and (wanted is None or facts.is_(f.name, wanted))
                      and (not needles or all(n in facts.said(f) for n in needles))]
        pages = max(1, -(-len(self.found) // SIZE))
        self.at = min(self.at, pages - 1)
        first = self.at * SIZE
        rows = []
        for f in self.found[first:first + SIZE]:
            state = facts.state(f.name)
            rows.append((f.name, (f.name, facts.profiles[f.name], f.group, f"{f.universe} / {f.address:03}", str(f.footprint), state),
                         {5: {READY: GOOD, OVERLAP: BAD}.get(state, WARN)}))
        picked = set(chosen)
        self.table.show(rows, picked.intersection(row[0] for row in rows))
        say(self.page.words, f"{len(facts.held):,} lights · {facts.universes:,} universes · {facts.channels:,} channels · {len(chosen):,} selected")
        say(self.count, f"Lights {first + 1:,}–{first + len(rows):,} of {len(self.found):,} found" if rows else "0 lights found")
        say(self.where, f"{self.at + 1} of {pages}")
        self.back.state(["!disabled" if self.at else "disabled"])
        self.next.state(["!disabled" if self.at < pages - 1 else "disabled"])
        for name, row in self.group_rows.items():
            row.show(name == self.group)
        self.about_selected(chosen)
        self.light_state()

    def light_state(self):
        style = "Tight.Active.Compact.TButton" if getattr(self.app, "highlight", None) else "Tight.Compact.TButton"
        if str(self.highlight.cget("style")) != style:
            self.highlight.configure(style=style)

    def draw_groups(self):
        for child in self.tree.body.winfo_children():
            child.destroy()
        self.group_rows = {}
        for name in group_paths.all_groups(self.facts.held):
            row = self.group_rows[name] = GroupRow(self.tree.body, name, self.facts.groups[name], lambda n=name: self.show_group(n))
            row.pack(fill="x", pady=(0, 4))
        self.group_box.configure(values=list(self.group_rows))

    def about_selected(self, chosen):
        fixtures, facts = self.app.patch.fixtures, self.facts
        lights = [fixtures[n] for n in chosen]
        same = lambda values: next(iter(values)) if len(values) == 1 else "Mixed" if values else "—"
        self.cards[2].title.configure(text=f"Selected · {len(lights):,} light{'' if len(lights) == 1 else 's'}" if lights else "Nothing selected")
        placed = sum(1 for n in chosen if n in self.app.positions)
        for name, value in (("Name", same({f.name for f in lights})), ("Profile", same({facts.profiles[f.name] for f in lights})),
                            ("Universes", capacity.universe_spans({f.universe for f in lights}) or "—"), ("Channels each", same({str(f.footprint) for f in lights})),
                            ("Position", f"{placed:,} of {len(lights):,}" if lights else "—")):
            say(self.about[name], value if len(value) <= 18 else value[:17].rstrip(" ,·") + "…")
        if self.group_box.focus_get() is not self.group_box:
            self.group_name.set(same({f.group for f in lights}) if lights else "")
        for key in (*self.keys, self.group_box):
            key.state(["!disabled" if lights else "disabled"])

    def tell(self, words):
        tell(self.status, words, pady=(9, 0))

    # ----- finding -----
    def go_to(self, page):
        self.at = page
        if self.page.frame.winfo_viewable():
            self.refresh()

    def turn(self, step):
        self.table.first = 0
        self.go_to(max(0, self.at + step))

    def show_only(self, name):
        self.only = name
        self.choices.show(name)
        self.go_to(0)

    def show_group(self, name):
        self.group = "" if name == self.group else name
        self.go_to(0)

    def show(self, names):
        """The lights that are chosen elsewhere, from the first one on."""
        self.query.set("")
        self.only, self.group = "All", ""
        self.choices.show("All")
        order = {f.name: i for i, f in enumerate(self.app.patch.fixtures.values())}
        first = min((order[n] for n in names if n in order), default=0)
        self.at = first // SIZE
        self.app.select_workspace(CAPTION, "Fixtures")
        self.page.frame.update_idletasks()
        self.refresh()
        if self.table.rows:
            self.table.see(self.table.rows[min(first % SIZE, len(self.table.rows) - 1)][0])

    # ----- choosing -----
    def picked(self, names, more):
        here = {row[0] for row in self.table.rows}
        before = self.chosen()
        kept = [n for n in before if (more and n not in here) or n in names]
        held = set(kept)
        self.app.set_selection(kept + [n for n in names if n not in held])
        self.refresh()

    def choose(self, tool):
        self.app.set_selection(selection.apply_tool(tool, self.chosen(), {f.name: None for f in self.found}))
        self.refresh()

    # ----- changing -----
    def attempt(self, title, action):
        """Run a change; what stands in its way is said here and in a window."""
        try:
            words = action()
        except (OSError, ValueError) as error:
            messagebox.showerror(title, str(error), parent=self.app.r)
            self.tell(str(error))
            return False
        self.after(words)
        return True

    def after(self, words):
        reload = getattr(self.app, "installation_reload", None)
        if reload:
            reload()
        self.app.refresh_table()
        self.app.patch_workspace.refresh(force=True)
        self.facts.look_again()
        self.refresh()
        self.tell(words)

    def regroup(self):
        import light_changes
        names, group = self.chosen(), self.group_name.get()
        if not names or group in ("Mixed", ""):
            return
        self.attempt("Group", lambda: f"{light_changes.set_group(self.app, names, group):,} lights are in {group} now.")
        self.app.refresh_groups()

    def rename(self):
        import light_changes
        names = self.chosen()
        first = simpledialog.askstring("Rename in order", f"Name of the first light. The other {len(names) - 1:,} count on, in the order they were selected:"
                                       if len(names) > 1 else "New name:", initialvalue=names[0], parent=self.app.r)
        if first:
            def go():
                made = light_changes.rename_in_order(self.app, names, first)
                return f"{len(made):,} renamed: {made[0]}" + (f" to {made[-1]}." if len(made) > 1 else ".")
            self.attempt("Rename in order", go)

    def remove(self):
        import light_changes
        names = self.chosen()
        try:
            light_changes.allowed(self.app)
        except ValueError as error:
            messagebox.showerror("Remove lights", str(error), parent=self.app.r)
            return
        cues = light_changes.mentions(self.app, names)
        if messagebox.askyesno("Remove lights", f"Take {len(names):,} light{'' if len(names) == 1 else 's'} out of this show"
                               + (f", with the values that {cues} cue{'s hold' if cues != 1 else ' holds'} for them" if cues else "")
                               + "?\n\nThis cannot be undone here. The show file on the disk stays as it is until you save.", parent=self.app.r):
            self.attempt("Remove lights", lambda: f"{light_changes.remove_lights(self.app, names):,} removed.")

    def change_profile(self):
        from fixture_catalog import load_catalog
        from profile_dialogs import open_profile_chooser, open_profile_editor
        names = self.chosen()
        sizes = [self.app.patch.fixtures[n].footprint for n in names]
        size = max(set(sizes), key=sizes.count)
        what = {"manufacturer": "Another profile for", "model": f"{len(names):,} light{'' if len(names) == 1 else 's'}", "footprint": size}

        def use(entry, dialog):
            return self.use_profile(names, entry.profile, dialog)
        self.chooser = open_profile_chooser(self.app.r, self.app, what, load_catalog()[0], use, lambda _initial: open_profile_editor(self.app.r, self.app, {"footprint": size}, use))

    def use_profile(self, names, profile, parent=None):
        import profile_manager
        from add_lights import corrected
        from profile_library import load_profiles, save_profile, user_directory
        parent = parent or self.app.r
        try:
            yours = load_profiles((user_directory(),))[0]
            if corrected(profile, yours):
                raise ValueError(f"You have your own, corrected profile for {profile['manufacturer']} {profile['model']}. Choose that one")
            planned = profile_manager.plan(self.app.patch, self.app.cues, names, profile)
            words = [f"Give {len(planned.fixtures):,} light{'' if len(planned.fixtures) == 1 else 's'} the profile {profile['manufacturer']} {profile['model']}, {profile['footprint']} channels?"]
            if planned.moved:
                words.append(f"{planned.moved:,} take another DMX address, because the new profile is larger. Set it on the lights too.")
            if planned.cue_values:
                words.append(f"{planned.cue_values:,} values in cues belong to channels the new profile has not, and are dropped.")
            if not messagebox.askyesno("Change profile", "\n\n".join(words), parent=parent):
                return False
            profile_manager.change(self.app, planned)
            if not any(p["channels"] == profile["channels"] and p["footprint"] == profile["footprint"] for p in yours):
                save_profile(profile)
        except (OSError, ValueError) as error:
            messagebox.showerror("Change profile", str(error), parent=parent)
            return False
        self.after(f"{len(planned.fixtures):,} lights have the new profile. The show is in blackout.")
        return True

    def clone(self):
        names = self.chosen()
        if not names:
            self.tell("Select the lights to clone.")
            return
        copies = simpledialog.askinteger("Clone lights", f"How many copies of {'this light' if len(names) == 1 else f'these {len(names):,} lights'}? Each goes to the next free address, "
                                         "dark until you use it.", initialvalue=1, minvalue=1, parent=self.app.r)
        if copies:
            self.app.clone_selected(copies)
            self.refresh()

    def copy(self):
        names = self.chosen()
        if len(names) < 2:
            self.tell("Select the light to copy from first, then the lights to copy to.")
            return
        self.app.copy_from_first()
        self.tell(f"{names[0]}'s values are on {len(names) - 1:,} more.")

    def light_up(self):
        self.app.toggle_highlight()
        self.light_state()

    def add(self):
        self.app.select_workspace("Bulk Patch", "Patch")

    # ----- leaving -----
    def controls(self):
        self.app.select_workspace("Fixtures", "Fixtures")

    def on_stage(self):
        names = self.chosen()
        if names:
            self.app.inspected_fixture = names[0]
        self.app.select_workspace("Enterprise programmer", "Visualizer")

    def export(self, path=None):
        """Every light that was found, on all pages."""
        path = path or filedialog.asksaveasfilename(parent=self.app.r, title="Export list", defaultextension=".csv", initialfile="fixture-inventory.csv", filetypes=(("CSV", "*.csv"),))
        if not path:
            return None
        self.facts.update()
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                lines = csv.writer(handle)
                lines.writerow(("Light", "Profile", "Group", "Universe", "Address", "Channels", "State"))
                lines.writerows((f.name, self.facts.profiles[f.name], f.group, f.universe, f.address, f.footprint, self.facts.state(f.name)) for f in self.found)
        except OSError as error:
            messagebox.showerror("Export list", str(error), parent=self.app.r)
            return None
        self.tell(f"{len(self.found):,} lights written.")
        return path


class GroupRow(tk.Frame):
    """A group with its number of lights, further in for each group it lies in."""

    def __init__(self, parent, name, count, command):
        super().__init__(parent, background=M.panel, highlightthickness=1, highlightbackground=M.panel, highlightcolor=M.accent, takefocus=True, cursor="hand2")
        self.on = False
        steps = name.split(group_paths.BETWEEN)
        font = str(ds.font("label"))
        self.number = tk.Label(self, text=f"{count:,}", background=M.panel, foreground=M.muted, font=font)
        self.number.pack(side="right", padx=(6, 10), pady=4)
        self.name = tk.Label(self, text=steps[-1], background=M.panel, foreground=M.text, font=font, anchor="w", width=1)
        self.name.pack(side="left", fill="x", expand=True, padx=(10 + 18 * (len(steps) - 1), 0), pady=4)
        for widget in (self, self.number, self.name):
            widget.bind("<Button-1>", lambda _e: command())
        for sequence in ("<Return>", "<space>"):
            self.bind(sequence, lambda _e: command())

    def show(self, on):
        if on == self.on:
            return
        self.on = on
        fill = M.accent_soft if on else M.panel
        self.configure(background=fill, highlightbackground=M.accent if on else M.panel)
        for widget in (self.number, self.name):
            widget.configure(background=fill)


def build_inventory(tabs, app):
    app.inventory = Inventory(tabs, app)
    return app.inventory
