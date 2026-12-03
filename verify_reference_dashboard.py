"""Exercise the dashboard with a local, disarmed preview show."""
import argparse
import sys
import time
import tkinter as tk
from pathlib import Path

from enterprise_console import EnterpriseConsole
from patch_engine import Fixture


def seed(app):
    names=("MH-01","MH-02","MH-03","MH-04","WASH-01","WASH-02","WASH-03",
           "PAR-01","PAR-02","BAR-01","BAR-02","SPOT-01")
    groups=("Moving Head",)*4+("Wash Lights",)*3+("LED Pars",)*2+("LED Bars",)*2+("Spots",)
    levels=(100,80,65,90,75,60,85,70,50,100,40,90)
    channels={name:i+1 for i,name in enumerate(("Dimmer","Pan","Tilt","Red","Green","Blue","Gobo","Focus"))}
    for i,(name,group,level) in enumerate(zip(names,groups,levels)):
        app.patch.add(Fixture(name,i//3+1,1+i%3*8,8,channels,group))
        rgb=((23,125,255),(0,155,255),(110,45,255),(180,215,255))[i%4]
        values=(round(level*255/100),128+(i-5)*8,190,*rgb)
        for field,value in zip(channels,values):
            app.patch.set_level([name],field,value)
    for slot,name in enumerate(("Praise","Worship","Sermon","Prayer","Altar Call","Outro")):
        key=(1,slot)
        app.cues[key]={name:dict(values) for name,values in app.patch.levels.items()}
        app.cue_names[key]=name
        app.cue_stack.append((1,slot,0))
    app.refresh_groups()
    app.refresh_table()


def verify(output=None):
    if sys.platform=="win32":
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    root=tk.Tk()
    failures=[]
    root.report_callback_exception=lambda _,error,trace:failures.append(error)
    app=EnterpriseConsole(root)
    try:
        assert not app.armed and app.patch.blackout and app.preview_remote.server is None
        root.geometry("1536x1024+36+4")
        root.attributes("-topmost",True)
        app.open_dashboard()
        d=app.reference_dashboard
        seed(app)
        root.update()
        app.set_black(False)
        d.rebuild()

        def click(x,y):
            px,py=map(round,d.coords_scaled(x,y))
            d.event_generate("<Motion>",x=px,y=py)
            d.event_generate("<Button-1>",x=px,y=py)
            d.event_generate("<ButtonRelease-1>",x=px,y=py)
            root.update()

        click(1196,801)
        assert app.master.get()<5
        app.master.set(100)
        click(63,713)
        assert 0<app.patch.levels["MH-01"]["Dimmer"]<255
        app.patch.set_level(["MH-01"],"Dimmer",255)
        d.choose_axis("Position","Tilt")
        click(63,708)
        assert 100<app.patch.levels["MH-01"]["Tilt"]<125
        d.set_attribute("Intensity")
        click(1093,885)
        assert app.patch.blackout
        click(1093,885)
        assert not app.patch.blackout and not app.armed
        click(749,883)
        assert app.active_cue==(1,0)
        click(419,51)
        assert not d.winfo_ismapped()
        app.open_dashboard()
        root.update()
        commands_before=len(d._tclCommands)
        for _ in range(20):
            d.last_key=None
            d.refresh()
        assert len(d._tclCommands)<=commands_before+1, "Dashboard redraw retained callbacks"
        if output:
            from PIL import ImageGrab
            output.mkdir(exist_ok=True,parents=True)
        for width,height in ((1536,1024),(1152,768)):
            root.geometry(f"{width}x{height}+36+4")
            root.update()
            d.rebuild()
            d.render_beams()
            root.update()
            assert (d.winfo_width(),d.winfo_height())==(width,height)
            if output:
                root.update_idletasks()
                time.sleep(.15)
                x,y=d.winfo_rootx(),d.winfo_rooty()
                ImageGrab.grab(bbox=(x,y,x+width,y+height)).save(output/f"application-{width}.png")
        assert not failures,failures
        print("Dashboard, windowed startup, blackout, GO, navigation and fixture/master faders passed at both sizes")
    finally:
        app.quit()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--screenshots",type=Path)
    verify(parser.parse_args().screenshots)
