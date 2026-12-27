"""Patch workspace (Figma frame 53:978), built from the show's real patch.

Summary cards, a DMX channel map coloured by fixture, the universe list, output
routing from the reviewed Installation Output configuration, and the fixture
assignments of the selected universe. Viewing never changes the patch; edits go
through the existing import / bulk edit path, which keeps its checks.
"""
from dataclasses import replace
import tkinter as tk
import ui_kit
from tkinter import font as tkfont, messagebox, ttk

import design_system
from enterprise_controls import tile_name
from enterprise_theme import workspace_header
from patch_math import suggest_moves, universe_usage

from depth_theme import mix

# The fixture hues, half way to the card, so the numbers read and a conflict (red) stands out.
FIXTURE_COLORS = tuple(mix(hue, "#0d1823", .38) for hue in ("#2f7d84", "#4d5fb8", "#7b52b8", "#2f8a6a", "#8a6a2f", "#3c6fa0", "#8a3f6a", "#5a7d2f"))
CONFLICT, EMPTY, CANVAS = "#a8283f", "#1a2836", "#0a1520"
COLUMNS, ROWS = 32, 8


def remembered_routes(app=None):
    """Reviewed Installation Output routes plus USB routes assigned in Hardware Manager."""
    try:
        import installation_store
        routes = installation_store.stored_routes()
    except Exception:
        routes = {}
    hardware = getattr(app, "hardware", None)
    if hardware is not None:
        try:
            routes.update(hardware.routes()[0])
        except Exception:
            pass
    return routes


def legend_count(needs, more, room, limit=6):
    """How many legend names fit in ``room`` pixels (None: not laid out yet), leaving space for the
    "+N more" note whenever some names are left out."""
    count = min(limit, len(needs))
    while room is not None and count and sum(needs[:count]) + (more if count < len(needs) else 0) > room:
        count -= 1
    return count


class PatchWorkspace:
    def __init__(self, page, app, import_patch, export_patch):
        self.app = app
        self.universe = tk.IntVar(value=1)
        self.page_start = 1
        self.selected = None
        self.signature = None
        actions = workspace_header(page, "Setup / DMX addressing", "Patch",
                                   "Assign fixture addresses and inspect channel usage across DMX universes.")
        ttk.Button(actions, text="Export", style="Compact.TButton",
                   command=export_patch).pack(side="right", padx=(8, 0))
        ttk.Button(actions, text="Review RDM mapping", style="Compact.TButton",
                   command=self.review_rdm_mapping).pack(side="right", padx=(8, 0))
        ttk.Button(actions, text="Import RDM", style="Compact.TButton",
                   command=self.import_rdm).pack(side="right", padx=(8, 0))
        ttk.Button(actions, text="Import / bulk edit", style="Compact.TButton",
                   command=import_patch).pack(side="right", padx=(8, 0))
        ttk.Button(actions, text="+ Add lights", style="Primary.Compact.TButton",
                   command=self.add_lights).pack(side="right")
        ttk.Button(actions, text="From Lightkey…", style="Compact.TButton", command=self.from_lightkey).pack(side="right", padx=(0, 8))
        ttk.Button(actions, text="Bulk patch", style="Compact.TButton",
                   command=lambda: app.select_workspace("Bulk Patch", "Patch")).pack(side="right", padx=(0, 8))

        figures = ui_kit.metric_row(page, ("Selected universe", "Assigned addresses", "Patched fixtures", "Address conflicts"))
        self.cards = {name: (box.value, box.detail) for name, box in figures.items()}

        middle = ttk.Frame(page)
        middle.pack(fill="both", expand=True, padx=8, pady=(0, 12))
        chart = ui_kit.Panel(middle, text="DMX channel map")
        chart.pack(side="left", fill="both", expand=True)
        tools = ttk.Frame(chart)
        tools.pack(fill="x")
        ttk.Label(tools, text="Universe", style="Muted.TLabel").pack(side="left")
        self.universe_box = ttk.Spinbox(tools, from_=1, to=32768, textvariable=self.universe, width=6)
        self.universe_box.pack(side="left", padx=(4, 10))
        self.range_buttons = {}
        for start, label in ((1, "001–256"), (257, "257–512")):
            button = ttk.Button(tools, text=label, style="Compact.TButton", command=lambda s=start: self.set_page(s))
            button.pack(side="left", padx=1)
            self.range_buttons[start] = button
        ttk.Label(tools, text=f"{COLUMNS} addresses per row", style="Muted.TLabel").pack(side="right")
        import fluid_text
        fluid_text.flow(tools)
        self.map = tk.Canvas(chart, height=ROWS * 26 + 8, background=CANVAS, highlightthickness=0)
        # Only a new size redraws (the size is part of the refresh signature). On macOS a child also gets
        # <Configure> when it merely moves; a forced refresh there rebuilt the page inside its own
        # layout, which moved the map again, and opening Patch froze the console.
        self.map.bind("<Configure>", lambda _e: self.refresh())
        self.map.bind("<Button-1>", self.click_map)
        self.legend = ttk.Frame(chart)
        self.legend.pack(side="bottom", fill="x")          # before the map, which gives way on a short window
        self.map.pack(fill="both", expand=True, pady=(6, 4))

        # Packed before the map, so on a narrow window the map (which redraws to its width) gives
        # way and the universe and routing cards keep theirs; the column scrolls when the window
        # is short (they were cut off at 1280x720, 125 %).
        from enterprise_theme import scroll_column
        side_shell, side = scroll_column(middle, "right", 316)
        side_shell.pack_configure(padx=(12, 0), before=chart.shell)
        universes = ui_kit.Panel(side, text="Universes")
        universes.pack(fill="x")
        self.universe_list = ttk.Frame(universes)
        self.universe_list.pack(fill="x")
        routing = ui_kit.Panel(side, text="Output routing")
        routing.pack(fill="x", pady=(12, 0))
        self.routing_rows = {}
        for label in ("Protocol", "Output node", "Universe"):
            self.routing_rows[label] = ui_kit.fact_row(routing, label)
        ttk.Button(routing, text="Edit routing", style="Compact.TButton",
                   command=self.edit_routing).pack(anchor="w", pady=(6, 0))
        self.fix_box = ui_kit.Panel(side, text="Suggested fix")
        self.fix_title = ttk.Label(self.fix_box, style="CardTitle.TLabel", wraplength=280, justify="left")
        self.fix_title.pack(anchor="w")
        self.fix_detail = ttk.Label(self.fix_box, style="Muted.TLabel", wraplength=280, justify="left")
        self.fix_detail.pack(anchor="w", pady=(2, 6))
        self.fix_button = ttk.Button(self.fix_box, text="Apply suggested fix", style="Active.Compact.TButton",
                                     command=self.apply_fix)
        self.fix_button.pack(anchor="w")
        self.moves = []

        table_frame = ui_kit.Panel(page, text="Fixture assignments")
        table_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.table = ttk.Treeview(table_frame, columns=("group", "range", "channels", "status"),
                                  show="tree headings", height=7, selectmode="browse")
        self.table.heading("#0", text="Fixture", anchor="w")
        self.table.column("#0", width=180)
        for column, label, width in (("group", "Group", 140), ("range", "DMX range", 120),
                                     ("channels", "Channels", 80), ("status", "Status", 120)):
            self.table.heading(column, text=label, anchor="w")
            self.table.column(column, width=width, stretch=column == "group")
        self.table.tag_configure("conflict", foreground="#ff8a9a")
        self.table.pack(fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.select_row)
        self.universe.trace_add("write", lambda *_: self.refresh(force=True))
        self.tick()

    # ----- state ------------------------------------------------------
    def current_universe(self):
        try:
            return max(1, int(self.universe.get()))
        except (tk.TclError, ValueError):
            return 1

    def set_page(self, start):
        self.page_start = start
        self.refresh(force=True)

    def tick(self):
        try:
            if self.map.winfo_viewable():
                self.refresh()
        except tk.TclError:
            return
        self.map.after(1000, self.tick)

    def from_lightkey(self):
        from lightkey_patch import open_lightkey_patch
        return open_lightkey_patch(self.app)

    def add_lights(self):
        from add_lights import open_add_lights
        return open_add_lights(self.app)

    def import_rdm(self):
        from rdm_import_workspace import open_rdm_import
        open_rdm_import(self.app)

    def review_rdm_mapping(self):
        from rdm_import_workspace import open_mapping_review
        open_mapping_review(self.app)

    def refresh(self, force=False):
        app = self.app
        fixtures = list(app.patch.fixtures.values())
        universe = self.current_universe()
        session = getattr(app, "installation_session", None)
        live = set(getattr(session, "last_written_frames", {})) if session else set()
        routes = remembered_routes(app)
        signature = (tuple((f.name, f.universe, f.address, f.footprint, f.group) for f in fixtures), universe,
                     self.page_start, self.selected, frozenset(live), tuple(sorted(routes)),
                     self.map.winfo_width(), self.map.winfo_height(), design_system.SYSTEM.scale)
        if signature == self.signature and not force:
            return
        self.signature = signature
        members, slots, conflicts = universe_usage(fixtures, universe)
        used = len(slots)
        route = routes.get(str(universe))
        route_text = f"{route['protocol']} · {'output live' if universe in live else 'reviewed route'}" if route \
            else "No reviewed output route"
        cards = {"Selected universe": (f"U{universe:02}", route_text),
                 "Assigned addresses": (f"{used} / 512", f"{512 - used} addresses available"),
                 "Patched fixtures": (str(len(members)), f"On universe {universe:02}"),
                 "Address conflicts": (str(len(conflicts)), "No overlaps in this universe" if not conflicts
                                       else "Fixtures share addresses: fix before output")}
        for name, (value, detail) in cards.items():
            value_label, detail_label = self.cards[name]
            value_label.configure(text=value)
            detail_label.configure(text=detail)
        self.cards["Address conflicts"][0].configure(foreground="#ff8a9a" if conflicts else "#5de1a0")
        for start, button in self.range_buttons.items():
            button.configure(style="Active.Compact.TButton" if start == self.page_start else "Compact.TButton")
        colors = {f.name: FIXTURE_COLORS[i % len(FIXTURE_COLORS)] for i, f in enumerate(members)}
        self.draw_map(members, slots, conflicts, colors)
        self.draw_legend(members, colors)
        self.draw_universes(fixtures, live, routes, universe)
        self.routing_rows["Protocol"].configure(text=route["protocol"] if route else "—")
        self.routing_rows["Output node"].configure(text=(route.get("host") or "USB device") if route else "—")
        self.routing_rows["Universe"].configure(text=f"U{universe:02}")
        self.fill_table(members, conflicts, live, universe)
        self.show_fix(fixtures, universe, conflicts)

    def show_fix(self, fixtures, universe, conflicts):
        if not conflicts:
            self.moves = []
            self.fix_box.pack_forget()
            return
        if not self.fix_box.winfo_manager():
            self.fix_box.pack(fill="x", pady=(8, 0))
        moves = suggest_moves(fixtures, universe)
        self.moves = moves or []
        if not moves:
            self.fix_title.configure(text="No free addresses")
            self.fix_detail.configure(text=f"Universe {universe:02} has no room to clear the overlap. Move a "
                                           "fixture to another universe in the patch import.")
            self.fix_button.state(["disabled"])
            return
        names = ", ".join(name for name, _old, _new in moves)
        lines = [f"{name}: {old:03} → {new:03}" for name, old, new in moves]
        self.fix_title.configure(text=f"Move {names}" if len(moves) == 1 else f"Move {len(moves)} fixtures")
        others = len([f for f in fixtures if f.universe == universe]) - len(moves)
        self.fix_detail.configure(text="\n".join(lines[:6] + ([f"+{len(lines) - 6} more"] if len(lines) > 6 else []))
                                  + f"\nThe other {others} fixtures keep their addresses.")
        self.fix_button.state(["!disabled"])

    def apply_fix(self):
        from patch_exchange import apply_patch
        app, moves = self.app, list(self.moves)
        if not moves or not app.command_allowed("patch"):
            return
        summary = "\n".join(f"{name}: {old:03} → {new:03}" for name, old, new in moves)
        if not messagebox.askyesno("Apply suggested fix", f"Change these start addresses?\n\n{summary}\n\n"
                                   "The show will be in blackout and simulation-only afterwards.", parent=app.r):
            return
        try:
            incoming = {name: replace(app.patch.fixtures[name], address=new) for name, _old, new in moves}
            apply_patch(app.patch, incoming)
        except (KeyError, ValueError) as exc:
            messagebox.showerror("Apply suggested fix", str(exc), parent=app.r)
            return
        app.set_black(True)
        app.refresh_table()
        self.refresh(force=True)

    # ----- drawing ----------------------------------------------------
    def draw_map(self, members, slots, conflicts, colors):
        c = self.map
        c.delete("all")
        width = max(200, c.winfo_width())
        gutter = 40
        cell_w = (width - gutter - 8) / COLUMNS
        cell_h = 24
        starts = {f.address: f.name for f in members}
        for row in range(ROWS):
            first = self.page_start + row * COLUMNS
            y = 4 + row * (cell_h + 2)
            c.create_text(gutter - 8, y + cell_h / 2, text=f"{first:03}", anchor="e", fill="#8ba5bc",
                          font=("Segoe UI", 8))
            for column in range(COLUMNS):
                slot = first + column
                x = gutter + column * cell_w
                names = slots.get(slot)
                if names:
                    fill = CONFLICT if any(n in conflicts for n in names) else colors[names[0]]
                    if self.selected in names:
                        fill = "#55a8b0"
                    c.create_rectangle(x + 1, y, x + cell_w - 1, y + cell_h, fill=fill, outline="", tags=(f"slot{slot}",))
                else:
                    c.create_rectangle(x + 1, y, x + cell_w - 1, y + cell_h, fill=EMPTY, outline="", tags=(f"slot{slot}",))
                if cell_w > 21:
                    c.create_text(x + cell_w / 2, y + cell_h / 2, text=str(slot), fill="#edf6fd" if names else "#5b7083",
                                  font=("Segoe UI", 6, "bold") if slot in starts else ("Segoe UI", 6), tags=(f"slot{slot}",))
        self.slot_names = slots

    def draw_legend(self, members, colors):
        for child in self.legend.winfo_children():
            child.destroy()
        on_page = [f for f in members if self.page_start <= f.address < self.page_start + 256]
        # Only as many names as the map is wide ("Unassigned" was cut off at 1440x900). Measured from the
        # font: laying the legend out here to measure it (update_idletasks) re-entered the page's layout.
        font = self.legend_font()
        # The map above has the same width and is part of the refresh signature; the legend itself has no
        # width yet when the page is first drawn, and then kept six names in room for four.
        width = self.map.winfo_width()
        shown = legend_count([font.measure(tile_name(f.name, 20)) + 25 for f in on_page], font.measure("+000 more") + 20,
                             width - font.measure("Unassigned") - 29 if width > 50 else None)
        for fixture in on_page[:shown]:
            item = ttk.Frame(self.legend)
            dot = tk.Canvas(item, width=10, height=10, background="#0d1823", highlightthickness=0)
            dot.create_oval(2, 2, 9, 9, fill=colors[fixture.name], outline="")
            dot.pack(side="left", padx=(8, 3))
            ttk.Label(item, text=tile_name(fixture.name, 20), style="Muted.TLabel").pack(side="left")
            item.pack(side="left")
        if len(on_page) > shown:
            ttk.Label(self.legend, text=f"+{len(on_page) - shown} more", style="Muted.TLabel").pack(side="left", padx=8)
        unassigned = ttk.Frame(self.legend)
        dot = tk.Canvas(unassigned, width=10, height=10, background="#0d1823", highlightthickness=0)
        dot.create_oval(2, 2, 9, 9, fill=EMPTY, outline="#3b4b5c")
        dot.pack(side="left", padx=(12, 3))
        ttk.Label(unassigned, text="Unassigned", style="Muted.TLabel").pack(side="left")
        unassigned.pack(side="right")

    def legend_font(self):
        name = ttk.Style(self.legend).lookup("Muted.TLabel", "font") or "TkDefaultFont"
        try:
            return tkfont.nametofont(name)
        except tk.TclError:
            return tkfont.Font(root=self.legend, font=name)

    def draw_universes(self, fixtures, live, routes, selected):
        for child in self.universe_list.winfo_children():
            child.destroy()
        counts = {}
        for fixture in fixtures:
            counts[fixture.universe] = counts.get(fixture.universe, 0) + 1
        for number in sorted(counts)[:12]:
            state = "Online" if number in live else "Routed" if str(number) in routes else "Patched"
            text = f"U{number:02}"
            # Count and state sit beside the universe button (they were space-padded into the
            # caption, which a proportional font cut off at 1280 px).
            line = ttk.Frame(self.universe_list)
            line.pack(fill="x", pady=1)
            ttk.Label(line, text=f"{counts[number]} fixture{'s' if counts[number] != 1 else ''} · {state}",
                      style="Muted.TLabel").pack(side="right", padx=(6, 0))
            row = ttk.Button(line, text=text,
                             style="Active.Compact.TButton" if number == selected else "Compact.TButton",
                             command=lambda n=number: self.universe.set(n))
            row.pack(side="left", fill="x", expand=True)
        if not counts:
            ttk.Label(self.universe_list, text="No fixtures patched", style="Muted.TLabel").pack(anchor="w")

    def fill_table(self, members, conflicts, live, universe):
        table = self.table
        table.delete(*table.get_children())
        for fixture in members:
            end = fixture.address + fixture.footprint - 1
            status = ("Address conflict" if fixture.name in conflicts
                      else "Output live" if universe in live else "Patched")
            table.insert("", "end", iid=fixture.name, text=fixture.name,
                         values=(fixture.group, f"{fixture.address:03}–{end:03}", fixture.footprint, status),
                         tags=("conflict",) if fixture.name in conflicts else ())
        if self.selected and table.exists(self.selected):
            table.selection_set(self.selected)
            table.see(self.selected)

    # ----- interaction ------------------------------------------------
    def click_map(self, event):
        for item in self.map.find_overlapping(event.x, event.y, event.x, event.y):
            for tag in self.map.gettags(item):
                if tag.startswith("slot"):
                    names = getattr(self, "slot_names", {}).get(int(tag[4:]))
                    self.selected = names[0] if names else None
                    self.refresh(force=True)
                    return

    def select_row(self, _event=None):
        selection = self.table.selection()
        name = selection[0] if selection else None
        if name != self.selected:
            self.selected = name
            if name in self.app.patch.fixtures:
                address = self.app.patch.fixtures[name].address
                self.page_start = 1 if address <= 256 else 257
            self.refresh(force=True)

    def edit_routing(self):
        from installation_workspace import open_installation
        open_installation(self.app)
