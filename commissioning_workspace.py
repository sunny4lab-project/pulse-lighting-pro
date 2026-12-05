"""Commissioning evidence collection, independent of preview output."""
import json
from datetime import datetime, timezone
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from queue import Empty, Queue
from threading import Event, Thread
from time import monotonic

from commissioning import connect_permitted
from commissioning_permit import machine_review_key, verify_permit
from commissioning_programmer import reviewed_programmer_value
from fixture_discovery import collect, overlaps
from rdm_discovery import RdmDiscovery
from usb_discovery import usb_interfaces
from window_layout import fit_dialog


def open_commissioning(app):
    current=getattr(app,"commissioning_window",None)
    if current is not None and current.winfo_exists():
        current.lift()
        return current
    window=tk.Toplevel(app.r)
    app.commissioning_window=window
    window.title("Hardware Commissioning")
    panel=ttk.Frame(window,padding=10)
    panel.pack(fill="both",expand=True)
    ttk.Label(panel,text="Isolated engineering tests · signed pre-test permit required").pack(anchor="w")
    selection=tk.StringVar()
    devices=ttk.Combobox(panel,textvariable=selection,state="readonly",width=46)
    devices.pack(fill="x",pady=4)
    status=tk.StringVar(value="Scan the host USB inventory. Enumeration does not verify DMX or RDM.")
    ttk.Label(panel,textvariable=status,wraplength=540).pack(anchor="w")
    rows={}
    session=None
    recorded=[]
    result=Queue()
    scope=None
    reviewed=None
    rdm_running=False
    cancel_rdm=Event()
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
                    "moving_head_enabled":session is not None,"events":recorded,
                    "commissioning_output":session.diagnostics() if session else None,
                    "operator_evidence":{label:entry.get() for label,entry in fields.items()}}
            try:
                Path(path).write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
            except OSError as exc:
                messagebox.showerror("Commissioning evidence",str(exc),parent=window)
    def authorized():
        return (app.command_allowed("hardware",notify=False,audit=False)
                and app.patch.blackout and not app.bench_connected and not app.armed
                and not getattr(app,"installation_active",False))

    def stop():
        nonlocal session,reviewed
        reviewed=None
        if rdm_running:
            cancel_rdm.set()
        if session is not None:
            old,session=session,None
            old.blackout()
            try:
                old.close()
            except OSError as exc:
                recorded.append({"event":"close error","error":str(exc)})
            finally:
                recorded.append({"event":"disarm","diagnostics":old.diagnostics()})
                app.commissioning_active=False
            status.set("Disarmed. Fresh permit review and explicit arm required.")

    def review():
        nonlocal reviewed
        reviewed=None
        if session or rdm_running:
            return
        selected=selection.get()
        device=rows.get(selected)
        if not device:
            status.set("Select the reviewed USB interface.")
            return
        path=filedialog.askopenfilename(parent=window,filetypes=[("Signed engineering permit","*.json")])
        if not path:
            return
        try:
            with Path(path).open("rb") as stream:
                raw=stream.read(65537)
            permit=verify_permit(raw,machine_review_key())
            if device.get("model")!="DMX USB Pro" or device.get("serial")!=permit["usb_serial"]:
                raise ValueError("The selected USB interface does not match the permit")
        except (OSError,ValueError,ImportError,KeyError) as exc:
            status.set(str(exc))
            return
        detail=f"Review {permit['review_id']} · ENTTEC {permit['case_serial']} · expires {permit['expires']}"
        if permit["kind"]=="single-fixture":
            fixture=permit["fixture"]
            profile=fixture["profile"]
            detail+=f"\n{profile['manufacturer']} {profile['model']} · universe {fixture['universe']} · start {fixture['address']}"
            detail+="\n"+", ".join(f"{name} {low}–{high}" for name,(low,high) in permit["attribute_ranges"].items())
        else:
            detail+="\nRead-only RDM · discovery and GET"
        messagebox.showinfo("Signed engineering scope",detail,parent=window)
        reviewed=(selected,raw)
        status.set("Permit reviewed. Verify the isolated line before selecting Arm / start scan.")

    def start():
        nonlocal session,scope,rdm_running,reviewed
        if session or rdm_running or getattr(app,"commissioning_active",False) or not authorized():
            status.set("Start in blackout with hardware permission and all other output disconnected.")
            return
        device=rows.get(selection.get())
        if not device or not reviewed or reviewed[0]!=selection.get():
            status.set("Review a signed permit for the selected USB interface first.")
            return
        approved=reviewed
        if not messagebox.askyesno("Isolated line",
                    "Confirm the production line is disconnected and only the reviewed test equipment is connected.",
                    parent=window):
            return
        if reviewed is not approved or selection.get()!=approved[0] or not authorized():
            status.set("The selected interface or authorization changed. Review the permit again.")
            return
        try:
            raw=approved[1]
            reviewed=None
            scope,connection=connect_permitted(raw,device,authorized)
            app.commissioning_active=True
            recorded.append({"event":"engineering session opened","review_id":scope["review_id"],
                             "case_serial":scope["case_serial"],"scope":scope["kind"]})
            if scope["kind"]=="read-only-rdm":
                rdm_running=True
                cancel_rdm.clear()
                status.set("Read-only RDM discovery is running on the isolated line.")
                def scan_rdm():
                    outcome=None
                    try:
                        deadline=monotonic()+30
                        expires=datetime.fromisoformat(scope["expires"])
                        def exchange(packet):
                            expired=datetime.now(timezone.utc)>=expires
                            if (cancel_rdm.is_set() or expired or monotonic()>deadline) and packet[20:23]!=b"\x10\0\x03":
                                raise TimeoutError("RDM scan exceeded the 30-second engineering budget")
                            return connection.exchange(packet)
                        client=RdmDiscovery(connection.controller_uid,exchange)
                        found=collect(client,scope.get("profiles",[]))
                        conflicts=overlaps(found)
                        outcome=[{"uid":f"{row.uid:012X}","info":row.info,"sensors":row.sensors,
                                     "issue":row.issue,"conflict":row.uid in conflicts,
                                     "profiles":[p["model"] for p in row.candidates]} for row in found]
                    except (OSError,ValueError,RuntimeError) as exc:
                        outcome=str(exc)
                    finally:
                        try:
                            connection.port.close()
                        finally:
                            result.put(outcome or [])
                Thread(target=scan_rdm,daemon=True,name="Engineering RDM").start()
            else:
                session=connection
                session.arm()
                status.set("Armed at the fixture-safe frame. Individual tests are brief pulses.")
        except (OSError,ValueError,RuntimeError,ImportError,KeyError) as exc:
            stop()
            status.set(str(exc))

    def test(from_programmer=False):
        current=session
        if current is None:
            return
        names=", ".join(scope["attribute_ranges"])
        name=simpledialog.askstring("Reviewed attribute",names,parent=window)
        if not name or name not in scope["attribute_ranges"]:
            return
        try:
            if from_programmer:
                targets=tuple(app.programmer_targets())
                if len(targets)!=1:
                    raise ValueError("Select exactly one matching fixture in Programmer")
                value=reviewed_programmer_value(app.patch,scope,targets[0],name,app.master.get())
                if not messagebox.askyesno("Send one programmer test value",
                        f"Send a brief test of {name} at {value} for {targets[0]}?",parent=window):
                    return
                if (session is not current or tuple(app.programmer_targets())!=targets
                        or reviewed_programmer_value(app.patch,scope,targets[0],name,app.master.get())!=value):
                    raise ValueError("The requested programmer state changed during confirmation")
            else:
                low,high=scope["attribute_ranges"][name]
                value=simpledialog.askinteger("Reviewed value",f"{name} ({low}–{high})",
                                              minvalue=low,maxvalue=high,parent=window)
            if value is None or session is not current:
                return
            session.test_attribute(name,value,confirmed=True)
            recorded.append({"event":"manual pulse","attribute":name,"value":value,
                             "source":"programmer" if from_programmer else "direct entry"})
            window.after(200,lambda:current.blackout() if session is current else None)
        except (ValueError,RuntimeError,OSError) as exc:
            stop()
            status.set(str(exc))

    def poll():
        nonlocal rdm_running
        if rdm_running:
            if not authorized():
                cancel_rdm.set()
            try:
                rows_found=result.get_nowait()
            except Empty:
                pass
            else:
                rdm_running=False
                app.commissioning_active=False
                recorded.append({"event":"Read-only RDM","responders":rows_found})
                status.set(f"{len(rows_found)} responses. Export the evidence report for details."
                           if isinstance(rows_found,list) else rows_found)
        if session is not None:
            info=session.diagnostics()
            if info["fault"] or not authorized():
                stop()
                status.set(info["fault"] or "Authorization expired; output disarmed.")
            else:
                session.idle_heartbeat()
                state="SAFE / BLACKOUT" if info["blackout_latched"] else "MANUAL TEST"
                status.set(f"{state} · host writes {info['packets_written']} · errors {info['write_errors']} · "
                           f"{info['host_write_hz'] or '—'} Hz · analyzer measurement required")
        window.after(100,poll)

    def close():
        if rdm_running:
            status.set("Wait for the bounded RDM scan to close its port.")
            return
        stop()
        app.commissioning_stop=None
        window.destroy()

    app.commissioning_stop=stop
    footer=ttk.Frame(panel)
    footer.pack(fill="x")
    for index,(label,action) in enumerate((("Scan USB inventory",scan),("Export evidence draft",export),
            ("Review signed permit",review),("Arm / start scan",start),("Test one attribute",test),
            ("Test programmer value",lambda:test(True)),("Blackout / disarm",stop))):
        ttk.Button(footer,text=label,command=action).grid(row=index//2,column=index%2,sticky="ew")
    window.protocol("WM_DELETE_WINDOW",close)
    window.after(100,poll)
    fit_dialog(window,app.r)
    return window
