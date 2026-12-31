"""The dialog "Record a cue" of the Nocturne look (Figma 42:552). It records with the console's own command, as one step to undo.

"Stack" is a bank here, and the number a place from 1 to 10 in it: that is how cues are kept in a show. An existing cue is only replaced after
the key says so. Fades and follow time stand beside the cue itself; an empty follow field, or "None", waits for GO."""
import tkinter as tk
from tkinter import ttk

import design_system as ds
from nocturne_live import ACCENT, CARD, LINE, MUTED, RAISED, TEXT, WARN, say, words

PLACES = 10


class Switch(tk.Canvas):
    """On or off (Figma 42:575): 50 x 28, also with Space and Enter."""

    def __init__(self, parent, variable, command=None):
        """``command``: asked instead of turning the variable, when the answer lies elsewhere."""
        px = ds.SYSTEM.px
        self.command, self.usable = command, True
        super().__init__(parent, width=px(50), height=px(28), background=CARD, highlightthickness=1, highlightbackground=CARD, highlightcolor=ACCENT, borderwidth=0, takefocus=1, cursor="hand2")
        self.variable = variable
        for sequence in ("<Button-1>", "<space>", "<Return>"):
            self.bind(sequence, lambda _e: self.turn() or "break")
        variable.trace_add("write", lambda *_: self.paint())
        self.paint()

    def turn(self):
        self.focus_set()
        if self.usable:
            self.command() if self.command is not None else self.variable.set(not self.variable.get())

    def enable(self, on):
        if on != self.usable:
            self.usable = on
            self.configure(cursor="hand2" if on else "", takefocus=1 if on else 0)
            self.paint()

    def paint(self):
        try:
            self.delete("all")
        except tk.TclError:                                     # the window is gone, its variable not yet
            return
        px, on = ds.SYSTEM.px, self.variable.get()
        wide, high, edge = px(50), px(28), px(3)
        self.create_line(high / 2 + 1, high / 2 + 1, wide - high / 2, high / 2 + 1, width=high - 2, capstyle="round", fill=ACCENT if on else RAISED)
        left = wide - high + edge if on else edge + 1
        self.create_oval(left, edge + 1, left + high - 2 * edge, high - edge + 1, fill="#04222a" if on else TEXT if self.usable else MUTED, outline="")


def seconds(text, what, none=False):
    """"3", "3.0 s" or "3,5"; with ``none`` also nothing or "None"."""
    text = text.strip().casefold().removesuffix("s").strip().replace(",", ".")
    if none and text in ("", "none", "—", "-"):
        return None
    try:
        return float(text)
    except ValueError:
        raise ValueError(f"{what} is not a number of seconds") from None


class RecordCue:
    def __init__(self, app, done=lambda key: None, bank=None):
        self.app, self.done = app, done
        px = ds.SYSTEM.px
        window = self.window = tk.Toplevel(app.r)
        window.title("Record a cue")
        window.configure(background=CARD, padx=px(23), pady=px(20))
        window.transient(app.r)
        window.bind("<Escape>", lambda _e: (app.set_black(True), window.destroy()))      # Esc is blackout everywhere
        window.bind("<Return>", lambda e: None if isinstance(e.widget, (ttk.Button, Switch)) else self.record())
        words(window, "Record a cue", "display", back=CARD).pack(anchor="w")
        words(window, "Store the programmer values into a cue stack.", "body", MUTED, CARD).pack(anchor="w", pady=(px(6), px(16)))
        tk.Frame(window, background=LINE, height=1).pack(fill="x")
        self.wanted = bank
        full = bank = bank or self.bank_now()
        if self.free(bank) is None:                             # never start on a cue that would be replaced
            bank = next((b for b in self.banks() if b > full and self.free(b)), None) or next(b for b in self.banks() if self.free(b))
        free = self.free(bank)
        fade_in, fade_out = self.usual_fades()
        self.number, self.stack, self.name = tk.StringVar(window, str(free)), tk.StringVar(window, self.words_of(bank)), tk.StringVar(window)
        self.fade_in, self.fade_out, self.follow = tk.StringVar(window, f"{fade_in:g} s"), tk.StringVar(window, f"{fade_out:g} s"), tk.StringVar(window, "None")
        self.effects = tk.BooleanVar(window, True)
        grid = tk.Frame(window, background=CARD)
        grid.pack(fill="x", pady=(px(16), 0))
        for column in range(6):
            grid.columnconfigure(column, weight=1, uniform="field", minsize=px(95))
        self.field(grid, 0, 0, 3, "Cue number", ttk.Combobox(grid, textvariable=self.number, values=[str(n + 1) for n in range(PLACES)], width=8))
        stacks = ttk.Combobox(grid, textvariable=self.stack, values=[self.words_of(b) for b in self.banks()], state="readonly", width=12)
        self.field(grid, 0, 3, 3, "Stack", stacks)
        stacks.bind("<<ComboboxSelected>>", lambda _e: self.number.set(str(self.free(self.bank()) or 1)))
        entry = ttk.Entry(grid, textvariable=self.name)
        self.field(grid, 2, 0, 6, "Cue name", entry)
        for column, name, variable in ((0, "Fade in", self.fade_in), (2, "Fade out", self.fade_out), (4, "Follow", self.follow)):
            self.field(grid, 4, column, 2, name, ttk.Entry(grid, textvariable=variable, width=8))
        row = tk.Frame(window, background=CARD)
        row.pack(fill="x", pady=(px(18), px(6)))
        self.running = len(self.layers())
        words(row, "Include active effect layers", "label", back=CARD).pack(side="left")
        words(row, f"   {self.running} running" if self.running else "   none is running", "secondary", MUTED, CARD).pack(side="left")
        self.switch = Switch(row, self.effects)
        self.switch.pack(side="right")
        self.note = words(window, "", "body", MUTED, CARD, anchor="w", justify="left", wraplength=px(572), height=2)
        self.note.pack(fill="x", pady=(px(4), px(8)))
        tk.Frame(window, background=LINE, height=1).pack(fill="x")
        foot = tk.Frame(window, background=CARD)
        foot.pack(fill="x", pady=(px(16), 0))
        self.key = ttk.Button(foot, text="Record cue", style="Primary.Key.TButton", command=self.record)
        self.key.pack(side="right")
        ttk.Button(foot, text="Cancel", style="Key.TButton", command=window.destroy).pack(side="right", padx=(0, px(13)))
        self.problem = ""
        for variable in (self.number, self.stack, self.name, self.fade_in, self.fade_out, self.follow, self.effects):
            variable.trace_add("write", lambda *_: self.look(""))
        self.look("" if bank == full else f"{self.words_of(full)} is full, so the cue goes into {self.words_of(bank).lower()}.")
        from window_layout import fit_dialog
        fit_dialog(window, app.r)
        entry.focus_set()

    def field(self, grid, row, column, span, name, control):
        px = ds.SYSTEM.px
        room = (0 if column == 0 else px(9), 0 if column + span == 6 else px(9))
        words(grid, name, "label", MUTED, CARD).grid(row=row, column=column, columnspan=span, sticky="w", padx=room)
        control.grid(row=row + 1, column=column, columnspan=span, sticky="ew", padx=room, pady=(px(4), px(14)), ipady=px(4))

    # ----- the show -----
    def layers(self):
        import cue_playback
        return cue_playback.recorded_effects(self.app)

    def bank_now(self):
        try:
            return min(9999, max(1, int(self.app.bank.get())))
        except (tk.TclError, ValueError):
            return 1

    def banks(self):
        """Those with cues, the one that is open, and the first empty one."""
        used = {bank for bank, _slot in self.app.cues} | {self.bank_now()} | ({self.wanted} if self.wanted else set())
        return sorted(used | {next(b for b in range(1, 10000) if b not in used)})

    words_of = staticmethod(lambda bank: f"Bank {bank}")

    def bank(self):
        return int(self.stack.get().split()[-1])

    def free(self, bank):
        """The first place without a cue, from 1; None when the bank is full."""
        return next((n + 1 for n in range(PLACES) if (bank, n) not in self.app.cues), None)

    def usual_fades(self):
        try:
            value = max(0.0, float(self.app.fade_seconds.get()))
        except (tk.TclError, ValueError):
            value = 0.0
        return value, value

    def place(self):
        try:
            number = int(self.number.get())
        except ValueError:
            number = 0
        if not 1 <= number <= PLACES:
            raise ValueError(f"The cue number goes from 1 to {PLACES}")
        return self.bank(), number - 1

    # ----- what it says and does -----
    def look(self, problem):
        """What the key will do, before it is pressed."""
        try:
            key = self.place()
        except ValueError as error:
            key, problem = None, problem or str(error)
        there = key in self.app.cues if key is not None else False
        say(self.key, text="Replace cue" if there else "Record cue")
        old = f"{self.app.cue_names.get(key, '')} ".lstrip() if there else ""
        text = problem or (f"{self.words_of(key[0])} · {key[1] + 1} holds a cue already: {old or 'without a name '}is replaced. Undo brings it back." if there else
                           "The cue stops effects when it plays: none is stored in it." if self.running and not self.effects.get() else "")
        say(self.note, text=text, foreground=WARN if problem or there else MUTED)

    def record(self):
        import cue_playback
        from show_project import validate_cue_name
        app = self.app
        try:
            key = self.place()
            name = validate_cue_name(self.name.get()) if self.name.get().strip() else ""
            timing = cue_playback.validate_timing({"fade_in": seconds(self.fade_in.get(), "Fade in"), "fade_out": seconds(self.fade_out.get(), "Fade out"),
                                                   "delay": app.cue_timing.get(key, {}).get("delay") or 0.0, "follow": seconds(self.follow.get(), "Follow", none=True)})
        except ValueError as error:
            self.look(str(error))
            return False
        if self.key.cget("text") != ("Replace cue" if key in app.cues else "Record cue"):      # somebody recorded there meanwhile: say so first
            self.look("")
            return False

        def change():
            app._record_cue(*key)
            if not self.effects.get():
                app.cue_effects[key] = []
            app.cue_timing[key] = timing
            app.cue_names.pop(key, None)
            if name:
                app.cue_names[key] = name
            app.refresh_executor_labels()
        if app.edit_show(change) is None:
            self.look("Sign in with an account that can record.")
            return False
        app.sync_faders()
        self.window.destroy()
        self.done(key)
        return True
