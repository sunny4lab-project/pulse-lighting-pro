"""Service template editor (show menu › Service template…).

Two lists - the service order (one cue per part of the service) and the quick looks on the Live deck.
Pick a row, change its colour, intensity, position, effect and transition time, and press Apply.
"Try on stage" runs the look through the programmer now (undoable; Release puts the cue back).
"Create service show…" writes a new show with one cue per service part from the open show's
fixtures and presets; the open show's file is never changed. The template is saved with the show.
"""
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

import service_template as st

NO_CHANGE = "Leave as it is"


def open_service_template(app, parent=None):
    window = tk.Toplevel(parent or app.r)
    window.title("Service template")
    window.transient(parent or app.r)
    template = st.for_show(app)
    state = {"part": "segments", "index": None}

    outer = ttk.Frame(window, padding=14)
    outer.pack(fill="both", expand=True)
    ttk.Label(outer, text="Service template", style="Section.TLabel").pack(anchor="w")
    ttk.Label(outer, style="Muted.TLabel", wraplength=640, justify="left",
              text="Suggested looks for a service. Colours and intensities are applied to every fixture that has "
                   "them; positions use this show's position presets. Your fixtures, calibration and saved show "
                   "are not changed.").pack(anchor="w", pady=(2, 10))
    body = ttk.Frame(outer)
    body.pack(fill="both", expand=True)

    tabs = ttk.Frame(body)
    tabs.grid(row=0, column=0, sticky="ew")
    listing = ttk.Treeview(body, columns=("colour", "intensity", "effect", "fade"), show="tree headings",
                           height=12, selectmode="browse")
    for column, title, width in (("#0", "Look", 170), ("colour", "Colour", 80), ("intensity", "Intensity", 80),
                                 ("effect", "Effect", 110), ("fade", "Fade", 60)):
        listing.heading(column, text=title)
        listing.column(column, width=width, stretch=column == "#0")
    listing.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
    body.columnconfigure(0, weight=1)
    body.rowconfigure(1, weight=1)

    form = ttk.Frame(body, padding=(14, 0, 0, 0))
    form.grid(row=0, column=1, rowspan=2, sticky="nsew")
    name = tk.StringVar(window)
    colour = tk.StringVar(window)
    intensity = tk.StringVar(window)
    position = tk.StringVar(window)
    effect = tk.StringVar(window)
    rate = tk.StringVar(window)
    depth = tk.StringVar(window)
    fade = tk.StringVar(window)
    import position_presets
    rows = (("Name", ttk.Entry(form, textvariable=name, width=24)),
            ("Colour", None),
            ("Intensity %", ttk.Spinbox(form, from_=0, to=100, increment=5, textvariable=intensity, width=8)),
            ("Position", ttk.Combobox(form, textvariable=position, state="readonly", width=22,
                                      values=(NO_CHANGE, *position_presets.PRESETS))),
            ("Effect", ttk.Combobox(form, textvariable=effect, state="readonly", width=22,
                                    values=(NO_CHANGE, st.STOP_EFFECTS, *st.SERVICE_EFFECTS))),
            ("Effect speed (Hz)", ttk.Spinbox(form, from_=0, to=10, increment=.05, textvariable=rate, width=8)),
            ("Effect size %", ttk.Spinbox(form, from_=0, to=100, increment=5, textvariable=depth, width=8)),
            ("Transition (s)", ttk.Spinbox(form, from_=0, to=60, increment=.5, textvariable=fade, width=8)))
    swatch = tk.Label(form, width=4, relief="groove")
    swatch.light_colour = True                 # shows the look's own colour, whatever the theme
    colour_row = ttk.Frame(form)
    swatch.pack(in_=colour_row, side="left")

    def pick_colour():
        chosen = colorchooser.askcolor(color=colour.get() or "#ffffff", parent=window, title="Look colour")[1]
        if chosen:
            colour.set(chosen.lower())
            paint_swatch()

    def keep_colour():
        colour.set("")
        paint_swatch()

    ttk.Button(colour_row, text="Choose…", command=pick_colour).pack(in_=colour_row, side="left", padx=6)
    ttk.Button(colour_row, text="Leave as it is", command=keep_colour).pack(in_=colour_row, side="left")
    for index, (title, widget) in enumerate(rows):
        ttk.Label(form, text=title).grid(row=index, column=0, sticky="w", pady=3)
        (widget or colour_row).grid(row=index, column=1, sticky="w", pady=3)
    note = ttk.Label(form, style="Muted.TLabel", wraplength=300, justify="left")
    note.grid(row=len(rows), column=0, columnspan=2, sticky="w", pady=(6, 0))
    status = ttk.Label(outer, style="Muted.TLabel", wraplength=640, justify="left")
    status.pack(anchor="w", pady=(10, 0))

    def paint_swatch():
        value = colour.get()
        swatch.configure(text="" if value else "—")
        swatch.tk.call(str(swatch), "configure", "-background", value or window.cget("background"))

    def fill():
        listing.delete(*listing.get_children())
        for index, look in enumerate(template[state["part"]]):
            listing.insert("", "end", iid=str(index), text=look["name"],
                           values=(look["colour"] or "—", "—" if look["intensity"] is None else f"{look['intensity']:g} %",
                                   look["effect"] or "—", f"{look['fade']:g} s"))
        for part, button in part_buttons.items():
            button.state(["pressed"] if part == state["part"] else ["!pressed"])

    def show(index):
        state["index"] = index
        look = template[state["part"]][index]
        name.set(look["name"])
        colour.set(look["colour"] or "")
        intensity.set("" if look["intensity"] is None else f"{look['intensity']:g}")
        position.set(look["position"] or NO_CHANGE)
        effect.set(look["effect"] or NO_CHANGE)
        rate.set(f"{look['rate']:g}")
        depth.set(f"{look['depth']:g}")
        fade.set(f"{look['fade']:g}")
        note.configure(text=look.get("note", ""))
        paint_swatch()

    def collected():
        def number(var, label, default=None):
            text = var.get().strip()
            if not text:
                return default
            try:
                return float(text)
            except ValueError:
                raise ValueError(f"{label}: enter a number") from None
        return st.validate_look({
            "name": name.get(), "colour": colour.get() or None, "intensity": number(intensity, "Intensity"),
            "position": None if position.get() in ("", NO_CHANGE) else position.get(),
            "effect": None if effect.get() in ("", NO_CHANGE) else effect.get(),
            "rate": number(rate, "Effect speed", 0.1), "depth": number(depth, "Effect size", 25.0),
            "fade": number(fade, "Transition", 0.0), "note": note.cget("text")})

    def apply():
        if state["index"] is None:
            status.configure(text="Choose a look first.")
            return None
        try:
            look = collected()
        except ValueError as exc:
            status.configure(text=str(exc))
            return None
        template[state["part"]][state["index"]] = look
        app.service_template = st.validate(template)
        fill()
        listing.selection_set(str(state["index"]))
        status.configure(text=f"{look['name']} updated. It is saved with the show (Save show, or the next autosave).")
        refresh_deck()
        return look

    def try_on_stage():
        look = apply()
        if look is not None:
            status.configure(text=st.apply_look(app, look) + " · Release programmer puts the cue back.")

    def restore_defaults():
        if not messagebox.askyesno("Service template", "Put every look back to the suggested values?",
                                   parent=window):
            return
        template.clear()
        template.update(st.defaults())
        app.service_template = st.validate(template)
        fill()
        refresh_deck()
        status.configure(text="Suggested looks restored.")

    def create_show():
        path = filedialog.asksaveasfilename(parent=window, title="New service show", defaultextension=".json",
                                            initialfile="Sunday Service (template).json",
                                            filetypes=[("Pulse show", "*.json")])
        if not path:
            return
        try:
            keys = st.create_service_show(app, path)
        except (ValueError, OSError) as exc:
            status.configure(text=str(exc))
            return
        status.configure(text=f"Created {path} with {len(keys)} cues. Your show was not changed.")
        if messagebox.askyesno("Service template", "Open the new service show now? (Output stays off.)",
                               parent=window):
            window.destroy()
            app.restore_project(path, recovery=False, confirm=False)

    def refresh_deck():
        deck = getattr(app, "performance_deck", None)
        if deck is not None:
            deck.rebuild_looks()

    part_buttons = {}
    for part, title in (("segments", "Service order"), ("looks", "Quick looks")):
        part_buttons[part] = ttk.Button(tabs, text=title, style="Compact.TButton",
                                        command=lambda p=part: (state.update(part=p, index=None), fill()))
        part_buttons[part].pack(side="left", padx=(0, 6))
    listing.bind("<<TreeviewSelect>>", lambda _e: listing.selection() and show(int(listing.selection()[0])))
    buttons = ttk.Frame(outer)
    buttons.pack(fill="x", pady=(10, 0))
    ttk.Button(buttons, text="Apply", style="Active.TButton", command=apply).pack(side="left")
    ttk.Button(buttons, text="Try on stage", command=try_on_stage).pack(side="left", padx=6)
    ttk.Button(buttons, text="Suggested values", command=restore_defaults).pack(side="left")
    ttk.Button(buttons, text="Close", command=window.destroy).pack(side="right")
    ttk.Button(buttons, text="Create service show…", command=create_show).pack(side="right", padx=6)
    fill()
    listing.selection_set("0")
    show(0)
    window.parts = part_buttons
    window.apply, window.try_on_stage, window.create_show, window.listing = apply, try_on_stage, create_show, listing
    window.fields = {"name": name, "colour": colour, "intensity": intensity, "position": position,
                     "effect": effect, "rate": rate, "depth": depth, "fade": fade}
    window.status = status
    return window
