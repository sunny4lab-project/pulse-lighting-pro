"""Add a fixture (Phase 6F): one window from "what light is this?" to "it works", for people who have never read a DMX chart.

  1 Which light?   2 A profile that fits   3 Its chart   4 Check the channels   5 Save   6 Add to the show   7 Try the real light

Nothing is sent from here by itself. RDM (asking lights on the cable) stays in its own window, which asks first. Step 7 sets
one function at a time, through the Programmer, only when a key is pressed and Output is on. What is not known is never used.
Reading files and photos happens in the picture process; asking Claude is optional and goes the way of studio_claude.py.
"""
import json
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import dmx_chart
import fixture_check
import fixture_pixels
import fixture_recognition as recognition
from studio_claude import ClaudeHelp

STEPS = ("Which light?", "A profile that fits", "Its DMX chart", "Check the channels", "Save", "Add to the show", "Try the real light")
SURE = {"verified": "seen working", "inferred": "from the chart", "unknown": "not known"}
READABLE = [("Photos, PDF and text", "*.jpg *.jpeg *.png *.heic *.pdf *.txt *.csv *.tsv *.JPG *.JPEG *.PNG *.HEIC *.PDF"), ("All files", "*")]
PROFILES = [("Fixture files", "*.json *.gdtf *.qxf *.lightkeyproj *.lightkeyfxt"), ("All files", "*")]
SHADE = {"verified": "#3ddc97", "inferred": "#d5e0ec", "unknown": "#8b9bb4", "protected": "#ff8f8f"}


class FixtureBuilder(ClaudeHelp):
    photo = None

    def __init__(self, app):
        import ai_answers
        import ai_costs
        import studio_key
        from operator_preferences import preferences_path
        self.app = app
        folder = preferences_path().parent
        self.keys, self.account, self.answers = studio_key.KeyStore(), ai_costs.Account(folder), ai_answers.Answers(folder)
        self.asking, self.connection, self.last_paid, self.service, self.keyed, self.worker = None, None, "", {}, None, None
        self.entries, self.loading = None, True
        self.evidence, self.found, self.draft, self.names, self.profile, self.saved, self.modes = {}, [], None, {}, None, None, []
        self.added, self.tries, self.index = [], [], 0
        window = self.window = tk.Toplevel(app.r)
        window.title("Add a fixture (experimental)")
        window.geometry(f"{min(1180, window.winfo_screenwidth() - 40)}x{min(760, window.winfo_screenheight() - 90)}")
        window.minsize(820, 540)
        window.protocol("WM_DELETE_WINDOW", self.close)
        outer = ttk.Frame(window, padding=14)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Add a fixture", style="PageTitle.TLabel").pack(anchor="w")
        ttk.Label(outer, text="Follow the steps from top to bottom. What nobody knows about a light is never used.", style="Muted.TLabel").pack(anchor="w", pady=(0, 10))
        left = ttk.Frame(outer)
        left.pack(side="left", fill="y", padx=(0, 14))
        self.step_buttons = {}
        for number, name in enumerate(STEPS):
            made = self.step_buttons[number] = ttk.Button(left, text=f"{number + 1}  {name}", style="Compact.TButton", command=lambda n=number: self.show_step(n))
            made.pack(fill="x", pady=(0, 5))
        import ui_kit
        self.card = ui_kit.Panel(outer, text=STEPS[0])
        self.card.pack(side="left", fill="both", expand=True)
        self.message_text = tk.StringVar(window)
        self.message = ttk.Label(self.card, textvariable=self.message_text, wraplength=720, justify="left")
        self.message.pack(side="bottom", anchor="w", pady=(8, 0))
        self.ask_bar = ttk.Frame(self.card)
        ttk.Button(self.ask_bar, text="Stop waiting", style="Compact.TButton", command=self.stop_waiting).pack(side="right")
        self.ask_words = ttk.Label(self.ask_bar)
        self.ask_words.pack(side="left")
        self.canvas = self.page = ttk.Frame(self.card)              # "canvas": where studio_claude.py puts its waiting bar
        self.page.pack(fill="both", expand=True)
        self.maker, self.model, self.mode, self.reference = (tk.StringVar(window) for _ in range(4))
        self.label, self.size, self.who = tk.StringVar(window), tk.StringVar(window), tk.StringVar(window, value=self.operator())
        self.step, self.timer = 0, None
        threading.Thread(target=self.load, daemon=True).start()      # 5,000 profiles: not on the window's time
        self.show_step(0)
        self.tick()

    # ----- helpers ------------------------------------------------------------------------------------------------------
    def operator(self):
        session = getattr(getattr(self.app, "operators", None), "session", None)
        return str(session[0]) if session else ""

    def load(self):
        from fixture_catalog import load_catalog
        self.entries, self.loading = load_catalog()[0], False

    @staticmethod
    def colour(name):
        import design_system
        return getattr(design_system.SYSTEM.theme, name)

    def tell(self, text):
        self.message_text.set(text)

    def ask(self, op, done, **settings):
        if self.worker is None or not self.worker.alive:
            import studio_worker
            if self.worker is not None:
                self.worker.close()
            self.worker = studio_worker.Worker()
        self.worker.ask(op, done, **settings)

    def picture_size(self):
        return 4784

    def key_button(self, parent, text, command, primary=False, side="left"):
        made = ttk.Button(parent, text=text, style="Primary.Compact.TButton" if primary else "Compact.TButton", width=0, command=command)
        made.pack(side=side, padx=(0, 8), pady=3)
        return made

    def row(self, pady=(0, 4)):
        import fluid_text
        made = fluid_text.flow(ttk.Frame(self.page))
        made.pack(fill="x", pady=pady)
        return made

    def heading(self, text):
        ttk.Label(self.page, text=text).pack(anchor="w", pady=(10, 2))

    def note(self, text):
        made = ttk.Label(self.page, text=text, style="Muted.TLabel", wraplength=720, justify="left")
        made.pack(anchor="w", pady=(0, 6))
        return made

    def field(self, parent, words, variable, width=24):
        ttk.Label(parent, text=words, style="Muted.TLabel").pack(side="left", padx=(0, 6))
        made = ttk.Entry(parent, textvariable=variable, width=width)
        made.pack(side="left", padx=(0, 12))
        return made

    def show_step(self, step):
        self.step = step
        self.tell("")
        for number, button in self.step_buttons.items():
            button.configure(style="Active.Compact.TButton" if number == step else "Compact.TButton")
        self.card.title.configure(text=STEPS[step])
        for child in self.page.winfo_children():
            child.destroy()
        (self.page_which, self.page_match, self.page_chart, self.page_check, self.page_save, self.page_add, self.page_try)[step]()

    def close(self):
        if self.timer:
            self.window.after_cancel(self.timer)
        if self.worker is not None:
            self.worker.close()
        self.app.fixture_builder = None
        self.window.destroy()

    def tick(self):
        try:
            if self.worker is not None:
                self.worker.poll()
            if self.asking:
                self.paint_asking()
            if self.step == 1 and not self.loading and getattr(self, "waiting_list", False):
                self.show_step(1)
            self.timer = self.window.after(60, self.tick)
        except tk.TclError:
            pass

    # ----- 1: which light -----------------------------------------------------------------------------------------------
    def page_which(self):
        self.heading("What is printed on the light, or what do you know about it?")
        entry = ttk.Entry(self.page, textvariable=self.label)
        entry.pack(fill="x", pady=(0, 4))
        entry.bind("<Return>", lambda _e: self.look_up())
        self.note("Maker and model, for example “Chauvet Intimidator Spot 260”. Then its number of channels, if you know it: it stands in the light's menu.")
        row = self.row()
        self.field(row, "Channels", self.size, 6)
        self.key_button(row, "Find it", self.look_up, primary=True)
        self.heading("Or let Pulse read it")
        row = self.row()
        self.key_button(row, "Photo of the label…", self.photo_label)
        self.key_button(row, "Fixture file…", self.open_profile)
        self.key_button(row, "Lights on the DMX cable…", self.on_the_cable)
        self.note("A fixture file can come from Lightkey, GDTF, Open Fixture Library, QLC+ or Pulse. Lights that can answer on the cable (RDM) are asked "
                  "in their own window, which says first what it will do.")
        known = self.responders()
        if known:
            self.heading("Already found on the cable")
            for responder in known[:8]:
                self.key_button(self.row((0, 0)), f"{responder.get('manufacturer') or 'Maker ' + str(responder.get('manufacturer_id'))} "
                                f"{responder.get('model') or responder.get('model_id')} · {responder.get('footprint')} channels", lambda r=responder: self.use_responder(r))
        self.heading("Nothing known?")
        self.key_button(self.row(), "Start with an empty light", self.start_blank)

    def responders(self):
        """Lights an earlier, approved RDM check found. Nothing is asked here."""
        manager = getattr(self.app, "hardware", None)
        found, seen = [], set()
        for device in manager.snapshot()[1] if manager is not None else ():
            for responder in device.rdm_responders or ():
                key = responder.get("manufacturer_id"), responder.get("model_id"), responder.get("personality_index"), responder.get("footprint")
                if key not in seen:
                    seen.add(key)
                    found.append(responder)
        return found

    def typed_size(self):
        text = self.size.get().strip()
        if not text:
            return None
        if not text.isdigit() or not 1 <= int(text) <= 512:
            raise ValueError("The number of channels is a whole number from 1 to 512")
        return int(text)

    def look_up(self):
        try:
            size = self.typed_size()
        except ValueError as error:
            self.tell(str(error))
            return
        if not self.label.get().strip():
            self.tell("Type what is printed on the light first, or choose another way below.")
            return
        self.evidence = {"text": self.label.get(), "footprint": size}
        self.show_step(1)

    def use_responder(self, responder):
        self.evidence = {"rdm": responder, "text": f"{responder.get('manufacturer', '')} {responder.get('model', '')}"}
        self.show_step(1)

    def on_the_cable(self):
        from rdm_import_workspace import open_rdm_import
        open_rdm_import(self.app)

    def photo_label(self):
        path = filedialog.askopenfilename(parent=self.window, title="Photo of the label on the light", filetypes=READABLE)
        if path:
            self.read_label(path)

    def read_label(self, path):
        def done(head, _body):
            if "error" in head:
                self.tell(head["error"])
                return
            words = " ".join(head["text"].split())[:400]
            self.label.set(words)
            self.tell("Read on this computer. Correct the words if needed, then press Find it." if words else "No words were found in that picture.")
        self.tell("Reading the label…")
        self.ask("text", done, path=path)

    def open_profile(self):
        path = filedialog.askopenfilename(parent=self.window, title="Choose a fixture file", filetypes=PROFILES)
        if path:
            self.import_file(path)

    def import_file(self, path):
        from fixture_catalog import entry_from_item
        from fixture_formats import read_profile_file
        try:
            profiles, skipped = read_profile_file(path)
            entries = [entry_from_item(item, "library") for item in profiles]
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.tell(f"That file could not be read: {error}")
            return
        if not entries:
            self.tell("No usable mode in that file" + (f": {skipped[0][0]}, {skipped[0][1]}." if skipped else "."))
            return
        self.found = [{"entry": e, "level": recognition.POSSIBLE, "why": [f"from {os.path.basename(path)[:40]}"], "score": 0} for e in entries]
        self.evidence = {}
        self.show_step(1)
        self.tell(f"{len(entries)} modes in that file. Choose the one with the number of channels set in the light's menu." +
                  (f" {len(skipped)} could not be used: {skipped[0][1]}." if skipped else ""))

    def start_blank(self):
        try:
            size = self.typed_size()
            if size is None:
                raise ValueError("Type the number of channels first. It stands in the light's menu or manual.")
        except ValueError as error:
            self.tell(str(error))
            return
        self.take_draft(dmx_chart.blank(size))

    # ----- 2: a profile that fits ---------------------------------------------------------------------------------------
    def page_match(self):
        self.waiting_list = False
        if self.evidence:
            if self.loading:
                self.waiting_list = True
                self.note("Opening the library of 5,000 profiles…")
                return
            self.found = recognition.identify(self.entries, self.evidence)
            self.tell(recognition.summary(self.found))
        if not self.found:
            self.note("Nothing fits yet. Go back and type the maker and model, or go on with the light's DMX chart.")
        table = ttk.Treeview(self.page, columns=("light", "channels", "sure", "why"), show="headings", height=9, selectmode="browse")
        for name, words, width in (("light", "Light", 270), ("channels", "Channels", 70), ("sure", "How sure", 100), ("why", "Because", 330)):
            table.heading(name, text=words)
            table.column(name, width=width, anchor="w")
        for number, f in enumerate(self.found):
            entry = f["entry"]
            table.insert("", "end", iid=str(number), values=(f"{entry.title} {entry.mode}".strip(), entry.footprint, f["level"], "; ".join(f["why"])))
        table.pack(fill="both", expand=True)
        table.bind("<Double-1>", lambda _e: self.choose())
        self.table = table
        self.note("“Confirmed” appears only when the light itself reported who it is and you already use that profile. A label or a photo says what a light is "
                  "called, not which mode is set in its menu.")
        row = self.row()
        self.key_button(row, "Use this profile", self.choose, primary=True)
        self.key_button(row, "None fits: read its chart", lambda: self.show_step(2))

    def choose(self):
        chosen = self.table.selection()
        if not chosen:
            self.tell("Click a line in the list first.")
            return
        entry = self.found[int(chosen[0])]["entry"]
        self.start_from(entry.profile, entry.mode)

    def start_from(self, profile, mode=""):
        self.maker.set(profile["manufacturer"])
        self.model.set(profile["model"])
        self.mode.set("")
        self.reference.set(profile.get("documentation", "") or f"Profile library, {mode}")
        self.rdm = profile.get("rdm")
        self.take_draft(dmx_chart.draft_of(profile), keep=profile)

    def take_draft(self, draft, keep=None):
        self.draft, self.profile, self.saved, self.kept = draft, None, None, keep
        if keep is None:
            self.rdm = None
        rdm = self.evidence.get("rdm") if self.evidence else None
        if rdm and rdm.get("footprint") == draft["footprint"]:
            from rdm_import import responder_key
            key = responder_key(rdm)
            if key:
                self.rdm = dict(zip(("manufacturer_id", "model_id", "personality"), key))
        self.show_step(3)
        self.tell(" ".join(draft["problems"]))

    # ----- 3: the chart -------------------------------------------------------------------------------------------------
    def page_chart(self):
        self.note("The DMX chart is the table in the manual that says what each channel does. Open the manual (PDF), a photo or screenshot of the table, or "
                  "paste its text: one line for each channel.")
        row = self.row()
        self.key_button(row, "Open manual or photo…", self.open_chart, primary=True)
        self.key_button(row, f"Ask Claude to read a photo ({self.price_words('photo', 4784)})", self.claude_chart)
        self.key_button(row, "Costs, limit and key…", self.connect)
        self.text = tk.Text(self.page, height=12, wrap="none", background="#0b1118", foreground="#d5e0ec", insertbackground="#d5e0ec", relief="flat", padx=8, pady=6)
        self.text.pack(fill="both", expand=True, pady=(4, 6))
        self.text.insert("1.0", getattr(self, "chart_text", ""))
        row = self.row()
        self.key_button(row, "Read this chart", self.read_chart, primary=True)
        self.mode_box = None
        if len(self.modes) > 1:
            ttk.Label(row, text="Mode set in the light's menu", style="Muted.TLabel").pack(side="left", padx=(8, 6))
            self.mode_box = ttk.Combobox(row, state="readonly", width=26, values=[title or f"Mode {i + 1}" for i, (title, _t) in enumerate(self.modes)])
            self.mode_box.pack(side="left")
            self.mode_box.bind("<<ComboboxSelected>>", lambda _e: self.use_mode(self.mode_box.current()))

    def open_chart(self):
        path = filedialog.askopenfilename(parent=self.window, title="Manual, photo or text of the DMX chart", filetypes=READABLE)
        if path:
            self.read_file(path)

    def read_file(self, path):
        def done(head, _body):
            if "error" in head:
                self.tell(head["error"])
                return
            self.chart_text, self.modes = head["text"], []
            self.reference.set(os.path.basename(path)[:80])
            self.show_step(2)
            self.read_chart()
        self.tell("Reading on this computer…")
        self.ask("text", done, path=path)

    def read_chart(self):
        self.chart_text = self.text.get("1.0", "end")
        self.modes = dmx_chart.split_modes(self.chart_text)
        if len(self.modes) > 1:
            self.show_step(2)
            self.tell(f"{len(self.modes)} modes were found. Choose the one that is set in the light's own menu.")
            return
        self.use_text(self.modes[0][1] if self.modes else self.chart_text, self.modes[0][0] if self.modes else "")

    def use_mode(self, index):
        title, text = self.modes[index]
        self.use_text(text, title)

    def use_text(self, text, title):
        size = (self.evidence.get("rdm") or {}).get("footprint") or self.evidence.get("footprint") if self.evidence else None
        try:
            draft = dmx_chart.read(text, size)
        except dmx_chart.ChartError as error:
            self.tell(str(error))
            return
        self.mode.set(title[:40])
        self.names_from_label()
        self.take_draft(draft)
        count = sum(bool(r["function"]) for r in draft["rows"])
        self.tell(f"{count} of {draft['footprint']} channels have a known function. Compare every line with the chart. {' '.join(draft['problems'])}")

    def names_from_label(self):
        words = self.label.get().split()
        if not self.maker.get() and words:
            self.maker.set(words[0][:40])
            self.model.set(" ".join(words[1:6])[:60])

    def claude_chart(self):
        if not self.has_key():
            self.tell("Claude is not connected yet. Pulse can also read a photo by itself: “Open manual or photo”.")
            self.connect()
            return
        path = filedialog.askopenfilename(parent=self.window, title="Photo of the label or the DMX chart", filetypes=READABLE)
        if path:
            self.offer_picture(path)

    def offer_picture(self, path):
        """The operator sees the picture and says yes; a label or a chart, not people."""
        if not messagebox.askyesno("Send this picture?", f"“{os.path.basename(path)}” would go to Claude over the internet.\n\nIt should show only the label or the "
                                   f"chart: no people and no private papers.\n\nIt costs {self.price_words('photo', 4784)}. {self.spent_words()}\n\nSend it?",
                                   default="no", parent=self.window):
            self.tell("Nothing was sent.")
            return

        def done(head):
            if "error" in head:
                self.tell(head["error"] + " Pulse can read the picture by itself: “Open manual or photo”.")
                return
            self.take_model(head["found"], head.get("text"), head["model"])
        self.ask_claude("photo", f"Chart {os.path.basename(path)}", "Claude is reading the picture.", done, picture=4784, op="chart", path=path)

    def take_model(self, found, text, model):
        """What a model read is only a draft, and passes the same checks as a chart read here."""
        if found.get("manufacturer") or found.get("model"):
            self.maker.set(str(found.get("manufacturer", ""))[:40])
            self.model.set(str(found.get("model", ""))[:60])
        modes = [m for m in found.get("modes", []) if m.get("channels")]
        if not modes:
            self.label.set(f"{found.get('manufacturer', '')} {found.get('model', '')}".strip())
            self.tell(f"Claude read “{self.label.get()}”, but no channel list. Look for a profile in step 2." if self.label.get() else "Claude found no label and no chart in that picture.")
            return
        size = (self.evidence.get("rdm") or {}).get("footprint") or self.evidence.get("footprint") if self.evidence else None
        drafts = []
        for mode in modes:
            try:
                drafts.append((mode, dmx_chart.from_model(mode, text)))
            except dmx_chart.ChartError:
                continue
        if not drafts:
            self.tell("What Claude read cannot be a DMX chart. Read it by hand.")
            return
        mode, draft = next(((m, d) for m, d in drafts if d["footprint"] == size), drafts[0])
        self.mode.set(str(mode.get("name", ""))[:40])
        self.reference.set(f"Chart read by {model}"[:80])
        self.take_draft(draft)
        count = sum(bool(r["function"]) for r in draft["rows"])
        self.tell(f"Claude read {draft['footprint']} channels; {count} were accepted after checking. Compare every line with the chart.{self.last_paid}" +
                  (f" It also saw {len(drafts) - 1} other modes." if len(drafts) > 1 else ""))

    # ----- 4: check the channels ----------------------------------------------------------------------------------------
    def page_check(self):
        if self.draft is None:
            self.note("Choose a profile in step 2, or read a chart in step 3 first.")
            return
        row = self.row()
        for words, variable, width in (("Maker", self.maker, 16), ("Model", self.model, 24), ("Mode", self.mode, 12)):
            self.field(row, words, variable, width)
        table = self.table = ttk.Treeview(self.page, columns=("n", "chart", "does", "sure", "why"), show="headings", height=11, selectmode="browse")
        for name, words, width in (("n", "Channel", 62), ("chart", "The chart says", 190), ("does", "Pulse uses it as", 170), ("sure", "How sure", 100), ("why", "Because", 260)):
            table.heading(name, text=words)
            table.column(name, width=width, anchor="w")
        for tag, colour in SHADE.items():
            table.tag_configure(tag, foreground=colour)
        for r in self.draft["rows"]:
            table.insert("", "end", iid=str(r["slot"]), tags=("protected" if r["protected"] else r["certainty"],),
                         values=(r["slot"], r["words"], "Protected: never used" if r["protected"] else dmx_chart.friendly(r["function"]), SURE[r["certainty"]], r["why"]))
        table.pack(fill="both", expand=True)
        words = {w for w, _f in dmx_chart.choices()}
        row = self.row((6, 0))
        self.pick = tk.StringVar(self.window)
        ttk.Label(row, text="The chosen line is", style="Muted.TLabel").pack(side="left", padx=(0, 6))
        box = ttk.Combobox(row, textvariable=self.pick, values=[w for w, _f in dmx_chart.choices()], state="readonly", width=22)
        box.pack(side="left", padx=(0, 8))
        self.key_button(row, "Change", self.change)
        self.key_button(row, "Protect", lambda: self.change(protect=True))
        table.bind("<<TreeviewSelect>>", lambda _e: self.pick.set(w if (w := dmx_chart.friendly(self.row_at()["function"])) in words else dmx_chart.NOT_USED))
        row = self.row()
        self.seg_first, self.seg_count, self.seg_order = tk.StringVar(self.window, "1"), tk.StringVar(self.window, "8"), tk.StringVar(self.window, "RGB")
        ttk.Label(row, text="LED bar: from channel", style="Muted.TLabel").pack(side="left", padx=(0, 4))
        ttk.Entry(row, textvariable=self.seg_first, width=4).pack(side="left")
        ttk.Entry(row, textvariable=self.seg_count, width=4).pack(side="left", padx=(8, 4))
        ttk.Label(row, text="segments of", style="Muted.TLabel").pack(side="left", padx=(0, 4))
        ttk.Combobox(row, textvariable=self.seg_order, values=("RGB", "RGBW", "RGBA", "GRB", "W"), width=7).pack(side="left", padx=(0, 8))
        self.key_button(row, "Fill in", self.fill)
        row = self.row()
        self.key_button(row, "The lines are right", self.accept, primary=True)

    def row_at(self):
        chosen = self.table.selection()
        return self.draft["rows"][int(chosen[0]) - 1] if chosen else {"function": None, "slot": 0}

    def change(self, protect=False):
        slot = self.row_at()["slot"]
        if not slot:
            self.tell("Click a line in the list first.")
            return
        function = dict(dmx_chart.choices()).get(self.pick.get())
        self.edited(dmx_chart.assign(self.draft, slot, function, protect), slot)

    def edited(self, draft, slot=None):
        place = self.table.yview()[0]
        self.draft, self.profile, self.saved, self.kept = draft, None, None, None
        self.show_step(3)
        self.table.yview_moveto(place)
        if slot:
            self.table.selection_set(str(slot))
        self.tell(" ".join(draft["problems"]) or "Changed.")

    def fill(self):
        try:
            self.edited(dmx_chart.fill_segments(self.draft, int(self.seg_first.get()), self.seg_order.get(), int(self.seg_count.get())))
        except ValueError as error:
            self.tell(str(error) if isinstance(error, dmx_chart.ChartError) else "Type whole numbers for the first channel and the number of segments.")

    def built(self):
        """The profile of the draft as it is now; ValueError in plain words."""
        if self.draft is None:
            raise ValueError("Read a chart or choose a profile first.")
        if not self.maker.get().strip() or not self.model.get().strip():
            raise ValueError("Type the maker and the model first (step 4, at the top).")
        kept = getattr(self, "kept", None)
        if kept and not self.mode.get() and (kept["manufacturer"], kept["model"]) == (self.maker.get(), self.model.get()):
            return dict(kept)                                    # chosen and not changed: exactly as it was
        return dmx_chart.profile(self.draft, self.maker.get(), self.model.get(), self.mode.get(), self.reference.get() or "Entered by hand", self.rdm)

    def accept(self):
        try:
            self.profile = self.built()
        except ValueError as error:
            self.tell(str(error))
            return
        self.show_step(4)

    # ----- 5: save ------------------------------------------------------------------------------------------------------
    def page_save(self):
        if self.profile is None:
            self.note("Check the channels in step 4 and press “The lines are right” first.")
            return
        profile, count = self.profile, fixture_check.progress(self.profile)
        self.heading(f"{profile['manufacturer']} {profile['model']}, {profile['footprint']} channels")
        bar = fixture_pixels.segments(profile["channels"])
        calculated = profile["channels"].get("Dimmer") == 0
        self.note(f"{count['verified']} channels seen working, {count['inferred']} from the chart, {count['unknown']} not known and never used."
                  + (f" An LED bar with {len(bar)} segments." if bar else "")
                  + (" It has no dimmer of its own, so Pulse dims its colours instead." if calculated else ""))
        row = self.row()
        self.key_button(row, "Save in my profiles", self.save, primary=True)
        self.key_button(row, "Save a copy as a file…", self.export)
        self.key_button(row, "Next: add to the show", lambda: self.show_step(5))
        self.note("A profile you already use is never overwritten: a changed one is kept beside it as a new version.")

    def yours_like(self, profile):
        """Profiles the operator already has for the same light and mode."""
        from profile_library import load_profiles, user_directory
        same = lambda p: (p.get("rdm") is not None and p.get("rdm") == profile.get("rdm")) or \
            (p["manufacturer"].casefold(), p["model"].casefold(), p["footprint"]) == (profile["manufacturer"].casefold(), profile["model"].casefold(), profile["footprint"])
        return [p for p in load_profiles((user_directory(),))[0] if same(p)]

    def save(self):
        from profile_library import save_profile
        if not self.app.command_allowed("patch"):
            return False
        profile, others = self.profile, self.yours_like(self.profile)
        if any(p == profile for p in others):
            self.saved = profile
            self.tell("You already have exactly this profile.")
            return True
        differ = [p for p in others if p["channels"] != profile["channels"]]
        if differ and not messagebox.askyesno("Another version?", f"You already use a profile for {profile['manufacturer']} {profile['model']} with other channels. It stays as it "
                                              "is.\n\nSave this one beside it as a new version? New fixtures would then use the new version.", default="no", parent=self.window):
            self.tell("Not saved. Your earlier profile is unchanged.")
            return False
        if others:
            top = max(p.get("revision", 1) for p in others)
            profile = {**profile, "revision": top + 1, "supersedes": f"Version {top}, kept unchanged"}
        try:
            path = save_profile(profile)
        except (OSError, ValueError) as error:
            self.tell(f"It could not be saved: {error}")
            return False
        self.profile = self.saved = profile
        self.entries = None
        self.loading = True
        threading.Thread(target=self.load, daemon=True).start()
        self.tell(f"Saved: {path.name}")
        return True

    def export(self):
        path = filedialog.asksaveasfilename(parent=self.window, title="Save a copy of the profile", defaultextension=".json",
                                            initialfile=f"{self.profile['manufacturer']} {self.profile['model']}.json".replace("/", "-"))
        if path:
            with open(path, "w", encoding="utf-8") as out:
                json.dump(self.profile, out, indent=2)
            self.tell("The copy is saved. Another Pulse can open it under “Fixture file”.")

    # ----- 6: add to the show -------------------------------------------------------------------------------------------
    def page_add(self):
        if self.profile is None:
            self.note("Check the channels in step 4 first.")
            return
        from selection import free_address
        name = self.profile["model"].split(" (")[0][:20].strip()
        try:
            universe, address = free_address(self.app.patch, 1, self.profile["footprint"])
        except ValueError:
            universe, address = 1, 1
        self.fields = {k: tk.StringVar(self.window, v) for k, v in (("name", name), ("count", "1"), ("universe", str(universe)), ("address", str(address)), ("group", name))}
        self.note(f"Set each light's own menu to the mode with {self.profile['footprint']} channels and to the address you give here. The first free place is filled in.")
        row = self.row()
        self.field(row, "How many", self.fields["count"], 4)
        self.field(row, "Name", self.fields["name"], 20)
        self.field(row, "Group", self.fields["group"], 16)
        row = self.row()
        self.field(row, "Universe", self.fields["universe"], 4)
        self.field(row, "First address", self.fields["address"], 5)
        self.plan_words = self.note("")
        for variable in self.fields.values():
            variable.trace_add("write", lambda *_: self.show_plan())
        self.show_plan()
        row = self.row()
        self.key_button(row, "Add to the show", self.add, primary=True)
        self.key_button(row, "Next: try the real light", lambda: self.show_step(6))

    def plan(self):
        """[Fixture] as asked, checked against the whole patch; ValueError says what is in the way."""
        from patch_engine import Fixture
        f = {k: v.get().strip() for k, v in self.fields.items()}
        try:
            count, universe, address = int(f["count"]), int(f["universe"]), int(f["address"])
        except ValueError:
            raise ValueError("How many, universe and address are whole numbers") from None
        if not 1 <= count <= 128 or not f["name"] or not f["group"]:
            raise ValueError("Give 1 to 128 lights, a name and a group")
        size, made, taken = self.profile["footprint"], [], set(self.app.patch.fixtures)
        number = 1
        for _ in range(count):
            if address + size - 1 > 512:
                universe, address = universe + 1, 1                # the next line, never across its end
            if not 1 <= universe <= self.app.patch.MAX_UNIVERSES or address < 1:
                raise ValueError(f"Universe is 1 to {self.app.patch.MAX_UNIVERSES} and the address 1 to 512")
            hit = next((o for o in self.app.patch.fixtures.values() if o.universe == universe and address < o.address + o.footprint and o.address < address + size), None)
            if hit:
                raise ValueError(f"Universe {universe}, channels {address} to {address + size - 1}: {hit.name} is already there ({hit.address} to {hit.address + hit.footprint - 1}). "
                                 "Two lights on the same channels would copy each other.")
            name = f["name"] if count == 1 and f["name"] not in taken else None
            while name is None or name in taken:
                name, number = f"{f['name']} {number}", number + 1
            taken.add(name)
            made.append(Fixture(name, universe, address, size, dict(self.profile["channels"]), f["group"]))
            address += size
        return made

    def show_plan(self):
        try:
            made = self.plan()
            self.plan_words.configure(text="Set these addresses in the lights: " + ", ".join(f"{m.name}: {m.address}" + (f" (universe {m.universe})" if m.universe != 1 else "") for m in made[:12])
                                      + (" ..." if len(made) > 12 else ""))
        except ValueError as error:
            self.plan_words.configure(text=str(error))

    def add(self):
        from rdm_import_workspace import _after_patch_change, _physical_output_busy
        app = self.app
        try:
            made = self.plan()
        except ValueError as error:
            self.tell(str(error))
            return
        live = getattr(app, "live_output", None)
        if _physical_output_busy(app) or (live is not None and live.running):
            self.tell("Turn Output off first: the list of lights cannot change while it runs.")
            return
        if not app.command_allowed("patch"):
            return
        if self.saved != self.profile and not self.save():        # the output looks its safe values up in the saved profile
            return
        done = []
        try:
            for fixture in made:
                app.patch.add(fixture)
                done.append(fixture.name)
        except ValueError as error:
            app.patch.remove(done)
            self.tell(str(error))
            return
        _after_patch_change(app, done)
        self.added = done
        self.show_step(6)
        self.tell(f"{len(done)} added, dark and in blackout. Save the show to keep them.")

    # ----- 7: the real light --------------------------------------------------------------------------------------------
    def page_try(self):
        lights = [n for n, f in self.app.patch.fixtures.items() if self.profile and f.channels == self.profile["channels"]]
        if not lights:
            self.note("Add the light to the show in step 6 first.")
            return
        self.tries = fixture_check.steps(self.profile)
        self.index = min(self.index, len(self.tries))
        self.target = tk.StringVar(self.window, next((n for n in self.added if n in lights), lights[0]))
        self.note("Do this at the stage, with somebody watching. Keep people away from moving lights. In Pulse: connect the interface, press Output, then release Blackout. "
                  "This window does neither for you.")
        row = self.row()
        ttk.Label(row, text="Light", style="Muted.TLabel").pack(side="left", padx=(0, 6))
        ttk.Combobox(row, textvariable=self.target, values=lights, state="readonly", width=26).pack(side="left", padx=(0, 12))
        self.field(row, "Your name", self.who, 16)
        count = fixture_check.progress(self.profile)
        if self.index >= len(self.tries):
            self.heading("Finished")
            self.note(f"{count['verified']} channels seen working, {count['inferred']} still only from the chart, {count['unknown']} not known and never used.")
            self.key_button(self.row(), "Begin again", lambda: (setattr(self, "index", 0), self.show_step(6)))
            return
        step = self.tries[self.index]
        self.heading(f"{self.index + 1} of {len(self.tries)}: {step['title']}")
        self.note(step["ask"] + (" WARNING: this makes the light flash. Make sure nobody present is sensitive to flashing light." if step.get("flash") else "")
                  + (" It moves only a little from the middle." if step.get("moves") else ""))
        row = self.row()
        self.key_button(row, "Show it", self.show_it, primary=True)
        for words, answer in (("Yes", "yes"), ("No, something else", "no"), ("Not sure", "unsure")):
            self.key_button(row, words, lambda a=answer: self.answer(a))
        self.note(f"So far: {count['verified']} seen working, {count['inferred']} from the chart, {count['unknown']} not known.")
        self.note("Reset, lamp and unknown channels are never tried.")
        self.shown_real = False

    def show_it(self):
        """The values of this step, one after another, through the Programmer: the operator's permission and undo apply."""
        name, step = self.target.get(), self.tries[self.index]
        if name not in self.app.patch.fixtures or not self.app.command_allowed("play"):
            return
        self.shown_real = fixture_check.is_real(self.app)
        self.tell("Look at the light now." if self.shown_real else "Nothing is sent: Output is off or Blackout is on. You see it only in the Visualizer, and an answer will not count.")
        pause = 1500 if len(step["values"]) <= 3 else 400

        def one(index):
            if not self.window.winfo_exists() or self.step != 6 or name not in self.app.patch.fixtures:
                return
            if index < len(step["values"]):
                self.app.program_attributes({k: v for k, v in step["values"][index].items() if k in self.app.patch.levels[name]}, names=[name])
                self.window.after(pause, lambda: one(index + 1))
            else:
                self.app.program_attributes({"Dimmer": 0}, names=[name])
        one(0)

    def answer(self, answer):
        step = self.tries[self.index]
        real = getattr(self, "shown_real", False) and fixture_check.is_real(self.app)
        try:
            new = fixture_check.record(self.profile, step["slots"], answer, self.who.get(), real)
        except ValueError as error:
            self.tell(str(error))
            return
        if not real:
            self.index += 1
            self.show_step(6)
            self.tell("Not counted: nothing was sent to the light. Its channels stay “from the chart”.")
            return
        if answer == "no" and step["slots"]:
            live = getattr(self.app, "live_output", None)
            if live is not None and live.running:
                live.stop("Output off: a channel turned out to be something else")
            fixture_check.correct_in_show(self.app, self.profile["channels"], new["channels"])
            self.app.set_black(True)
            self.app.refresh_table()
        self.profile = new
        self.draft, self.kept = dmx_chart.draft_of(new), new
        self.index += 1
        self.save_checked()
        self.show_step(6)
        self.tell("Noted: seen working." if answer == "yes" else "Noted. That channel is no longer used, and Output is off. Correct it in step 4 when you know what it does."
                  if answer == "no" else "Left open.")

    def save_checked(self):
        """Keep what was seen. The same channels: the same version; other channels: a new one."""
        from profile_library import save_profile
        others = self.yours_like(self.profile)
        if not any(p["channels"] == self.profile["channels"] for p in others) and others:
            top = max(p.get("revision", 1) for p in others)
            self.profile = {**self.profile, "revision": top + 1, "supersedes": f"Version {top}, kept unchanged"}
        try:
            save_profile(self.profile)
            self.saved = self.profile
        except (OSError, ValueError) as error:
            self.tell(f"What you saw could not be saved: {error}")


def open_builder(app):
    builder = getattr(app, "fixture_builder", None)
    if builder is not None and builder.window.winfo_exists():
        builder.window.lift()
        return builder
    app.fixture_builder = FixtureBuilder(app)
    return app.fixture_builder
