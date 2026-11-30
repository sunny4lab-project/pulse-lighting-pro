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
