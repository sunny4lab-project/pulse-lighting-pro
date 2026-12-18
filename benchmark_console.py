"""Console benchmark: startup, idle and active CPU, memory, GUI response, DMX timing, show I/O.

Isolated like verify_hardware_output.py: USB universes go to mock widgets in this process and
network universes to 127.0.0.1. Nothing reaches a physical interface; no RDM is sent.

  benchmark_console.py [--sizes 8 32 128 512 1024] [--seconds 15] [--json out.json]

Each size runs in its own process so memory figures are not inherited from a larger run.
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
START = time.perf_counter()


def startup_seconds(runs=3):
    """Process start to the console's first idle main loop, median of `runs` fresh processes."""
    code = ("import time,os,tempfile;t=time.perf_counter();"
            "os.environ['XDG_CONFIG_HOME']=tempfile.mkdtemp();import sys;sys.path.insert(0,%r);"
            "import tkinter as tk;from enterprise_console import EnterpriseConsole;r=tk.Tk();a=EnterpriseConsole(r);"
            "r.after_idle(lambda:(print(time.perf_counter()-t),r.destroy()));r.mainloop()") % HERE
    times = []
    for _ in range(runs):
        began = time.perf_counter()
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
        wall = time.perf_counter() - began
        try:
            times.append((float(result.stdout.strip().splitlines()[-1]), wall))
        except (ValueError, IndexError):
            raise SystemExit(result.stderr[-2000:])
    return {"in_process_s": round(statistics.median(t for t, _ in times), 2),
            "process_wall_s": round(statistics.median(w for _, w in times), 2)}


def one_size(count, seconds):
    sys.path.insert(0, HERE)
    import verify_hardware_output as vho
    rig = vho.Rig(count)
    app, root = rig.app, rig.root
    try:
        rig.run(1.0)
        # Idle: output off, Live workspace, no effects, blackout on.
        app.select_workspace("Live Console", "Live")
        idle_cpu = rig.run(seconds)
        idle_rss = vho.rss_mb()
        # GUI response: workspace switches and a programmer edit, measured to the end of the redraw.
        switches = []
        for label, caption in (("Dashboard", "Dashboard"), ("Programmer", "Enterprise programmer"),
                               ("Patch", "Patch Manager"), ("Fixtures", "Fixtures"), ("Effects", "Effects Engine"),
                               ("Timeline", "Timeline"), ("Show Control", "Show Control"),
                               ("Hardware", "Network Center"), ("Live", "Live Console")):
            began = time.perf_counter()
            app.select_workspace(caption, label)
            root.update()
            switches.append((time.perf_counter() - began) * 1000)
        names = list(app.patch.fixtures)[:8]
        edits = []
        for value in (10, 200, 30, 180, 0):
            began = time.perf_counter()
            for name in names:
                app.patch.levels[name]["Dimmer"] = value
            app.refresh_table() if count <= 128 else None
            root.update()
            edits.append((time.perf_counter() - began) * 1000)
        # Show save and load.
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "bench.json")
        began = time.perf_counter()
        app.write_project(path)
        save_ms = (time.perf_counter() - began) * 1000
        began = time.perf_counter()
        app.restore_project(path, recovery=False, confirm=False)
        root.update()
        load_ms = (time.perf_counter() - began) * 1000
        rig.heads = [n for n in app.patch.fixtures if n.startswith("MH")]
        # Active: output on, two effect layers, Hardware page (DMX monitor) open.
        rig.start()
        session = app.live_output.session
        session.timing = type(session.timing)(session.interval)
        active_cpu = rig.run(seconds)
        timing = session.timing.summary()
        return {"fixtures": count, "universes": len(rig.universes),
                "idle_cpu_percent": idle_cpu, "idle_rss_mb": idle_rss,
                "active_cpu_percent": active_cpu, "active_rss_mb": vho.rss_mb(),
                "workspace_switch_ms": {"median": round(statistics.median(switches), 1),
                                        "max": round(max(switches), 1)},
                "programmer_edit_ms": {"median": round(statistics.median(edits), 1), "max": round(max(edits), 1)},
                "show_save_ms": round(save_ms, 1), "show_load_ms": round(load_ms, 1),
                "dmx_rate_hz": timing["rate_hz"], "dmx_interval_ms": timing["interval_ms"],
                "dmx_jitter_ms": timing["jitter_ms"], "dmx_max_interval_ms": timing["max_interval_ms"],
                "dmx_late": timing["late"], "dmx_dropped": timing["dropped"], "dmx_write_errors": timing["write_errors"],
                "loopback_sequence_errors": rig.receivers.sequence_errors, "problems": vho.check_frames(rig)}
    finally:
        rig.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", nargs="*", type=int, default=[8, 32, 128, 512, 1024])
    parser.add_argument("--seconds", type=float, default=15)
    parser.add_argument("--json")
    parser.add_argument("--one", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.one is not None:
        print(json.dumps(one_size(args.one, args.seconds)), flush=True)
        return
    report = {"startup": startup_seconds(), "sizes": []}
    for size in args.sizes:
        result = subprocess.run([sys.executable, os.path.abspath(__file__), "--one", str(size),
                                 "--seconds", str(args.seconds)], capture_output=True, text=True, timeout=900)
        line = [l for l in result.stdout.splitlines() if l.startswith("{")]
        if not line:
            raise SystemExit(result.stderr[-3000:])
        report["sizes"].append(json.loads(line[-1]))
        print(line[-1], flush=True)
    print(json.dumps({"startup": report["startup"]}))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=1)


if __name__ == "__main__":
    main()
