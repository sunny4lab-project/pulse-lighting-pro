"""Verify the dashboard stage using rendered frames and an isolated fake USB device."""
import argparse
import json
import math
from pathlib import Path
import time
import tkinter as tk

from bench_output import BenchSession
from benchmark_preview import windows_working_set
from enterprise_console import EnterpriseConsole
from enterprise_pool import EnterprisePatch
from patch_engine import Fixture
from stage_haze import Image
from stage_renderer import trace_stage


CHANNELS={name:i+1 for i,name in enumerate(
    ("Dimmer","Pan","Tilt","Red","Green","Blue","Zoom","Iris","Focus","Frost","Gobo","Prism","GoboRotation"))}


def build_look(app,count):
    names=app.patch.bulk_add("Head",count,16,CHANNELS,"Moving heads")
    for i,name in enumerate(names):
        x=(i%12+.5)/12
        row=i//12
        app.positions[name]=(x,.06+min(.80,row*.15))
        app.mounts[name]=(4.6-row%3*.4,0,"Truss")
    for name in ("Praise","Worship","Sermon"):
        slot=len(app.cues)
        states={}
        for i,fixture in enumerate(names):
            color=(((3,115,255),(47,20,245),(169,205,255))[i%3] if name=="Worship"
                   else ((239,132,36),(255,200,118),(255,230,182))[i%3] if name=="Praise"
                   else (220,233,255))
            states[fixture]=dict(zip(CHANNELS,(225 if name!="Sermon" or i in (4,7) else 0,
                135+(i%6)*4 if i%12<6 else 101+(i%6)*4,28+(i%3)*5,
                *color,90+(i%3)*21,220,191,23,0,0,0)))
        key=(1,slot)
        app.cues[key]=states
        app.cue_names[key]=name
        app.cue_stack.append((1,slot,0))
    app.fade_seconds.set(0)
    app.fade_out_seconds.set(0)
    return names


def select(app,slot):
    app.go_cue((1,slot))
    app.advance_transition()


def root_app():
    root=tk.Tk()
    app=EnterpriseConsole(root)
    app.open_reference_dashboard_for_testing()
    return root,app,app.reference_dashboard


def screenshots(output):
    from PIL import ImageGrab
    output.mkdir(parents=True,exist_ok=True)
    root,app,d=root_app()
    try:
        root.geometry("1536x1024+36+4")
        root.attributes("-topmost",True)
        names=build_look(app,12)
        assert not app.armed and app.patch.blackout
        app.set_black(False)
        root.update()
        def capture(name):
            d.rebuild()
            d.render_beams()
            root.update()
            time.sleep(.1)
            x,y=d.winfo_rootx(),d.winfo_rooty()
            image=ImageGrab.grab(bbox=(x,y,x+d.winfo_width(),y+d.winfo_height()))
            image.save(output/f"{name}.png")
        select(app,1)
        capture("perspective-realistic-worship")
        d.set_view("2D")
        capture("front-worship")
        d.set_view("Top")
        capture("top-worship")
        d.set_view("3D")
        select(app,0)
        capture("perspective-praise")
        select(app,2)
        capture("perspective-sermon")
        select(app,1)
        for name in names[::2]:
            app.patch.set_level([name],"Gobo",96)
        for name in names[1::3]:
            app.patch.set_level([name],"Prism",120)
        capture("gobo-and-prism")
        app.pattern.set("Circle")
        app.effect_start=time.monotonic()-1.2
        capture("moving-head-effect")
        d.set_quality("Performance")
        capture("perspective-performance")
        d.set_quality("2D")
        capture("perspective-2d-quality")
        d.set_quality("Realistic")
        root.geometry("1152x768+36+4")
        capture("compact-realistic")
        d.set_quality("Off")
        assert not d.render_beams()
        select(app,0)
        assert app.active_cue==(1,0)
        d.set_quality("Realistic")
        d.set_view("Top")
        d.toggle_stage_edit()
        d.render_beams()
        name,x,y=d.fixture_hits[2]
        px,py=map(round,d.coords_scaled(x,y))
        d.event_generate("<Button-1>",x=px,y=py)
        px,py=map(round,d.coords_scaled(x+40,y+20))
        d.event_generate("<B1-Motion>",x=px,y=py)
        d.event_generate("<ButtonRelease-1>",x=px,y=py)
        assert d.stage_selection==name and app.positions[name][0]>.23
        assert not app.armed
        print("Captured 10 stage views and checked fixture dragging, Off mode, and disarmed playback.")
    finally:
        for token in root.tk.splitlist(root.tk.call("after","info")):
            root.tk.call("after","cancel",token)
        app.quit()


class FakePort:
    def __init__(self):
        self.stamps=[]
    def write(self,packet):
        assert packet[0]==126 and packet[-1]==231 and len(packet)==518
        self.stamps.append(time.monotonic())
        return len(packet)
    def close(self):
        pass


def benchmark(seconds):
    for count in (32,64,128,256,512,1024):
        for mode in ("Performance","Realistic"):
            root,app,d=root_app()
            bench=None
            try:
                root.geometry("1152x768+36+4")
                build_look(app,count)
                select(app,1)
                app.set_black(False)
                app.pattern.set("Circle")
                d.set_quality(mode)
                frames=[0]
                draw=d.render_beams
                def counted(draw=draw,frames=frames):
                    rendered=draw()
                    if rendered:
                        frames[0]+=1
                    return rendered
                d.render_beams=counted
                isolated=EnterprisePatch()
                isolated.add(Fixture("Bench only",1,37,1,{"Dimmer":1}))
                port=FakePort()
                bench=BenchSession(isolated,port,1)
                bench.start(bench_confirmed=True)
                def heartbeat(bench=bench,isolated=isolated,root=root):
                    bench.submit(isolated,100)
                    root.after(80,heartbeat)
                heartbeat()
                root.update()
                cpu,wall=time.process_time(),time.perf_counter()
                memory=windows_working_set()
                samples=[memory]
                def sample(root=root,samples=samples):
                    samples.append(windows_working_set())
                    root.after(400,sample)
                sample()
                root.after(round(seconds*1000),root.quit)
                root.mainloop()
                elapsed=time.perf_counter()-wall
                bench.close()
                bench=None
                gaps=sorted((b-a)*1000 for a,b in zip(port.stamps,port.stamps[1:-1]))
                assert gaps and gaps[-1]<500 and not app.armed
                print(json.dumps({"fixtures":count,"mode":mode,"seconds":round(elapsed,2),
                     "fps":round(frames[0]/elapsed,1),"cpu_pct_one_core":round((time.process_time()-cpu)*100/elapsed,1),
                     "working_set_start_mib":memory,"working_set_peak_mib":max(samples),
                     "mock_usb_frames":len(port.stamps),"mock_usb_p95_ms":round(gaps[math.floor(.95*(len(gaps)-1))],2),
                     "mock_usb_max_ms":round(gaps[-1],2),"alpha_compositor":Image is not None and mode=="Realistic"}),flush=True)
            finally:
                if bench:
                    bench.close()
                for token in root.tk.splitlist(root.tk.call("after","info")):
                    root.tk.call("after","cancel",token)
                app.quit()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--screenshots",type=Path)
    parser.add_argument("--benchmark",type=float)
    args=parser.parse_args()
    if args.screenshots or args.benchmark:
        import sys
        if sys.platform=="win32":
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
    assert trace_stage(.5,.5,3,0,-math.pi/2,(12,8,5))[:4]==(.5,.5,0,True)
    if args.screenshots:
        screenshots(args.screenshots)
    if args.benchmark:
        benchmark(args.benchmark)
