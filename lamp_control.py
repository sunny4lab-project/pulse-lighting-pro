"""Switch on the lamps of heads that have a real lamp (Phase 8, fix 3; asked for by the owner on 27 December 2026).

This is the only service command Pulse can send, and only like this:
* the light's profile says which values mean "Lamp on"; without that there is no button for the light;
* Output runs, blackout is released, the operator may use the hardware and has said that people are clear;
* the value is held for five seconds and then the channel goes back to its resting value. Nothing repeats it, no scene, effect or
  remote can ask for it, and blackout ends it at once. "Lamp off" and "Reset" are never sent."""
import re
import time
import tkinter as tk
from tkinter import ttk

HOLD = 5.0
LAMP_ON = re.compile(r"^\s*lamp\s*on\s*$", re.I)
GOOD, WARN = "#3ddc97", "#f5b84b"


def command(profile):
    """(slot, value) that switches this light's lamp on, or None. The middle of the range, and only if no other command shares it."""
    for slot, ranges in (profile or {}).get("ranges", {}).items():
        for low, high, label in ranges:
            if LAMP_ON.match(str(label)):
                value = (low + high) // 2
                if not any(a <= value <= b and not LAMP_ON.match(str(other)) for a, b, other in ranges):
                    return int(slot), value
    return None


def lamps(patch):
    """{name: (universe, place in the frame, value)} of the lights whose lamp Pulse knows how to switch on."""
    from rdm_import import rdm_records
    from safe_frame import profile_for
    from show_profiles import catalog_for
    records, catalog, known, found = rdm_records(patch), catalog_for(patch), {}, {}
    for name, f in patch.fixtures.items():
        key = name if name in records else (f.footprint, tuple(sorted(f.channels.items())))
        if key not in known:
            known[key] = command(profile_for(f, records, catalog)[0])
        if known[key]:
            slot, value = known[key]
            found[name] = (f.universe, f.address + slot - 2, value)
    return found


def refusal(app):
    """Why the lamps cannot be switched on now, or ""."""
    live = getattr(app, "live_output", None)
    if live is None or not live.running or getattr(live, "waiting", False):
        return "Turn Output on first"
    if app.patch.blackout:
        return "Release blackout first. The lights stay as dark as your scene is"
    if not app.command_allowed("hardware", notify=False):
        return "Sign in as somebody who may use the hardware"
    if active(app):
        return "Wait: the command is being sent"
    return ""


def active(app):
    held = getattr(app, "lamp_hold", None)
    return held is not None and time.monotonic() < held[0]


def switch_on(app, names):
    """Start the five seconds. ValueError says why not. Returns the names."""
    problem = refusal(app)
    if problem:
        raise ValueError(problem)
    if not app.command_allowed("hardware"):                 # noted in the activity list
        raise ValueError("Sign in as somebody who may use the hardware")
    known = lamps(app.patch)
    wanted = [n for n in names if n in known]
    if not wanted:
        raise ValueError("Choose a light with a lamp")
    app.lamp_hold = (time.monotonic() + HOLD, tuple(known[n] for n in wanted), app.patch)
    return wanted


def overlay(app, frames):
    """The frames of the show, with the lamp value in its place while the five seconds last. The same object when nothing is held."""
    held = getattr(app, "lamp_hold", None)
    if held is None:
        return frames
    until, places, patch = held
    if time.monotonic() >= until or app.patch.blackout or patch is not app.patch:
        app.lamp_hold = None
        return frames
    result = dict(frames)
    for universe, at, value in places:
        if universe in result:
            line = bytearray(result[universe])
            line[at] = value
            result[universe] = bytes(line)
    return result


class LampWindow:
    def __init__(self, app):
        from profile_dialogs import _fit_dialog, _scrolled_tree
        self.app = app
        window = self.window = tk.Toplevel(app.r)
        window.title("Lamps")
        _fit_dialog(window, app.r, 640, 520)
        window.transient(app.r)
        frame = ttk.Frame(window, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Lamps", style="PageTitle.TLabel").pack(anchor="w")
        ttk.Label(frame, style="Muted.TLabel", wraplength=590, justify="left",
                  text="For heads with a real lamp. A lamp needs a minute or two to reach full light. One that was just switched off must cool for about "
                       "10 minutes first. Pulse cannot see whether a lamp is lit: look at the light.").pack(anchor="w", pady=(4, 10))
        foot = ttk.Frame(frame)
        foot.pack(side="bottom", fill="x")
        area, self.tree = _scrolled_tree(frame, (("name", "Light", 180), ("group", "Group", 180), ("address", "Universe / address", 160)), 6)
        area.pack(fill="both", expand=True)
        self.tree.configure(selectmode="extended")
        self.clear = tk.BooleanVar(window, False)
        ttk.Checkbutton(foot, text="People are clear of these lights, and nobody looks into them", variable=self.clear, command=self.look).pack(anchor="w", pady=(10, 0))
        self.status = ttk.Label(foot, wraplength=590, justify="left")
        self.status.pack(anchor="w", pady=(8, 8))
        self.button = ttk.Button(foot, text="Lamps on", style="Primary.Compact.TButton", command=self.press)
        self.button.pack(side="left")
        ttk.Button(foot, text="Close", style="Compact.TButton", command=window.destroy).pack(side="right")
        self.known = lamps(app.patch)
        for name in self.known:
            f = app.patch.fixtures[name]
            self.tree.insert("", "end", iid=name, values=(name, f.group, f"{f.universe} / {f.address}"))
        self.tree.selection_set(list(self.known))
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.look())
        window.bind("<Escape>", lambda _e: app.set_black(True))
        self.sent = None
        self.tick()

    def tick(self):
        if self.window.winfo_exists():
            self.look()
            self.window.after(400, self.tick)

    def look(self):
        chosen, problem = self.tree.selection(), refusal(self.app)
        self.button.configure(text=f"Lamps on ({len(chosen)})" if chosen else "Lamps on",
                              state="normal" if chosen and self.clear.get() and not problem else "disabled")
        if not self.known:
            words, colour = "No light in this show has a lamp command in its profile.", WARN
        elif active(self.app):
            words, colour = "Sending “lamp on” for five seconds…", GOOD
        elif self.sent and not problem:
            words, colour = f"Sent to {self.sent}. Wait a minute or two, then look at the lights.", GOOD
        else:
            words, colour = (problem + "." if problem else "Tick the box above first." if not self.clear.get() else "Ready."), (GOOD if not problem and self.clear.get() else WARN)
        self.status.configure(text=words, foreground=colour)

    def press(self):
        try:
            names = switch_on(self.app, self.tree.selection())
        except ValueError as error:
            self.sent = None
            self.status.configure(text=str(error) + ".", foreground=WARN)
            return
        self.sent = ", ".join(names)
        self.clear.set(False)                                # asked again for the next time
        self.look()


def open_lamps(app):
    held = getattr(app, "lamp_window", None)
    if held is not None and held.window.winfo_exists():
        held.window.destroy()
    app.lamp_window = LampWindow(app)
    return app.lamp_window
