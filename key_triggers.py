"""Keys of the computer keyboard that a person links to an action (Phase 8D). Off until switched on.

Pulse's own keys stay what they are: Escape is blackout, Space is GO, F1, F11 and F12 and the letters of the Live page keep their meaning and
cannot be linked. A key does nothing while somebody types, while another window has the keyboard, or without the right to play.
"""
import re
import sys
import time
import tkinter as tk
from tkinter import ttk

LETTERS = "abcdefijkmnquvwxyz"                    # without g h l o p r s t: performance_deck.SHORTCUTS
_FORM = re.compile(rf"(?:shift\+)?(?:f[2-9]|f10|kp_[a-z0-9]{{1,12}}|[{LETTERS}])")
TYPING = (tk.Entry, ttk.Entry, tk.Text, tk.Spinbox, ttk.Spinbox, ttk.Combobox, tk.Listbox, ttk.Treeview)
FORGET = 1.5                                      # seconds: a key whose release was never told counts as up again


def allowed(trigger):
    return isinstance(trigger, str) and trigger != "kp_enter" and trigger != "shift+kp_enter" and _FORM.fullmatch(trigger) is not None


def named(event):
    """"shift+f5" for a key press; None with Control, Command or Alt held: those belong to menus."""
    state = event.state if isinstance(event.state, int) else 0
    others = {"darwin": 4 | 8 | 16, "win32": 4 | 0x20000}.get(sys.platform, 4 | 8)      # NumLock is 16 on Linux and 8 on Windows
    if state & others:
        return None
    return ("shift+" if state & 1 else "") + event.keysym.lower()


class KeyTriggers:
    def __init__(self, app, clock=time.monotonic):
        self.app, self.clock, self.on, self.down, self.refused = app, clock, False, {}, ""
        app.r.bind_all("<KeyPress>", self.press, add="+")
        app.r.bind_all("<KeyRelease>", self.release, add="+")

    def press(self, event):
        profile = self.app.control_profiles
        learning = profile.learning == "Key"
        if not (self.on or learning) or isinstance(event.widget, TYPING):
            return None
        now, name = self.clock(), named(event)
        again = event.keycode in self.down and now - self.down[event.keycode] < FORGET
        self.down[event.keycode] = now
        if again or name is None:                 # a key held down repeats itself: one press is one action
            return None
        try:
            if str(event.widget.winfo_toplevel()) != str(self.app.r):
                return None
        except (AttributeError, tk.TclError):
            return None
        if learning:
            if allowed(name):
                profile.dispatch("Key", name)
            elif not name.endswith(("shift_l", "shift_r", "caps_lock")):
                self.refused = f"“{name}” is not free. Try F2 to F10 or another letter"
            return "break" if allowed(name) else None
        route = profile.routes.get(("Key", name))
        if route is None:
            return None
        done = self.app.run_command(*route, at_console=True)
        profile.events.append(("Key", name, f"Done: {route[0]}" if done else "Not done: not allowed now"))
        return "break"

    def release(self, event):
        if event.keycode in self.down:            # Linux tells a repeat as release and press at once: only a real pause frees the key
            keycode, stamp = event.keycode, self.down[event.keycode]

            def free():
                if self.down.get(keycode) == stamp:
                    self.down.pop(keycode, None)
            try:
                self.app.r.after(60, free)
            except tk.TclError:
                pass
