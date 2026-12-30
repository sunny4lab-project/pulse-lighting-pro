"""Stage Studio, the steps about light: Scenes, Check, View (Phase 6). Part of the window in stage_studio.py."""
import tkinter as tk
from tkinter import colorchooser, simpledialog, ttk

import fixture_pixels
import scene_assistant
import scene_review
import scene_sequences
import scene_suggest
import stage_render
import studio_layout
import studio_structures
from light_colour import LightColour
from stage_proposals import ProposalError, accept, accept_sequence, to_effect_library, to_palettes, to_programmer
from studio_players import CuePlayer, LivePlayer

VIEWPOINTS = (("Front", (0, 12), 1.0), ("Left side", (62, 14), 1.0), ("Right side", (-62, 14), 1.0), ("Rear", (180, 14), 1.0),
              ("Elevated", (0, 55), 1.0), ("Balcony", (18, 30), 1.0))
SUGGESTIONS, NOW = "The suggestions", "What the console shows now"
# Pages of the console a scene or a light can be opened in: (word on the button, page, name in the side bar)
PAGES = {"Programmer": ("Enterprise programmer", "Programmer"), "Fixtures": ("Fixtures", "Fixtures"), "Scenes": ("Scenes and Cues", "Scenes"),
         "Effects": ("Effects Engine", "Effects"), "Timeline": ("Timeline", "Timeline"),
         "Visualizer": ("Enterprise programmer", "Visualizer"), "Show Control": ("Show Control", "Show Control")}
WEIGHT = {"warn": "Check", "note": "Note", "good": "Good"}


class SceneSteps:
    # ----- step 4: scenes -----------------------------------------------------------------------------------------------
    def panel_scenes(self):
        if self.show_open:
            return self.panel_show()
        row = self.row()
        ttk.Label(row, text="Show", style="Muted.TLabel").pack(side="left", padx=(0, 6))
        cues = {self.cue_words(key): key for key in sorted(self.app.cues)}
        source = ttk.Combobox(row, values=(SUGGESTIONS, NOW, *cues), state="readonly", width=26)
        source.set(self.source if self.source in (SUGGESTIONS, NOW, *cues) else SUGGESTIONS)
        source.pack(side="left")
        source.bind("<<ComboboxSelected>>", lambda _e: self.look_at(source.get(), cues.get(source.get())))
        if self.design == "By hand":
            row = self.row((6, 0))
            self.button(row, "New scene", self.blank_scene, primary=True)
            self.button(row, "Stop comparing" if self.compare else "Compare two", self.toggle_compare)
            self.note("Starts from a plain, warm scene. Open Edit to set colours, brightness and movement. Nothing changes the running show.")
        else:
            row = self.row((6, 0))
            ttk.Combobox(row, textvariable=self.part, values=tuple(scene_suggest.PARTS), state="readonly", width=17).pack(side="left", padx=(0, 6))
            self.button(row, "Three scenes", self.generate)
            entry = ttk.Entry(self.panel, textvariable=self.brief)
            entry.pack(fill="x", pady=(6, 4))
            entry.bind("<Return>", lambda _e: self.suggest())
            row = self.row()
            online = self.design == "With Claude"
            if online:
                self.button(row, f"Ask Claude ({self.price_words('scenes')})", self.suggest_with_claude, primary=True)
            self.button(row, "Suggest (free)", self.suggest, primary=not online)
            self.button(row, "Stop comparing" if self.compare else "Compare two", self.toggle_compare)
            self.note("Suggest uses fixed word rules on this computer, not AI, and works without internet. "
                      + ("Claude gets your sentence and what kinds of lights there are: no names, no photo. " + self.service_words() + " " if online else "")
                      + "Neither changes the running show.")
        self.heading("A whole show")
        self.button(self.row(), "Design a whole show…", lambda: self.open_show(True))
        earlier = self.answers.all("scenes", True)[:8]
        if earlier:
            self.heading("Earlier answers you used (free, no internet)")
            for answer in earlier:
                row = self.plain_row()
                self.button(row, answer["title"][:34] or "Scenes", lambda a=answer: self.open_answer(a))
                self.button(row, "✕", lambda a=answer: (self.answers.forget(a["key"]), self.show_step("Scenes")), side="right")
        for scene in self.scenes:
            self.scene_card(scene)
        if self.steps:
            self.sequence_card()
        if self.added:
            self.heading("Open what you added")
            row = self.row()
            for name in ("Scenes", "Effects", "Timeline"):
                self.button(row, name, lambda n=name: self.go_to(n))
            row = self.row()
            for name in ("Programmer", "Visualizer"):
                self.button(row, name, lambda n=name: self.go_to(n))
        if self.data["scenes"]:
            self.heading("Kept scenes")
            for kept in self.data["scenes"]:
                row = self.plain_row((0, 2))
                self.button(row, kept["recipe"]["name"][:26], lambda k=kept: self.open_kept(k))
                self.button(row, "✕", lambda k=kept: (self.remember(), self.data["scenes"].remove(k), self.show_step("Scenes")), side="right")

    def cue_words(self, key):
        return f"Cue {key[0]}.{key[1] + 1} {self.app.cue_names.get(key, '')}".strip()[:32]

    def look_at(self, words, key):
        """Show a suggestion, the console as it is, or a stored cue. Looking never changes any of them."""
        self.source, pane = words, self.panes[0]
        self.compare = False
        if words == NOW:
            pane.show(LivePlayer(self.app))
            self.tell("The picture follows the console. Nothing here changes it.")
        elif key in self.app.cues:
            pane.show(CuePlayer(self.app, key))
            self.tell(f"Playing a copy of {words}. The cue itself does not change.")
        elif self.scenes:
            pane.play(self.app.patch, self.scenes[0])
        self.redraw()
        self.show_step("Scenes")

    def scene_card(self, scene):
        look, card = scene.look, self.card()
        head = ttk.Frame(card)
        head.pack(fill="x")
        swatch = tk.Canvas(head, width=44, height=22, highlightthickness=0, background=self.colour("panel"))
        for i, colour in enumerate(scene.recipe["colours"] or []):
            swatch.create_oval(2 + 20 * i, 2, 20 + 20 * i, 20, fill=LightColour(colour), outline="")
        swatch.pack(side="left", padx=(0, 6))
        ttk.Label(head, text=look["name"]).pack(side="left")
        level = "brightness kept" if look["intensity"] is None else f"{look['intensity']:g} %"
        effects = scene_suggest.MOVEMENT_WORDS[scene.recipe["movement"]].lower()
        ttk.Label(card, style="Muted.TLabel", text=f"{level} · fade {look['fade']:g} s · {effects} · {self.made_by(scene)}").pack(anchor="w")
        ttk.Label(card, style="Muted.TLabel", text="Purpose: " + ". ".join(scene.reasons), wraplength=self.wrap - 22, justify="left").pack(anchor="w")
        row = ttk.Frame(card)
        row.pack(anchor="w", pady=(4, 0))
        if self.compare:
            for side, pane in zip(("Left", "Right"), self.panes):
                self.button(row, side, lambda s=scene, p=pane: self.play(s, p), on=pane.scene is scene)
        else:
            self.button(row, "Playing" if self.panes[0].scene is scene else "Play here", lambda: self.play(scene), on=self.panes[0].scene is scene)
        self.button(row, "Close" if self.chosen is scene else "Edit", lambda: self.choose_scene(scene))
        if not self.compare:
            self.button(row, "Add as cue", lambda: self.add(scene))
        if self.chosen is scene:
            self.editor(card, scene)

    @staticmethod
    def made_by(scene):
        return "word rules, not AI" if scene.source == "rules" else "made by you" if scene.source == "you" else f"AI: {scene.source}"

    def editor(self, card, scene):
        recipe = scene.recipe
        for start, words in ((0, ("Colours", "Movement")), (2, ("Brightness",))):
            row = ttk.Frame(card)
            row.pack(anchor="w", pady=(4 if not start else 0, 0))
            if not start:
                ttk.Label(row, text="Only new", style="Muted.TLabel").pack(side="left", padx=(0, 6))
            for aspect in words:
                self.button(row, aspect, lambda a=aspect: self.again(scene, a))
        words = ttk.Entry(card, textvariable=self.change_words)
        words.pack(fill="x", pady=(4, 2))
        words.bind("<Return>", lambda _e: self.change_in_words(scene))
        row = ttk.Frame(card)
        row.pack(anchor="w")
        self.button(row, "Change", lambda: self.change_in_words(scene))
        if self.design == "With Claude":
            self.button(row, "Ask Claude to change", lambda: self.suggest_with_claude(scene))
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
        for key, label in (("symmetry", "Symmetrical"), ("breathing", "Breathing")):
            self.check(card, label, recipe[key], lambda on, k=key: self.change(scene, **{k: on}))
        row = ttk.Frame(card)
        row.pack(anchor="w")
        for index in range(2):
            self.button(row, f"Colour {index + 1}…", lambda i=index: self.pick_colour(scene, i))
        self.button(row, "Keep", lambda: self.keep(scene))
        row = ttk.Frame(card)
        row.pack(anchor="w")
        self.button(row, "Make a sequence", lambda: self.make_sequence(scene))
        self.button(row, "To Programmer", lambda: self.hand_over(scene))
        row = ttk.Frame(card)
        row.pack(anchor="w")
        self.button(row, "Save colours as palettes", lambda: self.save_palettes(scene))
        if scene.effects:
            self.button(row, "Save effects", lambda: self.save_effects(scene))

    def blank_scene(self):
        """By hand: one plain scene to edit. No rule and no model takes part."""
        used = {s.look["name"] for s in self.scenes}
        name = next(n for n in (f"My scene {i}" for i in range(1, 99)) if n not in used)
        recipe = {"name": name, "colours": ["#ffd2a0", "#ffd2a0"], "intensity": 60.0, "fade": 3.0}
        scene = scene_suggest.cook(recipe, scene_suggest.rig_of(self.app), ["Made by you"], "you")
        self.show_suggestions([scene, *self.scenes[:5]])
        self.choose_scene(scene)

    def show_suggestions(self, scenes):
        self.scene_mark = None
        self.scenes, self.chosen, self.steps, self.running = scenes, None, [], None
        self.source, self.added = SUGGESTIONS, False
        self.panes[0].play(self.app.patch, scenes[0])
        self.panes[1].play(self.app.patch, scenes[min(1, len(scenes) - 1)])
        self.show_step("Scenes")

    def suggest(self, said=""):
        try:
            scenes = scene_assistant.by_rules(self.brief.get(), scene_suggest.rig_of(self.app))
        except ValueError as error:
            self.tell(f"{said} {error}".strip())
            return
        self.tell(said)
        self.show_suggestions(scenes)

    def generate(self):
        self.tell("")
        self.show_suggestions(scene_suggest.generate(self.part.get(), scene_suggest.rig_of(self.app)))

    def rig_words(self):
        """What an AI model is told of the rig: kinds and numbers, never names or addresses."""
        known = scene_review.facts(self)
        count = lambda key: sum(bool(f[key]) for f in known.values())
        rig = scene_suggest.rig_of(self.app)
        return (f"{len(known)} lights: {count('colour')} mix colours, {count('white')} have a white lamp too, {count('moves')} can move "
                f"({count('calibrated')} calibrated). Movement must stay gentle" + (" because limits are not proven" if rig["unproven"] else "")
                + f". Stage {self.app.stage_dims[0]:g} by {self.app.stage_dims[1]:g} metres. The service is filmed.")

    def suggest_with_claude(self, scene=None, only=None):
        """Three scenes from Claude, or three versions of ``scene``. Without an answer the word rules step in, and say so."""
        import ai_answers
        import studio_ai
        if self.asking:
            self.tell("Claude is still working on your last question.")
            return
        rig = scene_suggest.rig_of(self.app)
        request = (self.change_words.get() if scene else self.brief.get()).strip() or "Something different"
        zones = [z for z, lights in rig["zones"].items() if lights]
        question = studio_ai.scene_question(request, zones, [len(g) for g in rig["groups"].values()], self.rig_words(),
                                            scene.recipe if scene else None, only)
        mark = ai_answers.fingerprint(studio_ai.MODEL, studio_ai.QUESTIONS, "scenes", question)
        kept = self.answers.get(mark)
        if kept and kept["checked"] and self.asked_again != mark:
            self.asked_again = mark                              # the same question once more means: something new, please
            self.open_answer(kept)
            self.tell("You asked this before and used the answer, so here it is again, free. Ask once more for new ideas.")
            return

        def done(head):
            if "error" in head:
                if scene is None:
                    self.suggest(f"{head['error']} These scenes are from the word rules, not from AI.")
                else:
                    self.tell(head["error"])
                return
            answers = []
            for recipe, why in head["recipes"]:
                if only:                                        # whatever the model answered, the rest stays as it was
                    sides = {"Colours": ("colours", "grouping"), "Movement": ("movement", "colour_motion", "breathing"),
                             "Brightness": ("intensity",)}[only]
                    recipe = {**scene.recipe, **{k: recipe[k] for k in sides}, "name": recipe["name"]}
                elif scene:
                    recipe = {**recipe, "part": scene.recipe["part"], "position": scene.recipe["position"], "keep": scene.recipe["keep"]}
                answers.append([recipe, why])
            self.answers.put(mark, "scenes", request, head["model"], answers)
            if self.from_answers(answers, head["model"], mark):
                self.tell(f"Claude made {len(self.scenes)} scenes.{self.last_paid} {self.message_text.get()}".strip())
        if not self.ask_claude("scenes", f"Scenes: {request}", "Claude is thinking about your request.", done, question=question, zones=zones) \
                and scene is None and self.has_key() and not self.asking:
            self.suggest(self.message_text.get() + " These scenes are from the word rules, not from AI.")      # the limit is reached

    def from_answers(self, answers, model, mark):
        """Show the recipes of an answer, new or kept: both pass the same safety checks."""
        rig, scenes, refused = scene_suggest.rig_of(self.app), [], 0
        for recipe, why in answers:
            try:
                scenes.append(scene_suggest.cook(recipe, rig, [str(why)], model))
            except (ProposalError, TypeError, ValueError, KeyError):
                refused += 1
        if not scenes:
            self.suggest("None of the AI model's answers passed the safety checks. These scenes are from the word rules, not from AI.")
            return False
        self.tell(f"{refused} suggestions did not pass the safety checks and were left out." if refused else "")
        self.show_suggestions(scenes)
        self.scene_mark = mark
        return True

    def open_answer(self, answer):
        """Scenes Claude made earlier, from this computer: free, and without internet."""
        pairs = [p for p in answer["content"] if isinstance(p, (list, tuple)) and len(p) == 2]
        if self.from_answers(pairs, answer["model"], answer["key"]):
            self.tell("From an earlier answer. Nothing was sent, and it cost nothing.")

    def used(self, scene):
        """The operator took a scene of an answer into the show: that approves the answer for next time."""
        if self.scene_mark and scene.source not in ("rules", "you"):
            self.answers.approve(self.scene_mark)

    def toggle_compare(self):
        self.compare = not self.compare
        if self.compare and self.scenes:
            for pane, scene in zip(self.panes, (self.scenes * 2)[:2]):
                if pane.scene not in self.scenes:
                    pane.play(self.app.patch, scene)
        self.redraw()
        self.show_step("Scenes")

    def play(self, scene, pane=None):
        self.source, self.running = SUGGESTIONS, None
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

    def replace(self, scene, new):
        if scene in self.scenes:
            self.scenes[self.scenes.index(scene)] = new
        for item in self.show_items:
            for step in item.steps:
                if step[0] is scene:
                    step[0] = new
        for pane in self.panes:
            if pane.scene is scene:
                pane.play(self.app.patch, new)
        if self.chosen is scene:
            self.chosen = new
        self.show_step("Scenes")
        return new

    def change(self, scene, **changes):
        try:
            return self.replace(scene, scene_suggest.edit(scene, scene_suggest.rig_of(self.app), **changes))
        except ProposalError as error:
            self.tell(str(error))
            return scene

    def again(self, scene, aspect):
        """Make one side of a scene again; everything else stays."""
        turn = self.turns[aspect] = self.turns.get(aspect, -1) + 1
        try:
            return self.replace(scene, scene_sequences.vary(scene, scene_suggest.rig_of(self.app), aspect, turn))
        except ProposalError as error:
            self.tell(str(error))
            return scene

    def change_in_words(self, scene):
        try:
            new = scene_sequences.adjust(scene, self.change_words.get(), scene_suggest.rig_of(self.app))
        except ProposalError as error:
            self.tell(str(error))
            return scene
        self.tell(new.reasons[-1] + ".")
        return self.replace(scene, new)

    def keep(self, scene):
        """Save the scene's settings in the show as a preset to start from again."""
        if len(self.data["scenes"]) >= studio_layout.MOST["scenes"]:
            self.tell("This show has as many kept scenes as it can hold.")
            return
        self.remember()
        self.used(scene)
        self.data["scenes"].append(studio_layout.check_kept({"recipe": scene.recipe, "why": scene.reasons, "source": scene.source}))
        self.tell(f"{scene.look['name']} is kept with this show, below the suggestions.")
        self.show_step("Scenes")

    def open_kept(self, kept):
        try:
            scene = scene_suggest.cook(kept["recipe"], scene_suggest.rig_of(self.app), kept["why"], kept["source"])
        except ProposalError as error:
            self.tell(str(error))
            return
        self.show_suggestions([scene, *self.scenes[:2]])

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
        self.recorded("cue")
        self.used(scene)
        self.tell(f"{scene.look['name']} is now cue {key[0]}.{key[1] + 1}. Look at it on the stage before a service. Edit it like "
                  "any other cue; Undo takes it away.")
        self.show_step("Scenes")

    def save_palettes(self, scene):
        """The scene's colours and brightness as ordinary palettes of the show, for Scenes and Live > Presets."""
        if not self.app.command_allowed("record"):
            return
        before = self.snapshot()
        try:
            names = to_palettes(self.app, scene)
        except ProposalError as error:
            self.tell(str(error))
            return
        self.remember(before)
        self.used(scene)
        self.tell(f"Saved as {' and '.join(names)}. You find them under Scenes, Palettes, and under Live, Presets.")
        self.show_step("Scenes")

    def save_effects(self, scene):
        """The scene's effects in the effect library of this computer, to use on any lights."""
        if not self.app.command_allowed("record"):
            return
        try:
            names = to_effect_library(self.app, scene)
        except (ProposalError, ValueError, OSError) as error:
            self.tell(str(error))
            return
        self.used(scene)
        self.tell(f"Saved in the effect library: {', '.join(names)}. You find them under Effects.")

    def hand_over(self, scene):
        try:
            to_programmer(self.app, scene)
        except ProposalError as error:
            self.tell(str(error))
            return
        self.recorded("Programmer")
        self.used(scene)
        self.tell(f"{scene.look['name']} is in the Programmer now, with its effects. Nothing is sent while output is off. Undo takes it back.")
        self.show_step("Scenes")

    # ----- sequences ----------------------------------------------------------------------------------------------------
    def make_sequence(self, scene):
        try:
            self.steps = [list(step) for step in scene_sequences.sequence(scene, scene_suggest.rig_of(self.app))]
        except ProposalError as error:
            self.tell(str(error))
            return
        self.chosen, self.running = None, None
        self.tell(f"{len(self.steps)} steps, made by fixed rules from {scene.look['name']}. Play them, set the times, then add them as cues.")
        self.show_step("Scenes")

    def sequence_card(self):
        self.heading("Sequence")
        card = self.card()
        for index, step in enumerate(self.steps):
            scene, seconds = step
            row = ttk.Frame(card)
            row.pack(fill="x")
            self.button(row, scene.look["name"].split(": ")[-1], lambda s=scene: self.play(s), on=self.panes[0].scene is scene)
            ttk.Label(row, text=f"{scene.look['intensity']:g} % · stands", style="Muted.TLabel").pack(side="left")
            self.number(row, seconds, lambda e, s=step: self.set_seconds(s, e))
            ttk.Label(row, text="s", style="Muted.TLabel").pack(side="left")
            if len(self.steps) > 1:
                self.button(row, "✕", lambda i=index: (self.steps.pop(i), self.show_step("Scenes")), side="right")
        self.check(card, "Each step starts the next by itself", self.follow, lambda on: setattr(self, "follow", on))
        self.check(card, "Put it at the end of the Timeline too", self.on_timeline, lambda on: setattr(self, "on_timeline", on))
        row = ttk.Frame(card)
        row.pack(anchor="w", pady=(4, 0))
        self.button(row, "Stop" if self.running else "Play all here", self.play_sequence)
        self.button(row, "Add as cues", self.add_sequence, primary=True)
        self.button(row, "Close", lambda: (setattr(self, "steps", []), setattr(self, "running", None), self.show_step("Scenes")))

    def set_seconds(self, step, entry):
        try:
            value = float(entry.get().replace(",", "."))
            if not 0 <= value <= 3600:
                raise ValueError
            step[1] = value
        except ValueError:
            self.tell("A step stands for 0 to 3600 seconds")
            entry.delete(0, "end")
            entry.insert(0, f"{step[1]:g}")

    def play_sequence(self):
        import time
        self.running = None if self.running else (0, time.monotonic())
        if self.running:
            self.panes[0].play(self.app.patch, self.steps[0][0])
        self.show_step("Scenes")

    def advance_sequence(self, now):
        """Called by the timer: the next step when this one has stood its time (fades are not drawn)."""
        if not self.running or not self.steps:
            return
        index, since = self.running
        if index >= len(self.steps) or now - since < self.steps[index][1] + self.steps[index][0].look["fade"]:
            return
        self.running = (index + 1, now) if index + 1 < len(self.steps) else None
        if self.running:
            self.panes[0].play(self.app.patch, self.steps[index + 1][0])
        if self.step == "Scenes":
            self.show_step("Scenes", stay=True)

    def add_sequence(self):
        try:
            if not self.app.command_allowed("record"):
                return
            keys = accept_sequence(self.app, [tuple(s) for s in self.steps], follow=self.follow, timeline=self.on_timeline)
        except (ProposalError, ValueError) as error:
            self.tell(str(error))
            return
        self.recorded("sequence")
        self.used(self.steps[0][0])
        self.tell(f"{len(keys)} cues added as {keys[0][0]}.1 to {keys[-1][0]}.{keys[-1][1] + 1}" + (" and to the Timeline" if self.on_timeline else "")
                  + ". Look at them on the stage before a service. Undo takes them all away.")
        self.show_step("Scenes")

    # ----- step 5: check ------------------------------------------------------------------------------------------------
    def panel_check(self):
        scene = self.panes[0].scene
        self.heading("This scene on this stage")
        if scene is None:
            self.note("Play a suggested scene first, under Scenes.")
        else:
            self.note(f"{scene.look['name']}. Worked out by fixed arithmetic, not AI. Brightness is only compared, not measured.")
            for weight, sentence in self.review(scene):
                row = self.plain_row((0, 2))
                ttk.Label(row, text=WEIGHT[weight], width=6, style="Muted.TLabel" if weight != "warn" else "TLabel").pack(side="left", anchor="n")
                ttk.Label(row, text=sentence + ".", wraplength=self.wrap - 70, justify="left").pack(side="left", anchor="w")
        self.check(self.panel, "Show how much light lands where", self.cover, self.set_cover)
        if self.cover:
            self.note("Dark blue: hardly any. Green: a good wash. Yellow: bright. Red and white: strongest. Where a head's aim is not "
                      "known, the picture shows a guess.")
        self.heading("What is known, and how")
        data, dims = self.data, self.app.stage_dims
        self.note(f"Stage {dims[0]:g} x {dims[1]:g} x {dims[2]:g} m: " + ("measured by you." if data["sizes"] == studio_structures.MEASURED
                                                                         else "an estimate until you tick “I measured these sizes”."))
        fixtures = self.app.patch.fixtures
        guessed = [n for n in fixtures if n in data["places"] and n in self.app.positions]
        self.note(f"Lights: {len([n for n in fixtures if n in self.app.positions])} of {len(fixtures)} have a place on the plan, "
                  f"{len(guessed)} of them estimated from a photo.")
        links = [i.get("linked") for p in data["photos"] for i in p["items"] if i.get("fixture")]
        self.note(f"Lights in photos tied to a fixture: {len(links)}, of which you identified {links.count('confirmed')} at the stage.")
        heads = [n for n in fixtures if {"Pan", "Tilt"} <= set(fixtures[n].channels)]
        ready = [n for n in heads if n in self.app.stage_calibrations]
        self.note(f"Aim: {len(ready)} of {len(heads)} heads are calibrated. A photo never shows where a head points: calibrate, then check "
                  "each head at the stage with somebody watching.")
        self.heading("Online helper")
        self.note(f"Claude: {self.service_words()} {self.spent_words()}")
        self.note("People finder of this Mac: " + {True: "works", False: "not on this computer", None: "not checked yet"}[self.service.get("vision")] + ".")
        row = self.row()
        self.button(row, "Check services", self.check_services)
        self.button(row, "Costs, limit and key…", self.connect)
        self.heading("Is the recognition good?")
        self.note("Its results are measured on test photos. A person has to say whether the marks in those photos are right.")
        self.button(self.row(), "Check the reference photos…", self.review_references)

    def review(self, scene):
        player = self.panes[0].player
        still = player.still() if hasattr(player, "still") else {}
        return scene_review.review(scene, scene_review.facts(self), self.data["zones"], still)

    def review_references(self):
        import reference_review
        reference_review.choose(self.window)

    def set_cover(self, on):
        self.cover = on
        self.redraw()
        self.show_step("Check")

    def check_services(self):
        def done(head, _body):
            self.service = {k: v for k, v in head.items() if k in ("claude", "vision")}
            self.tell(head["error"] if "error" in head else "Services checked. Nothing of the show or the photos was sent.")
            self.show_step("Check")
        self.tell("Checking…")
        self.ask("status", done, key=self.key())

    # ----- step 6: view -------------------------------------------------------------------------------------------------
    def panel_view(self):
        self.heading("Look from")
        for start in (0, 3):
            row = self.row()
            for name, orbit, zoom in VIEWPOINTS[start:start + 3]:
                self.button(row, name, lambda o=orbit, z=zoom: self.look_from(o, z))
        self.heading("Your viewpoints")
        for view in self.data["viewpoints"]:
            row = self.plain_row((0, 2))
            self.button(row, view["name"], lambda v=view: self.look_from(tuple(v["orbit"]), v["zoom"], v["flat"]))
            self.button(row, "✕", lambda v=view: (self.remember(), self.data["viewpoints"].remove(v), self.show_step("View")), side="right")
        self.button(self.row(), "Save this view…", self.save_view)
        if any(studio_layout.measured(p, self.app.stage_dims) for p in self.data["photos"]):
            self.check(self.panel, "Dress the 3D stage with the photos", self.wear, self.set_wear)
            if self.wear:
                self.note("Built from the marks and photos. Things that stand in front of a wall are painted on it: a photo has no depth.")
        self.heading("Quality")
        for names in (studio_layout.QUALITIES[:2], studio_layout.QUALITIES[2:]):
            row = self.row()
            for name in names:
                self.button(row, name, lambda n=name: self.set_quality(n), on=self.data["render"]["quality"] == name)
        self.check(self.panel, "Use the graphics chip", self.data["render"]["engine"] == studio_layout.ENGINES[0],
                   lambda on: (self.data["render"].update(engine=studio_layout.ENGINES[0 if on else 1]), self.redraw()))
        self.heading("Air")
        air = ttk.Combobox(self.panel, values=studio_layout.AIRS, state="readonly", width=16)
        air.set(self.data["render"]["air"])
        air.pack(anchor="w")
        air.bind("<<ComboboxSelected>>", lambda _e: (self.data["render"].update(air=air.get()), self.redraw()))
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
        bars = [n for n, f in self.app.patch.fixtures.items() if fixture_pixels.segments(f.channels)]
        if bars:
            self.heading("Length of the LED bars")
            row = self.row()
            bar = ttk.Combobox(row, values=("All bars", *bars), state="readonly", width=16)
            bar.set("All bars")
            bar.pack(side="left")
            metres = ttk.Entry(row, width=5)
            metres.pack(side="left", padx=(6, 2))
            ttk.Label(row, text="m", style="Muted.TLabel").pack(side="left")
            self.button(row, "Set length", lambda: self.set_length(bars if bar.get() == "All bars" else [bar.get()], metres.get()))
            self.note(f"Typed in for {sum(n in self.data['lengths'] for n in bars)} of {len(bars)} bars; the others are drawn 1 m long. "
                      "It changes the picture only.")
        self.rate_label = ttk.Label(self.panel, style="Muted.TLabel", wraplength=self.wrap, justify="left")
        self.rate_label.pack(anchor="w")

    def look_from(self, orbit, zoom, flat=None):
        self.orbit, self.zoom, self.flat = orbit, zoom, flat
        self.select_photo(None)

    def save_view(self):
        if self.photo is not None:
            self.tell("Choose a 3D view first; a photo is already a view of its own.")
            return
        if len(self.data["viewpoints"]) >= studio_layout.MOST["viewpoints"]:
            self.tell("This show has as many viewpoints as it can hold.")
            return
        name = simpledialog.askstring("Save this view", "Name of the viewpoint, such as Camera 2:", parent=self.window)
        if not name:
            return
        try:
            view = studio_layout.check_viewpoint({"name": name, "orbit": self.orbit, "zoom": self.zoom, "flat": self.flat})
        except ValueError as error:
            self.tell(str(error))
            return
        if view["name"].casefold() in {v["name"].casefold() for v in self.data["viewpoints"]}:
            self.tell("There is already a viewpoint with that name.")
            return
        self.remember()
        self.data["viewpoints"].append(view)
        self.show_step("View")

    def set_wear(self, on):
        self.wear = on
        if on and self.photo is not None:
            self.select_photo(None)
        self.redraw()
        self.show_step("View")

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
        self.remember()
        for fixture in (self.app.patch.fixtures if name == "All lights" else [name]):
            self.data["angles"][fixture] = [narrow, wide]
        self.redraw()
        self.show_step("View")

    def set_length(self, names, text):
        low, high = studio_layout.LENGTHS
        try:
            metres = float(text.replace(",", "."))
            if not low <= metres <= high:
                raise ValueError
        except ValueError:
            self.tell(f"Type the length of the bar in metres, between {low:g} and {high:g}.")
            return
        self.remember()
        self.data["lengths"].update(dict.fromkeys(names, metres))
        self.redraw()
        self.show_step("View")

    # ----- the rest of the console --------------------------------------------------------------------------------------
    def go_to(self, page, select=None):
        """Open a page of the console, with these lights selected. Selecting sends nothing."""
        if select:
            self.app.set_selection(select)
        self.app.select_workspace(*PAGES[page])
        self.app.r.deiconify()
        self.app.r.lift()
