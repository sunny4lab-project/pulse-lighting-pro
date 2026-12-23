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


class LightSwatch(tk.Label):
    """A key that shows the colour a light will get, in every theme.

    The design system gives every widget the theme's colours, so in Graphite the "Cyan" key was lime while it
    still sent cyan. This one's background goes to Tk directly and design_system._recolour leaves it alone.
    It is a label because macOS draws native buttons and ignores their background."""
    light_colour = True

    def __init__(self, parent, colour=None, command=None, **options):
        super().__init__(parent, cursor="hand2", takefocus=True, **options)
        self.command, self.enabled = command, True
        for sequence in ("<Button-1>", "<Return>", "<space>"):
            self.bind(sequence, lambda _event: self.invoke())
        self.paint(colour)

    def paint(self, colour):
        """The light's colour, or None for a plain key (this effect has no colours of its own)."""
        if colour is None:
            set_options(self, background="#1d3042")
        elif str(self.cget("background")) != colour:
            self.tk.call(self._w, "configure", "-background", colour)

    def invoke(self):
        if self.enabled and str(self.cget("state")) != "disabled" and self.command is not None:
            return self.command()
        return None
