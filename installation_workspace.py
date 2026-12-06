"""Local console for a documented, manually armed installation."""
import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from installation_output import Installation, InstallationOutput
from installation_configuration import ConfigurationCancelled, configure_installation


def open_installation(app):
    existing=getattr(app,"installation_window",None)
    if existing is not None and existing.winfo_exists():
        existing.lift()
        return
    window=tk.Toplevel(app.r)
    app.installation_window=window
    window.title("Installation Output")
    status=tk.StringVar(value="Disarmed. Configure the installation or import a reviewed configuration.")
    ttk.Label(window,textvariable=status,wraplength=450,padding=10).pack(fill="x")
    installation=None
    session=None

    def authorized():
        return (app.command_allowed("hardware",notify=False,audit=False)
                and not app.armed and not app.bench_connected
                and not getattr(app,"commissioning_active",False)
                and not app.external_preview_active())

    def stop(reason="Disarmed"):
        nonlocal session
        if session is not None:
            old,session=session,None
            old.blackout()
            try:
                old.close()
            except OSError as exc:
                reason=f"{reason} · close error: {exc}"
        app.installation_active=False
        app.installation_session=None
        status.set(reason)

    def load():
        nonlocal installation
        if session or not authorized():
            return
        path=filedialog.askopenfilename(parent=window,filetypes=[("Installation JSON","*.json")])
        if not path:
            return
        installation=None
        app.installation_configured=False
        try:
            with Path(path).open("rb") as source:
                raw=source.read(4*1024*1024+1)
            if len(raw)>4*1024*1024:
                raise ValueError("Installation configuration is too large")
            installation=Installation(app.patch,json.loads(raw))
            app.installation_configured=True
            app.installation_fault=None
            status.set(f"Reviewed configuration loaded · {len(installation.entries)} fixtures · "
                       f"{len(installation.routes)} universes · disarmed")
        except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
            status.set(str(exc))

    def configure():
        nonlocal installation
        if session is not None or not authorized():
            return
        try:
            candidate = configure_installation(window, app.patch)
            if session is not None or not authorized():
                return
            current = Installation(app.patch, candidate)
        except ConfigurationCancelled:
            return
        except (OSError, ValueError, KeyError, TypeError, IndexError, ImportError) as exc:
            status.set(str(exc))
            return
        installation = current
        app.installation_configured = True
        app.installation_fault = None
        status.set(f"Reviewed configuration ready · {len(current.entries)} fixtures · "
                   f"{len(current.routes)} universes · disarmed")

    def arm():
        nonlocal session
        if session or not installation or not authorized() or not app.patch.blackout:
            status.set("Start in blackout with an authorized engineer and no other output session.")
            return
        if not messagebox.askyesno("Arm reviewed installation",
                "Confirm these are the reviewed routes and the installation is clear to test.",parent=window):
            return
        if not authorized() or not app.patch.blackout:
            return
        try:
            installation.snapshot(app)
            session=InstallationOutput(installation)
            session.arm(confirm_simulated=True)
            app.installation_fault=None
            app.installation_session=session
            app.installation_active=True
            status.set("Armed at safe frames. Enable levels explicitly to send programmer and playback state.")
        except (OSError,ValueError,KeyError,RuntimeError,ImportError) as exc:
            stop(str(exc))

    def enable():
        if session is None or not authorized():
            return
        app.set_black(False)
        if not app.patch.blackout:
            try:
                session.release_blackout(confirm_simulated=True)
            except RuntimeError as exc:
                app.installation_fault=str(exc)
                app.set_black(True)
                status.set(str(exc))

    def tick():
        if session is not None:
            try:
                if not authorized() or session.fault:
                    raise RuntimeError(session.fault or "Operator authorization ended")
                session.submit(installation.snapshot(app))
                status.set(f"{'SAFE / BLACKOUT' if session._blackout_latched else 'PHYSICAL LEVELS'} · "
                           f"{session.frames_sent} host transmission cycles")
            except (OSError,ValueError,KeyError,RuntimeError,tk.TclError) as exc:
                app.installation_fault=str(exc)
                app.set_black(True)
                status.set(str(exc))
        window.after(40,tick)

    def close():
        if session:
            app.set_black(True)
        app.installation_stop=None
        window.destroy()

    app.installation_stop=stop
    for label,action in (("Configure installation",configure),("Import configuration",load),("Arm at safe frame",arm),("Enable levels",enable),
                         ("Blackout / disarm",lambda:app.set_black(True))):
        ttk.Button(window,text=label,command=action).pack(fill="x",padx=10,pady=2)
    window.protocol("WM_DELETE_WINDOW",close)
    tick()
