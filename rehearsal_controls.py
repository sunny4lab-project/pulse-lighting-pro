"""Focused local rehearsal controls with no hardware or configuration actions."""
import tkinter as tk
from tkinter import messagebox, ttk


def open_rehearsal(app):
    if app.armed or app.bench_connected:
        messagebox.showinfo("Easy Mode","Disconnect physical output before rehearsal.",parent=app.r)
        return
    current=getattr(app,"rehearsal_window",None)
    if current is not None and current.winfo_exists():
        current.lift()
        return current
    win=tk.Toplevel(app.r)
    app.rehearsal_window=win
    win.title("Pulse Lighting Pro · Easy Mode")
    win.transient(app.r)
    win.minsize(410,300)
    panel=ttk.Frame(win,padding=18)
    panel.pack(fill="both",expand=True)
    ttk.Label(panel,text="Disarmed rehearsal",style="Header.TLabel").pack(anchor="w")
    cue_keys=sorted(app.cues)
    labels=[f"{bank}.{slot+1}  {app.cue_names.get((bank,slot),'Stored cue')}" for bank,slot in cue_keys]
    selector=ttk.Combobox(panel,values=labels,state="readonly",width=38)
    selector.pack(fill="x",pady=(12,5))
    if labels:
        selector.current(0)
    def recall():
        index=selector.current()
        if 0<=index<len(cue_keys):
            app.go_cue(cue_keys[index])
    def go():
        if app.cue_stack:
            app.timeline_go()
        elif cue_keys:
            index=selector.current()
            selector.current((index+1)%len(cue_keys) if app.active_cue in cue_keys else 0)
            recall()
    ttk.Button(panel,text="Recall selected cue",command=recall).pack(fill="x")
    row=ttk.Frame(panel)
    row.pack(fill="x",pady=8)
    for label,command in (("GO",go),("HOLD / Resume",app.hold_cue),("BLACKOUT",lambda:app.set_black(True))):
        ttk.Button(row,text=label,command=command,padding=(10,10)).pack(side="left",fill="x",expand=True)
    ttk.Button(panel,text="Restore preview",command=lambda:app.set_black(False)).pack(fill="x")
    ttk.Label(panel,text="Grand master").pack(anchor="w",pady=(8,0))
    tk.Scale(panel,variable=app.master,from_=0,to=100,orient="horizontal").pack(fill="x")
    ttk.Label(panel,text="Use the approved house controller for the real rig.",wraplength=360).pack(anchor="w")
    ttk.Button(panel,text="Return to Professional controls",command=win.destroy).pack(fill="x",pady=(8,0))
    win.bind("<Escape>",lambda _:win.destroy())
    win.grab_set()
    return win
