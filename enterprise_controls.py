"""Interactive controls for the Tk Enterprise programmer and playback deck."""
import math
import re
import tkinter as tk
import ui_kit
from widget_updates import LightSwatch
import tkinter.font as tkfont
from tkinter import ttk

from enterprise_theme import ACCENT, CONTROL, PANEL, SUBTLE, TEXT

WELL = "#0d151f"
RING = "#30485f"
CATEGORIES = {
    "Dimmer": ("Dimmer", "Shutter", "Strobe"),
    "Position": ("Pan", "Tilt", "Dimmer", "Zoom"),
    "Color": ("Red", "Green", "Blue", "White", "Amber", "UV", "ColorWheel"),
    "Gobo": ("Gobo", "GoboRotation", "Prism"),
    "Beam": ("Zoom", "Iris", "Frost", "Shutter"),
    "Focus": ("Focus", "Zoom", "Iris"),
}
ALL_KNOBS = frozenset(name for names in CATEGORIES.values() for name in names)


def fixture_pixels_colour(name):
    import fixture_pixels
    return fixture_pixels.is_colour(name)


COLOR_SWATCHES = ("#f1f4fb", "#fb6969", "#f8bf53", "#5ed39e", "#5189e8", "#ac87ee")


def channel_max(name):
    return 65535 if name in ("Pan", "Tilt") else 255


def read_attribute(values, name):
    coarse = values.get(name)
    if coarse is None or name not in ("Pan", "Tilt"):
        return coarse
    fine = values.get(name + "Fine")
    return coarse * 257 if fine is None else coarse * 256 + fine


def tile_name(name, limit=11):
    """A fixture name that fits a pool tile and still tells heads apart: a long profile-style name
    ("Mini 7x40W RGBW 4in1 Bee Eye LED Moving Head Light LM074 3") keeps its start and its number
    ("Mini 7x…3"), so eight heads are no longer eight identical "Mini 7x40W" tiles."""
    if len(name) <= limit:
        return name
    match = re.search(r"(\d+)\s*$", name)
    suffix = match.group(1) if match else ""
    if not suffix or len(suffix) > limit - 4:
        return name[:limit - 1] + "…"
    return name[:limit - len(suffix) - 1].rstrip() + "…" + suffix


class FixturePool(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.page = 0
        self.signature = None
        self.buttons = {}
        self.groups = ttk.Frame(self)
        self.groups.pack(fill="x", pady=(2, 4))
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 3))
        ttk.Button(bar, text="‹", style="Compact.TButton", command=lambda:self.step(-1)).pack(side="left")
        self.caption = ttk.Label(bar, style="Muted.TLabel")
        self.caption.pack(side="left", fill="x", expand=True)
        ttk.Button(bar, text="›", style="Compact.TButton", command=lambda:self.step(1)).pack(side="right")
        self.tiles = ttk.Frame(self)
        self.tiles.pack(fill="x")
        self.tiles.bind("<Configure>",lambda _:self.refresh(),add="+")
        for column in range(4):
            self.tiles.columnconfigure(column, weight=1, uniform="tile")

    def group_width(self, columns):
        """Pixels for the words on a group button, 0 while the pane has no size yet."""
        width = self.winfo_width()
        return max(0, width // columns - 4 - self._font(self, "Compact.TButton").measure("0000")) if width > 1 else 0

    def group_places(self, groups):
        """(columns, buttons at a time): two columns when every name fits in half the pane, else one."""
        font, half = self._font(self, "Compact.TButton"), self.group_width(2)
        return (2, 8) if not half or all(font.measure(name) <= half for name in groups) else (1, 7)

    def fit_group(self, name, columns):
        """The whole name; a longer one than the pane keeps its start and its end."""
        room = self.group_width(columns)
        font = self._font(self, "Compact.TButton")
        if not room or font.measure(name) <= room:
            return name
        keep = len(name) - 1
        while keep > 6 and font.measure(name[:keep - keep // 2] + "…" + name[-(keep // 2):]) > room:
            keep -= 1
        return name[:keep - keep // 2].rstrip() + "…" + name[-(keep // 2):].lstrip()

    def more_groups(self):
        self.group_page = getattr(self, "group_page", 0) + 1
        self.signature = None
        self.refresh()

    @staticmethod
    def _font(widget, style):
        name = ttk.Style(widget).lookup(style, "font") or "TkDefaultFont"
        try:
            return tkfont.nametofont(name)
        except tk.TclError:
            return tkfont.Font(root=widget, font=name)

    def columns_for(self, fixtures):
        """As many tile columns as fit with every name and address readable (1-6)."""
        width = self.tiles.winfo_width()
        if width <= 1:
            return 2
        font = self._font(self, "Tile.TButton")
        lines = [tile_name(f.name) for f in fixtures] + ["000.000"]
        need = max(font.measure(line) for line in lines) + font.measure("00") + 2
        return max(1, min(6, width // max(1, need)))

    def fit_caption(self, text, short):
        width = self.caption.winfo_width()
        if width <= 1:
            return text
        font = self._font(self, "Muted.TLabel")
        return text if font.measure(text) + 4 <= width else short

    def step(self, delta):
        self.page = max(0, self.page + delta)
        self.refresh()

    def group(self, name):
        self.page = 0
        self.app.programmer_selected.set(False)
        self.app.target.set(name)
        self.refresh()

    def choose(self, name, toggle=False):
        self.app.choose_programmer_fixture(name, toggle)
        self.refresh()

    def refresh(self):
        app = self.app
        group = app.target.get()
        groups = tuple(app.groups.cget("values"))
        key = (groups, group, app.programmer_selected.get(), self.winfo_width(), getattr(self, "group_page", 0))
        if key != getattr(self, "group_key", None):
            # The buttons ask for no width of their own (width=1) and take what the pane gives: they can never widen the pane, whose
            # new width would then change the buttons again, for ever.
            for child in self.groups.winfo_children():
                child.destroy()
            columns, places = self.group_places(groups)
            pages = 1 if len(groups) <= places else -(-len(groups) // (places - 1))
            rows = places if pages == 1 else places - 1       # the last place turns the page when there are more
            self.group_page = getattr(self, "group_page", 0) % pages
            shown = groups[self.group_page * rows:(self.group_page + 1) * rows]
            for column in range(2):
                self.groups.columnconfigure(column, weight=int(column < columns), uniform="group" if column < columns else "")
            for i, value in enumerate(shown):
                style = "Active.Compact.TButton" if value == group and not app.programmer_selected.get() else "Compact.TButton"
                button = ttk.Button(self.groups, text=self.fit_group(value, columns), width=1, style=style, command=lambda g=value:self.group(g))
                button.grid(row=i//columns,column=i%columns,sticky="ew",padx=2,pady=2)
            if pages > 1:
                more = ttk.Button(self.groups, text=f"More ({len(groups) - 1})", width=1, style="Compact.TButton", command=self.more_groups)
                more.grid(row=len(shown)//columns, column=len(shown)%columns, sticky="ew", padx=2, pady=2)
            self.group_key = key[:4] + (self.group_page,)
        viewport=self.master.master
        size=32 if viewport.winfo_height()>=350 else 16
        group_filter="" if group=="All" else group
        count, fixtures = app.patch.search(group=group_filter,page=self.page,size=size)
        pages = max(1,(count+size-1)//size)
        if self.page>=pages:
            self.page=pages-1
            count, fixtures=app.patch.search(group=group_filter,page=self.page,size=size)
        chosen = set(app.programmer_targets()) if app.programmer_selected.get() else set()
        columns=self.columns_for(fixtures)
        fixture_key=(columns,tuple((fixture.name,fixture.universe,fixture.address) for fixture in fixtures))
        structure_changed=not self.signature or fixture_key!=self.signature[3]
        if structure_changed:
            for child in self.tiles.winfo_children():
                child.destroy()
            self.buttons.clear()
            for column in range(6):
                self.tiles.columnconfigure(column,weight=int(column<columns),
                                           uniform="tile" if column<columns else "")
            for index, fixture in enumerate(fixtures):
                button=ttk.Button(self.tiles,text=f"{tile_name(fixture.name)}\n{fixture.universe:03}.{fixture.address:03}",
                                  width=6,style="Tile.TButton",command=lambda name=fixture.name:self.choose(name))
                button.bind("<Control-Button-1>",lambda _,name=fixture.name:(self.choose(name,True),"break")[1])
                button.grid(row=index//columns,column=index%columns,padx=2,pady=2,sticky="ew")
                self.buttons[fixture.name]=button
        # Figma 88:1426: several selected fixtures with different values show "Mixed"
        levels=[app.patch.levels.get(name,{}) for name in chosen]
        mixed=len(levels)>1 and any(values!=levels[0] for values in levels[1:])
        if structure_changed or not self.signature or (chosen,mixed)!=self.signature[4:]:
            by_name={fixture.name:fixture for fixture in fixtures}
            for name,button in self.buttons.items():
                fixture=by_name[name]
                state="Mixed" if mixed and name in chosen else f"{fixture.universe:03}.{fixture.address:03}"
                button.configure(style="Mixed.Tile.TButton" if state=="Mixed" else
                                 "Selected.Tile.TButton" if name in chosen else "Tile.TButton",
                                 text=f"{tile_name(name)}\n{state}")
        text=f"{len(chosen)} selected  ·  {self.page+1}/{pages}" if chosen else f"{count} fixtures  ·  {self.page+1}/{pages}"
        text=self.fit_caption(text,f"{len(chosen) if chosen else count} · {self.page+1}/{pages}")
        if text!=self.caption.cget("text"):
            self.caption.configure(text=text)
        heading_key=(group,count,frozenset(chosen))
        if heading_key!=getattr(self,"_heading_key",None):
            self._heading_key=heading_key
            held=sum(len(v) for v in (getattr(app,"manual_overrides",{}) or {}).values())
            who=(f"{len(chosen)} fixture{'s' if len(chosen)!=1 else ''} selected" if chosen
                 else f"Group {group} · {count} fixture{'s' if count!=1 else ''}")
            if hasattr(app,"programmer_message"):
                app.programmer_message(text=who+(f" · {held} change{'s' if held!=1 else ''} held in programmer" if held else ""))
        self.signature=(groups,group,app.programmer_selected.get(),fixture_key,chosen,mixed)


class Dial(tk.Canvas):
    def __init__(self,parent,name,commit):
        super().__init__(parent,width=60,height=112,background=PANEL,
                         highlightthickness=1,highlightbackground=PANEL,highlightcolor=ACCENT,takefocus=True)
        self.name,self.commit=name,commit
        self.high=channel_max(name)
        self.value=None
        self.pending=None
        self.bind("<Configure>",lambda _:self.paint())
        self.bind("<Button-1>",self.pointer)
        self.bind("<B1-Motion>",self.pointer)
        self.bind("<ButtonRelease-1>",self.release)
        for key,direction in (("Left",-1),("Down",-1),("Right",1),("Up",1)):
            self.bind(f"<{key}>",lambda _,direction=direction:self.nudge(direction))
        self.bind("<Home>",lambda _:self.commit(self.name,0) if self.value is not None else None)
        self.bind("<End>",lambda _:self.commit(self.name,self.high) if self.value is not None else None)

    def update_value(self,value):
        if self.value!=value:
            self.value=value
            self.paint()

    def pointer(self,event):
        if self.value is None:
            return
        self.focus_set()
        cx,cy,_radius=self.face()
        angle=math.degrees(math.atan2(event.x-cx,cy-event.y))%360
        self.pending=round(angle/360*self.high)
        self.paint()

    def release(self,_):
        if self.pending is not None:
            value,self.pending=self.pending,None
            self.commit(self.name,value)

    def nudge(self,direction):
        if self.value is not None:
            self.commit(self.name,min(self.high,max(0,self.value+direction)))
        return "break"

    def face(self):
        """Centre and radius of the ring: as large as the column allows, 60 px across at most (100 %)."""
        import design_system as ds
        radius=max(14,min(ds.px(28),(self.winfo_width()-10)/2))
        return self.winfo_width()/2,radius+5,radius

    def paint(self):
        self.delete("all")
        cx,cy,radius=self.face()
        value=self.pending if self.pending is not None else self.value
        box=(cx-radius,cy-radius,cx+radius,cy+radius)
        self.create_oval(*box,outline=RING,width=6)
        if value is not None:
            turn=value/self.high
            if turn>0:
                self.create_arc(*box,start=90,extent=-min(359.9,turn*360),style="arc",outline=ACCENT,width=6)
            angle=turn*math.tau
            self.create_line(cx+math.sin(angle)*radius*.35,cy-math.cos(angle)*radius*.35,
                             cx+math.sin(angle)*(radius-6),cy-math.cos(angle)*(radius-6),fill=TEXT,width=3,capstyle="round")
        # Percent for every attribute, as in Figma 85:1348 ("Pan 50%"); Exact DMX values gives raw numbers.
        label="—" if value is None else f"{round(value/self.high*100)}%"
        import tkinter.font as tkfont
        name_font,value_font=("Segoe UI",9),("Segoe UI",11,"bold")
        import design_system as ds
        line=tkfont.Font(root=self,font=ds.SYSTEM.legacy_font(name_font)).metrics("linespace")
        small=tkfont.Font(root=self,font=ds.SYSTEM.legacy_font(value_font)).metrics("linespace")
        top=cy+radius+5
        self.create_text(cx,top,text=self.name,fill=SUBTLE,font=name_font,anchor="n")
        self.create_text(cx,top+line,text=label,fill=TEXT,font=value_font,anchor="n")
        needed=int(top+line+small+2)
        if int(self.cget("height"))<needed:            # large text sizes: grow, never overlap or clip
            self.configure(height=needed)


class AttributePanel(ttk.Frame):
    def __init__(self,parent,app):
        super().__init__(parent)
        self.app=app
        self.controls={}
        self.category="Position"
        self.xy=tk.Canvas(self,height=150,background=WELL,highlightthickness=1,highlightbackground=RING)
        selectors=ttk.Frame(self)
        selectors.pack(fill="x",pady=(0,4))
        for index,category in enumerate(CATEGORIES):
            button=ttk.Button(selectors,text=category,style="Compact.TButton",
                              command=lambda key=category:self.select_category(key))
            button.grid(row=index//3,column=index%3,sticky="ew",padx=3,pady=3)
            selectors.columnconfigure(index%3,weight=1,uniform="attribute")
            self.controls[category]=button
        self.xy.pack(fill="x",pady=2)
        self.xy.bind("<Configure>",lambda _:self.draw_pad())
        self.xy.bind("<Button-1>",self.preview_pointer)
        self.xy.bind("<B1-Motion>",self.preview_pointer)
        self.xy.bind("<ButtonRelease-1>",self.commit_pointer)
        column=getattr(parent,"master",None)
        if isinstance(column,tk.Canvas):
            def fit_pad(event):
                # The column's height comes from the window, never from the pad, so this settles at once.
                import design_system as ds
                room=event.height/ds.SYSTEM.scale
                height=ds.px(96 if room<400 else 130 if room<500 else 170)
                if int(self.xy.cget("height"))!=height:
                    self.xy.configure(height=height)
            column.bind("<Configure>",fit_pad,add="+")
        self.positions=(None,None)
        self.pending=None
        self.dials=ttk.Frame(self)
        self.dials.pack(fill="x",pady=(2,0))
        self.knobs={}
        colors=ttk.Frame(self)
        colors.pack(fill="x",pady=(3,4))
        for index,color in enumerate(COLOR_SWATCHES):
            swatch=LightSwatch(colors,color,lambda rgb=color:self.color(rgb),width=2,height=2,
                               highlightthickness=2,highlightbackground=PANEL,highlightcolor=ACCENT)
            swatch.grid(row=0,column=index,padx=2,sticky="ew")
            colors.columnconfigure(index,weight=1,uniform="swatch")
        self.readout=ttk.Label(self,style="Muted.TLabel")
        self.readout.pack(anchor="w")
        self.select_category(self.category)

    def targets(self):
        """The lights the knobs are for."""
        return tuple(self.app.programmer_targets()) if hasattr(self.app,"programmer_selected") else ()

    def offered(self,category):
        """The knobs of a category, from what the selected lights can do: a new kind of light brings its own, and a knob that would do
        nothing is not there. Without any light: the usual ones."""
        patch,targets=self.app.patch,self.targets()
        if not targets:
            return CATEGORIES[category]
        fixtures=[patch.fixtures[n] for n in targets if n in patch.fixtures]
        if getattr(self,"_known",(None,))[0]!=fixtures:             # the same objects compare at once
            from installation_output import transmittable
            import fixture_pixels
            maps={tuple(f.channels.items()):f.channels for f in fixtures}
            can=set()
            for channels in maps.values():
                can.update(n for n in channels if channels[n]==0 or transmittable(n,channels) or n in ALL_KNOBS)
            self._known=(fixtures,{n for n in can if not fixture_pixels.PIXEL.match(n)})
        can=self._known[1]
        names=[n for n in CATEGORIES[category] if n in can]
        if category=="Color":
            import fixture_pixels
            names+=sorted(n for n in can if fixture_pixels.is_colour(n) and n not in names)
        elif category=="Beam":                                      # driven, and in no other category
            names+=sorted(n for n in can if n not in ALL_KNOBS and not fixture_pixels_colour(n) and not n.endswith("Fine"))
        return tuple(names)

    def select_category(self,category):
        self.category=category
        for name,button in self.controls.items():
            button.configure(style="Active.Compact.TButton" if name==category else "Compact.TButton")
        for child in self.dials.winfo_children():
            child.destroy()
        self.knobs.clear()
        names=self.offered(category)
        self.shown=(category,names)
        if not names:
            words="lights in this show" if not self.targets() else "selected lights"
            ttk.Label(self.dials,style="Muted.TLabel",text=f"None of the {words} has {category.lower()} functions.",wraplength=240,justify="left").grid(row=0,column=0,columnspan=4,sticky="w")
        for index,name in enumerate(names):
            dial=Dial(self.dials,name,lambda key,value:self.app.program_attributes({key:value}))
            self.knobs[name]=dial
            dial.grid(row=index//4,column=index%4,sticky="ew",padx=1,pady=(0,4))
            self.dials.columnconfigure(index%4,weight=1,uniform="dial")
        self.refresh()

    def refresh(self):
        if not hasattr(self.app,"programmer_selected"):
            return
        if getattr(self,"shown",None)!=(self.category,self.offered(self.category)):
            return self.select_category(self.category)              # other lights, other knobs; it comes back here
        app=self.app
        names=app.programmer_targets()
        primary=app.patch.levels[names[0]] if len(names)==1 else {}
        def selected_value(name):
            if primary:
                return read_attribute(primary,name)
            for fixture in names:
                value=read_attribute(app.patch.levels[fixture],name)
                if value is not None:
                    return value
            return None
        positions=(selected_value("Pan"),selected_value("Tilt"))
        if positions!=self.positions:
            self.positions=positions
            self.draw_pad()
        for name,dial in self.knobs.items():
            dial.update_value(selected_value(name))
        text=f"First of {len(names)} targets · 16-bit position" if len(names)>1 else (
            "Selected fixture · 16-bit position" if names else "No target fixture")
        if text!=self.readout.cget("text"):
            self.readout.configure(text=text)

    def preview_pointer(self,event):
        if None in self.positions:
            return
        w,h=max(1,self.xy.winfo_width()-16),max(1,self.xy.winfo_height()-16)
        self.pending=tuple(round(65535*min(1,max(0,fraction))) for fraction in
                           ((event.x-8)/w,1-(event.y-8)/h))
        self.draw_pad()

    def commit_pointer(self,_):
        if self.pending is not None:
            (pan,tilt),self.pending=self.pending,None
            self.app.program_attributes({"Pan":pan,"Tilt":tilt})
            self.draw_pad()

    def draw_pad(self):
        c=self.xy
        w,h=c.winfo_width(),c.winfo_height()
        c.delete("all")
        for part in (1,2,3):
            colour=RING if part==2 else "#1d2d3f"
            c.create_line(8,8+(h-16)*part/4,w-8,8+(h-16)*part/4,fill=colour)
            c.create_line(8+(w-16)*part/4,8,8+(w-16)*part/4,h-8,fill=colour)
        pan,tilt=self.pending if self.pending is not None else self.positions
        if pan is not None and tilt is not None:
            x,y=8+pan/65535*(w-16),8+(1-tilt/65535)*(h-16)
            c.create_oval(x-13,y-13,x+13,y+13,outline=ACCENT,width=2)
            c.create_oval(x-6,y-6,x+6,y+6,fill=ACCENT,outline="")

    def color(self,rgb):
        values={key:int(rgb[i:i+2],16) for key,i in zip(("Red","Green","Blue"),(1,3,5))}
        self.app.program_attributes(values)


class Fader(tk.Canvas):
    def __init__(self,parent,variable,height):
        super().__init__(parent,height=height,width=40,background="#102131",takefocus=True,
                         highlightthickness=1,highlightbackground="#102131",highlightcolor=ACCENT)
        self.variable=variable
        self.edge=7
        self.bind("<Configure>",lambda _:self.paint())
        self.bind("<Button-1>",self.pointer)
        self.bind("<B1-Motion>",self.pointer)
        self.bind("<Home>",lambda _:self.set(0))
        self.bind("<End>",lambda _:self.set(100))
        for key,change in (("Up",1),("Down",-1),("Prior",10),("Next",-10)):
            self.bind(f"<{key}>",lambda _,change=change:self.set(self.variable.get()+change))
        variable.trace_add("write",lambda *_:self.paint())

    def set(self,value):
        self.variable.set(max(0,min(100,round(value))))

    def pointer(self,event):
        self.focus_set()
        self.set(100*(1-(event.y-self.edge)/max(1,self.winfo_height()-2*self.edge)))

    def paint(self):
        self.delete("all")
        import design_system as ds
        w,h=self.winfo_width(),self.winfo_height()
        x,tall=w/2,h>=ds.px(120)
        # A console fader: a slot with its scale and a wide cap with a finger line. Short strips get a lower cap.
        cap=ds.px(26 if tall else 16)/2
        half=max(10,min(ds.px(24 if tall else 17),w/2-3))
        edge=self.edge=round(cap+2)
        if h<=2*edge:
            return
        value=self.variable.get()
        y=h-edge-(h-2*edge)*value/100
        if tall and w>=ds.px(56):
            for mark in range(0,101,10):
                my=h-edge-(h-2*edge)*mark/100
                reach=ds.px(20 if mark%50==0 else 13)
                self.create_line(x-reach,my,x+reach,my,fill="#35536c" if mark%50==0 else "#263b4e")
        self.create_line(x,edge,x,h-edge,width=ds.px(6),fill="#0a141f",capstyle="round")
        if y<h-edge:
            self.create_line(x,y,x,h-edge,width=ds.px(6),fill=ACCENT,capstyle="round")
        on=value>0
        self.create_rectangle(x-half,y-cap,x+half,y+cap,fill="#dbe7f1" if on else "#8ba5bc",outline="#0a1119")
        self.create_rectangle(x-half,y+cap*.45,x+half,y+cap,fill="#a9bed5" if on else "#6b839b",outline="")
        self.create_line(x-half+3,y,x+half-3,y,width=ds.px(3),fill="#0b7f88" if on else "#24394a")


def build_bank(parent,app,on_rows=lambda rows:None):
    """Executors (review frame 87:1186): ten strips that share the page width, name on top, a tall
    fader, its level, then GO, FLASH and Store. No sideways scrolling at 1280 px."""
    faders,cards,numbers,keys=[],[],[],[]
    for index,variable in enumerate(app.live_vars):
        card=ttk.Frame(parent,style="Executor.TFrame",padding=(8,8))
        cards.append(card)
        number=ttk.Label(card,text=f"{index+1:02d}",style="ExecutorIndex.TLabel",anchor="center")
        number.pack(fill="x"); numbers.append((number,card))
        status=ttk.Label(card,text="Empty",style="Executor.TLabel",takefocus=True,anchor="center",
                         justify="center",width=1)
        status.pack(fill="x")
        status.bind("<Configure>",lambda e:e.widget.configure(wraplength=max(40,e.width-4)))
        status.bind("<Double-Button-1>",lambda _,i=index:app.rename_cue(i))
        status.bind("<Return>",lambda _,i=index:app.rename_cue(i))
        app.executor_labels[index].append(status)
        # The keys are packed from the bottom first, so on a short window the fader gives up height,
        # never GO, FLASH or Store.
        store=ttk.Button(card,text="Store",style="Compact.TButton",width=1,command=lambda i=index:app.store(i))
        store.pack(side="bottom",fill="x",pady=(6,0))
        flash=ttk.Button(card,text="FLASH",style="Compact.TButton",width=1)
        flash.pack(side="bottom",fill="x",pady=(6,0),ipady=3)
        for press,release in (("<ButtonPress-1>","<ButtonRelease-1>"),("<KeyPress-space>","<KeyRelease-space>")):
            flash.bind(press,lambda _,i=index:app.flash_on(i))
            flash.bind(release,lambda _:app.flashes.clear())
        flash.bind("<Leave>",lambda _:app.flashes.clear())
        go=ttk.Button(card,text="GO",style="Active.Compact.TButton",width=1,command=lambda i=index:app.go(i))
        go.pack(side="bottom",fill="x",pady=(4,0),ipady=5)
        keys.append((store,flash,go))
        percent=ttk.Label(card,text=f"{variable.get()}%",style="ExecutorValue.TLabel",anchor="center")
        percent.pack(side="bottom",fill="x",pady=(2,2))
        variable.trace_add("write",lambda *_,v=variable,label=percent:label.configure(text=f"{v.get()}%"))
        fader=Fader(card,variable,40)
        fader.configure(width=1)
        fader.pack(fill="both",expand=True,pady=(4,4))
        faders.append(fader)
    import responsive
    state={"rows":None,"short":None}

    def arrange(width):
        """Ten strips side by side; two rows of five where a strip would be narrower than its keys."""
        rows=1 if width>=800 else 2
        if rows==state["rows"]:
            return
        state["rows"]=rows
        across=len(cards)//rows
        for index,card in enumerate(cards):
            card.grid(row=index//across,column=index%across,sticky="nsew",padx=(0 if index%across==0 else 10,0),
                      pady=(0 if index<across else 10,0))
        for index in range(len(cards)):
            parent.columnconfigure(index,weight=1 if index<across else 0,uniform="executor" if index<across else "")
        parent.rowconfigure(0,weight=1,uniform="executor rows")
        parent.rowconfigure(1,weight=rows-1,uniform="executor rows" if rows>1 else "")
        on_rows(rows)
    responsive.on_room(parent,arrange)
    if state["rows"] is None:
        arrange(1000)

    def short(value):
        """A low window: the strip numbers and the keys' extra height go to the fader."""
        if value==state["short"]:
            return
        state["short"]=value
        for number,card in numbers:
            if value: number.pack_forget()
            else: number.pack(fill="x",before=card.pack_slaves()[0])
        for store,flash,go in keys:
            store.pack_configure(pady=(3 if value else 6,0))
            flash.pack_configure(pady=(3 if value else 6,0),ipady=0 if value else 3)
            go.pack_configure(ipady=0 if value else 5)
    parent.short=short
    return faders


def build_deck(parent,app,compact=False):
    faders=[]
    for index,variable in enumerate(app.live_vars):
        card=ttk.Frame(parent,style="Executor.TFrame",padding=(6,5))
        card.grid(row=0,column=index,sticky="nsew",padx=(0,8))
        parent.columnconfigure(index,weight=1,uniform="executor")
        if not compact:
            ttk.Label(card,text=f"{index+1:02d}",style="ExecutorIndex.TLabel").pack(anchor="w")
        # Compact (Programmer, Figma 85:1348): ten strips share the width; a long cue name wraps.
        narrow={"width":1} if compact else {}
        status=ttk.Label(card,text="Empty",style="Executor.TLabel",takefocus=True,**narrow)
        status.pack(anchor="w",fill="x" if compact else None)
        if compact:
            status.bind("<Configure>",lambda e:e.widget.configure(wraplength=max(30,e.width-2)))
        status.bind("<Double-Button-1>",lambda _,i=index:app.rename_cue(i))
        status.bind("<Return>",lambda _,i=index:app.rename_cue(i))
        app.executor_labels[index].append(status)
        ttk.Button(card,text="GO",style="Active.Compact.TButton",command=lambda i=index:app.go(i),**narrow).pack(fill="x",pady=2)
        fader=Fader(card,variable,56 if compact else 150)
        fader.pack()
        faders.append(fader)
        percent=ttk.Label(card,text=f"{variable.get()}%",style="ExecutorValue.TLabel")
        percent.pack()
        variable.trace_add("write",lambda *_,v=variable,label=percent:label.configure(text=f"{v.get()}%"))
        flash=ttk.Button(card,text="FLASH",style="Compact.TButton",**narrow)
        flash.pack(fill="x",pady=(1,0))
        for press,release in (("<ButtonPress-1>","<ButtonRelease-1>"),("<KeyPress-space>","<KeyRelease-space>")):
            flash.bind(press,lambda _,i=index:app.flash_on(i))
            flash.bind(release,lambda _:app.flashes.clear())
        flash.bind("<Leave>",lambda _:app.flashes.clear())
        ttk.Button(card,text="Store",style="Compact.TButton",command=lambda i=index:app.store(i),**narrow).pack(fill="x",pady=(1,0))
    if compact:
        def fit_words():
            """The ten strips share the width, but never get narrower than "FLASH" or the longest
            word of a cue name: a name wraps between words ("Worship" not "Worshi / p") and the
            strip scrolls sideways instead (1366x768 and smaller windows at 125 % and up)."""
            import tkinter.font as tkfont
            style=ttk.Style(parent)
            try:
                words=[]
                for card in parent.grid_slaves():
                    for child in card.pack_slaves():
                        if isinstance(child,ttk.Label) or (isinstance(child,ttk.Button) and child.cget("text")=="FLASH"):
                            font=tkfont.Font(root=parent,font=style.lookup(child.cget("style") or child.winfo_class(),"font")
                                             or "TkDefaultFont")
                            for word in str(child.cget("text")).split():
                                words.append(font.measure(word)+(28 if isinstance(child,ttk.Button) else 10))
                import design_system as ds
                # at 100 % the ten strips fit the Figma 1280 frame as drawn; larger text needs room
                need=max(words,default=0) if ds.SYSTEM.scale>1.05 else 0
                for index in range(len(app.live_vars)):
                    if int(parent.columnconfigure(index)["minsize"])!=need:
                        parent.columnconfigure(index,minsize=need)
            except tk.TclError:
                pass
        parent._fit_words=fit_words
        fit_words()
        import design_system as ds
        ds.SYSTEM.listeners.append(lambda kind: kind=="scale" and parent.winfo_exists() and fit_words())
    return faders


class OutputMonitor(ui_kit.Panel):
    def __init__(self,parent,app):
        super().__init__(parent,text="Cue stack / Output monitor")
        self.app=app
        self.last=None
        cue_list=ttk.Frame(self)
        cue_list.pack(fill="x")
        self.cues=ttk.Treeview(cue_list,columns=("cue","fade"),show="headings",height=3,style="Monitor.Treeview")
        self.cues.heading("cue",text="Cue")
        self.cues.heading("fade",text="In / Out")
        self.cues.column("cue",width=104,minwidth=45)
        self.cues.column("fade",width=75,minwidth=42)
        self.cues.pack(side="left",fill="x",expand=True)
        scroll=ttk.Scrollbar(cue_list,orient="vertical",command=self.cues.yview)
        scroll.pack(side="right",fill="y")
        self.cues.configure(yscrollcommand=scroll.set)
        self.cues.bind("<Double-1>",self.activate)
        self.cues.bind("<Return>",self.activate)
        self.bars=[]
        for _ in range(3):
            row=ttk.Frame(self)
            row.pack(fill="x",pady=1)
            label=ttk.Label(row,width=16,style="Muted.TLabel")
            label.pack(side="left")
            meter=ttk.Progressbar(row,maximum=512,style="Monitor.Horizontal.TProgressbar")
            meter.pack(side="left",fill="x",expand=True)
            self.bars.append((label,meter,row))
        self.status=ttk.Label(self,style="Status.TLabel")
        self.status.pack(anchor="w")

    def activate(self,_):
        selected=self.cues.selection()
        if selected:
            bank,slot=map(int,selected[0].split(":"))
            self.app.go_cue((bank,slot))

    def refresh(self):
        app=self.app
        try:
            bank=app.bank.get()
            fades=(app.fade_seconds.get(),app.fade_out_seconds.get())
        except tk.TclError:
            return
        keys=tuple((slot,app.cue_names.get((bank,slot),f"Executor {slot+1:02d}"))
                   for _,slot in sorted(key for key in app.cues if key[0]==bank))
        occupied={}
        for fixture in app.patch.fixtures.values():
            occupied[fixture.universe]=occupied.get(fixture.universe,0)+fixture.footprint
        universes=tuple(sorted(occupied.items()))
        status=("USB bench connected" if app.bench_connected else
                "Legacy output armed" if app.armed else "Output disarmed")
        preview="Blackout" if app.patch.blackout else "Preview"
        key=(bank,keys,fades,app.active_cue,universes,status,preview)
        if self.last==key:
            return
        if self.last is None or key[:4]!=self.last[:4]:
            retained=self.cues.selection()
            self.cues.delete(*self.cues.get_children())
            for slot,name in keys:
                item=f"{bank}:{slot}"
                self.cues.insert("","end",iid=item,values=(name,f"{fades[0]:g} / {fades[1]:g} s"),
                                 tags=("active",) if app.active_cue==(bank,slot) else ())
            self.cues.tag_configure("active",background="#245756")
            if retained and self.cues.exists(retained[0]):
                self.cues.selection_set(retained)
        shown=universes[:3]
        for index,(label,meter,row) in enumerate(self.bars):
            if index<len(shown):
                universe,slots=shown[index]
                label.configure(text=f"U{universe:03}  {slots}/512")
                meter.configure(value=slots)
            else:
                label.configure(text="—")
                meter.configure(value=0)
            # Only patched universes take a line (always one), so the card is no taller than it needs to be.
            if index and index>=len(shown):
                row.pack_forget()
            elif not row.winfo_manager():
                row.pack(fill="x",pady=1,before=self.status)
        more=f"  ·  +{len(universes)-3} universes" if len(universes)>3 else ""
        self.status.configure(text=f"{status}  ·  {preview}{more}")
        self.last=key
