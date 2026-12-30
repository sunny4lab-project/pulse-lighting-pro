"""Stage design workspace (Figma 88:1186 "Visualizer stage design").

A top-view stage plan to arrange fixtures, the stage setup, one fixture's placement and the
position targets. It edits the show's existing stage model only, so saved shows stay compatible:

- positions: app.positions (plan fractions 0–1, as the Visualizer's Top view drag);
- stage size: app.stage_dims (width, depth, height in metres, stage_layout.dimensions);
- placement: app.mounts (height, yaw, mounting type, stage_layout.mounting);
- targets: app.stage_targets (position_presets.validate_targets).

Grid snap is a working aid, not saved. The Figma frame also draws pitch and roll and a separate
truss height; the show model has neither (mounting height, yaw and type only), so they are not
offered. Nothing here sends DMX: the plan never changes fixture levels.
"""
import math
import tkinter as tk
from tkinter import messagebox, ttk

import design_system as ds
import position_presets
from stage_layout import dimensions, mounting
from workspace_layout import FitScroll, M, card, font, label, px, ruled, set_colours, set_text

MOUNTS = ("Truss", "Ceiling", "Floor", "Wall")
SNAPS = (0.0, 0.25, 0.5, 1.0)


try:
    import numpy as np
except ImportError:
    np = None
MANY = 400                                  # placed lights drawn as one picture


def _rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def metres(app, name):
    """(x, y) of a fixture in metres on the plan, or None when it has no position yet."""
    point = app.positions.get(name)
    if point is None:
        return None
    width, depth, _height = app.stage_dims
    return point[0] * width, point[1] * depth


def snapped(value, step):
    return round(value / step) * step if step else value


class StageDesign:
    def __init__(self, page, app):
        self.app, self.page = app, page
        self.selected = None
        self.drag = None
        self.mode = tk.StringVar(page, value="Select")
        self.snap = tk.DoubleVar(page, value=0.5)
        self.zoom = 1.0
        self.hits = []
        self.signature = None

        self.scroll = FitScroll(page, min_width=520, min_height=640)
        self.scroll.shell.pack(fill="both", expand=True)
        page = self.content = self.scroll.content
        head = self.head = tk.Frame(page, background=M.bg)
        head.pack(fill="x")
        titles = tk.Frame(head, background=M.bg)
        titles.pack(side="left", anchor="w")
        label(titles, "PROGRAM / STAGE DESIGN", role="tag", fg=M.accent, bg=M.bg).pack(anchor="w")
        label(titles, "Stage design", role="page", bg=M.bg).pack(anchor="w")
        label(titles, "Arrange fixtures, set orientation and save position targets.", role="label",
              fg=M.muted, bg=M.bg).pack(anchor="w")
        ttk.Button(head, text="Save stage", style="Primary.Compact.TButton", command=self.save).pack(side="right")
        ttk.Button(head, text="Preview", style="Compact.TButton",
                   command=lambda: app.select_workspace("Enterprise programmer", "Visualizer")).pack(
            side="right", padx=(0, px(10)))

        body = self.body = tk.Frame(page, background=M.bg)
        body.pack(fill="both", expand=True)
        body._own_layout = True                 # plan beside the side column (Figma 88:1186)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        plan = self.plan_card = card(body)
        plan.grid(row=0, column=0, sticky="nsew")
        title = label(plan, "Stage plan", role="section")
        title.pack(anchor="w", fill="x")
        ruled(title)
        # the tools do not set the plan's width: on a narrow window they continue on a second line
        holder = tk.Frame(plan, background=M.panel, width=1, height=1)
        holder.pack(fill="x", pady=(px(10), 0))
        holder.pack_propagate(False)
        tools = self.tools = tk.Frame(holder, background=M.panel)
        tools.pack(fill="x", anchor="nw")

        def follow(_event=None):
            try:
                if int(holder.cget("height")) != tools.winfo_reqheight():
                    holder.configure(height=tools.winfo_reqheight())
            except tk.TclError:
                pass
        tools.bind("<Configure>", follow, add="+")
        self.after_layout = follow
        self.mode_buttons = {}
        for name in ("Select", "Move"):
            button = ttk.Button(tools, text=name, style="Compact.TButton", command=lambda n=name: self.set_mode(n))
            button.pack(side="left", padx=(0, px(8)))
            self.mode_buttons[name] = button
        self.snap_button = ttk.Button(tools, style="Compact.TButton", command=self.next_snap)
        self.snap_button.pack(side="left", padx=(0, px(8)))
        ttk.Button(tools, text="−", width=3, style="Compact.TButton", command=lambda: self.zoom_by(1 / 1.2)).pack(side="left")
        self.zoom_label = label(tools, role="label.bold", bg=M.panel)
        self.zoom_label.pack(side="left", padx=px(10))
        ttk.Button(tools, text="+", width=3, style="Compact.TButton", command=lambda: self.zoom_by(1.2)).pack(side="left")
        ttk.Button(tools, text="Fit stage", style="Compact.TButton", command=self.fit).pack(side="left", padx=(px(8), 0))
        import fluid_text
        fluid_text.flow(tools)                  # a narrow plan continues the tools on a second line
        tools.after_idle(follow)

        def regain(event):
            # the button styles are sized after the page is built, so flow's first measure can be
            # wider than the tools really are: put them back on one line whenever they now fit
            # The width is added up here: running Tk's layout to measure it (update_idletasks) came back into
            # this function, for ever, after a theme and text-size change from another page.
            if hasattr(tools, "_fluid_pack") and event.width > 2:
                try:
                    need = sum(child.winfo_reqwidth() + fluid_text._pad(info, "padx") for child, info in tools._fluid_pack)
                    if need <= event.width:
                        fluid_text._unwrap_row(tools)
                    tools.after_idle(follow)
                except tk.TclError:
                    pass
        holder.bind("<Configure>", regain, add="+")
        self.canvas = tk.Canvas(plan, background=M.bg, highlightthickness=1, highlightbackground=M.border,
                                width=px(340), height=px(380))
        self.canvas.pack(fill="both", expand=True, pady=(px(10), 0))
        self.canvas.bind("<Configure>", lambda _e: self.draw(force=True))
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.motion)
        self.canvas.bind("<ButtonRelease-1>", lambda _e: self.release())
        self.status = label(plan, role="body", fg=M.muted)
        self.status.pack(anchor="w", pady=(px(8), 0))
        self.note = label(plan, "Example dimensions — calibrate on site.", role="body", fg=M.warn)
        self.note.pack(anchor="w", pady=(px(6), 0))

        side = self.side = tk.Frame(body, background=M.bg)
        side.grid(row=0, column=1, sticky="nsew", padx=(px(12), 0))

        def arrange(width):
            """The settings beside the plan; under it on a narrow page (large text on a small screen)."""
            beside = width >= 860
            if beside != getattr(side, "_beside", True):
                side._beside = beside
                side.grid(row=0 if beside else 1, column=1 if beside else 0, sticky="nsew",
                          padx=(px(12) if beside else 0, 0), pady=(0 if beside else px(12), 0))
        import responsive
        responsive.on_room(side, arrange)
        setup = self.setup_card = card(side)
        setup.pack(fill="x")
        title = label(setup, "Stage setup", role="section")
        title.pack(anchor="w", fill="x")
        ruled(title)
        grid = tk.Frame(setup, background=M.panel)
        grid.pack(fill="x", pady=(px(8), 0))
        grid.columnconfigure(0, weight=1, uniform="stage-setup")
        grid.columnconfigure(1, weight=1, uniform="stage-setup")
        self.dims = [tk.DoubleVar(page) for _ in range(3)]
        for index, title in enumerate(("Width (m)", "Depth (m)", "Height (m)")):
            cell = tk.Frame(grid, background=M.panel)
            cell.grid(row=index // 2, column=index % 2, sticky="ew", padx=(0 if index % 2 == 0 else px(8), 0),
                      pady=(0, px(6)))
            label(cell, title, role="body", fg=M.muted, bg=M.panel).pack(anchor="w")
            ttk.Spinbox(cell, from_=0.1, to=500, increment=0.5, textvariable=self.dims[index], width=8).pack(fill="x")
        ttk.Button(grid, text="Apply stage size", style="Bar.TButton", width=0, command=self.apply_dims).grid(
            row=1, column=1, sticky="sew", padx=(px(8), 0), pady=(0, px(6)))
        label(setup, "Units: metres. Grid snap is not saved.", role="secondary", fg=M.muted).pack(anchor="w",
                                                                                               pady=(px(6), 0))

        placement = self.placement_card = card(side)
        placement.pack(fill="x", pady=(px(12), 0))
        title = label(placement, "Fixture placement", role="section")
        title.pack(anchor="w", fill="x")
        ruled(title)
        self.place_title = label(placement, role="body", wraplength=px(300))
        self.place_title.pack(anchor="w", pady=(px(4), 0))
        fields = tk.Frame(placement, background=M.panel)
        fields.pack(fill="x", pady=(px(6), 0))
        self.place = {name: tk.StringVar(page) for name in ("X", "Y", "Height", "Yaw")}
        for index, name in enumerate(("X", "Y", "Height", "Yaw")):
            cell = tk.Frame(fields, background=M.panel)
            cell.grid(row=index // 2, column=index % 2, sticky="ew", padx=(0 if index % 2 == 0 else px(8), 0),
                      pady=(0, px(6)))
            fields.columnconfigure(index % 2, weight=1, uniform="placement")
            unit = "°" if name == "Yaw" else "m"
            label(cell, f"{name} ({unit})", role="body", fg=M.muted, bg=M.panel).pack(anchor="w")
            ttk.Entry(cell, textvariable=self.place[name], width=8).pack(fill="x")
        row = tk.Frame(placement, background=M.panel)
        row.pack(fill="x")
        self.kind = tk.StringVar(page, value="Truss")
        ttk.Combobox(row, textvariable=self.kind, values=MOUNTS, state="readonly", width=9).pack(side="left")
        ttk.Button(row, text="Apply placement", style="Primary.TButton", command=self.apply_placement).pack(
            side="left", padx=(px(8), 0))

        targets = self.targets_card = card(side)
        targets.pack(fill="both", expand=True, pady=(px(12), 0))
        title = label(targets, "Position targets", role="section")
        title.pack(anchor="w", fill="x")
        ruled(title)
        self.target_rows = tk.Frame(targets, background=M.panel)
        self.target_rows.pack(fill="x", pady=(px(6), 0))
        self.add_button = ttk.Button(targets, text="+ Add target", style="Primary.TButton", command=self.add_target)
        self.add_button.pack(anchor="w", pady=(px(8), 0))

        self.relayout()
        ds.SYSTEM.listeners.append(lambda kind: self.relayout() if kind == "scale" else None)
        page.bind("<Map>", lambda _e: self.refresh(force=True), add="+")
        self.load_dims()
        self.set_mode("Select")
        self.paint_snap()
        self.tick()

    # ----- layout --------------------------------------------------------------------------------
    def relayout(self):
        try:
            self.content.configure(padx=px(17), pady=px(14))
        except tk.TclError:
            pass
        for box in (self.plan_card, self.setup_card, self.placement_card, self.targets_card):
            try:
                box.configure(padx=px(14), pady=px(12))
            except tk.TclError:
                pass
        try:
            self.head.pack_configure(pady=(0, px(14)))
            self.side.configure(width=px(340))
        except tk.TclError:
            pass

    # ----- plan ----------------------------------------------------------------------------------
    def geometry(self):
        width, depth, _height = self.app.stage_dims
        w, h = max(100, self.canvas.winfo_width()), max(100, self.canvas.winfo_height())
        scale = min((w - px(60)) / width, (h - px(70)) / depth) * self.zoom
        left = (w - width * scale) / 2
        top = (h - depth * scale) / 2
        return left, top, scale

    def draw(self, force=False):
        app, c = self.app, self.canvas
        many = len(app.positions) > MANY and np is not None
        if many and not c.winfo_viewable():
            self.signature = None                      # drawn when the page is shown (<Map>)
            return
        # Copies that compare quickly: the same objects are equal at once, also with thousands of lights.
        signature = (dict(app.positions), tuple(app.stage_dims), {k: tuple(v) for k, v in app.stage_targets.items()}, self.selected, self.zoom,
                     dict(app.mounts), self.snap.get(), c.winfo_width(), c.winfo_height(), list(app.patch.fixtures.values()), M.raised)
        if signature == self.signature and not force:
            return
        self.signature = signature
        c.delete("all")
        width, depth, _height = app.stage_dims
        left, top, scale = self.geometry()
        right, bottom = left + width * scale, top + depth * scale
        if many:
            self.draw_many(left, top, scale)
        step = self.snap.get() or 1.0
        x = 0.0
        while x <= width + 1e-6:
            c.create_line(left + x * scale, top, left + x * scale, bottom, fill=M.border)
            x += step
        y = 0.0
        while y <= depth + 1e-6:
            c.create_line(left, top + y * scale, right, top + y * scale, fill=M.border)
            y += step
        c.create_rectangle(left, top, right, bottom, outline=M.muted)
        # Depth is counted from the audience in every show, in 3D and for the aiming, and 0 is at the top of this plan. The two words stood the
        # other way round, so a light placed "upstage" here was at the audience's edge everywhere else.
        c.create_text((left + right) / 2, top - px(12), text="AUDIENCE / DOWNSTAGE", fill=M.muted)
        c.create_text((left + right) / 2, bottom + px(12), text="UPSTAGE", fill=M.muted)
        if not many:
            self.hits = []
        from stage3d import place_label, short_label
        import stage_glyphs
        placed_at = [] if many else [(name, app.patch.fixtures[name], left + fx * width * scale, top + fy * depth * scale)
                     for name, (fx, fy) in sorted(app.positions.items()) if name in app.patch.fixtures]
        # Trusses first: two chords with their lattice, from above.
        bars = stage_glyphs.trusses([(*app.positions[name], app.mounts.get(name)) for name, *_ in placed_at], app.stage_dims)
        for (x0, y0, z), (x1, y1, _z) in bars:
            ax, ay, bx, by, half = left + x0 * scale, top + y0 * scale, left + x1 * scale, top + y1 * scale, px(5)
            level = ay == by
            count = max(2, round(max(abs(bx - ax), abs(by - ay)) / px(16)))
            web = []
            for i in range(count + 1):
                along, side = i / count, half if i % 2 else -half
                web += ([ax + (bx - ax) * along, ay + side] if level else [ax + side, ay + (by - ay) * along])
            c.create_line(*web, fill=M.border)
            for side in (-half, half):
                c.create_line(ax + (0 if level else side), ay + (side if level else 0), bx + (0 if level else side),
                              by + (side if level else 0), fill=M.muted, width=2)
            c.create_text(ax + (px(4) if level else px(12)), ay - px(16) if level else ay, anchor="w", fill=M.muted,
                          text=f"Truss · {z:g} m")
        # A tile with name and address where every tile has room; else a moving head seen from above with its label.
        half_w, half_h = px(52), px(23)
        roomy = len(placed_at) <= 24 and all(
            abs(a[2] - b[2]) >= 2 * half_w + 4 or abs(a[3] - b[3]) >= 2 * half_h + 4
            for i, a in enumerate(placed_at) for b in placed_at[i + 1:])
        radius = px(9)
        for name, fixture, cx, cy in placed_at:
            chosen = name == self.selected
            if roomy:
                c.create_rectangle(cx - half_w, cy - half_h, cx + half_w, cy + half_h, width=2 if chosen else 1,
                                   fill=M.accent_soft if chosen else M.raised, outline=M.accent if chosen else M.muted)
                c.create_text(cx, cy - px(9), text=short_label(name), fill=M.accent if chosen else M.text, font=font("label.bold"))
                c.create_text(cx, cy + px(10), text=f"U{fixture.universe} / {fixture.address:03}", fill=M.muted, font=font("body"))
                self.hits.append((name, cx, cy))
                continue
            yaw = math.radians(app.mounts.get(name, (0, 0, ""))[1])
            c.create_rectangle(cx - radius * 1.25, cy - radius * .55, cx + radius * 1.25, cy + radius * .55,
                               fill=M.raised, outline=M.muted)
            c.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                          fill=M.accent if chosen else M.control, outline=M.accent if chosen else M.muted, width=2)
            c.create_line(cx, cy, cx + math.sin(yaw) * radius, cy - math.cos(yaw) * radius, width=2,
                          fill=M.accent_text if chosen else M.accent)
            if chosen:
                item = c.create_text(cx, cy - radius - px(9), text=f"{name} · U{fixture.universe} / "
                                     f"{fixture.address:03}", fill=M.accent)
                box = c.bbox(item)
                if box and box[0] < 2:                     # keep the caption inside the plan
                    c.move(item, 2 - box[0], 0)
                elif box and box[2] > c.winfo_width() - 2:
                    c.move(item, c.winfo_width() - 2 - box[2], 0)
            self.hits.append((name, cx, cy))
        # labels after every marker, beside it and only where they do not overlap another label
        placed = []
        for name, cx, cy in () if roomy or many else self.hits:
            if stage_glyphs.hangs(app.mounts.get(name), app.stage_dims[2]) and bars:
                place_label(c, placed, cx - radius * 1.25, cy + radius + px(12), short_label(name))     # clear of the truss
            else:
                place_label(c, placed, cx + radius * 1.25 + 4, cy, short_label(name))
        # targets last: aiming points stay visible over trusses and tiles
        for name, (tx, ty, tz) in app.stage_targets.items():
            px_, py_ = left + tx * width * scale, top + ty * depth * scale
            reach = px(9)
            c.create_oval(px_ - reach, py_ - reach, px_ + reach, py_ + reach, outline=M.good, width=2)
            c.create_line(px_ - reach - 4, py_, px_ + reach + 4, py_, fill=M.good)
            c.create_line(px_, py_ - reach - 4, px_, py_ + reach + 4, fill=M.good)
            c.create_text(px_ + reach + 8, py_, text=f"{name} · {tz:g} m high", anchor="w", fill=M.good, font=font("label.bold"))
        placed = len(app.patch.fixtures.keys() & app.positions.keys())
        set_text(self.status, f"{placed} / {len(app.patch.fixtures)} placed  •  "
                              f"{self.mode.get()}  •  Top view / "
                              f"{'no snap' if not self.snap.get() else f'{self.snap.get():g} m snap'}")
        set_text(self.zoom_label, f"{round(self.zoom * 100)}%")

    def draw_many(self, left, top, scale):
        """Thousands of placed lights as one picture, a square for each; the selected one with its name. One by one they held the
        window for more than two seconds, which stops the output."""
        app, c = self.app, self.canvas
        names = [name for name in app.positions if name in app.patch.fixtures]
        width, depth, _height = app.stage_dims
        w, h = c.winfo_width(), c.winfo_height()
        at = np.array([app.positions[name] for name in names], float).reshape(-1, 2) * (width * scale, depth * scale) + (left, top)
        self.hits = names, at
        size = max(1, min(px(7), int(.4 * scale * (width * depth / max(1, len(names))) ** .5)))
        image = np.empty((h, w, 3), np.uint8)
        image[:] = _rgb(M.bg)
        spots = np.rint(at).astype(int)
        on = (spots[:, 0] >= size) & (spots[:, 0] < w - size) & (spots[:, 1] >= size) & (spots[:, 1] < h - size)
        for reach, colour in ((size, M.accent), (max(0, size - 1), M.raised) if size > 2 else (0, M.accent)):
            for dy in range(-reach, reach + 1):
                for dx in range(-reach, reach + 1):
                    image[spots[on, 1] + dy, spots[on, 0] + dx] = _rgb(colour)
        self.photo = tk.PhotoImage(master=c, data=b"P6 %d %d 255\n" % (w, h) + image.tobytes(), format="PPM")
        c.create_image(0, 0, anchor="nw", image=self.photo)
        if self.selected in app.positions and self.selected in app.patch.fixtures:
            fixture = app.patch.fixtures[self.selected]
            (x, y), reach = at[names.index(self.selected)], px(9)
            c.create_oval(x - reach, y - reach, x + reach, y + reach, outline=M.accent, width=2, tags="chosen")
            c.create_text(x, y - reach - px(9), text=f"{self.selected} · U{fixture.universe} / {fixture.address:03}", fill=M.accent, tags="chosen")

    def fixture_at(self, x, y):
        reach = px(24) ** 2
        if isinstance(self.hits, tuple):
            names, at = self.hits
            away = ((at - (x, y)) ** 2).sum(1)
            return names[int(away.argmin())] if len(names) and away.min() <= reach else None
        best = min(self.hits, key=lambda hit: (hit[1] - x) ** 2 + (hit[2] - y) ** 2, default=None)
        if best is not None and (best[1] - x) ** 2 + (best[2] - y) ** 2 <= reach:
            return best[0]
        return None

    def press(self, event):
        name = self.fixture_at(event.x, event.y)
        if name is not None:
            self.select(name)
        self.drag = name if self.mode.get() == "Move" else None

    def motion(self, event):
        if self.drag is None or not self.app.command_allowed("record"):
            return
        width, depth, _height = self.app.stage_dims
        left, top, scale = self.geometry()
        step = self.snap.get()
        x = snapped((event.x - left) / scale, step)
        y = snapped((event.y - top) / scale, step)
        self.app.positions[self.drag] = (max(0.0, min(1.0, x / width)), max(0.0, min(1.0, y / depth)))
        self.draw()
        self.load_placement()

    def release(self):
        self.drag = None

    def set_mode(self, name):
        self.mode.set(name)
        for mode, button in self.mode_buttons.items():
            button.configure(style="Active.Compact.TButton" if mode == name else "Compact.TButton")
        self.draw(force=True)

    def next_snap(self):
        values = list(SNAPS)
        current = self.snap.get()
        self.snap.set(values[(values.index(current) + 1) % len(values)] if current in values else 0.5)
        self.paint_snap()
        self.draw(force=True)

    def paint_snap(self):
        value = self.snap.get()
        set_text(self.snap_button, "Snap: off" if not value else f"Snap: {value:g} m")

    def zoom_by(self, factor):
        self.zoom = max(0.5, min(3.0, self.zoom * factor))
        self.draw(force=True)

    def fit(self):
        self.zoom = 1.0
        self.draw(force=True)

    # ----- stage setup ---------------------------------------------------------------------------
    def load_dims(self):
        for var, value in zip(self.dims, self.app.stage_dims):
            var.set(round(value, 2))

    def apply_dims(self):
        app = self.app
        if not app.command_allowed("record"):
            return
        try:
            dims = dimensions(*(var.get() for var in self.dims))
            if any(m[0] > dims[2] for m in app.mounts.values()):
                raise ValueError("A fixture is mounted higher than the new stage height.")
        except (ValueError, TypeError, tk.TclError) as exc:
            messagebox.showerror("Stage setup", str(exc) or "Enter numbers in metres.", parent=app.r)
            self.load_dims()
            return
        app.stage_dims = dims
        self.draw(force=True)
        self.load_placement()

    # ----- placement -----------------------------------------------------------------------------
    def select(self, name):
        self.selected = name
        self.load_placement()
        self.draw()

    def load_placement(self):
        app, name = self.app, self.selected
        fixture = app.patch.fixtures.get(name) if name else None
        if fixture is None:
            set_text(self.place_title, "Click a fixture on the plan.")
            for var in self.place.values():
                var.set("")
            return
        set_text(self.place_title, f"{name} · U{fixture.universe} / {fixture.address:03} · "
                                   f"{fixture.footprint}-channel")
        point = metres(app, name)
        height, yaw, kind = app.mounts.get(name, (0.0, 0.0, "Floor"))
        self.place["X"].set("" if point is None else f"{point[0]:.2f}")
        self.place["Y"].set("" if point is None else f"{point[1]:.2f}")
        self.place["Height"].set(f"{height:g}")
        self.place["Yaw"].set(f"{yaw:g}")
        self.kind.set(kind)

    def apply_placement(self):
        app, name = self.app, self.selected
        if name not in app.patch.fixtures or not app.command_allowed("record"):
            return
        width, depth, height = app.stage_dims
        try:
            x, y = float(self.place["X"].get()), float(self.place["Y"].get())
            if not (0 <= x <= width and 0 <= y <= depth):
                raise ValueError(f"X is 0–{width:g} m and Y is 0–{depth:g} m on this stage.")
            mount = mounting(self.place["Height"].get(), self.place["Yaw"].get(), self.kind.get(), height)
        except (ValueError, TypeError) as exc:
            messagebox.showerror("Fixture placement", str(exc) or "Enter numbers.", parent=app.r)
            return
        app.positions[name] = (x / width, y / depth)
        app.mounts[name] = mount
        self.draw(force=True)
        self.load_placement()

    # ----- targets -------------------------------------------------------------------------------
    def paint_targets(self):
        app = self.app
        width, depth, _height = app.stage_dims
        key = (tuple(sorted((k, tuple(v)) for k, v in app.stage_targets.items())), tuple(app.stage_dims))
        if key == getattr(self, "_targets_key", None):
            return
        self._targets_key = key
        for child in self.target_rows.winfo_children():
            child.destroy()
        if not app.stage_targets:
            label(self.target_rows, "No targets yet. Position presets aim at these.", role="body",
                  fg=M.muted, bg=M.panel).pack(anchor="w")
        for name, (tx, ty, tz) in sorted(app.stage_targets.items()):
            row = tk.Frame(self.target_rows, background=M.panel)
            row.pack(fill="x", pady=px(2))
            label(row, name, role="body", fg=M.muted, bg=M.panel).pack(side="left")
            ttk.Button(row, text="Remove", style="Compact.TButton",
                       command=lambda n=name: self.remove_target(n)).pack(side="right")
            label(row, f"{tx * width:.1f} / {ty * depth:.1f} / {tz:.1f}", role="body.bold", bg=M.panel).pack(
                side="right", padx=(0, px(8)))

    def add_target(self):
        """At the selected fixture's plan point, or the stage centre; height 1.5 m (editable later
        from Position presets › + Target, which keeps the same validation)."""
        app = self.app
        if not app.command_allowed("record"):
            return
        name = next((t for t in position_presets.TARGETS if t not in app.stage_targets), None)
        if name is None:
            name = f"Target {len(app.stage_targets) + 1}"
        point = app.positions.get(self.selected, (0.5, 0.5))
        targets = dict(app.stage_targets)
        targets[name] = (point[0], point[1], min(1.5, app.stage_dims[2]))
        try:
            app.stage_targets = position_presets.validate_targets(targets, app.stage_dims)
        except ValueError as exc:
            messagebox.showerror("Position targets", str(exc), parent=app.r)
            return
        self.paint_targets()
        self.draw(force=True)

    def remove_target(self, name):
        app = self.app
        if not app.command_allowed("record"):
            return
        targets = dict(app.stage_targets)
        targets.pop(name, None)
        app.stage_targets = targets
        self.paint_targets()
        self.draw(force=True)

    def save(self):
        if hasattr(self.app, "save_show"):
            self.app.save_show()

    # ----- refresh -------------------------------------------------------------------------------
    def refresh(self, force=False):
        if self.selected not in self.app.patch.fixtures:
            self.selected = None
        if force:
            self.load_dims()
            self.load_placement()
        self.paint_targets()
        self.draw(force=force)

    def tick(self):
        try:
            visible = self.page.winfo_viewable()
        except tk.TclError:
            return
        if visible:
            self.refresh()
        self.page.after(400 if visible else 1500, self.tick)


def build_stage_design(page, app):
    app.stage_design = StageDesign(page, app)
    return app.stage_design
