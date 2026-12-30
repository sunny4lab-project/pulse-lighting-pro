"""One form to create an account, in place of four small boxes that closed without a word (Phase 8, fix 4).

The rules stand in the form and are checked while typing; nothing closes until the account exists. The first account is the
Administrator and is signed in at once. Accounts, roles and the way passwords are kept are those of local_operators.py."""
import sqlite3
import tkinter as tk
from tkinter import ttk

from local_operators import ROLE_PERMISSIONS

LEAST = 12
KEEP_WORDS = "Keep me signed in on this computer"
GOOD, WARN = "#3ddc97", "#f5b84b"
ROLE_WORDS = {"Administrator": "everything, accounts too", "Lighting Engineer": "programming, patch and output", "Operator": "running the show", "Trainee": "practice only"}


def trouble(name, password, again):
    """What is still missing, in words for the operator, or ""."""
    if not name.strip():
        return "Type a user name"
    if not name.isprintable() or len(name) > 64:
        return "The user name is too long or has unusual characters"
    if len(password) < LEAST:
        left = LEAST - len(password)
        return f"The password needs {LEAST} characters or more: {left} to go" if password else f"Choose a password of {LEAST} characters or more"
    if len(password) > 256:
        return "The password is too long"
    if password != again:
        return "Type the same password in the last box" if len(again) < len(password) else "The two passwords are not the same"
    return ""


def _window(app, title):
    window = tk.Toplevel(app.r)
    window.title(title)
    window.transient(app.r)
    window.resizable(False, False)
    frame = ttk.Frame(window, padding=18)
    frame.pack(fill="both", expand=True)
    return window, frame


class CreateAccount:
    def __init__(self, app, on_success=None):
        self.app, self.on_success, self.first = app, on_success, not app.operators.enabled
        window, frame = self.window, self.frame = _window(app, "Create your sign-in" if self.first else "Add a person")
        ttk.Label(frame, text="Create your sign-in" if self.first else "Add a person", style="Section.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(frame, style="Muted.TLabel", wraplength=380, justify="left",
                  text="It stays on this computer. You need it to send light to the stage. Blackout always works without it."
                  if self.first else "Each person has a name, a password and what they may do.").grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 12))
        self.values = {key: tk.StringVar(window) for key in ("name", "password", "again")}
        self.boxes = {}
        for row, (key, words) in enumerate((("name", "User name"), ("password", "Password"), ("again", "Password again")), 2):
            ttk.Label(frame, text=words).grid(row=row, column=0, sticky="w", padx=(0, 14))
            box = self.boxes[key] = ttk.Entry(frame, textvariable=self.values[key], width=30, show="" if key == "name" else "•")
            box.grid(row=row, column=1, sticky="ew", pady=3)
            self.values[key].trace_add("write", lambda *_: self.check())
        self.role = tk.StringVar(window, "Administrator" if self.first else "Operator")
        if not self.first:
            ttk.Label(frame, text="May do").grid(row=5, column=0, sticky="w")
            ttk.Combobox(frame, textvariable=self.role, values=tuple(ROLE_PERMISSIONS), state="readonly", width=28).grid(row=5, column=1, sticky="ew", pady=3)
            note = ttk.Label(frame, style="Muted.TLabel")
            note.grid(row=6, column=1, sticky="w")
            tell = lambda *_: note.configure(text=ROLE_WORDS.get(self.role.get(), ""))
            self.role.trace_add("write", tell)
            tell()
        self.shown = tk.BooleanVar(window, False)
        ttk.Checkbutton(frame, text="Show the password", variable=self.shown, command=self.reveal).grid(row=7, column=1, sticky="w", pady=(4, 0))
        self.keep = tk.BooleanVar(window, False)
        if self.first:
            ttk.Checkbutton(frame, text=KEEP_WORDS, variable=self.keep).grid(row=8, column=1, sticky="w", pady=(4, 0))
        self.status = ttk.Label(frame, wraplength=380, justify="left")
        self.status.grid(row=9, column=0, columnspan=2, sticky="w", pady=(10, 0))
        ends = ttk.Frame(frame)
        ends.grid(row=10, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(ends, text="Cancel", command=window.destroy).pack(side="right")
        self.button = ttk.Button(ends, text="Create and sign in" if self.first else "Add", style="Go.TButton", command=self.submit)
        self.button.pack(side="right", padx=6)
        window.bind("<Return>", lambda _e: self.submit())
        window.bind("<Escape>", lambda _e: (app.set_black(True), window.destroy()))      # Esc is blackout everywhere
        self.check()
        self.boxes["name"].focus_set()

    def reveal(self):
        for key in ("password", "again"):
            self.boxes[key].configure(show="" if self.shown.get() else "•")

    def say(self, words, colour):
        self.status.configure(text=words, foreground=colour)

    def check(self):
        left = trouble(*(self.values[k].get() for k in ("name", "password", "again")))
        self.button.configure(state="disabled" if left else "normal")
        self.say(left + "." if left else "Ready.", WARN if left else GOOD)
        return not left

    def submit(self):
        if not self.check():
            return
        app, name, password = self.app, self.values["name"].get(), self.values["password"].get()
        try:
            app.operators.add(name, password, self.role.get())
            if self.first and not app.operators.login(name, password, keep=self.keep.get()):
                raise ValueError("The account exists. Sign in with it")
        except (ValueError, OSError, sqlite3.Error) as error:         # PermissionError is an OSError
            self.say(str(error) + ".", WARN)
            return
        self.values["password"].set("")
        self.values["again"].set("")
        self.window.destroy()
        app.paint_session()
        if self.on_success:
            app.r.after_idle(self.on_success)


def open_create_account(app, on_success=None):
    held = getattr(app, "create_account_form", None)
    if held is not None and held.window.winfo_exists():
        held.window.lift()
        return held
    app.create_account_form = CreateAccount(app, on_success)
    return app.create_account_form


def open_accounts(app):
    """What one can do with accounts, as buttons. Without any account the form opens at once."""
    if not app.operators.enabled:
        return open_create_account(app)
    window, frame = _window(app, "Operator accounts")
    ttk.Label(frame, text=app.session_text(), style="Muted.TLabel").pack(anchor="w", pady=(0, 10))

    def go(action):
        window.destroy()
        action()

    def person():
        if app.command_allowed("users"):
            open_create_account(app)
    for words, action in (("Sign in", lambda: app.sign_in(on_success=app.paint_session)), ("Add a person…", person), ("Lock the console", app.lock_console)):
        ttk.Button(frame, text=words, width=28, command=lambda a=action: go(a)).pack(fill="x", pady=3)
    ttk.Button(frame, text="Close", command=window.destroy).pack(anchor="e", pady=(10, 0))
    window.bind("<Escape>", lambda _e: (app.set_black(True), window.destroy()))
    return window
