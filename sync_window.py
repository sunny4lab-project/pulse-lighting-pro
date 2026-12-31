"""The window for linked keys, signals to other programs and profiles. There is no drawing for it yet (docs/phase8)."""
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import sync_desk
from signal_output import CODES, KINDS, MOST, clean_message
from workspace_layout import M, label, px, set_text

FILES = [("Pulse synchronization profile", "*.json")]


class Window:
    def __init__(self, app):
        self.app, self.desk, self.job = app, app.sync_desk, None
        window = self.window = tk.Toplevel(app.r)
        window.title("Keys, signals and profiles")
        window.configure(background=M.panel, padx=px(22), pady=px(16))
        window.transient(app.r)
        window.bind("<Escape>", lambda _e: (app.set_black(True), window.destroy()))      # Esc is blackout everywhere
        window.bind("<Destroy>", self.closed, add="+")
        self.wide = px(400)
        label(window, "Work with other programs", role="subheading").grid(row=0, column=0, columnspan=2, sticky="w")
        left, right = tk.Frame(window, background=M.panel), tk.Frame(window, background=M.panel)
        left.grid(row=1, column=0, sticky="nw", padx=(0, px(32)), pady=(px(10), 0))
        right.grid(row=1, column=1, sticky="nw", pady=(px(10), 0))
        out = self.desk.out.settings

        self.head(left, "Profile", "One way of working under one name: links, ports, tempo and signals.")
        self.profile = tk.StringVar(window, self.desk.name)
        self.choice = ttk.Combobox(left, textvariable=self.profile, state="readonly", width=38)
        self.choice.pack(anchor="w", pady=(0, px(6)))
        self.keys_row(left, (("Use", self.use), ("Save as…", self.save), ("Delete", self.delete)))
        self.keys_row(left, (("From a file…", self.bring), ("To a file…", self.export)))
        self.keys_row(left, (("Connect", self.connect), ("Close the ports", self.close_ports)))
        self.told = label(left, "", role="secondary", fg=M.muted, wraplength=self.wide)
        self.told.pack(anchor="w", pady=(0, px(12)))

        self.head(left, "Keyboard", "Links are made under Integrations, Mappings: choose Key, press Learn, then the key.")
        self.keys_on = tk.BooleanVar(window, self.desk.keys.on)
        ttk.Checkbutton(left, text="Use linked keys", variable=self.keys_on, command=self.keys_changed).pack(anchor="w", pady=(0, px(12)))

        self.head(left, "While Output is on", "Other programs can always black out. More only if you allow it here: GO, cues, faders, master and tempo. "
                  "They can never switch the output on or end a blackout. Off again when Pulse is closed.")
        self.live = tk.BooleanVar(window, self.desk.outside_live)
        ttk.Checkbutton(left, text="Let other programs play my lights", variable=self.live, command=self.live_changed).pack(anchor="w")
        self.blocked = label(left, "", role="secondary", fg=M.warn, wraplength=self.wide)
        self.blocked.pack(anchor="w")

        self.head(right, "MIDI out", "For a controller, a music program or another Pulse.")
        row = tk.Frame(right, background=M.panel)
        row.pack(anchor="w")
        self.port, self.channel = tk.StringVar(window, out["port"]), tk.StringVar(window, str(out["channel"]))
        self.ports = ttk.Combobox(row, textvariable=self.port, state="readonly", width=24)
        self.ports.pack(side="left", padx=(0, px(8)))
        self.ports.bind("<<ComboboxSelected>>", lambda _e: self.change(port=self.port.get()))
        ttk.Button(row, text="Find", style="Compact.TButton", width=0, command=self.find).pack(side="left", padx=(0, px(12)))
        label(row, "Channel", role="label", fg=M.muted).pack(side="left", padx=(0, px(6)))
        channel = ttk.Combobox(row, textvariable=self.channel, values=[str(n) for n in range(1, 17)], state="readonly", width=3)
        channel.pack(side="left")
        channel.bind("<<ComboboxSelected>>", lambda _e: self.change(channel=int(self.channel.get())))
        self.cues, self.clock, self.osc = (tk.BooleanVar(window, out[n]) for n in ("cues", "clock", "osc"))
        ttk.Checkbutton(right, text="Tell which cue started (notes 36 to 45)", variable=self.cues, command=lambda: self.change(cues=self.cues.get())).pack(anchor="w", pady=(px(6), 0))
        ttk.Checkbutton(right, text="Send Pulse's tempo as MIDI clock", variable=self.clock, command=lambda: self.change(clock=self.clock.get())).pack(anchor="w")
        row = tk.Frame(right, background=M.panel)
        row.pack(anchor="w")
        self.code, self.rate = tk.BooleanVar(window, out["code"]), tk.StringVar(window, str(out["code_rate"]))
        ttk.Checkbutton(row, text="Send the timeline as MIDI timecode, frames", variable=self.code, command=lambda: self.change(code=self.code.get())).pack(side="left", padx=(0, px(6)))
        rate = ttk.Combobox(row, textvariable=self.rate, values=[str(n) for n in CODES], state="readonly", width=3)
        rate.pack(side="left")
        rate.bind("<<ComboboxSelected>>", lambda _e: self.change(code_rate=int(self.rate.get())))
        self.state = label(right, "", role="secondary", fg=M.muted, wraplength=self.wide)
        self.state.pack(anchor="w", pady=(0, px(10)))

        self.head(right, "Own message for a cue", "For example: cue 1 / 3 starts, and note 60 starts the song.")
        row = tk.Frame(right, background=M.panel)
        row.pack(anchor="w")
        self.kind = tk.StringVar(window, "Note")
        self.fields = {}
        for name, start, width in (("Bank", "1", 4), ("Place", "1", 3), (None, None, None), ("Number", "60", 4), ("Value", "100", 4)):
            if name is None:
                ttk.Combobox(row, textvariable=self.kind, values=tuple(KINDS), state="readonly", width=8).pack(side="left", padx=(0, px(8)))
                continue
            label(row, name, role="label", fg=M.muted).pack(side="left", padx=(0, px(4)))
            self.fields[name] = tk.StringVar(window, start)
            ttk.Entry(row, textvariable=self.fields[name], width=width).pack(side="left", padx=(0, px(8)))
        self.list = tk.Listbox(right, height=3, width=46, exportselection=False, activestyle="none", background=M.control, foreground=M.text, highlightthickness=1,
                               highlightbackground=M.border, borderwidth=0, selectbackground=M.accent, selectforeground=M.panel)
        self.list.pack(anchor="w", pady=px(6))
        self.keys_row(right, (("Add", self.add), ("Remove", self.remove)))

        self.head(right, "OSC state", "Cue, master and blackout for a program on this computer, such as Companion.")
        row = tk.Frame(right, background=M.panel)
        row.pack(anchor="w")
        ttk.Checkbutton(row, text="Send to 127.0.0.1, port", variable=self.osc, command=self.osc_changed).pack(side="left", padx=(0, px(6)))
        self.osc_port = tk.StringVar(window, str(out["osc_port"]))
        field = ttk.Entry(row, textvariable=self.osc_port, width=7)
        field.pack(side="left")
        field.bind("<Return>", lambda _e: self.osc_changed())
        field.bind("<FocusOut>", lambda _e: self.osc_changed())
        ttk.Button(window, text="Close", style="Primary.Compact.TButton", command=window.destroy).grid(row=2, column=1, sticky="e", pady=(px(12), 0))
        self.say(self.desk.problem)
        self.paint()
        self.beat()
        from window_layout import fit_dialog
        fit_dialog(window, app.r)

    # ----- pieces -----
    def head(self, parent, text, more):
        label(parent, text, role="section").pack(anchor="w")
        label(parent, more, role="secondary", fg=M.muted, wraplength=self.wide).pack(anchor="w", pady=(px(2), px(6)))

    def keys_row(self, parent, entries):
        row = tk.Frame(parent, background=M.panel)
        row.pack(anchor="w", pady=(0, px(6)))
        for text, command in entries:
            ttk.Button(row, text=text, style="Compact.TButton", width=0, command=command).pack(side="left", padx=(0, px(8)))

    def say(self, words, bad=False):
        self.told.configure(foreground=M.warn if bad else M.muted)
        set_text(self.told, words)

    def paint(self):
        """Everything as it is in the desk, after a profile was taken."""
        desk, out = self.desk, self.desk.out.settings
        self.choice.configure(values=(*sorted(desk.profiles, key=str.casefold), *(n for n in sync_desk.STARTERS if n not in desk.profiles)))
        self.port.set(out["port"])
        self.channel.set(str(out["channel"]))
        self.osc_port.set(str(out["osc_port"]))
        for variable, name in ((self.cues, "cues"), (self.clock, "clock"), (self.code, "code"), (self.osc, "osc")):
            variable.set(out[name])
        self.rate.set(str(out["code_rate"]))
        self.keys_on.set(desk.keys.on)
        self.list.delete(0, "end")
        for m in out["messages"]:
            self.list.insert("end", f"Cue {m['bank']} / {m['slot'] + 1}:  {m['kind']} {m['number']}" + (f", value {m['value']}" if m["kind"] != "Program" else "") + f", channel {m['channel']}")

    def change(self, **more):
        self.desk.out.change(**more)
        if "port" in more and self.desk.out.wanted:
            self.desk.out.close()                 # another port is opened by the person, not by a choice in a list
        self.desk.keep()

    # ----- what the keys do -----
    def use(self):
        name = self.profile.get()
        if not name:
            return self.say("Choose a profile first", True)
        try:
            self.desk.take(name)
        except (ValueError, OSError) as exc:
            return self.say(str(exc), True)
        self.paint()
        self.say(f"{name} is in use. Nothing is open yet: press Connect")

    def save(self):
        name = simpledialog.askstring("Save profile", "Name of the profile", initialvalue=self.desk.name, parent=self.window)
        if name is None:
            return
        try:
            name = sync_desk.name_of(name)
            if name in self.desk.profiles and not messagebox.askyesno("Save profile", f"Replace “{name}”?", parent=self.window):
                return
            self.desk.save_as(name)
        except ValueError as exc:
            return self.say(str(exc), True)
        self.profile.set(name)
        self.paint()
        self.say(self.desk.problem or f"Saved as {name}", bool(self.desk.problem))

    def delete(self):
        name = self.profile.get()
        if name not in self.desk.profiles:
            return self.say("Only your own profiles can be deleted", True)
        if messagebox.askyesno("Delete profile", f"Delete “{name}”? The links in use now stay.", parent=self.window):
            self.desk.delete(name)
            self.profile.set("")
            self.paint()
            self.say(f"{name} is deleted")

    def bring(self):
        path = filedialog.askopenfilename(parent=self.window, filetypes=FILES)
        if path:
            try:
                name = self.desk.bring(path)
            except (ValueError, OSError, TypeError, KeyError) as exc:
                return self.say(f"Not taken: {exc}", True)
            self.profile.set(name)
            self.paint()
            self.say(f"{name} is kept. Press Use to work with it")

    def export(self):
        name = self.profile.get()
        if name not in self.desk.profiles:
            return self.say("Save it as a profile first", True)
        path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".json", initialfile=f"{name}.json".replace("/", "-"), filetypes=FILES)
        if path:
            try:
                self.desk.export(name, path)
                self.say("Written")
            except OSError as exc:
                self.say(str(exc), True)

    def connect(self):
        told = self.desk.connect()
        bad = [f"{what + ': ' if what else ''}{why}" for what, why in told if why]
        self.say("; ".join(bad) if bad else "Open: " + "; ".join(what for what, _why in told) if told else "Nothing to open. Choose a MIDI output here, or an input under Integrations", bool(bad))

    def close_ports(self):
        self.desk.close_ports()
        self.say("The MIDI ports are closed")

    def find(self):
        try:
            names = self.desk.out.devices()
        except Exception as exc:                  # no MIDI part, or a driver that fails
            return set_text(self.state, f"Not available: {exc}")
        self.ports.configure(values=names)
        if not names:
            return set_text(self.state, "No MIDI output found")
        if self.port.get() not in names:
            self.port.set(names[0])
            self.change(port=names[0])

    def keys_changed(self):
        self.desk.keys.on = self.keys_on.get()
        self.desk.keep()

    def live_changed(self):
        if not self.desk.allow_live(self.live.get()):
            self.live.set(False)
            self.say("Sign in as somebody who may switch the output on", True)

    def osc_changed(self):
        text = self.osc_port.get().strip()
        if not text.isdecimal() or not 1024 <= int(text) <= 65535:
            self.osc_port.set(str(self.desk.out.settings["osc_port"]))
            return self.say("An OSC port is a number from 1024 to 65535", True)
        if (self.osc.get(), int(text)) != (self.desk.out.settings["osc"], self.desk.out.settings["osc_port"]):
            self.change(osc=self.osc.get(), osc_port=int(text))

    def add(self):
        try:
            numbers = {name: int(field.get()) for name, field in self.fields.items()}
            entry = clean_message({"bank": numbers["Bank"], "slot": numbers["Place"] - 1, "kind": self.kind.get(), "channel": int(self.channel.get()),
                                   "number": numbers["Number"], "value": numbers["Value"]})
        except ValueError as exc:
            return self.say("Only whole numbers here" if "invalid literal" in str(exc) else str(exc), True)
        messages = self.desk.out.settings["messages"]
        if entry in messages or len(messages) >= MOST:
            return self.say("This message is there already" if entry in messages else f"At most {MOST} messages", True)
        self.change(messages=[*messages, entry])
        self.paint()

    def remove(self):
        chosen = self.list.curselection()
        if chosen:
            messages = list(self.desk.out.settings["messages"])
            messages.pop(chosen[0])
            self.change(messages=messages)
            self.paint()

    def beat(self):
        try:
            out, sender = self.desk.out, self.desk.out.sender
            set_text(self.state, out.words + (f" · {sender.sent} sent" + (f" · {sender.dropped} left out" if sender.dropped else "") if sender is not None else ""))
            count = self.desk.blocked
            set_text(self.blocked, f"{count} command{'s' if count != 1 else ''} from outside not done" if count else "")
            self.job = self.window.after(300, self.beat)
        except tk.TclError:
            self.job = None

    def closed(self, event):
        if event.widget is self.window and self.job is not None:
            try:
                self.window.after_cancel(self.job)
            except tk.TclError:
                pass


def open_window(app):
    window = getattr(app, "sync_window", None)
    if window is None or not window.window.winfo_exists():
        window = app.sync_window = Window(app)
    window.window.lift()
    return window
