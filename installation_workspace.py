"""Local console for a documented, manually armed installation."""
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from installation_output import Installation, InstallationOutput
from installation_configuration import ConfigurationCancelled, configure_installation
import installation_store


def open_installation(app):
    existing=getattr(app,"installation_window",None)
    if existing is not None and existing.winfo_exists():
        existing.lift()
        return
    window=tk.Toplevel(app.r)
    app.installation_window=window
    window.title("Installation Output")
    status=tk.StringVar(value="Disarmed. Assign USB interfaces in Hardware Manager, then configure the installation.")
    ttk.Label(window,textvariable=status,wraplength=450,padding=10).pack(fill="x")
    installation=None
    session=None

    def authorized():
        return (app.command_allowed("hardware",notify=False,audit=False)
                and not app.armed and not app.bench_connected
                and not getattr(app,"commissioning_active",False)
                and not getattr(app,"live_output_active",False)
                and not app.external_preview_active())

    def refusal():
        """Why the console will not configure or arm right now (it used to return silently)."""
        if not app.command_allowed("hardware",notify=False,audit=False):
            return ("Sign in as a Lighting Engineer or Administrator to configure physical output: Hardware → "
                    "Local operator accounts (the first account created is the Administrator).")
        if getattr(app,"live_output_active",False):
            return "Live output is on. Stop output (header) before using the Advanced review."
        if app.armed or app.bench_connected or getattr(app,"commissioning_active",False):
            return "Another physical output session is active. Disarm it before using Installation Output."
        if app.external_preview_active():
            return "Stop the OSC, MIDI or remote preview input before configuring physical output."
        return None

    def explain():
        reason=refusal()
        if reason:
            status.set(reason)
        return reason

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
        from quick_output import release_memory
        release_memory()
        status.set(reason)

    def unreviewed_note(current):
        if not current.unreviewed:
            return ""
        return (f" · {len(current.unreviewed)} fixture(s) have safe values typed before evidence review "
                "(no sources): run Configure installation again before physical testing")

    def accept(candidate, source):
        """Validate against the current patch, keep it for this console and remember it."""
        nonlocal installation
        current=Installation(app.patch,candidate)
        installation=current
        app.reviewed_ranges=current.allowed
        app.installation_configured=True
        app.installation_fault=None
        try:
            installation_store.remember(candidate)
            kept=""
        except (OSError,ValueError) as exc:
            kept=f" · not remembered: {exc}"
        status.set(f"{source} · {len(current.entries)} fixtures · "
                   f"{len(current.routes)} universes · disarmed{kept}{unreviewed_note(current)}")

    def load():
        nonlocal installation
        if session or explain():
            return
        path=filedialog.askopenfilename(parent=window,filetypes=[("Installation JSON","*.json")])
        if not path:
            return
        installation=None
        app.reviewed_ranges=None
        app.installation_configured=False
        try:
            accept(installation_store.read_config(path),"Reviewed configuration loaded")
        except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
            status.set(str(exc))

    def export():
        if installation is None:
            status.set("Configure or import an installation before exporting it.")
            return
        path=filedialog.asksaveasfilename(parent=window,defaultextension=".json",
                                          filetypes=[("Installation JSON","*.json")])
        if not path:
            return
        try:
            installation_store.write_config(installation.config,path)
            status.set(f"Configuration exported · {Path(path).name}")
        except (OSError,ValueError) as exc:
            status.set(str(exc))

    def restore():
        """Offer the last reviewed configuration if it still matches the patch. Never arms."""
        nonlocal installation
        remembered=installation_store.load_remembered()
        if remembered is None or not authorized():
            return
        hardware=getattr(app,"hardware",None)
        if hardware is not None:
            # Follow each reviewed USB interface to the port its case serial is plugged into now.
            remembered=dict(remembered,routes=hardware.refresh_routes(remembered["routes"]))
        try:
            installation=Installation(app.patch,remembered)
        except (ValueError,KeyError,TypeError,IndexError):
            status.set("The last reviewed configuration no longer matches this patch. Configure or import again.")
            return
        app.installation_configured=True
        app.reviewed_ranges=installation.allowed
        app.installation_fault=None
        status.set(f"Last reviewed configuration restored · {len(installation.entries)} fixtures · "
                   f"{len(installation.routes)} universes · disarmed. Check routes before arming."
                   f"{unreviewed_note(installation)}")

    def configure():
        if session is not None or explain():
            return
        try:
            candidate = configure_installation(window, app.patch, getattr(app, "hardware", None))
            if session is not None or not authorized():
                return
            accept(candidate, "Reviewed configuration ready")
        except ConfigurationCancelled:
            return
        except (OSError, ValueError, KeyError, TypeError, IndexError, ImportError) as exc:
            status.set(str(exc))

    def acceptance_blocks():
        acceptance=getattr(app,"acceptance_session",None)
        return acceptance is not None and acceptance.blocks_arming()

    def arm():
        nonlocal session
        if acceptance_blocks():
            status.set("A supervised acceptance session is open: output stays disarmed until the supervisor "
                       "authorises the armed steps in that session.")
            return
        if session is None and explain():
            return
        if session or not installation or not authorized() or not app.patch.blackout:
            status.set("Configure or restore the reviewed installation and start in blackout before arming."
                       if not installation else "Start in blackout with an authorized engineer and no other "
                                                "output session.")
            return
        from rdm_import import mapping_problems
        unconfirmed=mapping_problems(app.patch)
        if unconfirmed:
            status.set("Output stays disarmed: confirm the channel mapping of imported RDM fixtures in "
                       "Patch → Review RDM channel mapping. "+"; ".join(unconfirmed[:3]))
            return
        if not messagebox.askyesno("Arm reviewed installation",
                "Confirm these are the reviewed routes and the installation is clear to test.",parent=window):
            return
        if not authorized() or not app.patch.blackout or acceptance_blocks():
            return
        try:
            installation.snapshot(app)
            hardware=getattr(app,"hardware",None)
            if hardware is not None:
                hardware.release_for_output({route["port"] for route in installation.routes.values() if "port" in route})
            session=InstallationOutput(installation)
            session.arm(confirm_simulated=True)
            app.installation_fault=None
            app.installation_session=session
            app.installation_active=True
            from quick_output import settle_memory
            settle_memory()                    # no full garbage collections over the show while armed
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
        app.installation_reload=None
        window.destroy()

    def reload_after_patch_change():
        """The patch was edited while disarmed (e.g. a fixture renamed): drop the in-memory review
        and offer the remembered one again, which the edit kept up to date."""
        nonlocal installation
        if session is not None:
            return
        installation=None
        app.installation_configured=False
        app.reviewed_ranges=None
        status.set("Patch changed · configure or restore the reviewed installation before arming.")
        restore()

    app.installation_stop=stop
    app.installation_reload=reload_after_patch_change
    app.current_installation=lambda: installation

    def commission():
        if installation is None:
            status.set("Configure or restore the reviewed installation first: the guide only uses reviewed "
                       "attributes, ranges and safe frames.")
            return
        from fixture_commissioning_workspace import open_fixture_commissioning
        open_fixture_commissioning(app, installation, parent=window)

    for label,action in (("Configure installation",configure),("Import configuration",load),
                         ("Export configuration",export),("Commission fixtures (guided)…",commission),
                         ("Arm at safe frame",arm),("Enable levels",enable),
                         ("Blackout / disarm (Esc)",lambda:app.set_black(True))):
        ttk.Button(window,text=label,command=action).pack(fill="x",padx=10,pady=2)
    window.protocol("WM_DELETE_WINDOW",close)
    restore()
    tick()
