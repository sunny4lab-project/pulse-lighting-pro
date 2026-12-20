"""Settings › Interface: theme and text size, applied live and remembered.

A change re-themes or re-sizes every open window in place (design_system). It does not touch
the lighting engine or the output worker, so a running show keeps playing and DMX keeps flowing.
"""
import tkinter as tk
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


def build_interface_settings(parent, app, scale_var=None):
    box = ttk.LabelFrame(parent, text="Interface", padding=12)
    box.pack(anchor="w", fill="x", pady=(12, 6))
    ttk.Label(box, text="Theme", style="Section.TLabel").grid(row=0, column=0, sticky="w")
    theme = tk.StringVar(box, value=ds.SYSTEM.theme.name)
    themes = ttk.Frame(box)
    themes.grid(row=1, column=0, sticky="w", pady=(2, 10))
    for index, (name, entry) in enumerate(ds.THEMES.items()):
        ttk.Radiobutton(themes, text=f"{name} · {entry.description}", value=name, variable=theme,
                        command=lambda: apply_theme(app, theme.get())).grid(row=index, column=0, sticky="w", pady=1)
    ttk.Label(box, text="Text size", style="Section.TLabel").grid(row=2, column=0, sticky="w")
    scale = scale_var if scale_var is not None else tk.IntVar(box)
    scale.set(round(ds.SYSTEM.scale * 100))
    sizes = ttk.Frame(box)
    sizes.grid(row=3, column=0, sticky="w", pady=(2, 6))
    for index, percent in enumerate(ds.SCALES):
        ttk.Radiobutton(sizes, text=f"{percent} %", value=percent, variable=scale,
                        command=lambda: apply_scale(app, scale.get())).grid(row=0, column=index, padx=(0, 12))
    ttk.Label(box, text="Text, buttons and DMX values grow together; layouts reflow instead of shrinking text. "
                        "Changing theme or size never interrupts output or playback.",
              style="Muted.TLabel", wraplength=560).grid(row=4, column=0, sticky="w")
    app.interface_theme, app.interface_scale = theme, scale
    return box


TIMEOUT_LABELS = {0: "Never (trusted workstation)", 5: "5 minutes", 15: "15 minutes", 30: "30 minutes",
                  60: "1 hour", 240: "4 hours"}


def build_workstation_settings(parent, app):
    """Settings › Workstation and sign-in (Trusted Workstation Mode)."""
    import sqlite3
    from tkinter import messagebox
    from local_operators import TIMEOUT_CHOICES
    operators = app.operators
    box = ttk.LabelFrame(parent, text="Workstation and sign-in", padding=12)
    box.pack(anchor="w", fill="x", pady=(6, 6))
    status = ttk.Label(box, style="Section.TLabel")
    status.grid(row=0, column=0, columnspan=3, sticky="w")
    detail = ttk.Label(box, style="Muted.TLabel", wraplength=620, justify="left")
    detail.grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 8))
    trusted = tk.BooleanVar(box, value=operators.trusted)
    step_up = tk.BooleanVar(box, value=operators.settings.get("step_up", True))
    timeout = tk.StringVar(box)
    trusted_box = ttk.Checkbutton(box, text="Trusted workstation: remember the operator and restore the session "
                                            "after a restart", variable=trusted)
    trusted_box.grid(row=2, column=0, columnspan=3, sticky="w")
    ttk.Label(box, text="Lock after inactivity").grid(row=3, column=0, sticky="w", pady=(6, 0))
    timeout_box = ttk.Combobox(box, textvariable=timeout, state="readonly", width=26,
                               values=[TIMEOUT_LABELS[m] for m in TIMEOUT_CHOICES])
    timeout_box.grid(row=3, column=1, sticky="w", pady=(6, 0), padx=(8, 0))
    step_box = ttk.Checkbutton(box, text="Ask for an Administrator password before account or workstation changes",
                               variable=step_up)
    step_box.grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))
    actions = ttk.Frame(box)
    actions.grid(row=5, column=0, columnspan=3, sticky="w", pady=(10, 0))

    def paint():
        try:
            if not operators.enabled:
                status.configure(text="No operator accounts yet")
                detail.configure(text="Everything except physical output works without an account. Create the "
                                      "first Administrator with Manage accounts to use Output.")
            elif operators.signed_in:
                name, role, _ = operators.session
                status.configure(text=f"Signed in: {name} ({role})" + (" · restored on this workstation"
                                                                         if operators.restored else ""))
                detail.configure(text=("Trusted workstation: this operator stays signed in across restarts "
                                       "until Lock console or Switch operator." if operators.trusted else
                                       "Shared console: sign in again after a restart.")
                                 + " Locking never stops playback or output, and the idle lock waits "
                                   "while output is live or the timeline runs.")
            else:
                status.configure(text="Console locked")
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
            messagebox.showerror("Workstation and sign-in", f"{exc}. Sign in as an Administrator.", parent=app.r)
        except (ValueError, OSError, sqlite3.Error) as exc:
            messagebox.showerror("Workstation and sign-in", str(exc), parent=app.r)
        paint()

    trusted_box.configure(command=lambda: change(trusted=trusted.get()))
    step_box.configure(command=lambda: change(step_up=step_up.get()))
    timeout_box.bind("<<ComboboxSelected>>", lambda _e: change(timeout_minutes=next(
        m for m, label in TIMEOUT_LABELS.items() if label == timeout.get())))
    for text, command in (("Sign in", lambda: app.sign_in(on_success=paint)), ("Switch operator", app.switch_operator),
                          ("Lock console", app.lock_console),
                          ("Forget this workstation", lambda: (operators.forget_workstation(), paint())),
                          ("Manage accounts…", app.operator_accounts)):
        ttk.Button(actions, text=text, command=command).pack(side="left", padx=(0, 8))
    previous = getattr(app, "session_painter", None)
    app.session_painter = lambda: (paint(), previous() if previous else None)
    paint()
    return box
