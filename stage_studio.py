"""Pulse AI Stage Studio, step 6.1 and 6.2 (Phase 6, experimental): a stage photo to work on, and scene suggestions.

Left, the photo: mark the floor corners and two points of known height, and the program knows the camera (photo_stage.py).
The show's lights are then drawn over the photo, and lights clicked in the photo become suggested places.
Right, a sentence becomes three scenes (scene_suggest.py). They play in this window only.

The preview works on copies: it never touches the programmer, the cues or the output, so it is safe whatever the console is
doing. Only "Place" and "Add as cue" change the show, both refuse while output is on, and both can be undone or deleted.
The photo stays on this computer: only its path and the marks are remembered, in the settings folder, not in the show.
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from types import SimpleNamespace

import lighting_state
import service_template
from effect_layers import KIND_OF, EffectEngine
from photo_stage import PhotoError, PhotoStage, suggest_placements
from scene_suggest import suggest
from stage3d import Camera
from stage_proposals import ProposalError, accept, require_output_off

CORNERS = ("front left", "front right", "back right", "back left")
NEEDS = {"movement": ("Pan", "Tilt"), "colour": ("Red", "Green", "Blue"), "intensity": ("Dimmer",)}
PHOTO_TYPES = [("Photos", "*.jpg *.jpeg *.png *.heic *.JPG *.JPEG *.PNG *.HEIC"), ("All files", "*")]
LARGEST = 40 * 1024 * 1024


def load_photo(path, width, height, master):
    """The photo scaled to fit, as a Tk image. Uses Pillow where it is installed, and the Mac's own converter otherwise."""
    if os.path.getsize(path) > LARGEST:
        raise ValueError("That file is larger than 40 MB")
    try:
        from PIL import Image, ImageOps, ImageTk
    except ImportError:
        Image = None
    if Image is not None:
        picture = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        picture.thumbnail((width, height))
        return ImageTk.PhotoImage(picture, master=master)
    if sys.platform != "darwin":
        return tk.PhotoImage(master=master, file=path)            # PNG and GIF only
    with tempfile.TemporaryDirectory(prefix="pulse-photo-") as folder:
        out = os.path.join(folder, "photo.png")
        info = subprocess.run(["/usr/bin/sips", "-g", "pixelWidth", "-g", "pixelHeight", path], capture_output=True, text=True)
        size = [int(word) for word in info.stdout.split() if word.isdigit()]
        if info.returncode or len(size) < 2:
            raise ValueError("That file is not a photo this Mac can read")
        w, h = size[-2:]
        share = min(1, width / w, height / h)
        subprocess.run(["/usr/bin/sips", "-s", "format", "png", "-z", str(max(1, round(h * share))),
                        str(max(1, round(w * share))), path, "--out", out], check=True, capture_output=True)
        return tk.PhotoImage(master=master, file=out)


class ScenePlayer:
    """Plays one suggested scene on a copy of the patch: {fixture: (colour, brightness 0-1, sway x, sway y)}."""

    def __init__(self, patch, scene):
        levels = {name: dict(values) for name, values in patch.levels.items()}
        for name in levels:
            levels[name].update(service_template.look_values(scene.look, levels[name]))
        self.patch = SimpleNamespace(fixtures=dict(patch.fixtures), levels=levels, blackout=False)
        self.engine = EffectEngine()
        for item in scene.effects:
            names = [n for n, f in patch.fixtures.items() if all(a in f.channels for a in NEEDS[KIND_OF[item["shape"]]])]
            if names:
                self.engine.add(item["shape"], names, **{k: v for k, v in item.items() if k != "shape"})

    def frame(self, now):
        self.engine.step(now)
        moves = self.engine.contributions(self.patch)
        result = {}
        for name, levels in self.patch.levels.items():
            dimmer = levels.get("Dimmer", 255)
            values, level, _changed = lighting_state.resolve(self.patch, {name: dimmer}, now, names=[name], layers=moves)[name]
            white = values.get("White", 0)
            colour = tuple(min(255, values.get(k, 0) + white) for k in ("Red", "Green", "Blue"))
            sway = moves.get(name, {}).get("move", (0, 0))
            result[name] = (colour, level / 255, sway[0] / 127, sway[1] / 127)
        return result


class StageStudio:
    WIDTH, HEIGHT = 880, 560

    def __init__(self, app):
        self.app = app
        self.photo_path, self.image, self.stage = None, None, None
        self.corners, self.heights, self.sightings, self.places = [], [], [], []
        self.scenes, self.player, self.started = [], None, 0.0
        self.mode, self.dragging = "corners", None
        window = self.window = tk.Toplevel(app.r)
        window.title("Stage Studio (experimental)")
        window.protocol("WM_DELETE_WINDOW", self.close)
        outer = ttk.Frame(window, padding=14)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Stage Studio", style="Section.TLabel").pack(anchor="w")
        ttk.Label(outer, style="Muted.TLabel", text="Experimental. Nothing here is sent to the lights, and the photo stays on "
                  "this computer.").pack(anchor="w", pady=(0, 8))
        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True)
        left, right = ttk.Frame(body), ttk.Frame(body, padding=(14, 0, 0, 0))
        left.pack(side="left", fill="both", expand=True)
        right.pack(side="right", fill="y")

        row = ttk.Frame(left)
        row.pack(fill="x", pady=(0, 6))
        ttk.Button(row, text="Choose photo…", style="Compact.TButton", command=self.choose).pack(side="left", padx=(0, 6))
        ttk.Button(row, text="Mark again", style="Compact.TButton", command=self.restart).pack(side="left", padx=(0, 6))
        self.find_button = ttk.Button(row, text="Mark lights", style="Compact.TButton", command=self.mark_lights)
        self.find_button.pack(side="left", padx=(0, 6))
        ttk.Label(row, text="Height (m)", style="Muted.TLabel").pack(side="left", padx=(8, 4))
        self.height = tk.StringVar(window, value=f"{app.stage_dims[2] * .8:g}")
        ttk.Spinbox(row, textvariable=self.height, from_=.5, to=app.stage_dims[2], increment=.1, width=5).pack(side="left")
        self.canvas = tk.Canvas(left, width=self.WIDTH, height=self.HEIGHT, background="#05090f", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", lambda _e: self.release())
        self.status = ttk.Label(left, style="Muted.TLabel", wraplength=self.WIDTH, justify="left")
        self.status.pack(anchor="w", pady=(6, 0))
        self.place_rows = ttk.Frame(left)
        self.place_rows.pack(fill="x")

        ttk.Label(right, text="What is the scene for?", style="TLabel").pack(anchor="w")
        self.brief = tk.StringVar(window, value="slow worship, deep blue, heads still")
        entry = ttk.Entry(right, textvariable=self.brief, width=38)
        entry.pack(fill="x", pady=(2, 6))
        entry.bind("<Return>", lambda _e: self.ask())
        ttk.Button(right, text="Suggest scenes", style="Primary.Compact.TButton", command=self.ask).pack(anchor="w")
        self.cards = ttk.Frame(right)
        self.cards.pack(fill="both", expand=True, pady=(10, 0))
        self.message = ttk.Label(right, style="Muted.TLabel", wraplength=330, justify="left")
        self.message.pack(anchor="w")
        self.load_marks()
        self.say()
        self.tick()

    # ----- the photo ---------------------------------------------------------------------------------------------
    def choose(self):
        path = filedialog.askopenfilename(parent=self.window, title="Choose a photo of the stage", filetypes=PHOTO_TYPES)
        if path:
            self.open_photo(path)

    def open_photo(self, path):
        try:
            self.image = load_photo(path, self.WIDTH, self.HEIGHT, self.window)
        except (OSError, ValueError, tk.TclError, subprocess.SubprocessError) as error:
            messagebox.showerror("Stage Studio", f"The photo could not be opened: {error}", parent=self.window)
            return False
        self.photo_path = path
        self.restart()
        return True

    def restart(self):
        self.corners, self.heights, self.sightings, self.places, self.stage = [], [], [], [], None
        self.mode = "corners"
        self.show_places()
        self.say()

    def mark_lights(self):
        if self.stage is None:
            self.say("First mark the floor corners and two heights.")
            return
        self.mode = "corners" if self.mode == "lights" else "lights"
        self.say()

    def say(self, text=None):
        if text is None:
            if self.image is None:
                text = "Choose a photo that shows the whole stage floor, taken from the audience."
            elif len(self.corners) < 4:
                text = f"Click the {CORNERS[len(self.corners)]} corner of the stage floor, as seen from the audience."
            elif len(self.heights) < 2:
                side = "left" if not self.heights else "right"
                text = (f"Set Height to the truss height, then click the {side} end of a truss. It must hang over the "
                        "back edge of the stage; drag any mark to correct it.")
            elif self.mode == "lights":
                text = "Click each light on that truss. Then check the suggested places below."
            elif self.stage is not None:
                text = f"Measured, within {self.stage.error:.0f} pixels. The show's lights are drawn over the photo."
        if text is not None:
            self.status.configure(text=text)

    def known_height(self):
        value = float(self.height.get().replace(",", "."))
        if not 0 < value <= self.app.stage_dims[2]:
            raise ValueError
        return value

    def press(self, event):
        if self.image is None:
            return
        marks = [(self.corners, i, p) for i, p in enumerate(self.corners)] + [(self.heights, i, p[0]) for i, p in enumerate(self.heights)]
        near = min(marks, key=lambda m: math.dist(m[2], (event.x, event.y)), default=None)
        if near and math.dist(near[2], (event.x, event.y)) < 14:
            self.dragging = near[:2]
            return
        if len(self.corners) < 4:
            self.corners.append((event.x, event.y))
        elif len(self.heights) < 2 or self.mode == "lights":
            try:
                height = self.known_height()
            except ValueError:
                self.say(f"Height must be a number up to {self.app.stage_dims[2]:g} metres, the stage height of this show.")
                return
            if self.mode == "lights":
                self.sightings.append((event.x, event.y, height))
                self.suggest_places()
                return
            width, depth, _height = self.app.stage_dims
            self.heights.append(((event.x, event.y), (0.0 if not self.heights else width, depth, height)))
        self.measure()

    def drag(self, event):
        if self.dragging:
            marks, index = self.dragging
            marks[index] = (event.x, event.y) if marks is self.corners else ((event.x, event.y), marks[index][1])

    def release(self):
        if self.dragging:
            self.dragging = None
            self.measure()

    def measure(self):
        self.stage = None
        if self.image is not None and len(self.corners) == 4 and len(self.heights) == 2:
            try:
                self.stage = PhotoStage((self.image.width(), self.image.height()), self.corners, self.app.stage_dims, self.heights)
                self.save_marks()
            except PhotoError as error:
                self.say(str(error))
                return
        self.say()

    # ----- places --------------------------------------------------------------------------------------------------
    def suggest_places(self):
        free = [n for n in self.app.patch.fixtures if n not in self.app.positions] or list(self.app.patch.fixtures)
        try:
            self.places = suggest_placements(self.stage, self.sightings, free)
        except PhotoError as error:
            self.say(str(error))
        self.show_places()

    def show_places(self):
        for child in self.place_rows.winfo_children():
            child.destroy()
        if not self.places:
            return
        for place in self.places[:4]:
            row = ttk.Frame(self.place_rows)
            row.pack(fill="x", pady=1)
            width, depth, _h = self.app.stage_dims
            ttk.Label(row, text=f"{place.name[-24:]}: {place.position[0] * width:.1f} m across, {place.position[1] * depth:.1f} m deep, "
                      f"give or take {place.uncertainty:.1f} m").pack(side="left")
        more = f"{len(self.places)} places. " if len(self.places) > 4 else ""
        ttk.Label(self.place_rows, style="Muted.TLabel", text=more + "Names are given from left to right: a guess. Use Identify "
                  "to check each light.").pack(anchor="w")
        row = ttk.Frame(self.place_rows)
        row.pack(anchor="w", pady=(4, 0))
        ttk.Button(row, text="Place in the show", style="Compact.TButton", command=self.accept_places).pack(side="left", padx=(0, 6))
        ttk.Button(row, text="Forget", style="Compact.TButton", command=self.forget_places).pack(side="left")

    def forget_places(self):
        self.sightings, self.places = [], []
        self.show_places()

    def accept_places(self):
        """All or nothing: the plan is put back when one place is refused."""
        app = self.app
        saved = dict(app.positions), dict(app.mounts)
        try:
            for place in self.places:
                place.accept(app)
        except ProposalError as error:
            app.positions.clear(), app.positions.update(saved[0]), app.mounts.clear(), app.mounts.update(saved[1])
            self.say(str(error))
            return
        count = len(self.places)
        self.forget_places()
        self.mode = "corners"
        self.say(f"{count} lights placed on the plan. Their addresses and aim did not change.")

    # ----- scenes ----------------------------------------------------------------------------------------------------
    def ask(self):
        try:
            self.scenes = suggest(self.brief.get(), list(self.app.palettes.get("Position") or {}))
        except ValueError as error:
            self.message.configure(text=str(error))
            return
        self.play(self.scenes[0])
        self.show_scenes()

    def play(self, scene):
        self.player, self.started = ScenePlayer(self.app.patch, scene), time.monotonic()
        self.playing = scene
        self.show_scenes()

    def show_scenes(self):
        for child in self.cards.winfo_children():
            child.destroy()
        for scene in self.scenes:
            look = scene.look
            card = ttk.Frame(self.cards, style="Card.TFrame", padding=10)
            card.pack(fill="x", pady=(0, 8))
            head = ttk.Frame(card)
            head.pack(fill="x")
            swatch = tk.Canvas(head, width=22, height=22, highlightthickness=0, background=self.cards_colour())
            swatch.create_oval(2, 2, 20, 20, fill=look["colour"], outline="")
            swatch.pack(side="left", padx=(0, 8))
            ttk.Label(head, text=look["name"]).pack(side="left")
            effects = ", ".join(e["shape"] for e in scene.effects) or "still"
            ttk.Label(card, style="Muted.TLabel", text=f"{look['intensity']:g} % · fade {look['fade']:g} s · {effects}").pack(anchor="w")
            ttk.Label(card, style="Muted.TLabel", text=". ".join(scene.reasons), wraplength=310, justify="left").pack(anchor="w")
            row = ttk.Frame(card)
            row.pack(anchor="w", pady=(6, 0))
            ttk.Button(row, text="Playing" if scene is getattr(self, "playing", None) else "Play here",
                       style="Compact.TButton", command=lambda s=scene: self.play(s)).pack(side="left", padx=(0, 6))
            ttk.Button(row, text="Dimmer", style="Compact.TButton", command=lambda s=scene: self.change(s, -10)).pack(side="left", padx=(0, 6))
            ttk.Button(row, text="Brighter", style="Compact.TButton", command=lambda s=scene: self.change(s, 10)).pack(side="left", padx=(0, 6))
            ttk.Button(row, text="Add as cue", style="Compact.TButton", command=lambda s=scene: self.add(s)).pack(side="left")

    def cards_colour(self):
        import design_system
        return design_system.SYSTEM.theme.panel

    def change(self, scene, step):
        scene.look["intensity"] = float(max(5, min(100, scene.look["intensity"] + step)))
        self.play(scene)

    def free_slot(self):
        return next((bank, slot) for bank in range(1, 10000) for slot in range(10) if (bank, slot) not in self.app.cues)

    def add(self, scene):
        try:
            if not self.app.command_allowed("record"):
                return
            key = accept(self.app, scene, self.free_slot())
        except ProposalError as error:
            self.message.configure(text=str(error))
            return
        self.message.configure(text=f"{scene.look['name']} is now cue {key[0]}.{key[1] + 1}. Edit it like any other cue. "
                               "Undo takes it away.")

    # ----- drawing -----------------------------------------------------------------------------------------------------
    def project(self, point):
        try:
            if self.stage is not None:
                return self.stage.project(*point)
            seen = Camera(self.app.stage_dims, self.WIDTH, self.HEIGHT).project(point)
            return seen and seen[:2]
        except PhotoError:
            return None

    def draw(self, now):
        c = self.canvas
        c.delete("all")
        if self.image is not None:
            c.create_image(0, 0, image=self.image, anchor="nw")
        width, depth, height = self.app.stage_dims
        if self.stage is not None or self.image is None:
            corners = [self.project(p) for p in ((0, 0, 0), (width, 0, 0), (width, depth, 0), (0, depth, 0))]
            if all(corners):
                c.create_polygon(*[v for p in corners for v in p], fill="", outline="#49e2ef", dash=(4, 3))
            looks = self.player.frame(now) if self.player else {}
            for name, (fx, fy) in self.app.positions.items():
                if name not in self.app.patch.fixtures:
                    continue
                hang = self.app.mounts.get(name, (height * .8, 0, "Truss"))[0]
                x, y = fx * width, fy * depth
                lamp = self.project((x, y, hang))
                if lamp is None:
                    continue
                colour, bright, sway_x, sway_y = looks.get(name, ((120, 140, 160), 0, 0, 0))
                if bright > .01:
                    spot = self.project((max(0, min(width, x + 2 * sway_x)), max(0, min(depth, y - 1 + 2 * sway_y)), 0))
                    if spot:
                        shade = "#%02x%02x%02x" % tuple(round(v * bright) for v in colour)
                        spread = max(8, abs(lamp[1] - spot[1]) * .12)
                        c.create_polygon(*lamp, spot[0] - spread, spot[1], spot[0] + spread, spot[1], fill="", outline=shade, width=2)
                        c.create_line(*lamp, *spot, fill=shade, width=2)
                        c.create_oval(spot[0] - spread, spot[1] - spread / 3, spot[0] + spread, spot[1] + spread / 3, fill=shade,
                                      outline="")
                c.create_oval(lamp[0] - 5, lamp[1] - 5, lamp[0] + 5, lamp[1] + 5, outline="#e8f0f6", fill="#101820")
        for index, (x, y) in enumerate(self.corners):
            self.mark(x, y, str(index + 1), "#49e2ef")
        for (x, y), point in self.heights:
            self.mark(x, y, f"{point[2]:g} m", "#f0b86e")
        for x, y, _height in self.sightings:
            c.create_rectangle(x - 6, y - 6, x + 6, y + 6, outline="#a58bff", width=2)
        if self.player:
            c.create_text(12, 12, anchor="nw", fill="#a9bed5", text="Colour, brightness and speed. Where the heads point is not known.")

    def mark(self, x, y, text, colour):
        self.canvas.create_line(x - 9, y, x + 9, y, fill=colour, width=2)
        self.canvas.create_line(x, y - 9, x, y + 9, fill=colour, width=2)
        self.canvas.create_text(x + 11, y - 11, text=text, fill=colour, anchor="w")

    def tick(self):
        try:
            if not self.window.winfo_exists():
                return
            self.draw(time.monotonic() - self.started)
            self.window.after(80, self.tick)
        except tk.TclError:
            pass

    # ----- remembering ---------------------------------------------------------------------------------------------------
    @staticmethod
    def marks_path():
        from operator_preferences import preferences_path
        return preferences_path().with_name("stage-studio.json")

    def save_marks(self):
        try:
            path = self.marks_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"photo": self.photo_path, "corners": self.corners, "heights": self.heights,
                                        "stage": self.app.stage_dims}), encoding="utf-8")
        except OSError:
            pass                                     # a read-only folder: the marks last until the window closes

    def load_marks(self):
        try:
            data = json.loads(self.marks_path().read_text(encoding="utf-8"))
            if tuple(data["stage"]) != tuple(self.app.stage_dims) or not os.path.isfile(data["photo"]):
                return
            corners = [tuple(map(float, p)) for p in data["corners"]]
            heights = [(tuple(map(float, u)), tuple(map(float, p))) for u, p in data["heights"]]
        except (OSError, ValueError, KeyError, TypeError):
            return
        if self.open_photo(data["photo"]):
            self.corners, self.heights = corners, heights
            self.measure()

    def close(self):
        self.app.stage_studio = None
        self.window.destroy()


def open_studio(app):
    studio = getattr(app, "stage_studio", None)
    if studio is not None:
        studio.window.lift()
        return studio
    app.stage_studio = StageStudio(app)
    return app.stage_studio
