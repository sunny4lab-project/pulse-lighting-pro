"""Read-only diagnostics for the console and isolated USB bench."""
import capacity
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from window_layout import fit_dialog

from playback_mix import mix_levels
from usb_discovery import usb_interfaces


def memory_sample():
    try:
        if platform.system()=="Windows":
            from benchmark_preview import windows_working_set
            return windows_working_set(),"working set"
        if platform.system()=="Linux":
            import os
            pages=int(Path("/proc/self/statm").read_text().split()[1])
            return round(pages*os.sysconf("SC_PAGE_SIZE")/1048576,1),"resident memory"
        if platform.system()=="Darwin":
            import resource
            return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1048576,1),"peak resident memory"
    except (OSError,ValueError,IndexError):
        pass
    return None,"unavailable"


def diagnostics_snapshot(app, universe, bench=None, devices=(), cpu=None, scan_error=None):
    fixtures=[f for f in app.patch.fixtures.values() if f.universe==universe]
    mixed=mix_levels(app.patch,app.cues,app.faders,app.flashes,app.group_masters,app.master.get(),
                     fixtures=fixtures)
    slots=[0]*512
    names={}
    conflicts=[]
    for f in fixtures:
        for slot in range(f.address,f.address+f.footprint):
            if slot in names:
                conflicts.append({"slot":slot,"fixtures":[names[slot],f.name]})
            names[slot]=f.name
        from fixture_pixels import real_channels
        from network_preview import _final
        values=_final(app.patch.levels[f.name],mixed[f.name],f.channels)
        for attribute, offset in real_channels(f.channels).items():
            slots[f.address+offset-2]=mixed[f.name] if attribute=="Dimmer" else values[attribute]
    ram,kind=memory_sample()
    return {
        "timestamp_utc":datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "safety":{"preview_blackout":app.patch.blackout,"usb_bench_connected":app.bench_connected,
                  "simulation_only_show":app.patch.simulation_only,"production_output_available":False},
        "preview":{"source":"Simulated preview slots","universe":universe,"slots":slots,
                   "patched_slots":len(names),"conflicts":conflicts},
        "usb":{"source":"USB interface enumeration; identity candidates require confirmation",
               "devices":list(devices),"scan_error":scan_error,"bench":bench},
        "audio":{"status":app.audio.connection(),"sample_rate_hz":app.audio.rate,
                 "configured_device":app.audio_device.get()},
        "process":{"cpu_percent_of_one_core":cpu,"memory_mib":ram,"memory_kind":kind},
    }


def open_diagnostics(app, read_bench):
    existing=getattr(app,"diagnostics_window",None)
    if existing is not None and existing.winfo_exists():
        existing.lift()
        return existing
    win=tk.Toplevel(app.r)
    app.diagnostics_window=win
    win.title("Hardware Diagnostics Center")
    bar=ttk.Frame(win,padding=8)
    bar.pack(fill="x")
    universe=tk.IntVar(value=1)
    ttk.Label(bar,text="Preview universe").pack(side="left")
    ttk.Spinbox(bar,from_=1,to=capacity.UNIVERSES,width=5,textvariable=universe).pack(side="left",padx=5)
    body=ttk.Frame(win,padding=8)
    body.pack(fill="both",expand=True)
    view=tk.Text(body,wrap="none",state="disabled",background="#101925",foreground="#d8e9ff")
    horizontal=ttk.Scrollbar(win,orient="horizontal",command=view.xview)
    horizontal.pack(side="bottom",fill="x",before=body,padx=8)
    scrollbar=ttk.Scrollbar(body,command=view.yview)
    view.configure(yscrollcommand=scrollbar.set,xscrollcommand=horizontal.set)
    view.pack(side="left",fill="both",expand=True)
    scrollbar.pack(side="right",fill="y")
    devices=[]
    scan_error=None
    last=(time.monotonic(),time.process_time())
    report=None
    token=None

    def refresh(schedule=True):
        nonlocal report,last,token
        now=(time.monotonic(),time.process_time())
        span=now[0]-last[0]
        cpu=round(100*(now[1]-last[1])/span,1) if span>=.2 else None
        last=now if span>=.2 else last
        try:
            number=universe.get()
            if not capacity.valid_universe(number):
                raise ValueError(capacity.universe_words())
            report=diagnostics_snapshot(app,number,read_bench(),devices,cpu,scan_error)
            shown={**report,"preview":{**report["preview"]}}
            values=shown["preview"].pop("slots")
            shown["preview"]["nonzero_slots"]={i:v for i,v in enumerate(values,1) if v}
            bench=shown["usb"]["bench"]
            if bench and bench.get("last_slots") is not None:
                shown["usb"]={**shown["usb"],"bench":{k:v for k,v in bench.items() if k!="last_slots"}}
                shown["usb"]["bench"]["last_nonzero_slots"]={i:v for i,v in enumerate(bench["last_slots"],1) if v}
            content=json.dumps(shown,indent=2)
        except (ValueError,tk.TclError) as exc:
            report=None
            content=str(exc)
        pos=view.yview()[0]
        view.configure(state="normal")
        view.delete("1.0","end")
        view.insert("1.0",content)
        view.configure(state="disabled")
        view.yview_moveto(pos)
        if schedule:
            token=win.after(1000,refresh)

    def scan():
        nonlocal scan_error
        devices.clear()
        scan_error=None
        try:
            devices.extend(usb_interfaces())
        except (ImportError,OSError) as exc:
            scan_error=str(exc)
        refresh(schedule=False)

    def export():
        refresh(schedule=False)
        if report is None:
            return
        path=filedialog.asksaveasfilename(parent=win,defaultextension=".json",
                                         filetypes=[("Diagnostics JSON","*.json")])
        if path:
            try:
                Path(path).write_text(json.dumps(report,indent=2),encoding="utf-8")
            except OSError as exc:
                messagebox.showerror("Export diagnostics",str(exc),parent=win)

    def close():
        if token is not None:
            win.after_cancel(token)
        win.destroy()

    ttk.Button(bar,text="Scan USB interfaces",command=scan).pack(side="left")
    ttk.Button(bar,text="Export report",command=export).pack(side="right")
    win.protocol("WM_DELETE_WINDOW",close)
    refresh()
    fit_dialog(win,app.r)
    return win
