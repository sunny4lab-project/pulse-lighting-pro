"""Pulse AI Stage Studio (Phase 6, experimental): the window. Nothing here is ever sent to the lights.

Left, the stage: a photo with the show's light calculated onto it, or a 3D stage seen from any side. Right, five steps:
Photos (marks and sizes), Find (lights in the photo), Zones (pulpit, choir, ...), Scenes (suggestions), View (haze, angles).

Scenes play on COPIES of the show: never the programmer, the cues or the output, so looking is safe whatever the console does.
Light is drawn, and photos are read, in another process (studio_worker.py), away from the DMX thread. Only "Place in the show"
and "Add as cue" change what the lights may do later; both refuse while output is on. Marks and zones are saved in the show.
What uses an AI model says so where it is used: scenes by "word rules" and lights by "bright spots" are fixed arithmetic.
"""
import math
import os
import time
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk
from types import SimpleNamespace

import lighting_state
import scene_assistant
import scene_suggest
import stage_render
import studio_layout
from effect_layers import EffectEngine
from light_colour import LightColour
from photo_stage import PhotoError, triangulate
from stage3d import Camera, clamp_orbit
from stage_layout import dimensions
from stage_proposals import Placement, ProposalError, accept, require_output_off

CORNERS = ("front left", "front right", "back right", "back left")
ABOVE = ("back left", "back right", "front left", "front right")
PHOTO_TYPES = [("Photos", "*.jpg *.jpeg *.png *.heic *.JPG *.JPEG *.PNG *.HEIC"), ("All files", "*")]
VIEWPOINTS = (("Front", (0, 12), 1.0), ("Left side", (62, 14), 1.0), ("Right side", (-62, 14), 1.0), ("Rear", (180, 14), 1.0),
              ("Elevated", (0, 55), 1.0), ("Balcony", (18, 30), 1.0))
STEPS = ("Photos", "Find", "Zones", "Scenes", "View")
LIGHT_KINDS = ("light", "moving head", "PAR or wash light", "LED bar", "spotlight", "strobe", "other light")
AREA_KINDS = {"pulpit": "Pulpit", "choir area": "Choir", "musicians area": "Musicians", "altar": "Altar", "screen": "Screen"}
KEY_ACCOUNT = "stage-studio-claude"


class ScenePlayer:
    """Plays one suggested scene on a copy of the patch: {fixture: (colour, brightness 0-1, sway x, sway y)}."""

    def __init__(self, patch, scene):
        levels = {name: dict(values) for name, values in patch.levels.items()}
        for name in levels:
            levels[name].update(scene.values(name, levels[name]))
        self.patch = SimpleNamespace(fixtures=dict(patch.fixtures), levels=levels, blackout=False)
        self.engine, self.moving = EffectEngine(), False
        for item in scene.effects:
            names = scene.effect_targets(item["shape"], patch.fixtures)
            if names:
                self.moving = True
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


class Pane:
    """One picture on the canvas (two when scenes are compared), with the frame it is waiting for."""

    def __init__(self):
        self.player, self.scene, self.started = None, None, time.monotonic()
        self.image, self.asked, self.waiting = None, None, False
        self.x, self.y, self.w, self.h = 0, 0, 2, 2             # where the picture lies on the canvas

    def play(self, patch, scene):
        self.player, self.scene, self.started, self.asked = ScenePlayer(patch, scene), scene, time.monotonic(), None


class StageStudio:
    def __init__(self, app):
        self.app = app
        if not getattr(app, "studio_layout", None):
            app.studio_layout = studio_layout.empty()
        self.photo, self.stage = None, None                    # the photo shown (None: 3D stage) and its measured camera
        self.mode, self.dragging, self.orbit, self.zoom = None, None, (0.0, 12.0), 1.0
        self.found, self.sightings, self.places, self.placed_before, self.first_sight = [], [], [], None, None
        self.scenes, self.chosen, self.compare = [], None, False
        self.panes, self.rate, self.busy, self.problem = [Pane(), Pane()], [], None, None
        self.worker, self.dirty, self.drawn = None, True, None
        window = self.window = tk.Toplevel(app.r)
        window.title("Stage Studio (experimental)")
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.minsize(900, 560)
        window.geometry(f"{min(1340, window.winfo_screenwidth() - 40)}x{min(800, window.winfo_screenheight() - 90)}")
        outer = ttk.Frame(window, padding=12)
        outer.pack(fill="both", expand=True)
        head = ttk.Frame(outer)
        head.pack(fill="x", pady=(0, 8))
        ttk.Label(head, text="Stage Studio", style="Section.TLabel").pack(side="left")
        ttk.Label(head, style="Muted.TLabel", text="Experimental. Nothing here is sent to the lights.").pack(side="left", padx=12)
        import design_system
        wide = min(round(400 * design_system.SYSTEM.scale), round(.48 * min(1340, window.winfo_screenwidth() - 40)))
        right = ttk.Frame(outer, width=wide)
        right.pack(side="right", fill="y", padx=(12, 0))
        right.pack_propagate(False)
        steps = ttk.Frame(right)
        steps.pack(fill="x", pady=(0, 8))
        self.step_buttons = {}
        for step in STEPS:
            self.step_buttons[step] = ttk.Button(steps, text=step, style="Compact.TButton", width=1, command=lambda s=step: self.show_step(s))
        columns = 3                                                        # two rows, so that no word is cut at any text size
        for index, button in enumerate(self.step_buttons.values()):
            button.grid(row=index // columns, column=index % columns, sticky="ew", padx=(0, 3), pady=(0, 3))
            steps.columnconfigure(index % columns, weight=1, uniform="step")
        self.wrap = wide - 40
        self.status = ttk.Label(outer, style="Muted.TLabel", justify="left")
        self.status.pack(side="bottom", anchor="w", pady=(6, 0))
        self.canvas = tk.Canvas(outer, background="#05090f", highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        for event, call in (("<Button-1>", self.press), ("<B1-Motion>", self.drag), ("<MouseWheel>", self.wheel)):
            self.canvas.bind(event, call)
        self.canvas.bind("<ButtonRelease-1>", lambda _e: self.release())
        holder = tk.Canvas(right, highlightthickness=0, background=self.colour("bg"))
        bar = ttk.Scrollbar(right, orient="vertical", command=holder.yview)
        holder.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        holder.pack(side="left", fill="both", expand=True)
        self.panel, self.holder = ttk.Frame(holder), holder
        inside = holder.create_window(0, 0, window=self.panel, anchor="nw")
        self.panel.bind("<Configure>", lambda _e: holder.configure(scrollregion=holder.bbox("all")))
        holder.bind("<Configure>", lambda e: holder.itemconfigure(inside, width=e.width))
        self.brief = tk.StringVar(window, value="Create a slow blue and purple worship scene")
        self.part = tk.StringVar(window, value="Worship")
        self.height = tk.StringVar(window, value=f"{app.stage_dims[2] * .8:g}")
        self.above = tk.StringVar(window, value=ABOVE[0])
        self.zone_kind = tk.StringVar(window, value=studio_layout.KINDS[0])
        self.message_text = tk.StringVar(window)
        if stage_render.available():
            import studio_worker
            self.worker = studio_worker.Worker()
        else:
            self.problem = "This build has no picture engine (numpy and Pillow), so light cannot be drawn."
        self.step = "Photos"
        if self.data["photos"]:
            self.select_photo(self.data["photos"][0])
        self.show_step("Photos")
        self.say()
        self.timer = None
        self.tick()

    # ----- small helpers -------------------------------------------------------------------------------------------------
    @property
    def data(self):
        return self.app.studio_layout

    @staticmethod
    def colour(name):
        import design_system
        return getattr(design_system.SYSTEM.theme, name)

    def ask(self, op, done, **settings):
        if self.worker is None:
            done({"error": self.problem}, b"")
        else:
            self.worker.ask(op, done, **settings)

    def tell(self, text):
        self.message_text.set(text)

    def button(self, parent, text, command, primary=False, side="left"):
        made = ttk.Button(parent, text=text, width=2 if text == "✕" else 0, command=command, style="Primary.Compact.TButton" if primary else "Compact.TButton")
        made.pack(side=side, padx=(0, 6), pady=2)
        return made

    def row(self, pady=(0, 4)):
        made = ttk.Frame(self.panel)
        made.pack(fill="x", pady=pady)
        return made

    def heading(self, text):
        ttk.Label(self.panel, text=text).pack(anchor="w", pady=(8, 2))

    def note(self, text):
        ttk.Label(self.panel, text=text, style="Muted.TLabel", wraplength=self.wrap, justify="left").pack(anchor="w", pady=(0, 4))

    def show_step(self, step):
        self.step = step
        for name, button in self.step_buttons.items():
            button.configure(style="Primary.Compact.TButton" if name == step else "Compact.TButton")
        for child in self.panel.winfo_children():
            child.destroy()
        self.holder.yview_moveto(0)
        getattr(self, "panel_" + step.lower())()
        ttk.Label(self.panel, textvariable=self.message_text, wraplength=self.wrap, justify="left").pack(anchor="w", pady=(8, 0))
        if step != "Photos" and self.mode in ("corners", "heights"):
            self.mode = None
        elif step == "Photos" and self.photo and self.stage is None:
            self.mode = "corners" if len(self.photo["corners"]) < 4 else "heights"
        self.say()

    # ----- step 1: photos -----------------------------------------------------------------------------------------------
    def panel_photos(self):
        row = self.row()
        self.button(row, "Add photo…", self.choose, primary=True)
        self.button(row, "3D stage", lambda: self.select_photo(None))
        for photo in self.data["photos"]:
            row = self.row()
            fits = studio_layout.measured(photo, self.app.stage_dims) is not None
            self.button(row, ("▸ " if photo is self.photo else "") + photo["name"][:18], lambda p=photo: self.select_photo(p))
            ttk.Label(row, text=photo["view"] + (" · measured" if fits else " · not marked"), style="Muted.TLabel").pack(side="left")
        if self.photo:
            row = self.row((8, 4))
            ttk.Label(row, text="Seen from").pack(side="left", padx=(0, 6))
            view = ttk.Combobox(row, values=studio_layout.VIEWS, state="readonly", width=11)
            view.set(self.photo["view"])
            view.pack(side="left")
            view.bind("<<ComboboxSelected>>", lambda _e: (self.photo.update(view=view.get()), self.show_step("Photos")))
            row = self.row()
            self.button(row, "Mark again", self.restart)
            self.button(row, "Remove photo", self.remove_photo)
        self.heading("Stage size (metres)")
        row = self.row()
        self.sizes = []
        for label, value in zip(("Width", "Depth", "Height"), self.app.stage_dims):
            var = tk.StringVar(self.window, value=f"{value:g}")
            ttk.Label(row, text=label, style="Muted.TLabel").pack(side="left")
            ttk.Entry(row, textvariable=var, width=5).pack(side="left", padx=(2, 6))
            self.sizes.append(var)
        self.button(self.row(), "Set stage size", self.set_size)
        self.heading("Known height")
        row = self.row()
        ttk.Entry(row, textvariable=self.height, width=6).pack(side="left")
        ttk.Label(row, text="m, straight above the", style="Muted.TLabel").pack(side="left", padx=6)
        ttk.Combobox(row, textvariable=self.above, values=ABOVE, state="readonly", width=10).pack(side="left")
        self.note("Measure the real stage first: every place found in a photo depends on these numbers. The photo stays on this "
                  "computer; the show remembers where it is and the marks.")

    def choose(self):
        path = filedialog.askopenfilename(parent=self.window, title="Choose a photo of the stage", filetypes=PHOTO_TYPES)
        if path:
            self.add_photo(path)

    def add_photo(self, path):
        if len(self.data["photos"]) >= studio_layout.MOST["photos"]:
            self.tell("This show already has as many photos as it can hold.")
            return

        def opened(head, _body):
            if "error" in head:
                messagebox.showerror("Stage Studio", f"The photo could not be opened: {head['error']}", parent=self.window)
                return
            used = {p["name"].casefold() for p in self.data["photos"]}
            stem = "".join(c for c in os.path.splitext(os.path.basename(path))[0] if c.isprintable()).strip()[:30] or "Photo"
            name = next(n for n in (stem, *(f"{stem} {i}" for i in range(2, 99))) if n.casefold() not in used)
            taken = {p["view"] for p in self.data["photos"]}
            photo = {"name": name, "view": next((v for v in studio_layout.VIEWS if v not in taken), "Front"), "path": path,
                     "size": list(head["size"]), "corners": [], "heights": []}
            self.data["photos"].append(photo)
            self.select_photo(photo)
        self.ask("open", opened, path=path)

    def select_photo(self, photo):
        self.photo, self.found, self.sightings, self.places, self.mode = photo, [], [], [], None
        self.stage = studio_layout.measured(photo, self.app.stage_dims) if photo else None
        if photo and self.stage is None:
            self.mode = "corners" if len(photo["corners"]) < 4 else "heights"
        self.redraw()
        if self.step in ("Photos", "Find"):
            self.show_step(self.step)
        self.say()

    def restart(self):
        self.photo.update(corners=[], heights=[])
        self.select_photo(self.photo)

    def remove_photo(self):
        self.data["photos"].remove(self.photo)
        self.select_photo(self.data["photos"][0] if self.data["photos"] else None)

    def set_size(self):
        app = self.app
        if not app.command_allowed("record"):
            return
        try:
            dims = dimensions(*(v.get().replace(",", ".") for v in self.sizes))
            require_output_off(app)
            if any(m[0] > dims[2] for m in app.mounts.values()):
                raise ValueError("A light hangs higher than that stage height")
        except (ValueError, TypeError) as error:
            self.tell(str(error) or "Enter the sizes in metres")
            return
        old = app.stage_dims
        app.stage_dims = dims
        for photo in self.data["photos"]:                     # marks keep meaning "above that corner"
            photo["heights"] = [(uv, (dims[0] if x else 0.0, dims[1] if y else 0.0, z)) for uv, (x, y, z) in photo["heights"]]
        self.tell(f"Stage size is now {dims[0]:g} x {dims[1]:g} x {dims[2]:g} m (was {old[0]:g} x {old[1]:g} x {old[2]:g}).")
        self.select_photo(self.photo)

    def known_height(self):
        value = float(self.height.get().replace(",", "."))
        if not 0 < value <= self.app.stage_dims[2]:
            raise ValueError
        return value

    def measure(self):
        self.stage = studio_layout.measured(self.photo, self.app.stage_dims) if self.photo else None
        if self.photo:
            if len(self.photo["corners"]) < 4:
                self.mode = "corners"
            elif self.stage is None:
                self.mode = "heights"
            elif self.mode in ("corners", "heights"):
                self.mode = None
                if self.step == "Photos":
                    self.show_step("Photos")
        self.redraw()
        self.say()

    def say(self, text=None):
        if text is None:
            photo = self.photo
            if self.problem:
                text = self.problem
            elif self.mode == "corners":
                text = f"Click the {CORNERS[len(photo['corners'])]} corner of the stage floor, as the congregation sees it."
            elif self.mode == "heights":
                if len(photo["heights"]) >= 2:
                    text = "The marks do not fit one stage. Drag a mark to correct it, or check the stage size and heights."
                else:
                    text = (f"Click a point you know is {self.height.get()} m straight above the {self.above.get()} corner "
                            f"({2 - len(photo['heights'])} to go). Set the height and corner on the right first.")
            elif self.mode == "zone":
                text = f"Click the middle of the {self.zone_kind.get().lower()} on the floor."
            elif self.mode == "lights":
                text = "Click each light in the photo. Its height is the one on the right."
            elif self.mode == "pair":
                text = "Click one light here, then choose another photo and click the same light."
            elif photo is None:
                text = "3D stage. Drag to turn, scroll to zoom."
            elif self.stage is None:
                text = "This photo is not marked yet, so light cannot be drawn on it. Mark it under Photos, or choose 3D stage."
            else:
                text = f"Measured: the marks agree within {self.stage.error / max(photo['size']) * 100:.1f} % of the photo."
        self.status.configure(text=text)

    # ----- step 2: finding lights ---------------------------------------------------------------------------------------
    def panel_find(self):
        if self.photo is None:
            self.note("Choose a photo first, under Photos.")
            return
        self.heading("Look for lights in this photo")
        row = self.row()
        self.button(row, "Bright spots", self.find_spots, primary=True)
        self.note("Fixed arithmetic, not AI. Finds lamps that are on; can be fooled by windows and reflections.")
        row = self.row()
        self.button(row, "Ask Claude…", self.find_with_claude)
        self.button(row, "Claude key…", self.enter_key)
        self.note("AI model, online. Also looks for trusses, stage edges and areas. Sends this photo only after you agree.")
        row = self.row()
        self.button(row, "Find people", self.find_people)
        self.note("AI model of macOS, on this Mac. Shows who would be hidden before a photo is sent.")
        row = self.row((6, 4))
        self.button(row, "Mark lights myself" if self.mode != "lights" else "Stop marking",
                    lambda: self.set_mode(None if self.mode == "lights" else "lights"))
        self.button(row, "Same light, two photos", lambda: self.set_mode("pair"))
        row = self.row()
        ttk.Label(row, text="Height of the lights (m)", style="Muted.TLabel").pack(side="left", padx=(0, 6))
        ttk.Entry(row, textvariable=self.height, width=6).pack(side="left")
        if self.found:
            self.heading(f"Found: {len(self.found)}")
            names = self.library_names()
            for item in self.found[:14]:
                row = self.row((0, 2))
                kind = ttk.Combobox(row, values=(*LIGHT_KINDS, *AREA_KINDS, "truss or pipe", "stage edge", "speaker", "person"),
                                    state="readonly", width=12)
                kind.set(item["kind"])
                kind.pack(side="left")
                kind.bind("<<ComboboxSelected>>", lambda _e, i=item, k=kind: (i.update(kind=k.get(), checked=True), self.redraw()))
                ttk.Label(row, text="checked" if item.get("checked") else f"{item['confidence'] * 100:.0f} %",
                          style="Muted.TLabel").pack(side="left", padx=4)
                self.button(row, "✕", lambda i=item: (self.found.remove(i), self.redraw(), self.show_step("Find")), side="right")
                if item["kind"] in LIGHT_KINDS:
                    library = ttk.Combobox(row, values=names, width=4)
                    library.set(item.get("library", ""))
                    library.pack(side="left", fill="x", expand=True, padx=(0, 6))
                    library.bind("<<ComboboxSelected>>", lambda _e, i=item, b=library: i.update(library=b.get()))
            row = self.row((4, 4))
            self.button(row, "Use the lights", self.use_found, primary=True)
            self.button(row, "Use the areas", self.use_areas)
        if self.places:
            self.heading("Suggested places")
            width, depth, _h = self.app.stage_dims
            for index, place in enumerate(self.places):
                row = self.row((0, 2))
                name = ttk.Combobox(row, values=list(self.app.patch.fixtures), state="readonly", width=20)
                name.set(place.name)
                name.pack(side="left")
                name.bind("<<ComboboxSelected>>", lambda _e, i=index, b=name: self.rename_place(i, b.get()))
                ttk.Label(row, style="Muted.TLabel", text=f"{place.position[0] * width:.1f} / {place.position[1] * depth:.1f} m ± "
                          f"{place.uncertainty:.1f}" + ("" if place.inside else " outside")).pack(side="left", padx=4)
            self.note("Names are given from left to right: a guess. A photo cannot show an address. Use Identify to check each light.")
            row = self.row()
            self.button(row, "Place in the show", self.accept_places, primary=True)
            self.button(row, "Forget", self.forget_places)
        if self.placed_before:
            self.button(self.row(), "Undo placing", self.undo_places)

    def set_mode(self, mode):
        if mode in ("lights", "pair") and self.stage is None:
            self.tell("Mark the floor corners and two heights first, under Photos.")
            return
        self.mode, self.first_sight = mode, None
        self.dirty = True
        self.show_step(self.step)

    def library_names(self):
        if getattr(self, "library", None) is None:
            try:
                from profile_library import load_profiles
                self.library = load_profiles()[0]
            except (OSError, ValueError):
                self.library = []
        return sorted({f"{p.get('manufacturer', '')} {p.get('model', '')}".strip() for p in self.library})

    def find_spots(self):
        lowest = min((c[1] for c in self.photo["corners"]), default=None)

        def done(head, _body):
            if "error" in head:
                self.tell(head["error"])
                return
            self.found = [{"kind": "light", "x": s["x"], "y": s["y"], "confidence": s["confidence"], "why": s["why"]} for s in head["spots"]]
            self.tell(f"{len(self.found)} bright spots. Remove what is not a light.")
            self.show_step("Find")
            self.redraw()
        self.tell("Looking…")
        self.ask("spots", done, path=self.photo["path"], floor=lowest)

    def find_people(self):
        def done(head, _body):
            if "error" in head:
                self.tell(head["error"])
                return
            whole = [p for p in head["people"] if p["kind"] == "person"]
            self.found = [self.boxed("person", p) for p in whole]
            self.tell(f"{len(whole)} people found by Apple's Vision model.")
            self.show_step("Find")
            self.redraw()
        self.tell("Looking for people on this Mac…")
        self.ask("people", done, path=self.photo["path"])

    @staticmethod
    def boxed(kind, box, **more):
        return {"kind": kind, "x": (box["left"] + box["right"]) / 2, "y": (box["top"] + box["bottom"]) / 2,
                "box": [box[k] for k in ("left", "top", "right", "bottom")], "confidence": box["confidence"], "why": box.get("why", ""),
                **more}

    def secrets(self):
        from operator_preferences import preferences_path
        from secret_store import SecretStore
        return SecretStore(preferences_path().parent)

    def key(self):
        saved = self.secrets().load(KEY_ACCOUNT)
        return saved.decode("utf-8", "ignore") if saved else ""

    def enter_key(self):
        value = simpledialog.askstring("Claude key", "Paste the API key of your Anthropic Console account. It is kept in this "
                                       "computer's key store.\nLeave empty to remove it. Use is billed to that account.",
                                       show="•", parent=self.window)
        if value is None:
            return
        if value.strip():
            self.secrets().save(KEY_ACCOUNT, value.strip().encode("utf-8"))
            self.tell("The key is stored on this computer.")
        else:
            self.secrets().delete(KEY_ACCOUNT)
            self.tell("The key was removed.")

    def find_with_claude(self):
        import sys
        key = self.key()
        if not key:
            self.tell("Asking Claude needs an API key. Everything else works without one.")
            return
        hiding = "People in it are blurred first by a model on this Mac; check the photo yourself, because it can miss someone." \
            if sys.platform == "darwin" else "People in it CANNOT be hidden on this computer."
        if not messagebox.askyesno("Send this photo?", f"Send “{self.photo['name']}” to Anthropic over the internet?\n\n{hiding}\n\nNo "
                                   "fixture names, addresses or show data are sent. The request is billed to your account.",
                                   default="no", parent=self.window):
            return

        def done(head, _body):
            if "error" in head:
                self.tell(head["error"])
                return
            from fixture_finder import match_library
            self.library_names()
            self.found = []
            for item in head["items"]:
                match = match_library(item["model_guess"], self.library)
                self.found.append(self.boxed(item["kind"], item, library=match[0][1] if match else ""))
            hidden = "" if head["hidden"] is None else f" {head['hidden']} people and faces were blurred first."
            self.tell(f"{len(self.found)} items from {head['model']}. Percentages are the model's own estimate: check each one.{hidden}")
            self.show_step("Find")
            self.redraw()
        self.tell("Claude is looking at the photo…")
        self.ask("see", done, path=self.photo["path"], key=key, without_hiding=sys.platform != "darwin")

    def use_found(self):
        if self.stage is None:
            self.tell("Mark the floor corners and two heights first, under Photos.")
            return
        try:
            height = self.known_height()
        except ValueError:
            self.tell(f"The height must be a number up to {self.app.stage_dims[2]:g} m.")
            return
        self.sightings = [(i["x"], i["y"], height) for i in self.found if i["kind"] in LIGHT_KINDS]
        self.suggest_places()

    def use_areas(self):
        """Areas a model named become zones where they stand on the floor, for the operator to correct."""
        if self.stage is None:
            self.tell("Mark the floor corners and two heights first, under Photos.")
            return
        made = 0
        for item in self.found:
            if item["kind"] in AREA_KINDS and item.get("box"):
                left, _top, right, bottom = item["box"]
                try:
                    (x0, y), (x1, _y) = self.stage.locate(left, bottom, 0), self.stage.locate(right, bottom, 0)
                except PhotoError:
                    continue
                made += self.add_zone(AREA_KINDS[item["kind"]], (x0 + x1) / 2, y, max(.6, abs(x1 - x0)))
        self.tell(f"{made} zones made. Check their size and choose their lights under Zones.")

    def suggest_places(self):
        from photo_stage import suggest_placements
        free = [n for n in self.app.patch.fixtures if n not in self.app.positions] or list(self.app.patch.fixtures)
        try:
            self.places = suggest_placements(self.stage, self.sightings, free)
        except PhotoError as error:
            self.tell(str(error))
        self.show_step("Find")
        self.redraw()

    def rename_place(self, index, name):
        """Give this place to another fixture; the two swap when the name was in use."""
        for place in self.places:
            if place.name == name:
                place.name = self.places[index].name
        self.places[index].name = name
        self.show_step("Find")

    def forget_places(self):
        self.sightings, self.places = [], []
        self.show_step(self.step)
        self.redraw()

    def accept_places(self):
        """All or nothing: the plan is put back when one place is refused."""
        app = self.app
        if not app.command_allowed("record"):
            return
        saved = dict(app.positions), dict(app.mounts)
        try:
            for place in self.places:
                place.accept(app)
        except ProposalError as error:
            app.positions.clear(), app.positions.update(saved[0]), app.mounts.clear(), app.mounts.update(saved[1])
            self.tell(str(error))
            return
        count, self.placed_before = len(self.places), saved
        self.mode, self.found = None, []
        self.tell(f"{count} lights placed on the plan. Their addresses and aim did not change.")
        self.forget_places()

    def undo_places(self):
        try:
            require_output_off(self.app)
        except ProposalError as error:
            self.tell(str(error))
            return
        positions, mounts = self.placed_before
        self.app.positions.clear(), self.app.positions.update(positions), self.app.mounts.clear(), self.app.mounts.update(mounts)
        self.placed_before = None
        self.tell("The lights are back where they were on the plan.")
        self.forget_places()

    # ----- step 3: zones ------------------------------------------------------------------------------------------------
    def panel_zones(self):
        row = self.row()
        ttk.Combobox(row, textvariable=self.zone_kind, values=studio_layout.KINDS, state="readonly", width=14).pack(side="left", padx=(0, 6))
        self.button(row, "Draw zone", lambda: self.set_mode("zone"), primary=True)
        self.note("A zone tells suggestions where people are and which lights reach them. Only you know which lights do.")
        for zone in self.data["zones"]:
            card = ttk.Frame(self.panel, style="Card.TFrame", padding=8)
            card.pack(fill="x", pady=(0, 6))
            row = ttk.Frame(card)
            row.pack(fill="x")
            ttk.Label(row, text=zone["name"]).pack(side="left")
            self.button(row, "✕", lambda z=zone: (self.data["zones"].remove(z), self.redraw(), self.show_step("Zones")), side="right")
            row = ttk.Frame(card)
            row.pack(fill="x", pady=2)
            for label, key in (("Wide", "width"), ("Deep", "depth"), ("Face height", "height")):
                ttk.Label(row, text=label, style="Muted.TLabel").pack(side="left")
                entry = ttk.Entry(row, width=5)
                entry.insert(0, f"{zone[key]:g}")
                entry.pack(side="left", padx=(2, 6))
                for event in ("<Return>", "<FocusOut>"):
                    entry.bind(event, lambda _e, z=zone, k=key, w=entry: self.change_zone(z, k, w))
            row = ttk.Frame(card)
            row.pack(fill="x")
            chooser = ttk.Menubutton(row, text=f"Lights: {len(zone['fixtures'])}")
            menu = tk.Menu(chooser, tearoff=False)
            for name in self.app.patch.fixtures:
                on = tk.BooleanVar(self.window, value=name in zone["fixtures"])
                menu.add_checkbutton(label=name, variable=on, command=lambda z=zone, n=name, v=on, b=chooser: self.zone_light(z, n, v, b))
                menu.keep = [*getattr(menu, "keep", []), on]
            chooser.configure(menu=menu)
            chooser.pack(side="left", padx=(0, 6))
            self.button(row, "Nearest two", lambda z=zone: self.nearest(z))

    def add_zone(self, kind, x, y, width=2.0):
        W, D, H = self.app.stage_dims
        if len(self.data["zones"]) >= studio_layout.MOST["zones"]:
            self.tell("This show has as many zones as it can hold.")
            return False
        used = {z["name"].casefold() for z in self.data["zones"]}
        name = next(n for n in (kind, *(f"{kind} {i}" for i in range(2, 99))) if n.casefold() not in used)
        self.data["zones"].append({"name": name, "kind": kind, "x": max(0.0, min(W, x)), "y": max(-20.0, min(D, y)),
                                   "width": round(float(min(60, width)), 2), "depth": 1.5,
                                   "height": min(H, studio_layout.FACE_HEIGHT[kind]), "fixtures": []})
        return True

    def change_zone(self, zone, key, entry):
        try:
            changed = studio_layout.check_zone({**zone, key: float(entry.get().replace(",", "."))}, self.app.stage_dims)
        except ValueError as error:
            self.tell(str(error))
            entry.delete(0, "end")
            entry.insert(0, f"{zone[key]:g}")
            return
        zone.update(changed)
        self.redraw()

    def zone_light(self, zone, name, on, button):
        zone["fixtures"] = [n for n in self.app.patch.fixtures if (n in zone["fixtures"] and n != name) or (n == name and on.get())]
        button.configure(text=f"Lights: {len(zone['fixtures'])}")
        self.redraw()

    def nearest(self, zone):
        names = studio_layout.nearest_lights(zone, {n: p for n, p in self.app.positions.items() if n in self.app.patch.fixtures},
                                             self.app.stage_dims)
        if not names:
            self.tell("No lights are placed on the plan yet. Place them under Find, or tick the lights yourself.")
            return
        zone["fixtures"] = names
        self.tell(f"The two lights that hang closest to {zone['name']} are ticked. Closest does not mean aimed there: check.")
        self.show_step("Zones")
        self.redraw()

    # ----- step 4: scenes -----------------------------------------------------------------------------------------------
    def panel_scenes(self):
        row = self.row()
        ttk.Combobox(row, textvariable=self.part, values=tuple(scene_suggest.PARTS), state="readonly", width=17).pack(side="left", padx=(0, 6))
        self.button(row, "Three scenes", self.generate)
        entry = ttk.Entry(self.panel, textvariable=self.brief)
        entry.pack(fill="x", pady=(6, 4))
        entry.bind("<Return>", lambda _e: self.suggest())
        row = self.row()
        self.button(row, "Suggest", self.suggest, primary=True)
        self.button(row, "Ask Claude", self.suggest_with_claude)
        self.button(row, "Stop comparing" if self.compare else "Compare two", self.toggle_compare)
        self.note("Suggest uses word rules, not AI. Ask Claude uses an online AI model and needs a key. Neither changes the running show.")
        for scene in self.scenes:
            look = scene.look
            card = ttk.Frame(self.panel, style="Card.TFrame", padding=8)
            card.pack(fill="x", pady=(0, 6))
            head = ttk.Frame(card)
            head.pack(fill="x")
            swatch = tk.Canvas(head, width=44, height=22, highlightthickness=0, background=self.colour("panel"))
            for i, colour in enumerate(scene.recipe["colours"] or []):
                swatch.create_oval(2 + 20 * i, 2, 20 + 20 * i, 20, fill=LightColour(colour), outline="")
            swatch.pack(side="left", padx=(0, 6))
            ttk.Label(head, text=look["name"]).pack(side="left")
            level = "brightness kept" if look["intensity"] is None else f"{look['intensity']:g} %"
            effects = scene_suggest.MOVEMENT_WORDS[scene.recipe["movement"]].lower()
            by = "word rules" if scene.source == "rules" else f"AI: {scene.source}"
            ttk.Label(card, style="Muted.TLabel", text=f"{level} · fade {look['fade']:g} s · {effects} · {by}").pack(anchor="w")
            ttk.Label(card, style="Muted.TLabel", text=". ".join(scene.reasons), wraplength=self.wrap - 22, justify="left").pack(anchor="w")
            row = ttk.Frame(card)
            row.pack(anchor="w", pady=(4, 0))
            if self.compare:
                for side, pane in zip(("Left", "Right"), self.panes):
                    self.button(row, ("▸ " if pane.scene is scene else "") + side, lambda s=scene, p=pane: self.play(s, p))
            else:
                self.button(row, "Playing" if self.panes[0].scene is scene else "Play here", lambda s=scene: self.play(s))
            self.button(row, "Close" if self.chosen is scene else "Edit", lambda s=scene: self.choose_scene(s))
            if not self.compare:
                self.button(row, "Add as cue", lambda s=scene: self.add(s))
            if self.chosen is scene:
                self.editor(card, scene)

    def editor(self, card, scene):
        recipe = scene.recipe
        grid = ttk.Frame(card)
        grid.pack(fill="x", pady=(6, 0))

        def line(index, label):
            ttk.Label(grid, text=label, style="Muted.TLabel").grid(row=index, column=0, sticky="w", padx=(0, 8), pady=1)

        def number(index, label, key, low, high):
            line(index, label)
            box = ttk.Spinbox(grid, from_=low, to=high, increment=1 if key == "fade" else 5, width=7)
            box.set("" if recipe[key] is None else f"{recipe[key]:g}")
            box.grid(row=index, column=1, sticky="w")

            def store(_event=None):
                try:
                    self.change(scene, **{key: float(box.get().replace(",", "."))})
                except ValueError:
                    self.tell(f"{label} must be a number")
            box.configure(command=store)
            box.bind("<Return>", store)

        def choice(index, label, key, words):
            line(index, label)
            box = ttk.Combobox(grid, values=words, state="readonly", width=16)
            box.set(words[recipe[key]] if type(recipe[key]) is int else recipe[key])
            box.grid(row=index, column=1, sticky="w")
            box.bind("<<ComboboxSelected>>", lambda _e: self.change(scene, **{key: words.index(box.get()) if type(recipe[key]) is int else box.get()}))

        number(0, "Brightness %", "intensity", 0, 100)
        number(1, "Fade, seconds", "fade", 0, 60)
        choice(2, "Movement", "movement", scene_suggest.MOVEMENT_WORDS)
        choice(3, "Colour change", "colour_motion", ("None", "Slow", "Lively"))
        choice(4, "Grouping", "grouping", scene_suggest.GROUPINGS)
        for index, (label, key) in enumerate((("Symmetrical", "symmetry"), ("Breathing", "breathing")), 5):
            on = tk.BooleanVar(self.window, value=recipe[key])
            box = ttk.Checkbutton(grid, text=label, variable=on, command=lambda k=key, v=on: self.change(scene, **{k: v.get()}))
            box.keep = on
            box.grid(row=index, column=0, columnspan=2, sticky="w")
        row = ttk.Frame(card)
        row.pack(anchor="w")
        for index in range(2):
            self.button(row, f"Colour {index + 1}…", lambda i=index: self.pick_colour(scene, i))

    def show_suggestions(self, scenes):
        self.scenes, self.chosen = scenes, None
        self.panes[0].play(self.app.patch, scenes[0])
        self.panes[1].play(self.app.patch, scenes[min(1, len(scenes) - 1)])
        self.show_step("Scenes")

    def suggest(self):
        try:
            scenes = scene_assistant.by_rules(self.brief.get(), scene_suggest.rig_of(self.app))
        except ValueError as error:
            self.tell(str(error))
            return
        self.tell("")
        self.show_suggestions(scenes)

    def generate(self):
        self.tell("")
        self.show_suggestions(scene_suggest.generate(self.part.get(), scene_suggest.rig_of(self.app)))

    def suggest_with_claude(self):
        key = self.key()
        if not key:
            self.tell("Asking Claude needs an API key (Find, Claude key). Suggest works without one.")
            return
        rig = scene_suggest.rig_of(self.app)

        def done(head, _body):
            if "error" in head:
                self.tell(head["error"])
                return
            scenes, refused = [], 0
            for recipe, why in head["recipes"]:
                try:
                    scenes.append(scene_suggest.cook(recipe, rig, [why], head["model"]))
                except ProposalError:
                    refused += 1
            if not scenes:
                self.tell("None of the AI model's answers passed the safety checks. Try other words, or use Suggest.")
                return
            self.tell(f"{refused} suggestions did not pass the safety checks and were left out." if refused else "")
            self.show_suggestions(scenes)
        self.tell("Claude is thinking…")
        self.ask("scenes", done, request=self.brief.get(), zones=[z for z, lights in rig["zones"].items() if lights],
                 groups=[len(g) for g in rig["groups"].values()], key=key)

    def toggle_compare(self):
        self.compare = not self.compare
        self.redraw()
        self.show_step("Scenes")

    def play(self, scene, pane=None):
        (pane or self.panes[0]).play(self.app.patch, scene)
        self.show_step("Scenes")

    def choose_scene(self, scene):
        self.chosen = None if self.chosen is scene else scene
        self.show_step("Scenes")

    def pick_colour(self, scene, index):
        colours = list(scene.recipe["colours"] or ["#fff2e0"])
        colours = [colours[0], colours[-1]]
        picked = colorchooser.askcolor(colours[index], parent=self.window)[1]
        if picked:
            colours[index] = picked
            self.change(scene, colours=colours)

    def change(self, scene, **changes):
        try:
            new = scene_suggest.edit(scene, scene_suggest.rig_of(self.app), **changes)
        except ProposalError as error:
            self.tell(str(error))
            return scene
        self.scenes[self.scenes.index(scene)] = new
        for pane in self.panes:
            if pane.scene is scene:
                pane.play(self.app.patch, new)
        if self.chosen is scene:
            self.chosen = new
        self.show_step("Scenes")
        return new

    def free_slot(self):
        return next((bank, slot) for bank in range(1, 10000) for slot in range(10) if (bank, slot) not in self.app.cues)

    def add(self, scene):
        try:
            if not self.app.command_allowed("record"):
                return
            key = accept(self.app, scene, self.free_slot())
        except ProposalError as error:
            self.tell(str(error))
            return
        self.tell(f"{scene.look['name']} is now cue {key[0]}.{key[1] + 1}. Look at it on the stage before a service. Edit it like "
                  "any other cue; Undo takes it away.")

    # ----- step 5: view -------------------------------------------------------------------------------------------------
    def panel_view(self):
        self.heading("Look from")
        for start in (0, 3):
            row = self.row()
            for name, orbit, zoom in VIEWPOINTS[start:start + 3]:
                self.button(row, name, lambda o=orbit, z=zoom: self.look_from(o, z))
        self.heading("Quality")
        row = self.row()
        for name in studio_layout.QUALITIES:
            self.button(row, ("▸ " if self.data["render"]["quality"] == name else "") + name, lambda n=name: self.set_quality(n))
        for label, key in (("Haze in the air", "haze"), ("Light in the room", "room")):
            self.heading(label)
            scale = ttk.Scale(self.panel, from_=0, to=1, value=self.data["render"][key],
                              command=lambda v, k=key: (self.data["render"].update({k: round(float(v), 3)}), self.redraw()))
            scale.pack(fill="x")
        self.heading("Beam angle (from the manual)")
        row = self.row()
        name = ttk.Combobox(row, values=("All lights", *self.app.patch.fixtures), state="readonly", width=16)
        name.set("All lights")
        name.pack(side="left")
        row = self.row()
        boxes = []
        for label in ("narrow", "wide"):
            box = ttk.Entry(row, width=4)
            box.pack(side="left", padx=(6, 2))
            ttk.Label(row, text="° " + label, style="Muted.TLabel").pack(side="left")
            boxes.append(box)
        self.button(row, "Set angle", lambda: self.set_angle(name.get(), [b.get() for b in boxes]))
        known = sum(n in self.data["angles"] for n in self.app.patch.fixtures)
        self.note(f"Known for {known} of {len(self.app.patch.fixtures)} lights; the others are drawn at {stage_render.NOMINAL:g}°. Lights "
                  "with a Zoom channel move between the two.")
        self.rate_label = ttk.Label(self.panel, style="Muted.TLabel")
        self.rate_label.pack(anchor="w")

    def look_from(self, orbit, zoom):
        self.orbit, self.zoom = orbit, zoom
        self.select_photo(None)

    def set_quality(self, name):
        self.data["render"]["quality"] = name
        self.redraw()
        self.show_step("View")

    def set_angle(self, name, values):
        try:
            narrow = float(values[0].replace(",", "."))
            wide = float(values[1].replace(",", ".")) if values[1].strip() else narrow
            if not (1 <= narrow <= 90 and 1 <= wide <= 90):
                raise ValueError
        except ValueError:
            self.tell("Type a beam angle between 1 and 90 degrees.")
            return
        for fixture in (self.app.patch.fixtures if name == "All lights" else [name]):
            self.data["angles"][fixture] = [narrow, wide]
        self.redraw()
        self.show_step("View")

    # ----- the mouse ----------------------------------------------------------------------------------------------------
    def to_photo(self, x, y):
        pane = self.panes[0]
        scale = self.photo["size"][0] / pane.w
        return (x - pane.x) * scale, (y - pane.y) * scale

    def marks(self):
        if self.photo is None:
            return []
        return [("corners", i, p) for i, p in enumerate(self.photo["corners"])] + \
            [("heights", i, h[0]) for i, h in enumerate(self.photo["heights"])] + \
            [("found", i, (f["x"], f["y"])) for i, f in enumerate(self.found)]

    def press(self, event):
        self.dragging = None
        if self.photo is None:
            if self.mode == "zone":
                point = self.floor_at(event.x, event.y)
                if point:
                    self.finish_zone(*point)
                return
            self.dragging = ("orbit", (event.x, event.y), self.orbit)
            return
        if self.compare:
            return
        u, v = self.to_photo(event.x, event.y)
        reach = 14 * self.photo["size"][0] / self.panes[0].w
        near = min(self.marks(), key=lambda m: math.dist(m[2], (u, v)), default=None)
        if near and math.dist(near[2], (u, v)) < reach:
            self.dragging = near[:2]
            return
        if self.mode == "corners":
            self.photo["corners"].append((u, v))
            self.measure()
        elif self.mode in ("heights", "lights"):
            try:
                height = self.known_height()
            except ValueError:
                self.say(f"Height must be a number up to {self.app.stage_dims[2]:g} metres, the stage height of this show.")
                return
            if self.mode == "lights":
                self.found.append({"kind": "light", "x": u, "y": v, "confidence": 1.0, "why": "marked by you", "checked": True})
                self.show_step("Find")
                self.redraw()
            elif len(self.photo["heights"]) < 2:
                width, depth, _height = self.app.stage_dims
                corner = self.above.get()
                self.photo["heights"].append(((u, v), (width if "right" in corner else 0.0, depth if "back" in corner else 0.0, height)))
                self.above.set(corner.replace("left", "right") if "left" in corner else corner.replace("right", "left"))
                self.measure()
        elif self.mode == "zone":
            try:
                self.finish_zone(*self.stage.locate(u, v, 0))
            except PhotoError as error:
                self.tell(str(error))
        elif self.mode == "pair":
            self.pair(u, v)

    def pair(self, u, v):
        if self.first_sight is None:
            self.first_sight = (self.stage, u, v, self.photo)
            self.tell(f"Marked in {self.photo['name']}. Now choose another photo under Photos and click the same light.")
            return
        stage, u0, v0, photo = self.first_sight
        if photo is self.photo:
            self.first_sight = (self.stage, u, v, self.photo)
            return
        try:
            (x, y, z), error = triangulate([(stage, u0, v0), (self.stage, u, v)])
            width, depth, height = self.app.stage_dims
            name = next((n for n in self.app.patch.fixtures if n not in self.app.positions), next(iter(self.app.patch.fixtures), None))
            if name is None:
                raise PhotoError("Patch a fixture first.")
            inside = 0 <= x <= width and 0 <= y <= depth and 0 < z <= height
            self.places.append(Placement(name, (min(1, max(0, x / width)), min(1, max(0, y / depth))), min(height, max(.1, z)), error,
                                         inside, "Measured from two photos"))
            self.tell(f"That light hangs {z:.2f} m up; the photos agree within {error:.2f} m. Choose which light it is.")
        except PhotoError as problem:
            self.tell(str(problem))
        self.first_sight, self.mode = None, None
        self.show_step("Find")

    def finish_zone(self, x, y):
        self.mode = None
        if self.add_zone(self.zone_kind.get(), x, y):
            self.show_step("Zones")
            self.redraw()

    def drag(self, event):
        if not self.dragging:
            return
        if self.dragging[0] == "orbit":
            _kind, (x, y), (yaw, pitch) = self.dragging
            self.orbit = clamp_orbit(yaw - (event.x - x) * .4, pitch + (event.y - y) * .3)
        else:
            kind, index = self.dragging
            spot = self.to_photo(event.x, event.y)
            if kind == "corners":
                self.photo["corners"][index] = spot
            elif kind == "heights":
                self.photo["heights"][index] = (spot, self.photo["heights"][index][1])
            else:
                item = self.found[index]
                item.update(x=spot[0], y=spot[1], checked=True)
                item.pop("box", None)
        self.redraw()

    def release(self):
        if self.dragging and self.dragging[0] in ("corners", "heights"):
            self.measure()
        self.dragging = None

    def wheel(self, event):
        if self.photo is None:
            self.zoom = max(.4, min(4, self.zoom * (1.08 if event.delta > 0 else .93)))
            self.redraw()

    # ----- drawing ------------------------------------------------------------------------------------------------------
    def redraw(self):
        self.dirty = True
        for pane in self.panes:
            pane.asked = None

    def arrange(self):
        """Where the picture or pictures lie on the canvas now."""
        width, height = max(80, self.canvas.winfo_width()), max(80, self.canvas.winfo_height())
        shown = self.panes if self.compare else self.panes[:1]
        room = width // len(shown) - (4 if self.compare else 0)
        for index, pane in enumerate(shown):
            w, h = room, height
            if self.photo:
                share = min(room / self.photo["size"][0], height / self.photo["size"][1])
                w, h = max(16, round(self.photo["size"][0] * share)), max(16, round(self.photo["size"][1] * share))
            pane.w, pane.h = w, h
            pane.x, pane.y = index * (room + 8) + (room - w) // 2, (height - h) // 2
        return shown

    def projection(self, pane):
        """project(x, y, z) -> pixels in the pane's picture, or None while the photo is not measured."""
        if self.photo:
            if self.stage is None:
                return None
            k = pane.w / self.photo["size"][0]

            def seen(x, y, z):
                try:
                    u, v = self.stage.project(x, y, z)
                except PhotoError:
                    return None
                return u * k, v * k
            return seen
        camera = Camera(tuple(self.app.stage_dims), pane.w, pane.h, self.orbit, self.zoom)
        return lambda x, y, z: (camera.project((x, y, z)) or (None, None, None))[:2]

    def floor_at(self, x, y):
        """Metres on the floor under a point of the 3D stage."""
        pane = self.panes[0]
        project = self.projection(pane)
        from photo_stage import PhotoStage
        W, D, H = self.app.stage_dims
        try:
            flat = PhotoStage((pane.w, pane.h), [project(*p) for p in ((0, 0, 0), (W, 0, 0), (W, D, 0), (0, D, 0))], self.app.stage_dims,
                              [(project(0, D, H), (0, D, H)), (project(W, D, H), (W, D, H))])
            return flat.locate(x - pane.x, y - pane.y, 0)
        except (PhotoError, TypeError):
            return None

    def rig(self):
        """{name: ((x, y, z), placed)}. Lights without a place get a row for looking only, and the picture says so."""
        W, D, H = self.app.stage_dims
        result, loose = {}, [n for n in self.app.patch.fixtures if n not in self.app.positions]
        for name in self.app.patch.fixtures:
            if name in self.app.positions:
                fx, fy = self.app.positions[name]
                result[name] = ((fx * W, fy * D, self.app.mounts.get(name, (H * .8, 0, "Truss"))[0]), True)
        for index, name in enumerate(loose):
            result[name] = ((W * (index + .5) / len(loose), D * .8, H * .85), False)
        return result

    def target(self, name, origin, sway):
        """((x, y, z), known). Known only for a calibrated head, or a light the operator gave to a zone."""
        W, D, H = self.app.stage_dims
        zone = next((z for z in self.data["zones"] if name in z["fixtures"]), None)
        if zone:
            lights = zone["fixtures"]
            spread = (lights.index(name) + .5) / len(lights) - .5
            return (zone["x"] + spread * zone["width"] * .7 + sway[0], zone["y"] + sway[1], zone["height"]), True
        levels, limits = self.app.patch.levels.get(name, {}), self.app.stage_calibrations.get(name)
        if limits and {"Pan", "Tilt"} <= set(levels) and name in self.app.mounts:
            from virtual_beams import aim_angles
            heading, pitch = aim_angles(levels, None, self.app.mounts[name][1], limits)
            reach = 6.0
            return (origin[0] + math.sin(heading) * math.cos(pitch) * reach + sway[0],
                    origin[1] + math.cos(heading) * math.cos(pitch) * reach + sway[1], origin[2] + math.sin(pitch) * reach), True
        return (origin[0] + sway[0], max(.3, origin[1] - D * .45) + sway[1], 0.0), False

    def beam_angle(self, name):
        pair = self.data["angles"].get(name)
        if not pair:
            return stage_render.NOMINAL
        zoom = self.app.patch.levels.get(name, {}).get("Zoom", 0) / 255
        return pair[0] + (pair[1] - pair[0]) * zoom

    def beams(self, pane, now):
        looks = pane.player.frame(now) if pane.player else {}
        result = []
        for name, (origin, _placed) in self.rig().items():
            colour, level, sway_x, sway_y = looks.get(name, ((0, 0, 0), 0, 0, 0))
            if level > .005:
                target, _known = self.target(name, origin, (2.5 * sway_x, 2.5 * sway_y))
                result.append({"from": [round(v, 3) for v in origin], "to": [round(v, 3) for v in target], "colour": colour,
                               "level": round(level, 3), "angle": round(self.beam_angle(name), 2)})
        return result

    def request(self, pane):
        if pane.waiting or self.worker is None or pane.w < 32 or pane.h < 32:
            return
        project = self.projection(pane)
        size = {"width": pane.w, "height": pane.h}
        if project is None or (self.photo and pane.player is None):
            order = ("show", {"path": self.photo["path"], **size})
        else:
            matrix = stage_render.camera_matrix(project)
            if matrix is None:
                return
            render = self.data["render"]
            order = ("frame", {"matrix": [[round(v, 6) for v in row] for row in matrix.tolist()], "dims": list(self.app.stage_dims),
                               "path": self.photo["path"] if self.photo else None, "quality": render["quality"], "haze": render["haze"],
                               "room": render["room"], "beams": self.beams(pane, time.monotonic() - pane.started), **size})
        if order == pane.asked:
            return                                          # nothing moved: no work at all
        pane.asked, pane.waiting, sent = order, True, time.monotonic()

        def done(head, body):
            pane.waiting = False
            if "error" in head:
                self.say(head["error"])
                return
            self.rate = [*self.rate[-29:], time.monotonic() - sent]
            header = b"P6 %d %d 255\n" % (head["width"], head["height"])
            pane.image = tk.PhotoImage(master=self.window, data=header + body, format="ppm")
            self.dirty = True
        self.ask(order[0], done, **order[1])

    def draw(self):
        c = self.canvas
        shown = self.arrange()
        for pane in shown:
            self.request(pane)
        state = (c.winfo_width(), c.winfo_height(), self.step, self.mode, self.compare, len(self.app.patch.fixtures),
                 [pane.scene for pane in shown], tuple(self.app.stage_dims), dict(self.app.positions))
        if not self.dirty and state == self.drawn:
            return                                          # the canvas already shows this
        self.dirty, self.drawn = False, state
        c.delete("all")
        for pane in shown:
            if pane.image is not None:
                c.create_image(pane.x, pane.y, image=pane.image, anchor="nw")
            self.overlay(pane)
            if self.compare and pane.scene:
                c.create_text(pane.x + 10, pane.y + pane.h - 10, anchor="sw", fill="#e8f0f6", text=pane.scene.look["name"])

    def overlay(self, pane):
        c, project = self.canvas, self.projection(pane)
        at = lambda *p: (lambda s: s and s[0] is not None and (s[0] + pane.x, s[1] + pane.y))(project(*p))
        if project:
            W, D, _H = self.app.stage_dims
            floor = [at(*p) for p in ((0, 0, 0), (W, 0, 0), (W, D, 0), (0, D, 0))]
            if all(floor):
                c.create_polygon(*[v for p in floor for v in p], fill="", outline="#49e2ef", dash=(4, 3))
            for zone in self.data["zones"]:
                ring = [at(zone["x"] + zone["width"] / 2 * math.cos(a / 8 * math.pi), zone["y"] + zone["depth"] / 2 * math.sin(a / 8 * math.pi), 0)
                        for a in range(16)]
                if all(ring):
                    c.create_polygon(*[v for p in ring for v in p], fill="", outline="#f0b86e", width=2)
                    top = min(ring, key=lambda p: p[1])
                    c.create_text(top[0], top[1] - 9, text=zone["name"], fill="#f0b86e")
            sketch = aim_unknown = 0
            crowded = self.photo is not None and self.step in ("Photos", "Find")          # the marks matter now, not the rig
            for index, (name, (origin, placed)) in enumerate(self.rig().items(), 1):
                if crowded and not placed:
                    continue
                lamp = at(*origin)
                sketch += not placed
                aim_unknown += not self.target(name, origin, (0, 0))[1]
                if lamp:
                    c.create_oval(lamp[0] - 5, lamp[1] - 5, lamp[0] + 5, lamp[1] + 5, outline="#e8f0f6", fill="#101820",
                                  dash=() if placed else (2, 2))
                    c.create_text(lamp[0], lamp[1] - 12, text=str(index), fill="#a9bed5")
            notes = []
            if sketch:
                notes.append(f"{sketch} lights have no place in this show yet: drawn in a row to look at only")
            if aim_unknown and pane.player:
                notes.append(f"where {aim_unknown} heads point is not known: drawn straight ahead")
            if notes and pane is self.panes[0]:
                text = ". ".join(n[0].upper() + n[1:] for n in notes) + "."
                c.create_text(pane.x + 11, pane.y + 11, anchor="nw", fill="#000000", text=text, width=max(120, pane.w - 24))
                c.create_text(pane.x + 10, pane.y + 10, anchor="nw", fill="#d5e0ec", text=text, width=max(120, pane.w - 24))
        if self.photo is None or self.compare:
            return
        k = pane.w / self.photo["size"][0]
        spot = lambda u, v: (pane.x + u * k, pane.y + v * k)
        if self.step in ("Photos",) or self.mode in ("corners", "heights"):
            for index, p in enumerate(self.photo["corners"]):
                self.mark(*spot(*p), str(index + 1), "#49e2ef")
            for p, point in self.photo["heights"]:
                self.mark(*spot(*p), f"{point[2]:g} m", "#f0b86e")
        for item in self.found if self.step == "Find" else ():
            shade = "#49e2ef" if item.get("checked") else "#a58bff" if item["kind"] in LIGHT_KINDS else "#f0b86e"
            x, y = spot(item["x"], item["y"])
            box = (*spot(*item["box"][:2]), *spot(*item["box"][2:])) if item.get("box") else (x - 8, y - 8, x + 8, y + 8)
            c.create_rectangle(*box, outline=shade, width=2)
            c.create_text(box[2] + 4, box[1], anchor="w", fill=shade,
                          text="" if item["kind"] == "light" else item["kind"])

    def mark(self, x, y, text, colour):
        self.canvas.create_line(x - 9, y, x + 9, y, fill=colour, width=2)
        self.canvas.create_line(x, y - 9, x, y + 9, fill=colour, width=2)
        self.canvas.create_text(x + 11, y - 11, text=text, fill=colour, anchor="w")

    def tick(self):
        try:
            if not self.window.winfo_exists():
                return
            if self.worker is not None:
                self.worker.poll()
            if self.window.winfo_viewable():                # hidden or closed: no drawing at all
                self.draw()
            if self.step == "View" and self.rate and self.rate_label.winfo_exists():
                mean = sum(self.rate) / len(self.rate)
                self.rate_label.configure(text=f"One picture takes {mean * 1000:.0f} ms, in a separate process.")
            self.timer = self.window.after(40, self.tick)
        except tk.TclError:
            pass

    def close(self):
        self.app.stage_studio = None
        if self.timer:
            self.window.after_cancel(self.timer)
        if self.worker is not None:
            self.worker.close()
        self.window.destroy()


def open_studio(app):
    studio = getattr(app, "stage_studio", None)
    if studio is not None:
        studio.window.lift()
        return studio
    app.stage_studio = StageStudio(app)
    return app.stage_studio
