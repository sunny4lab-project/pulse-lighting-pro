"""Stage Studio, Scenes: a whole show in one go (Phase 8C). The rules are in show_designer.py; everything here plays on copies until "Add the show"."""
import dataclasses
import os
import tkinter as tk
from tkinter import filedialog, ttk

import light_roles
import scene_suggest
import show_designer as designer
from light_colour import LightColour
from stage_proposals import ProposalError

SHOW = "show"                               # its name among the studio's undo steps


class ShowSteps:
    def begin_show(self):
        self.show_open, self.show_kind, self.show_text = False, "Church service", designer.usual("Church service")
        self.show_theme, self.show_several, self.show_order = "As the part asks", False, True
        self.show_items, self.show_at, self.show_keys, self.show_song = [], None, [], None
        self.show_box, self.show_lights, self.show_words = None, False, "a bit warmer"
        self.show_before = []                                           # the versions before each change here, the last one at the end
        self.show_added, self.show_taken = [], []                       # shows that were added, and those that Undo took away

    # ----- the page -----------------------------------------------------------------------------------------------------
    def open_show(self, on):
        self.keep_text()
        self.show_open, self.chosen = on, None
        self.tell("")
        self.show_step("Scenes")

    def keep_text(self):
        try:
            if self.show_box is not None and self.show_box.winfo_exists():
                self.show_text = self.show_box.get("1.0", "end").strip()
        except tk.TclError:
            pass

    def redraw_show(self, stay=True):
        self.keep_text()
        self.show_step("Scenes", stay=stay)

    def panel_show(self):
        self.show_box = None
        row = self.row()
        self.button(row, "Back to single scenes", lambda: self.open_show(False))
        self.note("Fixed rules on this computer, not AI; works without internet. Nothing changes the running show until you add it.")
        self.heading("1. The parts of your show")
        row = self.row()
        kind = ttk.Combobox(row, values=tuple(designer.KINDS), state="readonly", width=17)
        kind.set(self.show_kind)
        kind.pack(side="left", padx=(0, 6))
        kind.bind("<<ComboboxSelected>>", lambda _e: self.take_kind(kind.get()))
        self.button(row, "Usual order", self.usual_order)
        self.panel_orders()
        self.show_box = tk.Text(self.panel, height=9, width=20, wrap="word", undo=True, relief="flat", font="TkDefaultFont", padx=8, pady=6, highlightthickness=1,
                                background=self.colour("control"), foreground=self.colour("text"), insertbackground=self.colour("text"), highlightbackground=self.colour("border"))
        self.show_box.insert("1.0", self.show_text)
        self.show_box.pack(fill="x", pady=(2, 4))
        self.note("One part on each line. You may add minutes, a tempo, and wishes after a comma: Way Maker 68 bpm, blue and purple, heads still")
        self.panel_lights()
        self.heading("3. The look")
        row = self.row()
        ttk.Label(row, text="Colours", style="Muted.TLabel").pack(side="left", padx=(0, 6))
        theme = ttk.Combobox(row, values=tuple(designer.THEMES), state="readonly", width=17)
        theme.set(self.show_theme)
        theme.pack(side="left")
        theme.bind("<<ComboboxSelected>>", lambda _e: setattr(self, "show_theme", theme.get()))
        self.check(self.panel, "Several scenes in the musical parts", self.show_several, lambda on: setattr(self, "show_several", on))
        self.button(self.row((6, 4)), "Design again" if self.show_items else "Design the show", self.design_show, primary=not self.show_items)
        if self.show_items:
            self.panel_result()
        if self.show_keys:
            self.heading("Open what you added")
            row = self.row()
            for name in ("Scenes", "Show Control"):
                self.button(row, name, lambda n=name: self.go_to(n))

    def panel_orders(self):
        import show_orders
        row, own = self.row(), show_orders.load()
        names = sorted(own, key=str.casefold)
        box = ttk.Combobox(row, values=names, state="readonly" if names else "disabled", width=17)
        box.set("My orders" if names else "No own order yet")
        box.pack(side="left", padx=(0, 6))
        box.bind("<<ComboboxSelected>>", lambda _e: self.take_order(box.get()))
        self.button(row, "Save as…", self.save_order)
        if names:
            self.button(row, "Delete…", lambda: self.delete_order(box.get()))

    def panel_lights(self):
        self.heading("2. Your lights")
        rows = light_roles.by_group(self.app)
        if not rows:
            self.note("This show has no lights yet. Patch them first.")
            return
        counts = {role: sum(len(names) for _g, names, r, _w in rows if r == role) for role in light_roles.ROLES}
        self.note(f"{counts['front']} light people, {counts['colour']} make colour and movement, {counts['alone']} are left alone.")
        self.button(self.row(), "Hide the groups" if self.show_lights else "What each group is for…", self.toggle_lights)
        if not self.show_lights:
            return
        for group, names, role, why in rows[:60]:
            card = self.card()
            ttk.Label(card, text=f"{group or 'No group'} ({len(names)})", wraplength=self.wrap - 22, justify="left").pack(anchor="w")
            box = ttk.Combobox(card, values=tuple(light_roles.WORDS.values()), state="readonly", width=20)
            box.set(light_roles.WORDS[role])
            box.pack(anchor="w", pady=(2, 0))
            box.bind("<<ComboboxSelected>>", lambda _e, g=group, b=box: self.choose_role(g, b.get()))
            if why in ("name", "protected"):
                ttk.Label(card, style="Muted.TLabel", wraplength=self.wrap - 22, justify="left",
                          text="A guess from the name of the group" if why == "name" else "Protected from the automatic, so left alone").pack(anchor="w")
        if len(rows) > 60:
            self.note(f"{len(rows) - 60} more groups are not shown. They make colour and movement, unless their name says otherwise.")
        self.note("Lights that are left alone are not in the new cues at all: they stay as they are when a cue plays.")

    def panel_result(self):
        items = self.show_items
        self.heading(f"4. {len(items)} parts, {sum(len(i.steps) for i in items)} scenes")
        for sentence in designer.facts(items, self.app):
            self.note(sentence)
        for index, item in enumerate(items):
            self.item_card(index, item)
        if self.show_before:
            self.button(self.row(), "Undo this change", self.step_back)
        self.heading("Change all scenes")
        words = tk.StringVar(self.window, value=self.show_words)
        entry = ttk.Entry(self.panel, textvariable=words)
        entry.words = words
        entry.pack(fill="x", pady=(0, 4))
        entry.bind("<Return>", lambda _e: self.change_show(words.get()))
        self.button(self.row(), "Change all", lambda: self.change_show(words.get()))
        self.heading("5. Add it to your show")
        deck = getattr(self.app, "music", None)
        if deck is not None and not deck.settings["order"]:
            self.check(self.panel, "Make it the order of service too", self.show_order, lambda on: setattr(self, "show_order", on))
        elif deck is not None:
            self.note("This show already has an order of service. It is left as it is.")
        self.button(self.row(), "Add the show as cues", self.add_show, primary=True)
        self.note("Goes into empty banks; no cue you have is changed. Every part waits for GO. Undo takes it all away.")

    def item_card(self, index, item):
        scene, card, opened = item.steps[0][0], self.card(), self.show_at == index
        head = ttk.Frame(card)
        head.pack(fill="x")
        colours = scene.recipe["colours"] or []
        swatch = tk.Canvas(head, width=44, height=22, highlightthickness=0, background=self.colour("panel"))
        for i, colour in enumerate(colours):
            swatch.create_oval(2 + 20 * i, 2, 20 + 20 * i, 20, fill=LightColour(colour), outline="")
        swatch.pack(side="left", padx=(0, 6))
        ttk.Label(head, text=item.name, wraplength=self.wrap - 90, justify="left").pack(side="left")
        front = scene.recipe.get("front")
        words = (f"people {front['intensity']:g} % · rest " if front else "") + ("kept" if scene.look["intensity"] is None else f"{scene.look['intensity']:g} %")
        ttk.Label(card, style="Muted.TLabel", wraplength=self.wrap - 22, justify="left",
                  text=f"{words} · fade {scene.look['fade']:g} s · {scene_suggest.MOVEMENT_WORDS[scene.recipe['movement']].lower()}"
                       + (f" · {len(item.steps)} scenes" if len(item.steps) > 1 else "") + (f" · {item.bpm} bpm" if item.bpm else "")).pack(anchor="w")
        if item.guess:
            ttk.Label(card, style="Muted.TLabel", wraplength=self.wrap - 22, justify="left", text=f"{item.part}? {item.guess[0].upper()}{item.guess[1:]}.").pack(anchor="w")
        row = ttk.Frame(card)
        row.pack(anchor="w", pady=(4, 0))
        playing = self.panes[0].scene is scene
        self.button(row, "Playing" if playing else "Play here", lambda: self.play(scene), on=playing)
        self.button(row, "Close" if opened else "Open", lambda: self.open_item(None if opened else index))
        if not opened:
            return
        ttk.Label(card, style="Muted.TLabel", text=". ".join(scene.reasons), wraplength=self.wrap - 22, justify="left").pack(anchor="w", pady=(4, 0))
        row = ttk.Frame(card)
        row.pack(anchor="w", pady=(4, 0))
        part = ttk.Combobox(row, values=tuple(sorted(scene_suggest.PARTS)), state="readonly", width=18)
        part.set(item.part)
        part.pack(side="left", padx=(0, 6))
        part.bind("<<ComboboxSelected>>", lambda _e: self.other_kind(index, part.get()))
        self.button(row, "Another version", lambda: self.another_version(index))
        self.button(row, "Remove", lambda: self.drop_part(index))
        row = ttk.Frame(card)
        row.pack(anchor="w")
        self.button(row, "Reading a song…" if self.show_song else "Follow a song file…", lambda: self.pick_song(index))
        if item.song:
            ttk.Label(card, style="Muted.TLabel", wraplength=self.wrap - 22, justify="left",
                      text=f"Times from {item.song}. They fit when GO is pressed as the song begins; by ear, check them with the band.").pack(anchor="w")
        if len(item.steps) > 1:
            for step in item.steps:
                row = ttk.Frame(card)
                row.pack(fill="x")
                shown = step[0]
                self.button(row, shown.look["name"].split(": ")[-1], lambda s=shown: self.play(s), on=self.panes[0].scene is shown)
                last = step is item.steps[-1]
                ttk.Label(row, style="Muted.TLabel", text=f"{shown.look['intensity']:g} % · " + ("waits for GO" if last else f"stands {step[1]:g} s")).pack(side="left")
        else:
            row = ttk.Frame(card)
            row.pack(anchor="w")
            self.button(row, "Close settings" if self.chosen is scene else "Settings…", lambda: self.choose_scene(scene))
        if self.chosen is scene:
            self.editor(card, scene)

    # ----- what the keys do -----------------------------------------------------------------------------------------------
    def take_kind(self, kind):
        """Another kind of show: its usual order comes in only when the text is still an untouched usual order."""
        self.keep_text()
        untouched = self.show_text.strip() in ("", *(designer.usual(k) for k in designer.KINDS))
        self.show_kind = kind
        if untouched:
            self.show_text = designer.usual(kind)
        self.show_box = None
        self.show_step("Scenes")

    def usual_order(self):
        self.show_box, self.show_text = None, designer.usual(self.show_kind)
        self.show_step("Scenes")

    def toggle_lights(self):
        self.show_lights = not self.show_lights
        self.redraw_show()

    def choose_role(self, group, words):
        self.remember()
        self.data["roles"][group] = next(role for role, w in light_roles.WORDS.items() if w == words)
        self.tell("Kept with this show." + (" Press “Design again” to use it." if self.show_items else ""))
        self.redraw_show()

    def show_design(self, make, said=""):
        """Run something that gives new items; its refusal is shown in words and changes nothing."""
        try:
            items = make(scene_suggest.rig_of(self.app))
        except (ProposalError, ValueError) as error:
            self.tell(str(error))
            return False
        self.remember_items()
        self.show_items, self.chosen, self.show_keys = items, None, []
        self.tell(said)
        return True

    def design_show(self):
        self.keep_text()
        if not self.app.patch.fixtures:
            self.tell("This show has no lights yet. Patch them first.")
            return
        self.show_at = None
        self.end_song()
        if self.show_design(lambda rig: designer.design(designer.read(self.show_text, self.show_kind), rig, self.show_theme, self.show_several),
                            "Play each part, open it to change it, then add the show."):
            self.source, self.running = "The suggestions", None
            self.panes[0].play(self.app.patch, self.show_items[0].steps[0][0])
        self.redraw_show()

    def remember_items(self):
        if self.show_items:
            self.show_before = [*self.show_before[-19:], [dataclasses.replace(i, steps=[list(s) for s in i.steps]) for i in self.show_items]]

    def step_back(self):
        """The designed show as it was before the last change here. Cues that were added are the console's own undo."""
        if self.show_before:
            self.show_items, self.chosen, self.show_keys = self.show_before.pop(), None, []
            if self.show_at is not None and self.show_at >= len(self.show_items):
                self.show_at = None
            self.panes[0].play(self.app.patch, self.show_items[self.show_at or 0].steps[0][0])
            self.tell("As it was before.")
            self.redraw_show()

    def another_version(self, index):
        had = self.show_items[index].song
        if self.show_design(lambda rig: designer.another(self.show_items, index, rig, self.show_theme, self.show_several),
                            "Another version of this part." + (" The times of the song are gone; read it again if you want them." if had else "")):
            self.panes[0].play(self.app.patch, self.show_items[index].steps[0][0])
        self.redraw_show()

    # ----- own orders ------------------------------------------------------------------------------------------------------
    def save_order(self):
        import show_orders
        from tkinter import simpledialog
        self.keep_text()
        name = simpledialog.askstring("Save this order", "Name of the order", parent=self.window)
        if not name:
            return
        try:
            self.tell(f"Saved on this computer as {show_orders.save(name, {'kind': self.show_kind, 'text': self.show_text, 'theme': self.show_theme, 'several': self.show_several})}.")
        except (ProposalError, ValueError, OSError) as error:
            self.tell(str(error))
        self.redraw_show()

    def take_order(self, name):
        import show_orders
        entry = show_orders.load().get(name)
        if entry is None:
            return
        self.show_box, self.show_kind, self.show_text = None, entry["kind"], entry["text"]
        self.show_theme, self.show_several = entry["theme"], entry["several"]
        self.show_step("Scenes")
        self.tell(f"{name}. Press “Design" + (" again" if self.show_items else " the show") + "” to use it.")

    def delete_order(self, name):
        import show_orders
        from tkinter import messagebox
        if name in show_orders.load() and messagebox.askyesno("Delete this order?", f"{name} is deleted from this computer. Shows and cues stay as they are.", parent=self.window):
            try:
                show_orders.delete(name)
            except OSError as error:
                self.tell(str(error))
            self.redraw_show()
        elif name not in show_orders.load():
            self.tell("Choose one of your orders first.")

    def open_item(self, index):
        self.show_at, self.chosen = index, None
        if index is not None:
            self.panes[0].play(self.app.patch, self.show_items[index].steps[0][0])
        self.redraw_show()

    def other_kind(self, index, part):
        def make(rig):
            items = list(self.show_items)
            item = designer.Item(items[index].name, part, items[index].minutes, items[index].bpm, items[index].wish)
            items[index] = designer.design([item], rig, self.show_theme, self.show_several)[0]
            return items
        if self.show_design(make):
            self.panes[0].play(self.app.patch, self.show_items[index].steps[0][0])
        self.redraw_show()

    def drop_part(self, index):
        if len(self.show_items) > 1:
            self.remember_items()
            self.show_items, self.show_at, self.chosen = [i for n, i in enumerate(self.show_items) if n != index], None, None
            self.redraw_show()

    def change_show(self, words):
        self.show_words = words
        self.show_design(lambda rig: designer.change_all(self.show_items, words, rig), "All scenes changed.")
        self.redraw_show()

    # ----- a song as a reference -------------------------------------------------------------------------------------------
    def pick_song(self, index):
        if self.show_song:
            self.tell("A song is being read already.")
            return
        path = filedialog.askopenfilename(parent=self.window, title="A song on this computer", filetypes=[("Songs", "*.wav *.mp3 *.m4a *.aif *.aiff"), ("All files", "*.*")])
        if path:
            self.read_song(index, path)

    def read_song(self, index, path):
        """In a process of its own, so that neither the pictures nor the output wait for it. The file stays on this computer."""
        import studio_worker
        self.end_song()
        worker = studio_worker.Worker()
        self.show_song = {"item": self.show_items[index], "name": os.path.basename(path)[:60], "worker": worker}
        worker.ask("song", self.song_read, path=path)
        self.tell("Listening to the song, faster than it plays. It is not sent anywhere.")
        self.redraw_show()

    def tick_song(self):
        if self.show_song:
            self.show_song["worker"].poll()

    def song_read(self, head, _body):
        job, heard = self.show_song, head.get("heard")
        self.end_song()
        if job is None:
            return
        index = next((n for n, item in enumerate(self.show_items) if item is job["item"]), None)
        if heard is None:
            self.tell(head.get("error") or "This file could not be read as a song.")
        elif index is None:
            self.tell("The song is not used, because the show was changed meanwhile.")
        else:
            def make(rig):
                items = list(self.show_items)
                items[index] = designer.to_song(items[index], heard, rig, job["name"])
                return items
            found = sum(m["what"] in ("Build-up", "Peak") for m in heard["moments"])
            self.show_design(make, f"{heard['seconds'] / 60:.1f} minutes, " + (f"{heard['bpm']} beats a minute, " if heard["bpm"] else "no steady tempo found, ")
                             + (f"{found} moments where it grows or peaks." if found else "no clear peak found, so there is only a beginning and an end."))
        if self.step == "Scenes" and self.show_open:
            self.redraw_show()

    def end_song(self):
        job, self.show_song = self.show_song, None
        if job:
            job["worker"].close()

    # ----- into the show ---------------------------------------------------------------------------------------------------
    def add_show(self):
        try:
            if not self.app.command_allowed("record"):
                return
            keys, ordered = designer.accept_show(self.app, self.show_items, order=self.show_order)
        except (ProposalError, ValueError) as error:
            self.tell(str(error))
            return
        self.show_keys = keys
        self.show_added.append((list(self.show_items), keys, ordered))
        self.show_taken.clear()
        self.recorded(SHOW)
        first, last = keys[0][0], keys[-1][-1]
        self.tell(f"{sum(map(len, keys))} cues added, {first[0]}.{first[1] + 1} to {last[0]}.{last[1] + 1}" + (", and the order of service is set" if ordered else "")
                  + ". Look at them on the stage before a service. Undo takes them all away.")
        self.redraw_show()

    def show_undone(self, what, back):
        """The cues came or went with the console's own undo; the order of service has none, so it goes with them here."""
        here, there = (self.show_added, self.show_taken) if back else (self.show_taken, self.show_added)
        if what != SHOW or not here:
            return
        there.append(here.pop())
        items, keys, ordered = there[-1]
        if back:
            self.show_keys = []
        if ordered and back:
            designer.forget_order(self.app, items, keys)
        elif ordered and not self.app.music.settings["order"]:
            designer.set_order(self.app, items, keys)
