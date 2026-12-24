"""Does a frame come late because another thread of the program lost the processor while it held Python's lock?

Runs the program's own output scheduling on an overloaded computer, with and without steady priorities for the other threads
(output_scheduling._steady_threads), and prints one line per run. No hardware, no network.   python diagnose_lock.py [seconds]
"""
import json
import os
import subprocess
import sys
import threading
import time

import output_scheduling

BUSY = "while True:\n sum(range(100000))"


def run(seconds, steady):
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


if __name__ == "__main__":
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 15
    busy = [subprocess.Popen([sys.executable, "-c", BUSY]) for _ in range(3 * (os.cpu_count() or 4))]
    time.sleep(2)
    try:
        for _ in range(3):
            for steady in (False, True):
                print(json.dumps(run(seconds, steady)), flush=True)
    finally:
        for process in busy:
            process.kill()
