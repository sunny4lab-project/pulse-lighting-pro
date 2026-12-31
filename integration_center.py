"""Integration Center: one page that says, honestly, what each external control path does now.

Audit (Phase 6). Implemented and working in this build:
- OSC (local UDP, 127.0.0.1): cue, master, blackout; Bitfocus Companion and the Stream Deck plugin
  (integrations/io.sunny4lab.pulselighting.sdPlugin) send these OSC addresses.
- Control mappings (learned MIDI / OSC triggers to console commands), with blackout off by default.
- Tempo and synchronisation (internal, tap, MIDI clock, audio beat).
- Timecode readers: MIDI Timecode (MIDI input) and SMPTE LTC (audio input).
- Browser remote (HTTPS, paired sessions, roles) and the preview WebSocket.
- Integration Monitor (connection list and event log, CSV export).

Depends on this computer: MIDI needs the ``mido`` / ``python-rtmidi`` backend and a MIDI port. The
Windows, Ubuntu and local builds include the backend; where it is missing the card says so instead
of offering a control that cannot work. Ableton Live synchronises through MIDI clock and MIDI notes.

- ProPresenter 7, OpenLP and FreeShow (presenter_link): reads which song and part is on, for Music and automation. It cannot change a slide.
- Any other program: MIDI notes, controls, program changes and OSC addresses that are linked to scenes there; /pulse/slide names song and part.

Not implemented (listed, never offered as controls): Ableton Link,
DMX / Art-Net / sACN input for remote triggering, MIDI Timecode or LTC sent by Pulse, cloud or multi-console sync.
Nothing here sends DMX.

No Figma frame draws this page; it uses the Studio Workbench card language (80:1036).
"""
import tkinter as tk
from tkinter import ttk

import design_system as ds
from workspace_layout import M, card, label, px, ruled, set_colours, set_text

NOT_IMPLEMENTED = ("Ableton Link (Ableton Live's tempo arrives as MIDI clock; its notes fire cues)",
                   "DMX, Art-Net or sACN input as a control source", "MIDI Timecode or LTC sent by Pulse (it follows both)",
                   "Cloud or multi-console synchronisation")


def midi_backend():
    try:
        import mido  # noqa: F401
        return True
    except ImportError:
        return False


def integration_states(app):
    """[(name, state, tone, detail, page)] from the live objects. ``page`` opens its settings."""
    rows = []
    osc = getattr(app, "osc_input", None)
    if osc is not None:
        if osc.socket is not None:
            port = osc.socket.getsockname()[1]
            rows.append(("OSC", "Listening", "good", f"127.0.0.1:{port} · {osc.accepted} accepted · "
                         f"{osc.rejected} rejected", "Integrations"))
        else:
            rows.append(("OSC", "Stopped", "muted", "Local UDP control: /pulse/cue, /pulse/master, /pulse/blackout",
                         "Integrations"))
        rows.append(("Companion and Stream Deck", "Uses OSC", "good" if osc.socket is not None else "muted",
                     "Stream Deck plugin and Bitfocus Companion send the OSC commands above"
                     + ("" if osc.socket is not None else " · start OSC to use them"), "Integrations"))
    slides = getattr(getattr(app, "music", None), "slides", None)
    if slides is not None:
        rows.append(("Slides", "Connected" if slides.on and slides.version and not slides.problem else "No answer" if slides.on and slides.problem else "Connecting" if slides.on else "Off",
                     "good" if slides.on and slides.version and not slides.problem else "warn" if slides.on else "muted",
                     (f"{slides.program}: {slides.state}" if slides.on else "ProPresenter, OpenLP or FreeShow: reads the running song and its part; set up under Automation, Programs"), "Music and Automation"))
    midi = getattr(app, "midi_input", None)
    if midi is not None:
        if midi.port is not None:
            rows.append(("MIDI", "Port open", "good", f"{getattr(midi.port, 'name', 'MIDI input')} · "
                         f"{midi.messages} messages", "Integrations"))
        elif not midi_backend():
            rows.append(("MIDI", "Not available", "warn", "This build has no MIDI backend (mido); MIDI notes, "
                         "CC, program change, clock and MTC need it", "Integrations"))
        else:
            rows.append(("MIDI", "Closed", "muted", "Notes 36–45 GO · CC 7 master · CC 20–29 faders · MTC",
                         "Integrations"))
    profiles = getattr(app, "control_profiles", None)
    if profiles is not None:
        count = len(profiles.routes)
        rows.append(("Control mappings", f"{count} mapped" if count else "None", "good" if count else "muted",
                     ("Mapped blackout allowed" if profiles.allow_blackout else "Mapped blackout denied")
                     + " · learn a trigger from MIDI or OSC", "Integrations"))
    desk = getattr(app, "sync_desk", None)
    if desk is not None:
        out, keys = desk.out, sum(source == "Key" for source, _t in app.control_profiles.routes)
        sending = [w for w, on in (("MIDI out", out.sender is not None), ("OSC state", out.settings["osc"])) if on]
        rows.append(("Keys and signals out", "Lost" if out.wanted and out.sender is None else " and ".join(sending) if sending else f"{keys} key{'s' if keys != 1 else ''}" if keys and desk.keys.on else "Off",
                     "warn" if out.wanted and out.sender is None else "good" if sending or keys and desk.keys.on else "muted",
                     (out.words if out.wanted else "Linked keys, MIDI out, MIDI clock and OSC state, and profiles for all of it")
                     + (f" · {desk.blocked} commands from outside not done, because Output is on" if desk.blocked else ""), "Sync"))
    stick = getattr(app, "joystick", None)
    if stick is not None:
        on = stick.on
        rows.append(("Joystick", stick.words if on else "Off", "good" if on and stick.words[:5] in ("Ready", "Movin") else "warn" if on else "muted",
                     "Aims the chosen moving lights: a game controller, a USB joystick or a MIDI joystick", "Joystick"))
    sync = getattr(app, "sync", None)
    if sync is not None:
        tempo = sync.tempo(getattr(app, "detected_bpm", None))
        rows.append(("Tempo and sync", f"{tempo:.1f} BPM" if tempo is not None else "No tempo",
                     "good" if tempo is not None else "warn", f"Source {sync.source} → {sync.active}",
                     "Integrations"))
    audio = getattr(app, "audio", None)
    mtc = midi.fresh_timecode() if midi is not None and hasattr(midi, "fresh_timecode") else None
    ltc = audio.ltc_timecode() if audio is not None and hasattr(audio, "ltc_timecode") else None
    rows.append(("Timecode", str(mtc or ltc) if (mtc or ltc) else "No signal", "good" if (mtc or ltc) else "muted",
                 "SMPTE LTC from the audio input (settings here) · MIDI Timecode from the MIDI port",
                 "AI Director"))
    remote = getattr(app, "preview_remote", None)
    if remote is not None:
        running = remote.server is not None
        sessions = remote.state.active_count()
        rows.append(("Browser remote", "Running" if running else "Off", "good" if running else "muted",
                     f"HTTPS with paired sessions · {sessions} session{'s' if sessions != 1 else ''}"
                     + (f" · WebSocket preview on port {remote.websocket.port}" if remote.websocket.port else ""),
                     "Remote Control"))
    if audio is not None:
        identity = audio.identity[0] if audio.identity else None
        rows.append(("Audio input", audio.connection() if identity else "No device",
                     "good" if identity else "muted", (f"{identity} · " if identity else "")
                     + "beat and level for sound-active effects and LTC", "AI Director"))
    return rows


class IntegrationCenter:
    TONES = {"good": M.good, "warn": M.warn, "muted": M.muted, "bad": M.bad}

    def __init__(self, page, app, open_page):
        self.app, self.page, self.open_page = app, page, open_page
        self.cards, self.signature = {}, None
        page.configure(padding=(px(18), px(20)))
        head = tk.Frame(page, background=M.panel)
        head.pack(fill="x")
        titles = tk.Frame(head, background=M.panel)
        titles.pack(side="left", fill="x", expand=True)
        label(titles, "SYSTEM / INTEGRATIONS", role="tag", fg=M.accent).pack(anchor="w")
        label(titles, "Integration Center", role="page").pack(anchor="w")
        label(titles, "External control and timing. Every card shows its live state; settings open the "
                      "control's own page.", role="label", fg=M.muted).pack(anchor="w")
        actions = tk.Frame(head, background=M.panel)
        actions.pack(side="right", anchor="n")

        def monitor():
            from integration_monitor import open_monitor
            open_monitor(app)
        ttk.Button(actions, text="Integration Monitor", style="Primary.Compact.TButton", command=monitor).pack(side="right")
        self.grid = tk.Frame(page, background=M.panel)
        self.grid._own_layout = True             # arrange() picks 4, 2 or 1 columns
        self.grid.pack(fill="x", pady=(px(16), 0))
        self.grid.columnconfigure(0, weight=1)
        self.grid.columnconfigure(1, weight=1)
        missing = card(page)
        missing.pack(fill="x", pady=(px(16), 0))
        missing.configure(padx=px(18), pady=px(14))
        title = label(missing, "Not available in this version", role="section")
        title.pack(anchor="w", fill="x")
        ruled(title)
        # Figma 87:1677: the unsupported paths named in the warning colour, then the note.
        names = [item.split(" (")[0] for item in NOT_IMPLEMENTED]
        label(missing, "   ·   ".join(names), role="section", fg=M.warn,
              wraplength=px(820)).pack(anchor="w", pady=(px(6), 0))
        notes = [item.split(" (", 1)[1].rstrip(")") for item in NOT_IMPLEMENTED if " (" in item]
        label(missing, "No connection is claimed for unsupported paths; these are not offered as controls. "
                       + " ".join(f"Instead: {note[0].upper()}{note[1:]}." for note in notes),
              role="body", fg=M.muted, wraplength=px(820)).pack(anchor="w", pady=(px(4), 0))
        label(missing, "External control never arms physical output: Output, Blackout and Master stay with "
                       "the operator at this console.", role="body", fg=M.muted, wraplength=px(820)
              ).pack(anchor="w", pady=(px(4), 0))
        page.bind("<Map>", lambda _e: self.refresh(force=True), add="+")
        self.columns = 0
        page.master.bind("<Configure>", lambda _e: self.arrange(), add="+")
        self.tick()

    def arrange(self):
        """Figma 87:1677: four cards a row (name, state, detail, then Settings); two on smaller
        windows, one on narrow pages or at large text sizes."""
        try:
            width = self.page.master.winfo_width()
        except tk.TclError:
            return
        columns = 4 if width >= px(1180) else 2 if width >= px(700) else 1
        if columns == self.columns and not getattr(self, "_dirty", False):
            return
        self.columns, self._dirty = columns, False
        gap = px(14)
        wrap = max(px(160), (width - 2 * px(20) - (columns - 1) * gap) // columns - 2 * px(18) - 12)
        for index, entry in enumerate(self.cards.values()):
            entry["box"].grid_configure(row=index // columns, column=index % columns,
                                        padx=(0 if index % columns == 0 else gap, 0))
            entry["text"].configure(wraplength=wrap)
        for column in range(4):
            self.grid.columnconfigure(column, weight=1 if column < columns else 0,
                                      uniform="integration" if column < columns else "")

    def refresh(self, force=False):
        try:
            if not force and not self.page.winfo_viewable():
                return
        except tk.TclError:
            return
        rows = integration_states(self.app)
        signature = (tuple(rows), ds.SYSTEM.scale)
        if signature == self.signature and not force:
            return
        self.signature = signature
        for index, (name, state, tone, detail, page_name) in enumerate(rows):
            entry = self.cards.get(name)
            if entry is None:
                box = card(self.grid)
                box.configure(padx=px(18), pady=px(14))
                box.grid(row=index // 2, column=index % 2, sticky="nsew",
                         padx=(0 if index % 2 == 0 else px(14), 0), pady=(0, px(14)))
                title = label(box, name, role="section")
                title.grid(row=0, column=0, sticky="w")
                value = label(box, role="value")
                value.grid(row=1, column=0, sticky="w", pady=(px(4), 0))
                text = label(box, role="body", fg=M.muted, wraplength=px(340))
                text.grid(row=2, column=0, sticky="nw", pady=(px(4), 0))
                button = ttk.Button(box, text="Settings", style="Compact.TButton",
                                    command=lambda p=page_name: self.open_page(p))
                button.page = page_name
                button.grid(row=3, column=0, sticky="ew", pady=(px(12), 0))
                box.columnconfigure(0, weight=1)
                box.rowconfigure(2, weight=1)       # the Settings buttons of a row stand in one line
                entry = self.cards[name] = {"value": value, "text": text, "box": box, "settings": button}
                self._dirty = True
            set_text(entry["value"], state)
            set_colours(entry["value"], foreground=self.TONES[tone])
            set_text(entry["text"], detail)
        self.arrange()

    def tick(self):
        try:
            visible = self.page.winfo_viewable()
        except tk.TclError:
            return
        if visible:
            self.refresh()
        self.page.after(500 if visible else 1500, self.tick)


def build_integration_center(page, app, open_page):
    app.integration_center = IntegrationCenter(page, app, open_page)
    return app.integration_center
