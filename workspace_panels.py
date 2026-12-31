import capacity
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import csv
import json
from pathlib import Path
from fixture_intelligence import parse_profile
from enterprise_theme import scroll_column, scroll_workspace
from show_engine import MOVEMENT_PATTERNS, movement_positions

def install_workspaces(app,tabs):
    def panel(title,scroll=False):
        if scroll:
            f=scroll_workspace(tabs,title)
        else:
            f=ttk.Frame(tabs,padding=12)
            tabs.add(f,text=title)
        ttk.Label(f,text=title,font=("Arial",20,"bold")).pack(anchor="w")
        return f
    patch_page=ttk.Frame(tabs)
    tabs.add(patch_page,text="Patch Manager")
    from workspace_layout import FitScroll
    patch_scroll=FitScroll(patch_page,min_height=560,sideways=False)
    patch_scroll.shell.pack(fill="both",expand=True)
    patch=ttk.Frame(patch_scroll.content,padding=8); patch.pack(fill="both",expand=True)
    patch_formats=[("JSON patch","*.json"),("CSV patch","*.csv"),("TSV patch","*.tsv")]
    def import_patch():
        from patch_exchange import apply_patch, plan_patch, read_patch
        from stage_layout import place_fixture_batch
        if not app.command_allowed("patch"):
            return
        if app.armed or app.bench_connected:
            messagebox.showerror("Fixture migration","Disconnect physical output before editing the patch.",parent=app.r)
            return
        path=filedialog.askopenfilename(filetypes=patch_formats,parent=app.r)
        if not path:
            return
        try:
            library=Path(__file__).with_name("reference_artwork")/"offline_profiles"
            profiles={}
            for source in library.glob("*.json"):
                data=parse_profile(source.read_text(encoding="utf-8"))
                profiles[data["model"].casefold()]=data
            data=editor_profile()
            if data["model"]!="Example only":
                profiles[data["model"].casefold()]=data
            incoming=read_patch(Path(path),profiles)
            plan_patch(app.patch,incoming)
            edits=len(incoming.keys() & app.patch.fixtures.keys())
            if not messagebox.askyesno("Apply fixture patch",
                    f"Add {len(incoming)-edits} fixtures and update {edits} exact name matches? "
                    "This show will start in blackout and become simulation-only.",parent=app.r):
                return
            apply_patch(app.patch,incoming)
            by_group={}
            for name,fixture in incoming.items():
                if name not in app.positions:
                    by_group.setdefault(fixture.group,[]).append(name)
            for group,names in by_group.items():
                app.positions.update(place_fixture_batch(names,group,app.positions))
            app.set_black(True)
            app.refresh_table()
            app.patch_workspace.refresh(force=True)
        except (OSError,ValueError,TypeError,csv.Error) as exc:
            messagebox.showerror("Fixture migration",str(exc),parent=app.r)
    def export_patch():
        from patch_exchange import write_patch
        path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=patch_formats,parent=app.r)
        if path:
            try:
                write_patch(Path(path),app.patch.fixtures)
            except (OSError,ValueError) as exc:
                messagebox.showerror("Export fixture patch",str(exc),parent=app.r)
    from patch_workspace import PatchWorkspace
    app.patch_workspace=PatchWorkspace(patch,app,import_patch,export_patch)
    app.import_fixture_patch=import_patch
    profile_shell,profile=scroll_column(panel("Fixture Intelligence"),"top",850,allow_horizontal=True)
    profile_shell.pack_configure(fill="both",expand=True)
    ttk.Label(profile,text="Paste a verified fixture profile JSON. Validation does not identify physical hardware.").pack(anchor="w")
    editor=tk.Text(profile,height=12,bg="#101925",fg="#e6edf8",insertbackground="white")
    editor.pack(fill="both",expand=True)
    editor.insert("1.0",json.dumps({"model":"Example only","footprint":16,"channels":{"Dimmer":1,"Pan":2,"Tilt":3}},indent=2))
    def editor_profile():
        return parse_profile(editor.get("1.0","end"))
    def validate():
        try:
            d=editor_profile()
            messagebox.showinfo("Profile",f"Structure valid: {d['model']}. Verify offsets against fixture manual before patching.")
        except Exception as exc: messagebox.showerror("Profile",str(exc))
    profile_files=[("Pulse fixture profile","*.json")]
    def import_profile():
        path=filedialog.askopenfilename(filetypes=profile_files,parent=app.r)
        if path:
            try:
                source=Path(path)
                if source.stat().st_size>256*1024:
                    raise ValueError("Fixture profile exceeds 256 KiB")
                data=parse_profile(source.read_text(encoding="utf-8"))
                editor.delete("1.0","end")
                editor.insert("1.0",json.dumps(data,indent=2))
            except (OSError,ValueError,TypeError,KeyError) as exc:
                messagebox.showerror("Import fixture profile",str(exc),parent=app.r)
    def export_profile():
        try:
            data=editor_profile()
            path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=profile_files,parent=app.r)
            if path:
                Path(path).write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
        except (OSError,ValueError,TypeError,KeyError) as exc:
            messagebox.showerror("Export fixture profile",str(exc),parent=app.r)
    profile_actions=ttk.Frame(profile)
    profile_actions.pack(anchor="w")
    ttk.Button(profile_actions,text="Validate profile structure",command=validate).pack(side="left")
    ttk.Button(profile_actions,text="Import profile",command=import_profile).pack(side="left")
    ttk.Button(profile_actions,text="Export profile",command=export_profile).pack(side="left")
    def load_offline_profile():
        library=Path(__file__).with_name("reference_artwork")/"offline_profiles"
        selected=filedialog.askopenfilename(parent=app.r,initialdir=library,filetypes=profile_files)
        if selected:
            try:
                if Path(selected).stat().st_size>65536:
                    raise ValueError("Profile exceeds 64 KiB")
                data=parse_profile(Path(selected).read_text(encoding="utf-8"))
                editor.delete("1.0","end")
                editor.insert("1.0",json.dumps(data,indent=2))
            except (ValueError,OSError) as exc:
                messagebox.showerror("Offline fixture profile",str(exc),parent=app.r)
    ttk.Button(profile,text="Open offline fixture profile",command=load_offline_profile).pack(anchor="w")
    def add_verified_lights():
        from tkinter import simpledialog
        from stage_layout import place_fixture_batch
        if not app.command_allowed("patch"):
            return
        if app.armed or app.bench_connected:
            messagebox.showerror("Add Lights","Disconnect physical output before changing the patch.",parent=app.r)
            return
        try:
            verified=editor_profile()
        except (ValueError,TypeError) as exc:
            messagebox.showerror("Add Lights",f"Load or enter a verified fixture profile first. {exc}",parent=app.r)
            return
        model=verified["model"]
        if model=="Example only":
            messagebox.showerror("Add Lights","Replace the example with the real fixture's documented profile.",parent=app.r)
            return
        simulated=verified["manufacturer"]=="Simulation only" or verified.get("preview_only",False)
        if simulated and app.patch.fixtures and not app.patch.simulation_only:
            messagebox.showerror("Add Lights","Use an empty show or a simulation-only show for virtual fixtures.",parent=app.r)
            return
        from profile_library import show_mapping_differences
        differences=show_mapping_differences(app.patch,verified)
        channels=dict(verified["channels"])
        if differences:
            # The show already holds this model with other offsets (for example a mapping corrected on
            # the rig). Nothing is changed without the operator's choice.
            sample,moved=differences[0]
            lines=", ".join(f"{key} {show} (profile {prof})" for key,(show,prof) in list(moved.items())[:6])
            choice=messagebox.askyesnocancel("Channel mapping differs",
                f"{len(differences)} fixture(s) in this show already use this model with different channels, "
                f"for example {sample}: {lines}.\n\nYes: patch the new fixtures with the show's mapping "
                "(the one used on your rig).\nNo: use the library profile as it is.\nCancel: add nothing.",
                parent=app.r)
            if choice is None:
                return
            if choice:
                channels=dict(app.patch.fixtures[sample].channels)
        if not messagebox.askyesno("Verify fixture personality",
                f"Confirm that all fixtures use the documented {model} personality with "
                f"{verified['footprint']} channels and the displayed channel offsets."
                +("\n\nThis profile makes the show simulation-only." if simulated else ""),parent=app.r):
            return
        count=simpledialog.askinteger("Add Lights","Number of identical fixtures",initialvalue=1,minvalue=1,parent=app.r)
        if count is None:
            return
        group=simpledialog.askstring("Add Lights","Fixture group",initialvalue="Stage",parent=app.r)
        if not group or not group.strip():
            return
        universe=simpledialog.askinteger("Add Lights","First universe to search for free addresses",
                                         initialvalue=1,minvalue=1,maxvalue=capacity.UNIVERSES,parent=app.r)
        if universe is None:
            return
        try:
            names=app.patch.bulk_add(model,count,verified["footprint"],channels,
                                      group.strip(),start_universe=universe)
            if simulated:
                app.patch.simulation_only=True
            app.positions.update(place_fixture_batch(names,group.strip(),app.positions))
            app.refresh_table()
            first=app.patch.fixtures[names[0]]
            last=app.patch.fixtures[names[-1]]
            messagebox.showinfo("Add Lights",f"Patched {len(names)} fixtures from universe "
                                f"{first.universe}, slot {first.address} to universe "
                                f"{last.universe}, slot {last.address}. Preview positions are editable. "
                                "Verify addresses on the fixtures.",parent=app.r)
        except ValueError as exc:
            messagebox.showerror("Add Lights",str(exc),parent=app.r)
    ttk.Button(profile,text="Add Lights from verified profile",command=add_verified_lights).pack(anchor="w",pady=4)
    from usb_discovery import usb_interfaces
    devices=ttk.Treeview(profile,columns=("description","identity","candidate"),show="tree headings",height=4)
    devices.heading("#0",text="USB serial port")
    devices.heading("description",text="Reported model")
    devices.heading("identity",text="Manufacturer / serial / USB ID")
    devices.heading("candidate",text="Connection / protocol evidence")
    devices.pack(fill="x")
    def scan_usb():
        try:
            rows=usb_interfaces()
            devices.delete(*devices.get_children())
            for d in rows:
                ids = f'{d["vid"]:04X}:{d["pid"]:04X}' if d["vid"] is not None and d["pid"] is not None else ""
                identity = " · ".join(part for part in (d["manufacturer"], ids, d["serial"]) if part)
                devices.insert("","end",text=d["port"],values=(d["model"],identity,
                               f'{d["connection"]} · {d["capabilities"]}'))
        except Exception as exc:messagebox.showerror("USB scan",str(exc))
    ttk.Button(profile,text="Scan USB interfaces",command=scan_usb).pack(anchor="w")
    ttk.Label(profile,text="USB enumeration reports identity hints. Physical RDM is locked pending acceptance.").pack(anchor="w")
    def discover_fixtures():
        from discovery_panel import open_discovery
        candidates=[]
        try:
            candidates.append(editor_profile())
        except (ValueError,TypeError):
            pass
        library=Path(__file__).with_name("reference_artwork")/"offline_profiles"
        for source in library.glob("*.json"):
            try:
                candidate=parse_profile(source.read_text(encoding="utf-8"))
            except (OSError,ValueError):
                continue
            if candidate not in candidates:
                candidates.append(candidate)
        app.discovery_window=open_discovery(app,candidates)
    app.test_fixture_discovery = discover_fixtures
    def guided_identification():
        from tkinter import simpledialog
        from fixture_library import identify_candidates
        label=simpledialog.askstring("Identify from documentation","Enter any model or manufacturer printed on the fixture.",parent=app.r)
        if label is None:
            return
        footprint=simpledialog.askinteger("Fixture personality","Enter the channel count shown by the fixture or manual.",minvalue=1,maxvalue=512,parent=app.r)
        if footprint is None:
            return
        mode=simpledialog.askstring("Fixture personality","Enter the displayed mode name if known.",parent=app.r)
        if mode is None:
            return
        matches=identify_candidates(app.profiles,label,footprint,mode)
        rows=[f'{fixture["manufacturer"]} / {fixture["name"]} / {candidate["name"]}'
              for _,fixture,candidate in matches[:12]]
        messagebox.showinfo("Unverified profile candidates",
                            ("\n".join(rows) or "No imported profiles match this evidence.") +
                            "\n\nRecord the mode, footprint and channel chart from the fixture or its documentation. "
                            "If it is unbranded, use Unknown as the manufacturer and a descriptive local model name. "
                            "Confirm each dimmer, shutter and movement offset before entering it in the editor. "
                            "This guide never patches a candidate or probes channels.",
                            parent=app.r)
    ttk.Button(profile,text="Identify non-RDM fixture from documentation",command=guided_identification).pack(anchor="w")
    def enter_documented_profile():
        if not app.command_allowed("patch"):
            return
        name=simpledialog.askstring("Custom fixture","Model or local name for an unbranded fixture",parent=app.r)
        if not name:
            return
        source=simpledialog.askstring("Documented personality","Manual / chart reference and exact personality name",
                                      parent=app.r)
        if not source or not source.strip():
            return
        slots=simpledialog.askinteger("Documented footprint","Channel count for that personality",
                                      minvalue=1,maxvalue=512,parent=app.r)
        if slots is None:
            return
        values=simpledialog.askstring("Documented channel offsets",
                                      "Enter a JSON map from the chart. Start with Dimmer, then add known attributes.",
                                      parent=app.r)
        if not values:
            return
        try:
            # Parse both objects together so duplicate channel names are rejected.
            header=json.dumps({"model":name,"manufacturer":"Unknown","documentation":source,
                               "footprint":slots,"preview_only":True})
            documented=parse_profile(header[:-1]+',"channels":'+values+'}')
        except ValueError as exc:
            messagebox.showerror("Custom fixture",str(exc),parent=app.r)
            return
        editor.delete("1.0","end")
        editor.insert("1.0",json.dumps(documented,indent=2))
        messagebox.showinfo("Profile ready for review",
                            "Check every offset against the chart before selecting Add Lights. "
                            "This profile is preview-only and applies no physical settings.",parent=app.r)
    ttk.Button(profile,text="Enter a documented channel chart",command=enter_documented_profile).pack(anchor="w")
    effects=scroll_workspace(tabs,"Effects Engine")
    from advanced_preview import open_curve_editor, open_favorites
    from effects_workspace import EffectsWorkspace
    app.effects_workspace=EffectsWorkspace(effects,app,(("Movement curve",open_curve_editor),
                                                        ("Pixel Map",lambda app:app.select_workspace("Pixel Mapping","Effects")),
                                                        ("Favorite looks",open_favorites)))

    network=scroll_workspace(tabs,"Network Center")
    def network_preview():
        from network_preview import simulate_network
        from playback_mix import mix_levels
        try:
            levels=mix_levels(app.patch,app.cues,app.faders,app.flashes,app.group_masters,app.master.get())
            frames=simulate_network(app.patch,levels)
            messagebox.showinfo("Simulated network output",
                                f"{len(frames)//2} patched universes decoded by both simulated receivers.",
                                parent=app.r)
        except (ValueError,tk.TclError) as exc:
            messagebox.showerror("Simulated network output",str(exc),parent=app.r)
    # Keep loopback verification available to internal tests without an operator control.
    app.test_network_loopback = network_preview
    from hardware_workspace import build_hardware_manager
    build_hardware_manager(network,app)
    shell,integrations=scroll_column(panel("Integrations"),"left",850)
    shell.pack_configure(fill="both",expand=True)
    sync_row=ttk.Frame(integrations)
    sync_row.pack(anchor="w",pady=4)
    sync_source=tk.StringVar(value=app.sync.source)
    sync_bpm=tk.DoubleVar(value=app.sync.internal)
    sync_offset=tk.DoubleVar(value=0)
    ttk.Label(sync_row,text="Tempo source").pack(side="left")
    ttk.Combobox(sync_row,textvariable=sync_source,values=list(app.sync.SOURCES),state="readonly",width=12).pack(side="left")
    for label,var in (("BPM",sync_bpm),("Offset (s)",sync_offset)):
        ttk.Label(sync_row,text=label).pack(side="left")
        ttk.Entry(sync_row,textvariable=var,width=7).pack(side="left")
    def apply_sync():
        try:
            app.sync.configure(sync_source.get(),sync_bpm.get(),sync_offset.get())
        except (ValueError,tk.TclError) as exc:
            messagebox.showerror("Synchronization",str(exc),parent=app.r)
    def show_sync():
        sync_source.set(app.sync.source)
        sync_bpm.set(app.sync.internal)
        sync_offset.set(app.sync.offset)
    ttk.Button(sync_row,text="Apply sync",command=apply_sync).pack(side="left")
    ttk.Button(sync_row,text="Tap tempo",command=app.sync.tap).pack(side="left")
    sync_status=ttk.Label(integrations)
    sync_status.pack(anchor="w")
    def update_sync_status():
        tempo=app.sync.tempo(app.detected_bpm)
        text=(f"{app.sync.source} · {tempo:.1f} BPM" if tempo is not None else
              f"{app.sync.source} lost · Internal {app.sync.internal:g} BPM")
        if app.sync.drift_ms is not None:
            text+=f" · phase error {app.sync.drift_ms:+.0f} ms"
        if sync_status.cget("text")!=text:
            sync_status.configure(text=text)
        app.r.after(400,update_sync_status)
    update_sync_status()
    from osc_input import OscInput
    app.osc_input=OscInput(app.commands)
    app.osc_input.event_receiver=app.outside_signal
    osc_port=tk.IntVar(value=9010)
    osc_status=ttk.Label(integrations,text="OSC stopped")
    osc_status.pack(anchor="w")
    osc_controls=ttk.Frame(integrations)
    osc_controls.pack(anchor="w")
    ttk.Spinbox(osc_controls,from_=1024,to=65535,width=7,textvariable=osc_port).pack(side="left")
    def stop_osc():
        app.osc_input.stop()
        list(app.commands.drain(limit=256))
        osc_status.configure(text="OSC stopped")
    def start_osc():
        try:
            if app.bench_connected or app.armed:
                raise RuntimeError("Disconnect physical output before starting external preview controls.")
            port=app.osc_input.start(osc_port.get())
            osc_status.configure(text=f"Listening on 127.0.0.1:{port} · waiting for OSC")
        except (ValueError,RuntimeError,OSError,tk.TclError) as exc:
            messagebox.showerror("OSC",str(exc),parent=app.r)
    ttk.Button(osc_controls,text="Start local OSC",command=start_osc).pack(side="left")
    ttk.Button(osc_controls,text="Stop OSC",command=stop_osc).pack(side="left")
    ttk.Label(integrations,text="/pulse/cue (bank, executor 1–10) · /pulse/master (0–100) · /pulse/blackout").pack(anchor="w")
    ttk.Label(integrations,text="Companion / Stream Deck: /pulse/cue/1/1 · /pulse/master/75 · /pulse/blackout, with no OSC arguments").pack(anchor="w")
    def poll_osc():
        if app.osc_input.socket is not None:
            try:
                app.osc_input.poll()
                if app.osc_input.accepted or app.osc_input.rejected:
                    osc_status.configure(text=f"Local OSC · {app.osc_input.accepted} accepted · {app.osc_input.rejected} rejected")
            except OSError as exc:
                stop_osc()
                osc_status.configure(text=f"OSC stopped · {exc}")
        app.r.after(100,poll_osc)
    poll_osc()
    app.r.bind("<Destroy>",lambda e:app.osc_input.stop() if e.widget is app.r else None,add="+")
    from midi_input import MidiInput
    app.midi_input=MidiInput(app.commands)
    app.midi_input.clock_receiver=app.sync.midi_tick
    app.midi_input.event_receiver=app.outside_signal
    app.midi_input.transport_receiver=app.sync.midi_transport
    app.midi_input.stick_receiver=app.joystick.midi
    app.midi_input.echo=lambda message:app.sync_desk.out.echo(message)
    app.midi_input.late_allowed=lambda trigger:app.control_profiles.routes.get(("MIDI",trigger),("",))[0]=="blackout"
    midi_status=tk.StringVar(value="MIDI disconnected")
    midi_device=tk.StringVar()
    midi_channel=tk.StringVar(value="Omni")
    midi_row=ttk.Frame(integrations)
    midi_row.pack(anchor="w",pady=6)
    midi_ports=ttk.Combobox(midi_row,textvariable=midi_device,state="readonly",width=30)
    midi_ports.pack(side="left")
    ttk.Combobox(midi_row,textvariable=midi_channel,values=["Omni"]+[str(n) for n in range(1,17)],
                 state="readonly",width=5).pack(side="left")
    def scan_midi():
        try:
            ports=app.midi_input.devices()
            midi_ports.configure(values=ports)
            midi_device.set(ports[0] if ports else "")
            if app.midi_input.port is None:
                midi_status.set("MIDI disconnected" if ports else "No MIDI input ports found")
        except (ImportError,OSError,RuntimeError) as exc:
            midi_status.set(str(exc))
    def open_midi():
        try:
            if app.bench_connected or app.armed:
                raise RuntimeError("Disconnect physical output before opening an input port.")
            if not midi_device.get():
                raise ValueError("Choose a MIDI input port.")
            app.midi_input.start(midi_device.get())
            app.midi_input.channel=None if midi_channel.get()=="Omni" else int(midi_channel.get())-1
            midi_status.set(f"Port open · {midi_device.get()} · waiting for messages")
        except (ImportError,OSError,RuntimeError,ValueError) as exc:
            midi_status.set(str(exc))
        else:
            app.sync_desk.midi_opened(midi_device.get())
    def close_midi():
        app.sync_desk.midi_opened(None)
        app.midi_input.stop()
        list(app.commands.drain(limit=256))
        midi_status.set("MIDI disconnected")
    def poll_midi():
        if app.midi_input.port is not None:
            try:
                bank=app.bank.get()
                if 1<=bank<=9999:
                    app.midi_input.poll(bank)
                if app.midi_input.messages:
                    text=f"{app.midi_input.messages} MIDI messages"
                    if app.midi_input.timecode is not None:
                        text+=f" · {app.midi_input.timecode}"
                    if midi_status.get()!=text:
                        midi_status.set(text)
            except tk.TclError:
                pass
            except (OSError,RuntimeError,ValueError) as exc:
                close_midi()
                midi_status.set(f"MIDI disconnected · {exc}")
        app.r.after(20 if app.midi_input.port is not None and app.joystick.wants_midi else 100,poll_midi)
    ttk.Button(midi_row,text="Find MIDI",command=scan_midi).pack(side="left")
    ttk.Button(midi_row,text="Open MIDI",command=open_midi).pack(side="left")
    ttk.Button(midi_row,text="Close MIDI",command=close_midi).pack(side="left")
    ttk.Label(integrations,textvariable=midi_status).pack(anchor="w")
    ttk.Label(integrations,text="MIDI 36–45: GO · CC 7: master · CC 20–29: faders · Program Change: bank · MTC").pack(anchor="w")
    poll_midi()
    def fields(port=None,channel=0,osc=None):
        """A profile was taken: the fields of this page show it."""
        show_sync()
        if port:
            midi_device.set(port)
        midi_channel.set(str(channel) if channel else "Omni")
        if osc:
            osc_port.set(osc)
    app.sync_page={"fields":fields,"open_midi":open_midi,"close_midi":close_midi,"start_osc":start_osc,"midi_words":midi_status.set,
                   "values":lambda:(midi_device.get(),midi_channel.get(),osc_port.get())}
    if app.sync_desk.last:                       # what was chosen last time stands in the fields; nothing is opened
        fields(app.sync_desk.last["midi_in"],app.sync_desk.last["midi_channel"],app.sync_desk.last["osc_port"])
    app.r.bind("<Destroy>",lambda e:app.midi_input.stop() if e.widget is app.r else None,add="+")
    from mapping_panel import install_mapping_panel
    install_mapping_panel(app,integrations)
    import sync_window
    ttk.Button(integrations,text="Keys, signals out and profiles…",command=lambda:sync_window.open_window(app)).pack(anchor="w",pady=4)
    from integration_monitor import open_monitor
    ttk.Button(integrations,text='Open Integration Monitor',command=lambda:open_monitor(app)).pack(anchor='w',pady=4)
    remote=panel("Remote Control",scroll=True)
    from remote_control import PreviewRemote, ROLES
    app.preview_remote=PreviewRemote(app.commands)
    remote_status=tk.StringVar(value="Browser remote disabled")
    ttk.Label(remote,textvariable=remote_status).pack(anchor="w",pady=6)
    remote_sessions=tk.StringVar(value="0 paired sessions")
    ttk.Label(remote,textvariable=remote_sessions).pack(anchor="w")
    host=tk.StringVar(value="127.0.0.1")
    port=tk.IntVar(value=8443)
    certificate=tk.StringVar()
    private_key=tk.StringVar()
    role=tk.StringVar(value="Viewer")
    ws_port=tk.IntVar(value=8444)
    ws_status=tk.StringVar(value="WebSocket stopped")
    code=tk.StringVar()
    def pick_pem(variable):
        name=filedialog.askopenfilename(parent=app.r,filetypes=[("PEM files","*.pem"),("All files","*")])
        if name:
            variable.set(name)
    for title,variable,file in [("Bind address",host,False),("HTTPS port",port,False),
                                ("TLS certificate",certificate,True),("TLS private key",private_key,True)]:
        row=ttk.Frame(remote)
        row.pack(anchor="w",fill="x",pady=2)
        ttk.Label(row,text=title,width=18).pack(side="left")
        ttk.Entry(row,textvariable=variable,width=46).pack(side="left")
        if file:
            ttk.Button(row,text="Browse",command=lambda v=variable:pick_pem(v)).pack(side="left")
    def start_remote():
        try:
            if app.bench_connected or app.armed:
                raise RuntimeError("Disconnect physical output before starting the remote.")
            address,bound_port=app.preview_remote.start(host.get(),port.get(),certificate.get(),private_key.get())
            remote_status.set(f"https://{address}:{bound_port} · open on a device that trusts the certificate")
        except (ValueError,OSError,RuntimeError,tk.TclError) as exc:
            messagebox.showerror("Browser remote",str(exc),parent=app.r)
    def stop_remote():
        app.preview_remote.stop()
        list(app.commands.drain(limit=256))
        code.set("")
        remote_status.set("Browser remote disabled")
        ws_status.set("WebSocket stopped")
    def new_pairing():
        if app.preview_remote.server is not None:
            code.set(app.preview_remote.state.invite(role.get()))
    def revoke_sessions():
        app.preview_remote.state.revoke()
        list(app.commands.drain(limit=256))
        code.set("")
    row=ttk.Frame(remote)
    row.pack(anchor="w",pady=6)
    ttk.Button(row,text="Start HTTPS",command=start_remote).pack(side="left")
    ttk.Button(row,text="Stop",command=stop_remote).pack(side="left")
    ttk.Button(row,text="Revoke all pairings",command=revoke_sessions).pack(side="left")
    row=ttk.Frame(remote)
    row.pack(anchor="w")
    ttk.Combobox(row,textvariable=role,values=list(ROLES),state="readonly",width=22).pack(side="left")
    ttk.Button(row,text="Generate two-minute code",command=new_pairing).pack(side="left")
    ttk.Entry(row,textvariable=code,state="readonly",width=27).pack(side="left")
    row=ttk.Frame(remote)
    row.pack(anchor="w",pady=6)
    ttk.Label(row,text="Loopback WebSocket port").pack(side="left")
    ttk.Spinbox(row,from_=1024,to=65535,width=7,textvariable=ws_port).pack(side="left")
    def start_ws():
        try:
            if app.bench_connected or app.armed:
                raise RuntimeError("Disconnect physical output before enabling the preview WebSocket")
            number=app.preview_remote.start_websocket(ws_port.get())
            ws_status.set(f"wss://127.0.0.1:{number}/api/preview")
        except (OSError,ValueError,RuntimeError,tk.TclError) as exc:
            messagebox.showerror("Preview WebSocket",str(exc),parent=app.r)
    def stop_ws():
        app.preview_remote.websocket.stop()
        ws_status.set("WebSocket stopped")
    ttk.Button(row,text="Start WebSocket",command=start_ws).pack(side="left")
    ttk.Button(row,text="Stop WebSocket",command=stop_ws).pack(side="left")
    ttk.Label(remote,textvariable=ws_status).pack(anchor="w")
    def update_remote():
        if app.preview_remote.server is not None:
            app.preview_remote.state.update(app.patch.blackout,app.patch.fixtures)
        count=f"{app.preview_remote.state.active_count()} paired sessions"
        if remote_sessions.get()!=count:
            remote_sessions.set(count)
        app.r.after(500,update_remote)
    update_remote()
    app.r.bind("<Destroy>",lambda e:app.preview_remote.stop() if e.widget is app.r else None,add="+")
