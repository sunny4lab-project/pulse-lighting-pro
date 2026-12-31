"""The Programming page of the Nocturne look (Figma 26:432, small windows 43:635): choose lights on the stage, change what they do, record it.

It is the simple page. "Detailed view" opens the Programmer the other looks have, with its groups and light tiles, aiming pad, knobs, 3D and executors:
nothing of it is gone. Both change the same programmer, through the console's own commands (permission, movement limits, undo)."""
import time
import tkinter as tk
from tkinter import ttk

import design_system as ds
from fluid_text import longest_that_fits
from nocturne_live import ACCENT, BASE, CARD, LINE, MUTED, RAISED, TEXT, WARN, StageMap, say, words
from workspace_layout import menu_button

FAMILIES = (("All controls", ("Dimmer", "Color", "Position", "Beam", "Gobo", "Focus")), ("Color", ("Color",)), ("Position", ("Position",)),
            ("Beam", ("Dimmer", "Beam", "Gobo", "Focus")), ("Raw DMX", ("Dimmer", "Color", "Position", "Beam", "Gobo", "Focus")))
FIRST = ("Dimmer", "Red", "Green", "Blue", "White", "Zoom")               # as drawn; then what else the chosen lights can do
TINTS = {"Red": "#e98a86", "Green": "#81b78e", "Blue": "#9ca8ff", "White": "#eee9df", "Amber": "#ffc18a"}
LOOKED = 256                                                # of so many chosen lights the values are compared


class Control(tk.Frame):
    """One value as a slider with its number. It is sent when the hand lets go, as one step to undo; the arrow keys move it by one hundredth."""

    def __init__(self, parent, name, raw, commit):
        from enterprise_controls import channel_max
        px = ds.SYSTEM.px
        super().__init__(parent, background=RAISED)
        self.name, self.raw, self.commit, self.most = name, raw, commit, channel_max(name)
        self.value, self.held, self.mixed = None, None, False
        head = tk.Frame(self, background=RAISED)
        head.pack(fill="x", padx=px(14), pady=(px(10), 0))
        words(head, name.removeprefix("Emitter "), "label", MUTED, RAISED).pack(side="left")
        self.note = words(head, "", "secondary", WARN, RAISED)
        self.note.pack(side="right")
        self.number = words(self, "–", "figure.nocturne.level", TEXT, RAISED, anchor="w")
        self.number.pack(fill="x", padx=px(14))
        self.track = tk.Canvas(self, height=px(22), width=px(60), background=RAISED, highlightthickness=1, highlightbackground=RAISED, highlightcolor=ACCENT, borderwidth=0, takefocus=1)
        self.track.pack(fill="x", padx=px(6), pady=(px(2), px(8)))
        self.track.bind("<Configure>", lambda _e: self.paint())
        self.track.bind("<Button-1>", self.pull)
        self.track.bind("<B1-Motion>", self.pull)
        self.track.bind("<ButtonRelease-1>", self.let_go)
        for key, step in (("Right", 1), ("Up", 1), ("Left", -1), ("Down", -1), ("Prior", 10), ("Next", -10)):
            self.track.bind(f"<{key}>", lambda _e, s=step: self.nudge(s) or "break")

    def ends(self):
        edge = ds.SYSTEM.px(9)
        return edge, max(edge + 1, self.track.winfo_width() - edge)

    def pull(self, event):
        if self.value is None:
            return
        self.track.focus_set()
        low, high = self.ends()
        self.held = round(self.most * max(0.0, min(1.0, (event.x - low) / (high - low))))
        self.paint()

    def let_go(self, _event=None):
        if self.held is not None:
            value, self.held = self.held, None
            self.commit(self.name, value)

    def nudge(self, step):
        if self.value is not None:
            self.commit(self.name, max(0, min(self.most, self.value + round(step * (self.most / 100 if not self.raw else 1)))))

    def show(self, value, mixed):
        if (value, mixed) != (self.value, self.mixed) or self.held is None and self.track.find_all() == ():
            self.value, self.mixed = value, mixed
            if self.held is None:
                self.paint()

    def paint(self):
        value = self.held if self.held is not None else self.value
        say(self.number, text="–" if value is None else str(value) if self.raw else f"{value / self.most:.0%}", foreground=TEXT if value is not None else MUTED)
        say(self.note, text="mixed" if self.mixed and self.held is None else "")
        c, px = self.track, ds.SYSTEM.px
        c.delete("all")
        (low, high), y = self.ends(), c.winfo_height() / 2
        c.create_line(low, y, high, y, width=px(4), fill=LINE, capstyle="round")
        if value is None:
            return
        at, r = low + (high - low) * value / self.most, px(8)
        if at > low:
            from light_colour import LightColour
            c.create_line(low, y, at, y, width=px(4), fill=LightColour(TINTS[self.name]) if self.name in TINTS else ACCENT, capstyle="round")
        c.create_oval(at - r, y - r, at + r, y + r, fill=TEXT, outline="")


class Programming:
    def __init__(self, page, app):
        self.page, self.app = page, app
        self.on, self.simple, self.family, self.first = False, True, "All controls", 0
        self.box, self.job, self.shown, self.size, self.box_from = None, None, None, None, None
        self.message, self.until = "", 0.0
        self.card, self.points_with = None, None             # the pad for aiming or for colours, on the page with that name
        self.back_key = ttk.Button(app.programmer_actions, text="Simple view", style="Compact.TButton", command=self.back)

    # ----- with the look -----
    def show(self):
        self.on = True
        if self.box is not None:
            self.build()
        if self.job is None:
            self.beat()

    def hide(self):
        self.on = False
        if self.job is not None:
            self.app.r.after_cancel(self.job)
            self.job = None
        if self.box is not None:
            self.box.destroy()
            self.box = self.app.programming_stage = None

    def step(self):
        factor = max(.5, ds.SYSTEM.scale * ds.SYSTEM.px_factor())
        wide, high = self.page.winfo_width() / factor, self.page.winfo_height() / factor
        if wide <= 2:
            return self.size if self.size is not None else 0
        return 2 if wide < 860 or high < 500 else 1 if wide < 1230 or high < 740 else 0

    # ----- building -----
    def build(self):
        if self.box is not None:
            self.box.destroy()
        px = ds.SYSTEM.px
        self.size = small = self.step()
        self.shown, self.controls = None, {}
        self.box = tk.Frame(self.page, background=BASE)
        self.box.pack(fill="both", expand=True)
        self.box._own_colours = True
        body = self.box
        if small == 2:
            from workspace_layout import FitScroll
            self.scroll = FitScroll(self.box, min_width=300, min_height=560)
            self.scroll.shell.pack(fill="both", expand=True)
            body = self.scroll.content
            body.configure(background=BASE)
        body._own_layout = True
        edge = px((20, 10, 4)[small])
        body.columnconfigure(0, weight=1)
        body.rowconfigure(1, weight=1)
        head = tk.Frame(body, background=BASE)
        head.grid(row=0, column=0, sticky="ew", padx=edge, pady=(px((14, 8, 4)[small]), px((14, 10, 6)[small])))
        chosen = self.bar = tk.Frame(head, background=CARD)
        chosen.pack(side="right" if small < 2 else "top", fill="x" if small == 2 else "none")
        self.count = words(chosen, "", "value", ACCENT, CARD)
        self.count.pack(side="left", padx=(px(16), px(12)), pady=px(8))
        self.tools = {}
        for tool, text in (("All", "All"), ("Odd", "Odd"), ("Even", "Even"), ("None", "Clear")):
            key = ttk.Button(chosen, text=text, style="Compact.TButton", width=0, command=lambda t=tool: self.choose_with(t))
            key.pack(side="left", padx=(0, px(8)), pady=px(8))
            self.tools[tool] = key
        self.groups = menu_button(chosen, "Groups", self.group_items, style="Compact.TButton")
        self.groups.configure(width=0)
        self.groups.pack(side="left", padx=(0, px(8)), pady=px(8))
        title = tk.Frame(head, background=BASE)
        title.pack(side="left", fill="x", expand=True)
        if small < 2:
            words(title, "Programming", "nocturne.page" if small == 0 else "display", anchor="w").pack(fill="x")
        self.note = words(title, "", "body", MUTED, anchor="w", width=1)
        self.note.pack(fill="x")
        self.stage = StageMap(body, self.app, chosen=self.chosen)
        self.stage.grid(row=1, column=0, sticky="nsew", padx=edge)
        if small == 2:
            self.stage.configure(height=px(190))
        self.stage.bind("<Button-1>", self.press)
        self.stage.bind("<B1-Motion>", self.drag)
        self.stage.bind("<ButtonRelease-1>", self.release)
        self.app.programming_stage = self.stage
        self.build_attributes(body, edge)
        self.refresh()

    def build_attributes(self, body, edge):
        px, small, app = ds.SYSTEM.px, self.size, self.app
        card = tk.Frame(body, background=CARD)
        card.grid(row=2, column=0, sticky="ew", padx=edge, pady=(px((20, 12, 8)[small]), px((14, 8, 4)[small])))
        head = tk.Frame(card, background=CARD)
        head.pack(fill="x", padx=px(20 if small < 2 else 8), pady=(px(14 if small == 0 else 8), 0))
        families = tk.Frame(head, background=CARD)
        families.pack(side="right" if small < 2 else "top", anchor="w")
        self.family_keys = {}
        for name, _kinds in FAMILIES:
            if name == "Raw DMX":
                ttk.Button(families, text="Effects", style="Compact.TButton", width=0, command=lambda: app.select_workspace("Effects Engine", "Effects")).pack(side="left", padx=(0, px(8)))
            key = ttk.Button(families, text="All" if small == 2 and name == "All controls" else name, style="Compact.TButton", width=0, command=lambda n=name: self.show_family(n))
            key.pack(side="left", padx=(0, px(8)))
            self.family_keys[name] = key
        if small < 2:
            text = tk.Frame(head, background=CARD)
            text.pack(side="left", fill="x", expand=True)
            words(text, "Attributes", "nocturne.section", back=CARD, anchor="w").pack(fill="x")
            self.who = words(text, "", "body", MUTED, CARD, anchor="w", width=1)
            self.who.pack(fill="x")
        else:
            self.who = words(card, "", "body", MUTED, CARD, anchor="w", width=1)
            self.who.pack(fill="x", padx=px(8))
        if small == 0:
            tk.Frame(card, background=LINE, height=1).pack(fill="x", padx=px(20), pady=(px(10), 0))
        self.strip = tk.Frame(card, background=CARD)
        self.strip.pack(fill="x", padx=px(20 if small < 2 else 8), pady=px((14, 10, 6)[small]))
        self.strip._own_layout = True
        foot = tk.Frame(card, background=CARD)
        foot.pack(fill="x", padx=px(20 if small < 2 else 8), pady=(0, px(12 if small == 0 else 8)))
        self.record = ttk.Button(foot, text="Record cue", style="Primary.Compact.TButton", command=self.record_cue)
        self.record.pack(side="right")
        self.update = ttk.Button(foot, text="Update cue", style="Compact.TButton", width=0, command=self.update_cue)
        self.update.pack(side="right", padx=(0, px(10)))
        self.free = ttk.Button(foot, text="Release", style="Compact.TButton", width=0, command=self.release_all)
        self.free.pack(side="right", padx=(0, px(10)))
        self.palettes = menu_button(foot, "Palettes", self.palette_items, style="Compact.TButton")
        self.palettes.configure(width=0)
        self.palettes.pack(side="left", padx=(0, px(10)))
        if small < 2:
            ttk.Button(foot, text="Fixture browser" if small == 0 else "Fixtures", style="Compact.TButton", width=0,
                       command=lambda: app.select_workspace("Fixtures", "Fixtures")).pack(side="left", padx=(0, px(10)))
        ttk.Button(foot, text="Detailed view" if small < 2 else "Details", style="Compact.TButton", width=0, command=self.detailed).pack(side="left", padx=(0, px(10)))
        self.told = words(foot, "", "body", MUTED, CARD, anchor="w", width=1)
        self.told.pack(side="left", fill="x", expand=True)

    # ----- choosing lights -----
    def chosen(self):
        return self.app.programmer_targets() if self.app.programmer_selected.get() else ()

    def choose_with(self, tool):
        import selection
        now = [] if tool in ("All", "Odd", "Even") else list(self.chosen())      # these three are of the whole rig, whatever is chosen
        self.app.set_selection(selection.apply_tool(tool, now, selection.patch_order(self.app.patch)))
        self.refresh()

    def group_items(self):
        import selection
        from group_paths import inside
        app = self.app
        names = [g for g in app.groups.cget("values") if g and g != "All"]
        items = [(g, lambda g=g: self.take([f.name for f in app.patch.fixtures.values() if inside(f.group, g)])) for g in names[:40]]
        if len(names) > 40:
            items.append((f"{len(names) - 40} more groups in the detailed view…", self.detailed))
        rest = [tool for tool in selection.TOOLS if tool not in self.tools]
        return [*(items or [("No groups in this show", lambda: None, "disabled")]), None, *((tool, lambda t=tool: self.choose_with(t)) for tool in rest)]

    def take(self, names):
        self.app.set_selection(names)
        self.refresh()

    def aiming(self):
        """The aim pad while "On stage" is on: then a finger on the large stage aims too, instead of choosing lights."""
        from aim_colour import WAYS
        card = self.card if self.family == "Position" else None
        return card.pad if card is not None and card.winfo_exists() and card.pad.way == WAYS[2] and self.chosen() else None

    def press(self, event):
        pad = self.aiming()
        if pad is not None and self.stage.plot.light_at(event.x, event.y) is None:
            self.box_from = None
            if pad.hand.begin():
                self.points_with = pad
                pad.on_stage(*self.stage.plot.metres(event.x, event.y))
            return
        name = self.stage.plot.light_at(event.x, event.y)
        self.box_from = None
        if name is None:
            self.box_from = event.x, event.y
        else:
            self.app.choose_programmer_fixture(name, toggle=True)
            self.refresh()

    def drag(self, event):
        if self.points_with is not None:
            return self.points_with.on_stage(*self.stage.plot.metres(event.x, event.y))
        if self.box_from is not None:
            from stage_plot import CHOSEN
            self.stage.delete("reach")
            self.stage.create_rectangle(*self.box_from, event.x, event.y, outline=CHOSEN, dash=(4, 3), tags="reach")

    def release(self, event):
        pad, self.points_with = self.points_with, None
        if pad is not None:
            return pad.release()
        if self.box_from is None:
            return
        (x, y), self.box_from = self.box_from, None
        self.stage.delete("reach")
        if abs(event.x - x) + abs(event.y - y) > ds.SYSTEM.px(8):          # a slip of the finger is no box
            found = self.stage.plot.lights_in(x, y, event.x, event.y)
            self.take([*(self.chosen() if event.state & 1 else ()), *found])

    # ----- values -----
    def names_of(self, family):
        panel = self.app.attribute_panel
        found = [name for kind in dict(FAMILIES)[family] for name in panel.offered(kind)]
        found = list(dict.fromkeys(found))
        return [n for n in FIRST if n in found] + [n for n in found if n not in FIRST] if family in ("All controls", "Raw DMX") else found

    def show_family(self, family):
        self.family, self.first = family, 0
        self.refresh()

    def per_row(self):
        width = self.strip.winfo_width() / max(.5, ds.SYSTEM.scale * ds.SYSTEM.px_factor())
        return max(2, min(6, int((width + 12) // 160))) if width > 2 else 6

    def commit(self, name, value):
        self.app.program_attributes({name: value})
        self.refresh()

    def value_of(self, name, targets):
        """(value of the first light that has it, do the others differ)."""
        from enterprise_controls import read_attribute
        levels, first, mixed = self.app.patch.levels, None, False
        for light in targets[:LOOKED]:
            value = read_attribute(levels[light], name)
            if value is None:
                continue
            if first is None:
                first = value
            elif value != first:
                mixed = True
                break
        return first, mixed

    # ----- cues, palettes -----
    def tell(self, text):
        """What just happened, beside the keys for some seconds."""
        self.message, self.until = text, time.monotonic() + 8

    def record_cue(self):
        """The dialog of the design (42:552); one at a time."""
        from nocturne_record import RecordCue
        if self.recorder is not None and self.recorder.window.winfo_exists():
            self.recorder.window.lift()
            return self.recorder
        if not self.app.command_allowed("record"):
            return None
        self.recorder = RecordCue(self.app, self.recorded)
        return self.recorder

    recorder = None

    def recorded(self, key):
        self.tell(f"Recorded {self.app.cue_names.get(key, 'the cue')} as cue {key[1] + 1} in bank {key[0]}. Undo takes it back")
        self.refresh()

    def update_cue(self):
        key = self.app.active_cue
        if key is not None and self.app.update_cue(key):
            self.tell(f"Updated {self.app.cue_names.get(key, f'cue {key[0]}/{key[1] + 1}')}. Undo brings the old one back")
        self.refresh()

    def release_all(self):
        count = self.app.release_overrides()
        self.tell(f"Released {count} value{'s' if count != 1 else ''} to the cue" if count else "Nothing to release")
        self.refresh()

    def palette_items(self):
        items = []
        for kind in ("Color", "Position", "Intensity", "Beam"):
            for name in sorted((self.app.palettes.get(kind) or {})):
                items.append((f"{kind}  /  {name}", lambda k=kind, n=name: self.use_palette(k, n)))
        return [*(items or [("No palettes stored yet", lambda: None, "disabled")]), None,
                ("Store and edit palettes…", lambda: self.app.select_workspace("Scenes and Cues", "Scenes"))]

    def use_palette(self, kind, name):
        """On the chosen lights; without a choice on every light the palette knows."""
        stored, chosen = (self.app.palettes.get(kind) or {}).get(name) or {}, self.chosen()
        names = self.app.program_palette(kind, name, only=chosen or None)
        self.tell(f"{name} on {len(names)} light{'s' if len(names) != 1 else ''}" if names else f"{name} holds nothing for the chosen lights" if stored else f"{name} is gone")
        self.refresh()

    def detailed(self):
        self.simple = False
        self.app.select_workspace("Enterprise programmer", "Programmer")

    def tab(self, tab, label):
        """The page that opens for "Programmer": this one, or the detailed one."""
        detailed = self.on and not self.simple and label == "Programmer"
        if detailed != bool(self.back_key.winfo_manager()):
            self.back_key.pack(side="right", padx=(0, ds.SYSTEM.px(8))) if detailed else self.back_key.pack_forget()
        if not self.on or label != "Programmer" or not self.simple:
            return tab
        if self.box is None:
            self.build()
        return self.page

    def back(self):
        self.simple = True
        self.app.select_workspace("Enterprise programmer", "Programmer")

    # ----- what it says -----
    def beat(self):
        try:
            if self.box is not None and self.page.winfo_viewable():
                if self.step() != self.size:
                    self.build()
                self.refresh()
            self.job = self.app.r.after(250, self.beat)
        except tk.TclError:
            self.job = None

    def refresh(self):
        app, px = self.app, ds.SYSTEM.px
        chosen, whole = self.chosen(), len(app.patch.fixtures)
        targets = chosen or app.programmer_targets()
        say(self.count, text=f"{len(chosen)} selected" if chosen else f"All {len(targets)}" if targets else "No lights")
        for tool, key in self.tools.items():
            say(key, style="Compact.TButton")
        if chosen and len(chosen) <= 512:
            import selection
            order, now = selection.patch_order(app.patch), set(chosen)
            tool = "All" if len(now) == whole else "Odd" if now == set(order[::2]) else "Even" if now == set(order[1::2]) else None
            if tool:
                say(self.tools[tool], style="Active.Compact.TButton")
        say(self.note, text="Select lights on the stage or by group." if chosen else "No light is chosen: a change goes to all of them.")
        def named(most, more="  /  Shared controls"):
            return ", ".join(targets[:most]) + (f" and {len(targets) - most} more" if len(targets) > most else "") + (more if len(targets) > 1 else "")
        say(self.who, text=longest_that_fits(self.who, [named(n) for n in (4, 3, 2, 1)] + [named(1, "")]))
        count = sum(len(v) for v in (app.manual_overrides or {}).values())
        say(self.told, text=self.message if self.message and time.monotonic() < self.until else
            f"{count} edit{'s' if count != 1 else ''} not stored in a cue" if count else "Programmer edits are not stored" if self.size == 0 else "")
        self.update.state(["!disabled"] if app.active_cue in app.cues else ["disabled"])
        self.free.state(["!disabled"] if count or app.effects.layers else ["disabled"])
        for name, key in self.family_keys.items():
            say(key, style="Active.Compact.TButton" if name == self.family else "Compact.TButton")
        found, most = self.names_of(self.family) if targets else [], self.per_row()
        if len(found) > most:
            most = max(1, most - 1) if self.size == 2 else most
        self.first = self.first if self.first < len(found) else 0
        pad = self.family if self.family in ("Color", "Position") and found and self.can_pad(targets) else None
        if pad:
            most = 0 if self.size == 2 else max(1, most - 3)
        shape = self.family, tuple(found), self.first, most, pad
        if shape != self.shown:
            self.shown = shape
            for child in self.strip.winfo_children():
                child.destroy()
            self.controls, self.card, before = {}, None, 0
            here = found[self.first:self.first + most]
            if pad:
                before = 3
                self.build_pad(pad)
            for column in range(12):
                here_too = column < most + before
                self.strip.columnconfigure(column, weight=1 if here_too else 0, uniform="value" if here_too else "")
            for column, name in enumerate(here, before):
                control = self.controls[name] = Control(self.strip, name, self.family == "Raw DMX", self.commit)
                control.grid(row=0, column=column, sticky="new" if pad else "nsew", padx=(0 if column == 0 else px(12), 0))
            if not found:
                words(self.strip, "The chosen lights have nothing of this kind." if targets else "This show has no lights yet. Add them on the Fixtures page.", "body", MUTED, CARD).grid(row=0, column=0, columnspan=6, sticky="w", pady=px(24))
            if most and len(found) > most:
                pages, at = -(-len(found) // most), self.first // most + 1
                ttk.Button(self.strip, text=f"More\n{at} / {pages}", style="Compact.TButton", width=0, command=self.turn).grid(row=0, column=11, sticky="ns" if not pad else "n", padx=(px(12), 0))
        for name, control in self.controls.items():
            control.show(*self.value_of(name, targets))
        if self.card is not None:
            self.card.refresh()

    def can_pad(self, targets):
        import color_mix
        fixtures = self.app.patch.fixtures
        return any("Pan" in fixtures[n].channels or "Tilt" in fixtures[n].channels if self.family == "Position" else color_mix.can(fixtures[n].channels, "All lamps") for n in targets)

    def build_pad(self, family):
        from aim_colour import AimCard, ColourCard
        px = ds.SYSTEM.px
        make = AimCard if family == "Position" else ColourCard
        self.card = make(self.strip, self.app, px((130, 96, 110)[self.size]), **({"columns": 12} if family == "Color" else {}))
        self.card.grid(row=0, column=0, columnspan=3, sticky="nsew")

    def turn(self):
        self.first += self.shown[3]
        self.refresh()
