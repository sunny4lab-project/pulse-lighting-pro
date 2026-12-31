"""The Visualizer page around the shared stage (Figma 86:2084).

Heading (86:2154), Fixture inspector with Stage layers (86:2182) and Saved views (86:2215).
These panels only change how the preview is drawn and which fixture is
inspected. They never change levels, cues or output.
"""
import time
import tkinter as tk
import ui_kit
import fluid_text
from tkinter import filedialog, messagebox, simpledialog, ttk

import stage_views
from playback_mix import mix_levels
from enterprise_controls import read_attribute, tile_name
from patch_math import fixture_type

PANEL, CARD, ACCENT, TEXT, SUBTLE = "#0d1823", "#0a1520", "#55ebf0", "#edf6fd", "#a1b4c6"
GROUP_COLORS = ("#5de1cb", "#ab8afa", "#e9ba73", "#76a9fa")
REFRESH_MS = 300
THUMBNAIL_SECONDS = 2.0


def group_color(group):
    return GROUP_COLORS[sum(group.encode()) % len(GROUP_COLORS)]


def inspect(app, name):
    """Plain-text facts about one fixture for the inspector. No side effects."""
    fixture = app.patch.fixtures.get(name)
    if fixture is None:
        return None
    values = app.patch.levels.get(name, {})
    try:
        level = mix_levels(app.patch, app.cues, app.faders, app.flashes, app.group_masters,
                           app.master.get(), fixtures=[fixture])[name]
    except (ValueError, tk.TclError):
        level = 0
    if "Pan" in fixture.channels or "Tilt" in fixture.channels:
        position = " / ".join(
            f"{round((read_attribute(values, axis) or 0) / 65535 * 100)}%" if axis in fixture.channels else "—"
            for axis in ("Pan", "Tilt"))
    else:
        position = "Fixed"
    height, _yaw, *kind = app.mounts.get(name, (0, 0, "Floor"))
    intensity = f"{round(level / 255 * 100)}%"
    if app.patch.blackout:
        intensity += " · blackout"
    record = getattr(app.patch, "rdm_fixtures", {}).get(name) or {}
    model = (record.get("profile") or {}).get("model") or fixture_type(fixture.channels)
    return {
        "title": name,
        "rows": (("Profile", f"{model} · {fixture.footprint}CH"),
                 ("Patch", f"U{fixture.universe} · {fixture.address:03}"),
                 ("Intensity", intensity),
                 ("Pan / tilt", position),
                 ("Mounting", f"{kind[0] if kind else 'Floor'} · {height:g} m"),
                 ("Stage layer", getattr(app, "stage_layers", {}).get(name, "Main stage"))),
    }


class VisualizerPanels:
    def __init__(self, app, body, stage_panel, camera_bar):
        self.app = app
        self.stage_panel = stage_panel
        self.visible = False
        self.layer_signature = None
        self.view_signature = None
        self.thumbnails = []
        self.thumbnail_pending = set()
        self.card_widgets = []
        self.thumbnail_due = 0.0
        self.thumbnail_look = None

        import design_system as ds
        self.tools = ttk.Frame(body, width=round(300 * ds.SYSTEM.scale))
        ds.SYSTEM.listeners.append(lambda kind: kind == "scale" and self.tools.winfo_exists()
                                   and self.tools.configure(width=round(300 * ds.SYSTEM.scale)))
        self.tools.pack_propagate(False)
        import responsive
        # A narrow page keeps the stage usable: the inspector column gives way first.
        responsive.on_room(self.tools, lambda width: self.tools.configure(
            width=round((300 if width >= 900 else 236) * ds.SYSTEM.scale)))
        self.large = False                       # more than 64 lights: Figma 90:2305
        # Layers and the inspector scroll together when the window is short (1280 x 720): the
        # inspector rows were cut off below the window before.
        from enterprise_theme import scroll_column
        shell, column = scroll_column(self.tools, "top", 270)
        shell.pack_configure(fill="both", expand=True, padx=0)
        self.tools_column = column
        inspector = ui_kit.Panel(column, text="Fixture inspector")
        inspector.pack(fill="x", pady=(0, 12))
        self.inspector_title = ttk.Label(inspector, style="CueTitle.TLabel", justify="left")
        self.inspector_title.pack(anchor="w")
        self.inspector_subtitle = ttk.Label(inspector, style="Muted.TLabel", justify="left")
        table = ttk.Frame(inspector)
        table.pack(fill="x", pady=(4, 0))
        table.columnconfigure(0, weight=2, uniform="facts")
        table.columnconfigure(1, weight=3, uniform="facts")
        self.inspector_values = {}
        for index, label in enumerate(("Profile", "Patch", "Intensity", "Pan / tilt", "Mounting", "Stage layer")):
            ttk.Label(table, text=label, style="Fact.TLabel").grid(row=index, column=0, sticky="nw", pady=5)
            value = self.inspector_values[label] = ttk.Label(table, justify="left", style="FactValue.TLabel")
            value.grid(row=index, column=1, sticky="nw", pady=5)
        steps = ttk.Frame(inspector)
        steps.pack(anchor="w", pady=(6, 0))
        ttk.Button(steps, text="‹", width=3, style="Compact.TButton",
                   command=lambda: self.step_fixture(-1)).pack(side="left")
        self.step_name = ttk.Label(steps, anchor="center", width=13)
        self.step_name.pack(side="left", padx=4)
        ttk.Button(steps, text="›", width=3, style="Compact.TButton",
                   command=lambda: self.step_fixture(1)).pack(side="left")
        self.open_controls = ttk.Button(inspector, text="Open fixture controls", style="Primary.Compact.TButton",
                                        command=self.open_fixture_controls)
        self.open_controls.pack(fill="x", pady=(8, 0))

        def wrap_inspector(event):
            # The column's own width decides, never the text: wrapping cannot move the column.
            for widget, share in ((self.inspector_title, 1), (self.inspector_subtitle, 1),
                                  *((value, .6) for value in self.inspector_values.values())):
                width = max(80, int((event.width - 16) * share) - 8)
                if str(widget.cget("wraplength")) != str(width):
                    widget.configure(wraplength=width)
        inspector.bind("<Configure>", wrap_inspector, add="+")

        # Many lights at once: what they have in common (Figma 90:2305 "Selected · 184 lights").
        self.inspector = inspector
        self.selected = ui_kit.Panel(column, text="Selected")
        self.selected_facts = {name: ui_kit.fact_row(self.selected, name) for name in ("Groups", "Universes", "Mean intensity", "Placed on the stage")}
        ttk.Button(self.selected, text="Open fixture controls", style="Primary.Compact.TButton",
                   command=lambda: app.select_workspace("Enterprise programmer", "Programmer")).pack(fill="x", pady=(8, 8))
        ttk.Button(self.selected, text="Show in the inventory", style="Compact.TButton",
                   command=lambda: app.inventory.show(app.programmer_targets())).pack(fill="x")

        layers = self.layers = ui_kit.Panel(column, text="Stage layers")
        layers.pack(fill="x")
        self.layer_rows = ttk.Frame(layers)
        self.layer_rows.pack(fill="x")
        self.layer_vars = []
        screen = ttk.Frame(layers)
        screen.pack(fill="x", pady=(6, 0))
        led = ttk.Label(screen, text="LED screen", style="Muted.TLabel")
        led.pack(side="left")
        default_button = ttk.Button(screen, text="Default", style="Compact.TButton",
                                    command=self.default_screen)
        default_button.pack(side="right")
        image_button = ttk.Button(screen, text="Screen image…", style="Compact.TButton",
                                  command=self.choose_screen)
        image_button.pack(side="right", padx=(0, 4))
        fluid_text.short_texts(screen, {image_button: "Image…", default_button: "Default"}, {led: "LED"})
        self.promise = ttk.Label(layers, style="Muted.TLabel", justify="left",
                                 text="DMX comes first: when the picture takes too long it loses sharpness, never the lights their timing.")
        layers.bind("<Configure>", lambda e: str(self.promise.cget("wraplength")) != str(max(80, e.width - 26))
                    and self.promise.configure(wraplength=max(80, e.width - 26)), add="+")

        # Heading and saved views span the page, above and below the stage and the inspector.
        page = body.master
        from enterprise_theme import workspace_header
        self.header = ttk.Frame(page)
        actions = workspace_header(self.header, "Program / visualizer", "Visualizer", "Preview")
        crumb, _title, self.subtitle = actions.master.winfo_children()[0].winfo_children()[:3]

        def room_for_crumb(event):               # not on a short window: the stage keeps its height
            low = event.height < 700 * ds.SYSTEM.scale
            if low and crumb.winfo_manager():
                crumb.pack_forget()
            elif not low and not crumb.winfo_manager():
                crumb.pack(anchor="w", before=_title)
        page.master.bind("<Configure>", room_for_crumb, add="+")
        self.save_key = ttk.Button(actions, text="Save view", style="Compact.TButton", command=self.save_view)
        self.save_key.pack(side="right")
        self.design_key = ttk.Button(actions, text="Edit stage", style="Primary.Compact.TButton",
                                     command=lambda: app.select_workspace("Stage Design", "Visualizer"))
        self.design_key.pack(side="right", padx=(0, 8))
        from stage_overview import open_overview
        self.above_key = ttk.Button(actions, text="Whole rig from above", style="Compact.TButton", command=lambda: open_overview(app))
        toolbar = app.stage_toolbar_parts["toolbar"]
        self.detail_name = ttk.Label(toolbar, text="Detail", style="Muted.TLabel")
        self.detail_keys = {name: ttk.Button(toolbar, text=name, style="Compact.TButton", width=0, command=lambda n=name: app.stage_detail.set(n))
                            for name in ("Automatic", "Low", "Medium", "High")}
        app.stage_detail.trace_add("write", lambda *_: self.show_detail())
        self.show_detail()
        self.view_zoom = [ttk.Button(app.stage_toolbar_parts["toolbar"], text=text, width=0, style="Compact.TButton",
                                     command=lambda f=factor: app.zoom_stage(f))
                          for text, factor in (("−", 1 / 1.25), ("+", 1.25))]

        # A narrow stage pane (large text on a small screen) has no room for every key: the rest are in one menu.
        from workspace_layout import menu_button
        self.more = menu_button(app.stage_toolbar_parts["toolbar"], "More", lambda: [
            ("Fit stage", app.fit_stage), ("Zoom in", lambda: app.zoom_stage(1.25)),
            ("Zoom out", lambda: app.zoom_stage(1 / 1.25)), None,
            ("Hide grid" if app.stage_grid.get() else "Show grid", lambda: app.stage_grid.set(not app.stage_grid.get())),
            ("Stage design…", lambda: app.select_workspace("Stage Design", "Visualizer")), ("3D room…", app.open_room)], style="Compact.TButton")
        self.more.configure(width=0)

        self.saved = ui_kit.Panel(page, text="Camera views")
        self.standard_row = fluid_text.flow(ttk.Frame(self.saved))
        self.standard_row.pack(fill="x")
        self.standard_buttons = {}
        for view in stage_views.STANDARD_VIEWS:
            button = ttk.Button(self.standard_row, text=view["name"], style="Compact.TButton", width=0,
                                command=lambda v=view: self.apply_standard(v))
            button.pack(side="left", padx=(0, 8))
            self.standard_buttons[view["name"]] = button
        self.saved_caption = ttk.Label(self.saved, style="Muted.TLabel")
        self.saved_caption.pack(anchor="w", pady=(8, 0))
        self.cards = ttk.Frame(self.saved)
        self.cards.pack(fill="x", pady=(4, 0))
        self.camera_bar = camera_bar
        self.tiny, self.tight = 0, 0
        self.arrange_toolbar(False)

        def fit_toolbar(width):
            tiny = 2 if width < 700 else 1 if width < 1240 else 0
            # The Programmer's pane is narrower than the Visualizer's: 3 = a short menu key, 2 = the menu, 1 = only "3D room" in it.
            tight = 3 if width < 1200 else 2 if width < 1300 else 1 if width < 1400 else 0
            if (tiny, tight) != (self.tiny, self.tight):
                self.tiny, self.tight = tiny, tight
                self.arrange_toolbar(self.visible)
        responsive.on_room(self.tools, fit_toolbar)
        self.menu = tk.Menu(self.saved, tearoff=False)
        self.tick()

    # ----- visibility -------------------------------------------------
    def show(self, enabled):
        self.visible = enabled
        if not enabled:
            self.arrange_size()
        if enabled:
            if not self.tools.winfo_manager():
                self.tools.pack(side="right", fill="y", padx=4, before=self.stage_panel)
            if not self.saved.winfo_manager():
                self.header.grid(row=0, column=0, sticky="ew")
                self.saved.grid(row=9, column=0, sticky="ew", padx=4, pady=(12, 4))
                self.arrange_toolbar(True)
            self.thumbnail_due = 0
        else:
            self.tools.pack_forget()
            if self.saved.winfo_manager():
                self.header.grid_remove()
                self.saved.grid_remove()
                self.arrange_toolbar(False)

    def arrange_toolbar(self, visualizer):
        """One row above the stage (views, Grid, Fit stage, zoom); the Programmer adds Stage design. Under the stage
        only the zoom and a hint are left, so the stage gets the height."""
        parts = self.app.stage_toolbar_parts
        for part in ("grid", "fit"):
            parts[part].pack_forget()
        for part in ("zoom_out", "zoom_in", "design"):
            parts[part].pack_forget()
        for widget in (self.detail_name, *self.detail_keys.values()):
            widget.pack_forget()
        parts["room"].pack_forget()
        few = self.tiny > 1 or not visualizer and (self.tiny or self.tight > 1)
        if not visualizer:
            parts["design"].pack(side="right")
        tight = not visualizer and self.tight and not few     # every key of the approved row stays; "3D room" is in the menu beside them
        if not few and not tight:
            parts["room"].pack(side="right", padx=(0, 6))
        for button in self.view_zoom:
            button.pack_forget()
        self.more.pack_forget()
        if few:
            if self.tiny > 1:
                parts["design"].pack_forget()
            else:
                parts["grid"].pack(side="left", padx=(0, 6))
            self.more.configure(text="…" if self.tiny > 1 or self.tight > 2 else "More  ▾")
            self.more.pack(side="left", padx=(0, 6))
            return
        parts["grid"].pack(side="left", padx=(0, 6))
        parts["fit"].pack(side="left", padx=(0, 6))
        for button in self.view_zoom:
            button.pack(side="left", padx=(0, 6))
        if tight:
            self.more.configure(text="…")
            self.more.pack(side="left", padx=(0, 6))
        if visualizer and self.large and not self.tiny:
            self.detail_name.pack(side="left", padx=(6, 6))
            for button in self.detail_keys.values():
                button.pack(side="left", padx=(0, 6))

    def show_detail(self):
        for name, key in self.detail_keys.items():
            style = "Active.Compact.TButton" if name == self.app.stage_detail.get() else "Compact.TButton"
            if str(key.cget("style")) != style:
                key.configure(style=style)

    def arrange_size(self):
        """A rig of more than 64 lights has its own page around the stage: what many lights have in common, and the detail."""
        import large_stage
        app = self.app
        large = large_stage.wanted(app, len(app.patch.fixtures))
        words = large and self.visible
        if words != bool(app.stage_words.winfo_manager()):
            if words:
                app.stage_words.pack(side="left", before=app.stage_toolbar_parts["zoom_label"])
            else:
                app.stage_words.pack_forget()
            for stage in app.large_stages.values():
                stage._drawn = None                     # once more, with its words in the other place
            app.stage_render_key = None
            app.fit_stage_caption()
        if large == self.large:
            return
        self.large = large
        self.design_key.configure(text="Stage design…" if large else "Edit stage", style="Compact.TButton" if large else "Primary.Compact.TButton")
        self.layers.title.configure(text="Shown groups" if large else "Stage layers")
        if large:
            self.above_key.pack(side="right", padx=(8, 0), before=self.save_key)
            self.promise.pack(anchor="w", pady=(8, 0))
        else:
            self.above_key.pack_forget()
            self.promise.pack_forget()
        self.arrange_toolbar(self.visible)

    def refresh_selected(self):
        """The card for many lights stands in the inspector's place while more than one is selected."""
        app = self.app
        chosen = app.programmer_targets() if self.large and app.programmer_selected.get() else ()
        many = len(chosen) > 1
        if many != bool(self.selected.winfo_manager()):
            if many:
                self.inspector.pack_forget()
                self.selected.pack(fill="x", pady=(0, 12), before=self.layers)
            else:
                self.selected.pack_forget()
                self.inspector.pack(fill="x", pady=(0, 12), before=self.layers)
        if not many:
            return
        import capacity
        fixtures = app.patch.fixtures
        groups = sorted({fixtures[n].group for n in chosen})
        facts = {"Groups": ", ".join(groups) if len(", ".join(groups)) <= 20 else f"{len(groups)} groups" if len(groups) > 1 else tile_name(groups[0], 20),
                 "Universes": capacity.universe_spans({fixtures[n].universe for n in chosen}), "Mean intensity": "—",
                 "Placed on the stage": f"{sum(n in app.positions for n in chosen):,} of {len(chosen):,}"}
        if len(facts["Universes"]) > 20:
            facts["Universes"] = f"{len({fixtures[n].universe for n in chosen})} universes"
        picture = app.large_stage()
        if picture is not None and picture.bright is not None and len(picture.bright) == len(fixtures):
            facts["Mean intensity"] = f"{sum(float(picture.bright[picture.look.number[n]]) for n in chosen if n in picture.look.number) / len(chosen):.0%}".replace("%", " %")
        title = f"Selected · {len(chosen):,} lights"
        if self.selected.title.cget("text") != title:
            self.selected.title.configure(text=title)
        for name, value in facts.items():
            if self.selected_facts[name].cget("text") != value:
                self.selected_facts[name].configure(text=value)

    def tick(self):
        try:
            if self.visible and self.tools.winfo_viewable():
                self.refresh()
        except tk.TclError:
            return
        self.tools.after(REFRESH_MS, self.tick)

    def refresh(self):
        self.arrange_size()
        self.refresh_layers()
        self.refresh_selected()
        self.refresh_inspector()
        self.refresh_views()

    # ----- stage layers -----------------------------------------------
    def refresh_layers(self):
        app = self.app
        counts = {}
        for fixture in app.patch.fixtures.values():
            counts[fixture.group] = counts.get(fixture.group, 0) + 1
        signature = (tuple(sorted(counts.items())), frozenset(app.stage_hidden_groups),
                     app.stage_show_room.get(), app.stage_show_beams.get(), self.large)
        if signature == self.layer_signature:
            return
        self.layer_signature = signature
        for child in self.layer_rows.winfo_children():
            child.destroy()
        rows = [("Stage and room", "#8ba5bc", app.stage_show_room.get(),
                 lambda: app.stage_show_room.set(not app.stage_show_room.get())),
                ("Beams", ACCENT, app.stage_show_beams.get(),
                 lambda: app.stage_show_beams.set(not app.stage_show_beams.get()))]
        for group, count in sorted(counts.items()):
            rows.append((f"{group} · {count}", group_color(group), group not in app.stage_hidden_groups,
                         lambda g=group: self.toggle_group(g)))
        # Tick boxes as in the frame, two to a line when the names are short. The dot is the colour
        # of the group's markers on the stage.
        columns = 2 if not self.large and all(len(row[0]) <= 15 for row in rows) else 1
        self.layer_vars = []
        for index, (label, color, on, command) in enumerate(rows):
            row = ttk.Frame(self.layer_rows)
            row.grid(row=index // columns, column=index % columns, sticky="w", pady=2)
            self.layer_rows.columnconfigure(index % 2, weight=1 if index % 2 < columns else 0)
            dot = tk.Canvas(row, width=10, height=10, background=PANEL, highlightthickness=0)
            dot.create_oval(2, 2, 9, 9, fill=color if on else "#3b4b5c", outline="")
            dot.pack(side="left", padx=(0, 4))
            shown = tk.BooleanVar(row, value=on)
            self.layer_vars.append(shown)
            ttk.Checkbutton(row, text=label, variable=shown, command=command).pack(side="left")
        if not counts:
            ttk.Label(self.layer_rows, text="No fixtures patched", style="Muted.TLabel").grid(
                row=9, column=0, columnspan=2, sticky="w")

    def choose_screen(self):
        """Put artwork (PNG or JPEG) on the 3D LED screen; saved with the show as a file path."""
        from show_project import validate_screen_image
        path = filedialog.askopenfilename(parent=self.tools, title="LED screen image",
                                          filetypes=[("Images", ("*.png", "*.jpg", "*.jpeg"))])
        if not path:
            return
        try:
            validate_screen_image(path)
            from PIL import Image
            with Image.open(path, formats=("PNG", "JPEG")) as photo:
                photo.verify()
        except ImportError:
            messagebox.showerror("LED screen image", "Screen images need the Pillow package.", parent=self.tools)
            return
        except Exception as exc:
            messagebox.showerror("LED screen image", f"This image cannot be used: {exc}", parent=self.tools)
            return
        self.app.stage_screen_image = path

    def default_screen(self):
        self.app.stage_screen_image = None

    def toggle_group(self, group):
        hidden = self.app.stage_hidden_groups
        hidden.symmetric_difference_update({group})

    # ----- fixture inspector ------------------------------------------
    def refresh_inspector(self):
        app = self.app
        if app.inspected_fixture not in app.patch.fixtures:
            app.inspected_fixture = None
        facts = inspect(app, app.inspected_fixture) if app.inspected_fixture else None
        if facts is None:
            title, subtitle, rows = "No fixture selected", "Click a fixture on the stage to inspect it.", ()
        else:
            title, subtitle, rows = tile_name(facts["title"], 22), "", facts["rows"]
        show = app.show_name.get() or "Unsaved show"
        page = f"{show} · preview · " + (f"{title} selected" if facts else "no fixture selected")
        if self.large:
            sent = getattr(app, "installation_session", None) is not None
            page = f"Large stage · {len(app.patch.fixtures):,} lights, all of them drawn · the picture shows the DMX that " + ("was sent" if sent else "the show would send")
        for widget, text in ((self.inspector_title, title), (self.inspector_subtitle, subtitle),
                             (self.step_name, tile_name(title) if facts else "—"), (self.subtitle, page)):
            if widget.cget("text") != text:
                widget.configure(text=text)
        if subtitle and not self.inspector_subtitle.winfo_manager():
            self.inspector_subtitle.pack(anchor="w", after=self.inspector_title)
        elif not subtitle and self.inspector_subtitle.winfo_manager():
            self.inspector_subtitle.pack_forget()
        values = dict(rows)
        for label, widget in self.inspector_values.items():
            text = values.get(label, "—")
            if widget.cget("text") != text:
                widget.configure(text=text)
        self.open_controls.state(["!disabled"] if facts else ["disabled"])

    def step_fixture(self, direction):
        names = list(self.app.patch.fixtures)
        if not names:
            return
        current = self.app.inspected_fixture
        index = names.index(current) + direction if current in names else 0
        self.app.inspected_fixture = names[index % len(names)]
        self.refresh_inspector()

    def open_fixture_controls(self):
        name = self.app.inspected_fixture
        if name not in self.app.patch.fixtures:
            return
        self.app.choose_programmer_fixture(name, False)
        self.app.select_workspace("Enterprise programmer", "Programmer")

    # ----- saved views ------------------------------------------------
    def current_view(self, name):
        app = self.app
        return stage_views.capture(name, app.stage_view.get(), app.stage_orbit, app.stage_zoom,
                                   app.stage_offset, app.stage_hidden_groups,
                                   app.stage_show_room.get(), app.stage_show_beams.get())

    def apply_view(self, view):
        app = self.app
        app.stage_view.set(view["mode"])
        app.stage_orbit = tuple(view["orbit"])
        app.stage_zoom = view["zoom"]
        app.stage_offset = tuple(view["offset"])
        app.stage_hidden_groups = set(view["hidden"])
        app.stage_show_room.set(view["room"])
        app.stage_show_beams.set(view["beams"])
        app.update_zoom_label()

    def apply_standard(self, view):
        """A standard camera; the layers shown and hidden stay as the operator has them."""
        app = self.app
        app.stage_view.set(view["mode"])
        app.stage_orbit = tuple(view["orbit"])
        app.stage_zoom = view["zoom"]
        app.stage_offset = (0, 0)
        app.update_zoom_label()
        self.refresh_views()

    def save_view(self, name=None):
        app = self.app
        if name is None:
            name = simpledialog.askstring("Save view", "Name for this camera view:",
                                          initialvalue=f"View {len(app.stage_views) + 1}", parent=self.saved)
            if name is None:
                return
        try:
            app.stage_views = stage_views.upsert(app.stage_views, self.current_view(name))
        except ValueError as exc:
            messagebox.showerror("Save view", str(exc), parent=self.saved)
            return
        self.thumbnail_due = 0
        self.refresh_views()

    def rename_view(self, view):
        name = simpledialog.askstring("Rename view", "New name:", initialvalue=view["name"], parent=self.saved)
        if not name or name == view["name"]:
            return
        try:
            renamed = stage_views.validate_view({**view, "name": name})
            others = [v for v in self.app.stage_views if v is not view]
            if any(v["name"].casefold() == renamed["name"].casefold() for v in others):
                raise ValueError("Saved view names must be unique")
        except ValueError as exc:
            messagebox.showerror("Rename view", str(exc), parent=self.saved)
            return
        self.app.stage_views = [renamed if v is view else v for v in self.app.stage_views]

    def delete_view(self, view):
        self.app.stage_views = [v for v in self.app.stage_views if v is not view]

    def update_view(self, view):
        replacement = self.current_view(view["name"])
        self.app.stage_views = [replacement if v is view else v for v in self.app.stage_views]
        self.thumbnail_due = 0

    def card_menu(self, event, view, anchor=None):
        menu = self.menu
        menu.delete(0, "end")
        menu.add_command(label="Update to current camera", command=lambda: self.update_view(view))
        menu.add_command(label="Rename…", command=lambda: self.rename_view(view))
        menu.add_command(label="Delete", command=lambda: self.delete_view(view))
        if event is not None:
            x, y = event.x_root, event.y_root
        else:
            x, y = anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height()
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def refresh_views(self):
        app = self.app
        views = app.stage_views
        caption = (f"Saved with {app.show_name.get() or 'this show'} · {len(views)} of {stage_views.MAX_VIEWS}" if views else
                   "Your own views: set up a camera and choose Save view to keep it with the show.")
        if self.saved_caption.cget("text") != caption:
            self.saved_caption.configure(text=caption)
        signature = tuple((v["name"], stage_views.caption(v)) for v in views)
        if signature != self.view_signature:
            self.view_signature = signature
            self.build_cards(views)
            self.thumbnail_due = 0
        try:
            current = stage_views.render_state(self.current_view("current"))
        except ValueError:
            current = None
        for card, title, view in self.card_widgets:
            active = stage_views.render_state(view) == current
            style = "Active.Compact.TButton" if active else "Compact.TButton"
            if title.cget("style") != style:
                title.configure(style=style)
        here = (app.stage_view.get(), tuple(app.stage_orbit) if app.stage_view.get() == "3D" else None, app.stage_zoom,
                tuple(app.stage_offset))
        for view in stage_views.STANDARD_VIEWS:
            there = (view["mode"], tuple(view["orbit"]) if view["mode"] == "3D" else None, view["zoom"], (0, 0))
            button, style = self.standard_buttons[view["name"]], "Active.Compact.TButton" if here == there else "Compact.TButton"
            if button.cget("style") != style:
                button.configure(style=style)
        now = time.monotonic()
        look = app.stage_render_key
        unchanged = look is not None and look == self.thumbnail_look and self.thumbnail_due > 0
        if now >= self.thumbnail_due and self.thumbnails and not unchanged:
            # Redraw thumbnails only when the look changed (key None means animating).
            self.thumbnail_due = now + THUMBNAIL_SECONDS
            self.thumbnail_look = look
            for canvas, view in self.thumbnails:
                self.render_thumbnail(canvas, view)
        elif self.thumbnail_pending:
            for canvas, view in self.thumbnails:
                if canvas in self.thumbnail_pending:
                    self.render_thumbnail(canvas, view)

    def build_cards(self, views):
        for child in self.cards.winfo_children():
            child.destroy()
        self.thumbnails = []
        self.card_widgets = []
        self.thumbnail_pending = set()
        if not views:
            tk.Frame(self.cards, width=1, height=1, background=PANEL).pack()      # gives the cards' room back
            return
        for index, view in enumerate(views):
            card = ttk.Frame(self.cards, padding=4)
            canvas = tk.Canvas(card, width=190, height=107, background=CARD, highlightthickness=1,
                               highlightbackground="#22344a", cursor="hand2")
            canvas.pack()
            line = ttk.Frame(card)
            line.pack(fill="x", pady=(3, 0))
            title = ttk.Button(line, text=view["name"], style="Compact.TButton", width=1,
                               command=lambda v=view: self.apply_view(v))
            title.pack(side="left", fill="x", expand=True)
            # The card's actions (update, rename, delete) without a right-click: a button that the
            # keyboard and a touch screen reach too.
            more = ttk.Button(line, text="⋯", width=2, style="Compact.TButton")
            more.configure(command=lambda b=more, v=view: self.card_menu(None, v, b))
            more.pack(side="right", padx=(3, 0))
            ttk.Label(card, text=stage_views.caption(view), style="Muted.TLabel", width=1).pack(fill="x")
            for widget in (canvas, title):
                widget.bind("<Button-3>", lambda e, v=view: self.card_menu(e, v))
            canvas.bind("<Button-1>", lambda _e, v=view: self.apply_view(v))
            self.thumbnails.append((canvas, view))
            self.card_widgets.append((card, title, view))
        self.flow_cards()
        if not getattr(self, "_flow_bound", False):
            self.cards.bind("<Configure>", lambda _e: self.flow_cards(), add="+")
            self._flow_bound = True

    def flow_cards(self):
        """Saved views wrap onto new rows, so every thumbnail stays reachable on a narrow stage pane
        (twelve 160 px cards in one row ran off the Programmer stage at 1280-1536 px)."""
        cards = [card for card, _title, _view in getattr(self, "card_widgets", ())]
        if not cards:
            return
        try:
            width = self.cards.winfo_width()
        except tk.TclError:
            return
        # measured, so larger text (wider buttons and captions) still fits the pane
        step = max(166, max(card.winfo_reqwidth() for card in cards) + 6)
        per_row = max(1, (width if width > 1 else 680) // step)
        for index, card in enumerate(cards):
            row, column = divmod(index, per_row)
            info = card.grid_info()
            if info and int(info.get("row", -1)) == row and int(info.get("column", -1)) == column:
                continue
            card.grid(row=row, column=column, sticky="nw", padx=(0, 6), pady=(0, 4))

    def render_thumbnail(self, canvas, view):
        """Draw the current look from a saved camera without disturbing the main stage."""
        app = self.app
        if not canvas.winfo_viewable() or canvas.winfo_width() < 50:
            # not on screen yet (just built, or the pane is being resized): drawn as soon as it is
            self.thumbnail_pending.add(canvas)
            return False
        self.thumbnail_pending.discard(canvas)
        names = ("stage_hits", "stage_markers", "stage_world", "stage_camera", "stage_geometry_key",
                 "stage_render_key", "last_stage_canvas")
        saved = {name: getattr(app, name, None) for name in names}
        app.stage_canvas_override[canvas] = stage_views.render_state(view)
        try:
            app.render_stage(canvas)
        finally:
            app.stage_canvas_override.pop(canvas, None)
            for name, value in saved.items():
                setattr(app, name, value)
        return True

