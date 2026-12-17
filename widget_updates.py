"""Change widget options only when they differ.

On macOS (Tk Aqua) every configure() repaints the window, and several pages refresh their
readouts a few times a second; re-applying unchanged values kept the GUI at ~20 % CPU.
"""
import tkinter as tk


def set_options(widget, **options):
    changed = {}
    for key, value in options.items():
        try:
            current = widget.cget(key)
        except tk.TclError:
            changed[key] = value
            continue
        wanted = widget.tk.call("list", *value) if isinstance(value, (list, tuple)) else value
        if str(current) == str(wanted):
            continue
        try:
            if float(str(current)) == float(str(wanted)):
                continue
        except ValueError:
            pass
        changed[key] = value
    if changed:
        widget.configure(**changed)
