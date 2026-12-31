"""Let a window work for a moment, and come back for certain (tests and checks only).

Tk's own update() returns when nothing is due any more. With a clock that draws pictures, and a screen that takes longer for a picture than the
clock waits, something is always due: it then never returns. The program's main loop has no such end to wait for."""
import time

DONT_WAIT = 2                                     # TCL_DONT_WAIT


def pump(root, most=.25):
    end = time.monotonic() + most
    root.update_idletasks()
    while root.tk.dooneevent(DONT_WAIT) and time.monotonic() < end:
        pass
