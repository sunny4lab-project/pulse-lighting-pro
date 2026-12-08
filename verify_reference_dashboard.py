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
from window_layout import window_dpi, work_area


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def native_window_checks(root,app,dashboard):
    """Exercise the window-manager and compact controls on the running Windows app."""
    def button(parent,text):
        return next(widget for widget in descendants(parent)
                    if isinstance(widget,ttk.Button) and widget.cget("text")==text)

    dpi=window_dpi(root)
    dashboard.show_workspace("Settings")
    root.update()
    settings=dashboard.tabs.nametowidget(dashboard.tabs.select())
    button(settings,"Maximize").invoke()
    root.update()
    assert root.state()=="zoomed"
    button(settings,"Restore").invoke()
    root.update()
    assert root.state()=="normal"
    button(settings,"Fullscreen").invoke()
    root.update()
    assert root.attributes("-fullscreen")
    button(settings,"Fullscreen").invoke()
    root.update()
    assert not root.attributes("-fullscreen")
    button(settings,"Fit to Screen").invoke()
    root.update()
    left,top,right,bottom=work_area(root)
    assert root.winfo_width()<=right-left and root.winfo_height()<=bottom-top
    root.geometry("800x600+0+0")
    dashboard.show_workspace("Enterprise programmer")
    root.update()
    nav=next(widget for widget in descendants(root) if isinstance(widget,ttk.Button)
             and widget.cget("style")=="Nav.TButton")
    assert len(nav.cget("text"))==1
    compact=button(root,"Attributes / fixtures")
    previous=app.attribute_panel.winfo_ismapped()
    compact.invoke()
    root.update()
    assert app.attribute_panel.winfo_ismapped()!=previous
    app.zoom_stage(1.5)
    app.stage_offset=(80,30)
    button(app.stage.master,"Fit").invoke()
    assert (app.stage_zoom,app.stage_offset)==(1.0,(0,0))
    root.geometry("480x600+0+0")
    root.update()
    strip=next(widget for widget in app.executor_shell.winfo_children() if isinstance(widget,tk.Canvas))
    assert strip.xview()[1]<1
    strip.xview_moveto(1)
    assert strip.xview()[0]>0
    root.geometry("800x600+0+0")
    root.update()
    from hardware_diagnostics import open_diagnostics
    dialog=open_diagnostics(app,lambda:None)
    root.update()
    left,top,right,bottom=work_area(root)
    assert left<=dialog.winfo_rootx()<=right-dialog.winfo_width()
    assert top<=dialog.winfo_rooty()<=bottom-dialog.winfo_height()
    dialog.tk.call(dialog.protocol("WM_DELETE_WINDOW"))
    print(f"Native Windows window-manager checks passed at {dpi} DPI")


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
        app.open_reference_dashboard_for_testing()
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
        app.open_reference_dashboard_for_testing()
        root.update()
        with patch.object(app,"render_stage",wraps=app.render_stage) as hidden_stage:
            root.after(200,root.quit)
            root.mainloop()
            hidden_stage.assert_not_called()
        app.set_black(False)
        d.rebuild()
        app.pattern.set("Circle")
        assert d.render_beams()
        heads=d.find_withtag("stage-head")
        haze_item=d.haze_item
        assert heads and d.render_beams()
        assert d.find_withtag("stage-head")==heads and d.haze_item==haze_item
        app.pattern.set("Static")
        previous_clocks=d.clock_items
        d.started-=2
        d.refresh()
        assert d.clock_items==previous_clocks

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
        app.open_reference_dashboard_for_testing()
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
                master=next(child for child in d.compact_bar.winfo_children() if isinstance(child,ttk.Spinbox))
                status=next(child for child in d.compact_bar.winfo_children() if isinstance(child,ttk.Button)
                            and child.cget("textvariable")==str(d.compact_status))
                assert master.winfo_ismapped() and status.winfo_ismapped()
                assert str(master.get())==str(app.master.get()) and d.compact_status.get()=="DISARMED"
                app.set_black(False)
                controls["GO"].invoke()
                assert app.active_cue in app.cues
                controls["STOP"].invoke()
                assert app.transition is None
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
        if sys.platform=="win32":
            native_window_checks(root,app,d)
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
