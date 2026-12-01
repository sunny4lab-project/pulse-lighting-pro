"""Bounded local diagnostics for preview integration activity."""
import csv
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


def connection_rows(app):
    audio = app.audio
    identity = audio.identity[0] if audio.identity else "No device selected"
    osc = app.osc_input
    endpoint = f"127.0.0.1:{osc.socket.getsockname()[1]}" if osc.socket else "Stopped"
    clock = app.sync
    drift = f"{clock.drift_ms:+.1f} ms drift" if clock.drift_ms is not None else "No phase reference"
    midi = getattr(app.midi_input.port, "name", "Connected") if app.midi_input.port else "Stopped"
    remote = app.preview_remote
    return (
        ("Audio", f"{identity} · {audio.connection()} · {audio.rate or '—'} Hz · {audio.overruns} dropped blocks"),
        ("MIDI", midi),
        ("OSC", f"{endpoint} · {osc.accepted} accepted · {osc.rejected} rejected"),
        ("MIDI Timecode", str(app.midi_input.fresh_timecode() or "No fresh signal")),
        ("SMPTE LTC", str(audio.ltc_timecode() or "No fresh signal")),
        ("Synchronization", f"{clock.source} → {clock.active} · {drift}"),
        ("Link", clock.link.status),
        ("OBS", app.obs_input.status),
        ("ProPresenter", app.presenter_input.status),
        ("WebSocket", f"Local port {remote.websocket.port}" if remote.websocket.port else "Stopped"),
        ("Authorization", f"{remote.state.active_count()} remote sessions · mapped blackout "
         f"{'allowed' if app.control_profiles.allow_blackout else 'denied'} · "
         f"physical output {'armed' if app.armed else 'disarmed'}"),
    )


def open_monitor(app):
    previous = getattr(app, "integration_monitor", None)
    if previous is not None and previous.winfo_exists():
        previous.lift()
        return previous
    win = tk.Toplevel(app.r)
    app.integration_monitor = win
    win.title("Integration Monitor")
    win.geometry("760x540")
    toolbar = ttk.Frame(win, padding=8)
    toolbar.pack(fill="x")
    view = tk.StringVar(value="All")
    ttk.Label(toolbar, text="Filter").pack(side="left")
    ttk.Combobox(toolbar, textvariable=view, state="readonly", width=14,
                 values=("All", "Connection", "Input", "Output", "Mapping")).pack(side="left", padx=6)
    body = ttk.Frame(win, padding=(8, 0, 8, 8))
    body.pack(fill="both", expand=True)
    rows = ttk.Treeview(body, columns=("kind", "event", "detail"), show="headings")
    for col, label, width in (("kind", "Type", 100), ("event", "Event or connection", 190),
                              ("detail", "Status", 430)):
        rows.heading(col, text=label)
        rows.column(col, width=width, stretch=col == "detail")
    scrollbar = ttk.Scrollbar(body, command=rows.yview)
    rows.configure(yscrollcommand=scrollbar.set)
    rows.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")
    shown = []

    def export():
        filename = filedialog.asksaveasfilename(parent=win, defaultextension=".csv",
                                                 filetypes=[("CSV diagnostics", "*.csv")])
        if filename:
            try:
                with open(filename, "w", newline="", encoding="utf-8") as output:
                    writer = csv.writer(output)
                    writer.writerow(("Type", "Event or connection", "Status"))
                    for row in shown:
                        writer.writerow(tuple("'" + cell if cell.lstrip().startswith(("=", "+", "-", "@")) else cell
                                              for cell in row))
            except OSError as exc:
                messagebox.showerror("Export diagnostics", str(exc), parent=win)

    ttk.Button(toolbar, text="Export diagnostics", command=export).pack(side="right")

    def refresh():
        data = [("Connection", *row) for row in connection_rows(app)]
        for stamp, direction, action, status in reversed(app.commands.events.copy()):
            data.append((direction, action, f"{datetime.fromtimestamp(stamp):%H:%M:%S} · {status}"))
        for source, trigger, status in reversed(app.control_profiles.events.copy()):
            data.append(("Mapping", f"{source} {trigger}", status))
        filtered = [row for row in data if view.get() in ("All", row[0])]
        if filtered != shown:
            position = rows.yview()[0]
            rows.delete(*rows.get_children())
            for row in filtered:
                rows.insert("", "end", values=row)
            rows.yview_moveto(position)
            shown[:] = filtered
        win.after(500, refresh)

    refresh()
    return win
