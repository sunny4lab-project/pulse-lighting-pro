"""Commissioning evidence collection, independent of preview output."""
import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from usb_discovery import usb_interfaces
from window_layout import fit_dialog


def open_commissioning(app):
    window=tk.Toplevel(app.r)
    window.title("Hardware Commissioning")
    panel=ttk.Frame(window,padding=10)
    panel.pack(fill="both",expand=True)
    ttk.Label(panel,text="Moving-head output locked · engineering evidence required").pack(anchor="w")
    selection=tk.StringVar()
    devices=ttk.Combobox(panel,textvariable=selection,state="readonly",width=46)
    devices.pack(fill="x",pady=4)
    status=tk.StringVar(value="Scan the host USB inventory. Enumeration does not verify DMX or RDM.")
    ttk.Label(panel,textvariable=status,wraplength=540).pack(anchor="w")
    rows={}
    fields={}
    for caption in ("Case model and serial","Fixture manufacturer and model","Exact DMX personality",
                    "Universe and start address","Analyzer capture reference","Engineering review ID"):
        ttk.Label(panel,text=caption).pack(anchor="w")
        fields[caption]=ttk.Entry(panel,width=42)
        fields[caption].pack(fill="x")

    def scan():
        try:
            rows.clear()
            rows.update({f"{d['port']} · {d['model']} · {d['serial'] or 'serial unavailable'}":d
                         for d in usb_interfaces()})
            devices.configure(values=list(rows))
            devices.set(next(iter(rows),""))
            status.set(f"{len(rows)} serial entries. Match the case label independently.")
        except (ImportError,OSError) as exc:
            status.set(str(exc))

    def export():
        path=filedialog.asksaveasfilename(parent=window,defaultextension=".json",
                                          filetypes=[("Evidence draft","*.json")])
        if path:
            report={"status":"draft; no authorization", "interface":rows.get(selection.get()),
                    "blackout":app.patch.blackout,"bench_connected":app.bench_connected,
                    "moving_head_enabled":False,"operator_evidence":{label:entry.get() for label,entry in fields.items()}}
            try:
                Path(path).write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
            except OSError as exc:
                messagebox.showerror("Commissioning evidence",str(exc),parent=window)
    ttk.Button(panel,text="Scan USB inventory",command=scan).pack(side="left")
    ttk.Button(panel,text="Export evidence draft",command=export).pack(side="left")
    fit_dialog(window,app.r)
    return window
