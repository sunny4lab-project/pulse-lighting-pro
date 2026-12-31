"""Music and automation (Figma 95:1340): what is heard, what it proposes, the order of service, and light that follows the music.

The page shows and changes; music_deck does the work, also while another page is open. It never opens a sound input by itself."""
import time
import tkinter as tk
from tkinter import ttk

import auto_lights
import design_system as ds
import ui_kit
from atmosphere import KINDS
from workbench import GOOD, WARN, Choices, Page, Table, card, field, room_for, say, side_by_side, tell
from workspace_layout import FitScroll, M, menu_button

CAPTION = "Music and Automation"
FROM_MUSIC, NEXT_WORDS = "from the music", "Next part of the service"
A_SCENE = {kind: f"a {kind.lower()} scene" for kind in KINDS}


def name_of(app, key):
    return app.cue_names.get(tuple(key)) or f"Bank {key[0]} · {key[1] + 1}"


def scenes_of(app):
    """[(words, key)], every name only once."""
    found, seen = [], {}
    for key in sorted(app.cues):
        name = name_of(app, key)
        seen[name] = seen.get(name, 0) + 1
        found.append((name if seen[name] == 1 else f"{name} ({key[0]}/{key[1] + 1})", key))
    return found


class MusicPage:
    def __init__(self, tabs, app):
        self.app, self.deck = app, app.music
        self.loading, self.drawn_events, self.drawn_scenes, self.drawn_groups = False, None, None, None
        self.happened, self.was_held, self.logged, self.told = [], "", 0, 0.0
        page = self.page = Page(tabs, CAPTION, "Operate / automation", "Music and automation", "It listens and proposes scenes you made · you decide · blackout is never released by it", 760)
        self.over_key = page.key("Take over now", self.take_over, primary=True)
        self.modes = {}
        for mode in reversed(auto_lights.SHOWN):
            self.modes[mode] = page.key(mode, lambda m=mode: self.choose(m))
        self.modes["Hybrid"] = ttk.Button(page.actions, text="Hybrid", style="Compact.TButton", command=lambda: self.choose("Hybrid"))       # shown when a group is Pulse's own
        body = page.body
        top = ttk.Frame(body)
        top.grid(row=0, column=0, columnspan=3, sticky="ew")
        self.figures = ui_kit.metric_row(top, ("Tempo", "It sounds like", "Strength of the music", "Next change"), padx=0)
        offers, order, follow, scenes, sound = (card(body, t) for t in ("What it proposes", "Order of service", "Lights follow the music", "Scenes it may use", "Sound and other programs"))
        side_by_side(body, (offers, order, follow, scenes, sound), [
            (1080, ((0, 0, 1), (0, 1, 1), (0, 2, 1), (1, 0, 2), (1, 2, 1)), (0, 0, 340), (1,)),
            (0, ((0, 0, 2), (1, 0, 1), (1, 1, 1), (2, 0, 2), (3, 0, 2)), (0, 0), (2,))], row=1)

        # What it proposes
        ttk.Button(offers.head, text="Groups and safety…", width=0, style="Compact.TButton", command=self.open_groups).pack(side="right")
        self.offer_box = ttk.Frame(offers)
        self.offer_box.pack(fill="x")
        self.fade = tk.DoubleVar(body, 4.0)
        ui_kit.slider(offers, "Fade into the scene, s", self.fade, 0, 15, .5)
        self.events = ttk.Frame(offers)
        self.events.pack(fill="x", pady=(9, 0))
        room_for(ttk.Label(offers, style="Muted.TLabel", text=f"GO, STOP, blackout or a changed value stops it for {auto_lights.HANDS_OFF:.0f} s."), offers).pack(side="bottom", fill="x")

        # Order of service
        keys = ttk.Frame(order)
        self.table = Table(order, [("Part", 150), ("Scene", 132), ("Min", 46)], rows=5, pick=lambda names, _more: names and self.go_to(names[-1]), empty="No order yet. Without one everything follows the music.")
        room_for(ttk.Label(order, style="Muted.TLabel", text="Parts without a scene follow the music."), order).pack(side="bottom", fill="x")
        keys.pack(side="bottom", fill="x", pady=(9, 9))
        self.table.pack(fill="both", expand=True)
        self.next_key = ttk.Button(keys, text="Next part", style="Primary.Compact.TButton", command=self.next_part)
        self.next_key.pack(side="left")
        ttk.Button(keys, text="Edit order…", style="Compact.TButton", command=self.edit_order).pack(side="left", padx=(8, 0))

        # Lights follow the music
        ttk.Button(follow.head, text="More…", width=0, style="Compact.TButton", command=lambda: FollowWindow(app, self)).pack(side="right")
        self.on = Choices(follow, ("Off", "On"), "Off", lambda v: self.set_follow(on=v == "On"))
        self.every = menu_button(self.on.row, "Every beat", lambda: [(name, lambda n=name: self.set_follow(every=n)) for name in auto_lights.EVERY], style="Compact.TButton")
        self.every.configure(width=0)
        self.every.pack(side="left", pady=(0, 6))
        ttk.Label(follow, text="Groups", style="Fact.TLabel").pack(anchor="w", pady=(2, 4))
        self.group_box = ttk.Frame(follow)
        self.group_box.pack(fill="x")
        ttk.Label(follow, text="How", style="Fact.TLabel").pack(anchor="w", pady=(2, 4))
        self.shape = Choices(follow, auto_lights.SHAPES, "Pulse", lambda v: self.set_follow(shape=v))
        self.depth = tk.IntVar(body, 30)
        ui_kit.slider(follow, "How much, %", self.depth, 0, round(auto_lights.DEEPEST * 100), 1)
        room_for(ttk.Label(follow, style="Muted.TLabel", text=f"It only takes light away, never adds. At most {auto_lights.FASTEST_BLOWS:.0f} times a second."), follow).pack(fill="x", pady=(6, 0))

        # Scenes it may use
        self.scene_box = ttk.Frame(scenes)
        self.scene_box.pack(fill="both", expand=True)

        # Sound and other programs
        ttk.Button(sound.head, text="What Pulse hears…", width=0, style="Compact.TButton", command=self.open_hearing).pack(side="right")
        self.level = tk.Canvas(sound, height=ds.px(12), width=1, background=M.canvas if hasattr(M, "canvas") else "#0b1323", highlightthickness=0, borderwidth=0)
        self.level_words = ui_kit.fact_row(sound, "Sound level")
        self.level.pack(fill="x", pady=(0, 4))
        self.facts = {name: ui_kit.fact_row(sound, name) for name in ("Sound input", "Music program", "Slides")}
        keys = ttk.Frame(sound)
        keys.pack(fill="x", pady=(8, 0))
        ttk.Button(keys, text="Input…", width=0, style="Compact.TButton", command=self.choose_input).pack(side="left")
        self.tap_key = ttk.Button(keys, text="Tap tempo", width=0, style="Compact.TButton", command=self.tap)
        self.tap_key.pack(side="left", padx=(6, 0))
        ttk.Button(keys, text="Programs…", width=0, style="Compact.TButton", command=lambda: ProgramsWindow(app, self)).pack(side="left", padx=(6, 0))
        self.said = room_for(ttk.Label(sound, style="Muted.TLabel"), sound)

        self.fade.trace_add("write", lambda *_: self.settle())
        self.depth.trace_add("write", lambda *_: self.settle())
        page.every(200, self.refresh)

    # ----- a person chooses -----
    def tell(self, words):
        """A line under the sound keys, for ten seconds."""
        tell(self.said, words, pady=(6, 0))
        self.told = time.monotonic()

    def choose(self, mode):
        if not self.deck.choose(mode):
            self.tell("Sign in with an account that can run playback.")
        self.refresh()

    def take_over(self):
        auto = self.deck.auto
        if auto.held_until is not None:
            self.deck.give_back()
        else:
            auto.take_over()
        self.refresh()

    def change(self, **more):
        if not self.app.command_allowed("record"):
            return False
        try:
            self.deck.change(**more)
        except ValueError as error:
            self.tell(str(error))
            return False
        return True

    def set_follow(self, **more):
        self.change(follow={**self.deck.settings["follow"], **more})
        self.refresh()

    def settle(self):
        if self.loading:
            return
        try:
            fade, depth = float(self.fade.get()), self.depth.get() / 100
        except (tk.TclError, ValueError):
            return
        settings = self.deck.settings
        if (fade, depth) != (settings["fade"], settings["follow"]["depth"]):
            self.change(fade=fade, follow={**settings["follow"], "depth": depth})

    def take(self):
        self.deck.take()
        self.refresh()

    def dismiss(self):
        self.deck.auto.dismiss()
        self.refresh()

    def tap(self):
        bpm = self.deck.tap()
        self.tell(f"{bpm:.0f} beats a minute, as tapped" if bpm else "Go on: four taps or more, in time.")

    def next_part(self):
        auto = self.deck.auto
        self.go_to(0 if auto.at is None else auto.at + 1)

    def go_to(self, number):
        if self.app.command_allowed("play"):
            self.deck.auto.go_to(number)
            if self.deck.auto.item() is not None and self.deck.auto.item()["scene"] is None and self.deck.auto.offer is None:
                self.deck.think_again()
        self.refresh()

    # ----- what is shown -----
    def figure(self, name, value, detail):
        say(self.figures[name].value, value)
        say(self.figures[name].detail, detail)

    def refresh(self):
        deck, auto = self.deck, self.deck.auto
        settings, now = deck.settings, deck.clock()
        heard, held = deck.heard(now), deck.why_held(now)
        for mode, key in self.modes.items():
            say(key, mode, style="Active.Compact.TButton" if mode == auto.mode else "Compact.TButton")
        hybrid, wanted = self.modes["Hybrid"], bool(settings["own"]) or auto.mode == "Hybrid"
        if wanted and not hybrid.winfo_manager():
            hybrid.pack(side="right", padx=(8, 0), before=self.modes["Automatic"])
        elif not wanted and hybrid.winfo_manager():
            hybrid.pack_forget()
        say(self.over_key, "Give it back" if auto.held_until is not None else "Take over now", state="normal" if auto.mode != "Off" else "disabled")
        # the figures
        if heard is None:
            self.figure("Tempo", "—", "No sound input is open")
        elif heard["bpm"] is None:
            self.figure("Tempo", "—", "silent" if heard["silent"] else "no steady beat")
        else:
            self.figure("Tempo", f"{heard['bpm']:.0f}", {"MIDI clock": "from the MIDI clock", "tapped": "as tapped"}.get(heard["from"], "steady" if heard["sure"] > .6 else "not quite sure"))
        listening = heard is not None and heard["from"] != "tapped" or deck._sound(now) is not None
        if deck.guess.kind is None or not listening:
            self.figure("It sounds like", "—", "listening…" if listening else "nothing is heard")
        else:
            self.figure("It sounds like", deck.guess.kind, deck.guess.reason)
        self.figure("Strength of the music", f"{heard['strength'] * 100:.0f} %" if deck._sound(now) is not None else "—", "against the last minute")
        wait = settings["least_seconds"] - (now - auto.changed_at) if auto.changed_at is not None else 0
        self.figure("Next change", "Off" if auto.mode == "Off" else "By you" if auto.mode == "Suggest" else "Stopped" if held else f"Not before {wait:.0f} s" if wait > 0 else "Any time",
                    held or ("It does nothing" if auto.mode == "Off" else f"at least {settings['least_seconds']:.0f} s between two scenes" if auto.mode in auto_lights.BY_ITSELF else "It only proposes"))
        # what is chosen
        self.loading = True
        for variable, value in ((self.fade, settings["fade"]), (self.depth, round(settings["follow"]["depth"] * 100))):
            if variable.get() != value:
                variable.set(value)
        self.loading = False
        follow = settings["follow"]
        self.on.show("On" if follow["on"] else "Off")
        self.shape.show(follow["shape"])
        say(self.every, f"{follow['every']}  ▾" if "▾" in str(self.every.cget("text")) else follow["every"])
        self.show_groups(follow["groups"])
        self.show_events(held)
        self.show_scenes()
        rows = [(n, (item["name"], name_of(self.app, item["scene"]) if item["scene"] else A_SCENE.get(item["kind"], FROM_MUSIC), f"{item['minutes']:g}"), {}) for n, item in enumerate(settings["order"])]
        self.table.show(rows, () if auto.at is None else (auto.at,))
        last = auto.at is not None and auto.at >= len(rows) - 1
        say(self.next_key, "Begin" if auto.at is None else "Next part", state="disabled" if not rows or last else "normal")
        self.show_sound(deck._sound(now))
        if self.told and time.monotonic() - self.told > 10:
            self.told = 0.0
            tell(self.said, "")

    def show_groups(self, chosen):
        import group_paths
        names = [g for g in group_paths.all_groups(self.app.patch.fixtures.values())]
        now = tuple(names), tuple(chosen), ds.SYSTEM.scale
        if now == self.drawn_groups:
            return
        self.drawn_groups = now
        for child in self.group_box.winfo_children():
            child.destroy()
        shown = [g for g in names if g in chosen] + [g for g in names if g not in chosen]
        flip = lambda g: self.set_follow(groups=[x for x in self.deck.settings["follow"]["groups"] if x != g] if g in self.deck.settings["follow"]["groups"] else [*self.deck.settings["follow"]["groups"], g])
        keys = Choices(self.group_box, tuple(shown[:5]), None, flip)
        for g in shown[:5]:
            if g in chosen:
                keys.keys[g].configure(style="Active.Compact.TButton")
        if len(shown) > 5:
            menu_button(keys.row, f"{len(shown) - 5} more", lambda: [(g, lambda g=g: flip(g)) for g in shown[5:45]], style="Compact.TButton").pack(side="left", pady=(0, 6))

    # ----- proposals and what happened -----
    def notice(self, parent, colour, title, more, *keys):
        box = ui_kit.outlined(parent, background=M.raised, highlightthickness=1, highlightbackground=M.border, highlightcolor=M.border)
        box.pack(fill="x", pady=(0, 9))
        tk.Frame(box, background=colour, width=ds.px(8), height=ds.px(24)).pack(side="left", padx=(10, 10), pady=12)
        for words, command, primary in keys:
            ttk.Button(box, text=words, width=0, style="Primary.Compact.TButton" if primary else "Compact.TButton", command=command).pack(side="right", padx=(0, 8), pady=8)
        text = tk.Frame(box, background=M.raised)
        text.pack(side="left", fill="x", expand=True, pady=6)
        for words, role, shade in ((title, "label.bold", M.text), (more, "secondary", M.muted)):
            line = tk.Label(text, text=words, background=M.raised, foreground=shade, font=str(ds.font(role)), anchor="w", justify="left", width=1)
            line.pack(fill="x")
            line.bind("<Configure>", lambda e, l=line: str(l.cget("wraplength")) != str(e.width - 4) and l.configure(wraplength=max(60, e.width - 4)))

    def show_events(self, held):
        auto = self.deck.auto
        clock = lambda at: time.strftime("%H:%M:%S", time.localtime(time.time() - (self.deck.clock() - at)))
        if len(auto.log) != self.logged:
            if len(auto.log) > self.logged:
                at, scene, how, why = auto.log[-1]
                self.happened = [(GOOD, f"{clock(at)}  {name_of(self.app, scene)}", ("taken by itself" if how == "by itself" else "taken by you") + (f" · {why[:1].lower()}{why[1:]}" if why else "")), *self.happened][:6]
            self.logged = len(auto.log)
        short = auto.why_held if auto.held_until is not None else ""
        if short and short != self.was_held:
            self.happened = [(WARN, f"{time.strftime('%H:%M:%S')}  Stopped", short[:1].upper() + short[1:]), *self.happened][:6]
        self.was_held = short
        offer = (name_of(self.app, auto.offer[0]), auto.offer[1]) if auto.offer is not None else None
        now = offer, tuple(self.happened[:2]), auto.mode, held if offer is None and auto.held_until is None else ""
        if now == self.drawn_events:
            return
        self.drawn_events = now
        for child in (*self.offer_box.winfo_children(), *self.events.winfo_children()):
            child.destroy()
        if offer is not None:
            self.notice(self.offer_box, M.accent, *offer, ("Take it", self.take, True), ("Not now", self.dismiss, False))
        else:
            self.notice(self.offer_box, M.border, "Nothing now", {"Off": "Choose Suggest or Automatic above to begin.", "Suggest": "When the music changes, a scene you ticked is proposed here.",
                                                                "Automatic": "When the music changes, it takes a scene you ticked.", "Hybrid": "When the music changes, its own groups take a scene you ticked."}[auto.mode] if not now[3] else now[3])
        for colour, title, more in self.happened[:2]:
            self.notice(self.events, colour, title, more)

    # ----- the scenes -----
    def show_scenes(self):
        chosen = self.deck.settings["scenes"]
        now = tuple((k, tuple((key, name_of(self.app, key)) for key in chosen.get(k, ()))) for k in KINDS), len(self.app.cues), ds.SYSTEM.scale
        if now == self.drawn_scenes:
            return
        self.drawn_scenes = now
        for child in self.scene_box.winfo_children():
            child.destroy()
        import responsive
        for kind, keys in now[0]:
            line = ttk.Frame(self.scene_box)
            line.pack(fill="x")
            ttk.Label(line, text=kind, style="Fact.TLabel", width=11).pack(side="left", anchor="n", pady=(7, 0))
            holder, row = responsive.shelf(line)
            holder.pack(side="left", fill="x", expand=True)
            for key, name in keys:
                ttk.Button(row, text=name, width=0, style="Active.Compact.TButton", command=lambda k=kind, c=key: self.untick(k, c)).pack(side="left", padx=(0, 6), pady=(0, 3))
            more = menu_button(row, "+", lambda k=kind: self.more_scenes(k), style="Compact.TButton")
            more.configure(width=0)
            more.pack(side="left", pady=(0, 3))

    def more_scenes(self, kind):
        used = self.deck.settings["scenes"].get(kind, [])
        free = [(words, lambda c=key: self.tick(kind, c)) for words, key in scenes_of(self.app) if key not in used]
        return free[:60] or [("No other scene: record one first", lambda: None)]

    def tick(self, kind, key):
        scenes = self.deck.settings["scenes"]
        self.change(scenes={**scenes, kind: [*scenes.get(kind, []), key]})
        self.refresh()

    def untick(self, kind, key):
        scenes = self.deck.settings["scenes"]
        if self.change(scenes={**scenes, kind: [k for k in scenes.get(kind, []) if k != key]}):
            self.tell(f"{name_of(self.app, key)} is no longer used for {kind.lower()}. The scene itself stays.")
        self.refresh()

    # ----- sound -----
    def show_sound(self, sound):
        app, audio = self.app, self.app.audio
        level = sound["level"] if sound is not None else -100
        say(self.level_words, f"{level:.0f} dB" if level > -90 else "silent" if sound is not None else "—")
        self.level.delete("all")
        share = max(0.0, min(1.0, (level + 60) / 60))
        if share:
            self.level.create_rectangle(0, 0, self.level.winfo_width() * share, ds.px(12), fill=WARN if level > -3 else M.accent, outline="")
        say(self.facts["Sound input"], audio.connection() if audio.stream is not None else "Closed")
        if audio.music_problem:
            self.tell(f"Pulse cannot listen for the beat: {audio.music_problem}")
        sync = app.sync
        clock = sync.source == "MIDI Clock"
        say(self.facts["Music program"], ("Stopped" if sync.transport == "stopped" else f"MIDI clock, {sync.tempo():.0f}" if sync.tempo() else "MIDI clock: waiting") if clock
            else "MIDI is open" if app.midi_input.port is not None else "Not connected")
        slide = self.deck.slide()
        state = self.deck.slides.state if self.deck.slides.on else " · ".join(w for w in slide[:2] if w) if slide else "Not connected"
        say(self.facts["Slides"], state if len(state) <= 30 else state[:29] + "…")

    def open_groups(self):
        import automation_windows
        return automation_windows.GroupsWindow(self.app, self)

    def open_hearing(self):
        import automation_windows
        return automation_windows.HearingWindow(self.app, self)

    def choose_input(self):
        InputWindow(self.app, self)

    def edit_order(self):
        OrderWindow(self.app, self)


class Sheet:
    """A window as tall as what stands in it, but never taller than the screen: then its middle scrolls and its keys stay in sight."""

    def __init__(self, app, title, width):
        window = self.window = tk.Toplevel(app.r)
        window.title(title)
        window.transient(app.r)
        self.wide, self.size = width, ""
        window.minsize(ds.px(420), ds.px(240))
        self.keys = ttk.Frame(window, padding=(16, 8, 16, 16))
        self.keys.pack(side="bottom", fill="x")
        self.scroll = FitScroll(window, sideways=False, background=M.panel)
        self.scroll.shell.pack(side="top", fill="both", expand=True)
        self.box = ttk.Frame(self.scroll.content, padding=(16, 16, 16, 4))
        self.box.pack(fill="both", expand=True)

    def fit(self):
        """Now, and again when rows of keys have found their lines: before that they ask for far too much height."""
        self._fit()
        for wait in (60, 250):
            self.window.after(wait, self._fit)

    def _fit(self):
        window = self.window
        if not window.winfo_exists():
            return
        window.update_idletasks()
        high = min(self.box.winfo_reqheight() + self.keys.winfo_reqheight() + 4, window.winfo_screenheight() - ds.px(120))
        size = f"{max(ds.px(self.wide), self.box.winfo_reqwidth() + 4)}x{high}"
        if size != self.size:                                  # asking again for the same size makes macOS lay the window out again
            self.size = size
            window.geometry(size)


class InputWindow:
    """Which sound is listened to. Nothing is opened before "Listen" is pressed, and nothing is recorded."""

    def __init__(self, app, page):
        self.app, self.page = app, page
        window = self.window = tk.Toplevel(app.r)
        window.title("Sound input")
        window.transient(app.r)
        box = ttk.Frame(window, padding=16)
        box.pack(fill="both", expand=True)
        self.device, self.channel, self.found = tk.StringVar(window), tk.StringVar(window, str(app.audio_channel.get())), {}
        self.words = ttk.Label(box, style="Muted.TLabel", wraplength=ds.px(420), justify="left")
        try:
            self.found = {"The computer's usual input": None, **{name: number for number, name in app.audio.devices()}}
        except Exception as error:                              # no driver, or the system refuses
            missing = isinstance(error, ImportError)
            self.words.configure(text="This copy of Pulse has no sound input part." if missing else f"The sound inputs cannot be listed: {error}")
        self.device.set(next(iter(self.found), ""))
        control = field(box, "Input", self.device, ttk.Combobox, values=list(self.found), state="readonly", width=46)
        control.box.pack(fill="x", pady=(0, 9))
        field(box, "Channel", self.channel, ttk.Spinbox, from_=1, to=256, width=6).box.pack(anchor="w", pady=(0, 9))
        self.words.pack(fill="x", pady=(0, 9))
        if self.found:
            self.words.configure(text="Best is a line from the mixer with the whole band. The sound is only measured: nothing is kept or sent anywhere. macOS asks once whether Pulse may use the input.")
        keys = ttk.Frame(box)
        keys.pack(fill="x")
        self.go = ttk.Button(keys, text="Listen", style="Primary.Compact.TButton", command=self.listen, state="normal" if self.found else "disabled")
        self.go.pack(side="right")
        ttk.Button(keys, text="Stop listening", style="Compact.TButton", command=self.stop, state="normal" if app.audio.stream is not None else "disabled").pack(side="right", padx=8)
        ttk.Button(keys, text="Close", style="Compact.TButton", command=window.destroy).pack(side="left")

    def listen(self):
        try:
            self.app.audio.start(self.found[self.device.get()], int(self.channel.get()))
            self.app.wave_reference.stop()
        except Exception as error:                              # whatever the sound system says is told to the person
            self.words.configure(text=f"That input cannot be opened: {error}")
            return
        self.window.destroy()

    def stop(self):
        self.app.audio.stop()
        self.window.destroy()


class ProgramsWindow:
    """Any presentation program, any music program, signals of any other, and how often scenes may change."""

    def __init__(self, app, page):
        self.app, self.page, self.deck = app, page, page.deck
        self.sheet = Sheet(app, "Other programs", 720)
        window, box = self.window, self.box = self.sheet.window, self.sheet.box
        words = lambda parent, text: ttk.Label(parent, text=text, style="Muted.TLabel", wraplength=ds.px(580), justify="left").pack(anchor="w", pady=(0, 8))

        from presenter_link import PROGRAMS
        self.programs = PROGRAMS
        ttk.Label(box, text="Slides", style="Fact.TLabel").pack(anchor="w")
        words(box, "Pulse only reads which song and which part is on; it cannot change a slide. The network or API access of that program must be on in its settings; the port stands there too. "
                   "Any other program: let it send a MIDI note or OSC with a slide, and press Learn below.")
        program, host, port = app.operator_preferences.get("presenter") or ("ProPresenter 7", "localhost", "50001")
        self.program, self.host, self.port = tk.StringVar(window, program), tk.StringVar(window, host), tk.StringVar(window, str(port))
        line = ttk.Frame(box)
        line.pack(fill="x")
        choice = field(line, "Program", self.program, ttk.Combobox, values=list(PROGRAMS), state="readonly", width=14)
        choice.box.pack(side="left", padx=(0, 10))
        choice.bind("<<ComboboxSelected>>", lambda _e: self.port.set(str(PROGRAMS[self.program.get()].port)))
        field(line, "Address of that computer", self.host, width=18).box.pack(side="left")
        field(line, "Port", self.port, width=8).box.pack(side="left", padx=10)
        self.connect_key = ttk.Button(line, style="Primary.Compact.TButton", command=self.connect)
        self.connect_key.pack(side="left", anchor="s")
        self.status = ttk.Label(box, style="Status.TLabel", wraplength=ds.px(580), justify="left")
        self.status.pack(anchor="w", pady=(6, 8))

        ttk.Label(box, text="What proposes a scene", style="Fact.TLabel").pack(anchor="w")
        words(box, "Song: the name of the presentation. Part: Verse 1, Chorus, Bridge. Signal: a MIDI note, control or program change, or an OSC address, from any program or pedal. "
                   "A part of your order of service that has the name of a presentation begins with it.")
        self.scenes = {**dict(scenes_of(app)), NEXT_WORDS: auto_lights.NEXT}
        self.words_of = {key: name for name, key in self.scenes.items()}
        self.lines, self.rows = [], ttk.Frame(box)
        self.rows.pack(fill="x")
        for link in self.deck.settings["links"]:
            if link["of"] == auto_lights.HEARD:                  # those have their own place: Groups and safety
                continue
            self.lines.append(self.line(link["words"], link["of"], link["scene"]))
        keys = ttk.Frame(box)
        keys.pack(fill="x", pady=(4, 12))
        ttk.Button(keys, text="+  Add", width=0, style="Compact.TButton", command=self.add).pack(side="left")
        self.now_key = ttk.Button(keys, text="+  Add what is on now", width=0, style="Compact.TButton", command=self.add_now)
        self.now_key.pack(side="left", padx=8)
        self.learn_key = ttk.Button(keys, text="Learn a signal", width=0, style="Compact.TButton", command=self.learn)
        self.learn_key.pack(side="left")
        window.bind("<Destroy>", lambda e: setattr(self.deck, "learning", False) if e.widget is window else None)

        ttk.Label(box, text="Music program", style="Fact.TLabel").pack(anchor="w")
        words(box, "Nearly every one can send MIDI clock (often called sync): tempo, start, stop and the place in the song. Let it send to a MIDI port that leads to Pulse, and open that port on Integrations.")
        line = ttk.Frame(box)
        line.pack(fill="x", pady=(0, 12))
        self.clock = tk.BooleanVar(window, app.sync.source == "MIDI Clock")
        ttk.Checkbutton(line, text="Take the beat from the MIDI clock", variable=self.clock, command=self.use_clock).pack(side="left")
        ttk.Button(line, text="Integrations", width=0, style="Compact.TButton", command=self.integrations).pack(side="right")

        line = ttk.Frame(box)
        line.pack(fill="x")
        self.least = tk.StringVar(window, f"{self.deck.settings['least_seconds']:g}")
        ttk.Label(line, text="Seconds between two scenes that Pulse takes by itself, at least", style="Fact.TLabel").pack(side="left")
        ttk.Spinbox(line, textvariable=self.least, from_=5, to=600, width=6).pack(side="left", padx=10)

        self.problem = ttk.Label(box, style="Status.TLabel", wraplength=ds.px(580), justify="left")
        self.problem.pack(anchor="w", pady=(6, 0))
        keys = self.sheet.keys
        ttk.Button(keys, text="Keep", style="Primary.Compact.TButton", command=self.keep).pack(side="right")
        ttk.Button(keys, text="Cancel", style="Compact.TButton", command=window.destroy).pack(side="right", padx=8)
        self.draw()
        self.look()

    def learn(self):
        """The next signal that comes in is taken; press again to give up."""
        self.deck.learned, self.deck.learning = None, not self.deck.learning

    def line(self, words="", of="Part", scene=None):
        return {"words": tk.StringVar(self.window, words), "of": tk.StringVar(self.window, of), "scene": tk.StringVar(self.window, self.words_of.get(scene, next(iter(self.scenes), "")))}

    def add(self):
        if len(self.lines) < 40:
            self.lines.append(self.line())
            self.draw()

    def add_now(self):
        now = self.deck.slide()
        if now is not None:
            self.lines.append(self.line(now[1] or now[0], "Part" if now[1] else "Song"))
            self.draw()

    def draw(self):
        for child in self.rows.winfo_children():
            child.destroy()
        for n, line in enumerate(self.lines):
            ttk.Combobox(self.rows, textvariable=line["of"], values=auto_lights.LINKS, state="readonly", width=6).grid(row=n, column=0, pady=3)
            ttk.Entry(self.rows, textvariable=line["words"], width=22).grid(row=n, column=1, sticky="ew", padx=6)
            ttk.Combobox(self.rows, textvariable=line["scene"], values=list(self.scenes), state="readonly", width=22).grid(row=n, column=2, sticky="ew")
            ttk.Button(self.rows, text="Remove", width=0, style="Compact.TButton", command=lambda i=n: self.drop(i)).grid(row=n, column=3, padx=(6, 0))
        self.rows.columnconfigure((1, 2), weight=1)
        self.sheet.fit()

    def drop(self, at):
        del self.lines[at]
        self.draw()

    def look(self):
        """What the link says, while the window is open."""
        try:
            slides = self.deck.slides
            say(self.connect_key, "Disconnect" if slides.on else "Connect")
            say(self.status, f"{slides.state}: {slides.problem}" if slides.problem else slides.state)
            say(self.now_key, "+  Add what is on now", state="normal" if self.deck.slide() is not None else "disabled")
            say(self.learn_key, "Waiting for a signal…" if self.deck.learning else "Learn a signal", style="Active.Compact.TButton" if self.deck.learning else "Compact.TButton")
            if self.deck.learned:
                self.lines.append(self.line(self.deck.learned, "Signal"))
                self.deck.learned = None
                self.draw()
            self.window.after(300, self.look)
        except tk.TclError:
            pass

    def connect(self):
        if self.deck.slides.on:
            self.deck.slides.stop()
            return
        if not self.app.command_allowed("play"):
            return
        try:
            self.deck.slides.start(self.host.get(), self.port.get(), self.program.get())
        except ValueError as error:
            self.problem.configure(text=str(error))
            return
        self.problem.configure(text="")
        from operator_preferences import save_preferences
        self.app.operator_preferences["presenter"] = [self.deck.slides.program, *self.deck.slides.place]
        try:
            save_preferences(self.app.operator_preferences)
        except OSError:
            pass                                               # only the address is not remembered

    def use_clock(self):
        sync = self.app.sync
        sync.configure("MIDI Clock" if self.clock.get() else "Audio", sync.internal, sync.offset)

    def integrations(self):
        self.window.destroy()
        self.app.select_workspace("Integration Center", "Integrations")

    def keep(self):
        if not self.app.command_allowed("record"):
            return False
        links = [{"words": line["words"].get(), "of": line["of"].get(), "scene": self.scenes.get(line["scene"].get())} for line in self.lines if line["words"].get().strip()]
        links += [link for link in self.deck.settings["links"] if link["of"] == auto_lights.HEARD]
        try:
            self.deck.change(links=links, least_seconds=float(self.least.get()))
        except ValueError as error:
            self.problem.configure(text=str(error) if "float" not in str(error) else "The seconds are not a number.")
            return False
        self.window.destroy()
        self.page.refresh()
        return True


class FollowWindow:
    """Colours and effects in time with the music, and how finely it listens. Every change works at once."""

    def __init__(self, app, page):
        self.app, self.page, self.deck = app, page, page.deck
        self.sheet = Sheet(app, "Lights follow the music", 600)
        window, box = self.window, self.box = self.sheet.window, self.sheet.box
        words = lambda text: ttk.Label(box, text=text, style="Muted.TLabel", wraplength=ds.px(540), justify="left").pack(anchor="w", pady=(0, 6))
        ttk.Label(box, text="Colors", style="Fact.TLabel").pack(anchor="w")
        words("The chosen groups change between color palettes you stored. A pixel look that runs keeps its own colors. Only colors change: no wheel, no brightness, no position.")
        self.palettes = ttk.Frame(box)
        self.palettes.pack(fill="x")
        follow = self.deck.settings["follow"]
        names = sorted(app.palettes.get("Color", {}), key=str.casefold)
        if not names:
            words("No color palette yet. Choose a color in the Programmer and store it under Scenes.")
        self.keys = Choices(self.palettes, tuple(names[:24]), None, self.flip) if names else None
        self.bars = Choices(box, tuple(self.bar_words(b) for b in auto_lights.BARS), self.bar_words(follow["bars"]), self.set_bars)
        self.effects = tk.BooleanVar(window, follow["effects"])
        ttk.Checkbutton(box, text="Running effects keep the tempo", variable=self.effects, command=lambda: self.change(effects=self.effects.get())).pack(anchor="w", pady=(8, 2))
        words("An effect gets the nearest speed that fits the beat. Heads never move faster than you set them.")
        self.sensitivity, self.timing = tk.DoubleVar(window, follow["sensitivity"]), tk.IntVar(window, round(follow["timing"] * 1000))
        ui_kit.slider(box, "Sensitivity: higher for a weak signal", self.sensitivity, .25, 4, .25)
        ui_kit.slider(box, "Light earlier (+) or later (−) than the beat, thousandths of a second", self.timing, -200, 200, 10)
        self.sensitivity.trace_add("write", lambda *_: self.settle())
        self.timing.trace_add("write", lambda *_: self.settle())
        self.presets = menu_button(self.sheet.keys, "Presets", self.preset_items, style="Compact.TButton")
        self.presets.pack(side="left")
        ttk.Button(self.sheet.keys, text="Close", style="Primary.Compact.TButton", command=window.destroy).pack(side="right")
        self.paint()
        self.sheet.fit()

    @staticmethod
    def bar_words(bars):
        return "Every bar" if bars == 1 else f"Every {bars} bars"

    def change(self, **more):
        self.page.set_follow(**more)
        self.paint()

    def preset_items(self):
        import automation_presets as presets
        own = sorted(presets.load(), key=str.casefold)
        return [*((name, lambda n=name: self.preset(n)) for name in (*presets.BUILT_IN, *own)), ("Save as a preset…", self.save_preset),
                *((f"Delete “{name}”", lambda n=name: self.delete_preset(n)) for name in own)]

    def preset(self, name):
        import automation_presets as presets
        if self.app.command_allowed("record"):
            try:
                presets.take(self.deck, name, self.app.palettes.get("Color", {}))
                self.page.tell(f"{name} is used. It switches nothing on.")
            except (ValueError, KeyError) as error:
                self.page.tell(str(error))
        self.page.refresh()
        self.paint()

    def save_preset(self):
        import automation_presets as presets
        from tkinter import simpledialog
        name = simpledialog.askstring("Save as a preset", "Name of the preset", parent=self.window)
        if name:
            try:
                self.page.tell(f"Saved as {presets.save(name, self.deck.settings)}")
            except (ValueError, OSError) as error:
                self.page.tell(str(error))

    def delete_preset(self, name):
        import automation_presets as presets
        try:
            presets.delete(name)
        except OSError as error:
            self.page.tell(str(error))

    def paint(self):
        follow = self.deck.settings["follow"]
        for name, key in (self.keys.keys if self.keys else {}).items():
            say(key, name, style="Active.Compact.TButton" if name in follow["palettes"] else "Compact.TButton")
        self.bars.show(self.bar_words(follow["bars"]))
        self.effects.set(follow["effects"])

    def flip(self, name):
        chosen = self.deck.settings["follow"]["palettes"]
        self.change(palettes=[p for p in chosen if p != name] if name in chosen else [*chosen, name][:12])

    def set_bars(self, words):
        self.change(bars=next(b for b in auto_lights.BARS if self.bar_words(b) == words))

    def settle(self):
        try:
            found = {"sensitivity": float(self.sensitivity.get()), "timing": self.timing.get() / 1000}
        except (tk.TclError, ValueError):
            return
        if any(self.deck.settings["follow"][k] != v for k, v in found.items()):
            self.page.set_follow(**found)


class SetlistWindow:
    """Paste a list; the parts go into the order window, where everything can still be changed."""

    def __init__(self, order):
        self.order = order
        self.sheet = Sheet(order.app, "From a setlist", 560)
        window, box = self.window, self.box = self.sheet.window, self.sheet.box
        ttk.Label(box, text="One line for each part. Minutes and tempo are read when they stand there: “Way Maker 68 bpm”, “Sermon 35 min”. It is read by simple rules on this computer.",
                  style="Muted.TLabel", wraplength=ds.px(510), justify="left").pack(anchor="w", pady=(0, 8))
        self.text = tk.Text(box, height=14, width=50, font=str(ds.font("body")), background="#0b1323", foreground=M.text, insertbackground=M.text, borderwidth=0, highlightthickness=1,
                            highlightbackground=M.border, padx=10, pady=8, wrap="word")
        self.text.pack(fill="both", expand=True)
        self.words = ttk.Label(box, style="Status.TLabel")
        self.words.pack(anchor="w", pady=(6, 0))
        ttk.Button(self.sheet.keys, text="Put into the order", style="Primary.Compact.TButton", command=self.take).pack(side="right")
        ttk.Button(self.sheet.keys, text="Cancel", style="Compact.TButton", command=window.destroy).pack(side="right", padx=8)
        self.sheet.fit()
        self.text.focus_set()

    def take(self):
        import setlist
        order = self.order
        found = setlist.read(self.text.get("1.0", "end"), scenes_of(order.app))
        if not found:
            self.words.configure(text="No line with a name was found.")
            return
        kept = [line for line in order.lines if line["name"].get().strip()]
        order.lines = [*kept, *(order.line(i["name"], i["scene"], i["minutes"], i["kind"]) for i in found)][:setlist.MOST]
        self.window.destroy()
        order.draw()


class OrderWindow:
    """The parts of the service, one line each."""

    def __init__(self, app, page):
        self.app, self.page = app, page
        self.sheet = Sheet(app, "Order of service", 660)
        window, box = self.window, self.box = self.sheet.window, self.sheet.box
        self.scenes = {FROM_MUSIC: None, **{words: kind for kind, words in A_SCENE.items()}, **dict(scenes_of(app))}
        self.words_of = {key: words for words, key in self.scenes.items()}
        self.lines, self.rows = [], ttk.Frame(box)
        head = ttk.Frame(box)
        head.pack(fill="x")
        ttk.Label(head, text="Part, scene and minutes. The minutes are only for you: a part begins when you say so.", style="Muted.TLabel", wraplength=ds.px(520), justify="left").pack(anchor="w", pady=(0, 9))
        self.rows.pack(fill="x")
        self.problem = ttk.Label(box, style="Status.TLabel", wraplength=ds.px(520), justify="left")
        self.problem.pack(fill="x", pady=(6, 0))
        keys = self.sheet.keys
        ttk.Button(keys, text="+  Add part", style="Compact.TButton", command=self.add).pack(side="left")
        ttk.Button(keys, text="From a setlist…", style="Compact.TButton", command=lambda: SetlistWindow(self)).pack(side="left", padx=8)
        ttk.Button(keys, text="Keep", style="Primary.Compact.TButton", command=self.keep).pack(side="right")
        ttk.Button(keys, text="Cancel", style="Compact.TButton", command=window.destroy).pack(side="right", padx=8)
        for item in page.deck.settings["order"]:
            self.lines.append(self.line(item["name"], item["scene"], item["minutes"], item["kind"]))
        if not self.lines:
            self.add()
        self.draw()

    def line(self, name="", scene=None, minutes=5, kind=None):
        return {"name": tk.StringVar(self.window, name), "scene": tk.StringVar(self.window, self.words_of.get(scene) or A_SCENE.get(kind, FROM_MUSIC) if scene is not None else A_SCENE.get(kind, FROM_MUSIC)), "minutes": tk.StringVar(self.window, f"{minutes:g}")}

    def add(self):
        if len(self.lines) < 40:
            self.lines.append(self.line())
            self.draw()

    def draw(self):
        for child in self.rows.winfo_children():
            child.destroy()
        for n, line in enumerate(self.lines):
            ttk.Entry(self.rows, textvariable=line["name"], width=22).grid(row=n, column=0, sticky="ew", pady=3)
            ttk.Combobox(self.rows, textvariable=line["scene"], values=list(self.scenes), state="readonly", width=22).grid(row=n, column=1, sticky="ew", padx=6)
            ttk.Spinbox(self.rows, textvariable=line["minutes"], from_=1, to=600, width=5).grid(row=n, column=2, padx=(0, 6))
            for column, (words, step) in enumerate((("↑", -1), ("↓", 1)), 3):
                ttk.Button(self.rows, text=words, width=2, style="Compact.TButton", command=lambda i=n, s=step: self.move(i, s)).grid(row=n, column=column, padx=(0, 4))
            ttk.Button(self.rows, text="Remove", width=0, style="Compact.TButton", command=lambda i=n: self.drop(i)).grid(row=n, column=5)
        self.rows.columnconfigure((0, 1), weight=1)
        self.sheet.fit()

    def move(self, at, step):
        if 0 <= at + step < len(self.lines):
            self.lines[at], self.lines[at + step] = self.lines[at + step], self.lines[at]
            self.draw()

    def drop(self, at):
        del self.lines[at]
        self.draw()

    def keep(self):
        found = []
        for line in self.lines:
            if not line["name"].get().strip():
                continue
            try:
                minutes = float(line["minutes"].get())
            except ValueError:
                self.problem.configure(text=f"The minutes of {line['name'].get()} are not a number.")
                return False
            chosen = self.scenes.get(line["scene"].get())
            found.append({"name": line["name"].get(), "scene": None if chosen in KINDS else chosen, "minutes": minutes, "kind": chosen if chosen in KINDS else None})
        if not self.app.command_allowed("record"):
            return False
        try:
            self.page.deck.change(order=found)
        except ValueError as error:
            self.problem.configure(text=str(error))
            return False
        self.page.deck.auto.at = None
        self.window.destroy()
        self.page.refresh()
        return True


def build_music(tabs, app):
    app.music_page = MusicPage(tabs, app)
    return app.music_page
