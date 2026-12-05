"""State assertions for acceptance controls in the disarmed desktop application."""
import socket
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import Mock, patch

from enterprise_console import EnterpriseConsole
from patch_engine import Fixture
from playback_mix import mix_levels
from programmer import PALETTE_ATTRIBUTES
from verify_workspaces import all_widgets


def widget(parent,kind,label=None):
    return next(w for w in all_widgets(parent) if isinstance(w,kind)
                and (label is None or w.cget("text")==label))


def invoke(parent,label):
    widget(parent,ttk.Button,label).invoke()


def wait_for(root,predicate):
    deadline=time.monotonic()+2
    while not predicate() and time.monotonic()<deadline:
        root.update()
        time.sleep(.015)
    assert predicate(), "Adapter did not reach the expected state"


def verify():
    root=tk.Tk()
    failures=[]
    root.report_callback_exception=lambda _,exc,trace:failures.append(exc)
    app=EnterpriseConsole(root)
    root.update()
    tabs=next(w for w in root.winfo_children() if isinstance(w,ttk.Notebook))
    pages={tabs.tab(t,"text"):tabs.nametowidget(t) for t in tabs.tabs()}
    channels={name:i+1 for i,name in enumerate(app.attributes)}
    for name,address in (("Target",1),("Other",40)):
        app.patch.add(Fixture(name,1,address,24,channels,"Test"))
    app.refresh_table()
    app.choose_programmer_fixture("Target")
    app.bank.set(3)
    app.fade_seconds.set(0)
    app.fade_out_seconds.set(0)
    try:
        for name,faders in (("Enterprise programmer",app.programmer_faders),("Live Console",app.live_faders)):
            tabs.select(pages[name])
            root.update()
            for index,fader in enumerate(faders):
                card=fader.master
                expected=40+index
                app.patch.set_level(["Target"],"Dimmer",expected)
                invoke(card,"Store")
                assert app.cues[3,index]["Target"]["Dimmer"]==expected
                app.patch.set_level(["Target"],"Dimmer",0)
                invoke(card,"GO")
                app.advance_transition()
                assert app.active_cue==(3,index) and app.patch.levels["Target"]["Dimmer"]==expected
                flash=widget(card,ttk.Button,"FLASH")
                flash.event_generate("<ButtonPress-1>",x=3,y=3)
                assert app.flashes=={(3,index)}
                flash.event_generate("<ButtonRelease-1>",x=3,y=3)
                assert not app.flashes
        live=pages["Live Console"]
        widget(live,tk.Scale).set(50)
        invoke(live,"Restore preview")
        assert not app.patch.blackout and not app.armed and app.master.get()==50
        assert mix_levels(app.patch,app.cues,app.faders,master=50)["Target"]==24
        app.fade_seconds.set(4)
        invoke(app.live_faders[0].master,"GO")
        invoke(live,"HOLD / Resume")
        paused=app.hold_started
        before=app.patch.levels["Target"]["Dimmer"]
        app.advance_transition()
        assert paused is not None and before==app.patch.levels["Target"]["Dimmer"]
        invoke(live,"HOLD / Resume")
        assert app.hold_started is None
        invoke(live,"Blackout")
        app.fade_seconds.set(0)

        programmer=pages["Enterprise programmer"]
        tabs.select(programmer)
        invoke(programmer,"Exact DMX values")
        for button in all_widgets(programmer):
            if isinstance(button,ttk.Button) and button.cget("text")=="Set":
                attr=widget(button.master,ttk.Label).cget("text")
                app.attributes[attr].set(257*64 if attr in ("Pan","Tilt") else 64)
                button.invoke()
                assert app.patch.levels["Target"][attr]==64 and app.patch.levels["Other"][attr]==0, attr

        timeline=pages["Scenes and Cues"]
        tabs.select(timeline)
        root.update()
        store=widget(timeline,ttk.Button,"Store palette")
        selectors=[w for w in store.master.winfo_children() if isinstance(w,ttk.Combobox)]
        for category,attrs in PALETTE_ATTRIBUTES.items():
            key=next(k for k in app.attributes if k in attrs)
            selectors[1].set(category)
            selectors[0].set("Acceptance")
            app.patch.set_level(["Target"],key,75)
            invoke(timeline,"Store palette")
            app.patch.set_level(["Target"],key,0)
            invoke(timeline,"Recall palette")
            assert app.patch.levels["Target"][key]==75,category

        add=widget(timeline,ttk.Button,"Add cue")
        bank,slot,delay=[w for w in add.master.winfo_children() if isinstance(w,ttk.Spinbox)]
        bank.set(3)
        delay.set(0)
        for target in (1,2,3):
            slot.set(target)
            add.invoke()
        listing=widget(timeline,tk.Listbox)
        listing.selection_set(1)
        invoke(timeline,"Up")
        assert [s for _,s,_ in app.cue_stack]==[1,0,2]
        invoke(timeline,"Down")
        assert [s for _,s,_ in app.cue_stack]==[0,1,2]
        listing.selection_clear(0,tk.END)
        listing.selection_set(2)
        invoke(timeline,"Remove")
        assert [s for _,s,_ in app.cue_stack]==[0,1]
        invoke(timeline,"Play timeline")
        app.advance_timeline()
        assert app.active_cue==(3,0)
        app.advance_timeline()
        assert app.active_cue==(3,1)
        invoke(timeline,"Reset")
        invoke(timeline,"Stack GO")
        assert app.active_cue==(3,0)

        integrations=pages["Integrations"]
        start=widget(integrations,ttk.Button,"Start local OSC")
        widget(start.master,ttk.Spinbox).set(0)
        start.invoke()
        listener=app.osc_input.socket
        assert listener is not None
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sender:
            address=b"/pulse/master/67"
            sender.sendto(address+bytes(4-len(address)%4)+b",\0\0\0",listener.getsockname())
        from select import select
        assert select([listener],[],[],2)[0]
        app.osc_input.poll()
        app.process_preview_commands()
        assert app.master.get()==67
        invoke(integrations,"Stop OSC")
        assert app.osc_input.socket is None and listener.fileno()==-1
        fake_midi=Mock()
        fake_midi.get_input_names.return_value=["Acceptance MIDI"]
        app.midi_input.backend=fake_midi
        invoke(integrations,"Find MIDI")
        invoke(integrations,"Open MIDI")
        assert app.midi_input.port is fake_midi.open_input.return_value
        invoke(integrations,"Close MIDI")
        assert app.midi_input.port is None and fake_midi.open_input.return_value.close.called

        class ObsPeer:
            def __init__(self):
                self.hello=iter(('{"op":0,"d":{"rpcVersion":1}}','{"op":2}'))
                self.send=Mock()
                self.close=Mock()
            def recv(self):
                value=next(self.hello,None)
                if value is not None:
                    return value
                time.sleep(.02)
                raise TimeoutError()

        fake_obs=ObsPeer()
        app.obs_input.connector=Mock(return_value=fake_obs)
        invoke(integrations,"Connect OBS")
        wait_for(root,lambda:app.obs_input.active and "OBS connected" in app.obs_input.status)
        assert fake_obs.send.called
        invoke(integrations,"Disconnect OBS")
        assert not app.obs_input.active and fake_obs.close.called
        app.presenter_input.read=Mock(return_value=("Service",0))
        present=widget(integrations,ttk.Button,"Connect ProPresenter")
        present.invoke()
        wait_for(root,lambda:app.presenter_input.active and "ProPresenter connected" in app.presenter_input.status)
        invoke(present.master,"Disconnect")
        assert not app.presenter_input.active and app.presenter_input.read.called

        app.open_dashboard()
        root.update()
        dashboard=app.reference_dashboard
        for i,page in enumerate(("Patch Manager","Scenes and Cues","Effects Engine",
                                 "Scenes and Cues","Show Manager","Settings"),1):
            x,y=map(round,dashboard.coords_scaled(330+i*103,50))
            dashboard.event_generate("<Motion>",x=x,y=y)
            dashboard.event_generate("<Button-1>",x=x,y=y)
            root.update()
            assert tabs.nametowidget(tabs.select())==pages[page] and not dashboard.winfo_ismapped()
            dashboard.show()
            root.update()
            assert dashboard.winfo_ismapped()
        with tempfile.TemporaryDirectory() as directory:
            broken=Path(directory)/"bad.json"
            broken.write_text("{",encoding="utf-8")
            before=app.patch
            with (patch("enterprise_console.messagebox.askyesno",return_value=True),
                  patch("enterprise_console.messagebox.showerror") as notice):
                app.restore_project(str(broken),recovery=True)
            assert notice.called and app.patch is before and app.patch.blackout and not app.armed
        assert not failures, failures
        print("Verified both ten-slot decks, Live master/HOLD, exact attributes, five palette types, timeline editing/playback, OSC and simulated adapter lifecycles, dashboard routing and failed recovery.")
    finally:
        app.quit()


if __name__=="__main__":
    verify()
