"""Tk controls for programming the shared preview patch."""
import time
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from programmer import PALETTE_ATTRIBUTES, apply_attributes, capture_palette
from enterprise_theme import scroll_workspace


def install_programming(app, tabs):
    page = scroll_workspace(tabs,"Scenes and Cues")
    # Review frame 86:1186: heading, then Service looks / Palettes / Fade & playback cards over the
    # cue stack. Every control of the earlier page is kept, each in the card of its subject.
    from enterprise_theme import workspace_header
    from fixture_console import card
    import ui_kit
    import design_system as ds
    from widget_updates import LightSwatch
    actions = workspace_header(page, "Program / scenes", "Scenes & palettes", "Build reusable service looks and cue stacks")
    cards = ttk.Frame(page)
    cards.pack(fill="x", padx=8)
    cards._own_layout = True

    def arrange(event=None):
        # Three cards over the stack; on a narrow page one card a row. From the window, not from the cards.
        width = page.master.winfo_width() / ds.SYSTEM.scale
        columns = 3 if width >= 1130 or width <= 2 else 2 if width >= 700 else 1
        if columns == getattr(cards, "_columns", None):
            return
        cards._columns = columns
        for index, frame in enumerate((looks_card, palette_card, fade_card)):
            frame.grid(row=index // columns, column=index % columns, sticky="nsew",
                       padx=(0 if index % columns == 0 else 12, 0), pady=(0 if index < columns else 12, 0))
        for column in range(3):
            cards.columnconfigure(column, weight=1 if column < columns else 0, uniform="scene cards" if column < columns else "")
    for column in range(3):
        cards.columnconfigure(column, weight=1, uniform="scene cards")
    looks_card, palette_card, fade_card = (card(cards, title) for title in
                                           ("Service looks", "Palettes", "Fade & playback"))
    arrange()
    page.master.bind("<Configure>", arrange, add="+")
    stack_card = card(page, "Cue stack and timeline")
    stack_card.pack(fill="both", expand=True, padx=8, pady=(12, 8))
    panel = looks_card.body
    app.programmer_selected = tk.BooleanVar()

    services=("Prayer","Praise","Worship","Sermon","Choir","Offering","Closing")
    service=tk.StringVar(value=services[0])
    choices=ttk.Frame(panel)
    choices.pack(fill="x")
    choice_buttons={}
    for index,name in enumerate(services):
        button=choice_buttons[name]=ttk.Button(choices,text=name,style="Compact.TButton",width=0,command=lambda n=name:service.set(n))
        button.grid(row=index//3,column=index%3,sticky="ew",padx=(0 if index%3==0 else 8,0),pady=(0,8))
        choices.columnconfigure(index%3,weight=1,uniform="service looks")
    def paint_choices(*_):
        for name,button in choice_buttons.items():
            wanted="Active.Compact.TButton" if name==service.get() else "Compact.TButton"
            if str(button.cget("style"))!=wanted:
                button.configure(style=wanted)
    service.trace_add("write",paint_choices)
    paint_choices()
    app.service_look=service

    def store_service():
        if app.bench_connected or not app.patch.fixtures:
            messagebox.showinfo("Service look","Store a prepared look in preview with fixtures patched.",parent=app.r)
            return
        try:
            bank=app.bank.get()
        except tk.TclError:
            return
        if not 1<=bank<=9999:
            messagebox.showerror("Service look","Select an executor bank from 1 to 9999.",parent=app.r)
            return
        slot=simpledialog.askinteger("Store service look",f"Executor for {service.get()} in bank {bank}",
                                     minvalue=1,maxvalue=10,parent=app.r)
        if slot is None:
            return
        key=(bank,slot-1)
        if key in app.cues and not messagebox.askyesno("Replace cue",f"Replace executor {slot}?",parent=app.r):
            return
        app.cue_names[key]=service.get()
        app.store(slot-1)
        app.timeline_refresh()

    ttk.Button(panel,text="Store current look",style="Primary.Compact.TButton",command=store_service).pack(fill="x",pady=(2,12))
    group_master = tk.IntVar(value=100)
    ui_kit.field_row(panel, "Group master", ttk.Spinbox, unit="%", from_=0, to=100, width=5, textvariable=group_master)
    row = ttk.Frame(panel)
    row.pack(fill="x")

    def set_master():
        group = app.target.get()
        if group == "All":
            messagebox.showinfo("Group master", "Choose a fixture group in the programmer.", parent=app.r)
            return
        try:
            value = group_master.get()
            if not 0 <= value <= 100:
                raise ValueError("Enter a value from 0 to 100.")
        except (ValueError, tk.TclError) as exc:
            messagebox.showerror("Group master", str(exc), parent=app.r)
            return
        before = app.programmer_state()
        app.group_masters[group] = value
        app.history.record(before, app.programmer_state())

    ttk.Button(row, text="Set group master", style="Compact.TButton", command=set_master).pack(side="left")
    ttk.Checkbutton(row, text="Selected fixtures only", variable=app.programmer_selected).pack(side="left", padx=(12, 0))

    panel = palette_card.body
    kind = tk.StringVar(value="Color")
    title = tk.StringVar()
    ui_kit.field_row(panel, "Category", ttk.Combobox, textvariable=kind, values=list(PALETTE_ATTRIBUTES), state="readonly",
                     width=12).pulse_role = "palette category"
    names = ui_kit.field_row(panel, "Name", ttk.Combobox, textvariable=title, width=14)
    names.pulse_role = "palette name"

    def refresh_palettes(*args):
        names.configure(values=sorted(app.palettes.get(kind.get(), {})))

    kind.trace_add("write", refresh_palettes)
    panel.bind("<Map>", refresh_palettes)

    def store_palette():
        name = title.get().strip()
        if not 1 <= len(name) <= 80:
            messagebox.showerror("Palette", "Enter a palette name of up to 80 characters.", parent=app.r)
            return
        captured = capture_palette(kind.get(), app.patch, app.programmer_targets())
        if not any(captured.values()):
            messagebox.showinfo("Palette", "Select fixtures with attributes in this category.", parent=app.r)
            return
        app.palettes.setdefault(kind.get(), {})[name] = captured
        refresh_palettes()

    def recall_palette():
        values = app.palettes.get(kind.get(), {}).get(title.get().strip())
        if values is not None:
            before = app.programmer_state()
            import cue_playback
            cue_playback.edit_begins(app)
            apply_attributes(app.patch, values, app.programmer_targets())
            if hasattr(app, "manual_overrides"):
                cue_playback.mark_overrides(app, app.programmer_targets(),
                                            {key for row in values.values() for key in row})
            app.history.record(before, app.programmer_state())
            app.refresh_table()

    def pick_color(color=None):
        if color is None:
            color, _ = colorchooser.askcolor(parent=app.r)
        if color is not None:
            before = app.programmer_state()
            import cue_playback
            cue_playback.edit_begins(app)
            import color_mix
            rgb, mode = tuple(round(part) for part in color), app.color_mixing.get() if hasattr(app, "color_mixing") else "Automatic"
            attrs = dict(zip(("Red", "Green", "Blue"), rgb))
            rows = {name: color_mix.mix(app.patch.levels[name], rgb, mode) if color_mix.mixes(app.patch.levels[name], mode) else attrs
                    for name in app.programmer_targets()}
            apply_attributes(app.patch, rows)
            for name, row in rows.items():
                cue_playback.hold_in_fade(app, [name], row)
            app.history.record(before, app.programmer_state())
            app.refresh_table()

    swatches = ttk.Frame(panel)
    swatches.pack(fill="x", pady=(2, 12))
    for index, value in enumerate(("#ffffff", "#f6ce8a", "#e66889", "#b29bff", "#5aa9ff", "#72ddf1", "#70e0ab", "#eb6b62")):
        rgb = tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
        LightSwatch(swatches, value, lambda c=rgb: pick_color(c), width=3, highlightthickness=0,
                    pady=3).pack(side="left", padx=(0, 6))
    row = ttk.Frame(panel)
    row.pack(fill="x")
    ttk.Button(row, text="Store palette", style="Primary.Compact.TButton", command=store_palette).pack(side="left", padx=(0, 8))
    ttk.Button(row, text="Recall palette", style="Compact.TButton", width=0, command=recall_palette).pack(side="left", padx=(0, 8))
    ttk.Button(row, text="Pick color", style="Compact.TButton", width=0, command=pick_color).pack(side="left")

    def snapshot():
        path = filedialog.asksaveasfilename(parent=app.r, defaultextension=".json",
                                            filetypes=[("Pulse show snapshot", "*.json")])
        if path:
            try:
                app.write_project(path, backup=True)
            except (OSError, ValueError) as exc:
                messagebox.showerror("Save snapshot", str(exc), parent=app.r)

    ttk.Button(actions, text="Save snapshot", style="Primary.Compact.TButton", command=snapshot).pack(side="right")
    for text, step in (("Redo", app.history.redo), ("Undo", app.history.undo)):
        ttk.Button(actions, text=text, style="Compact.TButton",
                   command=lambda move=step: app.restore_programmer(move(app.programmer_state()))).pack(side="right", padx=(0, 8))

    panel = fade_card.body
    for label, unit, var, upper in (("Fade in", "s", app.fade_seconds, 60), ("Fade out", "s", app.fade_out_seconds, 60),
                                    ("Effect phase", "°", app.effect_phase, 360)):
        ui_kit.field_row(panel, label, ttk.Spinbox, unit=unit, textvariable=var, from_=0, to=upper, increment=1, width=6,
                         state="readonly")
    ttk.Button(panel, text="HOLD / Resume fade", style="Compact.TButton", width=0, command=app.hold_cue).pack(anchor="w", pady=(2, 0))

    panel = stack_card.body
    tools = ttk.Frame(panel)
    tools.pack(fill="x", pady=(0, 10))
    row, keys = ttk.Frame(tools), ttk.Frame(tools)

    def arrange_tools(event=None):
        # The next cue's numbers and the keys on one line; on a narrow page the keys go under them.
        beside = page.master.winfo_width() / ds.SYSTEM.scale >= 1160 or page.master.winfo_width() <= 2
        if beside != getattr(tools, "_beside", None):
            tools._beside = beside
            row.grid(row=0, column=0, sticky="w")
            keys.grid(row=0 if beside else 1, column=1 if beside else 0, sticky="w", pady=(0 if beside else 8, 0))
    tools._own_layout = True
    arrange_tools()
    page.master.bind("<Configure>", arrange_tools, add="+")
    listing = CueTable(panel)
    listing.pack(fill="both", expand=True)
    bank = tk.IntVar(value=1)
    slot = tk.IntVar(value=1)
    delay = tk.DoubleVar(value=2)
    clock_source = tk.StringVar(value="Internal")
    for label, var, low, high in (("Bank", bank, 1, 9999), ("Executor", slot, 1, 10), ("Delay (s)", delay, 0, 3600)):
        ttk.Label(row, text=label, style="Muted.TLabel").pack(side="left", padx=(0, 6))
        ttk.Spinbox(row, textvariable=var, from_=low, to=high, width=4).pack(side="left", padx=(0, 12))

    app.cue_stack = []
    current = 0
    next_at = None
    mtc_origin = None
    timeline_running = False
    paused = False
    paused_at = None
    last_external = None
    lost_external = False

    def refresh():
        elapsed, rows = 0, []
        for number, (b, s, wait) in enumerate(app.cue_stack, 1):
            elapsed += wait
            timing = app.cue_timing.get((b, s), {})
            fades = [timing.get(key) for key in ("fade_in", "fade_out")]
            rows.append((f"{number:02}", app.cue_names.get((b, s), "Unnamed"), f"{b} / {s + 1}", f"{elapsed:.1f} s", f"{wait:g} s",
                         *(f"{value:g} s" if value is not None else "default" for value in fades)))
        listing.fill(rows)

    def add_cue():
        try:
            key = bank.get(), slot.get() - 1
            wait = delay.get()
            if key not in app.cues or not 0 <= wait <= 3600:
                raise ValueError("Store the executor cue first and enter a delay from 0 to 3600 seconds.")
            if len(app.cue_stack) >= 1000:
                raise ValueError("Cue stack limit reached.")
        except (ValueError, tk.TclError) as exc:
            messagebox.showerror("Add cue", str(exc), parent=app.r)
            return
        stop()
        import timeline_model
        app.edit_show(lambda: setattr(app, "cue_stack",
                                      timeline_model.insert(app.cue_stack, key, len(app.cue_stack), wait)[0]))
        refresh()

    def remove_cue():
        if listing.curselection():
            stop()
            import timeline_model
            index = listing.curselection()[0]
            app.edit_show(lambda: setattr(app, "cue_stack", timeline_model.remove(app.cue_stack, index)))
            refresh()

    def move_cue(direction):
        selected = listing.curselection()
        if not selected:
            return
        index = selected[0]
        other = index + direction
        if 0 <= other < len(app.cue_stack):
            stop()
            import timeline_model
            app.edit_show(lambda: setattr(app, "cue_stack",
                                          timeline_model.reorder(app.cue_stack, index, direction)[0]))
            refresh()
            listing.selection_set(other)

    def stop():
        nonlocal next_at, current, mtc_origin, timeline_running, paused, paused_at, last_external, lost_external
        next_at,current,mtc_origin,timeline_running=None,0,None,False
        paused,paused_at=False,None
        last_external,lost_external=None,False

    def clock():
        if clock_source.get()=="Internal":
            return time.monotonic()
        code=app.midi_input.fresh_timecode() if clock_source.get()=="MIDI Timecode" else app.audio.ltc_timecode()
        return code.seconds() if code is not None else None

    def hold():
        nonlocal paused,paused_at,next_at
        if not timeline_running:
            return
        now=clock()
        if paused:
            if now is not None and paused_at is not None and next_at is not None:
                next_at+=max(0,now-paused_at)
            paused,paused_at=False,None
        else:
            paused,paused_at=True,now

    def advance(scheduled=True):
        nonlocal current, next_at
        if not app.cue_stack or current >= len(app.cue_stack) or getattr(app, "cue_advance_paused", bool)():
            return
        b, s, _ = app.cue_stack[current]
        # The shared cue engine; only the Timeline moves. A running Timeline keeps going through a
        # lock or an operator change; a manual jump needs a permitted operator.
        app.go_cue((b, s), stack="timeline", scheduled=scheduled)
        current += 1

    def play():
        nonlocal next_at, timeline_running
        if hasattr(app, "command_allowed") and not app.command_allowed("play", notify=False, audit=False):
            return
        stop()
        if app.cue_stack:
            timeline_running=True
            if clock_source.get()=="Internal":
                next_at=time.monotonic()+app.cue_stack[0][2]

    def tick():
        nonlocal next_at, mtc_origin, timeline_running, last_external, lost_external, current
        if not timeline_running or paused:
            return
        if getattr(app, "cue_advance_paused", bool)():
            # Output fault: stop the sequence instead of catching up with a burst of cues later.
            timeline_running, next_at = False, None
            return
        now=clock()
        if now is None:
            lost_external=True
            return
        if clock_source.get()!="Internal":
            if mtc_origin is None:
                mtc_origin=now
                next_at=now+max(0,app.cue_stack[0][2]+app.sync.offset)
            elif last_external is not None and (lost_external or now<last_external or now-last_external>2):
                next_at+=now-last_external
            last_external,lost_external=now,False
        if next_at is None or now<next_at:
            return
        advance()
        if current < len(app.cue_stack):
            next_at+=app.cue_stack[current][2]
        elif getattr(app, "timeline_loop", False) and app.cue_stack:
            # Loop: after the last cue's transition completes, start again from the first cue.
            import cue_playback
            fade_in, fade_out, wait_before, _follow = cue_playback.timing_for(app, app.cue_stack[-1][:2])
            current = 0
            next_at += max(.1, wait_before + max(fade_in, fade_out)) + app.cue_stack[0][2]
        else:
            timeline_running=False

    def manual_go():
        nonlocal next_at, timeline_running
        next_at = None
        timeline_running=False
        advance()

    def starts():
        """Seconds from the start of the sequence at which each cue fires."""
        total, result = 0.0, []
        for _, _, wait in app.cue_stack:
            total += wait
            result.append(total)
        return result

    def status():
        """Read-only playback position for the Timeline and Show Control workspaces."""
        times = starts()
        fired = times[current - 1] if 0 < current <= len(times) else 0.0
        position = fired
        if timeline_running and next_at is not None and current < len(times):
            now = paused_at if paused else clock()
            if now is not None:
                position = max(fired, times[current] - max(0.0, next_at - now))
        return {"index": current, "running": timeline_running, "paused": paused,
                "position": position, "starts": times, "length": times[-1] if times else 0.0,
                "clock": clock_source.get()}

    def jump(index):
        """Fire the cue at a stack position and continue manually from there."""
        nonlocal current, next_at, timeline_running
        if not 0 <= index < len(app.cue_stack):
            return
        next_at, timeline_running = None, False
        current = index
        advance(scheduled=False)

    app.timeline_status = status
    app.timeline_jump = jump
    app.advance_timeline = tick
    app.timeline_stop = stop
    app.timeline_play = play
    app.timeline_go = manual_go
    app.timeline_hold = hold
    app.timeline_refresh = refresh
    page.bind("<Map>", lambda _e: refresh(), add="+")        # names and times set since on other pages
    for label, command in (("Add cue", add_cue), ("Remove", remove_cue),
                           ("Up", lambda: move_cue(-1)), ("Down", lambda: move_cue(1)),
                           ("Stack GO", manual_go), ("Play timeline", play), ("Reset", stop)):
        ttk.Button(keys, text=label, command=command, width=0,
                   style="Primary.Compact.TButton" if label == "Add cue" else "Compact.TButton").pack(side="left", padx=(0, 6))
    clock_row = ttk.Frame(panel)
    clock_row.pack(fill="x", pady=(10, 0), before=listing)
    clock_row.pack_configure(side="bottom")
    ttk.Label(clock_row, text="Clock source", style="Muted.TLabel").pack(side="left", padx=(0, 10))
    clock_buttons = {}

    def choose_clock(name):
        clock_source.set(name)
        stop()
    for name in ("Internal", "MIDI Timecode", "SMPTE LTC"):
        clock_buttons[name] = ttk.Button(clock_row, text=name, width=0, style="Compact.TButton", command=lambda n=name: choose_clock(n))
        clock_buttons[name].pack(side="left", padx=(0, 6))
    waiting = ttk.Label(clock_row, style="Muted.TLabel")
    waiting.pack(side="left", padx=(8, 0))

    def paint_clock(*_):
        for name, button in clock_buttons.items():
            button.configure(style="Active.Compact.TButton" if name == clock_source.get() else "Compact.TButton")
        waiting.configure(text="" if clock_source.get() == "Internal" else "Playback waits for valid timecode")
    clock_source.trace_add("write", paint_clock)
    paint_clock()


class CueTable(ttk.Treeview):
    """The Timeline's cues as a table, chosen by row number."""
    COLUMNS = (("#0", "Cue", 60, False), ("look", "Look", 120, True), ("where", "Bank / Executor", 110, False),
               ("at", "At", 70, False), ("wait", "Delay", 70, False), ("in", "Fade in", 70, False), ("out", "Fade out", 70, False))

    def __init__(self, parent):
        super().__init__(parent, columns=[key for key, *_ in self.COLUMNS[1:]], show="tree headings", height=7, selectmode="browse")
        for key, text, width, stretch in self.COLUMNS:
            self.heading(key, text=text, anchor="w")
            self.column(key, width=width, minwidth=40, stretch=stretch, anchor="w")
        self.tag_configure("odd", background="#112030")

    def fill(self, rows):
        self.delete(*self.get_children())
        for index, (number, *values) in enumerate(rows):
            self.insert("", "end", text=number, values=values, tags=("odd",) if index % 2 == 0 else ())

    def curselection(self):
        return tuple(self.index(item) for item in self.selection())

    def selection_set(self, index):
        children = self.get_children()
        if isinstance(index, int) and 0 <= index < len(children):
            super().selection_set(children[index])
