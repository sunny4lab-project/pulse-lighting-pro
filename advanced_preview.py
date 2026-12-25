"""Disarmed programming tools for fixture-cell pixels, paths and favorite looks."""
import math
from pathlib import Path
import time
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from fixture_attributes import set_attributes
from dynamic_cues import PIXEL_EFFECTS
import pixel_engine
from light_colour import LightColour
from operator_preferences import preferences_path
from show_engine import MOVEMENT_PATTERNS
from window_layout import fit_dialog
from preview_math import curve_at, load_favorites, load_points, save_favorites


def preview_allowed(app):
    return app.patch.simulation_only and not app.armed and not app.bench_connected


def preset_buttons(row, window, read, write, *, mapping):
    def open_preset():
        path = filedialog.askopenfilename(parent=window,filetypes=[("JSON preset","*.json")])
        if path:
            try:
                write(load_points(Path(path),mapping=mapping))
            except (OSError,ValueError) as exc:
                messagebox.showerror("Preview preset",str(exc),parent=window)

    def save_preset():
        path = filedialog.asksaveasfilename(parent=window,defaultextension=".json",
                                            filetypes=[("JSON preset","*.json")])
        if path:
            try:
                save_favorites(Path(path),read())
            except OSError as exc:
                messagebox.showerror("Preview preset",str(exc),parent=window)

    ttk.Button(row,text="Open preset",command=open_preset).pack(side="left")
    ttk.Button(row,text="Save preset",command=save_preset).pack(side="left")


def open_favorites(app):
    window = tk.Toplevel(app.r)
    window.title("Color and movement favorites · simulation only")
    path = preferences_path().with_name("look-favorites.json")
    entries = load_favorites(path)
    show_only=tk.BooleanVar()
    search=tk.StringVar()
    list_panel = ttk.Frame(window, padding=8)
    list_panel.pack(fill="both", expand=True)
    selected_color = (255,255,255)
    pattern = tk.StringVar(value="Static")

    def recall(entry):
        if not preview_allowed(app) or not app.command_allowed("play",notify=False):
            messagebox.showinfo("Favorite looks","Open a disarmed simulation-only show.",parent=window)
            return
        app.program_attributes(dict(zip(("Red","Green","Blue"),entry["color"])))
        app.effect_start = time.monotonic()
        app.pattern.set(entry["pattern"])

    def render():
        for child in list_panel.winfo_children():
            child.destroy()
        chosen=app.patch.show_favorites if show_only.get() else entries
        found=((name,entry) for name,entry in chosen.items() if search.get().casefold() in name.casefold())
        for index,(name,entry) in enumerate(found):
            tk.Button(list_panel,text=name,bg="#%02x%02x%02x" % tuple(entry["color"]),
                      command=lambda value=entry:recall(value)).grid(row=index//4,column=index%4,sticky="ew")

    def choose():
        nonlocal selected_color
        color,_ = colorchooser.askcolor(color=selected_color,parent=window)
        if color is not None:
            selected_color = tuple(round(value) for value in color)

    def save():
        if not app.command_allowed("record"):
            return
        name = simpledialog.askstring("Favorite look","Name",parent=window)
        if not name or not name.strip() or not name.isprintable() or len(name)>60:
            return
        name = name.strip()
        records=app.patch.show_favorites if show_only.get() else entries
        if name not in records and len(records)>=32:
            messagebox.showinfo("Favorite looks","This panel holds up to 32 favorite looks.",parent=window)
            return
        staged = records | {name:{"color":list(selected_color),"pattern":pattern.get()}}
        try:
            if not show_only.get():
                save_favorites(path,staged)
        except OSError as exc:
            messagebox.showerror("Favorite looks",str(exc),parent=window)
            return
        records.update(staged)
        render()

    row = ttk.Frame(window,padding=8)
    row.pack(fill="x")
    ttk.Checkbutton(row,text="This show",variable=show_only,command=render).pack(side="left")
    ttk.Label(row,text="Search").pack(side="left")
    ttk.Entry(row,textvariable=search,width=14).pack(side="left")
    search.trace_add("write",lambda *_:render())
    ttk.Button(row,text="Choose color",command=choose).pack(side="left")
    ttk.Combobox(row,values=MOVEMENT_PATTERNS,textvariable=pattern,state="readonly").pack(side="left")
    ttk.Button(row,text="Save favorite",command=save).pack(side="left")
    render()
    fit_dialog(window,app.r)
    return window


def open_pixel_map(app):
    window = tk.Toplevel(app.r)
    window.title("Pixel Map")
    canvas = tk.Canvas(window, width=640, height=360, background="#101925", highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    controls = ttk.Frame(window)
    controls.pack(fill="x")
    effect = tk.StringVar(value="Rainbow")
    ttk.Combobox(controls, values=(*PIXEL_EFFECTS, pixel_engine.PICTURE), textvariable=effect, state="readonly", width=17).pack(side="left")
    speed = tk.DoubleVar(value=.5)
    ttk.Scale(controls, from_=-2, to=2, variable=speed).pack(side="left")
    intensity = tk.DoubleVar(value=1)
    # While armed, a newly opened map starts paused so it cannot take over live colours by accident.
    playing = tk.BooleanVar(value=not getattr(app, "installation_active", False))
    ttk.Checkbutton(controls, text="Animate", variable=playing).pack(side="left")
    status = tk.StringVar(value="Select a fixture group in Live. Drag cells to arrange the map. While Animate is "
                                "on, the map drives the selected fixtures' colours in the Visualizer and armed output.")
    ttk.Label(window, textvariable=status).pack(anchor="w")
    source_patch = app.patch
    pixels = pixel_engine.PixelMap(source_patch, app.programmer_targets())
    names, columns, rows = pixels.names, pixels.columns, pixels.rows
    most = max((len(pixels.of(name)) for name in names[:200]), default=1)          # dots side by side in one bar
    cells = [canvas.create_rectangle(0, 0, 0, 0, outline="#466077") for _dot in pixels.cells]
    reverse = {item: pixels.cells[number][0] for number, item in enumerate(cells)}
    status.set(f"{len(names)} colour lights, {len(pixels)} dots. " + status.get() if names else "Select lights with red, green and blue first, then open the Pixel Map again.")
    selection = set()
    dragging = None
    phase = 0
    last_tick = time.monotonic()
    timer = None
    painted={}

    def look():
        return effect.get(), phase, app.energy.get(), intensity.get()

    def choose_picture():
        from tkinter import filedialog
        path = filedialog.askopenfilename(parent=window, title="Picture for the map", filetypes=[("Pictures", "*.png *.jpg *.jpeg")])
        if path:
            try:
                from PIL import Image
                with Image.open(path) as image:
                    pixels.picture(image)
                effect.set(pixel_engine.PICTURE)
            except (OSError, ValueError, ImportError) as error:
                status.set(f"That picture cannot be used: {error}")

    def tick():
        nonlocal phase, last_tick, timer
        now = time.monotonic()
        if playing.get():
            phase = (phase + (now-last_tick)*speed.get()) % 1
        last_tick = now
        if not window.winfo_viewable():
            timer=window.after(200,tick)
            return
        began = time.perf_counter()
        width, height = canvas.winfo_width(), canvas.winfo_height()
        radius_x, radius_y = max(1, min(16, width/(columns*most*2.5))), max(2, min(16, height/(rows*2.5)))
        lit = app.patch is source_patch and not app.patch.blackout
        shades = pixels.colours(*look()) if lit else None
        for number, item in enumerate(cells):
            geometry = (*pixels.points[number], width, height)
            fill = LightColour("#%02x%02x%02x" % tuple(shades[number])) if lit else "#263343"        # light, not a colour of the theme
            outline = "#ffffff" if pixels.cells[number][0] in selection else "#466077"
            before_geometry, before_fill, before_outline = painted.get(number, (None, None, None))
            if geometry != before_geometry:
                x, y = pixels.points[number]
                canvas.coords(item, x*width-radius_x, y*height-radius_y, x*width+radius_x, y*height+radius_y)
            if fill != before_fill or outline != before_outline:
                canvas.itemconfigure(item, fill=fill, outline=outline)
            painted[number] = (geometry, fill, outline)
        # Thousands of dots take time to paint: the lights go on at full speed, this picture takes a third of the time at most.
        cost = (time.perf_counter() - began) * 1000
        timer = window.after(max(50 if playing.get() else 150, round(cost * 2)), tick)

    def select(_event):
        nonlocal dragging
        current = canvas.find_withtag("current")
        dragging = reverse.get(current[0]) if current else None
        if dragging:
            selection.symmetric_difference_update({dragging})
            status.set(f"{dragging} · {len(selection)} selected")

    def drag(event):
        if dragging:
            pixels.move(dragging, event.x/max(1, canvas.winfo_width()), event.y/max(1, canvas.winfo_height()))

    def capture():
        if not preview_allowed(app) or app.patch is not source_patch:
            status.set("Open a disarmed simulation-only show before applying a pixel frame.")
            return
        before = app.programmer_state()
        app.transition = app.hold_started = None
        for name, values in pixels.values(*look(), only=selection).items():
            if name in app.patch.levels:
                set_attributes(app.patch, [name], values)
        app.history.record(before,app.programmer_state())
        app.refresh_table()
        status.set("Frame applied to the programmer. Store it in an executor to recall it in a cue.")

    def layer():
        """Live colours for the lighting engine (Visualizer and armed output) while animating."""
        if app.patch is not source_patch or not playing.get():
            return {}
        return pixels.values(*look(), only=selection)

    def sync_layer(*_):
        app.pixel_layer = layer if playing.get() and window.winfo_exists() else None

    playing.trace_add("write", sync_layer)
    sync_layer()
    window.bind("<Destroy>", lambda event: setattr(app, "pixel_layer", None)
                if event.widget is window and getattr(app, "pixel_layer", None) is layer else None, add="+")

    def close():
        if timer is not None:
            window.after_cancel(timer)
        if getattr(app, "pixel_layer", None) is layer:
            app.pixel_layer = None
        window.destroy()

    canvas.bind("<Button-1>", select)
    canvas.bind("<B1-Motion>", drag)
    window.protocol("WM_DELETE_WINDOW", close)
    ttk.Button(controls, text="Apply frame", command=capture).pack(side="left")
    ttk.Button(controls, text="Clear selection", command=selection.clear).pack(side="left")
    ttk.Button(controls, text="Picture…", command=choose_picture).pack(side="left")
    preset_buttons(controls,window,lambda:{name:pixels.place(name) for name in names},
                   lambda loaded:[pixels.move(name,*loaded[name]) for name in names if name in loaded],
                   mapping=True)
    def config():
        if app.patch is not source_patch:
            raise ValueError("Reopen Pixel Map after changing shows")
        if effect.get()==pixel_engine.PICTURE:
            raise ValueError("A picture cannot be stored as an animated cue yet. Use Apply frame and store that")
        return {"kind":"pixel","targets":{name:pixels.place(name) for name in selection or names},
                "rate":speed.get(),"intensity":intensity.get(),"effect":effect.get()}
    cue_row=ttk.Frame(window)
    cue_row.pack(fill="x")
    ttk.Label(cue_row,text="Intensity").pack(side="left")
    ttk.Scale(cue_row,variable=intensity,from_=0,to=1).pack(side="left")
    ttk.Button(cue_row,text="Store animated cue",
               command=lambda:store_effect(app,window,status,config)).pack(side="left")
    tick()
    fit_dialog(window,app.r)
    return window


def open_curve_editor(app):
    window = tk.Toplevel(app.r)
    window.title("Movement curve · simulation only")
    canvas = tk.Canvas(window, width=480, height=300, bg="#101925")
    canvas.pack(fill="both", expand=True)
    points = [(.25,.25),(.75,.25),(.75,.75),(.25,.75)]
    active = None
    row = ttk.Frame(window)
    row.pack(fill="x")
    phase = tk.DoubleVar()
    spread = tk.DoubleVar(value=.25)
    rate = tk.DoubleVar(value=.5)
    acceleration = tk.DoubleVar(value=0)
    ttk.Label(row, text="Phase").pack(side="left")
    status = tk.StringVar(value="Drag a node. Double-click empty space to add a node.")
    ttk.Label(window, textvariable=status).pack(anchor="w")
    path_item=canvas.create_line(0,0,0,0,fill="#56cfff",width=2)
    cursor=canvas.create_oval(0,0,0,0,fill="#38ec99")
    node_items=[]
    geometry=None

    def redraw(_value=None):
        nonlocal geometry
        width, height = max(1, canvas.winfo_width()), max(1, canvas.winfo_height())
        updated=(width,height,tuple(points))
        if updated!=geometry:
            trace=[coordinate for index in range(129) for coordinate in
                   (v*s for v,s in zip(curve_at(points,index/128),(width,height)))]
            canvas.coords(path_item,*trace)
            while len(node_items)>len(points):
                canvas.delete(node_items.pop())
            while len(node_items)<len(points):
                node_items.append(canvas.create_oval(0,0,0,0,fill="#ffffff"))
            for item,(x,y) in zip(node_items,points):
                canvas.coords(item,x*width-5,y*height-5,x*width+5,y*height+5)
            canvas.tag_raise(cursor)
            geometry=updated
        x,y = curve_at(points,phase.get())
        canvas.coords(cursor,x*width-7,y*height-7,x*width+7,y*height+7)

    def click(event):
        nonlocal active
        width,height = canvas.winfo_width(),canvas.winfo_height()
        active = next((i for i,(x,y) in enumerate(points)
                       if math.hypot(x*width-event.x,y*height-event.y)<12),None)

    def change(event, add=False):
        point = tuple(max(0,min(1,value/max(1,size))) for value,size in
                      ((event.x,canvas.winfo_width()),(event.y,canvas.winfo_height())))
        if active is not None:
            points[active] = point
        elif add and len(points)<64:
            points.append(point)
        redraw()

    def apply():
        from fixture_attributes import set_position
        if not preview_allowed(app):
            status.set("Use a disarmed simulation-only show to apply a movement frame.")
            return
        names = tuple(app.programmer_targets())
        before = app.programmer_state()
        app.transition = app.hold_started = None
        for i,name in enumerate(names):
            point = curve_at(points,phase.get()+spread.get()*i/max(1,len(names)))
            for axis,value in zip(("Pan","Tilt"),point):
                set_position(app.patch,[name],axis,round(value*65535),app.movement_limits)
        app.history.record(before,app.programmer_state())
        app.refresh_table()
        status.set("Position applied with fixture movement limits. Store the position in an executor to recall it.")

    def replace_points(loaded):
        nonlocal active
        active = None
        points[:] = loaded
        redraw()

    ttk.Scale(row, variable=phase, from_=0, to=1, command=redraw).pack(side="left")
    ttk.Label(row, text="Group spread").pack(side="left")
    ttk.Scale(row, variable=spread, from_=0, to=1).pack(side="left")
    ttk.Button(row, text="Apply position", command=apply).pack(side="left")
    preset_buttons(row,window,lambda:points,replace_points,mapping=False)
    def config():
        names=(name for name in app.programmer_targets()
               if {"Pan","Tilt"} <= app.patch.fixtures[name].channels.keys())
        return {"kind":"curve","targets":{name:(0,0) for name in names},"nodes":points,
                "rate":rate.get(),"phase":phase.get(),"spread":spread.get(),
                "acceleration":acceleration.get()}
    cue_row=ttk.Frame(window)
    cue_row.pack(fill="x")
    ttk.Label(cue_row,text="Reverse / speed").pack(side="left")
    ttk.Scale(cue_row,variable=rate,from_=-2,to=2).pack(side="left")
    ttk.Label(cue_row,text="Ease").pack(side="left")
    ttk.Scale(cue_row,variable=acceleration,from_=0,to=1).pack(side="left")
    ttk.Button(cue_row,text="Store animated cue",
               command=lambda:store_effect(app,window,status,config)).pack(side="left")
    canvas.bind("<Configure>", redraw)
    canvas.bind("<Button-1>", click)
    canvas.bind("<Double-Button-1>", lambda e: change(e, True))
    canvas.bind("<B1-Motion>", change)
    fit_dialog(window,app.r)
    return window


def store_effect(app, window, status, config):
    slot=simpledialog.askinteger("Animated cue","Executor slot in the current bank",
                                 minvalue=1,maxvalue=10,parent=window)
    if slot is None:
        return
    try:
        app.store_dynamic(slot-1,config())
    except (ValueError,PermissionError,tk.TclError) as exc:
        status.set(str(exc))
    else:
        status.set(f"Animated cue saved to executor {slot}. GO starts playback.")
