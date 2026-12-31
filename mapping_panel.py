import tkinter as tk
import ui_kit
from tkinter import filedialog, messagebox, ttk

from integration_core import TRANSPORT
from integration_profiles import FIELDS


def install_mapping_panel(app, shell):
    panel = ui_kit.Panel(shell, text="MIDI, OSC and keyboard mappings")
    panel.pack(fill="x", pady=8)
    profile = app.control_profiles
    row = ttk.Frame(panel)
    row.pack(fill="x")
    source = tk.StringVar(value="MIDI")
    trigger = tk.StringVar()
    action = tk.StringVar(value="cue")
    values = [tk.StringVar() for _ in range(3)]
    ttk.Combobox(row,textvariable=source,values=("MIDI","OSC","Key"),state="readonly",width=6).pack(side="left")
    ttk.Entry(row,textvariable=trigger,width=24).pack(side="left",padx=3)
    ttk.Combobox(row,textvariable=action,values=tuple(FIELDS),state="readonly",width=12).pack(side="left")
    args_row = ttk.Frame(panel)
    args_row.pack(fill="x",pady=4)
    scale_row = ttk.Frame(panel)
    scale_row.pack(fill="x")
    continuous = tk.BooleanVar()
    scale_values = [tk.StringVar(value=v) for v in ("1","0","127","0","100")]
    ttk.Checkbutton(scale_row,text="Continuous",variable=continuous).pack(side="left")
    for label,var in zip(("Arg","In min","In max","Out min","Out max"),scale_values):
        ttk.Label(scale_row,text=label).pack(side="left",padx=(5,2))
        ttk.Entry(scale_row,textvariable=var,width=6).pack(side="left")
    listing = ttk.Treeview(panel,columns=("source","trigger","action"),show="headings",height=4)
    for column in ("source","trigger","action"):
        listing.heading(column,text=column.title())
        listing.column(column,width=115 if column!="trigger" else 235)
    listing.pack(fill="x")
    status = ttk.Label(panel,text="Select a source and learn or enter a trigger.")
    status.pack(anchor="w")

    def redraw_args(*_):
        for child in args_row.winfo_children():
            child.destroy()
        for field,var in zip(FIELDS[action.get()],values):
            label={"slot":"Executor (1–10)"}.get(field,field.title())
            ttk.Label(args_row,text=label).pack(side="left")
            choices=TRANSPORT if action.get()=="transport" else tuple(e["name"] for e in getattr(getattr(app,"performance_deck",None),"looks",())) if action.get()=="look" else None
            if choices is not None:
                if var.get() not in choices:
                    var.set(choices[0] if choices else "")
                ttk.Combobox(args_row,textvariable=var,values=choices,state="readonly",width=15).pack(side="left",padx=(3,8))
            else:
                ttk.Entry(args_row,textvariable=var,width=15).pack(side="left",padx=(3,8))
    action.trace_add("write",redraw_args)
    redraw_args()

    def refresh():
        listing.delete(*listing.get_children())
        for (protocol,address),(command,args) in sorted(profile.routes.items()):
            listing.insert("","end",values=(protocol,address,command))

    def learn():
        profile.learning=source.get()
        profile.learned=None
        app.sync_desk.keys.refused=""
        status.configure(text="Press the key…" if source.get()=="Key" else f"Waiting for {source.get()} input…")
        if source.get()=="Key":
            panel.focus_set()                                # not in a field: there a key only types

    def cancel_learn():
        profile.learning=profile.learned=None
        status.configure(text="Learning canceled.")

    def save_mapping():
        try:
            args={}
            for field,var in zip(FIELDS[action.get()],values):
                raw=var.get().strip()
                args[field]=int(raw or ("0" if field=="value" and continuous.get() else ""))-(field=="slot") if field in ("bank","slot","value","number") else raw
            from integration_profiles import validate_trigger
            key=validate_trigger(source.get(),trigger.get().strip())
            scale=None
            if continuous.get():
                scale=[int(scale_values[0].get())-1,*(float(var.get()) for var in scale_values[1:])]
            replace=key in profile.routes
            if replace and not messagebox.askyesno("Mapping conflict",f"Replace the mapping for {key[1]}?",parent=app.r):
                return
            profile.bind(*key,action.get(),args,scale=scale,replace=replace)
            profile.learning=None
            if key[0]=="Key" and not app.sync_desk.keys.on:
                app.sync_desk.keys.on=True
                status.configure(text="Linked, and linked keys are switched on.")
            refresh()
            app.sync_desk.keep()
        except ValueError as exc:
            messagebox.showerror("Mapping",str(exc),parent=app.r)

    def selected():
        items=listing.selection()
        return listing.item(items[0],"values") if items else None

    def load_fields(_):
        item=selected()
        if item:
            protocol,address,command=item
            source.set(protocol)
            trigger.set(address)
            action.set(command)
            scale=profile.scales.get((protocol,address))
            continuous.set(scale is not None)
            if scale is not None:
                for var,value in zip(scale_values,(scale[0]+1,*scale[1:])):
                    var.set(value)
            args=profile.routes[protocol,address][1]
            for field,var in zip(FIELDS[command],values):
                value=args[field]
                var.set(value+1 if field=="slot" else value)
    listing.bind("<<TreeviewSelect>>",load_fields)

    def remove():
        item=selected()
        if item:
            profile.routes.pop(tuple(item[:2]),None)
            profile.scales.pop(tuple(item[:2]),None)
            refresh()
            app.sync_desk.keep()

    def transfer(importing):
        kwargs={"parent":app.r,"filetypes":[("Integration profile","*.json")]}
        path=(filedialog.askopenfilename(**kwargs) if importing else
              filedialog.asksaveasfilename(defaultextension=".json",**kwargs))
        if path:
            try:
                if importing:
                    profile.load(path)
                    enabled.set(False)
                    refresh()
                    app.sync_desk.keep()
                else:
                    profile.save(path)
            except (ValueError,OSError,TypeError) as exc:
                messagebox.showerror("Integration profile",str(exc),parent=app.r)

    def taken():
        enabled.set(False)
        refresh()
    app.mapping_refresh=taken
    refresh()
    actions=ttk.Frame(panel)
    actions.pack(fill="x")
    for label,callback in (("Learn",learn),("Cancel learn",cancel_learn),("Save mapping",save_mapping),("Remove",remove),
                           ("Import profile",lambda:transfer(True)),("Export profile",lambda:transfer(False))):
        ttk.Button(actions,text=label,command=callback).pack(side="left")
    enabled=tk.BooleanVar()
    ttk.Checkbutton(panel,text="Authorize mapped preview blackout for this session",variable=enabled,
                    command=lambda:setattr(profile,"allow_blackout",enabled.get())).pack(anchor="w")
    def show_activity():
        rows=[" · ".join(item) for item in list(profile.events)[-15:]]
        messagebox.showinfo("Mapping activity","\n".join(rows) or "No mapping events received.",parent=app.r)
    ttk.Button(panel,text="Mapping activity",command=show_activity).pack(anchor="w")

    def poll():
        if profile.learned is not None:
            protocol,address=profile.learned
            profile.learned=None
            source.set(protocol)
            trigger.set(address)
            status.configure(text=f"Learned {address}. Choose an action and save the mapping.")
        elif app.sync_desk.keys.refused:
            status.configure(text=app.sync_desk.keys.refused)
            app.sync_desk.keys.refused=""
        app.r.after(200,poll)
    poll()
