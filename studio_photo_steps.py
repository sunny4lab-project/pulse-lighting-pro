"""Stage Studio, the steps about the stage itself: Photos, Find, Zones (Phase 6). Part of the window in stage_studio.py."""
import os
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import fluid_text
import photo_lens
import studio_layout
import studio_structures
from fixture_finder import family, match_library, overlap
from photo_stage import PhotoError, triangulate
from stage_layout import dimensions
from stage_proposals import Placement, ProposalError, require_output_off
from studio_claude import sureness

CORNERS = ("front left", "front right", "back right", "back left")
ABOVE = ("back left", "back right", "front left", "front right")
PHOTO_TYPES = [("Photos", "*.jpg *.jpeg *.png *.heic *.JPG *.JPEG *.PNG *.HEIC"), ("All files", "*")]
LIGHT_KINDS = ("light", "moving head", "PAR or wash light", "LED bar", "spotlight", "strobe", "other light")
AREA_KINDS = {"pulpit": "Pulpit", "choir area": "Choir", "musicians area": "Musicians", "altar": "Altar", "screen": "Screen"}
PART_KINDS = tuple(studio_structures.FROM_PHOTO)
ALL_KINDS = tuple(dict.fromkeys((*LIGHT_KINDS, *PART_KINDS, *AREA_KINDS, "stage edge", "speaker", "person")))
NO_LIGHT = "not chosen"
ODD = {"document", "screenshot", "chart", "food", "animal", "vehicle", "sports", "map"}


def short(name, most=14):
    """The end of a long fixture name: that is where lights of one model differ."""
    return name if len(name) <= most else "…" + name[1 - most:].strip()


class SendCheck:
    """Shows the exact picture that would go to Claude, and what it costs. The operator hides people, agrees, then sends it or not.

    A model blurs the people it finds (on a Mac), but it misses many, above all in a crowd. So a line hides everything below
    it, half way up at first. Nothing goes without the tick, and a changed line takes the tick away again."""

    def __init__(self, studio):
        self.studio, self.photo, self.job, self.image, self.shown, self.mark, self.earlier = studio, studio.photo, None, None, None, None, None
        width, height = self.photo["size"]
        scale = min(900 / width, 430 / height, 1.0)
        self.w, self.h = max(40, round(width * scale)), max(40, round(height * scale))
        window = self.window = tk.Toplevel(studio.window)
        window.title("Look at the picture before it is sent")
        window.transient(studio.window)
        window.protocol("WM_DELETE_WINDOW", self.cancel)
        body = ttk.Frame(window, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="This picture would go to Claude over the internet", style="Section.TLabel").pack(anchor="w")
        ttk.Label(body, style="Muted.TLabel", wraplength=880, justify="left",
                  text="Slide the line up until nobody can be recognised. Lights and trusses above it stay clear. No names or addresses of your "
                       "lights are sent. The company normally deletes the picture within 30 days.").pack(anchor="w", pady=(2, 8))
        self.canvas = tk.Canvas(body, width=self.w, height=self.h, highlightthickness=0, background="#05090f")
        self.canvas.pack()
        self.words = ttk.Label(body, style="Muted.TLabel", wraplength=880, justify="left", text="Looking for people on this computer…")
        self.words.pack(anchor="w", pady=(8, 2))
        self.share = tk.DoubleVar(window, value=.5)
        row = ttk.Frame(body)
        row.pack(fill="x")
        ttk.Label(row, text="Hide everything below").pack(side="left", padx=(0, 10))
        ttk.Scale(row, from_=.1, to=1.0, variable=self.share, command=lambda _v: self.later()).pack(side="left", fill="x", expand=True)
        self.agreed = tk.BooleanVar(window, value=False)
        self.tick = ttk.Checkbutton(body, text="I have looked at this picture. Nobody who has not agreed can be recognised, and I may share it.",
                                    variable=self.agreed, command=self.paint)
        self.tick.pack(anchor="w", pady=(10, 0))
        ttk.Label(body, style="Muted.TLabel", wraplength=880, justify="left",
                  text=f"Costs {studio.price_words('photo', studio.picture_size())}. {studio.spent_words()}").pack(anchor="w", pady=(6, 0))
        row = ttk.Frame(body)
        row.pack(fill="x", pady=(12, 0))
        self.send_key = ttk.Button(row, text="Send this picture", style="Primary.Compact.TButton", command=self.send)
        self.send_key.pack(side="right")
        ttk.Button(row, text="Do not send", style="Compact.TButton", command=self.cancel).pack(side="right", padx=(0, 8))
        self.earlier_key = ttk.Button(row, text="Use my earlier answer (free)", style="Compact.TButton", command=self.use_earlier)
        self.look()

    def paint(self):
        ready = self.shown is not None and self.shown == self.below() and self.agreed.get()
        self.send_key.state(["!disabled" if ready else "disabled"])
        self.tick.state(["!disabled" if self.shown == self.below() else "disabled"])
        if self.earlier and self.shown == self.below():
            self.earlier_key.pack(side="left")
        else:
            self.earlier_key.pack_forget()

    def below(self):
        return round(self.photo["size"][1] * self.share.get())

    def later(self):
        self.agreed.set(False)                                    # the tick is for the picture that was looked at
        self.paint()
        if self.job:
            self.window.after_cancel(self.job)
        self.job = self.window.after(150, self.look)

    def look(self):
        self.job, below = None, self.below()
        self.paint()

        def seen(head, body):
            if not self.window.winfo_exists():
                return
            if "error" in head:
                self.words.configure(text=head["error"])
                return
            self.image = tk.PhotoImage(master=self.window, data=b"P6 %d %d 255\n" % (self.w, self.h) + body, format="ppm")
            self.canvas.delete("all")
            self.canvas.create_image(0, 0, image=self.image, anchor="nw")
            line = below / self.photo["size"][1] * self.h
            self.canvas.create_line(0, line, self.w, line, fill="#f0b86e", width=2, dash=(6, 4))
            self.words.configure(text="People cannot be found by this computer: use the line." if head["hidden"] is None else
                                 f"{head['hidden']} people were found and blurred by this Mac. It misses many, above all in a crowd: look yourself.")
            self.shown, self.mark = below, head["mark"]
            self.earlier = self.studio.answers.get(self.mark)
            self.paint()
        self.studio.ask("preview", seen, path=self.photo["path"], bend=self.photo["bend"], below=below, width=self.w, height=self.h)

    def send(self):
        if self.shown is None or self.shown != self.below() or not self.agreed.get() or self.studio.photo is not self.photo:
            return
        self.window.destroy()
        self.studio.send_photo(self.shown, self.mark)

    def use_earlier(self):
        self.window.destroy()
        if self.earlier and self.studio.photo is self.photo:
            self.studio.use_earlier(self.earlier)

    def cancel(self):
        self.window.destroy()
        self.studio.tell("Nothing was sent.")


class PhotoSteps:
    # ----- step 1: photos -----------------------------------------------------------------------------------------------
    def panel_photos(self):
        row = self.row()
        self.button(row, "Add photo…", self.choose, primary=True)
        self.button(row, "3D stage", lambda: self.select_photo(None))
        for photo in self.data["photos"]:
            row = self.row()
            fits = studio_layout.measured(photo, self.app.stage_dims) is not None
            self.button(row, photo["name"][:18], lambda p=photo: self.select_photo(p), on=photo is self.photo)
            ttk.Label(row, text=photo["view"] + (" · marked" if fits else " · not marked"), style="Muted.TLabel").pack(side="left")
        if self.photo:
            row = self.row((8, 4))
            ttk.Label(row, text="Seen from").pack(side="left", padx=(0, 6))
            view = ttk.Combobox(row, values=studio_layout.VIEWS, state="readonly", width=11)
            view.set(self.photo["view"])
            view.pack(side="left")
            view.bind("<<ComboboxSelected>>", lambda _e: (self.remember(), self.photo.update(view=view.get()), self.show_step("Photos")))
            row = self.row()
            self.button(row, "Mark again", self.restart)
            self.button(row, "Remove photo", self.remove_photo)
            self.heading("Look at")
            row = self.row()
            for name, plane in (("Photo", None), ("Floor from above", "floor"), ("Back wall", "wall")):
                self.button(row, name, lambda p=plane: self.look_flat(p), on=self.plane == plane)
            self.heading("Bent edges (wide lens)")
            if self.mode == "edge":
                row = self.row()
                self.button(row, "Straighten", self.straighten, primary=True)
                self.button(row, "Cancel", lambda: self.set_mode(None))
            else:
                row = self.row()
                self.button(row, "Mark a straight edge", lambda: self.set_mode("edge"))
                if self.photo["bend"]:
                    self.button(row, "Undo straightening", lambda: self.set_bend(0.0))
            if self.photo["bend"]:
                self.note(f"Straightened (bend {self.photo['bend']:+.3f}).")
        self.heading("Stage size (metres)")
        row = self.row()
        self.sizes = []
        for label, value in zip(("Width", "Depth", "Height"), self.app.stage_dims):
            var = tk.StringVar(self.window, value=f"{value:g}")
            ttk.Label(row, text=label, style="Muted.TLabel").pack(side="left")
            ttk.Entry(row, textvariable=var, width=4).pack(side="left", padx=(2, 4))
            self.sizes.append(var)
        self.button(self.row(), "Set stage size", self.set_size)
        self.check(self.panel, "I measured these sizes at the stage", self.data["sizes"] == studio_structures.MEASURED, self.set_sizes_basis)
        self.heading("Known height")
        row = self.row()
        ttk.Entry(row, textvariable=self.height, width=6).pack(side="left")
        ttk.Label(row, text="m, straight above the", style="Muted.TLabel").pack(side="left", padx=6)
        ttk.Combobox(row, textvariable=self.above, values=ABOVE, state="readonly", width=10).pack(side="left")
        self.note("Every place found in a photo rests on these numbers and stays an estimate. The photo stays on this computer; "
                  "the show remembers where it is and the marks.")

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
            self.remember()
            used = {p["name"].casefold() for p in self.data["photos"]}
            stem = "".join(c for c in os.path.splitext(os.path.basename(path))[0] if c.isprintable()).strip()[:30] or "Photo"
            name = next(n for n in (stem, *(f"{stem} {i}" for i in range(2, 99))) if n.casefold() not in used)
            taken = {p["view"] for p in self.data["photos"]}
            photo = {"name": name, "view": next((v for v in studio_layout.VIEWS if v not in taken), "Front"), "path": path,
                     "size": list(head["size"]), "corners": [], "heights": [], "bend": 0.0, "items": [], "tally": {}}
            self.data["photos"].append(photo)
            self.select_photo(photo)
            self.ask("judge", lambda told, _b: self.judged(photo, told), path=path)
        self.ask("open", opened, path=path)

    def judged(self, photo, head):
        """Warn about a photo that will not work well. It is only advice: the photo can be used all the same."""
        if "error" in head or photo is not self.photo:
            return
        said = []
        if head["light"] < .06:
            said.append("it is very dark, so little can be found in it")
        elif head["light"] > .85:
            said.append("it is very bright, so lamps cannot be told apart")
        if head["sharp"] < 12:
            said.append("it is blurred, so marks will be less exact")
        if head["labels"]:
            odd = next((w for w, share in head["labels"][:3] if share > .6 and set(w.split("_")) & ODD), None)
            if odd:
                said.append(f"Apple's model takes it for “{odd.replace('_', ' ')}”, not a stage")
        if said:
            self.tell("About this photo: " + "; ".join(said) + ".")

    def restart(self):
        self.remember()
        self.photo.update(corners=[], heights=[])
        self.select_photo(self.photo)

    def remove_photo(self):
        self.remember()
        self.data["photos"].remove(self.photo)
        self.select_photo(self.data["photos"][0] if self.data["photos"] else None)

    def look_flat(self, plane):
        if plane and self.stage is None:
            self.tell("Mark the floor corners and two heights first.")
            return
        self.plane = plane
        self.redraw()
        self.show_step("Photos")

    def straighten(self):
        points = [photo_lens.original(p, self.photo["size"], self.photo["bend"]) for p in self.edge]
        try:
            bend, before, after = photo_lens.measure_bend(points, self.photo["size"])
        except ValueError as error:
            self.tell(str(error))
            return
        self.edge, self.mode = [], None
        if bend == self.photo["bend"]:
            self.tell("That edge is already straight. Choose one nearer to the side of the photo if others look bent.")
            self.show_step("Photos")
            return
        self.set_bend(bend)
        self.tell(f"The edge was up to {before:.0f} pixels off a straight line, now {after:.1f}.")

    def set_bend(self, bend):
        """Every mark moves with the picture, so nothing has to be marked again."""
        self.remember()
        photo, old = self.photo, self.photo["bend"]
        move = lambda p: photo_lens.straight(photo_lens.original(p, photo["size"], old), photo["size"], bend)
        photo["corners"] = [move(p) for p in photo["corners"]]
        photo["heights"] = [(move(p), known) for p, known in photo["heights"]]
        for item in photo["items"]:
            item["x"], item["y"] = move((item["x"], item["y"]))
            for key in ("box", "line"):
                if item.get(key):
                    item[key] = [*move(item[key][:2]), *move(item[key][2:])]
        photo["bend"] = bend
        self.select_photo(photo)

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
        self.remember()
        old = app.stage_dims
        app.stage_dims = dims
        for photo in self.data["photos"]:                     # marks keep meaning "above that corner"
            photo["heights"] = [(uv, (dims[0] if x else 0.0, dims[1] if y else 0.0, z)) for uv, (x, y, z) in photo["heights"]]
        self.data["sizes"] = studio_structures.ESTIMATED      # new numbers: the operator says again whether they are measured
        self.tell(f"Stage size is now {dims[0]:g} x {dims[1]:g} x {dims[2]:g} m (was {old[0]:g} x {old[1]:g} x {old[2]:g}).")
        self.select_photo(self.photo)

    def set_sizes_basis(self, on):
        self.remember()
        self.data["sizes"] = studio_structures.MEASURED if on else studio_structures.ESTIMATED
        self.tell("The stage size counts as measured. Places found in photos stay estimates." if on
                  else "The stage size counts as an estimate, and so does every place that rests on it.")

    # ----- step 2: finding things ---------------------------------------------------------------------------------------
    def panel_find(self):
        if self.photo is None:
            self.note("Choose a photo first, under Photos.")
            return
        if self.design == "With Claude":
            self.heading("Let Claude look at this photo")
            self.button(self.row(), f"Ask Claude ({self.price_words('photo', self.picture_size())})", self.find_with_claude, primary=True)
            self.note("It names lights, trusses, LED walls and areas; on 20 real photos it found about four lights in five. You see the "
                      f"picture and say yes before it is sent. {self.service_words()}")
            row = self.row()
            self.button(row, "Costs, limit and key…", self.connect)
            self.button(row, "Find people", self.find_people)
        if self.design != "By hand":
            self.heading("Look without internet")
            row = self.row()
            self.button(row, "Bright spots", self.find_spots, primary=self.design == "Suggestions")
            self.button(row, "Edges and panels", self.find_shapes)
            self.note("Free, fixed arithmetic, not AI. A first help only: on 20 real photos it found about one lamp in four, and half of what "
                      "it marked was wrong. Adding by hand is often quicker.")
        self.heading("Add by hand")
        row = self.row()
        ttk.Combobox(row, textvariable=self.item_kind, values=ALL_KINDS, state="readonly", width=17).pack(side="left", padx=(0, 6))
        self.button(row, "Stop adding" if self.mode == "lights" else "Add", lambda: self.set_mode(None if self.mode == "lights" else "lights"))
        self.button(self.row(), "Same light, two photos", lambda: self.set_mode("pair"))
        row = self.row()
        ttk.Label(row, text="Height of lights and truss (m)", style="Muted.TLabel").pack(side="left", padx=(0, 6))
        ttk.Entry(row, textvariable=self.height, width=6).pack(side="left")
        if self.found:
            self.heading(f"In this photo: {len(self.found)}")
            for index, item in enumerate(self.found):
                self.item_row(index, item)
            row = self.row((4, 4))
            self.button(row, "Use the lights", self.use_found, primary=True)
            self.button(row, "Use areas and parts", self.use_areas)
            if any(not i.get("checked") for i in self.found):
                self.button(self.row(), "All correct now", self.approve_answer)
                self.note("Press this when you have looked at everything and corrected it.")
            for source, words in studio_layout.confidence_words(self.photo).items():
                self.note(f"{source}: {words}.")
        if self.places:
            self.heading("Suggested places")
            width, depth, _h = self.app.stage_dims
            for index, place in enumerate(self.places):
                row = self.row((0, 2))
                name = ttk.Combobox(row, values=list(self.app.patch.fixtures), state="readonly", width=15)
                name.set(place.name)
                name.pack(side="left")
                name.bind("<<ComboboxSelected>>", lambda _e, i=index, b=name: self.rename_place(i, b.get()))
                ttk.Label(row, style="Muted.TLabel", text=f"{place.position[0] * width:.1f} / {place.position[1] * depth:.1f} m ± "
                          f"{place.uncertainty:.1f}" + ("" if place.inside else " outside")).pack(side="left", padx=4)
            self.note("Estimated from the photo. Lights you did not choose are named from left to right: a guess, because a photo cannot "
                      "show an address. Use Identify at the stage to check each one.")
            row = self.row()
            self.button(row, "Place in the show", self.accept_places, primary=True)
            self.button(row, "Forget", self.forget_places)

    def item_row(self, index, item):
        row = self.plain_row((0, 2))
        open_ = item is self.selected
        words = "checked" if item.get("checked") else sureness(item["confidence"])
        self.button(row, f"{index + 1}. {item['kind']}", lambda: self.pick_item(None if open_ else item), on=open_)
        ttk.Label(row, text=words + (f" · {short(item['fixture'])}" if item.get("fixture") else ""), style="Muted.TLabel").pack(side="left")
        self.button(row, "✕", lambda: self.drop_item(item), side="right")
        if not open_:
            return
        card = ttk.Frame(self.panel, style="Card.TFrame", padding=8)
        card.pack(fill="x", pady=(0, 6))
        grid = ttk.Frame(card)
        grid.pack(fill="x")

        def choice(line, label, values, now, call):
            ttk.Label(grid, text=label, style="Muted.TLabel").grid(row=line, column=0, sticky="w", padx=(0, 8), pady=1)
            box = ttk.Combobox(grid, values=values, state="readonly", width=22)
            box.set(now)
            box.grid(row=line, column=1, sticky="w")
            box.bind("<<ComboboxSelected>>", lambda _e: call(box.get()))
        choice(0, "This is a", ALL_KINDS, item["kind"], lambda kind: self.change_item(item, kind=kind))
        if item["kind"] in LIGHT_KINDS:
            choice(1, "Model", self.library_names(), item.get("library", ""), lambda name: self.change_item(item, library=name))
            choice(2, "In the show", (NO_LIGHT, *self.app.patch.fixtures), item.get("fixture") or NO_LIGHT,
                   lambda name: self.link_item(item, None if name == NO_LIGHT else name))
            if item.get("fixture"):
                self.check(card, "I identified this light at the stage", item.get("linked") == "confirmed",
                           lambda on: self.change_item(item, linked="confirmed" if on else "assumed"))
                row = ttk.Frame(card)
                row.pack(anchor="w")
                self.button(row, "Open in Fixtures", lambda: self.go_to("Fixtures", [item["fixture"]]))
        if item.get("why"):
            sure = "" if item["source"] == "you" else f" Its own estimate: {item['confidence'] * 100:.0f} %."
            ttk.Label(card, text=f"{item['source']}: {item['why']}.{sure}", style="Muted.TLabel", wraplength=self.wrap - 22, justify="left").pack(anchor="w")

    def pick_item(self, item):
        self.selected = item
        self.dirty = True
        self.show_step("Find")

    def change_item(self, item, **changes):
        self.remember()
        kind = changes.get("kind")
        if kind and item["source"] in self.photo["tally"] and not item.get("renamed") and family(kind) != family(item["kind"]):
            self.photo["tally"][item["source"]]["renamed"] += 1
            item["renamed"] = True
        item.update(changes, checked=True)
        self.redraw()
        self.show_step("Find")

    def link_item(self, item, name):
        """This light in the photo is that fixture of the show. One fixture is in a photo once."""
        self.remember()
        for other in self.found:
            if name and other.get("fixture") == name:
                other.pop("fixture"), other.pop("linked", None)
        item.pop("fixture", None), item.pop("linked", None)
        if name:
            item.update(fixture=name, linked="assumed", checked=True)
        self.show_step("Find")

    def drop_item(self, item):
        self.remember()
        if item["source"] in self.photo["tally"] and not item.get("renamed"):
            self.photo["tally"][item["source"]]["removed"] += 1
        self.found.remove(item)
        self.selected = None if self.selected is item else self.selected
        self.redraw()
        self.show_step("Find")

    def take_in(self, source, items):
        """New results of one finder. What the operator checked stays; the same finder's old guesses go; doubles are left out."""
        self.remember()
        kept = [i for i in self.found if i["source"] != source or i.get("checked")]
        reach = max(self.photo["size"]) * .012
        new = []
        for item in items:
            double = any(family(k["kind"]) == family(item["kind"]) and
                         (abs(k["x"] - item["x"]) + abs(k["y"] - item["y"]) < 2 * reach
                          or (k.get("box") and item.get("box") and overlap(k["box"], item["box"]) > .5)) for k in kept)
            if not double:
                new.append({**item, "source": source})
        self.photo["items"] = (kept + new)[:studio_layout.ITEMS]
        self.photo["tally"][source] = {"found": len(items), "removed": 0, "renamed": 0}
        self.selected = None
        self.redraw()
        self.show_step("Find")
        return len(new)

    def set_mode(self, mode):
        if mode in ("lights", "pair") and self.stage is None:
            self.tell("Mark the floor corners and two heights first, under Photos.")
            return
        self.mode, self.first_sight, self.edge = mode, None, []
        self.plane = None
        self.redraw()
        self.show_step(self.step)

    def library_names(self):
        if getattr(self, "library", None) is None:
            try:
                from profile_library import load_profiles
                self.library = load_profiles()[0]
            except (OSError, ValueError):
                self.library = []
        return sorted({f"{p.get('manufacturer', '')} {p.get('model', '')}".strip() for p in self.library})

    def look_for(self, op, words, done, **settings):
        """Ask the picture process about this photo; the answer counts only if the same photo is still open."""
        photo = self.photo

        def answered(head, _body):
            if photo is not self.photo:
                return
            if "error" in head:
                self.tell(head["error"])
            else:
                done(head)
        self.tell(words)
        self.ask(op, answered, path=photo["path"], bend=photo["bend"], **settings)

    def find_spots(self):
        lowest = min((c[1] for c in self.photo["corners"]), default=None)

        def done(head):
            count = self.take_in("Bright spots", [{"kind": "light", **{k: s[k] for k in ("x", "y", "confidence", "why")}} for s in head["spots"]])
            self.tell(f"{len(head['spots'])} bright spots, {count} new. Remove what is not a light." if head["spots"] else
                      "No bright spots. The lamps must be on and face the camera; otherwise add them by hand.")
        self.look_for("spots", "Looking…", done, floor=lowest)

    def find_shapes(self):
        lowest = min((c[1] for c in self.photo["corners"]), default=None)

        def done(head):
            self.take_in("Edges and panels", [self.boxed(i["kind"], i, **({"line": i["line"]} if i.get("line") else {})) for i in head["items"]])
            self.tell(f"{len(head['items'])} edges and panels. Correct what they are, or remove them." if head["items"] else
                      "No long edges or bright panels in this photo.")
        self.look_for("shapes", "Looking for edges…", done, floor=lowest)

    def find_people(self):
        def done(head):
            whole = [p for p in head["people"] if p["kind"] == "person"]
            self.take_in("Apple Vision", [self.boxed("person", p) for p in whole])
            self.tell(f"{len(whole)} people found by Apple's Vision model. It can miss someone: look yourself.")
        self.look_for("people", "Looking for people on this Mac…", done)

    @staticmethod
    def boxed(kind, box, **more):
        return {"kind": kind, "x": (box["left"] + box["right"]) / 2, "y": (box["top"] + box["bottom"]) / 2,
                "box": [box[k] for k in ("left", "top", "right", "bottom")], "confidence": box["confidence"], "why": box.get("why", ""),
                **more}

    def find_with_claude(self):
        """Nothing is sent from here: the operator first sees the picture, what it costs, and says yes."""
        if not self.has_key():
            self.tell("Claude is not connected yet. Everything else works without it.")
            self.connect()
            return
        if self.asking:
            self.tell("Claude is still working on your last question.")
            return
        SendCheck(self)

    def send_photo(self, below, mark):
        """Called only by the Send key of SendCheck, with the picture the operator has just seen and agreed to."""
        photo = self.photo

        def done(head):
            if "error" in head:
                self.tell(head["error"] + " You can mark the lights by hand.")
                return
            self.library_names()
            items = []
            for item in head["items"]:
                match = match_library(item["model_guess"], self.library)
                items.append(self.boxed(item["kind"], item, library=match[0][1] if match else ""))
            self.answers.put(mark, "photo", photo["name"], head["model"], items)
            if photo not in self.data["photos"]:
                return                                             # removed meanwhile: the answer is kept for next time
            if photo is not self.photo:
                self.select_photo(photo)
            self.show_step("Find")
            self.take_answer(head["model"], items, mark, f"Claude named {len(items)} things.{self.last_paid}")
        self.ask_claude("photo", f"Photo {photo['name']}", "Claude is looking at the photo.", done, picture=self.picture_size(), op="see",
                        path=photo["path"], bend=photo["bend"], below=below)

    def take_answer(self, model, items, mark, words):
        self.take_in(f"Claude ({model})"[:60], items)
        self.photo["asked"] = mark
        self.tell(f"{words} Check each one: correct it, remove it, or leave it.")
        self.show_step("Find")

    def use_earlier(self, answer):
        """An answer kept on this computer for exactly this picture: free, and it works without internet."""
        try:
            items = [studio_layout.check_item(i) for i in answer["content"]]
        except (ValueError, KeyError, TypeError):
            self.answers.forget(answer["key"])
            self.tell("That earlier answer was damaged and is removed.")
            return
        self.take_answer(answer["model"], items, answer["key"], f"Your earlier answer from {time.strftime('%d %B', time.localtime(answer['at']))}, "
                         + ("as you corrected it." if answer["checked"] else "not checked yet.") + " Nothing was sent, and it cost nothing.")

    def approve_answer(self):
        """The operator says that what is marked now is right. It is kept, as corrected, for this very picture."""
        self.remember()
        for item in self.found:
            item["checked"] = True
        mark = self.photo.get("asked")
        kept = bool(mark) and self.answers.approve(mark, [dict(i) for i in self.found])
        self.tell("Everything in this photo counts as checked." + (" If you ask about the same picture again, this answer is used, free." if kept else ""))
        self.redraw()
        self.show_step("Find")

    def use_found(self):
        if self.stage is None:
            self.tell("Mark the floor corners and two heights first, under Photos.")
            return
        try:
            height = self.known_height()
        except ValueError:
            self.tell(f"The height must be a number up to {self.app.stage_dims[2]:g} m.")
            return
        self.suggest_places([i for i in self.found if i["kind"] in LIGHT_KINDS], height)

    def suggest_places(self, items, height):
        """Lights the operator chose get their own place; the others are named by order, from left to right."""
        from photo_stage import suggest_placements
        fixtures = self.app.patch.fixtures
        chosen = [i for i in items if i.get("fixture") in fixtures]
        taken = {i["fixture"] for i in chosen}
        free = [n for n in fixtures if n not in self.app.positions and n not in taken] or [n for n in fixtures if n not in taken]
        try:
            self.places = [suggest_placements(self.stage, [(i["x"], i["y"], height)], [i["fixture"]])[0] for i in chosen]
            for place in self.places:
                place.note = "You chose this light"
            self.places += suggest_placements(self.stage, [(i["x"], i["y"], height) for i in items if i not in chosen], free)
        except PhotoError as error:
            self.tell(str(error))
        left = len(items) - len(self.places)
        if left > 0:
            self.tell(f"{left} lights in the photo have no fixture left in this show.")
        self.show_step("Find")
        self.redraw()

    def use_areas(self):
        """Areas become zones and parts become stage structures, estimated, for the operator to correct."""
        if self.stage is None:
            self.tell("Mark the floor corners and two heights first, under Photos.")
            return
        self.remember()
        zones, parts, refused = 0, 0, []
        try:
            height = self.known_height()
        except ValueError:
            height = None
        for item in self.found:
            if not item.get("box"):
                continue
            left, _top, right, bottom = item["box"]
            try:
                if item["kind"] in AREA_KINDS:
                    (x0, y), (x1, _y) = self.stage.locate(left, bottom, 0), self.stage.locate(right, bottom, 0)
                    zones += self.add_zone(AREA_KINDS[item["kind"]], (x0 + x1) / 2, y, max(.6, abs(x1 - x0)))
                elif item["kind"] in PART_KINDS:
                    kind = studio_structures.FROM_PHOTO[item["kind"]]
                    self.add_part(studio_structures.from_box(self.stage, kind, item["box"], height, item.get("line")))
                    parts += 1
            except (PhotoError, ValueError) as error:
                refused.append(str(error))
        self.tell(f"{zones} zones and {parts} stage parts made, all estimated. Check them under Zones." +
                  (f" Left out: {refused[0]}" if refused else ""))
        self.redraw()

    def rename_place(self, index, name):
        """Give this place to another fixture; the two swap when the name was in use."""
        for place in self.places:
            if place.name == name:
                place.name = self.places[index].name
        self.places[index].name = name
        self.show_step("Find")

    def forget_places(self):
        self.places = []
        self.show_step(self.step)
        self.redraw()

    def accept_places(self):
        """All or nothing: the plan is put back when one place is refused."""
        app = self.app
        if not app.command_allowed("record"):
            return
        saved = dict(app.positions), dict(app.mounts)
        snapshot = self.snapshot()
        try:
            for place in self.places:
                place.accept(app)
        except ProposalError as error:
            app.positions.clear(), app.positions.update(saved[0]), app.mounts.clear(), app.mounts.update(saved[1])
            self.tell(str(error))
            return
        self.remember(snapshot)
        for place in self.places:
            self.data["places"][place.name] = {"basis": studio_structures.ESTIMATED, "error": round(place.uncertainty, 2)}
        self.mode = None
        self.tell(f"{len(self.places)} lights placed on the plan, estimated from the photo. Their addresses and aim did not change.")
        self.forget_places()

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
                                         inside, "Worked out from two photos"))
            self.tell(f"That light hangs about {z:.2f} m up; the photos agree within {error:.2f} m. Choose which light it is.")
        except PhotoError as problem:
            self.tell(str(problem))
        self.first_sight, self.mode = None, None
        self.show_step("Find")

    # ----- step 3: zones and stage parts --------------------------------------------------------------------------------
    def panel_zones(self):
        row = self.row()
        ttk.Combobox(row, textvariable=self.zone_kind, values=studio_layout.KINDS, state="readonly", width=14).pack(side="left", padx=(0, 6))
        self.button(row, "Draw zone", lambda: self.set_mode("zone"), primary=True)
        self.note("A zone tells suggestions where people are and which lights reach them. Only you know which lights do.")
        for zone in self.data["zones"]:
            card = self.card()
            row = ttk.Frame(card)
            row.pack(fill="x")
            ttk.Label(row, text=zone["name"]).pack(side="left")
            self.button(row, "✕", lambda z=zone: self.drop("zones", z), side="right")
            row = fluid_text.flow(ttk.Frame(card))
            row.pack(fill="x", pady=2)
            for label, key in (("Wide", "width"), ("Deep", "depth"), ("Face height", "height")):
                ttk.Label(row, text=label, style="Muted.TLabel").pack(side="left")
                self.number(row, zone[key], lambda e, z=zone, k=key: self.change_zone(z, k, e))
            row = ttk.Frame(card)
            row.pack(fill="x")
            chooser = ttk.Button(row, text=f"Lights: {len(zone['fixtures'])}  ▾", style="Compact.TButton", width=0)
            menu = tk.Menu(chooser, tearoff=False)
            for name in self.app.patch.fixtures:
                on = tk.BooleanVar(self.window, value=name in zone["fixtures"])
                menu.add_checkbutton(label=name, variable=on, command=lambda z=zone, n=name, v=on, b=chooser: self.zone_light(z, n, v, b))
                menu.keep = [*getattr(menu, "keep", []), on]
            chooser.configure(command=lambda b=chooser, m=menu: m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height()))
            chooser.pack(side="left", padx=(0, 6))
            self.button(row, "Nearest two", lambda z=zone: self.nearest(z))
        self.heading("Stage parts")
        row = self.row()
        ttk.Combobox(row, textvariable=self.part_kind, values=studio_structures.KINDS, state="readonly", width=14).pack(side="left", padx=(0, 6))
        self.button(row, "Add part", self.new_part)
        self.note("Trusses, LED walls, risers. Under Find, “Use areas and parts” makes them from a photo.")
        for part in self.data["structures"]:
            self.part_card(part)

    def part_card(self, part):
        card = self.card()
        row = ttk.Frame(card)
        row.pack(fill="x")
        ttk.Label(row, text=part["name"]).pack(side="left")
        self.button(row, "✕", lambda: self.drop("structures", part), side="right")
        ttk.Label(card, text=studio_structures.size_words(part), style="Muted.TLabel", wraplength=self.wrap - 22).pack(anchor="w")
        for axis, label in enumerate(("Across", "Deep", "High")):
            row = ttk.Frame(card)
            row.pack(anchor="w")
            ttk.Label(row, text=label, width=7, style="Muted.TLabel").pack(side="left")
            for end, word in (("from", "from"), ("to", "to")):
                ttk.Label(row, text=word, style="Muted.TLabel").pack(side="left")
                self.number(row, part[end][axis], lambda e, k=end, a=axis: self.change_part(part, k, a, e))
        self.check(card, "I measured this at the stage", part["basis"] == studio_structures.MEASURED, lambda on: self.set_part_basis(part, on))

    def drop(self, section, item):
        self.remember()
        self.data[section].remove(item)
        self.redraw()
        self.show_step("Zones")

    def new_part(self):
        W, D, H = self.app.stage_dims
        kind = self.part_kind.get()
        ends = {"Truss": ([.5, D * .8, H * .8], [W - .5, D * .8, H * .8]), "LED wall": ([W * .3, D - .1, H * .25], [W * .7, D, H * .85]),
                "Riser": ([W * .3, D * .6, 0], [W * .7, D * .9, .4])}.get(kind, ([W * .45, D * .8, 0], [W * .55, D * .85, H * .5]))
        self.remember()
        self.add_part({"kind": kind, "from": list(ends[0]), "to": list(ends[1]), "basis": studio_structures.ESTIMATED, "error": 1.0})
        self.redraw()
        self.show_step("Zones")

    def add_part(self, part):
        if len(self.data["structures"]) >= studio_layout.MOST["structures"]:
            raise ValueError("This show has as many stage parts as it can hold.")
        used = {p["name"].casefold() for p in self.data["structures"]}
        name = next(n for n in (part["kind"], *(f"{part['kind']} {i}" for i in range(2, 99))) if n.casefold() not in used)
        self.data["structures"].append(studio_structures.checked({**part, "name": name}, self.app.stage_dims))

    def change_part(self, part, end, axis, entry):
        try:
            ends = list(part[end])
            ends[axis] = float(entry.get().replace(",", "."))
            changed = studio_structures.checked({**part, end: ends}, self.app.stage_dims)
        except ValueError as error:
            self.tell(str(error))
            entry.delete(0, "end")
            entry.insert(0, f"{part[end][axis]:g}")
            return
        if changed != part:
            self.remember()
            part.update(changed)
            self.redraw()

    def set_part_basis(self, part, on):
        self.remember()
        part.update(basis=studio_structures.MEASURED if on else studio_structures.ESTIMATED, error=0.0 if on else max(part["error"], .1))
        self.show_step("Zones")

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

    def finish_zone(self, x, y):
        self.mode = None
        self.remember()
        if self.add_zone(self.zone_kind.get(), x, y):
            self.show_step("Zones")
            self.redraw()

    def change_zone(self, zone, key, entry):
        try:
            changed = studio_layout.check_zone({**zone, key: float(entry.get().replace(",", "."))}, self.app.stage_dims)
        except ValueError as error:
            self.tell(str(error))
            entry.delete(0, "end")
            entry.insert(0, f"{zone[key]:g}")
            return
        if changed != zone:
            self.remember()
            zone.update(changed)
            self.redraw()

    def zone_light(self, zone, name, on, button):
        self.remember()
        zone["fixtures"] = [n for n in self.app.patch.fixtures if (n in zone["fixtures"] and n != name) or (n == name and on.get())]
        button.configure(text=f"Lights: {len(zone['fixtures'])}  ▾")
        self.redraw()

    def nearest(self, zone):
        names = studio_layout.nearest_lights(zone, {n: p for n, p in self.app.positions.items() if n in self.app.patch.fixtures},
                                             self.app.stage_dims)
        if not names:
            self.tell("No lights are placed on the plan yet. Place them under Find, or tick the lights yourself.")
            return
        self.remember()
        zone["fixtures"] = names
        self.tell(f"The two lights that hang closest to {zone['name']} are ticked. Closest does not mean aimed there: check.")
        self.show_step("Zones")
        self.redraw()
