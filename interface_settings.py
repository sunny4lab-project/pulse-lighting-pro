"""Settings › Interface: theme and text size, applied live and remembered.

A change re-themes or re-sizes every open window in place (design_system). It does not touch
the lighting engine or the output worker, so a running show keeps playing and DMX keeps flowing.
"""
import tkinter as tk
import ui_kit
from tkinter import ttk

import design_system as ds
from operator_preferences import save_preferences


def remember(app, **values):
    app.operator_preferences.update(values)
    try:
        save_preferences(app.operator_preferences)
    except OSError:
        pass                       # read-only settings folder: the choice still applies to this session


def apply_theme(app, name):
    took = ds.SYSTEM.set_theme(name)
    remember(app, theme=name)
    return took


def apply_scale(app, percent):
    percent = ds.normalise_scale(percent)
    took = ds.SYSTEM.set_scale(percent)
    remember(app, ui_scale=percent)
    return took


def field(parent, label, **options):
    """A caption over a full-width choice, as every field in the review frames is drawn."""
    ttk.Label(parent, text=label, style="Muted.TLabel").pack(anchor="w")
    box = ttk.Combobox(parent, state="readonly", **options)
    box.pack(fill="x", pady=(2, 9))
    return box


def hint(parent, text="", share=1.0):
    """A muted explanation. The Settings page wraps it to ``share`` of its card (wrap_hints), worked out
    from the window, so a hint can neither widen its card nor keep it wide when the window shrinks."""
    label = ttk.Label(parent, text=text, style="Muted.TLabel", justify="left", wraplength=ds.SYSTEM.px(240))
    label._card_share = share
    label.pack(anchor="w", pady=(0, 6))
    return label


def wrap_hints(card, width):
    """Wrap the hints of a card that is ``width`` pixels wide."""
    from widget_updates import set_options
    waiting = [card]
    while waiting:
        widget = waiting.pop()
        waiting.extend(widget.winfo_children())
        share = getattr(widget, "_card_share", None)
        if share:
            set_options(widget, wraplength=max(120, int((width - 40) * share) - (0 if share == 1 else 12)))


def build_interface_settings(parent, app, scale_var=None):
    """Settings › Interface (Figma 87:1606)."""
    theme = tk.StringVar(parent, value=ds.SYSTEM.theme.name)
    themes = field(parent, "Theme", textvariable=theme, values=list(ds.THEMES))
    about = hint(parent)

    def describe(*_):
        others = ", ".join(name for name in ds.THEMES if name != theme.get())
        about.configure(text=f"{ds.THEMES[theme.get()].description}. Other themes: {others}")
    theme.trace_add("write", describe)
    describe()
    themes.bind("<<ComboboxSelected>>", lambda _e: apply_theme(app, theme.get()))

    scale = scale_var if scale_var is not None else tk.IntVar(parent)
    size = tk.StringVar(parent)
    scale.trace_add("write", lambda *_: size.set(f"{scale.get()}%"))
    scale.set(round(ds.SYSTEM.scale * 100))
    sizes = field(parent, "Text size", textvariable=size, values=[f"{percent}%" for percent in ds.SCALES])

    def choose_size(_event):
        scale.set(int(size.get().rstrip("%")))
        apply_scale(app, scale.get())
    sizes.bind("<<ComboboxSelected>>", choose_size)
    hint(parent, "Text, buttons and DMX values grow together. Changing the theme or size never interrupts "
                 "output or playback.")
    app.interface_theme, app.interface_scale = theme, scale
    app.interface_theme_box, app.interface_size_box = themes, sizes


TIMEOUT_LABELS = {0: "Off (never lock)", 5: "5 minutes", 15: "15 minutes", 30: "30 minutes",
                  60: "1 hour", 240: "4 hours"}


def build_workstation_settings(parent, app):
    """Settings › Workstation & sign-in (Trusted Workstation Mode; Figma 87:1622)."""
    import sqlite3
    from tkinter import messagebox
    from local_operators import TIMEOUT_CHOICES
    operators = app.operators
    import fluid_text
    message = ui_kit.outlined(parent, background="#0a1119", highlightthickness=1, highlightbackground="#35536c",
                       padx=10, pady=8)
    message.pack(fill="x", pady=(0, 6))
    status = tk.Label(message, background="#0a1119", foreground="#5de1a0", font=("Segoe UI", 9), justify="left",
                      anchor="w", wraplength=ds.SYSTEM.px(240))
    status._card_share = .9
    status.pack(anchor="w")
    trusted = tk.BooleanVar(parent, value=operators.trusted)
    step_up = tk.BooleanVar(parent, value=operators.settings.get("step_up", True))
    timeout = tk.StringVar(parent)
    trusted_box = ttk.Checkbutton(parent, text="Remember authorized operator", variable=trusted)
    trusted_box.pack(anchor="w")
    step_box = ttk.Checkbutton(parent, text="Administrator step-up for settings", variable=step_up)
    step_box.pack(anchor="w", pady=(2, 6))
    timeout_box = field(parent, "Idle lock", textvariable=timeout, values=[TIMEOUT_LABELS[m] for m in TIMEOUT_CHOICES])

    def paint():
        try:
            if not operators.enabled:
                status.configure(text="No operator accounts yet", foreground="#e9ba73")
                detail.configure(text="Everything except physical output works without an account. Create the "
                                      "first Administrator with Manage accounts to use Output.")
            elif operators.signed_in:
                name, role, _ = operators.session
                status.configure(text=("Trusted workstation · signed in: " if operators.trusted else "Signed in: ")
                                 + f"{name} ({role})"
                                 + (" · restored" if operators.restored else ""), foreground="#5de1a0")
                detail.configure(text=("Trusted workstation: this operator stays signed in across restarts "
                                       "until Lock console or Switch operator." if operators.trusted else
                                       "Shared console: sign in again after a restart.")
                                 + " Locking never stops playback or output, and the idle lock waits "
                                   "while output is live or the timeline runs.")
            else:
                status.configure(text="Console locked", foreground="#e9ba73")
                detail.configure(text="Sign in to change looks or cues. The show keeps running; Blackout and "
                                      "Output OFF always work.")
            minutes = operators.timeout // 60 if operators.timeout else 0
            if minutes not in TIMEOUT_LABELS:
                minutes = 15
            timeout.set(TIMEOUT_LABELS[minutes])
            trusted.set(operators.trusted)
            step_up.set(operators.settings.get("step_up", True))
            state = ["!disabled"] if operators.enabled else ["disabled"]
            for widget in (trusted_box, timeout_box, step_box):
                widget.state(state)
        except tk.TclError:
            pass

    def change(**values):
        try:
            if operators.needs_step_up("workstation") and operators.signed_in \
                    and operators.session[1] == "Administrator":
                app.sign_in(on_success=lambda: change(**values), step_up=True,
                            reason="Enter the Administrator password to change workstation settings.")
                paint()
                return
            operators.configure_workstation(**values)
        except PermissionError as exc:
            messagebox.showerror("Workstation & sign-in", f"{exc}. Sign in as an Administrator.", parent=app.r)
        except (ValueError, OSError, sqlite3.Error) as exc:
            messagebox.showerror("Workstation & sign-in", str(exc), parent=app.r)
        paint()

    trusted_box.configure(command=lambda: change(trusted=trusted.get()))
    step_box.configure(command=lambda: change(step_up=step_up.get()))
    timeout_box.bind("<<ComboboxSelected>>", lambda _e: change(timeout_minutes=next(
        m for m, label in TIMEOUT_LABELS.items() if label == timeout.get())))
    for row in ((("Switch operator", app.switch_operator), ("Lock console", app.lock_console)),
                (("Sign in", lambda: app.sign_in(on_success=paint)), ("Manage accounts", app.operator_accounts)),
                (("Forget this workstation", lambda: (operators.forget_workstation(), paint())),)):
        actions = fluid_text.flow(ttk.Frame(parent))
        actions.pack(fill="x", pady=(0, 6))
        for text, command in row:
            ttk.Button(actions, text=text, style="Key.TButton", command=command).pack(side="left", padx=(0, 8))
    detail = hint(parent)
    previous = getattr(app, "session_painter", None)
    app.session_painter = lambda: (paint(), previous() if previous else None)
    paint()
