"""Verify a saved test show opens through the standard project command."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from bench_output import BenchSession
from church_demo import GROUPS, SCENES, write_church_demo
from enterprise_console import EnterpriseConsole
from patch_engine import Fixture
from show_project import load_show
from verify_priority_controls import widget


def verify(output=None):
    root=tk.Tk()
    failures=[]
    root.report_callback_exception=lambda _,error,trace:failures.append(error)
    app=EnterpriseConsole(root)
    try:
        root.geometry("1536x1024+36+4")
        app.open_reference_dashboard_for_testing()
        root.update()
        d=app.reference_dashboard
        assert app.patch.blackout and not app.physical_session_active()
        with tempfile.TemporaryDirectory() as work:
            saved = Path(work) / "fixture-test-show.json"
            write_church_demo(saved)
            original = app.patch
            with (patch("enterprise_console.filedialog.askopenfilename", return_value=str(saved)) as choose,
                  patch("enterprise_console.messagebox.askyesno", return_value=True),
                  patch("enterprise_console.messagebox.showerror") as error):
                app.installation_active = True
                try:
                    app.open_project()
                    assert app.patch is original and not choose.called and error.called
                    assert not app.restore_project(str(saved), recovery=False)
                finally:
                    app.installation_active = False
                app.open_project()
                assert choose.call_count == 1 and error.call_count == 1
        assert app.patch is not original
        assert app.patch.simulation_only and app.patch.blackout and not app.physical_session_active()
        assert len(app.patch.fixtures)==32 and len(app.positions)==32
        assert {f.group for f in app.patch.fixtures.values()}==set(GROUPS)
        assert list(app.cue_names.values())==[s[0] for s in SCENES]
        assert len(app.cue_stack)==7 and len(app.palettes["Color"])==7
        try:
            BenchSession.verify_patch(app.patch,1)
        except ValueError as exc:
            assert "Demonstration" in str(exc)
        else:
            raise AssertionError("Demonstration patch passed the USB bench gate")
        app.patch.add(Fixture("Virtual dimmer",2,1,1,{"Dimmer":1}))
        try:
            BenchSession.verify_patch(app.patch,2)
        except ValueError as exc:
            assert "Demonstration" in str(exc)
        else:
            raise AssertionError("The demonstration escaped its gate after adding a dimmer")
        app.patch.remove(["Virtual dimmer"])
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"export.json"
            app.write_project(path)
            exported,_=load_show(path)
            assert exported.simulation_only and exported.blackout and exported.favorite_cues=={(1,0),(1,1),(1,2)}
        app.open_easy_mode()
        win=app.rehearsal_window
        root.update()
        widget(win,ttk.Button,"Toggle favorite").invoke()
        assert (1,0) not in app.patch.favorite_cues
        widget(win,ttk.Checkbutton,"Favorites only").invoke()
        assert len(widget(win,ttk.Combobox).cget("values"))==2
        widget(win,ttk.Checkbutton,"Follow Music · simulated").invoke()
        app.auto_tick()
        assert app.director_look and not app.director_override.get()
        widget(win,ttk.Button,"Manual override").invoke()
        app.auto_tick()
        assert app.director_look is None and app.director_override.get()
        widget(win,ttk.Button,"Restore preview").invoke()
        app.fade_seconds.set(0)
        app.fade_out_seconds.set(0)
        app.go_cue((1,2))
        app.advance_transition()
        assert app.active_cue==(1,2) and not app.armed
        widget(win,ttk.Button,"Return to Professional controls").invoke()
        d.rebuild()
        d.render_beams()
        root.update()
        if output:
            from PIL import ImageGrab
            output.parent.mkdir(parents=True,exist_ok=True)
            root.attributes("-topmost",True)
            root.update()
            x,y=d.winfo_rootx(),d.winfo_rooty()
            ImageGrab.grab(bbox=(x,y,x+d.winfo_width(),y+d.winfo_height())).save(output)
            write_church_demo(output.with_name("Virtual Church Demo.json"))
        app.set_black(True)
        assert app.patch.blackout and not failures
        print("Verified standard show open, active-session guard, 32 heads, four groups, seven cues and palettes, export gate, favorites, simulated Follow Music and manual override.")
    finally:
        app.quit()


if __name__=="__main__":
    output=Path(sys.argv[1]) if len(sys.argv)==2 else None
    if output and sys.platform=="win32":
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    verify(output)
