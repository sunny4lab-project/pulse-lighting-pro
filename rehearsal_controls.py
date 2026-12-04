"""Focused local rehearsal controls with no hardware or configuration actions."""
import tkinter as tk
import time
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
    cue_keys=[]
    favorites_only=tk.BooleanVar()
    selector=ttk.Combobox(panel,state="readonly",width=38)
    selector.pack(fill="x",pady=(12,5))
    def refresh_cues(selected=None):
        cue_keys[:]=sorted(app.cues.keys() & app.patch.favorite_cues if favorites_only.get() else app.cues)
        labels=[f"{'★ ' if (bank,slot) in app.patch.favorite_cues else ''}"
                f"{bank}.{slot+1}  {app.cue_names.get((bank,slot),'Stored cue')}" for bank,slot in cue_keys]
        selector.configure(values=labels)
        if labels:
            selector.current(cue_keys.index(selected) if selected in cue_keys else 0)
        else:
            selector.set("")
    def favorite():
        index=selector.current()
        if 0<=index<len(cue_keys):
            key=cue_keys[index]
            app.patch.favorite_cues.symmetric_difference_update({key})
            refresh_cues(key)
    refresh_cues()
    options=ttk.Frame(panel)
    options.pack(fill="x")
    ttk.Checkbutton(options,text="Favorites only",variable=favorites_only,command=refresh_cues).pack(side="left")
    ttk.Button(options,text="Toggle favorite",command=favorite).pack(side="right")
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
    if app.patch.simulation_only:
        from advanced_preview import open_favorites
        ttk.Button(panel,text="Favorite looks",command=lambda:open_favorites(app)).pack(fill="x")
    ttk.Label(panel,text="Grand master").pack(anchor="w",pady=(8,0))
    tk.Scale(panel,variable=app.master,from_=0,to=100,orient="horizontal").pack(fill="x")
    ttk.Label(panel,text="Use the approved house controller for the real rig.",wraplength=360).pack(anchor="w")
    if app.patch.simulation_only:
        ttk.Label(panel,text="Training audio drives the preview from a simulated beat.").pack(anchor="w")
        follow=tk.BooleanVar()
        pulse=[None]
        def beat():
            app.energy.set(.72 if time.monotonic()%0.5<.16 else .22)
            pulse[0]=win.after(80,beat)
        def manual():
            if pulse[0] is not None:
                win.after_cancel(pulse[0])
                pulse[0]=None
            follow.set(False)
            app.director_override.set(True)
            app.auto_mode.set("Manual")
            app.energy.set(0)
        def toggle_follow():
            if not follow.get():
                manual()
                return
            if app.audio.stream is not None or app.wave_reference.stream is not None:
                manual()
                messagebox.showinfo("Training audio","Stop audio capture or WAV analysis before using simulated beats.",parent=win)
                return
            app.director_override.set(False)
            app.auto_mode.set("Hybrid")
            beat()
        ttk.Checkbutton(panel,text="Follow Music · simulated",variable=follow,
                        command=toggle_follow).pack(anchor="w")
        ttk.Button(panel,text="Manual override",command=manual).pack(anchor="w")
        win.bind("<Destroy>",lambda event:manual() if event.widget is win and pulse[0] is not None else None,add="+")
    ttk.Button(panel,text="Return to Professional controls",command=win.destroy).pack(fill="x",pady=(8,0))
    win.bind("<Escape>",lambda _:win.destroy())
    win.grab_set()
    return win
