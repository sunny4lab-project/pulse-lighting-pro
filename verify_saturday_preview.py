"""State checks for the guided patch and focused rehearsal window."""
import argparse
import json
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from enterprise_console import EnterpriseConsole
from rehearsal_controls import open_rehearsal
from verify_priority_controls import widget


def verify(output=None):
    root=tk.Tk()
    app=EnterpriseConsole(root)
    try:
        tabs=next(w for w in root.winfo_children() if isinstance(w,ttk.Notebook))
        profile=next(tabs.nametowidget(tab) for tab in tabs.tabs() if tabs.tab(tab,"text")=="Fixture Intelligence")
        button=widget(profile,ttk.Button,"Add Lights from verified profile")
        with patch("workspace_panels.messagebox.showerror") as error:
            button.invoke()
            assert error.called and not app.patch.fixtures
        editor=widget(profile,tk.Text)
        editor.delete("1.0","end")
        editor.insert("1.0",json.dumps({"model":"Acceptance head","footprint":16,
                                      "channels":{"Dimmer":1,"Pan":2,"Tilt":3}}))
        with (patch("workspace_panels.messagebox.askyesno",return_value=True),
              patch("tkinter.simpledialog.askinteger",side_effect=[3,2]),
              patch("tkinter.simpledialog.askstring",return_value="Choir"),
              patch("workspace_panels.messagebox.showinfo")):
            button.invoke()
        fixtures=list(app.patch.fixtures.values())
        assert [(f.universe,f.address,f.group) for f in fixtures]==[(2,1,"Choir"),(2,17,"Choir"),(2,33,"Choir")]
        assert "Choir" in app.director_group_picker.cget("values")
        app.patch.set_level([fixtures[0].name],"Dimmer",90)
        app.cue_names[(1,0)]="Choir"
        app.store(0)
        app.cue_stack=[(1,0,0)]
        app.open_reference_dashboard_for_testing()
        win=open_rehearsal(app)
        root.update()
        assert win.grab_current()==win and not app.armed
        widget(win,ttk.Button,"GO").invoke()
        assert app.active_cue==(1,0)
        widget(win,ttk.Button,"Restore preview").invoke()
        assert not app.patch.blackout and not app.armed
        widget(win,ttk.Button,"BLACKOUT").invoke()
        assert app.patch.blackout
        if output:
            from PIL import ImageGrab
            output.parent.mkdir(parents=True,exist_ok=True)
            win.attributes("-topmost",True)
            root.update()
            x,y=win.winfo_rootx(),win.winfo_rooty()
            ImageGrab.grab(bbox=(x,y,x+win.winfo_width(),y+win.winfo_height())).save(output)
        widget(win,ttk.Button,"Return to Professional controls").invoke()
        assert not win.winfo_exists()
        app.auto_mode.set("Auto")
        app.audio.rate=48000
        with (patch.object(app.audio,"stream",object()),patch.object(app.audio,"poll",return_value=None),
              patch.object(app.audio,"connection",return_value="Disconnected")):
            app.auto_tick()
            assert app.director_look is None and app.director.mode=="Manual"
        print("Guided patch, Easy cue recall and blackout, Professional return, and audio-loss fallback passed.")
    finally:
        app.quit()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--screenshot",type=Path)
    args=parser.parse_args()
    if args.screenshot and sys.platform=="win32":
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    verify(args.screenshot)
