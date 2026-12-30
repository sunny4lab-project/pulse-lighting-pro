"""Pulse AI Stage Studio (Phase 6, experimental): the window. Nothing here is ever sent to the lights.

Left, the stage: a photo with the show's light calculated onto it, or a 3D stage seen from any side. Right, six steps:
Photos (marks and sizes), Find (what is in the photo), Zones (pulpit, choir, stage parts), Scenes (suggestions,
sequences and a whole show, studio_show_steps.py), Check (what a scene means for this rig), View (viewpoints, haze, quality). The steps are in studio_photo_steps.py
and studio_scene_steps.py; this file holds the window, the mouse, undo and the drawing.

Scenes play on COPIES of the show: never the programmer, the cues or the output, so looking is safe whatever the console does.
Light is drawn, and photos are read, in another process (studio_worker.py), away from the DMX thread. Only "Place in the show",
"Add as cue(s)" and "To Programmer" change what the lights may do later; all of them refuse while output is on.
What uses an AI model says so where it is used: scenes by "word rules" and things found by arithmetic are fixed rules.
"""
import copy
import math
import time
import tkinter as tk
from tkinter import messagebox, ttk  # noqa: F401  (messagebox: patched by the tests)

import stage_render
import studio_layout
import studio_structures
from photo_stage import PhotoError
from stage3d import Camera, clamp_orbit
from stage_proposals import ProposalError, require_output_off
from studio_photo_steps import ABOVE, CORNERS, LIGHT_KINDS, PhotoSteps, short
from studio_claude import MODE_WORDS, MODES, ClaudeHelp
from studio_players import ScenePlayer
from studio_scene_steps import NOW, SUGGESTIONS, VIEWPOINTS, SceneSteps  # noqa: F401
from studio_show_steps import ShowSteps

STEPS = ("Photos", "Find", "Zones", "Scenes", "Check", "View")
TITLES = {"Photos": "Photos and sizes", "Find": "Find in the photo", "Zones": "Zones and stage parts", "Scenes": "Scenes and sequences",
          "Check": "Check", "View": "View"}
UNDO_STEPS, RESTARTS = 40, 3
LIVE_PAUSE = .08          # seconds between pictures of one pane while output is on: showing a picture costs the console time


class Pane:
    """One picture on the canvas (two when scenes are compared), with the frame it is waiting for."""

    def __init__(self):
        self.player, self.scene, self.started = None, None, time.monotonic()
        self.image, self.asked, self.waiting, self.last = None, None, False, 0.0
        self.x, self.y, self.w, self.h = 0, 0, 2, 2             # where the picture lies on the canvas

    def play(self, patch, scene):
        self.show(ScenePlayer(patch, scene), scene)

    def show(self, player, scene=None):
        self.player, self.scene, self.started, self.asked = player, scene, time.monotonic(), None


def bar_beams(segments, count):
    """[(share of the length from the middle, colour, brightness)]: neighbours share a beam when a bar has more segments than are drawn."""
    result = []
    for beam in range(count):
        part = segments[beam * len(segments) // count:(beam + 1) * len(segments) // count]
        light = [sum(c[i] * level for c, level in part) / len(part) for i in range(3)]
        top = max(light)
        result.append(((beam + .5) / count - .5, tuple(round(v * 255 / top) for v in light) if top else (0, 0, 0), top / 255))
    return result


class StageStudio(ClaudeHelp, PhotoSteps, SceneSteps, ShowSteps):
    def __init__(self, app):
        self.app = app
        if not getattr(app, "studio_layout", None):
            app.studio_layout = studio_layout.empty()
        self.photo, self.stage = None, None                    # the photo shown (None: 3D stage) and its measured camera
        self.mode, self.dragging, self.orbit, self.zoom = None, None, (0.0, 12.0), 1.0
        self.flat, self.plane, self.wear, self.cover = None, None, False, False       # how the stage is shown
        self.places, self.first_sight, self.selected, self.edge = [], None, None, []
        self.steps, self.running, self.follow, self.on_timeline = [], None, True, False      # a lighting sequence
        self.source, self.added, self.turns, self.service = SUGGESTIONS, False, {}, {}
        self.undone, self.done_before, self.restarts, self.engine, self.keyed, self.last_photo = [], [], 0, "", None, None
        self.scenes, self.chosen, self.compare = [], None, False
        self.begin_show()
        self.panes, self.rate, self.busy, self.problem = [Pane(), Pane()], [], None, None
        self.worker, self.dirty, self.drawn = None, True, None
        import ai_answers
        import ai_costs
        import studio_key
        from operator_preferences import preferences_path
        folder = preferences_path().parent                      # this computer's settings, never the show
        self.keys, self.account, self.answers = studio_key.KeyStore(), ai_costs.Account(folder), ai_answers.Answers(folder)
        self.asking, self.connection, self.last_paid, self.scene_mark, self.asked_again = None, None, "", None, None
        window = self.window = tk.Toplevel(app.r)
        window.title("Stage Studio (experimental)")
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.minsize(900, 560)
        window.geometry(f"{min(1340, window.winfo_screenwidth() - 40)}x{min(800, window.winfo_screenheight() - 90)}")
        outer = ttk.Frame(window, padding=12)
        outer.pack(fill="both", expand=True)
        # Laid out as the approved Visualizer frame (Figma 86:2084): title and subtitle, the stage in a card with its keys,
        # a titled card beside it. There is no Figma frame of the studio itself.
        head = ttk.Frame(outer)
        head.pack(fill="x", pady=(0, 10))
        words = ttk.Frame(head)
        words.pack(side="left")
        ttk.Label(words, text="Stage Studio", style="PageTitle.TLabel").pack(anchor="w")
        ttk.Label(words, style="Muted.TLabel", text="Experimental. Nothing here is sent to the lights.").pack(anchor="w")
        self.redo_button = ttk.Button(head, text="Redo", style="Compact.TButton", command=self.redo)
        self.redo_button.pack(side="right", padx=(6, 0))
        self.undo_button = ttk.Button(head, text="Undo", style="Compact.TButton", command=self.undo)
        self.undo_button.pack(side="right")
        import design_system
        wide = min(round(400 * design_system.SYSTEM.scale), round(.48 * min(1340, window.winfo_screenwidth() - 40)))
        right = ttk.Frame(outer, width=wide)
        right.pack(side="right", fill="y", padx=(12, 0))
        right.pack_propagate(False)
        import fluid_text
        import ui_kit
        modes = ttk.Frame(right)
        modes.pack(fill="x")
        ttk.Label(modes, text="How do you want to work?", style="Muted.TLabel").pack(anchor="w")
        row = fluid_text.flow(ttk.Frame(modes))
        row.pack(fill="x", pady=(4, 0))
        self.mode_buttons = {name: self.button(row, name, lambda n=name: self.set_design(n)) for name in MODES}
        self.mode_words = ttk.Label(modes, style="Muted.TLabel", justify="left", wraplength=wide - 10, text=MODE_WORDS[self.design])
        self.mode_words.pack(anchor="w", pady=(2, 8))
        self.mode_buttons[self.design].configure(style="Active.Compact.TButton")
        steps = ttk.Frame(right)
        steps.pack(fill="x", pady=(0, 8))
        self.step_buttons = {}
        for step in STEPS:
            self.step_buttons[step] = ttk.Button(steps, text=step, style="Compact.TButton", width=1, command=lambda s=step: self.show_step(s))
        columns = 3                                                        # two rows, so that no word is cut at any text size
        for index, button in enumerate(self.step_buttons.values()):
            button.grid(row=index // columns, column=index % columns, sticky="ew", padx=(0, 3), pady=(0, 3))
            steps.columnconfigure(index % columns, weight=1, uniform="step")
        self.wrap = wide - 66
        self.side = ui_kit.Panel(right, text=TITLES["Photos"], padding=(10, 8))
        self.side.pack(fill="both", expand=True)
        stage = ui_kit.Panel(outer, text="Stage view")
        import fluid_text
        self.toolbar, self.view_buttons = fluid_text.flow(ttk.Frame(stage)), {}
        self.toolbar.pack(fill="x", pady=(0, 8))
        for name, call in (("Photo", self.back_to_photo), ("Perspective", lambda: self.look_from(self.orbit, self.zoom)),
                           ("Top", lambda: self.look_from(self.orbit, 1.0, "Top")), ("Front", lambda: self.look_from(self.orbit, 1.0, "Front"))):
            self.view_buttons[name] = self.button(self.toolbar, name, call)
        self.button(self.toolbar, "Fit stage", lambda: self.set_zoom(1.0))
        self.button(self.toolbar, "−", lambda: self.set_zoom(self.zoom / 1.25))
        self.button(self.toolbar, "+", lambda: self.set_zoom(self.zoom * 1.25))
        self.status = ttk.Label(stage, style="Muted.TLabel", justify="left")
        self.status.pack(side="bottom", anchor="w", pady=(6, 0))
        self.message = ttk.Label(stage, justify="left", wraplength=min(1300, window.winfo_screenwidth() - 80))
        self.message.pack(side="bottom", anchor="w", pady=(4, 0))
        for label in (self.message, self.status):
            label.configure(wraplength=max(300, min(1340, window.winfo_screenwidth() - 40) - wide - 90))
        self.canvas = tk.Canvas(stage, background="#05090f", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        stage.pack(side="left", fill="both", expand=True)
        self.ask_bar = ttk.Frame(stage)
        ttk.Button(self.ask_bar, text="Stop waiting", style="Compact.TButton", command=self.stop_waiting).pack(side="right")
        self.ask_words = ttk.Label(self.ask_bar)
        self.ask_words.pack(side="left")
        for event, call in (("<Button-1>", self.press), ("<B1-Motion>", self.drag), ("<MouseWheel>", self.wheel)):
            self.canvas.bind(event, call)
        self.canvas.bind("<ButtonRelease-1>", lambda _e: self.release())
        holder = tk.Canvas(self.side, highlightthickness=0, background=self.colour("panel"))
        bar = ttk.Scrollbar(self.side, orient="vertical", command=holder.yview)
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
        self.part_kind = tk.StringVar(window, value=studio_structures.KINDS[0])
        self.item_kind = tk.StringVar(window, value="light")
        self.change_words = tk.StringVar(window, value="a bit warmer")
        self.message_text = tk.StringVar(window)
        self.message.configure(textvariable=self.message_text)
        if stage_render.available():
            import studio_worker
            self.worker = studio_worker.Worker()
        else:
            self.problem = "This build has no picture engine (numpy and Pillow), so light cannot be drawn."
        self.step = "Photos"
        self.paint_undo()
        self.paint_toolbar()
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

    @property
    def found(self):
        """Everything found or marked in the photo that is open."""
        return self.photo["items"] if self.photo else []

    # ----- undo -----------------------------------------------------------------------------------------------------------
    def snapshot(self):
        app = self.app
        return copy.deepcopy(self.data), dict(app.positions), dict(app.mounts), tuple(app.stage_dims), \
            self.photo and self.photo["name"], {kind: dict(bank) for kind, bank in app.palettes.items()}

    def remember(self, before=None):
        """Call before every change to marks, zones, places and kept things."""
        self.done_before.append(("layout", before or self.snapshot()))
        del self.done_before[:-UNDO_STEPS]
        self.undone.clear()
        self.paint_undo()

    def recorded(self, what):
        """A cue, a sequence or a look went to the console: its own undo step is the one to go back to."""
        self.added = True
        self.done_before.append(("show", (what, self.app.history.undo_stack[-1])))
        self.undone.clear()
        self.paint_undo()

    def paint_undo(self):
        for button, stack in ((self.undo_button, self.done_before), (self.redo_button, self.undone)):
            button.state(["!disabled" if stack else "disabled"])

    def undo(self):
        self._go_back(self.done_before, self.undone)

    def redo(self):
        self._go_back(self.undone, self.done_before)

    def _go_back(self, stack, other):
        if not stack:
            return
        kind, held = stack[-1]
        app = self.app
        if kind == "show":
            what, mark = held
            back = stack is self.done_before
            theirs = app.history.undo_stack if back else app.history.redo_stack
            if not theirs or (back and theirs[-1] is not mark):
                stack.pop()
                self.tell(f"The console was changed after that {what}. Use its own Undo.")
                self.paint_undo()
                return
            if (app.undo_programming if back else app.redo_programming)() is None:
                self.tell("Undo needs an operator who can run playback.")
                return
            stack.pop()
            self.show_undone(what, back)
            other.append((kind, (what, app.history.undo_stack[-1] if not back else None)))
            self.tell(f"The {what} is " + ("taken away again." if back else "back."))
        else:
            data, positions, mounts, dims, name, palettes = held
            if (positions, mounts, dims) != (app.positions, app.mounts, tuple(app.stage_dims)):
                try:
                    require_output_off(app)
                except ProposalError as error:
                    self.tell(str(error))
                    return
            stack.pop()
            other.append((kind, self.snapshot()))
            data["design"] = self.design                         # how one works is not a step to undo
            app.studio_layout, app.stage_dims = data, dims
            for store, saved in ((app.positions, positions), (app.mounts, mounts), (app.palettes, palettes)):
                store.clear()
                store.update(saved)
            self.selected, self.places = None, []
            self.photo = next((p for p in self.data["photos"] if p["name"] == name), None)
            self.tell("Done." if stack is self.undone else "Undone.")
            self.select_photo(self.photo)
        self.paint_undo()
        self.show_step(self.step)

    @staticmethod
    def colour(name):
        import design_system
        return getattr(design_system.SYSTEM.theme, name)

    def ask(self, op, done, **settings):
        if self.worker is None:
            done({"error": self.problem}, b"")
            return
        if not self.worker.alive and self.restarts < RESTARTS:      # it ended by itself: start another, a few times
            import studio_worker
            self.restarts += 1
            self.worker.close()
            self.worker = studio_worker.Worker()
        if self.worker:
            self.worker.ask(op, done, **settings)

    def tell(self, text):
        self.message_text.set(text)

    def button(self, parent, text, command, primary=False, side="left", on=False):
        """``primary``: the main key of a step (filled). ``on``: the chosen one of several (outlined), as in the Figma frames."""
        style = "Primary.Compact.TButton" if primary else "Active.Compact.TButton" if on else "Compact.TButton"
        made = ttk.Button(parent, text=text, width=2 if text == "✕" else 0, command=command, style=style)
        made.pack(side=side, padx=(0, 6), pady=2)
        return made

    def row(self, pady=(0, 4)):
        import fluid_text
        made = fluid_text.flow(ttk.Frame(self.panel))           # keys that do not fit go on another line
        made.pack(fill="x", pady=pady)
        return made

    def plain_row(self, pady=(0, 2)):
        """A row whose last key stands at the right edge."""
        made = ttk.Frame(self.panel)
        made.pack(fill="x", pady=pady)
        return made

    def card(self):
        made = ttk.Frame(self.panel, style="Card.TFrame", padding=8)
        made.pack(fill="x", pady=(0, 6))
        return made

    def check(self, parent, text, on, call):
        var = tk.BooleanVar(self.window, value=on)
        box = ttk.Checkbutton(parent, text=text, variable=var, command=lambda: call(var.get()))
        box.keep = var
        box.pack(anchor="w")
        return box

    def number(self, parent, value, call):
        entry = ttk.Entry(parent, width=5)
        entry.insert(0, f"{value:g}")
        entry.pack(side="left", padx=(2, 6))
        for event in ("<Return>", "<FocusOut>"):
            entry.bind(event, lambda _e: call(entry))
        return entry

    def heading(self, text):
        ttk.Label(self.panel, text=text).pack(anchor="w", pady=(8, 2))

    def note(self, text):
        ttk.Label(self.panel, text=text, style="Muted.TLabel", wraplength=self.wrap, justify="left").pack(anchor="w", pady=(0, 4))

    def show_step(self, step, stay=False):
        self.keep_text()
        at = self.holder.yview()[0] if stay or step == self.step else 0
        self.step = step
        for name, button in self.step_buttons.items():
            button.configure(style="Active.Compact.TButton" if name == step else "Compact.TButton")
        self.side.title.configure(text=TITLES[step])
        for child in self.panel.winfo_children():
            child.destroy()
        getattr(self, "panel_" + step.lower())()
        if step != "Photos" and self.mode in ("corners", "heights", "edge"):
            self.mode = None
        elif step == "Photos" and self.photo and self.stage is None:
            self.mode = "corners" if len(self.photo["corners"]) < 4 else "heights"
        self.window.update_idletasks()
        self.holder.yview_moveto(at)                          # a change in a long list does not jump to its top
        self.say()

    def back_to_photo(self):
        """The photo that was open before the 3D stage, or the first one."""
        photos = self.data["photos"]
        if photos:
            self.select_photo(next((p for p in photos if p["name"] == self.last_photo), photos[0]))
        else:
            self.tell("There is no photo yet. Add one under Photos.")

    def set_zoom(self, zoom):
        if self.photo is None:
            self.zoom = max(.4, min(4, zoom))
            self.redraw()

    def paint_toolbar(self):
        now = "Photo" if self.photo else self.flat or "Perspective"
        for name, button in self.view_buttons.items():
            button.configure(style="Active.Compact.TButton" if name == now else "Compact.TButton")

    def select_photo(self, photo):
        self.last_photo = photo["name"] if photo else self.last_photo
        self.photo, self.places, self.mode, self.selected, self.plane, self.edge = photo, [], None, None, None, []
        self.stage = studio_layout.measured(photo, self.app.stage_dims) if photo else None
        if photo and self.stage is None:
            self.mode = "corners" if len(photo["corners"]) < 4 else "heights"
        self.redraw()
        self.paint_toolbar()
        if self.step in ("Photos", "Find"):
            self.show_step(self.step)
        self.say()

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
                text = "Click each one in the photo. Drag to move it; drag the corner of its box to change its size."
            elif self.mode == "edge":
                text = (f"Click along one edge that is straight in reality, such as a truss, far from the middle ({len(self.edge)} points). "
                        "Then press Straighten.")
            elif self.mode == "pair":
                text = "Click one light here, then choose another photo and click the same light."
            elif photo is None:
                text = "Flat view, true to scale. Scroll to zoom." if self.flat else "3D stage. Drag to turn, scroll to zoom."
            elif self.stage is None:
                text = "This photo is not marked yet, so light cannot be drawn on it. Mark it under Photos, or choose 3D stage."
            else:
                known = "the stage size you measured" if self.data["sizes"] == studio_structures.MEASURED else "an estimated stage size"
                text = f"Marked: the marks agree within {self.stage.error / max(photo['size']) * 100:.1f} % of the photo, for {known}."
        self.status.configure(text=text)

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
            [("edge", i, p) for i, p in enumerate(self.edge)] + \
            ([m for i, f in enumerate(self.found) for m in (*([("corner", i, tuple(f["box"][2:]))] if f.get("box") else []),
                                                            ("found", i, (f["x"], f["y"])))] if self.step == "Find" else [])

    def press(self, event):
        self.dragging = None
        if self.photo is None:
            if self.mode == "zone":
                point = self.floor_at(event.x, event.y)
                if point:
                    self.finish_zone(*point)
                return
            self.dragging = None if self.flat else ("orbit", (event.x, event.y), self.orbit)
            return
        if self.compare or self.plane:
            return
        u, v = self.to_photo(event.x, event.y)
        reach = 14 * self.photo["size"][0] / self.panes[0].w
        near = min(self.marks(), key=lambda m: math.dist(m[2], (u, v)), default=None)
        if near and math.dist(near[2], (u, v)) < reach:
            self.dragging = (*near[:2], self.snapshot(), False)
            return
        if self.mode == "edge":
            self.edge.append((u, v))
            self.redraw()
            self.say()
        elif self.mode == "corners":
            self.remember()
            self.photo["corners"].append((u, v))
            self.measure()
        elif self.mode in ("heights", "lights"):
            try:
                height = self.known_height()
            except ValueError:
                self.say(f"Height must be a number up to {self.app.stage_dims[2]:g} metres, the stage height of this show.")
                return
            if self.mode == "lights":
                if len(self.found) >= studio_layout.ITEMS:
                    self.tell("This photo has as many marks as it can hold.")
                    return
                self.remember()
                kind = self.item_kind.get()
                item = {"kind": kind, "x": u, "y": v, "confidence": 1.0, "why": "marked by you", "checked": True, "source": "you"}
                if kind not in LIGHT_KINDS:
                    half = self.photo["size"][0] * .05
                    item["box"] = [u - half, v - half / 2, u + half, v + half / 2]
                self.found.append(item)
                self.selected = item
                self.show_step("Find")
                self.redraw()
            elif len(self.photo["heights"]) < 2:
                self.remember()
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

    def drag(self, event):
        if not self.dragging:
            return
        if self.dragging[0] == "orbit":
            _kind, (x, y), (yaw, pitch) = self.dragging
            self.orbit = clamp_orbit(yaw - (event.x - x) * .4, pitch + (event.y - y) * .3)
        else:
            kind, index, before, moved = self.dragging
            spot = self.to_photo(event.x, event.y)
            if not moved and kind != "edge":
                self.remember(before)
            self.dragging = (kind, index, before, True)
            if kind == "corners":
                self.photo["corners"][index] = spot
            elif kind == "heights":
                self.photo["heights"][index] = (spot, self.photo["heights"][index][1])
            elif kind == "edge":
                self.edge[index] = spot
            elif kind == "corner":
                item = self.found[index]
                left, top = item["box"][:2]
                box = [left, top, max(left + 4, spot[0]), max(top + 4, spot[1])]
                item.update(box=box, x=(box[0] + box[2]) / 2, y=(box[1] + box[3]) / 2, checked=True)
                item.pop("line", None)
            else:
                item = self.found[index]
                dx, dy = spot[0] - item["x"], spot[1] - item["y"]
                for key in ("box", "line"):
                    if item.get(key):
                        item[key] = [item[key][0] + dx, item[key][1] + dy, item[key][2] + dx, item[key][3] + dy]
                item.update(x=spot[0], y=spot[1], checked=True)
        self.redraw()

    def release(self):
        held, self.dragging = self.dragging, None
        if held and held[0] in ("corners", "heights"):
            self.measure()
        elif held and held[0] in ("found", "corner"):           # a click chooses it, a drag moved it
            self.pick_item(self.found[held[1]])
        elif held and held[0] == "orbit":
            self.redraw()                                       # now in full quality

    def wheel(self, event):
        if self.photo is None:
            self.set_zoom(self.zoom * (1.08 if event.delta > 0 else .93))

    # ----- drawing ------------------------------------------------------------------------------------------------------
    def redraw(self):
        self.dirty = True
        for pane in self.panes:
            pane.asked = None

    def aspect(self):
        """Width / height of what is shown, or None when it fills the pane."""
        W, D, H = self.app.stage_dims
        return W / D if self.plane == "floor" else W / H if self.plane == "wall" else self.photo["size"][0] / self.photo["size"][1] if self.photo else None

    def arrange(self):
        """Where the picture or pictures lie on the canvas now."""
        width, height = max(80, self.canvas.winfo_width()), max(80, self.canvas.winfo_height())
        shown = self.panes if self.compare else self.panes[:1]
        room = width // len(shown) - (4 if self.compare else 0)
        for index, pane in enumerate(shown):
            w, h = room, height
            aspect = self.aspect()
            if aspect:
                h = min(height, room / aspect)
                w, h = max(16, round(h * aspect)), max(16, round(h))
            pane.w, pane.h = w, h
            pane.x, pane.y = index * (room + 8) + (room - w) // 2, (height - h) // 2
        return shown

    def projection(self, pane):
        """project(x, y, z) -> pixels in the pane's picture, or None while the photo is not measured."""
        if self.photo:
            if self.stage is None or self.plane:
                return None
            k = pane.w / self.photo["size"][0]

            def seen(x, y, z):
                try:
                    u, v = self.stage.project(x, y, z)
                except PhotoError:
                    return None
                return u * k, v * k
            return seen
        if self.flat and stage_render.available():
            m = self.matrix(pane)
            return lambda x, y, z: tuple(sum(a * b for a, b in zip(row, (x, y, z, 1))) / sum(a * b for a, b in zip(m[2], (x, y, z, 1))) for row in m[:2])
        camera = Camera(tuple(self.app.stage_dims), pane.w, pane.h, self.orbit, self.zoom)
        return lambda x, y, z: (camera.project((x, y, z)) or (None, None, None))[:2]

    def matrix(self, pane):
        """The camera of a pane as 3 rows of 4 numbers, or None."""
        if self.photo is None and self.flat:
            made = stage_render.flat_matrix(self.flat, self.app.stage_dims, pane.w, pane.h, self.zoom)
        else:
            project = self.projection(pane)
            made = None if project is None else stage_render.camera_matrix(project)
        return None if made is None else made.tolist()

    def floor_at(self, x, y):
        """Metres on the floor under a point of the 3D stage."""
        pane = self.panes[0]
        project = self.projection(pane)
        from photo_stage import PhotoStage
        W, D, H = self.app.stage_dims
        if self.flat == "Top":
            (u0, v0), (u1, v1) = project(0, 0, 0), project(W, D, 0)
            return (x - pane.x - u0) / (u1 - u0) * W, (y - pane.y - v0) / (v1 - v0) * D
        if self.flat:
            return None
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

    def target(self, name, origin, sway, player=None):
        """((x, y, z), known). Known only for a calibrated head, or a light the operator gave to a zone."""
        W, D, H = self.app.stage_dims
        zone = next((z for z in self.data["zones"] if name in z["fixtures"]), None)
        if zone:
            lights = zone["fixtures"]
            spread = (lights.index(name) + .5) / len(lights) - .5
            return (zone["x"] + spread * zone["width"] * .7 + sway[0], zone["y"] + sway[1], zone["height"]), True
        levels, limits = (player or self.app.patch.levels.get)(name) or {}, self.app.stage_calibrations.get(name)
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
            bar = getattr(pane.player, "bars", {}).get(name)
            if bar and level > .005:
                # A bar's length is not in a profile: the operator's figure, else one metre. Straight across the stage, at most twelve beams.
                length = self.data["lengths"].get(name, 1.0)
                target, _known = self.target(name, origin, (0, 0), pane.player.levels)
                for at, colour, share in bar_beams(bar, min(12, len(bar))):
                    if share > .005 and max(colour) > 2:
                        result.append({"from": [round(origin[0] + at * length, 3), *(round(v, 3) for v in origin[1:])],
                                       "to": [round(target[0] + at * (length + .6), 3), *(round(v, 3) for v in target[1:])],
                                       "colour": colour, "level": round(share * .5, 3), "angle": round(self.beam_angle(name), 2)})
                continue
            if level > .005:
                target, _known = self.target(name, origin, (2.5 * sway_x, 2.5 * sway_y), pane.player.levels)
                result.append({"from": [round(v, 3) for v in origin], "to": [round(v, 3) for v in target], "colour": colour,
                               "level": round(level, 3), "angle": round(self.beam_angle(name), 2)})
        return result

    def request(self, pane):
        if pane.waiting or self.worker is None or pane.w < 32 or pane.h < 32:
            return
        live = getattr(self.app, "live_output", None)
        if live is not None and live.running and time.monotonic() - pane.last < LIVE_PAUSE:
            return
        size = {"width": pane.w, "height": pane.h}
        photo = {"path": self.photo["path"], "bend": self.photo["bend"]} if self.photo else {}
        if self.plane:
            order = ("flatten", {**photo, "plane": self.plane, "matrix": self.stage.matrix(), "dims": list(self.app.stage_dims), **size})
        elif self.photo and (self.stage is None or pane.player is None or self.mode == "edge"):
            order = ("show", {**photo, **size})
        else:
            matrix = self.matrix(pane)
            if matrix is None:
                return
            render, now = self.data["render"], time.monotonic() - pane.started
            turning = bool(self.dragging and self.dragging[0] == "orbit")
            order = ("frame", {"matrix": [[round(v, 6) for v in row] for row in matrix], "dims": list(self.app.stage_dims),
                               "path": None, **photo, **size, "quality": render["quality"], "haze": render["haze"], "room": render["room"],
                               "air": render["air"], "engine": render["engine"], "cover": self.cover, "open": self.flat == "Top",
                               "clock": round(now, 1) if render["air"] == "Drifting haze" and render["haze"] else 0.0, "moving": turning,
                               "boxes": [{k: p[k] for k in ("kind", "from", "to")} for p in self.data["structures"] if p["kind"] != "Truss"],
                               "textures": self.textures() if self.wear and not self.photo else [], "beams": self.beams(pane, now)})
        if order == pane.asked:
            return                                          # nothing moved: no work at all
        pane.asked, pane.waiting, sent = order, True, time.monotonic()
        pane.last = sent

        def done(head, body):
            pane.waiting = False
            if "error" in head:
                pane.asked = None if self.restarts < RESTARTS and not self.worker.alive else pane.asked       # ask the next one
                self.say(head["error"])
                return
            if "engine" in head:
                self.engine = head["engine"] + (f" ({head['chip']})" if head["engine"] == "graphics chip" else f": {head['chip']}" if head["chip"] else "")
            self.rate = [*self.rate[-29:], head.get("ms", 1000 * (time.monotonic() - sent)) / 1000]
            header = b"P6 %d %d 255\n" % (head["width"], head["height"])
            pane.image = tk.PhotoImage(master=self.window, data=header + body, format="ppm")
            self.dirty = True
        self.ask(order[0], done, **order[1])

    def textures(self):
        """The marked photos, for the 3D stage: up to four."""
        result = []
        for photo in self.data["photos"]:
            stage = studio_layout.measured(photo, self.app.stage_dims)
            if stage:
                result.append({"path": photo["path"], "bend": photo["bend"], "matrix": [[round(v, 6) for v in row] for row in stage.matrix()]})
        return result[:4]

    def draw(self):
        c = self.canvas
        shown = self.arrange()
        for pane in shown:
            self.request(pane)
        state = (c.winfo_width(), c.winfo_height(), self.step, self.mode, self.compare, len(self.app.patch.fixtures), self.plane, self.flat,
                 [pane.scene for pane in shown], tuple(self.app.stage_dims), dict(self.app.positions),
                 tuple(getattr(self.app, "selection_order", ())))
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
            for part in self.data["structures"]:
                shade, dash = "#9fb0c0", () if part["basis"] == studio_structures.MEASURED else (3, 3)
                for one, two in studio_structures.outline(part):
                    a, b = at(*one), at(*two)
                    if a and b:
                        c.create_line(*a, *b, fill=shade, dash=dash)
            if self.flat == "Top":
                c.create_text(*at(W / 2, 0, 0), anchor="n", text="Audience", fill="#a9bed5")
            for zone in self.data["zones"]:
                ring = [at(zone["x"] + zone["width"] / 2 * math.cos(a / 8 * math.pi), zone["y"] + zone["depth"] / 2 * math.sin(a / 8 * math.pi), 0)
                        for a in range(16)]
                if all(ring):
                    c.create_polygon(*[v for p in ring for v in p], fill="", outline="#f0b86e", width=2)
                    top = min(ring, key=lambda p: p[1])
                    c.create_text(top[0], top[1] - 9, text=zone["name"], fill="#f0b86e")
            sketch = aim_unknown = 0
            chosen = set(getattr(self.app, "selection_order", ()))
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
                    if name in chosen:                              # selected in the console
                        c.create_oval(lamp[0] - 10, lamp[1] - 10, lamp[0] + 10, lamp[1] + 10, outline="#49e2ef", width=2)
                    c.create_text(lamp[0], lamp[1] - 12, text=str(index), fill="#a9bed5")
            notes = []
            if sketch:
                notes.append(f"{sketch} lights have no place in this show yet: drawn in a row to look at only")
            if aim_unknown and pane.player:
                notes.append(f"where {aim_unknown} lights point is not known: drawn straight ahead")
            if notes and pane is self.panes[0]:
                text = ". ".join(n[0].upper() + n[1:] for n in notes) + "."
                c.create_text(pane.x + 11, pane.y + 11, anchor="nw", fill="#000000", text=text, width=max(120, pane.w - 24))
                c.create_text(pane.x + 10, pane.y + 10, anchor="nw", fill="#d5e0ec", text=text, width=max(120, pane.w - 24))
        if self.photo is None or self.compare or self.plane:
            return
        k = pane.w / self.photo["size"][0]
        spot = lambda u, v: (pane.x + u * k, pane.y + v * k)
        if self.step in ("Photos",) or self.mode in ("corners", "heights"):
            for index, p in enumerate(self.photo["corners"]):
                self.mark(*spot(*p), str(index + 1), "#49e2ef")
            for p, point in self.photo["heights"]:
                self.mark(*spot(*p), f"{point[2]:g} m", "#f0b86e")
        for p in self.edge:
            self.mark(*spot(*p), "", "#ff8fb0")
        for number, item in enumerate(self.found if self.step == "Find" else (), 1):
            shade = "#49e2ef" if item.get("checked") else "#a58bff" if item["kind"] in LIGHT_KINDS else "#f0b86e"
            x, y = spot(item["x"], item["y"])
            box = (*spot(*item["box"][:2]), *spot(*item["box"][2:])) if item.get("box") else (x - 8, y - 8, x + 8, y + 8)
            chosen = item is self.selected
            c.create_rectangle(*box, outline=shade, width=3 if chosen else 2)
            if item.get("box"):
                c.create_rectangle(box[2] - 4, box[3] - 4, box[2] + 4, box[3] + 4, fill=shade, outline="")
            if item.get("line"):
                c.create_line(*spot(*item["line"][:2]), *spot(*item["line"][2:]), fill=shade, dash=(5, 3))
            crowded = len(self.found) > 12                       # then the list on the right says what each number is
            label = str(number) if (crowded or item["kind"] == "light") and not chosen else f"{number} {short(item['fixture']) if item.get('fixture') else item['kind']}"
            c.create_text(box[0], box[1] - 8, anchor="w", fill=shade, text=label)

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
            self.advance_sequence(time.monotonic())
            self.tick_song()
            if self.asking:
                self.paint_asking()
            if self.window.winfo_viewable():                # hidden or closed: no drawing at all
                self.draw()
            if self.step == "View" and self.rate and self.rate_label.winfo_exists():
                mean = sum(self.rate) / len(self.rate)
                self.rate_label.configure(text=f"Drawing one picture takes {mean * 1000:.0f} ms, in a separate process, by the {self.engine}.")
            self.timer = self.window.after(40, self.tick)
        except tk.TclError:
            pass

    def close(self):
        self.app.stage_studio = None
        if self.timer:
            self.window.after_cancel(self.timer)
        self.end_song()
        if self.worker is not None:
            self.worker.close()
        self.window.destroy()


def open_studio(app, now=False):
    """The one studio window of a console. ``now``: show what the console shows, as the Visualizer's menu asks."""
    studio = getattr(app, "stage_studio", None)
    if studio is not None:
        studio.window.lift()
    else:
        studio = app.stage_studio = StageStudio(app)
    if now:
        studio.look_at(NOW, None)
        if studio.photo and studio.stage is None:
            studio.select_photo(None)
    return studio
