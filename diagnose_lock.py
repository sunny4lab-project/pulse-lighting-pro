"""Does a frame come late because another thread of the program lost the processor while it held Python's lock?

Runs the program's own output scheduling on an overloaded computer, with and without steady priorities for the other threads
(output_scheduling._steady_threads), and prints one line per run. No hardware, no network.   python diagnose_lock.py [seconds]

  python diagnose_lock.py --witness [seconds]    the program as shipped, with one small real-time program beside it for every
                                                 processor. They share nothing with Pulse, so when a frame is late and a witness
                                                 stood still at that moment, the computer stopped a processor, not the program.
"""
import json
import os
import subprocess
import sys
import threading
import time

import output_scheduling

BUSY = "while True:\n sum(range(100000))"


WITNESS = """import sys, time, output_scheduling as o
o.boost_output_thread(); end = time.perf_counter() + float(sys.argv[1]); last = time.perf_counter()
while last < end:
    time.sleep(.004); now = time.perf_counter()
    if now - last > .012: print(last, now, flush=True)
    last = now
"""


def run(seconds, steady, moments=None):
    gaps, stop, go, kept = [], threading.Event(), threading.Event(), output_scheduling._steady_threads
    if not steady:
        output_scheduling._steady_threads = lambda: 0

    def work():                                  # what a redraw does: Python code that holds the lock nearly all the time
        go.wait()
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            [str(i) for i in range(300)]
        stop.set()

    def output():
        output_scheduling.boost_output_thread()
        due, last = time.perf_counter(), None
        while not stop.is_set():
            due += .04
            time.sleep(max(0, due - time.perf_counter()))
            now = time.perf_counter()
            if last:
                gaps.append((now - last) * 1000)
                if moments is not None and now - last > .048:
                    moments.append((last, now))
            last = now
            if now - due > .04:
                due = now
    worker = threading.Thread(target=work)
    worker.start()
    output_scheduling.begin_output()
    sender = threading.Thread(target=output)
    sender.start()
    go.set()
    worker.join()
    sender.join()
    output_scheduling.end_output()
    output_scheduling._steady_threads = kept
    gaps.sort()
    return {"steady": steady, "frames": len(gaps), "late_over_60_ms": sum(g > 60 for g in gaps),
            "p99_ms": round(gaps[int(len(gaps) * .99)], 1), "max_ms": round(gaps[-1], 1)}


def with_witnesses(seconds):
    here = os.path.dirname(os.path.abspath(__file__))
    watch = [subprocess.Popen([sys.executable, "-c", WITNESS, str(seconds + 3)], stdout=subprocess.PIPE, text=True, cwd=here)
             for _ in range(os.cpu_count() or 4)]
    time.sleep(1.5)
    moments = []
    report = run(seconds, True, moments)
    stood = [tuple(map(float, line.split())) for w in watch for line in w.communicate()[0].splitlines()]
    report["witness_stops_over_12_ms"], report["witness_longest_ms"] = len(stood), round(1000 * max((b - a for a, b in stood), default=0), 1)
    report["frames_over_48_ms"] = [{"ms": round(1000 * (b - a), 1), "witness_stood_still_ms": round(1000 * max(
        (min(b, d) - max(a, c) for c, d in stood if c < b and d > a), default=0), 1)} for a, b in moments][:8]
    return report


if __name__ == "__main__":
    witness = "--witness" in sys.argv
    if witness:
        sys.argv.remove("--witness")
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 15
    busy = [subprocess.Popen([sys.executable, "-c", BUSY]) for _ in range(3 * (os.cpu_count() or 4))]
    time.sleep(2)
    try:
        for _ in range(8 if witness else 0):
            print(json.dumps(with_witnesses(seconds)), flush=True)
        for _ in range(0 if witness else 3):
            for steady in (False, True):
                print(json.dumps(run(seconds, steady)), flush=True)
    finally:
        for process in busy:
            process.kill()
