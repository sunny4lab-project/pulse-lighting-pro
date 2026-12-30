"""The window for a joystick: which one, how fast, and "push right, let go" for a MIDI stick. There is no drawing for it yet (docs/phase8)."""
import tkinter as tk
from tkinter import ttk

import joystick
from workspace_layout import M, font, label, px, set_text

SAY = {"wider": "Now ZOOM: twist or turn it for a WIDER beam and let go", "narrower": "Twist or turn it the other way, for a NARROWER beam, and let go",
       "right": "Push the stick RIGHT and let go", "left": "Push it LEFT and let go", "up": "Push it UP (away from you) and let go", "down": "Push it DOWN (towards you) and let go"}


class Window:
    def __init__(self, app):
        self.app, self.stick, self.job = app, app.joystick, None
        window = self.window = tk.Toplevel(app.r)
        window.title("Joystick")
        window.configure(background=M.panel, padx=px(22), pady=px(18))
        window.transient(app.r)
        window.bind("<Escape>", lambda _e: (app.set_black(True), window.destroy()))      # Esc is blackout everywhere
        window.bind("<Destroy>", self.closed, add="+")
        settings = self.stick.settings
        label(window, "Aim lights with a joystick", role="subheading").pack(anchor="w")
        self.wide = px(520)
        label(window, "Choose moving lights, then push the stick: they glide that way. Let go and they stay. It changes where they point, and the zoom if you teach it that. Nothing else.", role="body", fg=M.muted,
              wraplength=self.wide, justify="left").pack(anchor="w", pady=(px(4), px(12)))
        self.pad_on = tk.BooleanVar(window, settings["pad"])
        ttk.Checkbutton(window, text="Game controller, left stick", variable=self.pad_on, command=lambda: self.change(pad=self.pad_on.get())).pack(anchor="w")
        self.pad_words = label(window, "", role="secondary", fg=M.muted, wraplength=self.wide, justify="left")
        self.pad_words.pack(anchor="w", padx=(px(26), 0), pady=(0, px(8)))
        self.switches, self.learn_keys, self.zoom_keys, self.words = {}, {}, {}, {}
        for kind, text in (("usb", "USB joystick"), ("midi", "MIDI joystick")):
            switch = self.switches[kind] = tk.BooleanVar(window, settings[f"{kind}_on"])
            ttk.Checkbutton(window, text=text, variable=switch, command=lambda k=kind, v=switch: self.change(**{f"{k}_on": v.get()})).pack(anchor="w")
            self.words[kind] = label(window, "", role="secondary", fg=M.muted, wraplength=self.wide, justify="left")
            self.words[kind].pack(anchor="w", padx=(px(26), 0))
            row = tk.Frame(window, background=M.panel)
            row.pack(anchor="w", padx=(px(26), 0), pady=(px(4), px(10)))
            self.learn_keys[kind] = ttk.Button(row, text="Learn the four directions", style="Key.TButton", command=lambda k=kind: self.learn(k))
            self.learn_keys[kind].pack(side="left", padx=(0, px(10)))
            self.zoom_keys[kind] = ttk.Button(row, text="Learn zoom", style="Key.TButton", command=lambda k=kind: self.learn(k, joystick.ZOOM))
            self.zoom_keys[kind].pack(side="left")
        row = tk.Frame(window, background=M.panel)
        row.pack(anchor="w", pady=(0, px(6)))
        label(row, "Speed", role="label", fg=M.muted).pack(side="left", padx=(0, px(10)))
        self.speeds = {}
        for name in joystick.SPEEDS:
            key = ttk.Button(row, text=name, style="Compact.TButton", width=0, command=lambda n=name: self.change(speed=n))
            key.pack(side="left", padx=(0, px(8)))
            self.speeds[name] = key
        self.turn_pan, self.turn_tilt = tk.BooleanVar(window, settings["turn_pan"]), tk.BooleanVar(window, settings["turn_tilt"])
        ttk.Checkbutton(window, text="Swap left and right", variable=self.turn_pan, command=lambda: self.change(turn_pan=self.turn_pan.get())).pack(anchor="w")
        ttk.Checkbutton(window, text="Swap up and down", variable=self.turn_tilt, command=lambda: self.change(turn_tilt=self.turn_tilt.get())).pack(anchor="w", pady=(0, px(12)))
        row = tk.Frame(window, background=M.panel)
        row.pack(fill="x")
        side = px(84)
        self.face = tk.Canvas(row, width=side, height=side, background=M.control, highlightthickness=1, highlightbackground=M.border, borderwidth=0)
        self.face.pack(side="left", padx=(0, px(14)))
        self.face.create_line(side / 2, 0, side / 2, side, fill=M.border)
        self.face.create_line(0, side / 2, side, side / 2, fill=M.border)
        self.dot, self.side = self.face.create_oval(0, 0, 0, 0, fill=M.accent, outline=""), side
        self.state = label(row, "", role="value", wraplength=px(280), justify="left")
        self.state.pack(side="left")
        ttk.Button(row, text="Close", style="Primary.Key.TButton", command=window.destroy).pack(side="right", anchor="s")
        self.steps, self.kind, self.note = [], "", ""
        self.beat()
        from window_layout import fit_dialog
        fit_dialog(window, app.r)

    def change(self, **more):
        self.stick.change(**more)
        self.paint()

    def learn(self, kind, ways=joystick.WAYS):
        """The person pushes it each way in turn. Pressed again: it stops."""
        self.note = ""
        if self.steps:
            self.steps = []
            self.stick.learn(None)
        elif kind == "midi" and getattr(getattr(self.app, "midi_input", None), "port", None) is None:
            self.kind, self.note = kind, "First open its MIDI port: Connect, MIDI, Find MIDI, Open MIDI."
        elif kind == "usb" and self.stick.usb.read() is None and not self.stick.usb.name:
            self.kind, self.note = kind, self.stick.usb.problem or "No USB joystick found. Plug it in, wait two seconds and press again."
        else:
            self.kind, self.steps = kind, list(ways)
            self.stick.learn(self.steps[0], kind)
        self.paint()

    def known(self, kind):
        settings = self.stick.settings
        ways = settings[kind]
        if self.steps and self.kind == kind:
            return SAY[self.steps[0]]
        if self.note and self.kind == kind:
            return self.note
        count = sum(way in ways for way in joystick.WAYS)
        words = "Knows all four directions" if count == 4 else f"Knows {count} of the four directions" if count else "Not taught yet"
        if any(way in ways for way in joystick.ZOOM):
            words += " and zoom"
        if kind == "usb" and settings["usb_name"] and ways:
            words = f"{settings['usb_name']}: {words[0].lower()}{words[1:]}"
            if self.stick.usb.name and self.stick.usb.name != settings["usb_name"]:
                words = f"{self.stick.usb.name} is another joystick. Teach it first: press Learn"
        return words + "."

    def paint(self):
        stick, settings = self.stick, self.stick.settings
        set_text(self.pad_words, (f"Found: {stick.pad.name}. Hold the left shoulder key for fine steps." if stick.pad.name else stick.pad.problem or "Connect it by cable or Bluetooth. Pulse has to be the window in front.")
                 if settings["pad"] else "Off")
        for kind in self.words:
            set_text(self.words[kind], self.known(kind))
            busy = bool(self.steps) and self.kind == kind
            zoom = busy and self.steps[0] in joystick.ZOOM
            self.learn_keys[kind].configure(text="Stop learning" if busy and not zoom else "Learn the four directions")
            self.zoom_keys[kind].configure(text="Stop learning" if zoom else "Learn zoom")
        for name, key in self.speeds.items():
            key.configure(style="Active.Compact.TButton" if name == settings["speed"] else "Compact.TButton")

    def beat(self):
        try:
            if self.steps and self.stick.learned() is not None:
                self.steps.pop(0)
                self.stick.learn(self.steps[0] if self.steps else None, self.kind)
                if not self.steps:
                    self.switches[self.kind].set(True)
                    self.stick.change(**{f"{self.kind}_on": True})
            self.paint()
            (right, up), half, r = self.stick.stick, self.side / 2, px(6)
            x, y = half + right * (half - r), half - up * (half - r)
            self.face.coords(self.dot, x - r, y - r, x + r, y + r)
            count = len(self.stick.chosen())
            set_text(self.state, self.stick.words if self.stick.words != "Ready" else f"Ready. {count} moving light{'s' if count != 1 else ''} chosen" if count else "Ready. Choose moving lights first")
            self.job = self.window.after(100, self.beat)
        except tk.TclError:
            self.job = None

    def closed(self, event):
        if event.widget is self.window:
            self.steps = []
            self.stick.learn(None)
            try:
                from operator_preferences import save_preferences
                save_preferences(self.app.operator_preferences)
            except OSError:
                pass


def open_window(app):
    window = getattr(app, "joystick_window", None)
    if window is not None and window.window.winfo_exists():
        window.window.lift()
        return window
    app.joystick_window = Window(app)
    return app.joystick_window
