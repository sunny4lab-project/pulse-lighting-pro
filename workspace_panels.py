import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import csv
import json
from pathlib import Path
from fixture_intelligence import parse_profile
from cue_routes import presenter_event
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
    patch=panel("Patch Manager")
    universe=tk.IntVar(value=1)
    ttk.Spinbox(patch,from_=1,to=256,textvariable=universe,width=8).pack(anchor="w")
    grid=tk.Canvas(patch,bg="#101925",highlightthickness=0,height=420)
    grid.pack(fill="both",expand=True)
    info=ttk.Label(patch); info.pack(anchor="w")
    def draw(event=None):
        try: u=universe.get()
        except tk.TclError: return
        used=set()
        for f in app.patch.fixtures.values():
            if f.universe==u: used.update(range(f.address,f.address+f.footprint))
        grid.delete("all")
        w=max(1,grid.winfo_width())/32
        h=max(1,grid.winfo_height())/16
        for i in range(512):
            x,y=(i%32)*w,(i//32)*h
            grid.create_rectangle(x+1,y+1,x+w-1,y+h-1,fill="#287a70" if i+1 in used else "#263648",outline="")
            if w>=24 and h>=16: grid.create_text(x+w/2,y+h/2,text=str(i+1),fill="white",font=("Arial",8))
        info.configure(text=f"Universe {u} | Occupied {len(used)} | Available {512-len(used)}")
    ttk.Button(patch,text="Refresh address map",command=draw).pack(anchor="w")
    exchange=ttk.Frame(patch)
    exchange.pack(anchor="w")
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
            draw()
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
    ttk.Button(exchange,text="Import / bulk edit fixture patch",command=import_patch).pack(side="left")
    ttk.Button(exchange,text="Export fixture patch",command=export_patch).pack(side="left")
    universe.trace_add("write",lambda *_:draw() if grid.winfo_ismapped() else None)
    grid.bind("<Map>",draw)
    grid.bind("<Configure>",draw)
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
        if not messagebox.askyesno("Verify fixture personality",
                f"Confirm that all fixtures use the documented {model} personality with "
                f"{verified['footprint']} channels and the displayed channel offsets."
                +("\n\nThis profile makes the show simulation-only." if simulated else ""),parent=app.r):
            return
        count=simpledialog.askinteger("Add Lights","Number of identical fixtures",initialvalue=1,minvalue=1,maxvalue=512,parent=app.r)
        if count is None:
            return
        group=simpledialog.askstring("Add Lights","Fixture group",initialvalue="Stage",parent=app.r)
        if not group or not group.strip():
            return
        universe=simpledialog.askinteger("Add Lights","First universe to search for free addresses",
                                         initialvalue=1,minvalue=1,maxvalue=256,parent=app.r)
        if universe is None:
            return
        try:
            names=app.patch.bulk_add(model,count,verified["footprint"],verified["channels"],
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
    ttk.Button(profile,text="Automatic Fixture Discovery",command=discover_fixtures).pack(anchor="w")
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
    effects=panel("Effects Engine",scroll=True)
    from advanced_preview import open_curve_editor, open_favorites, open_pixel_map
    preview_tools=ttk.Frame(effects)
    preview_tools.pack(anchor="w")
    for label,action in (("Movement curve",open_curve_editor),("Pixel Map",open_pixel_map),
                         ("Favorite looks",open_favorites)):
        ttk.Button(preview_tools,text=label,command=lambda run=action:run(app)).pack(side="left")
    rate=app.effect_rate; depth=app.effect_depth
    ttk.Combobox(effects,textvariable=app.pattern,values=MOVEMENT_PATTERNS,state="readonly").pack(anchor="w")
    for label,var,maximum in [("Rate (Hz)",rate,4),("Depth",depth,127)]:
        ttk.Label(effects,text=label).pack(anchor="w")
        tk.Scale(effects,variable=var,from_=0,to=maximum,resolution=.1 if label.startswith("Rate") else 1,orient="horizontal").pack(fill="x")
    graph=tk.Canvas(effects,name="movement_graph",bg="#101925",height=220); graph.pack(fill="both",expand=True)
    def preview():
        if graph.winfo_ismapped():
            graph.delete("all")
            w,h=graph.winfo_width(),graph.winfo_height()
            points=[]
            for i in range(100):
                v=movement_positions(1,i/50,app.pattern.get(),rate.get(),depth.get(),app.effect_spread.get(),app.effect_phase.get())[0][0]
                points.extend((i*w/99,h-v*h/255))
            graph.create_line(*points,fill="#57d8c5",width=2)
        app.r.after(200,preview)
    preview()

    network=panel("Network Center",scroll=True)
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
    ttk.Button(network,text="Test Art-Net and sACN in simulation",command=network_preview).pack(anchor="w")
    for name in ("ENTTEC USB Pro","Art-Net","sACN","RDM"):
        ttk.Label(network,text=name+" — not connected to enterprise preview").pack(anchor="w",pady=8)
    from bench_output import BenchSession
    port_name=tk.StringVar()
    output_universe=tk.IntVar(value=1)
    session=[None]
    last_bench=[None]
    app.bench_connected=False
    def bench_diagnostics():
        active=session[0]
        if active is None:
            return last_bench[0]
        return {"source":"Isolated USB bench host writes; receiver timing unverified",
                "connected":True,**active.controller.transport.diagnostics()}
    def diagnostics_center():
        from hardware_diagnostics import open_diagnostics
        return open_diagnostics(app,bench_diagnostics)
    ttk.Button(network,text="Open Hardware Diagnostics Center",command=diagnostics_center).pack(anchor="w")
    def blackout_bench():
        if session[0] is not None:
            session[0].blackout()
    app.blackout_bench=blackout_bench
    output_status=ttk.Label(network,text="USB bench output disconnected")
    output_status.pack(anchor="w")
    ttk.Label(network,text="Verified single-channel dimmer bench only; moving heads not supported in this mode.").pack(anchor="w")
    port_select=ttk.Combobox(network,textvariable=port_name)
    port_select.pack(anchor="w")
    def find_usb_ports():
        try:
            ports=usb_interfaces()
            port_select.configure(values=[item["port"] for item in ports])
            candidates=[item["port"] for item in ports if item["candidate"]]
            output_status.configure(text="Possible interfaces: "+(", ".join(candidates) or "none found")+
                                    " · verify the device and port before connecting")
        except (ImportError,OSError) as exc:
            messagebox.showerror("USB discovery",str(exc),parent=app.r)
    ttk.Button(network,text="Find USB interfaces",command=find_usb_ports).pack(anchor="w")
    ttk.Spinbox(network,from_=1,to=256,textvariable=output_universe).pack(anchor="w")
    def disconnect(*, update_status=True, reason=None):
        old,session[0]=session[0],None
        status_text=reason or "USB bench output disconnected"
        if old:
            try:
                old.close()
            except Exception as exc:
                if not update_status:
                    raise
                status_text=(status_text + " | " if reason else "") + "Disconnect fault: "+str(exc)
            last_bench[0]={"source":"Previous isolated USB bench host writes; receiver timing unverified",
                           "connected":False,"status":status_text,**old.controller.transport.diagnostics()}
        if update_status:
            output_status.configure(text=status_text)
        app.bench_connected=False
        if old and update_status:
            app.set_black(True)
    def connect():
        if getattr(app,"installation_active",False):
            messagebox.showerror("USB bench","Disarm installation output first.",parent=app.r)
            return
        if getattr(app,"commissioning_active",False):
            messagebox.showerror("USB bench","Close the engineering session first.",parent=app.r)
            return
        if session[0]:return
        if not app.command_allowed("hardware"):
            return
        if app.external_preview_active():
            messagebox.showerror("USB bench","Stop external preview controls before connecting the bench.",parent=app.r)
            return
        port=None
        candidate=None
        try:
            import serial
            if not app.patch.blackout:raise ValueError("Enable preview blackout before connecting")
            universe=output_universe.get()
            BenchSession.verify_patch(app.patch,universe)
            selected=next((item for item in usb_interfaces() if item["port"]==port_name.get().strip()),None)
            if selected is None:
                raise ValueError("Select a currently enumerated USB serial port.")
            if not selected["candidate"]:
                raise ValueError("The selected port has no compatible USB interface indication.")
            details=" · ".join(str(part) for part in (selected["port"],selected["description"],
                             selected["manufacturer"],selected["serial"]) if part)
            if not messagebox.askyesno("Isolated bench only",
                  f"Candidate device: {details}\n\n"
                  "Confirm its identity independently and that only an isolated analyzer or verified single-channel dimmer is attached.",
                  parent=app.r):
                return
            port=serial.Serial(selected["port"],57600,timeout=.1,write_timeout=.05)
            candidate=BenchSession(app.patch,port,universe)
            candidate.start(bench_confirmed=True)
            session[0]=candidate
            last_bench[0]=None
            app.bench_connected=True
            output_status.configure(text="USB bench armed — unverified hardware")
        except Exception as exc:
            fault=str(exc)
            try:
                if candidate is not None:
                    candidate.close()
                elif port is not None:
                    port.close()
            except Exception as close_error:
                fault += " | " + str(close_error)
            session[0]=None
            app.bench_connected=False
            messagebox.showerror("USB bench",fault)
    def output_tick():
        if session[0]:
            if not app.command_allowed("hardware",notify=False,audit=False):
                disconnect(reason="Output stopped: operator session locked or expired")
                app.r.after(40,output_tick)
                return
            try:
                session[0].submit(app.patch,app.master.get())
            except Exception as exc:
                disconnect(reason="Output stopped: "+str(exc))
        app.r.after(40,output_tick)
    def enable_test_levels():
        if session[0] is not None and app.command_allowed("hardware") and messagebox.askyesno(
                "Enable isolated test levels",
                "Confirm the isolated dimmer rig is clear and its test levels may become visible.",parent=app.r):
            app.set_black(False,bench_confirmed=True)
    ttk.Button(network,text="Connect isolated USB bench",command=connect).pack(anchor="w")
    ttk.Button(network,text="Local operator accounts",command=app.operator_accounts).pack(anchor="w")
    from commissioning_workspace import open_commissioning
    ttk.Button(network,text="Hardware Commissioning",command=lambda:open_commissioning(app)).pack(anchor="w")
    from installation_workspace import open_installation
    ttk.Button(network,text="Installation Output",command=lambda:open_installation(app)).pack(anchor="w")
    ttk.Button(network,text="Enable isolated test levels",command=enable_test_levels).pack(anchor="w")
    ttk.Button(network,text="Blackout USB bench",command=lambda:app.set_black(True)).pack(anchor="w")
    ttk.Button(network,text="Disconnect USB",command=disconnect).pack(anchor="w")
    app.r.bind("<Destroy>",lambda e:disconnect(update_status=False) if e.widget is app.r else None,add="+")
    output_tick()
    shell,integrations=scroll_column(panel("Integrations"),"left",850)
    shell.pack_configure(fill="both",expand=True)
    sync_row=ttk.Frame(integrations)
    sync_row.pack(anchor="w",pady=4)
    sync_source=tk.StringVar(value=app.sync.source)
    sync_bpm=tk.DoubleVar(value=app.sync.internal)
    sync_offset=tk.DoubleVar(value=0)
    ttk.Label(sync_row,text="Tempo source").pack(side="left")
    ttk.Combobox(sync_row,textvariable=sync_source,values=app.sync.SOURCES,state="readonly",width=12).pack(side="left")
    for label,var in (("BPM",sync_bpm),("Offset (s)",sync_offset)):
        ttk.Label(sync_row,text=label).pack(side="left")
        ttk.Entry(sync_row,textvariable=var,width=7).pack(side="left")
    def apply_sync():
        try:
            app.sync.configure(sync_source.get(),sync_bpm.get(),sync_offset.get())
        except (ValueError,tk.TclError) as exc:
            messagebox.showerror("Synchronization",str(exc),parent=app.r)
    ttk.Button(sync_row,text="Apply sync",command=apply_sync).pack(side="left")
    ttk.Button(sync_row,text="Tap tempo",command=app.sync.tap).pack(side="left")
    sync_status=ttk.Label(integrations)
    sync_status.pack(anchor="w")
    from link_bridge import LinkBridge
    app.sync.link=LinkBridge()
    link_row=ttk.Frame(integrations)
    link_row.pack(anchor="w")
    link_port=tk.IntVar(value=17000)
    ttk.Label(link_row,text="Carabiner port (local Link bridge)").pack(side="left")
    ttk.Spinbox(link_row,from_=1,to=65535,width=8,textvariable=link_port).pack(side="left")
    def start_link():
        try: app.sync.link.start(link_port.get())
        except (ValueError,RuntimeError,tk.TclError) as exc:
            messagebox.showerror("Link bridge",str(exc),parent=app.r)
    ttk.Button(link_row,text="Connect Link",command=start_link).pack(side="left")
    ttk.Button(link_row,text="Disconnect Link",command=app.sync.link.stop).pack(side="left")
    app.r.bind("<Destroy>",lambda e:app.sync.link.stop() if e.widget is app.r else None,add="+")
    def update_sync_status():
        tempo=app.sync.tempo(app.detected_bpm)
        text=(f"{app.sync.source} · {tempo:.1f} BPM" if tempo is not None else
              f"{app.sync.source} lost · Internal {app.sync.internal:g} BPM")
        if app.sync.drift_ms is not None:
            text+=f" · phase error {app.sync.drift_ms:+.0f} ms"
        if app.sync.source=="Link":
            text+=f" · {app.sync.link.status}"
        if sync_status.cget("text")!=text:
            sync_status.configure(text=text)
        app.r.after(400,update_sync_status)
    update_sync_status()
    from osc_input import OscInput
    app.osc_input=OscInput(app.commands)
    app.osc_input.event_receiver=app.control_profiles.dispatch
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
    app.midi_input.event_receiver=app.control_profiles.dispatch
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
    def close_midi():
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
        app.r.after(100,poll_midi)
    ttk.Button(midi_row,text="Find MIDI",command=scan_midi).pack(side="left")
    ttk.Button(midi_row,text="Open MIDI",command=open_midi).pack(side="left")
    ttk.Button(midi_row,text="Close MIDI",command=close_midi).pack(side="left")
    ttk.Label(integrations,textvariable=midi_status).pack(anchor="w")
    ttk.Label(integrations,text="MIDI 36–45: GO · CC 7: master · CC 20–29: faders · Program Change: bank · MTC").pack(anchor="w")
    poll_midi()
    app.r.bind("<Destroy>",lambda e:app.midi_input.stop() if e.widget is app.r else None,add="+")
    from obs_input import ObsInput
    app.obs_input=ObsInput(reconnect=True)
    obs_status=tk.StringVar(value="OBS disconnected")
    obs_port=tk.IntVar(value=4455)
    obs_password=tk.StringVar()
    obs_scene=tk.StringVar()
    obs_bank=tk.IntVar(value=1)
    obs_slot=tk.IntVar(value=1)
    ttk.Label(integrations,textvariable=obs_status).pack(anchor="w",pady=(8,0))
    row=ttk.Frame(integrations)
    row.pack(anchor="w")
    ttk.Label(row,text="Local OBS port").pack(side="left")
    ttk.Entry(row,textvariable=obs_port,width=6).pack(side="left")
    ttk.Label(row,text="Password").pack(side="left")
    ttk.Entry(row,textvariable=obs_password,width=22,show="•").pack(side="left")
    def connect_obs():
        try:
            if app.bench_connected or app.armed:
                raise RuntimeError("Disconnect physical output before connecting OBS.")
            app.obs_input.start(obs_port.get(),obs_password.get())
            obs_password.set("")
        except (ValueError,RuntimeError,tk.TclError) as exc:
            obs_status.set(str(exc))
    ttk.Button(row,text="Connect OBS",command=connect_obs).pack(side="left")
    ttk.Button(row,text="Disconnect OBS",command=app.obs_input.stop).pack(side="left")
    row=ttk.Frame(integrations)
    row.pack(anchor="w")
    for label,var,width in [("OBS scene",obs_scene,24),("Bank",obs_bank,5),("Executor",obs_slot,5)]:
        ttk.Label(row,text=label).pack(side="left")
        ttk.Entry(row,textvariable=var,width=width).pack(side="left")
    def map_obs():
        try:
            app.map_integration("obs",obs_scene.get().strip(),obs_bank.get(),obs_slot.get()-1)
        except (ValueError,tk.TclError) as exc:
            messagebox.showerror("OBS scene mapping",str(exc),parent=app.r)
    ttk.Button(row,text="Map to preview cue",command=map_obs).pack(side="left")
    def poll_obs():
        status,scene=app.obs_input.consume()
        if scene and not app.bench_connected and not app.armed:
            app.commands.submit("vendor",source="obs",event=scene)
        count=sum(source=="obs" for source,_ in app.integration_routes)
        text=f"{status} · {count} scene mappings"
        if obs_status.get()!=text:
            obs_status.set(text)
        app.r.after(200,poll_obs)
    poll_obs()
    app.r.bind("<Destroy>",lambda e:app.obs_input.stop() if e.widget is app.r else None,add="+")
    from propresenter_input import PresenterInput
    app.presenter_input=PresenterInput()
    presenter_status=tk.StringVar(value="ProPresenter disconnected")
    presenter_port=tk.IntVar(value=50001)
    presenter_name=tk.StringVar()
    presenter_page=tk.IntVar(value=1)
    presenter_bank=tk.IntVar(value=1)
    presenter_slot=tk.IntVar(value=1)
    ttk.Label(integrations,textvariable=presenter_status).pack(anchor="w",pady=(8,0))
    row=ttk.Frame(integrations)
    row.pack(anchor="w")
    ttk.Label(row,text="Local ProPresenter port").pack(side="left")
    ttk.Entry(row,textvariable=presenter_port,width=7).pack(side="left")
    def connect_presenter():
        try:
            if app.bench_connected or app.armed:
                raise RuntimeError("Disconnect physical output before connecting ProPresenter.")
            app.presenter_input.start(presenter_port.get())
        except (ValueError,RuntimeError,tk.TclError) as exc:
            messagebox.showerror("ProPresenter",str(exc),parent=app.r)
    ttk.Button(row,text="Connect ProPresenter",command=connect_presenter).pack(side="left")
    ttk.Button(row,text="Disconnect",command=app.presenter_input.stop).pack(side="left")
    row=ttk.Frame(integrations)
    row.pack(anchor="w")
    for label,var,width in [("Presentation",presenter_name,22),("Slide",presenter_page,5),
                            ("Bank",presenter_bank,5),("Executor",presenter_slot,5)]:
        ttk.Label(row,text=label).pack(side="left")
        ttk.Entry(row,textvariable=var,width=width).pack(side="left")
    def map_presenter():
        try:
            name,index=presenter_name.get().strip(),presenter_page.get()-1
            if not name or index<0:
                raise ValueError("Enter a presentation name, slide number and stored executor.")
            app.map_integration("propresenter",presenter_event(name,index),presenter_bank.get(),presenter_slot.get()-1)
        except (ValueError,tk.TclError) as exc:
            messagebox.showerror("ProPresenter mapping",str(exc),parent=app.r)
    ttk.Button(row,text="Map slide to preview cue",command=map_presenter).pack(side="left")
    def poll_presenter():
        status,slide=app.presenter_input.consume()
        if slide and not app.bench_connected and not app.armed:
            try: app.commands.submit("vendor",source="propresenter",event=presenter_event(*slide))
            except ValueError: pass
        count=sum(source=="propresenter" for source,_ in app.integration_routes)
        text=f"{status} · {count} slide mappings"
        if presenter_status.get()!=text:
            presenter_status.set(text)
        app.r.after(200,poll_presenter)
    poll_presenter()
    app.r.bind("<Destroy>",lambda e:app.presenter_input.stop() if e.widget is app.r else None,add="+")
    ttk.Label(integrations,text="LOCAL VENDOR EVENTS",style="Section.TLabel").pack(anchor="w",pady=(10,0))
    row=ttk.Frame(integrations)
    row.pack(anchor="w")
    source=tk.StringVar(value="atem")
    event=tk.StringVar()
    event_bank=tk.IntVar(value=1)
    event_slot=tk.IntVar(value=1)
    ttk.Combobox(row,textvariable=source,values=["atem","wing","pulse-studio"],state="readonly",width=12).pack(side="left")
    for caption,var,width in [("Event",event,20),("Bank",event_bank,5),("Executor",event_slot,5)]:
        ttk.Label(row,text=caption).pack(side="left")
        ttk.Entry(row,textvariable=var,width=width).pack(side="left")
    def map_event():
        try:
            app.map_integration(source.get(),event.get().strip(),event_bank.get(),event_slot.get()-1)
        except (ValueError,tk.TclError) as exc:
            messagebox.showerror("Vendor event",str(exc),parent=app.r)
        else:
            messagebox.showinfo("Vendor event","Mapping saved with the next show save.",parent=app.r)
    ttk.Button(row,text="Map vendor event",command=map_event).pack(side="left")
    ttk.Label(integrations,text="ATEM via Companion · WING via MIDI or local bridge · Pulse Studio event contract",
              wraplength=780).pack(anchor="w")
    from mapping_panel import install_mapping_panel
    install_mapping_panel(app,integrations)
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
