"""Exercise the real Tk workspaces with dialog stubs and simulated lighting."""
import tempfile
import time
import tkinter as tk
from contextlib import contextmanager
from itertools import chain, repeat
from pathlib import Path
from tkinter import ttk
from unittest.mock import Mock, patch

from bench_output import BenchSession
from enterprise_console import EnterpriseConsole
from enterprise_pool import EnterprisePatch
from patch_engine import Fixture
import stage3d


def all_widgets(widget):
    for child in widget.winfo_children():
        yield child
        yield from all_widgets(child)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


@contextmanager
def beams_seen(app,gpu):
    """Every beam the 3D stage draws, as [(path, resolved beam state)]. ``gpu``: True for the graphics card's path,
    False for the plain one. Both draw from the same state, and both are observed whichever is asked for."""
    seen=[]
    def watch(path):
        return lambda *args,**_kw: seen.append((path,args[7]))
    before=app.stage_renderer.get()
    app.stage_renderer.set("GPU" if gpu else "Vector")
    try:
        with patch.object(app,"draw_beam_3d",side_effect=watch("canvas")), patch.object(app,"collect_gpu_fixture",side_effect=watch("gpu")):
            app.stage_render_key=None
            yield seen
    finally:
        app.stage_renderer.set(before)
        app.stage_render_key=None


def beam_paths(app):
    """The drawing paths this computer has: always the plain one, and the graphics card's where it works."""
    before=app.stage_renderer.get()
    app.stage_renderer.set("GPU")
    try:
        return (False,True) if app.gpu_renderer() is not None else (False,)
    finally:
        app.stage_renderer.set(before)


def set_mapping(button,*values):
    fields=[widget for widget in button.master.winfo_children() if isinstance(widget,ttk.Entry)]
    require(len(fields)==len(values),"Unexpected integration mapping fields")
    for field,value in zip(fields,values):
        field.delete(0,tk.END)
        field.insert(0,str(value))
    button.invoke()


def verify_bench_clock():
    patch=EnterprisePatch()
    patch.add(Fixture("Bench",1,1,1,{"Dimmer":1}))
    patch.set_level(["Bench"],"Dimmer",120)
    patch.blackout=False
    writes=[]
    port=Mock()
    def write(packet):
        writes.append((time.monotonic(),packet[5]))
        return len(packet)
    port.write.side_effect=write
    bench=BenchSession(patch,port,1)
    # Collect leftover cyclic garbage here, on the GUI thread, and keep the cycle
    # collector out of the timed window. Otherwise a collection that happens to run
    # on the worker can finalize Tk variables, which waits up to a second for a GUI
    # thread this check deliberately blocks: interpreter noise, not bench timing.
    import gc
    gc.collect()
    gc.disable()
    bench.start(bench_confirmed=True)
    try:
        bench.submit(patch,100)
        before=time.monotonic()
        time.sleep(.75)
        resumed=time.monotonic()
        during=[(stamp,value) for stamp,value in writes if before<=stamp<resumed]
        require(sum(value==120 for _,value in during)>=3,"Worker stalled with the GUI thread")
        require(during[-1][1]==0,"Watchdog did not send zero before GUI resumed")
        print(f"Mock bench wrote {len(during)} frames while Tk was blocked; final slot was zero")
    finally:
        gc.enable()
        bench.close()


def verify():
    root=tk.Tk()
    errors=[]
    root.report_callback_exception=lambda _,error,trace:errors.append(error)
    app=EnterpriseConsole(root)
    notebook=next(widget for widget in root.winfo_children() if isinstance(widget,ttk.Notebook))
    controls={widget.cget("text"):widget for widget in all_widgets(root)
              if isinstance(widget,(ttk.Button,ttk.Checkbutton))}
    workspaces={
        "Dashboard":"Dashboard",
        "Programmer":"Enterprise programmer","Live":"Performance Deck","Executors":"Live Console",
        "Patch":"Patch Manager",
        "Fixtures":"Fixtures","Visualizer":"Enterprise programmer","Timeline":"Timeline",
        "Show Control":"Show Control",
        "Effects":"Effects Engine","Hardware":"Network Center","Scenes":"Scenes and Cues",
        "Shows":"Show Manager","Settings":"Settings","Integrations":"Integration Center",
    }
    def internal_workspace(caption):
        notebook.select(next(tab for tab in notebook.tabs() if notebook.tab(tab, "text") == caption))
        root.update()

    try:
        root.update()
        require(root.state()=="normal" and not root.attributes("-fullscreen"), "Expected windowed startup")
        require(not app.armed and app.patch.blackout and app.preview_remote.server is None,
                "Expected hardware disarmed, preview blackout and remote disabled")
        controls["Visualizer"].invoke()
        deadline=time.monotonic()+.6
        while time.monotonic()<deadline:
            root.update()
            time.sleep(.01)
        require(app.stage.find_withtag("preview-layout"),
                "Visualizer opened before the Dashboard stayed blank (hidden Dashboard canvas took the frames)")
        for name, tab in workspaces.items():
            controls[name].invoke()
            root.update()
            require(notebook.tab(notebook.select(),"text")==tab, f"Navigation failed for {name}")
            require(bool(app.executor_shell.winfo_manager())==(name!="Visualizer"), "Visualizer panels did not toggle")
            require(not app.legacy_header.winfo_ismapped(), "Legacy controls leaked into enterprise")
        # The Integration Center is the one entry to external control; the raw pages stay internal.
        assert not {"Legacy", "Director", "Remote", "Discovery", "Groups"}.intersection(controls)
        internal_workspace("Individual / Groups")
        app.fields["Offsets"].set("Dimmer:1,Pan:2,Tilt:3,Red:4,Green:5,Blue:6")
        controls["Add fixture"].invoke()
        fixture="Head 1"
        require(fixture in app.patch.fixtures, "Fixture action did not update patch")
        require("Front" in app.groups.cget("values"), "Fixture group dropdown did not refresh")
        app.open_dashboard()
        root.update()
        require(app.dashboard_stage.winfo_ismapped() and not hasattr(app, "reference_dashboard"),
                "Dashboard opened an obsolete production surface")
        require(app.render_stage(app.dashboard_stage) is True or bool(app.dashboard_stage.find_all()),
                "Dashboard did not render the shared patch")
        edit_stage = [w for w in all_widgets(app.dashboard_stage.master)
                      if isinstance(w, ttk.Button) and w.cget("text").startswith("Edit stage")]
        require(len(edit_stage) == 1, "Dashboard has no operator entry to the stage editor")
        edit_stage[0].invoke()
        root.update()
        require(app.reference_dashboard.winfo_ismapped(), "Edit stage did not open the stage view")
        app.reference_dashboard.show_workspace("Dashboard")
        root.update()
        require(not app.reference_dashboard.winfo_ismapped(), "Stage view did not close")
        root.focus_force(); root.update(); root.event_generate("<F12>")
        root.update()
        require(app.reference_dashboard.winfo_ismapped(), "F12 did not open the stage view")
        app.reference_dashboard.show_workspace("Dashboard")
        root.update()
        controls["Fixtures"].invoke()
        root.update()
        fixture_page = notebook.nametowidget(notebook.select())
        fixture_table = next(widget.fixture_console["table"] for widget in all_widgets(fixture_page)
                             if hasattr(widget, "fixture_console"))
        fixture_table.selection_set(fixture)
        root.update()
        require(app.programmer_targets() == (fixture,), "Fixture table did not update programmer targets")
        center = next(widget for widget in all_widgets(fixture_page)
                      if isinstance(widget, ttk.Button) and widget.cget("text") == "⊙ Center")
        center.invoke()
        require(app.patch.levels[fixture]["Pan"] == 128 and app.patch.levels[fixture]["Tilt"] == 128,
                "Center did not write the shared patch")
        controls["Patch"].invoke()
        root.update()
        patch_panel=notebook.nametowidget(notebook.select())
        patch_universe=next(widget for widget in all_widgets(patch_panel) if isinstance(widget,ttk.Spinbox))
        assigned,_=app.patch_workspace.cards["Assigned addresses"]
        selected,_=app.patch_workspace.cards["Selected universe"]
        patch_universe.set("2")
        root.update()
        require(selected.cget("text")=="U02" and assigned.cget("text")=="0 / 512",
                "Patch map did not follow universe control")
        patch_universe.set("1")
        root.update()
        require(assigned.cget("text")=="16 / 512","Patch map footprint differs from the fixture")
        require(len(app.patch_workspace.table.get_children())==1,"Patch assignments did not list the fixture")
        app.target.set("Front")
        app.attributes["Dimmer"].set(180)
        app.apply_attribute("Dimmer")
        app.attributes["Tilt"].set(32896)
        app.apply_attribute("Tilt")
        require(app.patch.levels[fixture]["Dimmer"]==180,"Attribute programming failed")
        controls["Scenes"].invoke()
        with patch("programming_panel.colorchooser.askcolor",return_value=((240,120,60),"#f0783c")):
            controls["Pick color"].invoke()
        controls["Undo"].invoke()
        require(app.patch.levels[fixture]["Red"]==0,"Undo did not restore color")
        controls["Redo"].invoke()
        require(app.patch.levels[fixture]["Red"]==240,"Redo did not restore color")
        panel=notebook.nametowidget(notebook.select())
        palette=next(widget for widget in all_widgets(panel)
                     if isinstance(widget,ttk.Combobox) and getattr(widget,"pulse_role","")=="palette name")
        palette.set("Amber")
        controls["Store palette"].invoke()
        app.patch.levels[fixture]["Red"]=0
        controls["Recall palette"].invoke()
        require(app.patch.levels[fixture]["Red"]==240,"Palette recall failed")
        controls["Set group master"].invoke()
        require(app.group_masters["Front"]==100,"Group master was not applied")
        app.store(0)
        app.map_integration("atem","program/2",1,0)
        controls["Add cue"].invoke()
        require(app.cue_stack==[(1,0,2.0)],"Cue stack entry was not stored")
        app.fade_seconds.set(0)
        app.fade_out_seconds.set(0)
        app.patch.levels[fixture]["Dimmer"]=0
        controls["Stack GO"].invoke()
        app.advance_transition()
        require(app.patch.levels[fixture]["Dimmer"]==180,"Cue playback did not update fixture")
        controls["Executors"].invoke()
        root.update()
        live_panel=notebook.nametowidget(notebook.select())
        faders=app.live_faders
        require(len(faders)==10 and all(fader.winfo_ismapped() for fader in faders),
                "Expected all ten executor faders to be visible")
        for slot,fader in enumerate(faders):
            fader.set(20+slot)
        root.update()
        require([app.faders[(1,slot)] for slot in range(10)]==list(range(20,30)),
                "A live executor fader did not update its bank")
        app.bank.set(2)
        root.update()
        require(all(var.get()==0 for var in app.live_vars),"Changing bank retained the previous faders")
        app.bank.set(1)
        root.update()
        require([var.get() for var in app.live_vars]==list(range(20,30)),"Bank switching lost fader values")
        app.faders.clear()
        app.sync_faders()
        controls["Programmer"].invoke()
        root.update()
        clipped=[widget.cget("text") for widget in all_widgets(app.executor)
                 if isinstance(widget,ttk.Button) and not widget.winfo_ismapped()]
        require(not clipped,f"Programmer executor buttons are clipped: {len(clipped)} ({', '.join(sorted(set(clipped)))}) in a window of "
                f"{root.winfo_width()}x{root.winfo_height()}, screen {root.winfo_screenwidth()}x{root.winfo_screenheight()}, "
                f"Tk scaling {float(root.tk.call('tk','scaling')):.2f}, strip on screen: {bool(app.executor_shell.winfo_ismapped())}")
        other=Fixture("Head 2",2,1,16,app.patch.fixtures[fixture].channels,"Rear")
        app.patch.add(other)
        app.refresh_table()
        app.fixture_pool.group("All")
        app.fixture_pool.buttons[fixture].invoke()
        require(app.programmer_targets()==(fixture,),"Fixture tile did not select its fixture")
        app.fixture_pool.choose("Head 2",toggle=True)
        require(set(app.programmer_targets())=={fixture,"Head 2"},"Fixture tile multi-selection failed")
        app.fixture_pool.choose("Head 2",toggle=True)
        dial=app.attribute_panel.knobs["Dimmer"]
        root.update()
        if not dial.winfo_ismapped():
            controls["Attributes / fixtures"].invoke()
            root.update()
        require(dial.winfo_ismapped(),"Attribute pane could not be opened in the current layout")
        dial.event_generate("<Button-1>",x=dial.winfo_width()-6,y=round(dial.face()[1]))
        dial.event_generate("<ButtonRelease-1>",x=dial.winfo_width()-6,y=round(dial.face()[1]))
        require(app.patch.levels[fixture]["Dimmer"]==64 and app.patch.levels["Head 2"]["Dimmer"]==0,
                "Dial did not program only the selected fixture")
        pad=app.attribute_panel.xy
        pad.event_generate("<Button-1>",x=pad.winfo_width()//2,y=pad.winfo_height()//2)
        pad.event_generate("<ButtonRelease-1>",x=pad.winfo_width()//2,y=pad.winfo_height()//2)
        require(abs(app.patch.levels[fixture]["Pan"]-128)<=1 and abs(app.patch.levels[fixture]["Tilt"]-128)<=1,
                "Position pad did not update the selected pan and tilt")
        app.program_attributes({"Dimmer":180})
        with patch("enterprise_console.simpledialog.askstring",return_value="Opening"):
            app.rename_cue(0)
        from integration_monitor import open_monitor
        integration_window = open_monitor(app)
        root.update()
        require(integration_window.winfo_exists(),"Integration Monitor did not open")
        integration_window.destroy()
        app.output_monitor.refresh()
        require(app.output_monitor.cues.item("1:0","values")[0]=="Opening",
                "Cue name is absent from output monitor")
        require(float(app.output_monitor.bars[0][1].cget("value"))==16 and
                float(app.output_monitor.bars[1][1].cget("value"))==16,
                "Output monitor does not reflect patched addresses")
        app.programmer_faders[0].set(42)
        require(app.live_faders[0].variable.get()==42,"Programmer and Live deck faders disagree")
        flash=next(widget for widget in all_widgets(app.executor) if isinstance(widget,ttk.Button)
                   and widget.cget("text")=="FLASH")
        flash.event_generate("<ButtonPress-1>",x=4,y=4)
        require((1,0) in app.flashes,"FLASH did not reach shared playback")
        flash.event_generate("<ButtonRelease-1>",x=4,y=4)
        require(not app.flashes,"FLASH remained active after release")
        app.patch.blackout=False
        require(app.stage_view.get()=="3D","Visualizer did not open in the Figma perspective view")
        app.render_stage()
        require(app.stage_hits and getattr(app,"stage_camera",None) is not None,"3D stage did not render")
        stage_buttons={w.cget("text"):w for w in all_widgets(app.stage.master) if isinstance(w,ttk.Button)}
        for full,short in (("Fit stage","Fit"),("Perspective","3D")):
            if short in stage_buttons and full not in stage_buttons:
                stage_buttons[full]=stage_buttons[short]       # the short caption on a narrow stage pane
        require({"Perspective","Top","Front","Grid","Fit stage","−","+"}<=set(stage_buttons),
                "Visualizer is missing Figma view controls")
        for gpu in beam_paths(app):
            path="gpu" if gpu else "canvas"
            with beams_seen(app,gpu) as seen:
                app.master.set(50)
                app.render_stage()
                require(seen and {p for p,_state in seen}=={path},f"The 3D stage did not draw through the {path} path")
                require(abs(seen[0][1][3]-90/255)<1e-6,f"3D beam ({path}) does not reflect shared fixture and master intensity")
                app.master.set(100)
        empty=next((x,y) for x,y in ((5,5),(8,app.stage.winfo_height()-8),(app.stage.winfo_width()-8,8))
                   if all((hx-x)**2+(hy-y)**2>144 for _,hx,hy in app.stage_hits))
        app.stage.event_generate("<Button-1>",x=empty[0],y=empty[1])
        app.stage.event_generate("<B1-Motion>",x=empty[0]+60,y=empty[1]+20)
        app.stage.event_generate("<ButtonRelease-1>",x=empty[0]+60,y=empty[1]+20)
        require(app.stage_orbit!=stage3d.DEFAULT_ORBIT,"Dragging the 3D stage did not orbit the camera")
        stage_buttons["+"].invoke()
        require(app.stage_zoom>1 and app.stage_zoom_label.cget("text")=="125%","Zoom bar did not zoom")
        stage_buttons["Fit stage"].invoke()
        require(app.stage_orbit==stage3d.DEFAULT_ORBIT and app.stage_zoom==1,"Fit stage did not reset the camera")
        stage_buttons["Grid"].invoke()
        require(not app.stage_grid.get(),"Grid toggle did not switch")
        stage_buttons["Grid"].invoke()
        stage_buttons["Top"].invoke()
        require(app.stage_view.get()=="Top","Top view button did not switch")
        app.render_stage()
        count=len(app.stage.find_withtag("all"))
        ids=app.stage.find_withtag("all")
        require(app.stage_hits and count>0,"Stage did not render a patched fixture")
        app.render_stage()
        require(app.stage.find_withtag("all")==ids,"Static stage redrew unchanged")
        with patch("enterprise_console.draw_effects") as draw:
            app.master.set(50)
            app.render_stage()
            require(abs(draw.call_args_list[0].args[4][3]-90/255)<1e-6,
                    "Stage beam does not reflect shared fixture and master intensity")
            draw.reset_mock()
            controls["BLACKOUT"].invoke()
            app.render_stage()
            require(draw.call_count==2 and all(call.args[4][3]==0 for call in draw.call_args_list),
                    "Global blackout left a visible beam")
        app.stage_view.set("3D")
        for gpu in beam_paths(app):
            with beams_seen(app,gpu) as seen:
                app.render_stage()
                require(len(seen)==2 and all(state[3]==0 for _path,state in seen),
                        f"Global blackout left a visible 3D beam ({'gpu' if gpu else 'canvas'} path)")
        print("3D beams checked on: "+", ".join("graphics card" if g else "canvas" for g in beam_paths(app)))
        controls["Visualizer"].invoke()
        panels=app.visualizer_panels
        for _ in range(3):
            root.update()
        require(panels.tools.winfo_ismapped() and panels.saved.winfo_ismapped(),
                "Visualizer side panels are not shown in the Visualizer workspace")
        app.patch.blackout=False
        app.stage_render_key=None
        app.render_stage()
        name,x,y=app.stage_hits[0]
        app.stage.event_generate("<Button-1>",x=int(x),y=int(y))
        app.stage.event_generate("<ButtonRelease-1>",x=int(x),y=int(y))
        panels.refresh()
        require(app.inspected_fixture==name and panels.inspector_title.cget("text")==name
                and panels.inspector_values["Patch"].cget("text").startswith("U"),
                "Clicking a fixture did not fill the Fixture inspector")
        group=app.patch.fixtures[name].group
        layer=[w for w in all_widgets(panels.layer_rows) if isinstance(w,ttk.Checkbutton)
               and str(w.cget("text")).startswith(group+" ·")]
        require(len(layer)==1,"Stage layers has no row for the fixture group")
        layer[0].invoke()
        app.render_stage()
        require(all(hit[0] not in app.patch.group(group) for hit in app.stage_hits if hit),
                "Hiding a layer left its fixtures on stage")
        hidden_hits=len(app.stage_hits)
        panels.save_view("Hidden group")
        app.stage_hidden_groups.clear()
        app.stage_view.set("Top")
        panels.save_view("Plan")
        panels.refresh()
        root.update()
        main_hits=list(app.stage_hits)
        panels.thumbnail_due=0
        panels.refresh_views()
        require(app.stage_hits==main_hits and app.last_stage_canvas is app.stage,
                "Rendering saved view thumbnails disturbed the main stage")
        require(all(canvas.find_all() for canvas,_ in panels.thumbnails),"Saved view thumbnails are empty")
        panels.apply_view(app.stage_views[0])
        app.render_stage()
        require(app.stage_view.get()=="3D" and group in app.stage_hidden_groups and len(app.stage_hits)==hidden_hits,
                "Recalling a saved view did not restore camera and layers")
        panels.apply_view(app.stage_views[1])
        saved_views=list(app.stage_views)
        panels.open_fixture_controls()
        root.update()
        require(not panels.tools.winfo_ismapped() and app.programmer_selected.get()
                and name in app.programmer_targets(), "Open fixture controls did not select the fixture")
        require(app.stage_fps.get()=="Adaptive","Stage preview does not default to Adaptive")
        with patch.object(app,"render_stage",return_value=True) as drawn, \
             patch.object(app.r,"after"), patch.object(app.r,"state",return_value="iconic"):
            app.preview_tick()
            require(not drawn.called,"The stage drew while the window was minimised")
        require(app.preview_period(False,False,True,15)==40 and app.preview_period(False,False,False,15)==100,
                "Hiding the stage changed fade or cue timing")
        app.stage_idle_frames=5
        require(app.preview_period(True,False,False,15)==app.IDLE_CHECK_MS,"A still stage did not slow its checks")
        require(app.preview_period(True,False,True,15)==40,"A fade did not keep the engine cadence")
        app.stage_idle_frames=0
        require(abs(app.preview_period(True,False,False,15)-1000/15)<1,"A changing stage did not draw at 15 FPS")
        import gpu_stage
        controls["Visualizer"].invoke()
        root.update()
        app.stage_view.set("3D")
        facts=gpu_stage.probe()
        require(app.stage_renderer.get()=="Auto","3D renderer does not default to Auto")
        if facts.get("software"):
            app.stage_render_key=None
            app.render_stage()
            require(gpu_stage._shared is None,"Auto loaded software OpenGL into the console process")
        gpu=gpu_stage.shared()
        if gpu is not None and gpu.software:
            app.stage_render_key=None
            app.render_stage()
            require(not app.stage.find_withtag("preview-gpu"),"Auto used software OpenGL instead of the vector view")
        if gpu is not None:
            app.stage_renderer.set("GPU")
            app.stage_render_key=None
            app.render_stage()
            require(app.stage.find_withtag("preview-gpu") and app.gpu_frames.get(app.stage),
                    "Forcing GPU did not draw the real 3D image")
            name,x,y=next(hit for hit in app.stage_hits if hit)
            app.stage.event_generate("<Button-1>",x=int(x),y=int(y))
            app.stage.event_generate("<ButtonRelease-1>",x=int(x),y=int(y))
            require(app.inspected_fixture==name,"Clicking a fixture over the GPU image did not select it")
            with patch.object(gpu,"render",side_effect=RuntimeError("lost device")):
                app.stage_render_key=None
                app.render_stage()
            require(gpu_stage.shared() is None and "lost device" in app.gpu_status(),
                    "A GPU failure did not fall back to the vector renderer")
            app.render_stage()
            require(not app.stage.find_withtag("preview-gpu") and app.stage_hits,
                    "The stage did not keep working after the GPU fallback")
            gpu_stage._failed=None
        app.stage_renderer.set("Vector")
        app.stage_render_key=None
        app.render_stage()
        require(not app.stage.find_withtag("preview-gpu"),"Vector renderer still drew the GPU image")
        app.stage_renderer.set("Auto")
        controls["Timeline"].invoke()
        root.update()
        timeline=app.timeline_workspace
        require(timeline.canvas.winfo_viewable(),"Timeline did not open its own workspace")
        original_stack=list(app.cue_stack)
        keys=sorted(app.cues)
        require(keys,"Verification needs a stored cue")
        if len(keys)<2:
            app.cues[(keys[0][0],keys[0][1]+1)]={name:dict(values) for name,values in app.cues[keys[0]].items()}
            keys=sorted(app.cues)
        app.cue_stack[:]=[]
        timeline.selected=None
        for key,wait in ((keys[0],0.0),(keys[1],1.5)):
            timeline.add_cue()
            timeline.add_choice.set(next(v for v in timeline.add_dialog.children["!frame"].children["!combobox"].cget("values")
                                         if v.endswith(f"(Bank {key[0]} · Executor {key[1]+1})")))
            timeline.add_wait.set(wait)
            timeline.add_confirm()
        require(app.cue_stack==[(*keys[0],0.0),(*keys[1],1.5)],"Add cue did not build the sequence")
        timeline.select(1)
        timeline.wait.set(3)
        timeline.update_cue()
        require(app.cue_stack[1][2]==3,"Update cue did not change the wait")
        timeline.move(-1)
        require(app.cue_stack[0][:2]==keys[1] and timeline.selected==0,"Moving a cue earlier failed")
        timeline.move(1)
        timeline.refresh()
        require(timeline.canvas.find_withtag("cue0") and timeline.canvas.find_withtag("cue1"),
                "Timeline did not draw the cue blocks")
        app.patch.blackout=False
        timeline.play()
        require(app.timeline_status()["running"],"Timeline Play did not start the sequence")
        app.stop_playback()
        require(not app.timeline_status()["running"],"Stop did not stop the sequence")
        controls["Show Control"].invoke()
        root.update()
        show_control=app.show_control
        show_control.refresh()
        require(len(show_control.table.get_children())==2,"Show Control cue stack does not match the sequence")
        app.active_cue=None
        show_control.go.invoke()
        require(app.active_cue==keys[0],"GO NEXT CUE did not fire the first cue")
        show_control.go.invoke()
        require(app.active_cue==keys[1],"GO NEXT CUE did not advance")
        app.go_previous_cue()
        require(app.active_cue==keys[0],"Previous did not return to the earlier cue")
        show_control.refresh()
        require(show_control.current[1].cget("text")==app.cue_names.get(keys[0],f"Bank {keys[0][0]} · Cue {keys[0][1]+1}"),
                "Current cue card does not show the cue on stage")
        blackout=[w for w in all_widgets(show_control.table.winfo_toplevel()) if isinstance(w,ttk.Button)
                  and w.cget("text")=="BLACKOUT" and w.winfo_viewable()]
        require(blackout,"Show Control has no visible BLACKOUT")
        blackout[0].invoke()
        require(app.patch.blackout,"Show Control BLACKOUT did not black out")
        app.stop_playback()
        app.cue_stack[:]=original_stack
        app.timeline_refresh()
        def pump(seconds):
            deadline=time.monotonic()+seconds
            while time.monotonic()<deadline:
                root.update()
                time.sleep(.01)
        pump(.4)
        require("OUTPUT DISARMED" in app.output_badge.cget("text") and app.output_badge.cget("style")=="Badge.Off.TLabel",
                "Output badge does not show the disarmed state")
        require(app.status_segments["fixtures"][1].cget("text")==f"Fixtures {len(app.patch.fixtures)}",
                "Status bar does not count fixtures")
        app.installation_fault="Lost route"
        pump(.4)
        require(app.output_badge.cget("style")=="Badge.Fault.TLabel"
                and app.status_segments["output"][0].cget("style")=="Dot.Fault.TLabel",
                "A communication fault is not shown in red")
        app.installation_fault=None
        controls["Dashboard"].invoke()
        root.update()
        controls["Open show control"].invoke()
        root.update()
        require(show_control.table.winfo_viewable(),"Dashboard Open show control did not open Show Control")
        app.patch.blackout=True
        with tempfile.TemporaryDirectory() as folder:
            show=str(Path(folder)/"show.json")
            snapshot=str(Path(folder)/"snapshot.json")
            with patch("enterprise_console.filedialog.asksaveasfilename",return_value=show):
                controls["Save show"].invoke()
                controls["Save show"].invoke()
            with patch("programming_panel.filedialog.asksaveasfilename",return_value=snapshot):
                controls["Save snapshot"].invoke()
            require(Path(show+".bak").is_file() and Path(snapshot).is_file(),"Backup or snapshot missing")
            app.patch.levels[fixture]["Red"]=0
            with patch("enterprise_console.filedialog.askopenfilename",return_value=snapshot), \
                 patch("enterprise_console.messagebox.askyesno",return_value=True):
                controls["Open show"].invoke()
            require(app.patch.blackout and app.patch.levels[fixture]["Red"]==240 and app.cue_stack,
                    "Show recall failed or left preview active")
            require(app.cue_names[(1,0)]=="Opening","Cue name was lost on show recall")
            require(app.stage_views==saved_views,"Saved views were lost on show recall")
            require(app.integration_routes[("atem","program/2")]==(1,0),"Vendor route was lost on show recall")
            from show_recovery import recovery_directory, snapshots
            app.autosave_due=.01
            app.autosave_tick()
            versions=snapshots(recovery_directory(snapshot))
            require(len(versions)==1,"Autosave did not publish a recovery snapshot")
            app.patch.levels[fixture]["Red"]=0
            with (
                patch("enterprise_console.filedialog.askopenfilename",side_effect=[snapshot,str(versions[0])]),
                patch("enterprise_console.messagebox.askyesno",return_value=True),
            ):
                controls["Recover an autosave"].invoke()
            require(not app.armed and app.patch.blackout and app.patch.levels[fixture]["Red"]==240
                    and app.cue_names[(1,0)]=="Opening" and app.autosave_project is None,
                    "Recovery did not restore the saved look in disarmed blackout")
        app.patch.levels[fixture]["Dimmer"]=0
        app.bench_connected=True
        try:
            before_patch=app.patch.fixtures.copy()
            with patch("enterprise_console.messagebox.showerror") as denied:
                app.add_fixture()
                app.bulk_add()
                app.remove_selected()
                require(denied.call_count==3 and app.patch.fixtures==before_patch,
                        "An active bench session allowed a fixture patch command")
            app.set_black(False)
            require(app.patch.blackout,"Generic preview Restore bypassed the USB bench confirmation")
            with patch("enterprise_console.messagebox.showerror") as blocked:
                app.open_project()
                require(blocked.called,"Show replacement was not blocked with the USB bench connected")
            app.commands.submit("vendor",source="atem",event="program/2")
            app.process_preview_commands()
            require(app.active_cue is None and app.patch.blackout,"Vendor cue changed state during a mocked physical session")
        finally:
            app.bench_connected=False
        app.commands.submit("vendor",source="atem",event="program/2")
        app.process_preview_commands()
        require(app.active_cue is None and app.patch.blackout,"Retired vendor event reached playback")
        with patch("workspace_panels.messagebox.showinfo") as message:
            app.test_network_loopback()
            require(message.call_count==1,"Simulated network operation did not complete")
        controls["Settings"].invoke()
        app.settings_checks["grid"].invoke()
        require(not app.stage_grid.get(),"Stage grid setting did not reach the stage")
        for label,var in (("snap",app.stage_snap),("strobe",app.animate_strobe)):
            previous=var.get()
            app.settings_checks[label].invoke()
            require(var.get()!=previous,f"{label} did not change its shared setting")
            app.settings_checks[label].invoke()
        controls["Effects"].invoke()
        root.update()
        effect_panel=notebook.nametowidget(notebook.select())
        effect_controls=list(all_widgets(effect_panel))
        fxpage=app.effects_workspace
        fxpage.library_buttons["Circle"].invoke()
        app.set_selection(sorted(app.patch.fixtures)[:4])
        layer=fxpage.apply()
        fxpage.vars["rate"].set(1.5); fxpage.changed("rate")
        fxpage.vars["depth"].set(62); fxpage.changed("depth")
        graph=next(w for w in effect_controls if w.winfo_name()=="movement_graph")
        root.after(260,root.quit)
        root.mainloop()
        trace=graph.find_withtag("pan")
        layer=app.effects.get(layer.id)
        require(layer and layer.shape=="Circle" and layer.rate==1.5 and layer.depth==62
                and len(layer.targets)==min(4,len(app.patch.fixtures)) and trace and len(set(map(round,fxpage.plotted["pan"])))>4
                and fxpage.cards[layer.id][0].winfo_ismapped(),
                "Effects workspace did not create and edit a layer, plot it and show its assignment card")
        fxpage.layer_action(layer.id,"remove")
        internal_workspace("AI Director")
        app.auto_mode.set("Auto")
        app.energy.set(.7)
        app.auto_tick()
        require(app.director_look is not None,"Director did not produce a preview look")
        controls["Manual override"].invoke()
        app.auto_tick()
        require(app.director_look is None,"Manual override did not disable the Director preview")
        internal_workspace("Integrations")
        verify_bench_clock()
        app.patch=EnterprisePatch()
        app.positions.clear()
        app.test_fixture_discovery()
        discovery=app.discovery_window
        table=next(w for w in all_widgets(discovery) if isinstance(w,ttk.Treeview))
        buttons={w.cget("text"):w for w in all_widgets(discovery) if isinstance(w,ttk.Button)}
        require(len(table.get_children())==3 and not app.patch.fixtures,"Discovery patched without review")
        discovery.geometry("650x500")
        table.selection_set(table.get_children()[0])
        root.update()
        require(all(button.winfo_ismapped() and button.winfo_rooty()+button.winfo_height()
                    <=discovery.winfo_rooty()+discovery.winfo_height() for button in buttons.values()),
                "Discovery actions do not fit a compact results window")
        buttons["Simulate address conflict"].invoke()
        collided=table.get_children()[:2]
        require(all(table.item(item,"values")[-1]=="Address overlap" for item in collided),
                "Conflicting responders lacked an address warning")
        table.selection_set(collided)
        buttons["Approve selected for preview"].invoke()
        require(not app.patch.fixtures,"Conflicting addresses were applied")
        buttons["Simulate discovery"].invoke()
        table.selection_set(table.get_children()[:2])
        with patch("discovery_panel.messagebox.askyesno",return_value=False):
            buttons["Approve selected for preview"].invoke()
        require(not app.patch.fixtures,"Declining approval changed the patch")
        with patch("discovery_panel.messagebox.askyesno",return_value=True):
            buttons["Approve selected for preview"].invoke()
        require([f.address for f in app.patch.fixtures.values()]==[1,17] and len(app.positions)==2
                and app.patch.simulation_only and app.patch.blackout and not app.armed,
                "Approved discovery did not produce a disarmed simulation patch with stage positions")
        discovery.destroy()
        with (patch("workspace_panels.simpledialog.askstring",
                    side_effect=["Unbranded rehearsal wash","Printed chart / 5 CH",'{"Dimmer":1,"Red":2}']),
              patch("workspace_panels.simpledialog.askinteger",return_value=5),
              patch("workspace_panels.messagebox.showinfo")):
            controls["Enter a documented channel chart"].invoke()
        with (patch("workspace_panels.simpledialog.askstring",return_value="Choir"),
              patch("workspace_panels.simpledialog.askinteger",side_effect=[2,1]),
              patch("workspace_panels.messagebox.askyesno",return_value=True),
              patch("workspace_panels.messagebox.showinfo")):
            controls["Add Lights from verified profile"].invoke()
        custom=app.patch.group("Choir")
        require(len(custom)==2 and len(app.positions)==4 and
                all(app.patch.fixtures[name].channels=={"Dimmer":1,"Red":2} for name in custom),
                "Documented custom profile did not preserve its channel chart during bulk addition")
        from dataclasses import replace as replaced
        first,second=sorted(app.patch.group("Choir"))
        base=app.patch.fixtures[first]
        app.patch.fixtures[second]=replaced(app.patch.fixtures[second],universe=base.universe,address=base.address+1)
        controls["Patch"].invoke()
        app.patch_workspace.universe.set(base.universe)
        app.patch_workspace.refresh(force=True)
        require(app.patch_workspace.moves and app.patch_workspace.fix_box.winfo_manager(),
                "Patch conflict did not offer a suggested fix")
        with patch("patch_workspace.messagebox.askyesno",return_value=True):
            app.patch_workspace.apply_fix()
        require(app.patch_workspace.cards["Address conflicts"][0].cget("text")=="0"
                and app.patch.fixtures[first].address==base.address and app.patch.blackout,
                "Suggested fix did not clear the overlap while keeping the other fixture in blackout")
        app.installation_fault="Simulated node loss"
        with patch.object(app,"command_allowed",side_effect=AssertionError("GO ran during an output fault")):
            app.go_cue((1,0))
            app.go_next_cue()
        with patch("enterprise_console.messagebox.askyesno",return_value=True):
            require(app.acknowledge_output_fault() and app.installation_fault is None and app.patch.blackout,
                    "Acknowledging an output fault must keep blackout and clear the pause")
        from acceptance_session import AcceptanceSession
        from installation_workspace import open_installation
        app.acceptance_session=AcceptanceSession(engineer="Verifier",interface_key="case:00000000",
                                                 interface_summary={"model":"check"})
        open_installation(app)
        window=app.installation_window
        arm_button=next(w for w in all_widgets(window) if isinstance(w,ttk.Button) and w.cget("text")=="Arm at safe frame")
        with patch("installation_workspace.messagebox.askyesno",side_effect=AssertionError("arm prompt during acceptance")):
            arm_button.invoke()
        require(not getattr(app,"installation_active",False),"An open acceptance session must keep output disarmed")
        app.acceptance_session.close()
        window.destroy()
        app.acceptance_session=None
        from advanced_preview import open_pixel_map
        from lighting_state import resolve_app
        pixel_window=open_pixel_map(app) or next(w for w in root.winfo_children()
                                                 if isinstance(w,tk.Toplevel) and w.title()=="Pixel Map")
        root.update()
        require(callable(getattr(app,"pixel_layer",None)),"An animating Pixel Map must feed the lighting engine")
        app.pattern.set("Circle")
        app.preview_effect_name="Rainbow"
        controls["Visualizer"].invoke()
        root.update()
        resolved=resolve_app(app,{name:255 for name in app.patch.fixtures},.3)
        require(set(resolved)==set(app.patch.fixtures),"The resolved state must cover the whole patch")
        pixel_window.destroy()
        root.update()
        require(getattr(app,"pixel_layer",None) is None,"Closing Pixel Map must remove its engine layer")
        app.pattern.set("Static")
        app.preview_effect_name=None
        root.after(200,root.quit)
        root.mainloop()
    finally:
        app.quit()
    require(not errors, f"Tk callback error: {errors}")
    print(f"Verified navigation for {len(workspaces)} enterprise workspaces and fixture-to-preview workflow")


if __name__=="__main__":
    verify()
