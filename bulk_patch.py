"""Bulk patch (Figma 90:1483): hundreds of lights at once, with everything one should know before they join the show.

Reached from Patch ("Bulk patch") and from the inventory. Typing only plans; "Patch ... lights" does it, all or none, in blackout.
Nothing is sent. The rules are those of "+ Add lights" (add_lights.py), which stays for a few lights and for makers' files."""
import math
import tkinter as tk
from tkinter import messagebox, ttk

import add_lights
import capacity
import design_system as ds
import ui_kit
from workbench import BAD, GOOD, Choices, Page, Table, card, field, room_for, say, side_by_side
from workspace_layout import M

CAPTION = "Bulk Patch"
ORDERS = ("Row by row", "Snake", "Columns")
ACROSS, DOWN = 20, 3
SHOWN = ACROSS * DOWN                                        # universes in the map
PLACE = .12, .88, .34, .66                                   # the part of the stage plan where new lights are drawn


def arranged(names, order):
    """{name: (x, y)} on the stage plan: a block, filled in the order that was chosen. A drawing, not where the lights hang."""
    columns = max(1, math.ceil((len(names) * 2.4) ** .5))
    rows = max(1, math.ceil(len(names) / columns))
    left, right, top, bottom = PLACE
    found = {}
    for i, name in enumerate(names):
        row, column = (i % rows, i // rows) if order == "Columns" else divmod(i, columns)
        if order == "Snake" and row % 2:
            column = columns - 1 - column
        found[name] = round(left + (right - left) * (column + .5) / columns, 6), round(top + (bottom - top) * (row + .5) / rows, 6)
    return found


class BulkPatch:
    def __init__(self, tabs, app):
        self.app, self.order, self.made, self.trouble = app, ORDERS[0], [], ""
        self.entries, self.found, self.drawn, self.job, self.filled = [], [], None, None, {}
        page = self.page = Page(tabs, CAPTION, "Setup / DMX addressing", "Bulk patch", "Add hundreds of lights at once · nothing is sent and nothing changes until you press Patch", 700)
        self.button = page.key("Patch lights", self.patch, primary=True)
        page.key("Import a list…", self.import_list)
        body = page.body
        one, two, three = card(body, "1  Which light?"), card(body, "2  How many, and where?"), card(body, "3  Check")
        self.map_card, self.list_card = card(body, "Universes"), card(body, "What will be patched")
        side_by_side(body, (one, two, three, self.map_card, self.list_card),
                     [(1000, ((0, 0, 1), (0, 1, 1), (0, 2, 1), (1, 0, 3), (2, 0, 3)), (0, 0, 0), (0, 2)),
                      (0, tuple((line, 0, 1) for line in range(5)), (0,), (0, 4))])

        self.query = tk.StringVar(body)
        self.search = field(one, "Search profiles", self.query, width=10)
        self.search.box.pack(fill="x", pady=(0, 9))
        self.warning = room_for(ttk.Label(one, style="Status.TLabel", text="Choose a light."), one)
        self.warning.pack(side="bottom", fill="x", pady=(9, 0))
        self.profiles = Table(one, [("Profile", 232), ("Channels", 82), ("From", 64)], rows=4, pick=self.picked, empty="No profile has these words. “+ Add lights” reads a maker's file.")
        self.profiles.pack(fill="both", expand=True)
        self.entry = None

        self.fields = {}
        grid = ttk.Frame(two)
        grid.pack(fill="x")
        for column in range(3):
            grid.columnconfigure(column, weight=1, uniform="fields")
        for key, words, first, row, column, span in (("count", "Lights", "1", 0, 0, 1), ("name", "Name", "", 0, 1, 2), ("universe", "First universe", "1", 1, 0, 1),
                                                     ("address", "First address", "1", 1, 1, 1), ("gap", "Gap", "0", 1, 2, 1), ("group", "Group", "", 2, 0, 3)):
            value = self.fields[key] = tk.StringVar(body, first)
            box = field(grid, words, value, ttk.Combobox if key == "group" else ttk.Entry, width=6)
            box.box.grid(row=row, column=column, columnspan=span, sticky="ew", padx=(10 if column else 0, 0), pady=(0, 9))
            value.trace_add("write", lambda *_: self.later())
            if key == "group":
                self.groups = box
        self.orders = Choices(two, ORDERS, self.order, self.set_order)
        self.hint = room_for(ttk.Label(two, style="Muted.TLabel"), two)
        self.hint.pack(fill="x")

        box = ui_kit.Metric(three, "Universes used")
        box.pack(fill="x", pady=(0, 9))
        self.used, self.span = box.value, box.detail
        self.facts = {name: ui_kit.fact_row(three, name) for name in ("Channels", "Overlaps", "Free universes left after it", "Interface for these universes")}
        self.why = room_for(ttk.Label(three, style="Status.TLabel"), three)
        self.route = ttk.Button(three, text="Choose network route…", style="Compact.TButton", command=self.choose_route)
        self.route.pack(fill="x", pady=(9, 0))

        self.map = tk.Canvas(self.map_card, background=M.panel, highlightthickness=0, borderwidth=0, width=1, height=ds.px(40 * DOWN), cursor="hand2")
        self.map.pack(fill="x")
        for words, fill in (("Free", M.control), ("These lights, partly filled", M.muted), ("These lights", M.accent), ("In use", M.accent_soft)):
            tk.Label(self.map_card.head, text=words, background=M.panel, foreground=M.muted, font=str(ds.font("secondary"))).pack(side="right", padx=(6, 0))
            tk.Frame(self.map_card.head, background=fill, highlightthickness=1, highlightbackground=M.border, width=ds.px(14), height=ds.px(14)).pack(side="right", padx=(18, 0))
        self.map.bind("<Configure>", lambda _e: self.draw_map(force=True))
        self.map.bind("<Button-1>", self.click_map)
        self.preview = Table(self.list_card, [("Light", 162), ("Profile", 272), ("Group", 202), ("Universe", 122), ("Address", 122), ("Channels", 122), ("State", 240)], rows=3,
                             empty="Choose a light and say how many.")
        self.preview.pack(fill="both", expand=True)

        self.query.trace_add("write", lambda *_: self.fill())
        ds.SYSTEM.listeners.append(lambda kind: self.map.winfo_exists() and (self.map.configure(height=ds.px(40 * DOWN)), self.draw_map(force=True)))
        page.frame.bind("<Map>", self.opened, add="+")
        page.every(1000, self.look)

    # ----- which light -----
    def opened(self, event):
        if event.widget is not self.page.frame:
            return
        from fixture_catalog import load_catalog
        import group_paths
        self.entries = sorted(load_catalog()[0], key=lambda e: (e.origin == "library", e.title.casefold(), e.footprint))
        self.groups.configure(values=group_paths.all_groups(self.app.patch.fixtures.values()))
        self.fill()
        self.later()

    def fill(self):
        from fixture_catalog import search
        self.found = search(self.entries, self.query.get(), limit=300)
        rows = [(str(i), (e.title + (f" · {e.mode}" if e.mode else ""), str(e.footprint), "yours" if e.origin == "yours" else "library"), {}) for i, e in enumerate(self.found)]
        held = next((str(i) for i, e in enumerate(self.found) if e is self.entry), None)
        self.profiles.show(rows, {held} if held else ())

    def picked(self, names, _more):
        if names:
            self.take(self.found[int(names[-1])])

    def take(self, entry):
        """A profile is chosen: name, group and the next free place are proposed, all of them can be changed."""
        self.entry = entry
        name = entry.profile["model"].split(" (")[0][:24].strip()
        try:
            universe, address = capacity.free_place(capacity.occupancy(self.app.patch.fixtures.values()), entry.footprint)
        except ValueError:
            universe, address = 1, 1
        proposed = {"universe": str(universe), "address": str(address), "name": name, "group": name}
        for key, value in proposed.items():
            now = self.fields[key].get()
            if key in ("universe", "address") or not now or now == self.filled.get(key):       # what somebody typed stays
                self.fields[key].set(value)
        self.filled = proposed
        self.fill()
        self.later()

    # ----- how many, and where -----
    def set_order(self, order):
        self.order = order
        self.orders.show(order)
        self.later()

    def later(self):
        if self.job is None:
            self.job = self.page.frame.after(120, self.plan)

    def planned(self):
        if self.entry is None:
            raise ValueError("Choose a light first")
        try:
            count, universe, address, gap = (int(self.fields[k].get().replace(",", "")) for k in ("count", "universe", "address", "gap"))
        except ValueError:
            raise ValueError("Lights, universe, address and gap are whole numbers") from None
        return add_lights.plan(self.app.patch, self.entry.profile, self.fields["name"].get(), count, universe, address, self.fields["group"].get(), gap)

    def plan(self):
        self.job = None
        try:
            self.made, self.trouble = self.planned(), ""
        except ValueError as error:
            self.made, self.trouble = [], str(error)
        self.show()

    def look(self):
        """The show or the routes may have changed on another page."""
        seen = len(self.app.patch.fixtures), self.app.show_name.get()
        if seen != getattr(self, "seen", None):
            self.seen = seen
            self.later()
        self.show_route()

    def show(self):
        made, entry = self.made, self.entry
        count = len(made)
        say(self.button, f"Patch {count:,} light{'' if count == 1 else 's'}" if made else "Patch lights")
        self.button.state(["!disabled" if made else "disabled"])
        say(self.warning, f"Set each light's own menu to {entry.footprint} channels." if entry else "Choose a light in the list.")
        universes = sorted({f.universe for f in made})
        say(self.used, f"{len(universes):,}" if made else "—")
        say(self.span, "" if not made else f"Universe {universes[0]}" + (f" to {universes[-1]}" if len(universes) > 1 else ""))
        before = {f.universe for f in self.app.patch.fixtures.values()}
        say(self.facts["Channels"], f"{sum(f.footprint for f in made):,}" if made else "—")
        clash = "already there" in self.trouble
        say(self.facts["Overlaps"], "None" if made else "Yes" if clash else "—")
        say(self.facts["Free universes left after it"], f"{capacity.UNIVERSES - len(before.union(universes)):,}")
        if self.trouble and entry is not None:
            say(self.why, self.trouble + ".")
            if not self.why.winfo_manager():
                self.why.pack(fill="x", pady=(4, 0), before=self.route)
        elif self.why.winfo_manager():
            self.why.pack_forget()
        if entry is not None:
            try:
                gap = max(0, int(self.fields["gap"].get()))
            except ValueError:
                gap = 0
            fits = add_lights.per_universe(entry.footprint, gap)
            left = capacity.SLOTS - fits * entry.footprint - (fits - 1) * gap
            say(self.hint, f"A light never crosses a universe: {fits} fit{'s' if fits == 1 else ''} in each, {left} channel{'' if left == 1 else 's'} stay{'s' if left == 1 else ''} free. "
                           "The order is only how the stage plan draws them.")
        rows = []
        if made:
            title = entry.title
            line = lambda key, f, name, universe, address: (key, (name, title, f.group, universe, address, str(f.footprint), "Fits"), {6: GOOD})
            rows.append(line("first", made[0], made[0].name, str(made[0].universe), f"{made[0].address:03}"))
            if count == 3:
                rows.append(line("middle", made[1], made[1].name, str(made[1].universe), f"{made[1].address:03}"))
            elif count > 3:
                last = made[-2]
                spans = f"{made[1].universe}" if made[1].universe == last.universe else f"{made[1].universe}–{last.universe}"
                tail = last.name.rpartition(" ")[2] if last.name.rpartition(" ")[2].isdigit() else last.name
                rows.append(line("middle", made[1], f"{made[1].name} … {tail}", spans, f"{made[1].address:03} …"))
            if count > 1:
                rows.append(line("last", made[-1], made[-1].name, str(made[-1].universe), f"{made[-1].address:03}"))
        elif self.trouble and entry is not None:
            rows.append(("no", (self.fields["name"].get(), entry.title, self.fields["group"].get(), self.fields["universe"].get(), self.fields["address"].get(), str(entry.footprint), "Does not fit"), {6: BAD}))
        self.preview.show(rows)
        self.draw_map()
        self.show_route()

    # ----- the map -----
    def window(self):
        """The first universe in the map: sixty at a time."""
        try:
            first = max(1, int(self.fields["universe"].get()))
        except ValueError:
            first = 1
        return (min(first, capacity.UNIVERSES) - 1) // SHOWN * SHOWN + 1

    def draw_map(self, force=False):
        start = self.window()
        used = {f.universe for f in self.app.patch.fixtures.values() if start <= f.universe < start + SHOWN}
        filled = {}
        for f in self.made:
            if start <= f.universe < start + SHOWN:
                filled[f.universe] = filled.get(f.universe, 0) + 1
        most = max(filled.values(), default=0)
        look = start, frozenset(used), tuple(sorted(filled.items()))
        canvas, width = self.map, self.map.winfo_width()
        if width < 2 or look == self.drawn and not force:
            return
        self.drawn = look
        last = min(start + SHOWN - 1, capacity.UNIVERSES)
        self.map_card.title.configure(text=f"Universes {start:,}–{last:,}")
        canvas.delete("all")
        step, high, gap = width / ACROSS, ds.px(34), ds.px(6)
        font = str(ds.font("field"))
        looks = ((M.accent_soft, M.border, M.text), (M.accent, M.accent, M.accent_text), (M.muted, M.muted, M.accent_text), (M.control, M.border, M.text))      # as in the title line
        for i in range(last - start + 1):
            number, row, column = start + i, i // ACROSS, i % ACROSS
            kind = (1 if filled[number] == most else 2) if number in filled else 0 if number in used else 3
            fill, line, ink = looks[kind]
            x, y = column * step, row * (high + gap)
            canvas.create_rectangle(x + 1, y + 1, x + step - gap, y + high, fill=fill, outline=line)
            canvas.create_text(x + (step - gap) / 2, y + high / 2, text=str(number), fill=ink, font=font)

    def click_map(self, event):
        """A universe that is clicked becomes the first one."""
        column, row = int(event.x // (self.map.winfo_width() / ACROSS)), int(event.y // (ds.px(34) + ds.px(6)))
        number = self.window() + row * ACROSS + column
        if 0 <= column < ACROSS and 0 <= row < DOWN and number <= capacity.UNIVERSES:
            self.fields["universe"].set(str(number))
            self.fields["address"].set("1")

    # ----- where they go out -----
    def show_route(self):
        hardware, universes = self.app.network_routing.hardware, sorted({f.universe for f in self.made})
        if not universes:
            say(self.facts["Interface for these universes"], "—")
            return
        assignments = hardware.snapshot()[2]
        given = [u for u in universes if u in assignments]
        if not given:
            words = "Not chosen yet"
        elif len(given) < len(universes):
            words = f"{len(given):,} of {len(universes):,} chosen"
        else:
            words = "Chosen" if len({assignments[u].key for u in given}) == 1 else f"{len({assignments[u].key for u in given})} lines"
        say(self.facts["Interface for these universes"], words)

    def choose_route(self):
        universes = sorted({f.universe for f in self.made})
        self.app.network_routing.new_line("sACN", capacity.universe_spans(universes))
        self.app.select_workspace("Network Routing", "Hardware")

    def import_list(self):
        self.app.import_fixture_patch()
        self.later()

    def patch(self):
        self.plan()                                          # as the show is now
        if not self.made:
            return
        made, order, app = self.made, self.order, self.app
        try:
            done = add_lights.add(app, self.entry.profile, made)
        except (OSError, ValueError) as error:
            messagebox.showerror("Patch lights", f"{error}.", parent=app.r)
            return
        app.positions.update(arranged(done, order))
        app.stage_render_key = None
        app.set_selection(done)
        app.refresh_groups()
        self.entry = None
        app.inventory.facts.look_again()
        self.plan()
        self.fill()
        say(self.warning, f"{len(done):,} lights added and selected. They are dark and the show is in blackout. Save the show, then test one light at a time.")


def build_bulk_patch(tabs, app):
    app.bulk_patch = BulkPatch(tabs, app)
    return app.bulk_patch
