"""Run a timed 2D preview benchmark with simulated fixtures and no physical output."""
import argparse
import json
import platform
import time
import tkinter as tk

from enterprise_console import EnterpriseConsole
from network_preview import simulate_network
from playback_mix import mix_levels


def windows_working_set():
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = (("size", wintypes.DWORD), ("faults", wintypes.DWORD)) + tuple(
            (name, ctypes.c_size_t) for name in ("peak_working_set", "working_set", "peak_pool_paged",
                "pool_paged", "peak_pool_nonpaged", "pool_nonpaged", "page_file", "peak_page_file"))

    current = ctypes.WinDLL("kernel32").GetCurrentProcess
    current.restype = wintypes.HANDLE
    count = ctypes.WinDLL("psapi").GetProcessMemoryInfo
    count.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    counters = Counters()
    counters.size = ctypes.sizeof(counters)
    if not count(current(), ctypes.byref(counters), counters.size):
        raise ctypes.WinError()
    return round(counters.working_set / (1024 ** 2), 1)


def measure(root, app, count, seconds, pattern="Circle"):
    app.patch.remove(app.patch.fixtures)
    app.patch.bulk_add("Head", count, 8, {"Dimmer": 1, "Pan": 2, "Tilt": 3, "Red": 4}, "Front")
    for channel, level in (("Dimmer", 180), ("Pan", 128), ("Tilt", 128), ("Red", 255)):
        app.patch.set_level(app.patch.fixtures, channel, level)
    app.patch.blackout = False
    app.pattern.set(pattern)
    app.stage_fps.set("30")
    app.cues = {(1, 0): {name: {"Dimmer": 200} for name in app.patch.fixtures}}
    app.faders = {(1, 0): 80}
    raw_delete = app.stage.delete
    draws = 0

    def draw(*args):
        nonlocal draws
        draws += 1
        return raw_delete(*args)

    app.stage.delete = draw
    started, cpu_start = time.perf_counter(), time.process_time()
    delays = []

    def ping(due):
        now = time.perf_counter()
        delays.append(max(0, (now - due) * 1000))
        if now - started < seconds:
            root.after(50, ping, now + .05)

    root.after(50, ping, started + .05)
    root.after(round(seconds * 1000), root.quit)
    root.mainloop()
    wall = time.perf_counter() - started
    cpu = time.process_time() - cpu_start
    root.update_idletasks()
    app.stage.delete = raw_delete
    times = []
    for _ in range(25):
        before = time.perf_counter()
        frames = simulate_network(app.patch, mix_levels(app.patch, app.cues, app.faders))
        times.append((time.perf_counter() - before) * 1000)
    ordered = sorted(delays)
    return {"fixtures": count, "universes": len(frames) // 2, "render_fps": round(draws / wall, 1),
            "process_cpu_pct_one_core": round(100 * cpu / wall, 1),
            "working_set_mib": windows_working_set() if platform.system() == "Windows" else None,
            "ui_callback_p95_ms_late": round(ordered[min(len(ordered)-1, int(len(ordered)*.95))], 2) if ordered else None,
            "simulated_network_p95_ms": round(sorted(times)[23], 2)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=2)
    parser.add_argument("--fixtures", type=int, nargs="+", default=(32,64,128,256,512,1024))
    parser.add_argument("--pattern", choices=("Circle","Static"), default="Circle")
    args = parser.parse_args()
    if args.seconds < .5:
        parser.error("use at least 0.5 seconds per installation")
    root = tk.Tk()
    app = EnterpriseConsole(root)
    try:
        root.update()
        print(json.dumps({"platform": platform.platform(), "seconds_per_sample": args.seconds,
                          "pattern":args.pattern}), flush=True)
        for count in args.fixtures:
            print(json.dumps(measure(root, app, count, args.seconds,args.pattern)), flush=True)
    finally:
        app.quit()


if __name__ == "__main__":
    main()
