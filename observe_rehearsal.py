"""A second opinion on a service rehearsal, from outside the rehearsed program.

    python observe_rehearsal.py run run.json -- COMMAND ...              runs a rehearsal, watches it, and compares at the end
    python observe_rehearsal.py check run.json                           compares; exit 0 when all figures agree, else 1
    python observe_rehearsal.py busy [seconds]                           which programs use this computer now

COMMAND is the whole rehearsal with ``--json run.json``, through the guard:
    guarded.sh python verify_service_rehearsal.py --minutes 180 ... --json run.json
The observer has to stand outside the guard: macOS does not let a guarded program use ps and top.
Exit of ``run``: that of the rehearsal; 1 also when it passed and the figures do not agree.

It asks macOS' own tools (ps, top, iostat), not the rehearsal. ``check`` recalculates frame times and recoveries from
the record of every frame (run.frames.bin). It only looks: no program is ended, no service is changed. Only the names of
programs are written down, never their command lines.
"""
import argparse
import array
import json
import os
import statistics
import subprocess
import sys
import threading
import time

KNOWN = {                                                   # what the usual macOS background work is
    "mediaanalysisd": "photo and video analysis", "mediaanalysisd-access": "photo and video analysis", "photoanalysisd": "photo analysis",
    "photolibraryd": "photo library", "mds": "Spotlight file index", "mds_stores": "Spotlight file index", "mdworker_shared": "Spotlight file index",
    "mdworker": "Spotlight file index", "backupd": "Time Machine backup", "cloudd": "iCloud", "bird": "iCloud Drive", "fileproviderd": "cloud files",
    "WindowServer": "drawing the screen", "softwareupdated": "software update", "mobileassetd": "system downloads", "syspolicyd": "program checks",
    "XprotectService": "malware check", "trustd": "certificate checks", "spotlightknowledged": "Spotlight suggestions", "suggestd": "Siri suggestions"}


def explain(name):
    return "malware check" if name.startswith("XProtect") else KNOWN.get(name, "")


def seconds(text):
    """ps time: [[days-]hours:]minutes:seconds"""
    days, _, rest = text.rpartition("-")
    total = 0.0
    for part in rest.split(":"):
        total = total * 60 + float(part)
    return total + int(days or 0) * 86400


def processes():
    """{pid: (processor seconds so far, name)}"""
    out = subprocess.run(["ps", "-Axo", "pid=,time=,comm="], capture_output=True, text=True, timeout=30).stdout
    found = {}
    for line in out.splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3:
            found[int(parts[0])] = (seconds(parts[1]), os.path.basename(parts[2]))
    return found


def busiest(before, after, elapsed, leave_out=(), most=6):
    """[(name, percent of the whole computer, what it is)] between two looks. A process that started in between counts from 0."""
    used, whole = {}, elapsed * (os.cpu_count() or 1)
    for pid, (now, name) in after.items():
        if pid not in leave_out:
            old = before.get(pid)
            used[name] = used.get(name, 0.0) + max(0.0, now - (old[0] if old and old[1] == name else 0.0))
    ranked = sorted(used.items(), key=lambda item: -item[1])[:most]
    return [(name, round(100 * value / whole, 2), explain(name)) for name, value in ranked if value / whole >= .0005]


def footprint_mb(pid):
    """The memory column of top: what Activity Monitor shows. None where it cannot be read."""
    if sys.platform != "darwin":
        return None
    out = subprocess.run(["top", "-l", "1", "-pid", str(pid), "-stats", "pid,mem"], capture_output=True, text=True, timeout=30).stdout
    for line in reversed(out.splitlines()):
        words = line.split()
        if len(words) == 2 and words[0] == str(pid):
            text = words[1].rstrip("+-")
            return float(text[:-1]) * {"K": 1 / 1024, "M": 1, "G": 1024}.get(text[-1], 1 / 1048576)
    return None


class HostBusy:
    """Percent of the whole computer in use, as iostat prints it, once per interval."""

    def __init__(self, every):
        self.values, self.process = [], None
        if sys.platform == "darwin":
            self.process = subprocess.Popen(["iostat", "-n", "0", "-w", str(max(1, round(every)))], stdout=subprocess.PIPE, text=True)
            threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        first = True
        for line in self.process.stdout:
            words = line.split()
            if len(words) >= 3 and words[0].isdigit():
                if not first:                               # the first line is the mean since the computer started
                    self.values.append(100 - int(words[2]))
                first = False

    def close(self):
        if self.process:
            self.process.terminate()
            self.process.wait(10)
            self.process.stdout.close()


def run_and_watch(path, command, every):
    process = subprocess.Popen(command)                       # the guard replaces itself by the rehearsal: the same process number
    watcher = threading.Thread(target=watch, args=(process.pid, beside(path, ".host.jsonl"), every, process.poll), daemon=True)
    watcher.start()
    code = process.wait()
    watcher.join(every + 30)
    try:
        agreed = check(path)
    except (OSError, ValueError, KeyError) as error:
        print(f"The figures could not be compared: {type(error).__name__}: {error}")
        agreed = 1
    return code or agreed


def watch(pid, path, every, ended=lambda: None):
    host, before, looked = HostBusy(every), processes(), time.time()
    ours = {os.getpid(), host.process.pid if host.process else 0}
    try:
        with open(path, "w", encoding="utf-8") as out:
            due = looked
            while pid in before and ended() is None:
                print(json.dumps({"time": round(looked, 2), "pid": pid, "cpu_s": before[pid][0], "memory_mb": footprint_mb(pid)}), file=out, flush=True)
                due += every
                while time.time() < due and ended() is None:
                    time.sleep(min(.5, max(.01, due - time.time())))
                now, at = processes(), time.time()
                print(json.dumps({"from": round(looked, 2), "to": round(at, 2), "host_busy": host.values[-1] if host.values else None,
                                  "busiest": busiest(before, now, at - looked, {pid, *ours})}), file=out, flush=True)
                before, looked = now, at
    finally:
        host.close()


# ----- the comparison ------------------------------------------------------------------------------------------------------
def frame_figures(numbers, target):
    """Everything again from (seconds, brightness) pairs. A gap over an unplugged stretch is not a late frame."""
    frames = late = dropped = 0
    longest, last, broke, failures, breaks = 0.0, None, None, 0, []
    for at, value in zip(numbers[::2], numbers[1::2]):
        if value < 0:
            failures += 1
            if broke is None:
                broke, last = at, None
                breaks.append({"from": at, "back": None, "lit": None})
            continue
        frames += 1
        if breaks and breaks[-1]["back"] is None:
            breaks[-1]["back"] = at
            broke = None
        if breaks and breaks[-1]["lit"] is None and value > 0:
            breaks[-1]["lit"] = at
        if last is not None:
            gap = at - last
            longest = max(longest, gap)
            if gap > 1.5 * target:
                late += 1
                dropped += max(0, round(gap / target) - 1)
        last = at
    return {"frames": frames, "late": late, "dropped": dropped, "longest_ms": round(longest * 1000, 1), "failed_writes": failures,
            "breaks": [{"dark_s": None if b["lit"] is None else round(b["lit"] - b["from"], 2),
                        "back_s": None if b["back"] is None else round(b["back"] - b["from"], 2)} for b in breaks]}


def compare(run, numbers, host):
    """[(what, the rehearsal's figure, the independent one, allowed difference, agrees)]"""
    seen, rows = frame_figures(numbers, run["frame_interval_s"]), []

    def add(what, own, other, allowed):
        rows.append((what, own, other, allowed, own is not None and other is not None and abs(own - other) <= allowed))
    sessions = run["output_sessions"]
    ours = run.get("process")
    seen_pids = {r["pid"] for r in host if "pid" in r}
    rows.append(("the process that was watched", ours, sorted(seen_pids), "", seen_pids == {ours}))
    # With several lines the others go on while this one is away: those frames never came to the interface that is watched.
    alone = [b["back_s"] for b, f in zip(seen["breaks"], run["injected_faults"]) if f.get("independent") and b["back_s"] is not None]
    add("frames sent", run["frames"] - round(sum(alone) / run["frame_interval_s"]), seen["frames"], 3 * sessions + 2 * len(alone))       # each opening and closing sends a dark frame that is not timed
    add("late frames", run["dmx_late"], seen["late"], 0)
    add("dropped frames", run["dmx_dropped"], seen["dropped"], 0)
    add("longest gap, ms", run["dmx_max_interval_ms"], seen["longest_ms"], 5)
    faults = run["injected_faults"]
    add("failed writes at the unplugged interface", run["write_errors_expected"], seen["failed_writes"], 0)
    add("unplugged and put back", len(faults), sum(b["back_s"] is not None for b in seen["breaks"]), 0)
    dark = [b["dark_s"] for b in seen["breaks"]]
    add("recoveries that stayed dark until the operator's release", sum(f.get("ok") is True for f in faults),
        sum(d is None or d >= f["window_s"] - .5 for d, f in zip(dark, faults)), 0)
    begin, end = run["started_at"], run["ended_at"]
    own = [r for r in host if "cpu_s" in r and begin <= r["time"] <= end]
    spans = [r for r in host if "from" in r and begin <= r["from"] and r["to"] <= end]
    if len(own) >= 2:
        share = 100 * (own[-1]["cpu_s"] - own[0]["cpu_s"]) / (own[-1]["time"] - own[0]["time"])
        add("processor, % of one core", run["cpu_percent_mean"], round(share, 1), 2)
        busy = [r["host_busy"] for r in spans if r["host_busy"] is not None]
        others = [s["others_percent"] for s in run["samples"][1:] if s["others_percent"] is not None]
        if busy and others:
            add("other programs, % of the computer", round(statistics.mean(others), 1),
                round(statistics.mean(busy) - share / (run.get("processors") or os.cpu_count() or 1), 1), 2)
        memory = [r["memory_mb"] for r in own if r["memory_mb"] is not None]
        if memory:
            add("memory, middle value, MB", round(statistics.median(s["memory_mb"] for s in run["samples"]), 1), round(statistics.median(memory), 1), 15)
    else:
        rows.append(("processor, memory and other programs", "in the record", "too few looks from outside", "", False))
    return rows


def busiest_of_run(host, begin, end):
    """Mean over the run: [(name, percent of the computer, what it is)]"""
    spans = [r for r in host if "from" in r and begin <= r["from"] and r["to"] <= end]
    used, whole = {}, sum(r["to"] - r["from"] for r in spans)
    for r in spans:
        for name, percent, _what in r["busiest"]:
            used[name] = used.get(name, 0) + percent * (r["to"] - r["from"])
    return [(name, round(value / whole, 2), explain(name)) for name, value in sorted(used.items(), key=lambda item: -item[1])[:8]] if whole else []


def beside(path, ending):
    return os.path.splitext(path)[0] + ending


def check(path):
    with open(path, encoding="utf-8") as handle:
        run = json.load(handle)
    numbers = array.array("d")
    with open(beside(path, ".frames.bin"), "rb") as handle:
        numbers.frombytes(handle.read())
    with open(beside(path, ".host.jsonl"), encoding="utf-8") as handle:
        host = [json.loads(line) for line in handle if line.strip()]
    rows = compare(run, numbers, host)
    for what, own, other, allowed, agrees in rows:
        print(f"  {'agrees ' if agrees else 'DIFFERS'} {what}: rehearsal {own}, independent {other} (allowed difference {allowed})")
    print("Busiest other programs over the run (mean % of the whole computer):")
    for name, percent, what in busiest_of_run(host, run["started_at"], run["ended_at"]):
        print(f"  {percent:5.2f}  {name}{f' ({what})' if what else ''}")
    good = all(row[4] for row in rows)
    print("The figures " + ("agree" if good else "DO NOT AGREE") + f". Verdict of the rehearsal itself: {run['verdict']}")
    return 0 if good else 1


def main(words):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modes = parser.add_subparsers(dest="mode", required=True)
    one = modes.add_parser("run")
    one.add_argument("run")
    one.add_argument("--every", type=float, default=60, help="seconds between two looks")
    modes.add_parser("check").add_argument("run")
    modes.add_parser("busy").add_argument("seconds", type=float, nargs="?", default=10)
    command = words[words.index("--") + 1:] if "--" in words else []
    args = parser.parse_args(words[:words.index("--")] if command else words)
    if args.mode == "run":
        if args.run not in command:
            parser.error("the command after -- needs --json with the same file")
        return run_and_watch(args.run, command, args.every)
    if args.mode == "check":
        return check(args.run)
    before, at = processes(), time.time()
    time.sleep(args.seconds)
    for name, percent, what in busiest(before, processes(), time.time() - at, {os.getpid()}, 10):
        print(f"{percent:5.2f} %  {name}{f' ({what})' if what else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
