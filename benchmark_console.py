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


CONCURRENT = False
STALL_SECONDS = int(os.environ.get("PULSE_BENCH_STALL_SECONDS", "300"))


def concurrent_load(rig, seconds):
    """Output stays on while the operator works: workspace switches, cue GOs, effect changes, show
    saves, a window resize and a theme change, one action every 0.4 s. Measures the output timing, the
    longest stall of the Tk thread (which feeds the output its frames) and whether the heartbeat
    watchdog tripped. Nothing is relaxed for this run: the watchdog keeps its normal 2 s."""
    app, root = rig.app, rig.root
    session = app.live_output.session
    session.timing = type(session.timing)(session.interval)
    folder = tempfile.mkdtemp()
    pages = (("Dashboard", "Dashboard"), ("Programmer", "Enterprise programmer"), ("Fixtures", "Fixtures"),
             ("Effects", "Effects Engine"), ("Timeline", "Timeline"), ("Show Control", "Show Control"),
             ("Hardware", "Network Center"), ("Live", "Live Console"), ("Patch", "Patch Manager"))
    names = list(app.patch.fixtures)
    state = {"step": 0, "last": time.perf_counter(), "stall": 0.0, "actions": {}}

    def pulse():
        now = time.perf_counter()
        state["stall"] = max(state["stall"], now - state["last"])
        state["last"] = now
        root.after(10, pulse)

    def act():
        step = state["step"]
        state["step"] += 1
        kind = ("switch", "go", "switch", "effect", "switch", "save", "switch", "levels", "resize",
                "switch", "go", "theme")[step % 12]
        began = time.perf_counter()
        try:
            if kind == "switch":
                label, caption = pages[step % len(pages)]
                app.select_workspace(caption, label)
            elif kind == "go":
                app.store(step % 8) if not app.cues else app.go_next_cue()
            elif kind == "effect":
                app.effects.add("Wave", names[: max(1, len(names) // 2)])
                if len(app.effects.layers) > 4:
                    app.effects.remove(app.effects.layers[2].id)
            elif kind == "save":
                app.write_project(os.path.join(folder, "load.json"))
            elif kind == "levels":
                for name in names[:64]:
                    app.patch.levels[name]["Dimmer"] = (step * 37) % 256
            elif kind == "resize":
                root.geometry("1366x768" if step % 24 < 12 else "1536x960")
            elif kind == "theme":
                theme = "Graphite" if step % 24 < 12 else "Midnight"
                import interface_settings
                interface_settings.apply_theme(app, theme)
        except Exception as exc:                          # a failure is a result, not a crash
            state["actions"].setdefault("errors", []).append(f"{kind}: {exc}")
        state["actions"].setdefault(kind, []).append((time.perf_counter() - began) * 1000)
        root.after(400, act)

    root.after(10, pulse)
    root.after(400, act)
    cpu = rig.run(seconds)
    timing = session.timing.summary()
    return {"seconds": seconds, "cpu_percent": cpu, "dmx_late": timing["late"], "dmx_dropped": timing["dropped"],
            "dmx_max_interval_ms": timing["max_interval_ms"], "dmx_jitter_ms": timing["jitter_ms"],
            "dmx_rate_hz": timing["rate_hz"], "write_errors": timing["write_errors"],
            "heartbeat_fault": session.fault or app.live_output.message if not app.live_output.running else None,
            "output_running": app.live_output.running,
            "tk_longest_stall_ms": round(state["stall"] * 1000, 1),
            "actions": {k: (round(max(v), 1) if k != "errors" else v) for k, v in state["actions"].items()}}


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
        concurrent = concurrent_load(rig, seconds) if CONCURRENT else None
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
                "loopback_sequence_errors": rig.receivers.sequence_errors, "problems": vho.check_frames(rig),
                **({"concurrent": concurrent} if concurrent else {})}
    finally:
        rig.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", nargs="*", type=int, default=[8, 32, 128, 512, 1024])
    parser.add_argument("--seconds", type=float, default=15)
    parser.add_argument("--json")
    parser.add_argument("--one", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--concurrent", action="store_true",
                        help="also measure output timing while the operator works (switches, saves, GO, theme)")
    args = parser.parse_args()
    global CONCURRENT
    CONCURRENT = args.concurrent
    if args.one is not None:
        # If a size stalls (seen on macOS: the 8-fixture run never finished), print where every thread
        # is before the parent gives up, instead of failing with only a timeout.
        import faulthandler
        faulthandler.dump_traceback_later(STALL_SECONDS, exit=True)
        print(json.dumps(one_size(args.one, args.seconds)), flush=True)
        return
    report = {"startup": startup_seconds(), "sizes": []}
    for size in args.sizes:
        try:
            result = subprocess.run([sys.executable, os.path.abspath(__file__), "--one", str(size),
                                     "--seconds", str(args.seconds)] + (["--concurrent"] if args.concurrent else []),
                                    capture_output=True, text=True, timeout=STALL_SECONDS + 60)
        except subprocess.TimeoutExpired as stalled:
            raise SystemExit(f"{size} fixtures: no result after {STALL_SECONDS + 60} s\n"
                             + (stalled.stderr or b"")[-6000:].decode(errors="replace")
                             if isinstance(stalled.stderr, bytes) else str(stalled.stderr)[-6000:])
        line = [l for l in result.stdout.splitlines() if l.startswith("{")]
        if not line:
            raise SystemExit(f"{size} fixtures: no result (exit {result.returncode})\n" + result.stderr[-6000:])
        report["sizes"].append(json.loads(line[-1]))
        print(line[-1], flush=True)
    print(json.dumps({"startup": report["startup"]}))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=1)


if __name__ == "__main__":
    main()
