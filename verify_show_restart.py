"""Exercise show preparation and recovery in separate application processes."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from enterprise_console import EnterpriseConsole
from patch_engine import Fixture
from show_recovery import recovery_directory, snapshots
from verify_workspaces import all_widgets


def prepare(app, project):
    app.patch.add(Fixture("Rehearsal dimmer",1,37,1,{"Dimmer":1}))
    app.patch.set_level(["Rehearsal dimmer"],"Dimmer",73)
    app.bank.set(2)
    store=next(w for w in all_widgets(app.r) if isinstance(w,ttk.Button)
               and w.cget("text")=="Store current look")
    selector=next(w for w in store.master.winfo_children() if isinstance(w,ttk.Combobox))
    selector.set("Choir")
    with patch("programming_panel.simpledialog.askinteger",return_value=4):
        store.invoke()
    assert app.cue_names[(2,3)]=="Choir"
    app.cue_stack.append((2,3,0))
    with patch("enterprise_console.filedialog.asksaveasfilename",return_value=str(project)):
        app.save_project()
    app.patch.set_level(["Rehearsal dimmer"],"Dimmer",119)
    app.autosave_due=time.monotonic()-.01
    app.autosave_tick()
    assert len(snapshots(recovery_directory(project)))==1


def recover(app, project):
    assert not app.armed and app.patch.blackout and not app.bench_connected
    snapshot=snapshots(recovery_directory(project))[0]
    with (patch("enterprise_console.filedialog.askopenfilename",side_effect=[str(project),str(snapshot)]),
          patch("enterprise_console.messagebox.askyesno",return_value=True)):
        app.recover_project()
    assert not app.armed and app.patch.blackout and not app.bench_connected
    assert app.cue_names[(2,3)]=="Choir" and app.cue_stack==[(2,3,0)]
    assert app.patch.levels["Rehearsal dimmer"]["Dimmer"]==119
    app.bank.set(2)
    assert app.live_vars[3].get()==0
    app.live_vars[3].set(46)
    app.bank.set(1)
    assert app.live_vars[3].get()==0
    app.bank.set(2)
    assert app.live_vars[3].get()==46
    app.fade_seconds.set(0)
    app.fade_out_seconds.set(0)
    app.go(3)
    app.advance_transition()
    assert app.active_cue==(2,3) and app.patch.blackout and not app.armed
    assert app.patch.levels["Rehearsal dimmer"]["Dimmer"]==73
    app.set_black(False)
    assert not app.patch.blackout and not app.armed
    app.set_black(True)
    assert app.patch.blackout and not app.armed
    print("Fresh process verified autosave recovery, Choir, bank 2 executor 4, cue playback and disarmed blackout.")


def launch(phase, project):
    root=tk.Tk()
    app=EnterpriseConsole(root)
    try:
        (prepare if phase=="prepare" else recover)(app,project)
    finally:
        app.quit()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--phase",choices=("prepare","recover"))
    parser.add_argument("--project",type=Path)
    args=parser.parse_args()
    if args.phase:
        launch(args.phase,args.project)
    else:
        with tempfile.TemporaryDirectory(prefix="pulse-restart-") as work:
            project=Path(work)/"rehearsal.json"
            for phase in ("prepare","recover"):
                subprocess.run([sys.executable,__file__,"--phase",phase,"--project",str(project)],
                               check=True,timeout=30)
