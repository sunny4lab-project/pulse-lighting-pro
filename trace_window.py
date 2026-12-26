"""What kept the window busy: runs tests and names the work behind every long wait of the live output.

    python trace_window.py [--times N] [--limit SECONDS] test_module[.Class.test] ...

The output gets its values from the window's own thread. While the window lays itself out, no new values are made, and after 2 seconds
without any the watchdog darkens the rig. This says which callbacks ran meanwhile. A test that does not end within the limit is
stopped with the same report. Pretended interfaces only, as in the tests themselves."""
import argparse
import collections
import faulthandler
import os
import sys
import threading
import time
import tkinter as tk
import traceback
import unittest

# Taken now: some tests set time.monotonic by hand, and read through the module it once "found" a hang of 663 s in a job of 11 minutes.
clock, fine_clock, pause = time.monotonic, time.perf_counter, time.sleep
GAP = .15           # seconds between two sets of values that are worth a line


def name_of(func):
    func = getattr(func, "__func__", func)
    code = getattr(func, "__code__", None)
    if code is not None and code.co_name == "callit":                  # Tk's own wrapper of after()
        for cell in func.__closure__ or ():
            if callable(cell.cell_contents):
                return "after " + name_of(cell.cell_contents)
    return f"{getattr(func, '__qualname__', func)}:{code.co_firstlineno if code else ''}"


def summary(calls, lines=8):
    spent, count = collections.Counter(), collections.Counter()
    for _at, seconds, name, _widget in calls:
        spent[name] += seconds
        count[name] += 1
    return [f"  {round(s * 1000)} ms in {count[n]} x {n}" for n, s in spent.most_common(lines)]


def main():
    ask = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ask.add_argument("--times", type=int, default=1)
    ask.add_argument("--limit", type=float, default=120)
    ask.add_argument("--quiet", action="store_true", help="report only a test that does not end")
    ask.add_argument("tests", nargs="+")
    options = ask.parse_args()
    import quick_output
    calls, recent, gaps, last, began = [], collections.deque(maxlen=4000), [], [None], [clock()]
    call, tick, start = tk.CallWrapper.__call__, quick_output.LiveOutput._tick, quick_output.LiveOutput.start

    def timed(self, *args):
        at = fine_clock()
        try:
            return call(self, *args)
        finally:
            entry = at, fine_clock() - at, name_of(self.func), str(self.widget)
            calls.append(entry)
            recent.append(entry)

    def beat(self):
        now = fine_clock()
        if last[0] and now - last[0] > GAP:
            gaps.append((now - last[0], list(calls)))
        last[0] = now
        calls.clear()
        return tick(self)

    def begin(self, *args, **more):
        last[0] = None
        return start(self, *args, **more)
    tk.CallWrapper.__call__, quick_output.LiveOutput._tick, quick_output.LiveOutput.start = timed, beat, begin
    window = threading.main_thread().ident

    def say(lines, kind="notice"):
        print("\n".join(lines), flush=True)
        if os.environ.get("GITHUB_ACTIONS"):
            print(f"::{kind} title=window on {sys.platform}::" + "%0A".join(x.replace("%", "%25") for x in lines)[:3800], flush=True)

    samples, silent, quiet_from = collections.Counter(), [0.0, ""], [clock()]

    def where():
        frames = traceback.extract_stack(sys._current_frames()[window])[-5:]
        return " < ".join(f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in reversed(frames))

    def guard():
        while True:
            pause(.25)
            now = clock()
            here = where()
            samples[here] += 1
            if now - quiet_from[0] > silent[0]:
                silent[:] = [now - quiet_from[0], here]                        # nobody but the window ran: it kept Python's lock
            quiet_from[0] = now
            if clock() - began[0] > options.limit:
                since = fine_clock() - 5
                stack = traceback.format_stack(sys._current_frames()[window])[-9:]
                say([f"no end after {options.limit:.0f} s; the last five seconds:"] + summary([c for c in list(recent) if c[0] > since], 14)
                    + ["one after the other:"] + [f"  {c[2]} at {c[3][-70:]}" for c in list(recent)[-14:]] + [x.strip().replace("\n", " | ") for x in stack], "error")
                say(whole_run(), "error")
                witness.process.kill()
                os._exit(3)
    def whole_run():
        words = [f"the whole run, {sum(samples.values())} samples, longest silence {silent[0]:.1f} s before {silent[1]}"]
        words.append(f"longest silence of a second process that only looks at the clock: {witness.longest():.1f} s")
        words += [f"  {n / 4:.1f} s in {place}" for place, n in samples.most_common(12)]
        if sys.platform == "win32":
            import subprocess
            found = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, errors="replace").stdout
            names = collections.Counter(line.split('","')[0].strip('"') for line in found.splitlines())
            words.append("programs: " + ", ".join(f"{k} {n}" for k, n in names.most_common(14)))
        return words
    threading.Thread(target=guard, daemon=True).start()
    from macos_startup import skip_reopen_question
    skip_reopen_question()
    fine = True
    from run_tests import Witness
    witness = Witness().__enter__()
    for number in range(options.times):
        began[0] = clock()
        faulthandler.dump_traceback_later(options.limit + 20, exit=True)       # also when Python's lock never comes free
        result = unittest.main(module=None, argv=["trace_window", "-v"] + options.tests, exit=False).result
        fine = fine and result.wasSuccessful()
        words = [f"round {number + 1}: {result.testsRun} tests in {clock() - began[0]:.0f} s, {len(result.failures) + len(result.errors)} failed, {len(gaps)} waits over {GAP * 1000:.0f} ms"]
        for seconds, during in sorted(gaps, key=lambda g: -g[0])[:3]:
            words += [f"wait of {seconds * 1000:.0f} ms, {len(during)} callbacks"] + summary(during)
        if not options.quiet:
            say(words + (whole_run() if clock() - began[0] > 30 else []))
        gaps.clear()
    witness.__exit__()
    return 0 if fine else 1


if __name__ == "__main__":
    raise SystemExit(main())
