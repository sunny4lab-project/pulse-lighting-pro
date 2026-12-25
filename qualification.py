"""Verdicts for qualification runs: strict limits, and a computer that does nothing else meanwhile.

A run is PASSED only when every limit below is met. A late frame, an unexplained write error or growing memory is a failure,
not a remark. When the program met its limits but the computer was busy with other work, or the source was not a clean commit,
the run is NOT QUALIFYING: it proves nothing and has to be repeated.

    python qualification.py free          exit 0 when no qualification run holds this computer, else 1 (builds and tests ask this)
    python qualification.py quiet [s]     what other programs use now, over s seconds (default 10)

Reads counters of the operating system only. Nothing here touches output, settings or other programs."""
import ctypes
import os
import statistics
import subprocess
import sys
import tempfile
import time

PASSED, FAILED, NOT_QUALIFYING = "PASSED", "FAILED", "NOT QUALIFYING"
CODES = {PASSED: 0, FAILED: 1, NOT_QUALIFYING: 2}
LOCK = os.path.join(tempfile.gettempdir(), "pulse-qualification.lock")

# The limits. They are part of the frozen revision: a run cannot be passed by changing them afterwards.
MEMORY_GROWTH_MB = 32          # middle value of the last 15 minutes against minutes 15 to 30
WINDOW_PAUSE_MS = 500          # the longest time the window did not answer
READING_GAP_MINUTES = 1.5                                  # one reading a minute; a missing one means that part was not watched
FRAMES_SHARE = .99             # of the frames due while the interface was plugged in
OTHERS_MEAN = 15.0             # percent of the whole computer used by other programs, over the run
OTHERS_MINUTE = 30.0           # and in its busiest minute


# ----- one qualification at a time, and nothing heavy beside it ------------------------------------------------------------
class Reserved:
    """Holds the computer for a run: ``with Reserved("three-hour rehearsal"):``. Released when the process ends, however it ends."""

    def __init__(self, purpose):
        self.purpose, self.handle = purpose, None

    def __enter__(self):
        self.handle = open(LOCK, "a+")
        if not _lock(self.handle):
            self.handle.seek(0)
            holder = self.handle.read().strip()
            self.handle.close()
            raise SystemExit(f"This computer is reserved for a qualification run ({holder or 'unknown'}). Nothing was started.")
        self.handle.seek(0)
        self.handle.truncate()
        self.handle.write(f"{self.purpose}, process {os.getpid()}, since {time.strftime('%Y-%m-%d %H:%M')}")
        self.handle.flush()
        return self

    def __exit__(self, *_error):
        self.handle.close()


def _lock(handle):
    try:
        import fcntl
    except ImportError:                                     # Windows
        import msvcrt
        try:
            handle.seek(4096)                               # beside the text, so that others can read who holds it
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def holder():
    """Who holds the computer now, or None."""
    try:
        with open(LOCK, "r+") as handle:
            if _lock(handle):
                return None
            handle.seek(0)
            return handle.read().strip() or "a qualification run"
    except OSError:
        return None


def stand_aside(what):
    """Heavy work calls this first: it does not start beside a qualification run."""
    if os.environ.get("PULSE_QUALIFICATION_CHILD"):
        return
    who = holder()
    if who:
        raise SystemExit(f"{what} was not started: this computer is reserved for {who}.")


# ----- what this program and the others use --------------------------------------------------------------------------------
class _Usage(ctypes.Structure):                             # rusage_info_v0 of macOS
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(n, ctypes.c_uint64) for n in (
        "user", "system", "idle_wakeups", "interrupt_wakeups", "pageins", "wired", "resident", "footprint", "start", "exit")]


def memory_mb():
    """(MB, what it is): memory that belongs to this process now. macOS: the footprint that Activity Monitor shows."""
    if sys.platform == "darwin":
        usage = _Usage()
        if ctypes.CDLL(None).proc_pid_rusage(os.getpid(), 0, ctypes.byref(usage)) == 0:
            return round(usage.footprint / 1048576, 1), "physical footprint"
    from verify_hardware_output import rss_mb
    return rss_mb(), "resident memory"


def _busy():
    """(busy, all) processor time of the whole computer since it started, in one unit; None where it cannot be read."""
    if sys.platform == "darwin":
        library, ticks, count = ctypes.CDLL(None), (ctypes.c_uint32 * 4)(), ctypes.c_uint32(4)
        library.mach_host_self.restype = ctypes.c_uint32
        if library.host_statistics(ctypes.c_uint32(library.mach_host_self()), 3, ticks, ctypes.byref(count)):
            return None
        user, system, idle, nice = ticks
        return user + system + nice, user + system + nice + idle
    if sys.platform == "win32":
        idle, kernel, user = (ctypes.c_uint64() for _ in range(3))
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return None
        whole = kernel.value + user.value
        return whole - idle.value, whole
    try:
        with open("/proc/stat") as handle:
            ticks = [int(n) for n in handle.readline().split()[1:9]]
        return sum(ticks) - ticks[3] - ticks[4], sum(ticks)
    except (OSError, ValueError):
        return None


class HostWatch:
    """Percent of the whole computer that other programs used since the last question."""

    def __init__(self):
        self.last = self._now()

    @staticmethod
    def _now():
        return _busy(), time.process_time(), time.monotonic()

    def others(self):
        before, self.last = self.last, self._now()
        if before[0] is None or self.last[0] is None:
            return None
        whole = (self.last[0][1] - before[0][1]) % 2 ** 32 if sys.platform == "darwin" else self.last[0][1] - before[0][1]
        busy = (self.last[0][0] - before[0][0]) % 2 ** 32 if sys.platform == "darwin" else self.last[0][0] - before[0][0]
        seconds = self.last[2] - before[2]
        if whole <= 0 or seconds <= 0:
            return None
        own = (self.last[1] - before[1]) / seconds / (os.cpu_count() or 1) * 100
        return round(max(0.0, busy / whole * 100 - own), 1)


def source(folder):
    """{"revision", "clean"}: the exact commit under test."""
    def git(*words):
        return subprocess.run(["git", "-C", folder, *words], capture_output=True, text=True, timeout=30)
    try:
        head, changed = git("rev-parse", "HEAD"), git("status", "--porcelain")
        if head.returncode == 0 and changed.returncode == 0:
            return {"revision": head.stdout.strip(), "clean": not changed.stdout.strip()}
    except (OSError, subprocess.SubprocessError):
        pass
    return {"revision": None, "clean": False}


# ----- the readings of a run -----------------------------------------------------------------------------------------------
def combine_sessions(parts):
    """One total of FrameTiming.summary() of every output session. Each reopen after an unplug starts a new session.

    Jitter needs two frames. A session that has sent none or one has no jitter yet (None): it is left out, and
    when no session has one the total stays None, because "not known" is not 0."""
    known = [p["jitter_ms"] for p in parts if p["jitter_ms"] is not None]
    return {**{key: sum(p[key] for p in parts) for key in ("frames", "late", "dropped", "write_errors")},
            "max_interval_ms": max(p["max_interval_ms"] for p in parts), "jitter_ms": max(known) if known else None,
            "rate_hz": parts[-1]["rate_hz"], "sessions": len(parts)}


def keep_reading(after, take, errors, last, every=60, clock=time.monotonic):
    """A callback that takes reading 0 now and reading n at n x ``every`` seconds, up to ``last``. ``tick.missed`` counts the skipped.

    - The times are counted from the start, so a late callback does not push the later readings back.
    - A reading that fails is an error of the run, and the next one still comes: on 25 December one failure silently
      ended all later readings.
    - After a delay of more than a whole interval the readings in between are missed, not made up afterwards."""
    state = {"began": None, "number": 0}

    def tick():
        if state["began"] is None:
            state["began"] = clock()
        try:
            take()
        except Exception as exc:
            errors.append(f"reading: {type(exc).__name__}: {exc}")
        finally:
            passed = clock() - state["began"]
            following = max(state["number"] + 1, int(passed // every) + 1)
            tick.missed += min(following, last + 1) - state["number"] - 1
            state["number"] = following
            if following <= last:
                after(max(1, round((following * every - passed) * 1000)), tick)
    tick.missed = 0
    return tick


def unplug_times(minutes, every, room=10):
    """Minutes at which the interface is unplugged. The last test needs ``room`` seconds to finish before the run ends.

    On 25 December a run of 20 minutes unplugged a tenth time in its last moment, and failed for it."""
    times, number = [], 1
    while every > 0 and (minutes - number * every) * 60 >= room - 1e-6:
        times.append(round(number * every, 6))
        number += 1
    return times


def longest_without_reading(r):
    """Minutes, counted from the start of the run and to its end."""
    times = [0, *(s["minute"] for s in r["samples"]), r["elapsed_minutes"]]
    return round(max(b - a for a, b in zip(times, times[1:])), 1)


# ----- the verdict ---------------------------------------------------------------------------------------------------------
def rehearsal_limits(r):
    """[(name, value, limit in words, met)] about the program. ``r``: the record of verify_service_rehearsal.py."""
    faults, wanted = r["injected_faults"], r.get("faults_requested", 0)
    # Expected is a failed write to the unplugged interface while it is unplugged. Counted twice: by time, and one by one.
    outside = max(r["write_errors"] - sum(f.get("write_errors_in_window") or 0 for f in faults), len(r["write_errors_unexpected"]),
                  abs(r["write_errors"] - r["write_errors_expected"]))
    lines = [
        ("length", r["elapsed_minutes"], f"at least {r['minutes']:g} minutes", r["elapsed_minutes"] >= r["minutes"]),
        ("frames", r["frames"], f"at least {FRAMES_SHARE:.0%} of the {r['frames_due']} due", r["frames"] >= FRAMES_SHARE * r["frames_due"] > 0),
        ("late frames", r["dmx_late"], "0", r["dmx_late"] == 0),
        ("dropped frames", r["dmx_dropped"], "0", r["dmx_dropped"] == 0),
        ("write errors not caused by the unplug test", outside, "0", outside == 0),
        ("unexpected output stops", len(r["output_faults"]), "0", not r["output_faults"]),
        ("output running at the end", r["output_running_at_end"], "yes", r["output_running_at_end"] is True),
        ("unplug tests", f"{sum(bool(f.get('ok')) for f in faults)} of {wanted}", "all done and all recovered",
         len(faults) == wanted and all(f.get("ok") is True and (f.get("write_errors_in_window") or 0) > 0 for f in faults)),
        ("blackout checks", r["blackout_checks"], "at least 1", r["blackout_checks"] > 0),
        ("failed blackout checks", r["blackout_failures"], "0", r["blackout_failures"] == 0),
        ("errors in actions", r["error_count"], "0", r["error_count"] == 0),
        ("network frames out of order", r["loopback_sequence_errors"], "0", r["loopback_sequence_errors"] == 0),
        ("longest window pause, ms", r["tk_longest_stall_ms"], f"at most {WINDOW_PAUSE_MS}", r["tk_longest_stall_ms"] <= WINDOW_PAUSE_MS),
        ("longest time without a reading, minutes", longest_without_reading(r), f"at most {READING_GAP_MINUTES:g}",
         bool(r["samples"]) and longest_without_reading(r) <= READING_GAP_MINUTES),
    ]
    early = [s["memory_mb"] for s in r["samples"] if 15 <= s["minute"] < 30]
    late = [s["memory_mb"] for s in r["samples"] if s["minute"] >= r["minutes"] - 15]
    if r["minutes"] >= 60:
        growth = round(statistics.median(late) - statistics.median(early), 1) if early and late else None
        lines.append(("memory growth, MB", growth, f"at most {MEMORY_GROWTH_MB}", growth is not None and growth <= MEMORY_GROWTH_MB))
    return lines


def host_limits(r):
    """The same about the computer and the source: did this run count?"""
    others = [s["others_percent"] for s in r["samples"][1:]]
    known = bool(others) and None not in others
    mean, most = (round(statistics.mean(others), 1), max(others)) if known else (None, None)
    return [("other programs, mean %", mean, f"at most {OTHERS_MEAN:g} of the computer", known and mean <= OTHERS_MEAN),
            ("other programs, busiest minute %", most, f"at most {OTHERS_MINUTE:g}", known and most <= OTHERS_MINUTE),
            ("exact commit", r["source"]["revision"], "a clean commit, unchanged to the end", bool(r["source"]["revision"]) and r["source"]["clean"]
             and r["source"] == r["source_at_end"])]


def verdict(program, host):
    if not program or not all(line[3] is True for line in program):
        return FAILED
    return PASSED if host and all(line[3] is True for line in host) else NOT_QUALIFYING


def table(lines):
    return "\n".join(f"  {'met   ' if met is True else 'NOT MET'} {name}: {value} (limit: {limit})" for name, value, limit, met in lines)


def main(words):
    if words[:1] == ["free"]:
        who = holder()
        print(f"reserved for {who}" if who else "free")
        return 1 if who else 0
    if words[:1] == ["quiet"]:
        watch = HostWatch()
        time.sleep(float(words[1]) if len(words) > 1 else 10)
        print(f"other programs use {watch.others()} % of this computer")
        return 0
    print(__doc__)
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
