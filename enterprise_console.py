import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from full_studio import FullStudio
from show_engine import effect_values, preview_frames
from integration_core import CommandQueue
import time
from workspace_panels import install_workspaces
from show_project import save_show, load_show
from show_engine import fade, movement_positions
from fixture_attributes import set_position, set_attributes
from playback_mix import mix_levels
from virtual_beams import beam_state, draw_effects
from stage_layout import dimensions, mounting, project
import math

class EnterpriseConsole(FullStudio):
    def __init__(self, root):
        super().__init__(root)
        root.title("Pulse Lighting Pro | Enterprise")
        root.geometry("1280x850")
        self.cues={}
        self.faders={}
        self.flashes=set()
        self.group_masters={}
        self.transition=None
        self.fade_seconds=tk.DoubleVar(value=2.0)
        self.commands=CommandQueue()
        self.pattern=tk.StringVar(value='Static')
        self.effect_start=time.monotonic()
        self.effect_rate=tk.DoubleVar(value=.5)
        self.effect_depth=tk.IntVar(value=32)
        self.effect_spread=tk.IntVar(value=360)
        self.bank=tk.IntVar(value=1)
        self.master=tk.IntVar(value=100)
        self.target=tk.StringVar(value="All")
        tabs=next(w for w in root.winfo_children() if isinstance(w,ttk.Notebook))
        panel=ttk.Frame(tabs,padding=10)
        tabs.insert(0,panel,text="Enterprise programmer")
        tabs.select(panel)
        ttk.Label(panel,text="PULSE / ENTERPRISE   •   SIMULATION ONLY",font=("Arial",18,"bold")).pack(anchor="w")
        body=ttk.Frame(panel); body.pack(fill="both",expand=True)
        left=ttk.Frame(body); left.pack(side="left",fill="y",padx=6)
        ttk.Label(left,text="Fixture groups").pack(anchor="w")
        self.groups=ttk.Combobox(left,textvariable=self.target,values=["All"],state="readonly")
        self.groups.pack(fill="x")
        ttk.Button(left,text="Refresh groups",command=self.refresh_groups).pack(fill="x")
        ttk.Label(left,text="Movement preview").pack(anchor="w")
        ttk.Combobox(left,textvariable=self.pattern,values=["Static","Wave","Chase","Circle","Figure eight","Sweep"],state="readonly").pack(fill="x")
        for label,var,maximum in [("Rate",self.effect_rate,4),("Depth",self.effect_depth,127),("Spread",self.effect_spread,360)]:
            ttk.Label(left,text=label).pack(anchor="w")
            tk.Scale(left,variable=var,from_=0,to=maximum,resolution=.1 if label=="Rate" else 1,orient="horizontal").pack(fill="x")
        self.monitor=ttk.Label(left,text="No fixtures patched"); self.monitor.pack(anchor="w")
        self.stage=tk.Canvas(body,bg="#101925",highlightthickness=0)
        self.stage.pack(side="left",fill="both",expand=True,padx=8)
        self.positions={}
        self.stage_dims=(12.,8.,5.)
        self.mounts={}
        self.stage_view=tk.StringVar(value='Top')
        ttk.Combobox(left,textvariable=self.stage_view,values=['Top','Front'],state='readonly',width=8).pack(anchor='w')
        ttk.Button(left,text='Stage configuration',command=self.configure_stage).pack(anchor='w')
        self.stage.bind('<Double-Button-1>',self.configure_mount)
        self.stage_hits=[]
        self.drag_fixture=None
        self.stage_page=tk.IntVar(value=1)
        self.animate_strobe=tk.BooleanVar(value=False)
        self.stage_fps=tk.StringVar(value='10')
        ttk.Combobox(left,textvariable=self.stage_fps,values=['10','20','30'],state='readonly',width=5).pack(anchor='w')
        ttk.Checkbutton(left,text="Animate slow strobe preview",variable=self.animate_strobe).pack(anchor="w")
        ttk.Label(left,text="Stage page (64 fixtures)").pack(anchor="w")
        ttk.Spinbox(left,from_=1,to=2048,textvariable=self.stage_page,width=6).pack(anchor="w")
        self.stage.bind("<Button-1>",self.pick_fixture)
        self.stage.bind("<B1-Motion>",self.move_fixture)
        self.stage.bind("<ButtonRelease-1>",lambda e:setattr(self,"drag_fixture",None))
        right=ttk.Frame(body); right.pack(side="right",fill="y")
        ttk.Label(right,text="Attribute programmer").pack(anchor="w")
        self.attributes={}
        self.movement_limits={}
        for channel in ("Dimmer","Pan","Tilt","Red","Green","Blue","Zoom","Focus","Gobo","Prism","Shutter","White","Iris","Frost","Strobe"):
            row=ttk.Frame(right); row.pack(fill="x")
            ttk.Label(row,text=channel,width=10).pack(side="left")
            v=tk.IntVar(value=0); self.attributes[channel]=v
            tk.Scale(row,from_=0,to=65535 if channel in ("Pan","Tilt") else 255,orient="horizontal",variable=v,length=135).pack(side="left")
            ttk.Button(row,text="Set",command=lambda k=channel:self.apply_attribute(k)).pack(side="left")
        ttk.Button(right,text="Preview blackout",command=lambda:self.set_black(True)).pack(fill="x")
        ttk.Button(right,text="Restore preview",command=lambda:self.set_black(False)).pack(fill="x")
        bottom=ttk.Frame(panel); bottom.pack(fill="x",pady=8)
        ttk.Label(bottom,text="Executor bank").pack(side="left")
        ttk.Spinbox(bottom,from_=1,to=9999,textvariable=self.bank,width=6).pack(side="left")
        ttk.Label(bottom,text="Preview master").pack(side="left",padx=8)
        tk.Scale(bottom,from_=0,to=100,orient="horizontal",variable=self.master).pack(side="left")
        self.executor=ttk.Frame(panel); self.executor.pack(fill="x")
        for i in range(10):
            col=ttk.Frame(self.executor,padding=4); col.pack(side="left",fill="x",expand=True)
            ttk.Label(col,text=f"Executor {i+1:02d}").pack()
            ttk.Button(col,text="Store",command=lambda i=i:self.store(i)).pack(fill="x")
            ttk.Button(col,text="Go",command=lambda i=i:self.go(i)).pack(fill="x")
        live=ttk.Frame(tabs,padding=12)
        tabs.add(live,text="Live Console")
        ttk.Label(live,text="LIVE PLAYBACK / SIMULATION ONLY",font=("Arial",18,"bold")).pack(anchor="w")
        bar=ttk.Frame(live); bar.pack(fill="x")
        ttk.Label(bar,text="Executor bank").pack(side="left")
        ttk.Spinbox(bar,from_=1,to=9999,textvariable=self.bank,width=6).pack(side="left")
        ttk.Label(bar,text="Grand master").pack(side="left")
        tk.Scale(bar,from_=0,to=100,orient="horizontal",variable=self.master).pack(side="left")
        ttk.Button(bar,text="Blackout",command=lambda:self.set_black(True)).pack(side="left")
        ttk.Button(bar,text="Restore preview",command=lambda:self.set_black(False)).pack(side="left")
        self.live_vars=[]
        strip=ttk.Frame(live); strip.pack(fill="both",expand=True)
        for i in range(10):
            col=ttk.Frame(strip,padding=4); col.pack(side="left",fill="both",expand=True)
            ttk.Label(col,text=f"Executor {i+1:02d}").pack()
            v=tk.IntVar(value=0); self.live_vars.append(v)
            tk.Scale(col,from_=100,to=0,variable=v,command=lambda value,i=i:self.set_fader(i,value),length=250).pack()
            ttk.Button(col,text="Store",command=lambda i=i:self.store(i)).pack(fill="x")
            ttk.Button(col,text="GO",command=lambda i=i:self.go(i)).pack(fill="x")
            flash=ttk.Button(col,text="FLASH")
            flash.pack(fill="x")
            flash.bind("<ButtonPress-1>",lambda event,i=i:self.flash_on(i))
            flash.bind("<ButtonRelease-1>",lambda event:self.flashes.clear())
            flash.bind("<Leave>",lambda event:self.flashes.clear())
        self.bank.trace_add("write",self.sync_faders)
        root.bind("<FocusOut>",lambda event:self.flashes.clear(),add="+")
        install_workspaces(self,tabs)
        shows=ttk.Frame(tabs,padding=12)
        tabs.add(shows,text='Show Manager')
        ttk.Button(shows,text='Save show',command=self.save_project).pack(anchor='w')
        ttk.Button(shows,text='Open show (disarmed preview)',command=self.open_project).pack(anchor='w')
        ttk.Label(bottom,text='Fade seconds').pack(side='left')
        ttk.Spinbox(bottom,from_=0,to=60,increment=.5,textvariable=self.fade_seconds,width=5).pack(side='left')
        self.preview_tick()
    def set_fader(self,i,value):
        try: self.faders[(self.bank.get(),i)]=int(float(value))
        except (ValueError,tk.TclError): pass
    def sync_faders(self,*args):
        self.flashes.clear()
        try: bank=self.bank.get()
        except tk.TclError: return
        for i,v in enumerate(self.live_vars): v.set(self.faders.get((bank,i),0))
    def flash_on(self,i):
        try: self.flashes.add((self.bank.get(),i))
        except tk.TclError: pass
    def refresh_groups(self):
        self.groups.configure(values=["All"]+sorted({f.group for f in self.patch.fixtures.values()}-{"All"}))
    def apply_attribute(self,k):
        names=[n for n in self.patch.group(self.target.get()) if k in self.patch.levels[n]]
        self.transition=None
        if k in ("Pan","Tilt"):
            set_position(self.patch,names,k,self.attributes[k].get(),self.movement_limits)
        else:
            set_attributes(self.patch,names,{k:self.attributes[k].get()})
        self.refresh_table()
    def store(self,i):
        self.cues[(self.bank.get(),i)]={n:dict(v) for n,v in self.patch.levels.items()}
    def save_project(self):
        path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("Pulse show","*.json")])
        if path:
            try: save_show(path,self.patch,self.cues,self.positions)
            except Exception as exc: messagebox.showerror("Save show",str(exc))
    def open_project(self):
        path=filedialog.askopenfilename(filetypes=[("Pulse show","*.json")])
        if path:
            try:
                patch,cues,positions=load_show(path,include_positions=True)
                self.positions=positions
                self.mounts={}
                self.stage_page.set(1)
                self.transition=None
                self.patch,self.cues=patch,cues
                self.faders.clear()
                self.flashes.clear()
                self.group_masters.clear()
                self.sync_faders()
                self.group_selection=None
                self.target.set("All")
                self.refresh_groups()
                self.refresh_table()
            except Exception as exc: messagebox.showerror("Open show",str(exc))
    def go(self,i):
        target=self.cues.get((self.bank.get(),i))
        if target is None: return
        try: duration=max(0,min(60,self.fade_seconds.get()))
        except tk.TclError: return
        self.transition=(time.monotonic(),duration,{n:dict(v) for n,v in self.patch.levels.items()},target)
    def advance_transition(self):
        if self.transition is None: return
        start,duration,initial,target=self.transition
        elapsed=time.monotonic()-start
        for n,values in fade(initial,target,elapsed,duration).items():
            if n in self.patch.levels:
                for k,v in values.items():
                    if k in self.patch.levels[n]: self.patch.levels[n][k]=v
        if elapsed>=duration:
            self.transition=None
            self.refresh_table()
    def configure_stage(self):
        from tkinter import simpledialog
        raw=simpledialog.askstring("Stage dimensions","Width, depth, height in metres",initialvalue=",".join(map(str,self.stage_dims)),parent=self.r)
        if raw is None:return
        try:
            dims=dimensions(*raw.split(","))
            if any(m[0]>dims[2] for m in self.mounts.values()):raise ValueError("Existing mounting height exceeds stage height")
            self.stage_dims=dims
        except (ValueError,TypeError) as exc:messagebox.showerror("Stage",str(exc))
    def configure_mount(self,event):
        from tkinter import simpledialog
        self.pick_fixture(event)
        name=self.drag_fixture
        self.drag_fixture=None
        if not name:return
        raw=simpledialog.askstring("Fixture mounting","Height (m), yaw (degrees), type: Floor/Ceiling/Truss/Wall",initialvalue=",".join(map(str,self.mounts.get(name,(0,0,"Floor")))),parent=self.r)
        if raw is None:return
        try:self.mounts[name]=mounting(*raw.split(","),self.stage_dims[2])
        except (ValueError,TypeError) as exc:messagebox.showerror("Mounting",str(exc))
    def pick_fixture(self,event):
        self.drag_fixture=None
        if self.stage_hits:
            name,x,y=min(self.stage_hits,key=lambda p:(p[1]-event.x)**2+(p[2]-event.y)**2)
            if (x-event.x)**2+(y-event.y)**2<=144:self.drag_fixture=name
    def move_fixture(self,event):
        if self.drag_fixture and self.stage_view.get()=='Top':
            w,h=max(100,self.stage.winfo_width()),max(100,self.stage.winfo_height())
            width,depth,_=self.stage_dims
            scale=min(w*.8/width,h*.7/depth)
            self.positions[self.drag_fixture]=(max(0,min(1,.5+(event.x-w/2)/(width*scale))),max(0,min(1,.5+(event.y-h/2)/(depth*scale))))
    def preview_tick(self):
        self.advance_transition()
        for action,args in self.commands.drain():
            if action=='blackout': self.set_black(True)
            elif action=='master': self.master.set(args['value'])
            elif action=='cue': self.bank.set(args['bank']); self.go(args['slot'])
        c=self.stage
        if c.winfo_ismapped():
            c.delete("all")
            w=max(100,c.winfo_width()); h=max(100,c.winfo_height())
            view=self.stage_view.get()
            width,depth,height=self.stage_dims
            vertical=depth if view=="Top" else height
            scale=min(w*.8/width,h*.7/vertical)
            x0,y0=w/2-width*scale/2,h/2-vertical*scale/2
            c.create_rectangle(x0,y0,w-x0,h-y0,outline="#405369")
            for i in range(1,8):
                c.create_line(x0+i*width*scale/8,y0,x0+i*width*scale/8,h-y0,fill="#263648")
                c.create_line(x0,y0+i*vertical*scale/8,w-x0,y0+i*vertical*scale/8,fill="#263648")
            c.create_text(w/2,20,text=f"{view.upper()} / {width:g} × {vertical:g} m / SIMULATION",fill="#a9bed5")
            try: page=max(0,self.stage_page.get()-1)
            except tk.TclError: page=0
            total, fixtures=self.patch.search(page=page,size=64)
            self.stage_hits=[]
            motion=movement_positions(len(fixtures),time.monotonic()-self.effect_start,self.pattern.get(),self.effect_rate.get(),self.effect_depth.get(),self.effect_spread.get())
            mixed=mix_levels(self.patch,self.cues,self.faders,self.flashes,self.group_masters,self.master.get())
            for i,f in enumerate(fixtures):
                px,py=self.positions.get(f.name,((i%8+.5)/8,(i//8+.5)/8))
                elevation,yaw,kind=self.mounts.get(f.name,(0,0,"Floor"))
                x,y=project(px,py,elevation,self.stage_dims,view,w,h)
                level=mixed[f.name]
                values=self.patch.levels[f.name]
                state=beam_state(values,level,motion[i] if self.pattern.get()!="Static" else None)
                state=(state[0]+math.radians(yaw),*state[1:])
                draw_effects(c,x,y,min(w,h),state,values,time.monotonic()-self.effect_start,self.animate_strobe.get())
                self.stage_hits.append((f.name,x,y))
            for name,x,y in self.stage_hits:
                c.create_oval(x-7,y-7,x+7,y+7,fill="#5de1cb" if mixed[name] else "#405369",outline="")
                c.create_text(x,y+12,text=name,fill="#a9bed5",font=("Arial",8))
            self.monitor.configure(text=f"{total} fixtures | {len({f.universe for f in self.patch.fixtures.values()})} universes")
        self.r.after(max(1,round(1000/int(self.stage_fps.get()))) if c.winfo_ismapped() else 150,self.preview_tick)

if __name__=="__main__":
    root=tk.Tk()
    EnterpriseConsole(root)
    root.mainloop()
