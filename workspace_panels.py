import tkinter as tk
from tkinter import ttk, messagebox
import json
from fixture_intelligence import validate_profile
from show_engine import movement_positions

def install_workspaces(app,tabs):
    def panel(title):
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
    grid.bind("<Configure>",draw)
    profile=panel("Fixture Intelligence")
    ttk.Label(profile,text="Paste a verified fixture profile JSON. Validation does not identify physical hardware.").pack(anchor="w")
    editor=tk.Text(profile,height=12,bg="#101925",fg="#e6edf8",insertbackground="white")
    editor.pack(fill="both",expand=True)
    editor.insert("1.0",json.dumps({"model":"Example only","footprint":16,"channels":{"Dimmer":1,"Pan":2,"Tilt":3}},indent=2))
    def validate():
        try:
            d=validate_profile(json.loads(editor.get("1.0","end")))
            messagebox.showinfo("Profile",f"Structure valid: {d['model']}. Verify offsets against fixture manual before patching.")
        except Exception as exc: messagebox.showerror("Profile",str(exc))
    ttk.Button(profile,text="Validate profile structure",command=validate).pack(anchor="w")
    from usb_discovery import usb_interfaces
    devices=ttk.Treeview(profile,columns=("description","candidate"),show="tree headings",height=4)
    devices.heading("#0",text="USB serial port")
    devices.heading("description",text="Description")
    devices.heading("candidate",text="Possible DMX interface")
    devices.pack(fill="x")
    def scan_usb():
        try:
            rows=usb_interfaces()
            devices.delete(*devices.get_children())
            for d in rows:
                devices.insert("","end",text=d["port"],values=(d["description"],"Candidate — unverified" if d["candidate"] else "Unknown"))
        except Exception as exc:messagebox.showerror("USB scan",str(exc))
    ttk.Button(profile,text="Scan USB interfaces",command=scan_usb).pack(anchor="w")
    ttk.Label(profile,text="USB enumeration only. Active RDM fixture discovery is not yet available.").pack(anchor="w")
    effects=panel("Effects Engine")
    rate=app.effect_rate; depth=app.effect_depth
    ttk.Combobox(effects,textvariable=app.pattern,values=["Static","Wave","Chase","Circle","Figure eight","Sweep"],state="readonly").pack(anchor="w")
    for label,var,maximum in [("Rate (Hz)",rate,4),("Depth",depth,127)]:
        ttk.Label(effects,text=label).pack(anchor="w")
        tk.Scale(effects,variable=var,from_=0,to=maximum,resolution=.1 if label.startswith("Rate") else 1,orient="horizontal").pack(fill="x")
    graph=tk.Canvas(effects,bg="#101925",height=220); graph.pack(fill="both",expand=True)
    def preview():
        if graph.winfo_ismapped():
            graph.delete("all")
            w,h=graph.winfo_width(),graph.winfo_height()
            points=[]
            for i in range(100):
                v=movement_positions(1,i/50,app.pattern.get(),rate.get(),depth.get(),app.effect_spread.get())[0][0]
                points.extend((i*w/99,h-v*h/255))
            graph.create_line(*points,fill="#57d8c5",width=2)
        app.r.after(200,preview)
    preview()

    from tkinter import filedialog
    from show_storage import save_show, load_show
    shows=panel("Show Manager")
    status=ttk.Label(shows,text="Unsaved local show"); status.pack(anchor="w")
    def save():
        path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("Pulse show","*.json")])
        if not path:return
        try:
            save_show(path,app.patch,app.cues)
            status.configure(text=path)
        except Exception as exc:messagebox.showerror("Save show",str(exc))
    def load():
        path=filedialog.askopenfilename(filetypes=[("Pulse show","*.json")])
        if not path:return
        if not messagebox.askyesno("Open show","Replace current preview patch? Unsaved changes will be lost."):return
        try:
            candidate,cues=load_show(path,include_cues=True)
            app.patch=candidate
            app.cues=cues
            app.group_selection=None
            app.page=0
            app.target.set("All")
            app.refresh_groups()
            app.refresh_table()
            draw()
            status.configure(text=path+" | Preview blackout enabled")
        except Exception as exc:messagebox.showerror("Open show",str(exc))
    ttk.Button(shows,text="Save show and executor cues",command=save).pack(anchor="w")
    ttk.Button(shows,text="Open local show",command=load).pack(anchor="w")
    ttk.Label(shows,text="Fixture levels and executor cues saved; physical output settings excluded.").pack(anchor="w")
    network=panel("Network Center")
    for name in ("ENTTEC USB Pro","Art-Net","sACN","RDM"):
        ttk.Label(network,text=name+" — not connected to enterprise preview").pack(anchor="w",pady=8)
    from bench_output import BenchSession
    port_name=tk.StringVar()
    output_universe=tk.IntVar(value=1)
    session=[None]
    output_status=ttk.Label(network,text="USB bench output disconnected")
    output_status.pack(anchor="w")
    ttk.Label(network,text="Verified single-channel dimmer bench only; moving heads not supported in this mode.").pack(anchor="w")
    ttk.Entry(network,textvariable=port_name).pack(anchor="w")
    ttk.Spinbox(network,from_=1,to=256,textvariable=output_universe).pack(anchor="w")
    def disconnect(*, update_status=True):
        old,session[0]=session[0],None
        status_text="USB bench output disconnected"
        if old:
            try:
                old.close()
            except Exception as exc:
                if not update_status:
                    raise
                status_text="Disconnect fault: "+str(exc)
        if update_status:
            output_status.configure(text=status_text)
    def connect():
        if session[0]:return
        if not messagebox.askyesno("Isolated bench only","Confirm this is an isolated verified single-channel dimmer test rig, not moving heads or live fixtures."):return
        port=None
        try:
            import serial
            if not app.patch.blackout:raise ValueError("Enable preview blackout before connecting")
            port=serial.Serial(port_name.get(),57600,timeout=.1,write_timeout=.05)
            candidate=BenchSession(app.patch,port,output_universe.get())
            candidate.controller.arm(bench_confirmed=True)
            session[0]=candidate
            output_status.configure(text="USB bench armed — unverified hardware")
        except Exception as exc:
            if port:port.close()
            messagebox.showerror("USB bench",str(exc))
    def output_tick():
        if session[0]:
            try:
                if not session[0].tick(app.patch,app.master.get()):
                    raise RuntimeError("Output heartbeat expired")
            except Exception as exc:
                disconnect()
                output_status.configure(text="Output stopped: "+str(exc))
        app.r.after(40,output_tick)
    ttk.Button(network,text="Connect isolated USB bench",command=connect).pack(anchor="w")
    ttk.Button(network,text="Disconnect USB",command=disconnect).pack(anchor="w")
    app.r.bind("<Destroy>",lambda e:disconnect(update_status=False) if e.widget is app.r else None,add="+")
    output_tick()
    integrations=panel("Integrations")
    for name in ("ProPresenter","Ableton Live","Dante","MIDI","OSC","Stream Deck"):
        ttk.Label(integrations,text=name+" — adapter not connected").pack(anchor="w",pady=8)
    remote=panel("Remote Control")
    ttk.Label(remote,text="Remote server disabled. Pairing and authorization not implemented.").pack(anchor="w")
