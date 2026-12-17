"""Offline acceptance from documented profile import through process restart."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

from enterprise_console import EnterpriseConsole
from show_recovery import recovery_directory, snapshots
from verify_priority_controls import widget


def phase(action, folder):
    project=folder/"Acceptance.json"
    root=tk.Tk()
    started=time.perf_counter()
    app=EnterpriseConsole(root)
    root.update()
    assert app.patch.blackout and not app.armed
    print(f"{action} startup: {1000*(time.perf_counter()-started):.1f} ms",flush=True)
    tabs=next(w for w in root.winfo_children() if isinstance(w,ttk.Notebook))
    pages={tabs.tab(key,"text"):tabs.nametowidget(key) for key in tabs.tabs()}
    try:
        if action=="prepare":
            profile=Path(__file__).with_name("reference_artwork")/"offline_profiles"/"Virtual Head.json"
            fixture_page=pages["Fixture Intelligence"]
            with patch("workspace_panels.filedialog.askopenfilename",return_value=str(profile)):
                widget(fixture_page,ttk.Button,"Open offline fixture profile").invoke()
            add=widget(fixture_page,ttk.Button,"Add Lights from verified profile")
            for group in ("Front","Rear","Left","Right"):
                with (patch("workspace_panels.messagebox.askyesno",return_value=True),
                      patch("tkinter.simpledialog.askinteger",side_effect=[8,1]),
                      patch("tkinter.simpledialog.askstring",return_value=group),
                      patch("workspace_panels.messagebox.showinfo")):
                    add.invoke()
            assert len(app.patch.fixtures)==len(app.positions)==32
            assert len(set(app.positions.values()))==32 and app.patch.simulation_only
            assert [f.address for f in app.patch.fixtures.values()]==list(range(1,513,16))
            assert {f.group for f in app.patch.fixtures.values()}=={"Front","Rear","Left","Right"}
            patch_page=pages["Patch Manager"]
            csv_path=folder/"patch.csv"
            with patch("workspace_panels.filedialog.asksaveasfilename",return_value=str(csv_path)):
                widget(patch_page,ttk.Button,"Export fixture patch").invoke()
            assert len(csv_path.read_text(encoding="utf-8").splitlines())==33
            first=next(iter(app.patch.fixtures))
            original_position=app.positions[first]
            edit_path=folder/"edit.csv"
            edit_path.write_text("name,universe,address,group,profile\n"
                                 f"{first},2,1,Choir,Virtual Head 16ch\n",encoding="utf-8")
            with (patch("workspace_panels.filedialog.askopenfilename",return_value=str(edit_path)),
                  patch("workspace_panels.messagebox.askyesno",return_value=True)):
                widget(patch_page,ttk.Button,"Import / bulk edit fixture patch").invoke()
                assert app.patch.fixtures[first].universe==2 and app.patch.group("Choir")==[first]
                assert app.positions[first]==original_position
                assert app.patch.blackout and app.patch.simulation_only and not app.armed
            with (patch("workspace_panels.filedialog.askopenfilename",return_value=str(csv_path)),
                  patch("workspace_panels.messagebox.askyesno",return_value=True)):
                widget(patch_page,ttk.Button,"Import / bulk edit fixture patch").invoke()
            assert app.patch.fixtures[first].universe==1 and len(app.patch.fixtures)==32
            timeline=pages["Scenes and Cues"]
            with patch("programming_panel.colorchooser.askcolor",return_value=((34,75,203),"#224bcb")):
                widget(timeline,ttk.Button,"Pick color").invoke()
            assert all(values["Red"]==34 and values["Blue"]==203 for values in app.patch.levels.values())
            store=widget(timeline,ttk.Button,"Store current look")
            chooser=widget(store.master,ttk.Combobox)
            for i,name in enumerate(("Prayer","Praise","Worship","Sermon","Choir","Offering","Closing")):
                chooser.set(name)
                app.patch.set_level(app.patch.fixtures,"Dimmer",80+i*12)
                app.patch.set_level(app.patch.fixtures,"Blue",35+i*24)
                with patch("programming_panel.simpledialog.askinteger",return_value=i+1):
                    store.invoke()
            assert list(app.cue_names.values())==["Prayer","Praise","Worship","Sermon","Choir","Offering","Closing"]
            app.cue_stack=[(1,i,0) for i in range(7)]
            effects=pages["Effects Engine"]
            fxpage=app.effects_workspace
            fxpage.library_buttons["Fan"].invoke()
            app.set_selection(list(app.patch.fixtures))
            layer=fxpage.apply()
            fxpage.vars["rate"].set(1.6); fxpage.changed("rate")
            assert app.effects.get(layer.id).shape=="Fan" and app.effects.get(layer.id).rate==1.6
            from advanced_preview import open_curve_editor, open_favorites, open_pixel_map
            pixel_window=open_pixel_map(app)
            widget(pixel_window,ttk.Button,"Apply frame").invoke()
            assert len({tuple(values[key] for key in ("Red","Green","Blue"))
                        for values in app.patch.levels.values()})>1
            pixel_window.protocol("WM_DELETE_WINDOW")
            with patch("advanced_preview.simpledialog.askinteger",return_value=8):
                widget(pixel_window,ttk.Button,"Store animated cue").invoke()
            assert app.patch.dynamic_cues[1,7]["kind"]=="pixel"
            pixel_window.tk.call(pixel_window.protocol("WM_DELETE_WINDOW"))
            curve_window=open_curve_editor(app)
            widget(curve_window,ttk.Button,"Apply position").invoke()
            assert len({(values["Pan"],values["Tilt"]) for values in app.patch.levels.values()})>1
            with patch("advanced_preview.simpledialog.askinteger",return_value=9):
                widget(curve_window,ttk.Button,"Store animated cue").invoke()
            assert app.patch.dynamic_cues[1,8]["kind"]=="curve"
            curve_window.destroy()
            with (patch("advanced_preview.preferences_path",return_value=folder/"preferences.json"),
                  patch("advanced_preview.simpledialog.askstring",return_value="Practice Pink"),
                  patch("advanced_preview.colorchooser.askcolor",return_value=((240,10,120),"#f00a78"))):
                favorites=open_favorites(app)
                widget(favorites,ttk.Button,"Choose color").invoke()
                widget(favorites,ttk.Button,"Save favorite").invoke()
                favorites.destroy()
                favorites=open_favorites(app)
                widget(favorites,tk.Button,"Practice Pink").invoke()
                assert all(values["Red"]==240 and values["Blue"]==120 for values in app.patch.levels.values())
                favorites.destroy()
            app.open_easy_mode()
            easy=app.rehearsal_window
            widget(easy,tk.Scale).set(65)
            assert app.master.get()==65
            widget(easy,ttk.Checkbutton,"Follow Music · simulated").invoke()
            app.auto_tick()
            assert app.director_look is not None and not app.director_override.get()
            widget(easy,ttk.Button,"Manual override").invoke()
            app.auto_tick()
            assert app.director_look is None
            widget(easy,ttk.Button,"Return to Professional controls").invoke()
            with patch("enterprise_console.filedialog.asksaveasfilename",return_value=str(project)):
                app.save_project()
            app.autosave_due=time.monotonic()-.1
            app.autosave_tick()
            assert len(snapshots(recovery_directory(project)))==1
        else:
            version=snapshots(recovery_directory(project))[0]
            with (patch("enterprise_console.filedialog.askopenfilename",side_effect=[str(project),str(version)]),
                  patch("enterprise_console.messagebox.askyesno",return_value=True)):
                app.recover_project()
            assert len(app.patch.fixtures)==32 and app.patch.simulation_only
            assert app.patch.blackout and not app.armed
            app.fade_seconds.set(0)
            app.fade_out_seconds.set(0)
            app.open_easy_mode()
            easy=app.rehearsal_window
            for i in range(7):
                widget(easy,ttk.Button,"GO").invoke()
                app.advance_transition()
                assert app.active_cue==(1,i)
            widget(easy,ttk.Button,"Return to Professional controls").invoke()
            app.set_black(False)
            diagnostics=widget(pages["Network Center"],ttk.Button,"Open Hardware Diagnostics Center")
            diagnostics.invoke()
            win=app.diagnostics_window
            output=folder/"diagnostics.json"
            with patch("hardware_diagnostics.filedialog.asksaveasfilename",return_value=str(output)):
                widget(win,ttk.Button,"Export report").invoke()
            report=json.loads(output.read_text(encoding="utf-8"))
            assert report["safety"]["simulation_only_show"] and not report["safety"]["production_output_available"]
            assert report["preview"]["slots"][0]==152 and report["usb"]["bench"] is None
            assert report["preview"]["patched_slots"]==512 and not report["preview"]["conflicts"]
            assert set(app.patch.dynamic_cues)=={(1,7),(1,8)}
            for key,attribute in (((1,7),"Red"),((1,8),"Pan")):
                app.go_cue(key)
                app.advance_transition()
                app.advance_dynamic()
                initial=tuple(values[attribute] for values in app.patch.levels.values())
                patch_object,active,started=app.dynamic_playback
                app.dynamic_playback=(patch_object,active,started-.4)
                app.advance_dynamic()
                assert tuple(values[attribute] for values in app.patch.levels.values())!=initial
                app.hold_cue()
                held=tuple(values[attribute] for values in app.patch.levels.values())
                app.advance_dynamic()
                assert tuple(values[attribute] for values in app.patch.levels.values())==held
            app.set_black(True)
            assert app.patch.blackout and not app.armed
            from local_operators import LocalOperators
            app.operators=LocalOperators(folder/"operators.sqlite3")
            app.operators.add("admin","administrator-pass","Administrator")
            assert app.operators.login("admin","administrator-pass")
            app.operators.add("trainee","practice-password","Trainee")
            assert app.operators.login("trainee","practice-password")
            old=app.cues[1,0]
            with patch("enterprise_console.messagebox.showerror") as denied:
                app.store(0)
                app.add_fixture()
                widget(pages["Network Center"],ttk.Button,"Connect isolated USB bench").invoke()
                assert denied.call_count==3
            assert app.cues[1,0] is old and len(app.patch.fixtures)==32 and not app.bench_connected
            app.go_cue((1,0))
            assert app.active_cue==(1,0)
            app.operators.lock()
            app.go_cue((1,1))
            assert app.active_cue==(1,0)
        print(f"{action}: offline state checks passed",flush=True)
    finally:
        app.quit()


if __name__=="__main__":
    if len(sys.argv)==3:
        with (patch("socket.create_connection",side_effect=AssertionError("Network unavailable")),
              patch("socket.socket.connect",side_effect=AssertionError("Network unavailable")),
              patch("socket.socket.sendto",side_effect=AssertionError("Network unavailable"))):
            phase(sys.argv[1],Path(sys.argv[2]))
    else:
        with tempfile.TemporaryDirectory(prefix="pulse-offline-") as folder:
            for stage in ("prepare","recover"):
                subprocess.run([sys.executable,__file__,stage,folder],check=True,timeout=35)
