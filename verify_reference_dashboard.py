"""Exercise the dashboard with a local, disarmed preview show."""
import argparse
import sys
import time
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch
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
        d.show_workspace("Enterprise programmer")
        root.update()
        app.pattern.set("Circle")
        app.set_black(False)
        assert app.render_stage()
        geometry=app.stage.find_withtag("preview-layout")
        markers=app.stage.find_withtag("preview-marker")
        assert geometry and markers and app.render_stage()
        assert app.stage.find_withtag("preview-layout")==geometry
        assert app.stage.find_withtag("preview-marker")==markers
        app.pattern.set("Static")
        app.open_dashboard()
        root.update()
        with patch.object(app,"render_stage",wraps=app.render_stage) as hidden_stage:
            root.after(200,root.quit)
            root.mainloop()
            hidden_stage.assert_not_called()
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
        for width,height in ((1536,1024),(1152,768),(800,600),(1024,768),(1280,720),(1366,768),(1440,900)):
            root.geometry(f"{width}x{height}+0+0")
            root.update()
            d.rebuild()
            d.render_beams()
            root.update()
            assert (d.winfo_width(),d.winfo_height())==(width,height)
            if width<1100 or height<700:
                assert d.compact_bar.winfo_ismapped()
                controls={child.cget("text"):child for child in d.compact_bar.winfo_children()
                          if isinstance(child,ttk.Button)}
                for label in ("GO","STOP","BLACKOUT","Programmer","Executors"):
                    child=controls[label]
                    assert child.winfo_ismapped()
                    assert child.winfo_x()+child.winfo_width()<=width
                    assert child.winfo_y()+child.winfo_height()<height
                app.set_black(False)
                controls["GO"].invoke()
                assert app.active_cue in app.cues
                controls["BLACKOUT"].invoke()
                assert app.patch.blackout and not app.armed
                controls["BLACKOUT"].invoke()
                assert app.patch.blackout
            else:
                assert not d.compact_bar.winfo_ismapped()
            if output and width in (800,1152,1536):
                root.update_idletasks()
                time.sleep(.15)
                x,y=d.winfo_rootx(),d.winfo_rooty()
                ImageGrab.grab(bbox=(x,y,x+width,y+height)).save(output/f"application-{width}.png")
        root.geometry("800x600+0+0")
        root.update()
        baseline=float(root.tk.call("tk","scaling"))
        for multiplier in (1,1.25,1.5,1.75,2):
            root.tk.call("tk","scaling",baseline*multiplier)
            d.rebuild()
            root.update()
            assert (d.offset[1]+d.HEIGHT*d.scale_factor)<=600.01
            assert d.compact_bar.winfo_reqwidth()<=800
        root.tk.call("tk","scaling",baseline)
        if output:
            for tab in d.tabs.tabs():
                caption=d.tabs.tab(tab,"text")
                if caption in ("Live control","Fixture patch","Output / integrations","Fixture intelligence"):
                    continue
                d.show_workspace(caption)
                root.update()
                x,y=root.winfo_rootx(),root.winfo_rooty()
                ImageGrab.grab(bbox=(x,y,x+800,y+600)).save(output/f"workspace-{caption.replace(' / ','-')}.png")
        assert not failures,failures
        print("Dashboard and live safety controls passed at seven client sizes")
    finally:
        app.quit()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--screenshots",type=Path)
    verify(parser.parse_args().screenshots)
