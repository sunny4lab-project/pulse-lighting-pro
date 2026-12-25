"""Stage Studio and Claude (Phase 6): connecting, what it costs, the limit, answers kept for next time. Part of stage_studio.py.

Written for an operator who has never heard of an API: the key is called an access key, money is shown in cents, and every
message says what to do. Everything online goes through ``ask_claude``: first the limit, then the question, then the account.
No answer can reach the lights: it is only shown here, and becomes part of the show when the operator adds it, with output off.
"""
import time
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

import ai_costs
from studio_layout import DESIGNS as MODES

MODE_WORDS = {"By hand": "You mark and set everything yourself. Nothing is suggested.",
              "Suggestions": "Fixed rules on this computer make suggestions. Free, and works without internet.",
              "With Claude": "An online helper looks at photos and requests. It costs a little each time, and you check every answer."}
BILLING_PAGE, KEY_PAGE = "https://platform.claude.com/spending/billing", "https://platform.claude.com/keys/api-keys"


def sureness(share):
    """A finder's own confidence, in words. It is an estimate, not a measured chance."""
    return "quite sure" if share >= .8 else "fairly sure" if share >= .5 else "not sure, look closely"


class ClaudeHelp:
    elsewhere = {}                         # only the tests change this: a pretended service on this computer

    # ----- which way of working -----------------------------------------------------------------------------------------
    def set_design(self, mode):
        """By hand, with suggestions made here, or with Claude. Only what is offered changes; nothing that was made is lost."""
        self.data["design"] = mode
        for name, button in self.mode_buttons.items():
            button.configure(style="Active.Compact.TButton" if name == mode else "Compact.TButton")
        self.mode_words.configure(text=MODE_WORDS[mode])
        self.show_step(self.step)
        if mode == "With Claude" and not self.has_key():
            self.connect()

    @property
    def design(self):
        return self.data.get("design", MODES[1])

    # ----- one question to Claude ---------------------------------------------------------------------------------------
    def ask_claude(self, kind, what, words, done, picture=0, op=None, **settings):
        """Ask, when a key is there and the limit allows it. ``done(head)`` gets the answer, or {"error"} in plain words."""
        if self.asking:
            self.tell("Claude is still working on your last question.")
            return False
        key = self.key()
        if not key:
            self.tell("Claude is not connected yet. Everything else works without it.")
            self.connect()
            return False
        try:
            number = self.account.begin(what, ai_costs.most(kind, picture))
        except ai_costs.LimitReached as reached:
            self.tell(str(reached))
            return False
        asking = self.asking = {"since": time.monotonic(), "words": words, "photo": self.photo}

        def answered(head, _body):
            try:
                paid = self.account.finish(number, head.get("usage"), head.get("certain", "error" not in head))
            except ai_costs.LimitReached:
                paid = None                                      # it stays counted with the most it can cost
            gone, self.asking = self.asking is not asking, None if self.asking is asking else self.asking
            self.paint_asking()
            self.service = {**self.service, "claude": "works" if "error" not in head else self.service_state(head)}
            if gone:                                             # the operator stopped waiting
                return
            self.last_paid = "" if not paid else f" It cost {ai_costs.money(paid)}."
            done(head)
        self.paint_asking()
        self.tell("")
        self.ask(op or kind, answered, key=key, **self.elsewhere, **settings)
        return True

    @staticmethod
    def service_state(head):
        return {"offline": "no internet connection", "slow": "it did not answer in time", "credit": "no credit left in the account",
                "key": "the key was not accepted", "busy": "busy, try again in a minute", "service": "its service has a problem"
                }.get(head.get("kind"), "works" if head.get("usage") else "it did not answer")

    def stop_waiting(self):
        """The window goes on at once. The question may already be paid for, so it stays in the account."""
        self.asking = None
        self.paint_asking()
        self.tell("Stopped waiting. If Claude had already begun, the question still counts. Nothing in your show changed.")

    def paint_asking(self):
        if self.asking:
            self.ask_words.configure(text=f"{self.asking['words']} {time.monotonic() - self.asking['since']:.0f} s. You can go on working.")
            if not self.ask_bar.winfo_manager():
                self.ask_bar.pack(fill="x", pady=(0, 6), before=self.canvas)
        elif self.ask_bar.winfo_manager():
            self.ask_bar.pack_forget()

    def price_words(self, kind, picture=0):
        return f"about {ai_costs.money(ai_costs.usual(kind, picture))}"

    def picture_size(self):
        import studio_ai
        return ai_costs.picture_tokens(*studio_ai.sent_size(*self.photo["size"])) if self.photo else 0

    def spent_words(self):
        """"This month: 34 cents of $5.00"."""
        try:
            spent = self.account.spent()
        except ai_costs.LimitReached as problem:
            return str(problem)
        limits = self.account.limits
        return f"Claude this month: {ai_costs.money(spent['month'])} of ${limits['month']:.2f}. Today: {ai_costs.money(spent['day'])} of ${limits['day']:.2f}."

    # ----- the key ------------------------------------------------------------------------------------------------------
    def key(self):
        return self.keys.load()

    def has_key(self):
        if self.keyed is None:                                   # asked once: the key store can be slow
            try:
                self.keyed = bool(self.key())
            except Exception:                                    # a locked or missing key store means: no key now
                self.keyed = False
        return self.keyed

    def service_words(self):
        """One short line wherever Claude is offered: can it be used now?"""
        state = self.service.get("claude")
        if not self.has_key():
            return "Not connected."
        return {"works": "Connected.", None: "Connected."}.get(state, f"Not available now: {state}.")

    def connect(self):
        if self.connection is not None and self.connection.window.winfo_exists():
            self.connection.window.lift()
        else:
            self.connection = ConnectWindow(self)
        return self.connection


class ConnectWindow:
    """Three steps: what it is, the key, the limit. Then what it has cost."""

    def __init__(self, studio):
        self.studio = studio
        window = self.window = tk.Toplevel(studio.window)
        window.title("Claude, the online helper")
        window.transient(studio.window)
        import design_system
        self.wide = min(round(560 * design_system.SYSTEM.scale), window.winfo_screenwidth() - 160)
        # Large text on a small screen: the window stops at the screen and its content scrolls.
        canvas = tk.Canvas(window, highlightthickness=0, background=studio.colour("bg"))
        bar = ttk.Scrollbar(window, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        body = ttk.Frame(canvas, padding=16)
        canvas.create_window(0, 0, window=body, anchor="nw")

        def fit(_event=None):
            canvas.configure(scrollregion=canvas.bbox("all"), width=body.winfo_reqwidth(), height=min(body.winfo_reqheight(), window.winfo_screenheight() - 120))
        body.bind("<Configure>", fit)
        window.bind("<MouseWheel>", lambda e: canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        ttk.Label(body, text="Claude, the online helper", style="PageTitle.TLabel").pack(anchor="w")
        self.text(body, "Claude looks at a photo of your stage, or reads what you want, and makes suggestions. You check them. It can never "
                        "control the lights, and your show never needs it: everything also works without it, and without internet.")
        self.text(body, f"It is a paid service of the company Anthropic. A photo costs {studio.price_words('photo', 4784)}, three scenes "
                        f"{studio.price_words('scenes')} (estimate, prices of {ai_costs.PRICED}). You pay the company directly.")
        self.head(body, "1. Get an access key")
        self.text(body, "Open an account, buy a little credit (5 dollars is plenty to begin), then make a key and copy it.")
        row = ttk.Frame(body)
        row.pack(anchor="w", pady=(2, 0))
        ttk.Button(row, text="Open the credit page", style="Compact.TButton", command=lambda: webbrowser.open(BILLING_PAGE)).pack(side="left", padx=(0, 8))
        ttk.Button(row, text="Open the key page", style="Compact.TButton", command=lambda: webbrowser.open(KEY_PAGE)).pack(side="left")
        self.head(body, "2. Paste it here")
        row = ttk.Frame(body)
        row.pack(fill="x", pady=(2, 0))
        self.entry = ttk.Entry(row, show="•")
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.entry.bind("<Return>", lambda _e: self.save_key())
        ttk.Button(row, text="Save and test", style="Primary.Compact.TButton", command=self.save_key).pack(side="left")
        self.state = self.text(body, "")
        self.forget = ttk.Button(body, text="Remove the key", style="Compact.TButton", command=self.remove_key)
        self.head(body, "3. Set your limit")
        row = ttk.Frame(body)
        row.pack(anchor="w", pady=(2, 0))
        limits, self.fields = studio.account.limits, {}
        for name, before in (("month", "At most $"), ("day", "a month, and $")):
            ttk.Label(row, text=before).pack(side="left", padx=(0, 4))
            field = self.fields[name] = ttk.Entry(row, width=7)
            field.insert(0, f"{limits[name]:.2f}")
            field.pack(side="left", padx=(0, 6))
            field.bind("<Return>", lambda _e: self.save_limits())
        ttk.Label(row, text="a day.").pack(side="left", padx=(0, 10))
        ttk.Button(row, text="Save limit", style="Compact.TButton", command=self.save_limits).pack(side="left")
        self.text(body, "Pulse asks nothing that could pass these amounts. This is Pulse's own account; the company's bill counts. You can set "
                        "a limit on their pages as well.")
        self.head(body, "What it has cost")
        self.costs = self.text(body, "")
        self.reset = ttk.Button(body, text="Begin a new account", style="Compact.TButton", command=self.reset_account)
        self.note = self.text(body, "")
        ttk.Button(body, text="Close", style="Compact.TButton", command=window.destroy).pack(anchor="e", pady=(12, 0))
        self.paint()

    def text(self, parent, words):
        made = ttk.Label(parent, text=words, wraplength=self.wide, justify="left", style="Muted.TLabel")
        made.pack(anchor="w", pady=(4, 0))
        return made

    @staticmethod
    def head(parent, words):
        ttk.Label(parent, text=words, style="Section.TLabel").pack(anchor="w", pady=(14, 0))

    def paint(self):
        studio = self.studio
        if studio.has_key():
            kept = f"kept in {studio.keys.place}" if studio.keys.place and not self.only_now else "kept only until this window's program closes"
            self.state.configure(text=f"A key is there, {kept}. {studio.service_words()}")
            self.forget.pack(anchor="w", pady=(4, 0), after=self.state)
        else:
            self.state.configure(text="No key yet. Pulse never shows it again and never puts it in a show or a file.")
            self.forget.pack_forget()
        try:
            rows = [studio.spent_words()]
            rows += [f"{time.strftime('%d %b %H:%M', time.localtime(e['at']))}   {e.get('what', '')}: "
                     + (ai_costs.money(e["cost"]) if e.get("state") == "known" else f"up to {ai_costs.money(e['cost'])} (counted in full, because it is not known)")
                     for e in studio.account.recent(6)]
            self.reset.pack_forget()
        except ai_costs.LimitReached as problem:
            rows = [str(problem)]
            self.reset.pack(anchor="w", pady=(4, 0), after=self.costs)
        self.costs.configure(text="\n".join(rows))

    only_now = False

    def save_key(self):
        studio = self.studio
        try:
            self.only_now = not studio.keys.save(self.entry.get())
        except ValueError as error:
            self.note.configure(text=str(error))
            return
        self.entry.delete(0, "end")
        studio.keyed, studio.service = True, {}
        self.note.configure(text="Testing the key. This costs nothing and sends nothing of your show…")

        def done(head, _body):
            state = head.get("claude", head.get("error", ""))
            studio.service = {"claude": state, "vision": head.get("vision")}
            if self.window.winfo_exists():
                self.note.configure(text="It works. Close this window and choose “Ask Claude”." if state == "works" else
                                    f"The key is saved, but Claude cannot be used now: {state}.")
                self.paint()
            studio.show_step(studio.step)
        studio.ask("status", done, key=studio.key())
        self.paint()

    def remove_key(self):
        self.studio.keys.delete()
        self.studio.keyed, self.studio.service = None, {}
        self.note.configure(text="The key is removed from this computer. To cancel it for good, delete it on the key page too.")
        self.paint()
        self.studio.show_step(self.studio.step)

    def save_limits(self):
        try:
            self.studio.account.set_limits(**{k: float(f.get().replace(",", ".").replace("$", "")) for k, f in self.fields.items()})
            self.note.configure(text="The limit is saved.")
        except (ValueError, OSError) as error:
            self.note.configure(text=str(error) if "limit" in str(error) else "Type amounts such as 5 or 2.50.")
        self.paint()

    def reset_account(self):
        if messagebox.askyesno("Begin a new account?", "The damaged file is kept beside it. Because nobody knows what was spent this month, the new "
                               "account begins with this month's limit used up. Raise the limit if you want to go on this month.", parent=self.window):
            self.studio.account.reset_damaged()
            self.paint()


__all__ = ["ClaudeHelp", "ConnectWindow", "MODES", "sureness"]
