"""Responsive console surface backed by the existing Enterprise state and commands."""
import colorsys
import math
import struct
import time
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from fixture_attributes import set_position
from stage_layout import mounting
from stage_renderer import QUALITY, fixture_position, render
from stage_haze import Image, ImageTk


class ReferenceDashboard(tk.Canvas):
    WIDTH, HEIGHT = 1536, 1024
    PLANES = ((8,80,275,443),(292,80,732,443),(1034,80,245,443),(1290,80,238,443),
              (8,533,1153,283),(1171,533,357,283),(8,826,665,184),(685,826,476,184),(1171,826,357,184))
    HEADINGS = ("SCENES","STAGE VISUALIZER","DMX STATUS","FIXTURES","","COLOR CONTROL","PLAYBACK / CUE STACK","","EFFECTS")
    EFFECTS = (("Color Fade",None,"◉"),("Strobe",None,"ϟ"),("Pan/Tilt Chase","Chase","⊕"),
               ("Wave","Wave","∿"),("Rainbow",None,"◠"),("Random",None,"✦"),
               ("Pulse",None,"∿"),("Pixel Map",None,"▦"))
    ACCENTS = ("#efb660","#00aaff","#add4f0","#7756f6","#eb5b85","#4ae4b9")
    ATTRIBUTES = {"Intensity":("Dimmer",),"Position":("Pan","Tilt"),"Color":("Red","Green","Blue","White"),
                  "Gobo":("Gobo",),"Beam":("Focus","Zoom","Iris","Prism"),"Effects":(),"Macros":()}

    def __init__(self, app, tabs):
        super().__init__(app.r, background="#05090e", highlightthickness=0, takefocus=True)
        self.app, self.tabs = app, tabs
        self.item_bindings = {}
        self.scale_factor = 1
        self.offset = (0, 0)
        self.attribute = "Intensity"
        self.view = "3D"
        self.drag = None
        self.flash_slot = None
        self.solos = {}
        self.last_key = None
        self.clock_items = ()
        self.clock_values = ()
        self.started = time.monotonic()
        self.full = False
        self.scene_images = {}
        self.wheel_images = {}
        self.picked_color = (1339,694)
        self.stage_background = None
        self.fitted_background = None
        self.background_key = None
        self.quality = app.operator_preferences["stage_quality"]
        self.edit_stage = False
        self.stage_page = 0
        self.stage_selection = None
        self.fixture_hits = []
        self.haze_photo = None
        self.haze_spare = None
        self.haze_item = None
        self.stage_heads_key = None
        self.stage_lenses = {}
        self.beam_key = None
        self.next_stage_draw = 0
        self.render_cost = 0
        self.last_control_draw = 0
        self.axis_choices = {}
        self.compact_bar=ttk.Frame(self,padding=(4,2))
        self.compact_status=tk.StringVar()
        controls=(("GO",self.go),("STOP",self.stop),("BLACKOUT",lambda:app.set_black(True)),
                  ("Fixtures",lambda:self.show_workspace("Patch Manager")),
                  ("Programmer",lambda:self.show_workspace("Enterprise programmer")),
                  ("Executors",lambda:self.show_workspace("Live Console")))
        for index,(name,action) in enumerate(controls):
            ttk.Button(self.compact_bar,text=name,command=action,
                       style="Blackout.TButton" if name=="BLACKOUT" else "Compact.TButton").grid(
                           row=index//3,column=index%3,sticky="ew",padx=2,pady=1)
            self.compact_bar.columnconfigure(index%3,weight=1)
        ttk.Button(self.compact_bar,textvariable=self.compact_status,style="Compact.TButton",
                   command=lambda:self.show_workspace("Network Center")).grid(row=2,column=0,sticky="w")
        ttk.Label(self.compact_bar,text="Master").grid(row=2,column=1,sticky="e")
        ttk.Spinbox(self.compact_bar,from_=0,to=100,width=5,textvariable=app.master,
                    state="readonly").grid(row=2,column=2,sticky="w")
        self.pending_resize=None
        self.bind("<Configure>",self.queue_resize)
        self.bind("<B1-Motion>", self.motion)
        self.bind("<ButtonRelease-1>", self.release)
        self.app.r.bind("<FocusOut>", self.release, add="+")
        self.bind("<Escape>", self.leave_fullscreen)
        self.bind("<F1>", lambda _:self.help())
        self.bind("<Button-3>", self.context_menu)
        self.bind("<Button-1>", self.pick_stage_fixture,add="+")
        self.show()
        self.tick()

    def show(self):
        self.place(x=0,y=0,relwidth=1,relheight=1)
        self.lift()
        self.focus_set()

    def lift(self):
        self.tk.call("raise", self._w)

    def show_workspace(self, name):
        for tab in self.tabs.tabs():
            if self.tabs.tab(tab,"text") == name:
                self.tabs.select(tab)
                self.place_forget()
                return

    def leave_fullscreen(self, _event=None):
        if self.full:
            self.set_view("⤢")
        else:
            self.show_workspace("Enterprise programmer")

    def help(self):
        messagebox.showinfo("Using the dashboard",
            "Click a prepared scene to recall its look. GO advances the cue stack. "
            "Use the fixture faders for individual brightness and the slider under the color wheel for overall brightness. "
            "Click a fixture name to select it before choosing a color.\n\n"
            "Right-click Position, Color, Gobo or Beam to choose an attribute. Right-click the stage for rendering, placement and backdrop options. "
            "For guided fixture setup, open Fixtures and choose Fixture Intelligence in the workspace navigation. "
            "Blackout can always darken the preview. Physical output still requires its own setup and explicit arming.",
            parent=self.app.r)

    def context_menu(self,event):
        x,y=self.position(event)
        menu=tk.Menu(self,tearoff=False)
        if 301<=x<=1015 and 121<=y<=514:
            quality=tk.Menu(menu,tearoff=False)
            for mode in (*QUALITY,"Off"):
                quality.add_command(label=("✓ " if self.quality==mode else "")+mode,
                                    command=lambda value=mode:self.set_quality(value))
            menu.add_cascade(label="Rendering quality",menu=quality)
            menu.add_command(label="Finish positioning" if self.edit_stage else "Edit fixture positions",
                             command=self.toggle_stage_edit)
            menu.add_command(label="Mounting and orientation",command=self.edit_mount,
                             state="normal" if self.stage_selection in self.app.patch.fixtures else "disabled")
            if self.quality!="Off" and len(self.app.patch.fixtures)>QUALITY[self.quality][0]:
                menu.add_command(label="Next group of stage fixtures",command=self.next_stage_page)
            menu.add_command(label="Choose stage backdrop",command=self.choose_background)
            menu.add_command(label="Reset backdrop",command=self.reset_background)
            menu.add_command(label="Open stage setup",command=lambda:self.show_workspace("Enterprise programmer"))
        elif 539<=y<=574 and 17<=x<=673:
            index=min(6,int((x-17)//94))
            category=list(self.ATTRIBUTES)[index]
            for attribute in self.ATTRIBUTES[category]:
                menu.add_command(label=attribute,command=lambda a=attribute,c=category:self.choose_axis(c,a))
        menu.add_separator()
        menu.add_command(label="Dashboard help  F1",command=self.help)
        menu.tk_popup(event.x_root,event.y_root)

    def choose_axis(self,category,attribute):
        self.axis_choices[category]=attribute
        self.set_attribute(category)

    def reset_background(self):
        self.stage_background=self.fitted_background=None
        self.background_key=None
        self.rebuild()

    def choose_background(self):
        name=filedialog.askopenfilename(parent=self.app.r,filetypes=[
            ("Stage photograph",("*.png","*.jpg","*.jpeg"))] if Image else [("PNG image","*.png")])
        if not name:
            return
        try:
            path=Path(name)
            if path.stat().st_size>12_000_000:
                raise ValueError("Choose an image no larger than 12 MB.")
            if Image is not None:
                with Image.open(path,formats=("PNG","JPEG")) as photo:
                    if max(photo.size)>4096:
                        raise ValueError("The backdrop must be at most 4096 pixels wide and tall.")
                    photo.thumbnail((1600,900),Image.Resampling.LANCZOS)
                    self.stage_background=photo.convert("RGB")
                self.background_key=None
                self.rebuild()
                return
            with path.open("rb") as source:
                header=source.read(24)
            if (len(header)!=24 or header[:16]!=b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                    or path.stat().st_size>12_000_000):
                raise ValueError("Choose a PNG no larger than 12 MB.")
            width,height=struct.unpack(">II",header[16:])
            if not 1<=width<=2048 or not 1<=height<=2048:
                raise ValueError("The backdrop must be at most 2048 pixels wide and tall.")
            self.stage_background=tk.PhotoImage(master=self,file=name)
            self.background_key=None
            self.rebuild()
        except (OSError,ValueError,tk.TclError) as exc:
            messagebox.showerror("Stage backdrop",str(exc),parent=self.app.r)

    def coords_scaled(self, *values):
        return tuple(value*self.scale_factor+self.offset[i%2] for i,value in enumerate(values))

    def tag_bind(self,item,sequence=None,func=None,add=None):
        token=super().tag_bind(item,sequence,func,add)
        if isinstance(item,int) and callable(func):
            self.item_bindings.setdefault(item,[]).append((sequence,token))
        return token

    def delete(self,*items):
        # Canvas deletion removes the shapes, but Tkinter retains registered Python callbacks.
        for item in items:
            for canvas_id in self.find_withtag(item):
                for sequence,token in self.item_bindings.pop(canvas_id,()):
                    self.tag_unbind(canvas_id,sequence,token)
        super().delete(*items)

    def box(self,x,y,w,h,fill="#0c151e",outline="#20303e",radius=6,tag="static"):
        r=min(radius,w/2,h/2)
        points=(x+r,y,x+w-r,y,x+w,y,x+w,y+r,x+w,y+h-r,x+w,y+h,x+w-r,y+h,
                x+r,y+h,x,y+h,x,y+h-r,x,y+r,x,y)
        return self.create_polygon(*self.coords_scaled(*points),smooth=True,splinesteps=8,fill=fill,outline=outline,tags=tag)

    def line(self,*points,color,width=1,tag="static"):
        self.create_line(*self.coords_scaled(*points),fill=color,width=max(1,width*self.scale_factor),tags=tag)

    def ellipse(self,x,y,w,h,fill,outline="",tag="static"):
        return self.create_oval(*self.coords_scaled(x,y,x+w,y+h),fill=fill,outline=outline,tags=tag)

    def label(self,x,y,label,size=13,color="#e8f3ff",anchor="nw",bold=False,tag="static"):
        return self.create_text(*self.coords_scaled(x,y),text=label,anchor=anchor,fill=color,tags=tag,
                                font=("Segoe UI",-max(7,round(size*self.scale_factor)),"bold" if bold else "normal"))

    def button(self,x,y,w,h,label,action,fill="#0e1823",border="#263644",color="#e8f3ff",tag="static"):
        back=self.box(x,y,w,h,fill,border,5,tag)
        title=self.label(x+w/2,y+h/2,label,12,color,"center",tag=tag)
        for item in (back,title):
            self.tag_bind(item,"<Button-1>",lambda _e,fn=action:fn())

    def rebuild(self,event=None):
        self.pending_resize=None
        w,h=self.winfo_width(),self.winfo_height()
        if w<5 or h<5:
            return
        compact=w<1100 or h<700
        self.compact_status.set(self.output_caption())
        top=self.compact_bar.winfo_reqheight() if compact else 0
        if compact:
            self.compact_bar.place(x=0,y=0,relwidth=1)
        else:
            self.compact_bar.place_forget()
        usable=max(1,h-top)
        if self.full:
            self.scale_factor=min(w/732,usable/443)
            self.offset=((w-732*self.scale_factor)/2-292*self.scale_factor,
                         top+(usable-443*self.scale_factor)/2-80*self.scale_factor)
        else:
            self.scale_factor=min(w/self.WIDTH,usable/self.HEIGHT)
            self.offset=((w-self.WIDTH*self.scale_factor)/2,top+(usable-self.HEIGHT*self.scale_factor)/2)
        self.delete("all")
        self.beam_key=None
        self.haze_item=None
        self.stage_heads_key=None
        self.stage_lenses.clear()
        if self.full:
            self.box(292,80,732,443)
            self.stage_toolbar()
            self.static_stage()
            self.render_beams()
            return
        self.box(0,0,1536,70,"#0b121c","",0)
        self.box(18,15,37,39,"#007be0","")
        self.label(36,33,"♫",26,"#031727","center",True)
        self.label(72,12,"PULSE LIGHTING",20,bold=True)
        self.label(247,12,"PRO",20,"#0086ef",bold=True)
        self.label(73,43,"LIGHTING CONTROL REIMAGINED",11,"#a9b6ca")
        nav=(("Home","⌂",""),("Fixtures","◈","Patch Manager"),("Scenes","▣","Scenes and Cues"),
             ("Effects","✧","Effects Engine"),("Timeline","▤","Scenes and Cues"),("Show","◉","Show Manager"),
             ("Settings","⚙","Settings"))
        for i,(name,icon,destination) in enumerate(nav):
            x=291+i*103
            fn=(lambda page=destination:self.show_workspace(page)) if destination else self.show
            bg=self.box(x,7,78,59,"#092f55" if not i else "#0b121c","")
            glyph=self.label(x+39,25,icon,23,"#3ecfff" if not i else "#8da2be","center")
            title=self.label(x+39,50,name,12,"#c1d1e7","center")
            for item in (bg,glyph,title):
                self.tag_bind(item,"<Button-1>",lambda _,fn=fn:fn())
        for heading,(x,y,w,h) in zip(self.HEADINGS,self.PLANES):
            self.box(x,y,w,h,"#0d151e")
            if heading:
                self.label(x+15,y+10,heading,14,"#78cbff",bold=True)
        self.button(205,88,30,27,"⌕",lambda:self.show_workspace("Scenes and Cues"))
        self.button(243,88,30,27,"+",lambda:self.show_workspace("Scenes and Cues"))
        self.button(1448,88,31,27,"⌕",lambda:self.show_workspace("Patch Manager"))
        self.button(1487,88,31,27,"+",lambda:self.show_workspace("Patch Manager"))
        self.stage_toolbar()
        self.static_stage()
        for i,name in enumerate(self.ATTRIBUTES):
            self.button(17+i*94,539,109,35,name.upper(),lambda value=name:self.set_attribute(value),
                        "#07579e" if self.attribute==name else "#0d151e","")
        for i,name in enumerate(("Color Picker","Palettes","Presets")):
            self.button(1184+i*110,575,109,33,name,
                        self.pick_color if not i else lambda:self.show_workspace("Scenes and Cues"),
                        "#07549c" if not i else "#151f2c")
        self.color_wheel()
        actions=(("▶\nGO",self.go,"#06331f","#1acc89"),("■\nSTOP",self.stop,"#360e15","#e13647"),
                 ("Ⅱ\nPAUSE",self.app.hold_cue,"#372a06","#b3851f"),
                 ("☾\nBLACKOUT",self.blackout,"#08121e","#3a4e61"))
        for i,(title,action,fill,edge) in enumerate(actions):
            x=698+115*i
            icon,label=title.split("\n")
            parts=(self.box(x,845,101,74,fill,edge),
                   self.label(x+50,871,icon,25,edge,"center",True),
                   self.label(x+50,899,label,13,"#dce9f7","center",True))
            for part in parts:
                self.tag_bind(part,"<Button-1>",lambda _,fn=action:fn())
        for i,(name,action) in enumerate((("Flash",self.flash),("Strobe",self.strobe),
                    ("Fade",self.fade),("Beam Chase",lambda:self.effect("Chase")),("Tap Tempo",self.app.sync.tap))):
            self.button(697+93*i,934,86,48,name,action)
        for i,(name,pattern,glyph) in enumerate(self.EFFECTS):
            x,y=1179+i%4*86,857+i//4*70
            self.button(x,y,81,64,glyph+"\n"+name,
                        lambda n=name,p=pattern:self.effect_card(n,p),
                        color="#e8f3ff")
        self.last_key=None
        self.refresh()

    def queue_resize(self,_event):
        if self.pending_resize is None:
            self.pending_resize=self.after_idle(self.rebuild)

    def output_caption(self):
        if getattr(self.app,"installation_active",False):
            return "INSTALLATION ARMED"
        return "USB BENCH" if self.app.bench_connected else "ARMED" if self.app.armed else "DISARMED"

    def set_view(self, view):
        if view=="⤢":
            self.full=not self.full
            self.app.r.attributes("-fullscreen",self.full)
        else:
            self.view=view
        self.rebuild()

    def stage_toolbar(self):
        if self.full:
            self.label(307,90,"STAGE VISUALIZER",14,"#78cbff",bold=True)
        if self.full or self.edit_stage or self.quality!="Realistic":
            self.label(500,93,"Position fixtures" if self.edit_stage else self.quality,11,"#abc5dd")
        for i,(view,title) in enumerate((("2D","Front"),("3D","3D"),("Top","Top"),("⤢","⤢"))):
            self.button(814+i*51,88,49,27,title,lambda v=view:self.set_view(v),
                        "#074583" if view==self.view else "#080f17")

    def set_quality(self,quality):
        self.quality=quality
        self.stage_page=0
        if quality=="Off":
            self.fixture_hits.clear()
            self.haze_photo=None
        self.rebuild()

    def next_stage_page(self):
        size=QUALITY[self.quality][0]
        pages=max(1,math.ceil(len(self.app.patch.fixtures)/size))
        self.stage_page=(self.stage_page+1)%pages
        self.beam_key=None

    def toggle_stage_edit(self):
        if self.quality=="Off":
            self.quality="2D"
        self.edit_stage=not self.edit_stage
        self.stage_selection=None
        self.rebuild()

    def pick_stage_fixture(self,event):
        if not self.edit_stage or not self.fixture_hits:
            return
        x,y=self.position(event)
        name,fx,fy=min(self.fixture_hits,key=lambda point:(x-point[1])**2+(y-point[2])**2)
        if (x-fx)**2+(y-fy)**2<=144:
            self.stage_selection=name
            self.drag=("stage",name)
            self.app.choose_programmer_fixture(name)
            self.beam_key=None

    def edit_mount(self):
        app=self.app
        name=self.stage_selection
        value=app.mounts.get(name,(app.stage_dims[2]*.92,0,"Truss"))
        raw=simpledialog.askstring("Fixture mounting","Height (m), yaw (°), type (Floor/Ceiling/Truss/Wall)",
                                  initialvalue=",".join(map(str,value)),parent=app.r)
        if raw is not None:
            try:
                app.mounts[name]=mounting(*[part.strip() for part in raw.split(",")],app.stage_dims[2])
                self.beam_key=None
            except (ValueError,TypeError) as exc:
                messagebox.showerror("Fixture mounting",str(exc),parent=app.r)

    def set_attribute(self, attribute):
        if attribute in ("Effects","Macros"):
            self.show_workspace("Effects Engine" if attribute=="Effects" else "Enterprise programmer")
            return
        self.attribute=attribute
        self.rebuild()

    def static_stage(self):
        self.box(301,121,714,393,"#030710","#152232")
        if self.quality=="Off":
            self.label(657,318,"Visualization off · right-click to enable",15,"#9bb3cc","center")
            return
        if self.view=="3D" or self.stage_background is not None and self.view!="Top":
            source=self.stage_background
            if source is None:
                source=Path(__file__).with_name("reference_artwork")/"stage-matte.png"
            w,h=(max(1,round(n*self.scale_factor)) for n in (714,392))
            key=(str(source),w,h)
            if key!=self.background_key:
                if Image is not None and not isinstance(source,tk.PhotoImage):
                    if isinstance(source,Path):
                        with Image.open(source) as image:
                            photo=image.convert("RGB").resize((w,h),Image.Resampling.LANCZOS)
                    else:
                        photo=source.copy()
                        photo.thumbnail((w,h),Image.Resampling.LANCZOS)
                    self.fitted_background=ImageTk.PhotoImage(photo,master=self)
                else:
                    photo=source if isinstance(source,tk.PhotoImage) else tk.PhotoImage(master=self,file=str(source))
                    choices=[]
                    for divisor in range(1,17):
                        sw,sh=math.ceil(photo.width()/divisor),math.ceil(photo.height()/divisor)
                        multiplier=min(w//sw,h//sh)
                        if multiplier:
                            choices.append((sw*multiplier,sh*multiplier,-divisor,multiplier))
                    if choices:
                        _,_,negative_divisor,multiplier=max(choices)
                        divisor=-negative_divisor
                        self.fitted_background=tk.PhotoImage(master=self)
                        self.tk.call(str(self.fitted_background),"copy",str(photo),
                                     "-subsample",divisor,divisor,"-zoom",multiplier,multiplier)
                    else:
                        divisor=max(1,math.ceil(max(photo.width()/w,photo.height()/h)))
                        self.fitted_background=photo.subsample(divisor)
                self.background_key=key
            self.create_image(*self.coords_scaled(659,317),image=self.fitted_background)
            return
        if self.view=="Top":
            for x in range(330,1000,48):
                self.line(x,145,x,483,color="#132d4b")
            for y in range(145,492,35):
                self.line(330,y,987,y,color="#132d4b")
            return
        if self.view=="2D":
            self.box(357,169,602,272,"#091421","#223248")
            self.line(366,409,950,409,color="#243751")
            return
        self.create_polygon(*self.coords_scaled(400,370,900,370,1000,455,313,455),fill="#0d2144",outline="#194374",tags="static")
        for x in (353,958):
            self.box(x,316,20,84,"#070d18","#14243d",2)
        for y,left,right in ((141,353,965),(153,353,965),(198,391,933),(207,391,933)):
            self.line(left,y,right,y,color="#27365c")
            for x in range(left,right-12,14):
                self.line(x,y,x+12,y+7,color="#152950")
        self.box(573,235,175,107,"#112d56","#244972",1)
        self.box(633,272,56,7,"#41628c","",1)
        self.box(658,250,7,75,"#41628c","",1)
        self.box(491,381,336,27,"#081426","#233e61",2)
        for i in range(8):
            self.box(305+i*91,480+(i%2)*6,91,29,"#020508","#132136",9)
        for y,width in ((397,345),(404,355),(411,367)):
            self.line(649-width/2,y,649+width/2,y,color="#22436d")

    def color_wheel(self):
        size=max(1,round(150*self.scale_factor))
        if size not in self.wheel_images:
            radius=size/2
            pixels=bytearray()
            for y in range(size):
                dy=(radius-y-.5)/radius
                for x in range(size):
                    dx=(x+.5-radius)/radius
                    saturation=math.hypot(dx,dy)
                    if saturation<=1:
                        hue=math.atan2(dy,dx)/math.tau
                        pixels.extend(round(v*255) for v in colorsys.hsv_to_rgb(hue%1,saturation,1))
                    else:
                        pixels.extend((13,21,30))
            wheel=tk.PhotoImage(master=self,
                data=f"P6\n{size} {size}\n255\n".encode()+pixels,format="PPM")
            self.wheel_images={size:wheel}
        item=self.create_image(*self.coords_scaled(1271,699),image=self.wheel_images[size],tags="static")
        self.tag_bind(item,"<Button-1>",self.wheel_click)
        for i in range(32):
            gray=255-int(i*248/31)
            color="#%02x%02x%02x"%(gray,gray,gray)
            row=self.create_rectangle(*self.coords_scaled(1385,624+i*4.68,1404,630+i*4.68),
                                      fill=color,outline="")
            self.tag_bind(row,"<Button-1>",lambda _,v=gray:self.app.program_attributes({"Dimmer":v}))
        for i,color in enumerate(("#fd421e","#ffa911","#18e23d","#0667ff","#a120ff","#ffffff")):
            item=self.box(1435+(i%2)*40,626+(i//2)*45,32,34,color,"")
            self.tag_bind(item,"<Button-1>",lambda _,c=color:self.apply_color(c))
        self.label(1194,776,"Intensity",12)
        rail=self.box(1194,795,252,11,"#06486f","",5)
        self.tag_bind(rail,"<Button-1>",self.master_drag)

    def position(self,event):
        return tuple((point-origin)/self.scale_factor for point,origin in zip((event.x,event.y),self.offset))

    def wheel_click(self,event):
        x,y=self.position(event)
        if math.hypot(x-1271,y-699)>75:
            return
        self.drag=("wheel",)
        self.picked_color=(x,y)
        self.last_key=None
        angle=math.atan2(699-y,x-1271)/math.tau
        saturation=min(1,math.hypot(x-1271,y-699)/75)
        rgb=tuple(round(v*255) for v in colorsys.hsv_to_rgb(angle%1,saturation,1))
        self.app.program_attributes(dict(zip(("Red","Green","Blue"),rgb)))

    def pick_color(self):
        _,color=colorchooser.askcolor(parent=self.app.r)
        if color:
            self.apply_color(color)

    def apply_color(self,color):
        self.app.program_attributes(dict(zip(("Red","Green","Blue"),
            (int(color[i:i+2],16) for i in (1,3,5)))))

    def master_drag(self,event):
        x,_=self.position(event)
        self.drag=("master",)
        self.app.master.set(round(max(0,min(100,(x-1194)*100/252))))

    def fader_drag(self,event,name,channel):
        _,y=self.position(event)
        self.drag=("fader",name,channel)
        if channel in self.app.patch.levels.get(name,{}):
            self.app.transition=self.app.hold_started=None
            value=round(max(0,min(255,(760-y)*255/117)))
            if channel in ("Pan","Tilt"):
                set_position(self.app.patch,[name],channel,value*257,self.app.movement_limits)
            else:
                self.app.patch.set_level([name],channel,value)
            self.app.refresh_programmer_widgets()

    def motion(self,event):
        if self.drag:
            kind,*args=self.drag
            if kind=="fader":
                self.fader_drag(event,*args)
            elif kind=="stage":
                self.move_stage_fixture(event,*args)
            elif kind=="master":
                self.master_drag(event)
            else:
                self.wheel_click(event)

    def move_stage_fixture(self,event,name):
        app=self.app
        if name not in app.patch.fixtures:
            return
        x,y=self.position(event)
        index=self.stage_page*QUALITY[self.quality][0]
        index+=next((i for i,item in enumerate(self.fixture_hits) if item[0]==name),0)
        old_x,depth=fixture_position(app,app.patch.fixtures[name],index,len(app.patch.fixtures))
        clamp=lambda value:max(0,min(1,value))
        if self.view=="Top":
            px,depth=clamp((x-344)/625),clamp((y-147)/337)
        else:
            height,yaw,kind=app.mounts.get(name,(app.stage_dims[2]*.92,0,"Truss"))
            if self.view=="2D":
                px=clamp((x-344)/625)
                height=clamp((448-y)/281)*app.stage_dims[2]
            else:
                px=clamp(.5+(x-658)/(625*(1-.24*depth)))
                height=clamp((447-depth*44-y)/(285-depth*55))*app.stage_dims[2]
            app.mounts[name]=mounting(height,yaw,kind,app.stage_dims[2])
        app.positions[name]=(px,depth)
        self.beam_key=None

    def release(self,event=None):
        self.drag=None
        if self.flash_slot is not None:
            self.app.flashes.discard(self.flash_slot)
            self.flash_slot=None

    def solo(self,name):
        patch=self.app.patch
        if self.solos:
            for key,level in self.solos.items():
                if key in patch.fixtures:
                    patch.set_level([key],"Dimmer",level)
            self.solos.clear()
        else:
            self.app.transition=self.app.hold_started=None
            for key in patch.fixtures:
                if key!=name:
                    self.solos[key]=patch.levels[key]["Dimmer"]
                    patch.set_level([key],"Dimmer",0)
        self.app.refresh_programmer_widgets()

    def effect(self,pattern):
        self.app.preview_effect_name=None
        self.app.effect_start=time.monotonic()
        self.app.pattern.set(pattern)

    def effect_card(self,name,pattern):
        if pattern:
            self.effect(pattern)
        elif name=="Strobe":
            self.strobe()
        elif name=="Pixel Map":
            from advanced_preview import open_pixel_map
            open_pixel_map(self.app)
        else:
            previous=self.app.preview_effect_name
            self.effect("Static")
            self.app.preview_effect_name=None if previous==name else name

    def strobe(self):
        self.app.animate_strobe.set(not self.app.animate_strobe.get())

    def fade(self):
        value=simpledialog.askfloat("Cue fade","Fade in seconds",parent=self.app.r,minvalue=0,maxvalue=60)
        if value is not None:
            self.app.fade_seconds.set(value)

    def blackout(self):
        if self.app.armed:
            self.app.blackout()
        if self.app.armed or self.app.bench_connected or not self.app.patch.blackout:
            self.app.set_black(True)
        else:
            self.app.set_black(False)
        self.refresh()

    def go(self):
        if self.app.cue_stack:
            self.app.timeline_go()
        else:
            keys=sorted(self.app.cues)
            if keys:
                try:
                    index=(keys.index(self.app.active_cue)+1)%len(keys)
                except ValueError:
                    index=0
                self.app.go_cue(keys[index])

    def stop(self):
        self.app.timeline_stop()
        self.app.dynamic_playback=None
        self.app.transition=self.app.hold_started=None
        self.app.flashes.clear()
        self.effect("Static")

    def flash(self):
        if self.app.active_cue is not None:
            key=self.app.active_cue
            self.app.flashes.add(key)
            self.flash_slot=key
            self.after(160,self.release)

    def state(self):
        app=self.app
        fixtures=list(app.patch.fixtures.values())
        profiles=tuple((f.name,f.group,f.universe,f.footprint) for f in fixtures)
        levels=tuple(tuple(app.patch.levels[f.name].items()) for f in fixtures[:12])
        selected=frozenset(app.programmer_targets()) if app.programmer_selected.get() else None
        return (profiles,levels,tuple(app.cues),tuple(app.cue_names.items()),
                tuple(app.cue_stack),app.active_cue,app.master.get(),app.patch.blackout,app.armed,
                app.bench_connected,getattr(app,"installation_active",False),app.pattern.get(),app.fade_seconds.get(),app.fade_out_seconds.get(),
                selected)

    def tick(self):
        now=time.monotonic()
        if self.winfo_ismapped():
            if self.compact_bar.winfo_ismapped() and self.compact_status.get()!=self.output_caption():
                self.compact_status.set(self.output_caption())
            if not self.full and now-self.last_control_draw>=.10:
                self.refresh()
                self.last_control_draw=now
            if self.quality!="Off":
                fps=QUALITY[self.quality][1]
                if self.quality=="Realistic":
                    if len(self.app.patch.fixtures)>128:
                        fps=16
                    elif self.scale_factor>=1:
                        fps=26
                if now>=self.next_stage_draw:
                    self.render_beams()
                    interval=max(1/fps,self.render_cost*2)
                    # Carry ordinary timer overshoot without trying to catch up
                    # after a stall or a hidden workspace.
                    self.next_stage_draw=max(now+interval/2,self.next_stage_draw+interval)
                delay=max(1,math.ceil(1000*(self.next_stage_draw-time.monotonic())))
                self.after(min(100,delay),self.tick)
                return
        self.after(100,self.tick)

    def refresh(self):
        key=self.state()
        if self.winfo_width()<5:
            return
        clocks=(time.strftime("%I:%M %p").lstrip("0"),time.strftime("%a, %b %d, %Y"),
                time.strftime("%H:%M:%S",time.gmtime(time.monotonic()-self.started)))
        if key==self.last_key:
            for item,value,previous in zip(self.clock_items,clocks,self.clock_values):
                if value!=previous:
                    self.itemconfigure(item,text=value)
            self.clock_values=clocks
            return
        self.last_key=key
        self.delete("dynamic")
        app=self.app
        fixtures=list(app.patch.fixtures.values())
        state=self.output_caption()
        if getattr(app,"installation_active",False):
            state="INSTALLATION"
        self.box(1207,13,115,44,"#071017","#213442",6,"dynamic")
        self.ellipse(1225,26,16,16,"#ffb429" if app.armed or app.bench_connected else "#6685a2",tag="dynamic")
        self.label(1250,28,state,12,"#bfd4e7",bold=True,tag="dynamic")
        clock=self.label(1515,13,clocks[0],18,"#a7bbd3","ne",tag="dynamic")
        date=self.label(1515,41,clocks[1],12,"#a7bbd3","ne",tag="dynamic")
        cues=sorted(app.cues)
        for i in range(6):
            y=122+i*66
            cue=cues[i] if i<len(cues) else None
            col=self.ACCENTS[i]
            background=self.box(16,y,259,61,"#09121b",col,5,"dynamic")
            thumb=self.box(17,y+1,70,59,"#070d18","",4,"dynamic")
            percent=max(p for p in (0,60,75,90,100) if p<=self.scale_factor*100+.01)
            artwork=[]
            if cue and percent:
                index={"Praise":0,"Worship":1,"Sermon":2,"Prayer":3,"Choir":4,"Offering":5}.get(
                    app.cue_names.get(cue),i) if app.patch.simulation_only else i
                cache_key=index,percent
                if cache_key not in self.scene_images:
                    directory=Path(__file__).with_name("reference_artwork")
                    self.scene_images[cache_key]=tk.PhotoImage(master=self,
                        file=str(directory/f"scene-{index}-{percent}.png"))
                artwork.append(self.create_image(*self.coords_scaled(18,y+2),anchor="nw",
                                                 image=self.scene_images[cache_key],tags="dynamic"))
            demo_shortcut=not fixtures and not cues and i==0
            title=app.cue_names.get(cue,f"Cue {cue[0]} / {cue[1]+1}") if cue else (
                "Virtual church demo" if demo_shortcut else "Empty scene")
            labels=(self.label(102,y+14,title[:22],15,bold=True,tag="dynamic"),
                    self.label(102,y+38,"Recall cue" if cue else "Open simulation" if demo_shortcut else "Add in Scenes",
                               11,"#acbed2",tag="dynamic"))
            for item in (background,thumb,*artwork,*labels):
                self.tag_bind(item,"<Button-1>",lambda _,c=cue,d=demo_shortcut:
                              app.go_cue(c) if c else app.open_church_demo() if d else self.show_workspace("Scenes and Cues"))
        universes={}
        groups={}
        for f in fixtures:
            universes[f.universe]=universes.get(f.universe,0)+f.footprint
            groups[f.group]=groups.get(f.group,0)+1
        for i in range(4):
            y=122+i*69
            number,used=list(sorted(universes.items()))[i] if i<len(universes) else (None,0)
            self.box(1042,y,229,64,"#071017","",4,"dynamic")
            self.label(1055,y+8,f"Universe {number}" if number is not None else "Unpatched universe",13,tag="dynamic")
            self.box(1055,y+31,162,13,"#1b2a36","",2,"dynamic")
            if used:
                self.box(1055,y+31,162*used/512,13,("#00a8ef","#1ce999","#ffba22","#00a8ef")[i],"",2,"dynamic")
            self.label(1256,y+29,f"{round(100*used/512)}%" if used else "—",12,"#c5eaff","ne",tag="dynamic")
            self.label(1055,y+49,f"{used} / 512 patched",10,"#aebed1",tag="dynamic")
        for i,(caption,value) in enumerate((("Output",state),("Patched slots",str(sum(universes.values()))),
                   ("Latency","—"),("Session Time",clocks[2]))):
            y=408+i*26
            self.box(1042,y,229,26,"#071017","#172430",4,"dynamic")
            self.label(1055,y+6,caption,11,tag="dynamic")
            value_item=self.label(1256,y+6,value,11,"#c3eaff","ne",tag="dynamic")
        self.clock_items=(clock,date,value_item)
        self.clock_values=clocks
        for i in range(6):
            y=122+i*64
            group,count=list(groups.items())[i] if i<len(groups) else (None,0)
            b=self.box(1298,y,221,59,"#080e16","#1b2531",4,"dynamic")
            icon=self.label(1314,y+13,("◉","◈","✺","▦","◎","⠿")[i],25,tag="dynamic")
            name=self.label(1365,y+12,(group or "No group")[:19],13,tag="dynamic")
            info=self.label(1365,y+34,"Patched fixtures" if group else "Open Patch Manager",10,"#a6b8cc",tag="dynamic")
            total=self.label(1503,y+24,str(count),11,"#d7e7fa","ne",tag="dynamic")
            for item in (b,icon,name,info,total):
                self.tag_bind(item,"<Button-1>",lambda _,g=group:self.open_group(g))
        self.draw_faders(fixtures)
        self.draw_cues()
        end=1194+252*app.master.get()/100
        if end>1194:
            bar=self.box(1194,798,end-1194,6,"#01aaff","",3,"dynamic")
            self.tag_bind(bar,"<Button-1>",self.master_drag)
        thumb=self.ellipse(end-8,793,17,17,"#00b3ff",tag="dynamic")
        self.tag_bind(thumb,"<Button-1>",self.master_drag)
        self.label(1501,791,f"{app.master.get()}%",13,"#e4f4ff","ne",tag="dynamic")
        x,y=self.picked_color
        marker=self.ellipse(x-7,y-7,14,14,"","#ffffff",tag="dynamic")
        self.tag_bind(marker,"<Button-1>",self.wheel_click)
        if app.patch.blackout:
            active=self.label(1095,909,"ACTIVE",9,"#ffbe59","center",tag="dynamic")
            self.tag_bind(active,"<Button-1>",lambda _:self.blackout())

    def open_group(self,group):
        if group:
            self.app.fixture_pool.group(group)
            self.show_workspace("Enterprise programmer")
        else:
            self.show_workspace("Patch Manager")

    def draw_faders(self,fixtures):
        selected_names=set(self.app.programmer_targets()) if self.app.programmer_selected.get() else set()
        for i in range(12):
            x=17+i*94.5
            self.box(x,580,93,226,"#070e15","#1a2836",4,"dynamic")
            f=fixtures[i] if i<len(fixtures) else None
            channels=self.ATTRIBUTES[self.attribute]
            preferred=self.axis_choices.get(self.attribute)
            if preferred:
                channels=(preferred,)
            channel=next((c for c in channels if f and c in f.channels),None)
            level=self.app.patch.levels[f.name][channel] if channel else 0
            selected=f and f.name in selected_names
            title=self.label(x+46,592,f.name[:14] if f else "—",11,"#53d5ff" if selected else "#e6f0fe","n",True,"dynamic")
            if f:
                self.tag_bind(title,"<Button-1>",lambda _,f=f:self.app.choose_programmer_fixture(f.name))
            self.label(x+46,612,f"{round(level*100/255)}%" if channel else "—",11,"#cdddee","n",tag="dynamic")
            parts=[self.box(x+27,634,38,132,"#172433","",5,"dynamic")]
            cap_y=752-level*111/255
            hue=("#0de4ff","#22ef99","#ffe173","#d890ff")[0 if i<4 else 1 if i<7 else 2 if i<9 else 3]
            if level:
                for width,paint in ((23,"#143052"),(13,"#1d5270"),(7,hue)):
                    parts.append(self.box(x+46-width/2,cap_y,width,760-cap_y,paint,"",3,"dynamic"))
            parts.append(self.box(x+30,cap_y-7,33,16,"#9fafc7","#dceaff",4,"dynamic"))
            if channel:
                for part in parts:
                    self.tag_bind(part,"<Button-1>",lambda event,n=f.name,c=channel:self.fader_drag(event,n,c))
            self.button(x+17,773,58,24,"Solo",lambda f=f:self.solo(f.name) if f else None,tag="dynamic")

    def draw_cues(self):
        app=self.app
        x_positions=(28,64,221,315,393,491,594)
        for x,text in zip(x_positions,("#","Cue Name","Fade In","Hold","Fade Out","Delay","Actions")):
            self.label(x,860,text,10,"#aebdd0",tag="dynamic")
        entries=app.cue_stack or [(a,b,0) for a,b in sorted(app.cues)]
        for i in range(5):
            y=879+i*24
            cue=tuple(entries[i][:2]) if i<len(entries) else None
            back=self.box(17,y,646,24,"#0757a3" if cue and cue==app.active_cue else "#080f17","#172634",2,"dynamic")
            values=(str(i+1),app.cue_names.get(cue,f"Cue {cue[0]} / {cue[1]+1}"),
                    f"{app.fade_seconds.get():.1f}s","∞",f"{app.fade_out_seconds.get():.1f}s",
                    f"{entries[i][2]:.1f}s","•••") if cue else (str(i+1),"—","—","—","—","—","")
            items=[self.label(x,y+4,value,11,tag="dynamic") for x,value in zip(x_positions,values)]
            for item in (back,*items[:-1]):
                if cue:
                    self.tag_bind(item,"<Button-1>",lambda _,c=cue:app.go_cue(c))
            self.tag_bind(items[-1],"<Button-1>",lambda _:self.show_workspace("Scenes and Cues"))

    def render_beams(self):
        started=time.monotonic()
        rendered=render(self,started)
        if rendered:
            self.render_cost=.8*self.render_cost+.2*(time.monotonic()-started)
        return rendered
