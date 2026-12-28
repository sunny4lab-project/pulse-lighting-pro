"""Pixel mapping (Figma 90:1757): a pattern or a picture over all colour lights, every segment of a bar a dot of its own.

Reached from Effects ("Pixel Map"). The page only previews until "Run on the lights" is pressed; from then on every change shows at once.
A saved look is kept with the show; a cue recorded with it begins it at GO. It gives colours only: brightness stays with cues and masters."""
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import design_system as ds
import pixel_engine
import pixel_looks
import ui_kit
from workbench import Choices, Page, card, room_for, say, side_by_side
from workspace_layout import M, menu_button

CAPTION = "Pixel Mapping"
WELL = "#0b1323"
SNAPS = (0, 5, 10)
START = {"name": "New look", "effect": "Rainbow", "speed": .4, "brightness": 1.0, "size": 1.0, "direction": "forward", "layout": "stage"}


class PixelMapping:
    def __init__(self, tabs, app):
        self.app, self.player, self.named = app, None, None
        self.tool, self.snap, self.zoom, self.pan = "Select", 5, 1.0, (0.0, 0.0)
        self.selected, self.drag, self.items, self.image, self.loading, self.drawn_looks = [], None, [], None, False, None
        self.size, self.took = (1, 1), 0.0
        self.video, self.waiting = None, []                  # the video that is prepared now: (helper, for this page?); looks whose video is missing here
        app.videos_checked = None
        page = self.page = Page(tabs, CAPTION, "Program / effects", "Pixel mapping", "", 760)
        self.run_key = page.key("Run on the lights", self.run, primary=True)
        page.key("Save look", self.save)
        page.key("Save as scene…", self.save_scene)
        more = menu_button(page.actions, "More", lambda: [("Put this moment into the programmer", self.capture), None, ("Pixel Map in a window…", self.window)], style="Compact.TButton")
        more.configure(width=0)
        more.pack(side="right", padx=(8, 0))
        body = page.body
        what, middle, settings, looks = card(body, "What it shows"), card(body, "Map"), card(body, "Settings"), card(body, "Saved looks")
        side_by_side(body, (what, middle, settings, looks),
                     [(960, ((0, 0, 1), (0, 1, 1), (0, 2, 1), (1, 0, 3)), (232, 0, 228), (0,)), (0, ((1, 0, 1), (0, 0, 2), (1, 1, 1), (2, 0, 2)), (0, 0), (0,))])

        self.effects = {}
        for name in pixel_looks.PATTERNS:
            key = self.effects[name] = ttk.Button(what, text=name, style="Compact.TButton", command=lambda n=name: self.show_effect(n))
            key.pack(fill="x", pady=(0, 6))
        files = ttk.Frame(what)                              # one line for both, so the page keeps the height of the approved design
        files.pack(fill="x", pady=(0, 6))
        for column, name in enumerate((pixel_engine.PICTURE, pixel_engine.VIDEO)):
            files.columnconfigure(column, weight=1, uniform="file")
            key = self.effects[name] = ttk.Button(files, text=f"{name}…", width=0, style="Compact.TButton", command=lambda n=name: self.show_effect(n))
            key.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 6, 0))
        ttk.Label(what, text="Lights", style="Fact.TLabel").pack(anchor="w", pady=(6, 4))
        self.lights = Choices(what, ("Whole rig", "Selected", "Group…"), "Whole rig", self.choose_lights)
        room_for(ttk.Label(what, style="Muted.TLabel", text="White is taken out of red, green and blue where a light has a white lamp."), what).pack(fill="x")

        import responsive
        holder, tools = responsive.shelf(middle)
        holder.pack(fill="x", pady=(0, 4))
        self.tools = {}
        for name in ("Select", "Move"):
            self.tools[name] = ttk.Button(tools, text=name, width=0, style="Compact.TButton", command=lambda n=name: self.use(n))
            self.tools[name].pack(side="left", padx=(0, 6), pady=(0, 5))
        self.snap_key = ttk.Button(tools, width=0, style="Compact.TButton", command=self.next_snap)
        self.snap_key.pack(side="left", padx=(0, 6), pady=(0, 5))
        ttk.Button(tools, text="−", width=2, style="Compact.TButton", command=lambda: self.zoom_by(1 / 1.25)).pack(side="left", padx=(0, 6), pady=(0, 5))
        self.zoom_key = ttk.Button(tools, width=6, style="Compact.TButton", command=self.fit)
        self.zoom_key.pack(side="left", padx=(0, 6), pady=(0, 5))
        ttk.Button(tools, text="+", width=2, style="Compact.TButton", command=lambda: self.zoom_by(1.25)).pack(side="left", padx=(0, 6), pady=(0, 5))
        ttk.Button(tools, text="Fit", width=0, style="Compact.TButton", command=self.fit).pack(side="left", pady=(0, 5))
        foot = ttk.Frame(middle)
        foot.pack(side="bottom", fill="x", pady=(9, 0))
        self.count = ttk.Label(foot, style="Accent.TLabel")
        self.count.pack(side="right")
        self.hint = ttk.Label(foot, style="Muted.TLabel")
        self.hint.pack(side="left")
        self.canvas = tk.Canvas(middle, background=WELL, highlightthickness=0, borderwidth=0, width=1, height=ds.px(300))
        self.canvas.pack(fill="both", expand=True)
        self.item = self.canvas.create_image(0, 0, anchor="nw")
        for sequence, action in (("<Button-1>", self.press), ("<B1-Motion>", self.motion), ("<ButtonRelease-1>", self.release), ("<Shift-Button-1>", self.pan_from), ("<Shift-B1-Motion>", self.pan_to)):
            self.canvas.bind(sequence, action)

        self.speed, self.bright, self.wide = tk.DoubleVar(body, .4), tk.IntVar(body, 100), tk.IntVar(body, 100)
        for name, value, low, high, step in (("Speed", self.speed, 0, 2, .05), ("Brightness, %", self.bright, 0, 100, 1), ("Size, %", self.wide, 5, 100, 1)):
            ui_kit.slider(settings, name, value, low, high, step)
            value.trace_add("write", lambda *_: self.settle())
        ttk.Label(settings, text="Direction", style="Fact.TLabel").pack(anchor="w", pady=(10, 4))
        self.ways = Choices(settings, ("→", "←", "Bounce"), "→", self.turn)
        ttk.Label(settings, text="Layout", style="Fact.TLabel").pack(anchor="w", pady=(2, 4))
        self.layouts = {}
        for name, words in (("stage", "As on the stage"), ("rows", "In rows")):
            key = self.layouts[name] = ttk.Button(settings, text=words, style="Compact.TButton", command=lambda n=name: self.lay_out(n))
            key.pack(fill="x", pady=(0, 6))
        self.facts = {name: ui_kit.fact_row(settings, name) for name in ("Dots", "Lights with colour", "With a position")}
        ttk.Button(settings, text="Put it back", style="Compact.TButton", command=self.put_back).pack(fill="x", pady=(6, 0))

        self.remove_key = ttk.Button(looks.head, text="Remove look", width=0, style="Compact.TButton", command=self.remove)
        self.looks_holder, self.looks = responsive.shelf(looks)
        self.looks_holder.pack(fill="x", pady=(0, 6))
        self.looks_words = room_for(ttk.Label(looks, style="Muted.TLabel"), looks)
        self.looks_words.pack(fill="x")
        page.frame.bind("<Map>", self.opened, add="+")
        self.use("Select")
        self.tick()

    # ----- what is shown -----
    def opened(self, event):
        if event.widget is self.page.frame:
            self.adopt()

    def adopt(self):
        """What runs on the lights is what the page shows; else the look that was open, on the lights as they are now."""
        app, runs = self.app, getattr(self.app, "pixel_player", None)
        if runs is not None:
            if runs is not self.player:
                self.player, self.named, self.selected = runs, runs.look["name"], []
                self.load()
        elif self.player is None or self.player.patch is not app.patch:
            self.open(dict(START))
        elif self.player.held != list(app.patch.fixtures.values()):
            self.player.gather()
            self.selected = [n for n in self.selected if n in self.player.map.first]

    def running(self):
        return self.player is not None and getattr(self.app, "pixel_player", None) is self.player and self.app.pixel_layer is not None

    def open(self, look):
        """Show a look; when one is running this one takes its place."""
        was = self.running()
        try:
            player = pixel_looks.play(self.app, look) if was else pixel_looks.Player(self.app, look)
        except (OSError, ValueError, ImportError, KeyError) as error:
            self.tell(f"{error}")
            return False
        self.player, self.selected = player, []
        self.named = look["name"] if any(kept["name"] == look["name"] for kept in self.app.pixel_looks["looks"]) else None
        self.load()
        return True

    def load(self):
        """The controls as the look says."""
        look, self.loading = self.player.look, True
        self.speed.set(look["speed"])
        self.bright.set(round(look["brightness"] * 100))
        self.wide.set(round(look["size"] * 100))
        self.loading = False
        self.paint()

    def paint(self):
        look, pixels = self.player.look, self.player.map
        active = lambda on: "Active.Compact.TButton" if on else "Compact.TButton"
        for name, key in self.effects.items():
            say(key, key.cget("text"), style=active(name == look["effect"]))
        for name, key in self.layouts.items():
            say(key, key.cget("text"), style=active(name == look["layout"]))
        for name, key in self.tools.items():
            say(key, name, style=active(name == self.tool))
        self.ways.show(dict(zip(pixel_looks.DIRECTIONS, ("→", "←", "Bounce")))[look["direction"]])
        lights = look.get("lights")
        self.lights.show("Whole rig" if lights is None else "Group…" if isinstance(lights, str) else "Selected")
        self.lights.keys["Group…"].configure(text=f"Group: {lights[:16]}" if isinstance(lights, str) else "Group…")
        say(self.snap_key, f"Snap: {self.snap} %" if self.snap else "Snap: off")
        say(self.zoom_key, f"{round(self.zoom * 100)}%")
        say(self.hint, "Drag a light or a box of lights. A bar keeps its shape." if self.tool == "Move" else "Drag a box over lights, then choose Move. Shift-drag moves the view.")
        say(self.facts["Dots"], f"{len(pixels):,}")
        say(self.facts["Lights with colour"], f"{len(pixels.names):,}")
        say(self.facts["With a position"], f"{sum(n in self.app.positions for n in pixels.names):,}")
        dots = sum(len(pixels.of(n)) for n in self.selected)
        say(self.count, f"{dots:,} dots in the box" if self.selected else "")
        self.say_state()
        self.draw_looks()

    def say_state(self):
        pixels, runs = self.player.map, self.running()
        bars = len(pixels) > len(pixels.names)
        say(self.page.words, f"{len(pixels.names):,} lights · {len(pixels):,} dots{', one for every segment of a bar' if bars else ''} · {'running on the lights' if runs else 'preview only'}"
            if pixels.names else "None of these lights has red, green and blue")
        say(self.run_key, "Stop on the lights" if runs else "Run on the lights", style="Active.Compact.TButton" if runs else "Primary.Compact.TButton")

    def tell(self, words):
        say(self.looks_words, words)
        self.told = time.monotonic()

    def draw_looks(self):
        kept = [look["name"] for look in self.app.pixel_looks["looks"]]
        now = tuple(kept), self.named
        if now == self.drawn_looks:
            return
        if self.drawn_looks is None or self.drawn_looks[0] != now[0]:
            for child in self.looks.winfo_children():
                child.destroy()
            self.look_keys = {}
            for name in kept:
                key = self.look_keys[name] = ttk.Button(self.looks, text=name, style="Compact.TButton", width=max(14, len(name)), command=lambda n=name: self.recall(n))
                key.pack(side="left", padx=(0, 8))
            self.tell("A saved look is kept with the show. A cue recorded while it runs begins it at GO." if kept else "None yet. Make a look and choose Save look: it is kept with the show, and a cue can begin it.")
        self.drawn_looks = now
        for name, key in self.look_keys.items():
            say(key, name, style="Active.Compact.TButton" if name == self.named else "Compact.TButton")
        if self.named and not self.remove_key.winfo_manager():
            self.remove_key.pack(side="right")
        elif not self.named and self.remove_key.winfo_manager():
            self.remove_key.pack_forget()

    # ----- the picture -----
    def tick(self):
        wait = 300
        try:
            if self.canvas.winfo_viewable():
                began = time.perf_counter()
                self.adopt()
                self.follow_video()
                self.missing_videos()
                if self.player is not None:
                    self.draw()
                    self.say_state()
                self.took = (time.perf_counter() - began) * 1000
                wait = max(50, round(self.took * 2))         # a third of the time at the most: the lights come first
            self.page.frame.after(wait, self.tick)
        except tk.TclError:
            pass

    def where(self, points):
        """Dots on the canvas."""
        (w, h), z, (px, py) = self.size, self.zoom, self.pan
        return [(((x - .5) * z + .5 + px) * w, ((y - .5) * z + .5 + py) * h) for x, y in points]

    def at(self, event):
        """The place on the map under the pointer."""
        (w, h), z, (px, py) = self.size, self.zoom, self.pan
        return (event.x / w - .5 - px) / z + .5, (event.y / h - .5 - py) / z + .5

    def dot(self):
        w, h = self.size
        side = (w * h / max(1, len(self.player.map))) ** .5 * self.zoom
        return max(2, min(22, round(side * .62))), max(2, min(16, round(side * .45)))

    def draw(self):
        canvas, pixels = self.canvas, self.player.map
        self.size = w, h = max(40, canvas.winfo_width()), max(40, canvas.winfo_height())
        across, down = self.dot()
        np = pixel_engine.np
        shades = pixels.colours(*self.player.now()) if np is None else pixels.table(*self.player.now())
        if np is None:                                       # few dots, or patience
            self.draw_plain(shades, across, down)
            return
        image = np.empty((h, w, 3), np.uint8)
        image[:] = [int(ds.SYSTEM.palette(WELL)[i:i + 2], 16) for i in (1, 3, 5)]
        if len(pixels):
            z, (px, py) = self.zoom, self.pan
            at = np.asarray(pixels.points, float)
            x = (((at[:, 0] - .5) * z + .5 + px) * w - across / 2).astype(int)
            y = (((at[:, 1] - .5) * z + .5 + py) * h - down / 2).astype(int)
            seen = (x >= 0) & (y >= 0) & (x < w - across) & (y < h - down)
            x, y, light = x[seen], y[seen], np.maximum(shades, 26).astype(np.uint8)[seen]
            for dy in range(down):
                for dx in range(across):
                    image[y + dy, x + dx] = light
        self.image = tk.PhotoImage(master=canvas, data=b"P6 %d %d 255\n" % (w, h) + image.tobytes(), format="PPM")
        canvas.itemconfigure(self.item, image=self.image)
        self.draw_box()

    def draw_plain(self, shades, across, down):
        from light_colour import LightColour
        canvas = self.canvas
        if len(self.items) != len(shades):
            for item in self.items:
                canvas.delete(item)
            self.items = [canvas.create_rectangle(0, 0, 0, 0, outline="") for _ in shades]
        for item, (x, y), rgb in zip(self.items, self.where(self.player.map.points), shades):
            canvas.coords(item, x - across / 2, y - down / 2, x + across / 2, y + down / 2)
            canvas.itemconfigure(item, fill=LightColour("#%02x%02x%02x" % tuple(max(26, v) for v in rgb)))
        self.draw_box()

    def draw_box(self):
        canvas = self.canvas
        canvas.delete("box")
        if self.drag and self.drag[0] == "box":
            canvas.create_rectangle(*self.drag[1], *self.drag[2], outline=M.accent, dash=(4, 3), width=2, tags="box")
        elif self.selected:
            pixels = self.player.map
            spots = self.where(pixels.points[i] for n in self.selected for i in pixels.of(n))
            across, down = self.dot()
            xs, ys = [x for x, _y in spots], [y for _x, y in spots]
            canvas.create_rectangle(min(xs) - across, min(ys) - down, max(xs) + across, max(ys) + down, outline=M.accent, dash=(4, 3), width=2, tags="box")

    # ----- the pointer -----
    def under(self, event):
        across, down = self.dot()
        near = [((x - event.x) ** 2 + (y - event.y) ** 2, i) for i, (x, y) in enumerate(self.where(self.player.map.points)) if abs(x - event.x) <= across and abs(y - event.y) <= down]
        return self.player.map.cells[min(near)[1]][0] if near else None

    def press(self, event):
        if event.state & 0x0001 or self.player is None:
            return
        name = self.under(event)
        if self.tool == "Move" and name is not None:
            if name not in self.selected:
                self.selected = [name]
            pixels = self.player.map
            self.drag = "move", self.at(event), {n: pixels.place(n) for n in self.selected}, name
        else:
            self.drag = "box", (event.x, event.y), (event.x, event.y)

    def motion(self, event):
        if self.drag is None:
            return
        if self.drag[0] == "box":
            self.drag = "box", self.drag[1], (event.x, event.y)
        elif self.drag[0] == "move":
            _move, (x0, y0), places, held = self.drag
            x, y = self.at(event)
            dx, dy = x - x0, y - y0
            if self.snap:                                    # the light that is held goes to the grid, the others keep their distance
                step = self.snap / 100
                dx, dy = (round((home + d) / step) * step - home for home, d in zip(places[held], (dx, dy)))
            moved = self.player.look.setdefault("moved", {})
            for name, (px, py) in places.items():
                goal = max(0.0, min(1.0, px + dx)), max(0.0, min(1.0, py + dy))
                self.player.map.move(name, *goal)
                moved[name] = [round(v, 4) for v in goal]

    def release(self, event):
        drag, self.drag = self.drag, None
        if drag and drag[0] == "box":
            (x0, y0), one = drag[1], self.under(event)
            if abs(event.x - x0) < 4 and abs(event.y - y0) < 4:
                self.selected = [one] if one else []
            else:
                w, h = self.size
                corner = lambda x, y: ((x / w - .5 - self.pan[0]) / self.zoom + .5, (y / h - .5 - self.pan[1]) / self.zoom + .5)
                self.selected = self.player.map.inside(*corner(x0, y0), *corner(event.x, event.y))
        self.paint()

    def pan_from(self, event):
        self.drag = "pan", (event.x, event.y), self.pan

    def pan_to(self, event):
        if self.drag and self.drag[0] == "pan":
            (x, y), (px, py), (w, h) = self.drag[1], self.drag[2], self.size
            self.pan = px + (event.x - x) / w, py + (event.y - y) / h

    def use(self, tool):
        self.tool = tool
        if self.player is not None:
            self.paint()

    def next_snap(self):
        self.snap = SNAPS[(SNAPS.index(self.snap) + 1) % len(SNAPS)]
        self.paint()

    def zoom_by(self, factor):
        self.zoom = max(1.0, min(8.0, self.zoom * factor))
        if self.zoom == 1:
            self.pan = 0.0, 0.0
        self.paint()

    def fit(self):
        self.zoom, self.pan = 1.0, (0.0, 0.0)
        self.paint()

    # ----- changing the look -----
    def settle(self):
        if self.loading or self.player is None:
            return
        try:
            self.player.look.update(speed=float(self.speed.get()), brightness=self.bright.get() / 100, size=self.wide.get() / 100)
        except tk.TclError:
            pass

    def show_effect(self, name):
        if name == pixel_engine.PICTURE:
            path = filedialog.askopenfilename(parent=self.app.r, title="Picture for the map", filetypes=[("Pictures", ("*.png", "*.jpg", "*.jpeg"))])
            if not path:
                return
            try:
                from show_project import validate_screen_image
                self.player.open_picture(validate_screen_image(path))
                self.player.map.picture(self.player.image)
            except (OSError, ValueError, ImportError) as error:
                self.tell(f"That picture cannot be used: {error}")
                return
        if name == pixel_engine.VIDEO:
            path = filedialog.askopenfilename(parent=self.app.r, title="Video for the map", filetypes=[
                ("Videos", "*.mov *.mp4 *.m4v *.gif *.webp *.apng *.avi *.mkv *.webm"), ("All files", "*.*")])
            if path:
                self.prepare_video(path, True)
            return
        self.player.look["effect"] = name
        self.paint()

    # ----- videos -----
    def prepare_video(self, path, mine):
        """Read a video in the helper; ``mine``: show it here when it is ready. Everything else goes on meanwhile."""
        import pixel_video
        if self.video is not None:
            self.video[0].stop()
        try:
            self.video = pixel_video.Preparing(path), mine
        except (OSError, ValueError) as error:
            self.video = None
            self.tell(f"That video cannot be used: {error}")
            return
        self.follow_video()

    def follow_video(self):
        if self.video is None:
            return
        import os
        helper, mine = self.video
        name, state = os.path.basename(helper.path), helper.look()
        if state == "working":
            self.tell(f"Preparing {name}{f': {round(helper.share * 100)} %' if helper.share else ''}. The lights go on as they are.")
            return
        self.video = None
        if state == "failed":
            self.tell(f"{name} cannot be used: {helper.words}")
        elif mine and self.player is not None:
            try:
                self.player.open_video(helper.path, helper.key)
            except ValueError as error:
                self.tell(f"{name} cannot be used: {error}")
                return
            self.player.map.video = self.player.video
            if self.player.look["effect"] != pixel_engine.VIDEO:
                self.player.look["effect"], self.player.travelled = pixel_engine.VIDEO, 0.0
                self.speed.set(1.0)                          # as it was filmed; the patterns are usually slower
            self.paint()
            self.tell(f"{name} is ready: {self.player.video.seconds:.0f} s, then it begins again. No sound. {helper.words}")
        else:
            self.tell(f"{name} is ready. {helper.words}")

    def missing_videos(self):
        """A show from another computer: its videos are prepared here too, one after another, when the originals are there."""
        import os
        import pixel_video
        looks = self.app.pixel_looks["looks"]
        if self.app.videos_checked is not looks:
            self.app.videos_checked = looks
            self.waiting = [look for look in looks if look["effect"] == pixel_engine.VIDEO and not pixel_video.ready(look["prepared"]).exists()]
            gone = [look["name"] for look in self.waiting if not os.path.exists(look["video"])]
            self.waiting = [look for look in self.waiting if look["name"] not in gone]
            if gone:
                self.tell(f"The video of {', '.join(gone)} is not on this computer. Choose it again with Video…, then Save look.")
        if self.video is None and self.waiting:
            look = self.waiting.pop(0)
            try:
                key = pixel_video.key_of(look["video"])
            except OSError:
                return
            look["prepared"] = key                           # the same video at another place has another name
            self.prepare_video(look["video"], False)

    def turn(self, words):
        self.player.look["direction"] = pixel_looks.DIRECTIONS[("→", "←", "Bounce").index(words)]
        self.paint()

    def lay_out(self, name):
        self.player.look["layout"] = name
        self.put_back()

    def put_back(self):
        """Every light where the layout puts it."""
        self.player.look.pop("moved", None)
        self.player.lay_out()
        self.selected = []
        self.paint()

    def choose_lights(self, which):
        app = self.app
        if which == "Group…":
            import group_paths
            menu = tk.Menu(self.canvas, tearoff=False, font=str(ds.font("body")))
            for group in group_paths.all_groups(app.patch.fixtures.values()):
                menu.add_command(label=group, command=lambda g=group: self.cover(g))
            key = self.lights.keys["Group…"]
            try:
                menu.tk_popup(key.winfo_rootx(), key.winfo_rooty() + key.winfo_height())
            finally:
                menu.grab_release()
        elif which == "Selected":
            names = list(app.programmer_targets()) if app.programmer_selected.get() else []
            if names:
                self.cover(names)
            else:
                self.tell("Select lights first, on Fixtures, in the inventory or on the stage.")
        else:
            self.cover(None)

    def cover(self, lights):
        look = self.player.look
        look.pop("lights", None)
        look.pop("moved", None)
        if lights is not None:
            look["lights"] = lights
        self.player.gather()
        self.selected = []
        self.paint()

    # ----- on the lights -----
    def run(self):
        app = self.app
        if not app.command_allowed("play"):
            return
        if self.running():
            pixel_looks.stop(app)
        elif not self.player.map.names:
            self.tell("None of these lights has red, green and blue.")
        else:
            self.player.by_cue = False
            app.pixel_player, app.pixel_layer = self.player, self.player.layer
        self.paint()

    def capture(self):
        """The colours of this moment into the programmer, where they can be changed and recorded like any others."""
        from fixture_attributes import set_attributes
        import cue_playback
        app = self.app
        if not app.command_allowed("play"):
            return
        before = app.programmer_state()
        cue_playback.edit_begins(app)
        found = self.player.map.values(*self.player.now())
        for name, values in found.items():
            if name in app.patch.levels:
                set_attributes(app.patch, [name], values)
                cue_playback.mark_overrides(app, [name], values)
        app.history.record(before, app.programmer_state())
        app.refresh_table()
        self.tell(f"The colours of this moment are in the programmer of {len(found):,} lights.")

    def window(self):
        from advanced_preview import open_pixel_map
        pixel_looks.stop(self.app)
        return open_pixel_map(self.app)

    # ----- keeping -----
    def recall(self, name):
        look = next((look for look in self.app.pixel_looks["looks"] if look["name"] == name), None)
        if look is not None:
            self.open(dict(look, moved=dict(look.get("moved", {}))))

    def save(self, name=None):
        app = self.app
        if not app.command_allowed("record"):
            return False
        name = name or simpledialog.askstring("Save look", "Name of this look. An existing one with that name is replaced:", initialvalue=self.named or f"Look {len(app.pixel_looks['looks']) + 1}", parent=app.r)
        if not name:
            return False
        looks = app.pixel_looks["looks"]
        try:
            clean = pixel_looks.check(dict(self.player.look, name=name), app.patch.fixtures)
            place = next((i for i, look in enumerate(looks) if look["name"].casefold() == clean["name"].casefold()), None)
            if place is None and len(looks) >= pixel_looks.MOST:
                raise ValueError(f"A show keeps up to {pixel_looks.MOST} looks")
        except ValueError as error:
            messagebox.showerror("Save look", str(error), parent=app.r)
            return False
        if place is None:
            looks.append(clean)
        else:
            old, looks[place] = looks[place]["name"], clean
            for key, begun in app.pixel_looks["cues"].items():
                if begun == old:
                    app.pixel_looks["cues"][key] = clean["name"]
        self.player.look["name"] = self.named = clean["name"]
        self.paint()
        self.tell(f"{clean['name']} is kept with the show. Save the show to keep it on the disk.")
        return True

    def save_scene(self, slot=None):
        """A cue that begins this look at GO."""
        app = self.app
        slot = slot or simpledialog.askinteger("Save as scene", f"Executor 1 to 10 in bank {app.bank.get()}. The scene holds the lights as they are in the programmer now, and begins this look at GO:",
                                               minvalue=1, maxvalue=10, parent=app.r)
        if not slot:
            return
        key = app.bank.get(), slot - 1
        if key in app.cues and not messagebox.askyesno("Save as scene", f"Executor {slot} already has a cue. Replace it?", parent=app.r):
            return
        same = self.named and next((look for look in app.pixel_looks["looks"] if look["name"] == self.named), None)
        if not same or pixel_looks.check(self.player.look, app.patch.fixtures) != same:
            if not self.save():
                return
        app.store(slot - 1)
        if key in app.cues:
            app.pixel_looks["cues"][f"{key[0]}:{key[1]}"] = self.named
            self.tell(f"Executor {slot} begins {self.named} at GO. Levels come from the cue: a light at 0 stays dark.")

    def remove(self):
        app, name = self.app, self.named
        used = [key for key, begun in app.pixel_looks["cues"].items() if begun == name]
        if not app.command_allowed("record") or not messagebox.askyesno("Remove look", f"Remove {name} from the show?" + (f" {len(used)} cue{'s' if len(used) != 1 else ''} will no longer begin it." if used else ""), parent=app.r):
            return
        app.pixel_looks["looks"] = [look for look in app.pixel_looks["looks"] if look["name"] != name]
        for key in used:
            del app.pixel_looks["cues"][key]
        self.named = None
        self.paint()


def build_pixel_mapping(tabs, app):
    app.pixel_mapping = PixelMapping(tabs, app)
    return app.pixel_mapping
