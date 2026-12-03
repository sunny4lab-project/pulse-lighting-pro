"""Sustain real Tk rendering, cue playback and in-process DMX decoding."""
import argparse
import json
import math
import platform
import tempfile
import time
import tkinter as tk
import wave
from array import array
from pathlib import Path

from benchmark_preview import windows_working_set
from enterprise_console import EnterpriseConsole
from network_preview import simulate_network
from playback_mix import mix_levels


def percentile(values, fraction):
    ordered=sorted(values)
    return round(ordered[min(len(ordered)-1,int(len(ordered)*fraction))],3) if ordered else None


def run(seconds,count):
    root=tk.Tk()
    errors=[]
    root.report_callback_exception=lambda _,exc,trace:errors.append(exc)
    app=EnterpriseConsole(root)
    patch=app.patch
    patch.bulk_add("Soak",count,16,{"Dimmer":1,"Pan":2,"PanFine":3,"Tilt":4,"Red":5},"Preview")
    for key,value in (("Dimmer",100),("Pan",120),("Tilt",128),("Red",240)):
        patch.set_level(patch.fixtures,key,value)
    app.store(0)
    patch.set_level(patch.fixtures,"Dimmer",180)
    app.store(1)
    audio_dir=tempfile.TemporaryDirectory()
    audio_path=Path(audio_dir.name)/"service.wav"
    pulse=array("h",(round(math.sin(i*math.tau*80/8000)*19000) if i%4000<560 else 0
                     for i in range(32000)))
    with wave.open(str(audio_path),"wb") as wav:
        wav.setparams((1,2,8000,0,"NONE","not compressed"))
        wav.writeframes(pulse.tobytes()*8)
    app.wave_reference.start(audio_path)
    app.auto_mode.set("Hybrid")
    app.pattern.set("Circle")
    app.stage_fps.set("30")
    app.fade_seconds.set(.7)
    app.fade_out_seconds.set(.9)
    app.set_black(False)
    app.refresh_table()
    root.update()
    frozen=app.stage.delete
    frames=0
    def count_render(*args):
        nonlocal frames
        frames+=1
        return frozen(*args)
    app.stage.delete=count_render
    wall=time.perf_counter()
    cpu=time.process_time()
    latency,timing,memory=[],[],[]
    output_samples=0
    recalls=audio_samples=0
    next_report=wall+60
    universes=len({fixture.universe for fixture in patch.fixtures.values()})
    next_cue=wall
    cue=0
    def sample(due):
        nonlocal output_samples,next_cue,cue,recalls,audio_samples,next_report
        now=time.perf_counter()
        latency.append((now-due)*1000)
        if now>=next_cue:
            app.go(cue)
            app.live_vars[cue].set((recalls*17)%101)
            app.master.set(60+(recalls*7)%41)
            recalls+=1
            cue=1-cue
            next_cue=now+3
        started=time.perf_counter()
        snapshot=mix_levels(patch,app.cues,app.faders,app.flashes,app.group_masters,app.master.get())
        streams=simulate_network(patch,snapshot)
        timing.append((time.perf_counter()-started)*1000)
        if len(streams)!=2*universes:
            errors.append(ValueError("Simulated receiver lost a universe"))
        for universe in range(1,universes+1):
            if streams["Art-Net",universe]!=streams["sACN",universe]:
                errors.append(ValueError("Simulated receivers disagree on slot contents"))
        output_samples+=1
        audio_samples+=bool(app.director_look and app.wave_reference.position)
        if app.wave_reference.finished:
            app.wave_reference.start(audio_path)
        if output_samples%20==1 and platform.system()=="Windows":
            memory.append(windows_working_set())
        if now>=next_report:
            print(json.dumps({"elapsed_s":round(now-wall,1),"cpu_pct_one_core":
                round((time.process_time()-cpu)*100/(now-wall),1),"ram_mib":memory[-1] if memory else None,
                "cue_recalls":recalls,"audio_samples":audio_samples,"decoder_checks":output_samples,
                "errors":len(errors)}),flush=True)
            next_report+=60
        if not errors and now-wall<seconds:
            root.after(250,sample,now+.25)
        else:
            root.quit()
    root.after(0,sample,wall)
    root.after(round((seconds+5)*1000),root.quit)
    try:
        root.mainloop()
        elapsed=time.perf_counter()-wall
        if errors or elapsed<seconds or output_samples<seconds*3 or not audio_samples or app.armed:
            raise RuntimeError(f"Soak failed after {output_samples} samples: {errors}")
        working_set={"first":memory[0],"maximum":max(memory),"last":memory[-1]} if memory else None
        print(json.dumps({"fixtures":count,"universes":universes,"seconds":round(elapsed,1),
            "fps":round(frames/elapsed,1),"cpu_one_core_pct":round((time.process_time()-cpu)*100/elapsed,1),
            "working_set_mib":working_set,"ui_p95_late_ms":percentile(latency,.95),
            "decoder_p95_ms":percentile(timing,.95),"decoder_checks":output_samples,
            "cue_recalls":recalls,"audio_samples":audio_samples,"errors":len(errors)},indent=2))
    finally:
        app.quit()
        audio_dir.cleanup()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--seconds",type=float,default=180)
    parser.add_argument("--fixtures",type=int,default=1024)
    args=parser.parse_args()
    if not 1<=args.seconds<=86400 or not 1<=args.fixtures<=8192:
        parser.error("Choose 1–86,400 seconds and 1–8,192 fixtures")
    run(args.seconds,args.fixtures)
