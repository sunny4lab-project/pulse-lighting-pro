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
    workspace_header(page, "Program / scenes", "Scenes & palettes", "Build reusable service looks and cue stacks")
    cards = ttk.Frame(page)
    cards.pack(fill="x", padx=8)
    for column in range(3):
        cards.columnconfigure(column, weight=1, uniform="scene cards")
    looks_card, palette_card, fade_card = (card(cards, title) for title in
                                           ("Service looks", "Palettes", "Fade & playback"))
    for column, frame in enumerate((looks_card, palette_card, fade_card)):
        frame.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 6, 0))
    stack_card = card(page, "Cue stack and timeline")
    stack_card.pack(fill="both", expand=True, padx=8, pady=8)
    panel = looks_card.body
    app.programmer_selected = tk.BooleanVar()
    ttk.Checkbutton(panel, text="Program only the selected fixtures",
                    variable=app.programmer_selected).pack(anchor="w")

    services=("Prayer","Praise","Worship","Sermon","Choir","Offering","Closing")
    service=tk.StringVar(value=services[0])
    service_row=ttk.Frame(panel)
    service_row.pack(fill="x",pady=4)
    ttk.Label(service_row,text="Service look").pack(side="left")
    ttk.Combobox(service_row,textvariable=service,state="readonly",values=services,width=12).pack(side="left")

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

    ttk.Button(service_row,text="Store current look",command=store_service).pack(side="left")

    row = ttk.Frame(panel)
    row.pack(fill="x", pady=4)
    group_master = tk.IntVar(value=100)
    ttk.Label(row, text="Target group master").pack(side="left")
    ttk.Spinbox(row, from_=0, to=100, width=5, textvariable=group_master).pack(side="left")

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

    ttk.Button(row, text="Set group master", command=set_master).pack(side="left")
    ttk.Button(row, text="Undo", command=lambda: app.restore_programmer(app.history.undo(app.programmer_state()))).pack(side="left")
    ttk.Button(row, text="Redo", command=lambda: app.restore_programmer(app.history.redo(app.programmer_state()))).pack(side="left")

    panel = palette_card.body
    row = ttk.Frame(panel)
    row.pack(fill="x", pady=4)
    kind = tk.StringVar(value="Color")
    title = tk.StringVar()
    names = ttk.Combobox(row, textvariable=title, width=24)
    names.pulse_role = "palette name"      # found by role in checks: fluid layout may narrow its width
    ttk.Combobox(row, textvariable=kind, values=list(PALETTE_ATTRIBUTES),
                 state="readonly", width=11).pack(side="left")
    names.pack(side="left")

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
            app.transition = app.hold_started = None
            apply_attributes(app.patch, values, app.programmer_targets())
            if hasattr(app, "manual_overrides"):
                import cue_playback
                cue_playback.mark_overrides(app, app.programmer_targets(),
                                            {key for row in values.values() for key in row})
            app.history.record(before, app.programmer_state())
            app.refresh_table()

    def pick_color():
        color, _ = colorchooser.askcolor(parent=app.r)
        if color is not None:
            before = app.programmer_state()
            app.transition = app.hold_started = None
            attrs = dict(zip(("Red", "Green", "Blue"), (round(part) for part in color)))
            apply_attributes(app.patch, {name: attrs for name in app.programmer_targets()})
            app.history.record(before, app.programmer_state())
            app.refresh_table()

    ttk.Button(row, text="Store palette", command=store_palette).pack(side="left")
    ttk.Button(row, text="Recall palette", command=recall_palette).pack(side="left")
    ttk.Button(row, text="Pick color", command=pick_color).pack(side="left")

    def snapshot():
        path = filedialog.asksaveasfilename(parent=app.r, defaultextension=".json",
                                            filetypes=[("Pulse show snapshot", "*.json")])
        if path:
            try:
                app.write_project(path, backup=True)
            except (OSError, ValueError) as exc:
                messagebox.showerror("Save snapshot", str(exc), parent=app.r)

    panel = fade_card.body
    row = ttk.Frame(panel)
    row.pack(fill="x", pady=4)
    for label, var, upper in [("Fade in (s)", app.fade_seconds, 60), ("Fade out (s)", app.fade_out_seconds, 60),
                              ("Effect phase (°)", app.effect_phase, 360)]:
        ttk.Label(row, text=label).pack(side="left")
        ttk.Spinbox(row, textvariable=var, from_=0, to=upper, increment=1, width=6,
                    state="readonly").pack(side="left")
    ttk.Button(row, text="HOLD / Resume fade", command=app.hold_cue).pack(side="left")
    ttk.Button(row, text="Save snapshot", command=snapshot).pack(side="left")

    panel = stack_card.body
    listing = tk.Listbox(panel, height=9, exportselection=False)
    listing.pack(fill="both", expand=True)
    row = ttk.Frame(panel)
    row.pack(fill="x", pady=4)
    bank = tk.IntVar(value=1)
    slot = tk.IntVar(value=1)
    delay = tk.DoubleVar(value=2)
    clock_source = tk.StringVar(value="Internal")
    for label, var, low, high in (("Bank", bank, 1, 9999), ("Executor", slot, 1, 10), ("Delay (s)", delay, 0, 3600)):
        ttk.Label(row, text=label).pack(side="left")
        ttk.Spinbox(row, textvariable=var, from_=low, to=high, width=6).pack(side="left")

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
        listing.delete(0, tk.END)
        elapsed = 0
        for b, s, wait in app.cue_stack:
            elapsed += wait
            listing.insert(tk.END, f"{elapsed:7.1f} s     Bank {b}     Executor {s + 1}")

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
    for label, command in (("Add cue", add_cue), ("Remove", remove_cue),
                           ("Up", lambda: move_cue(-1)), ("Down", lambda: move_cue(1)),
                           ("Stack GO", manual_go), ("Play timeline", play), ("Reset", stop)):
        ttk.Button(row, text=label, command=command).pack(side="left")
    from enterprise_theme import wrap_in
    wrap_in(ttk.Label(panel,text="Timeline clock · external playback waits for valid timecode",justify="left"),panel).pack(anchor="w")
    selector=ttk.Combobox(panel,textvariable=clock_source,state="readonly",
                          values=("Internal","MIDI Timecode","SMPTE LTC"),width=18)
    selector.pack(anchor="w")
    selector.bind("<<ComboboxSelected>>",lambda _:stop())
