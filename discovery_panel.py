"""Operator review surface for the simulated Automatic Fixture Discovery workflow."""
import capacity
import tkinter as tk
from tkinter import messagebox,ttk

from fixture_discovery import overlaps,plan_additions,simulated_scan
from patch_exchange import apply_patch
from stage_layout import place_fixture_batch
from window_layout import fit_dialog


def open_discovery(app,profiles):
    win=tk.Toplevel(app.r)
    win.title("Automatic Fixture Discovery")
    heading=ttk.Frame(win,padding=8)
    heading.pack(fill="x")
    ttk.Label(heading,text="Physical RDM locked · simulation only").pack(anchor="w")
    status=tk.StringVar()
    ttk.Label(heading,textvariable=status,wraplength=560).pack(anchor="w")
    controls=ttk.Frame(win,padding=8)
    controls.pack(side="bottom",fill="x")
    details=tk.StringVar(value="Select a fixture to show its evidence.")
    detail_panel=ttk.Frame(win,padding=(8,4))
    detail_panel.pack(side="bottom",fill="x")
    detail_text=tk.Text(detail_panel,height=4,width=1,wrap="word",background="#151e2a",
                        foreground="#f1f6ff",relief="flat",font="TkDefaultFont")
    detail_scroll=ttk.Scrollbar(detail_panel,orient="vertical",command=detail_text.yview)
    detail_scroll.pack(side="right",fill="y")
    detail_text.configure(yscrollcommand=detail_scroll.set)
    detail_text.pack(side="left",fill="both",expand=True)
    def update_details(*_):
        detail_text.configure(state="normal")
        detail_text.delete("1.0","end")
        detail_text.insert("1.0",details.get())
        detail_text.configure(state="disabled")
    details.trace_add("write",update_details)
    body=ttk.Frame(win,padding=8)
    body.pack(fill="both",expand=True)
    table=ttk.Treeview(body,columns=("model","address","mode","review"),
                       selectmode="extended",height=5)
    table.heading("#0",text="UID")
    table.column("#0",width=151,minwidth=151,stretch=False)
    for name,title,width in (("model","Manufacturer / model",267),("address","Address",83),
                             ("mode","Mode / slots",184),("review","Profile / verification",240)):
        table.heading(name,text=title)
        table.column(name,width=width,minwidth=width,stretch=False)
    horizontal=ttk.Scrollbar(body,orient="horizontal",command=table.xview)
    horizontal.pack(side="bottom",fill="x")
    vertical=ttk.Scrollbar(body,orient="vertical",command=table.yview)
    vertical.pack(side="right",fill="y")
    table.configure(xscrollcommand=horizontal.set,yscrollcommand=vertical.set)
    table.pack(fill="both",expand=True)
    group=tk.StringVar(value="Stage")
    ttk.Label(controls,text="Group").grid(row=0,column=0,sticky="w")
    ttk.Entry(controls,textvariable=group,width=14).grid(row=0,column=1,sticky="w")
    universe=tk.IntVar(value=1)
    ttk.Label(controls,text="Universe").grid(row=0,column=2,sticky="e")
    ttk.Spinbox(controls,textvariable=universe,from_=1,to=capacity.UNIVERSES,width=4).grid(row=0,column=3)
    rows={}

    def scan(sample_overlap=False):
        table.delete(*table.get_children())
        rows.clear()
        details.set("Select a fixture to show its evidence.")
        try:
            found,widget,collisions=simulated_scan(sample_overlap=sample_overlap,profiles=profiles)
        except (OSError,ValueError,RuntimeError) as exc:
            status.set(str(exc))
            return
        conflicts=overlaps(found)
        for row in found:
            key=f"{row.uid:012X}"
            rows[key]=row
            info=row.info
            flags=row.issue or ("Address overlap" if row.uid in conflicts else
                                "Exact RDM identity · preview" if len(row.candidates)==1 else
                                "Ambiguous profile" if row.candidates else "No exact profile")
            table.insert("","end",iid=key,text=key,values=(
                " / ".join(filter(None,(info.get("manufacturer"),info.get("model")))),
                info.get("address","—"),
                info.get("personality_label") or f'{info.get("personality","—")} / {info.get("footprint","—")}',flags))
        status.set(f"Simulated ENTTEC {widget['serial']} · firmware {widget['firmware']} · "
                   f"{len(found)} replies · {collisions} collisions handled")

    def show_details(_event=None):
        selected=table.selection()
        if not selected:
            return
        row=rows[selected[0]]
        info=row.info
        pids=info.get("supported_parameters")
        supported=",".join(f"{pid:04X}" for pid in pids) if pids is not None else "unavailable"
        sensors=[]
        for index,sensor in enumerate(row.sensors):
            label=(sensor["definition"] or {}).get("label") or f"Sensor {index}"
            value=sensor["value"]["present"] if sensor["value"] else "unavailable"
            sensors.append(f"{label}: {value}")
        matches=", ".join(profile["model"] for profile in row.candidates) or "None"
        details.set(row.issue or
                    f"{selected[0]} · address {info['address']} · {table.item(selected[0],'values')[-1]}\n"
                    f"Firmware {info['firmware_label'] or info['software']} · model ID {info['model_id']} · "
                    f"personality {info['personality']} of {info['personality_count']}\n"
                    f"Profile candidates: {matches}\n"
                    f"Parameters {supported} · sensors {info['sensor_count']} ({', '.join(sensors) or 'none sampled'})")

    def approve():
        if app.armed or app.bench_connected or not app.command_allowed("patch"):
            status.set("Disconnect physical output and sign in with patch permission.")
            return
        destination=app.patch
        try:
            keys=[rows[key].uid for key in table.selection()]
            fixtures=plan_additions(destination,rows.values(),keys,universe.get(),group.get())
            if not messagebox.askyesno("Approve preview fixtures",f"Add {len(fixtures)} selected fixtures "
                                       "at their discovered addresses in a simulation-only show?",parent=win):
                return
            if destination is not app.patch or app.armed or app.bench_connected or not app.command_allowed("patch"):
                raise PermissionError("The show or its authorization changed during review")
            apply_patch(destination,fixtures)
            app.positions.update(place_fixture_batch(fixtures,next(iter(fixtures.values())).group,app.positions))
            app.set_black(True)
            app.refresh_table()
        except (ValueError,PermissionError,tk.TclError) as exc:
            status.set(str(exc))
            return
        status.set(f"Added {len(fixtures)} fixtures to simulation-only patch. Blackout remains on.")

    table.bind("<<TreeviewSelect>>",show_details)
    ttk.Button(controls,text="Approve selected for preview",command=approve).grid(row=1,column=0,columnspan=4,sticky="w")
    ttk.Button(controls,text="Simulate discovery",command=scan).grid(row=2,column=0,columnspan=2,sticky="w")
    ttk.Button(controls,text="Simulate address conflict",command=lambda:scan(True)).grid(row=2,column=2,columnspan=2)
    scan()
    fit_dialog(win,app.r)
    return win
