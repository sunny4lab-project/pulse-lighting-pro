"""Two windows of the page Music and Automation that its approved drawing does not have (list of missing drawings: docs/phase8/STATUS_8A_8H.md).

  Groups and safety   who has which group, between which brightnesses a group stays, how each follows the music, and what happens at a lost sound
                      or at a moment in the music. Nothing changes before "Keep".
  What Pulse hears    a picture of the last minute, how sure it is, and a tempo typed by hand. It only shows; it never opens an input."""
import time
import tkinter as tk
from collections import deque
from tkinter import ttk

import auto_lights
import design_system as ds
from music_shape import MOMENTS
from workbench import WARN, say
from workspace_layout import M

YOURS, ITS, PROTECTED = "Shared", "Pulse's own", "Protected"
WHO = (YOURS, ITS, PROTECTED)
COMMON, STAYS, NOTHING = "as chosen", "The lights stay as they are", "Nothing"


class GroupsWindow:
    def __init__(self, app, page):
        import group_paths
        from music_workspace import Sheet, scenes_of
        self.app, self.page, self.deck = app, page, page.deck
        self.sheet = Sheet(app, "Groups and safety", 960)
        window, box = self.window, self.box = self.sheet.window, self.sheet.box
        words = lambda text: ttk.Label(box, text=text, style="Muted.TLabel", wraplength=ds.px(840), justify="left").pack(anchor="w", pady=(0, 8))
        settings = self.deck.settings

        ttk.Label(box, text="Every group", style="Fact.TLabel").pack(anchor="w")
        words(f"{YOURS}: Pulse may change it in Automatic, and in Hybrid it is yours alone. {ITS}: Pulse has it in Hybrid too. {PROTECTED}: never touched, in no mode. "
              "Lowest and highest brightness hold only in scenes Pulse takes: your faders and GO are never held back, and a light that is off stays off.")
        there = group_paths.all_groups(app.patch.fixtures.values())
        gone = [g for g in dict.fromkeys((*settings["protected"], *settings["rules"])) if g not in there]
        self.lines, rows = {}, ttk.Frame(box)
        rows.pack(fill="x", pady=(0, 12))
        for column, head in enumerate(("Group", "Who has it", "Lowest %", "Highest %", "With the music", "How often", "How much %")):
            ttk.Label(rows, text=head, style="Muted.TLabel").grid(row=0, column=column, sticky="w", padx=(0, 8))
        for n, group in enumerate((*there[:120], *gone), 1):
            rule = settings["rules"].get(group, {})
            line = self.lines[group] = {
                "who": tk.StringVar(window, PROTECTED if group in settings["protected"] else ITS if group in settings["own"] else YOURS),
                "least": tk.StringVar(window, f"{rule.get('least', 0):g}"), "most": tk.StringVar(window, f"{rule.get('most', 100):g}"),
                "shape": tk.StringVar(window, rule.get("shape", COMMON)), "every": tk.StringVar(window, rule.get("every", COMMON)),
                "depth": tk.StringVar(window, f"{rule['depth'] * 100:g}" if "depth" in rule else "")}
            steps = group.count(group_paths.BETWEEN)
            name = "    " * steps + group.split(group_paths.BETWEEN)[-1] + ("  (not in this show now)" if group in gone else "")
            ttk.Label(rows, text=name, wraplength=ds.px(200), justify="left").grid(row=n, column=0, sticky="w", padx=(0, 8), pady=3)
            ttk.Combobox(rows, textvariable=line["who"], values=WHO, state="readonly", width=11).grid(row=n, column=1, padx=(0, 8))
            for column, what in ((2, "least"), (3, "most")):
                ttk.Spinbox(rows, textvariable=line[what], from_=0, to=100, increment=5, width=5).grid(row=n, column=column, sticky="w", padx=(0, 8))
            ttk.Combobox(rows, textvariable=line["shape"], values=(COMMON, *auto_lights.SHAPES), state="readonly", width=9).grid(row=n, column=4, padx=(0, 8))
            ttk.Combobox(rows, textvariable=line["every"], values=(COMMON, *auto_lights.EVERY), state="readonly", width=15).grid(row=n, column=5, padx=(0, 8))
            ttk.Spinbox(rows, textvariable=line["depth"], from_=0, to=round(auto_lights.DEEPEST * 100), increment=5, width=5).grid(row=n, column=6, sticky="w")
        rows.columnconfigure(0, weight=1, minsize=ds.px(170))
        if not self.lines:
            words("This show has no lights yet. Patch them first.")
        elif len(there) > 120:
            words(f"Only the first 120 of {len(there)} groups are shown. What is set for the others stays.")
        words(f"“{COMMON}” and an empty box: like all groups that follow the music. A group inside another one may have its own line; the nearest one counts.")

        self.scenes = dict(scenes_of(app))
        names = {key: name for name, key in self.scenes.items()}
        ttk.Label(box, text="When the sound is lost", style="Fact.TLabel").pack(anchor="w")
        line = ttk.Frame(box)
        line.pack(fill="x", pady=(2, 10))
        self.lost, self.after = tk.StringVar(window, names.get(settings["lost"]["scene"], STAYS)), tk.StringVar(window, f"{settings['lost']['after']:g}")
        ttk.Combobox(line, textvariable=self.lost, values=(STAYS, *self.scenes), state="readonly", width=30).pack(side="left")
        ttk.Label(line, text="after this many seconds without sound", style="Muted.TLabel").pack(side="left", padx=10)
        ttk.Spinbox(line, textvariable=self.after, from_=2, to=600, width=5).pack(side="left")

        ttk.Label(box, text="When this is heard, propose", style="Fact.TLabel").pack(anchor="w")
        words("Pulse guesses these by fixed rules. A part of your order of service with a scene of its own comes first.")
        grid = ttk.Frame(box)
        grid.pack(fill="x", pady=(0, 6))
        linked = {link["words"]: link["scene"] for link in settings["links"] if link["of"] == auto_lights.HEARD}
        self.moments = {}
        for n, moment in enumerate(MOMENTS):
            variable = self.moments[moment] = tk.StringVar(window, names.get(linked.get(moment), NOTHING))
            ttk.Label(grid, text=moment).grid(row=n // 2, column=n % 2 * 2, sticky="w", padx=(0, 8), pady=3)
            ttk.Combobox(grid, textvariable=variable, values=(NOTHING, *self.scenes), state="readonly", width=26).grid(row=n // 2, column=n % 2 * 2 + 1, sticky="w", padx=(0, 20))

        self.problem = ttk.Label(self.sheet.keys, style="Status.TLabel", wraplength=ds.px(560), justify="left")
        self.problem.pack(side="left", fill="x", expand=True)
        ttk.Button(self.sheet.keys, text="Keep", style="Primary.Compact.TButton", command=self.keep).pack(side="right")
        ttk.Button(self.sheet.keys, text="Cancel", style="Compact.TButton", command=window.destroy).pack(side="right", padx=8)
        self.sheet.fit()

    def found(self):
        """The settings as they stand in the window; ValueError in words for the person."""
        settings = self.deck.settings
        kept = lambda what: [g for g in settings[what] if g not in self.lines]
        rules = {g: r for g, r in settings["rules"].items() if g not in self.lines}

        def percent(group, what, words):
            try:
                return float(self.lines[group][what].get())
            except ValueError:
                raise ValueError(f"{group}: {words} is not a number") from None
        for group, line in self.lines.items():
            rule = {"least": percent(group, "least", "the lowest brightness"), "most": percent(group, "most", "the highest brightness")}
            for what in ("shape", "every"):
                if line[what].get() != COMMON:
                    rule[what] = line[what].get()
            if line["depth"].get().strip():
                rule["depth"] = percent(group, "depth", "how much it follows") / 100
            rules[group] = rule
        try:
            after = float(self.after.get())
        except ValueError:
            raise ValueError("The seconds without sound are not a number") from None
        links = [link for link in settings["links"] if link["of"] != auto_lights.HEARD]
        links += [{"words": moment, "of": auto_lights.HEARD, "scene": self.scenes[v.get()]} for moment, v in self.moments.items() if v.get() in self.scenes]
        return {"own": [*kept("own"), *(g for g, line in self.lines.items() if line["who"].get() == ITS)],
                "protected": [*kept("protected"), *(g for g, line in self.lines.items() if line["who"].get() == PROTECTED)],
                "rules": rules, "links": links, "lost": {"after": after, "scene": self.scenes.get(self.lost.get())}}

    def keep(self):
        if not self.app.command_allowed("record"):
            say(self.problem, "Sign in with an account that can record.")
            return False
        try:
            self.deck.change(**self.found())
        except ValueError as error:
            say(self.problem, str(error))
            return False
        if self.deck.auto.mode == "Hybrid" and not self.deck.own():
            self.deck.choose("Off")                              # it has nothing left: say so by standing still
        self.window.destroy()
        self.page.refresh()
        return True


class HearingWindow:
    SECONDS, EVERY = 60, 250

    def __init__(self, app, page):
        from music_workspace import Sheet
        self.app, self.page, self.deck = app, page, page.deck
        self.sheet = Sheet(app, "What Pulse hears", 640)
        window, box = self.window, self.box = self.sheet.window, self.sheet.box
        self.past = deque(maxlen=self.SECONDS * 1000 // self.EVERY)          # (when, strength, on the beat?)
        self.now = ttk.Label(box, style="Status.TLabel", wraplength=ds.px(590), justify="left")
        self.now.pack(anchor="w", pady=(0, 8))
        ttk.Label(box, text="Strength, the last minute", style="Fact.TLabel").pack(anchor="w")
        self.line = tk.Canvas(box, height=ds.px(120), width=ds.px(590), background="#0b1323", highlightthickness=0, borderwidth=0)
        self.line.pack(fill="x", pady=(2, 10))
        ttk.Label(box, text="Bass, middle and high", style="Fact.TLabel").pack(anchor="w")
        self.bars = tk.Canvas(box, height=ds.px(66), width=ds.px(590), background="#0b1323", highlightthickness=0, borderwidth=0)
        self.bars.pack(fill="x", pady=(2, 10))
        ttk.Label(box, text="What it noticed", style="Fact.TLabel").pack(anchor="w")
        self.noticed = ttk.Label(box, style="Muted.TLabel", justify="left", wraplength=ds.px(590), text="\n" * 4)
        self.noticed.pack(anchor="w", pady=(2, 10))
        ttk.Label(box, text="Tempo by hand", style="Fact.TLabel").pack(anchor="w")
        row = ttk.Frame(box)
        row.pack(fill="x", pady=(2, 4))
        self.bpm = tk.StringVar(window)
        entry = ttk.Entry(row, textvariable=self.bpm, width=8)
        entry.pack(side="left")
        entry.bind("<Return>", lambda _e: self.use())
        ttk.Label(row, text="beats a minute", style="Muted.TLabel").pack(side="left", padx=8)
        ttk.Button(row, text="Use it", width=0, style="Compact.TButton", command=self.use).pack(side="left")
        ttk.Button(row, text="Let Pulse listen", width=0, style="Compact.TButton", command=self.forget).pack(side="left", padx=8)
        self.said = ttk.Label(box, style="Muted.TLabel", wraplength=ds.px(590), justify="left",
                              text="These are guesses by fixed rules, not artificial intelligence. Nothing is recorded or sent.")
        self.said.pack(anchor="w")
        ttk.Button(self.sheet.keys, text="Close", style="Primary.Compact.TButton", command=window.destroy).pack(side="right")
        self.look()
        self.sheet.fit()

    def use(self):
        try:
            bpm = self.deck.set_tempo(float(self.bpm.get().replace(",", ".")))
        except ValueError as error:
            say(self.said, "That is not a number." if "float" in str(error) else str(error))
            return
        say(self.said, f"{bpm:g} beats a minute, counted from now. With sound, Pulse looks for this tempo in it; tap to set the first beat.")

    def forget(self):
        self.deck.forget_taps()
        say(self.said, "Pulse finds the tempo by itself again.")

    def look(self):
        try:
            self.draw()
            self.window.after(self.EVERY, self.look)
        except tk.TclError:                                     # the window was closed
            pass

    def draw(self):
        deck, now = self.deck, self.deck.clock()
        sound, heard, shape = deck._sound(now), deck.heard(now), deck.shape
        kind = f"{shape.kind}, {shape.sure * 100:.0f} % sure" if shape.kind else "listening…"
        beat = f"{heard['bpm']:.1f} beats a minute, {heard['sure'] * 100:.0f} % sure" if heard is not None and heard["bpm"] else "no steady beat"
        say(self.now, f"{kind} · {beat} · {sound['level']:.0f} dB" if sound is not None else f"No sound input is open. Choose one on the page with “Input…”.{' Tempo: ' + beat + '.' if heard is not None else ''}")
        if sound is not None:
            self.past.append((now, sound["strength"]))
        line, wide, high = self.line, max(2, self.line.winfo_width()), max(2, self.line.winfo_height())
        x = lambda at: wide * (1 - (now - at) / self.SECONDS)
        line.delete("all")
        for part in (.25, .5, .75):
            line.create_line(0, high * part, wide, high * part, fill=M.border)
        points = [(x(at), high - 2 - value * (high - 6)) for at, value in self.past if 0 <= now - at <= self.SECONDS]
        if len(points) > 1:
            line.create_line(*(c for p in points for c in p), fill=M.accent, width=2)
        recent = [entry for entry in shape.history if 0 <= now - entry[0] <= self.SECONDS]
        for at, what, _sure in recent:
            line.create_line(x(at), 0, x(at), high, fill=WARN, dash=(3, 3))
            line.create_text(min(x(at) + 4, wide - ds.px(60)), 4, text=what, anchor="nw", fill=M.text, font=str(ds.font("secondary")))
        bars, wide = self.bars, max(2, self.bars.winfo_width())
        bars.delete("all")
        step, left = ds.px(22), ds.px(70)
        for n, (name, key) in enumerate((("Bass", "bass"), ("Middle", "middle"), ("High", "high"))):
            share = max(0.0, min(1.0, sound[key])) if sound is not None else 0.0
            bars.create_text(8, step * (n + .5), text=name, anchor="w", fill=M.text, font=str(ds.font("secondary")))
            bars.create_rectangle(left, step * n + 4, left + max(0, wide - left - 8) * share, step * (n + 1) - 4, fill=M.accent, outline="")
        clock = lambda at: time.strftime("%H:%M:%S", time.localtime(time.time() - (now - at)))
        lines = [f"{clock(at)}  {what}, {sure * 100:.0f} % sure" for at, what, sure in list(shape.history)[-5:][::-1]]
        say(self.noticed, "\n".join([*lines, *[""] * (5 - len(lines))] if lines else ["Nothing yet.", "", "", "", ""]))
