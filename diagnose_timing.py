"""How well this computer keeps time, with and without this program's code (macOS; no DMX, no window).

    python diagnose_timing.py

Written to explain why the blackout timing test fails on GitHub's shared Macs. Each line answers one question:
  spin       a thread that never sleeps: gaps mean the processor was taken away from this computer
  wait       a bare 40 ms wait, by the system call, time.sleep and Event.wait, at each thread priority: how late it ends
  loop       the program's own output loop at 25 frames a second, with and without blackouts: late frames
"""
import ctypes
import json
import os
import platform
import subprocess
import sys
import threading
import time


def sysctl(name):
    try:
        return subprocess.run(["/usr/sbin/sysctl", "-n", name], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def spread(values):
    values = sorted(values)
    pick = lambda share: round(values[min(len(values) - 1, int(share * len(values)))], 1)
    return {"min": pick(0), "median": pick(.5), "p90": pick(.9), "max": pick(1)}


def spin(seconds=4):
    last, end, gaps, taken = time.perf_counter(), time.perf_counter() + seconds, [], time.thread_time()
    while last < end:
        now = time.perf_counter()
        if now - last > .002:
            gaps.append((now - last) * 1000)
        last = now
    return {"gaps_over_2ms": len(gaps), "lost_ms": round(sum(gaps)), "longest_ms": round(max(gaps, default=0), 1),
            "cpu_share": round((time.thread_time() - taken) / seconds, 2)}


libc = ctypes.CDLL(None)


class Timebase(ctypes.Structure):
    _fields_ = [("numer", ctypes.c_uint32), ("denom", ctypes.c_uint32)]


def ticks(ms):
    base = Timebase()
    libc.mach_timebase_info(ctypes.byref(base))
    return int(ms * 1e6 * base.denom / base.numer)


def realtime():
    """The scheduling class audio programs use: 2 ms of work due within 5 ms, every 40 ms."""
    policy = (ctypes.c_uint32 * 4)(ticks(40), ticks(2), ticks(5), 1)
    libc.pthread_self.restype = ctypes.c_void_p
    libc.pthread_mach_thread_np.argtypes = [ctypes.c_void_p]
    return libc.thread_policy_set(libc.pthread_mach_thread_np(libc.pthread_self()), 2, policy, 4)


def waits(count=40):
    libc.mach_absolute_time.restype = ctypes.c_uint64
    libc.mach_wait_until.argtypes = [ctypes.c_uint64]
    event = threading.Event()
    ways = {"system": lambda: libc.mach_wait_until(libc.mach_absolute_time() + ticks(40)),
            "sleep": lambda: time.sleep(.04), "event": lambda: event.wait(.04)}
    result = {}
    for name, way in ways.items():
        taken = []
        for _ in range(count):
            before = time.perf_counter()
            way()
            taken.append((time.perf_counter() - before) * 1000)
        result[name] = spread(taken)
    return result


def on_thread(prepare, work):
    box = {}

    def run():
        box["priority"] = str(prepare() if prepare else "normal")
        box["result"] = work()
    thread = threading.Thread(target=run)
    thread.start()
    thread.join()
    return box


def loop(blackouts, seconds=5):
    from test_production_preview import ENTRY
    from production_preview import OutputPlan, SimulatedOutput
    session = SimulatedOutput(OutputPlan([ENTRY]), refresh_hz=25, watchdog=5)
    session.arm(confirm_simulated=True)
    end = time.monotonic() + seconds
    try:
        while time.monotonic() < end:
            time.sleep(.3)
            with session._lock:
                session._last = time.monotonic(), session._last[1]
            if blackouts:
                session.blackout()
    finally:
        session.close()
    figures = session.timing.summary()
    return {key: figures[key] for key in ("frames", "late", "dropped", "max_interval_ms", "jitter_ms")}


def main():
    import output_scheduling
    report = {"computer": {"model": sysctl("hw.model"), "chip": sysctl("machdep.cpu.brand_string"), "cores": os.cpu_count(),
                           "virtual": sysctl("kern.hv_vmm_present"), "macos": platform.mac_ver()[0],
                           "load": [round(v, 1) for v in os.getloadavg()]}}
    report["spin"] = spin()
    report["wait_plain"] = on_thread(None, waits)
    output_scheduling.begin_output()
    report["wait_app"] = on_thread(output_scheduling.boost_output_thread, waits)
    report["wait_realtime"] = on_thread(realtime, waits)
    report["loop"], report["loop_blackouts"] = loop(False), loop(True)
    output_scheduling.end_output()
    report["load_after"] = [round(v, 1) for v in os.getloadavg()]
    try:
        busy = subprocess.run(["/bin/ps", "-Aceo", "pcpu,comm", "-r"], capture_output=True, text=True).stdout.splitlines()[1:7]
        report["busiest"] = [" ".join(line.split()) for line in busy]
    except OSError:
        pass
    for key, value in report.items():
        print(key, json.dumps(value))
    if os.environ.get("GITHUB_ACTIONS"):              # readable without opening the log
        for key, value in report.items():
            print(f"::notice title=timing {key}::{json.dumps(value)}")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
