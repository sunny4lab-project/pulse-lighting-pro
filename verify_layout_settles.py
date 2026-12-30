"""Layout check: every page comes to rest at every window width, text size and theme.

    python verify_layout_settles.py [--quick] [--theme NAME] [--show COPY.json] [--json OUT]

A layout callback that changes what it measures can flip for ever. Tk then never returns from
update_idletasks: the console freezes and, on macOS, crashes. Such bands can be a few pixels wide, so
this sweeps instead of sampling. In separate processes, on the real console (demo show, output
disarmed, connected interfaces hidden from it, a fresh settings folder), it visits every page and

  * resize  - moves the window from 1920 down to 1150 px and back, at each text size;
  * change  - applies every text size and every theme at four window sizes.

After every step the page must come to rest within STEP_LIMIT seconds. One that does not is reported
with the page and size, the widgets that keep changing and the Python stack. The longest single stall
is reported too; it is inflated by the parallel runs (use --jobs 1 for a real figure). Exit code 1 on
any problem.
"""
import argparse
import collections
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
STEP_LIMIT = 25
DONT_WAIT = 2             # Tcl: take one event if there is any
SIZES = ((1280, 720), (1366, 768), (1536, 1024), (1920, 1080))


def child(kind, value, step, show, theme, out):
    import faulthandler
    os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
    import tkinter as tk
    from pathlib import Path
    from unittest.mock import patch
    import design_system as ds
    import enterprise_console
    import serial.tools.list_ports
    # A connected interface stays out of this: the Hardware page would run RDM discovery on it.
    serial.tools.list_ports.comports = lambda *_args, **_kwargs: []
    from church_demo import write_church_demo
    root = tk.Tk()
    app = enterprise_console.EnterpriseConsole(root)
    path = Path(show) if show else Path(tempfile.mkdtemp()) / "Demo.json"
    if not show:
        write_church_demo(path)
    with patch("enterprise_console.filedialog.askopenfilename", return_value=str(path)), \
         patch("enterprise_console.messagebox.askyesno", return_value=True):
        app.open_project()
    selected = kind.endswith(" selected")          # every fixture selected: other cards are shown then
    if selected:
        app.group_selection = set(app.patch.fixtures)
        app.programmer_selected.set(True)
        app.refresh_table()
    report = {"kind": kind, "value": value, "steps": 0, "slowest_ms": 0, "slowest": "", "errors": []}
    root.report_callback_exception = lambda _t, error, _tb: report["errors"].append(repr(error))
    moves, limit, seen = [0], [None], {}

    def moved(event):
        """Counts layout events. During a step that is overdue it notes which widgets keep changing
        between which sizes, then ends the process: that is the loop."""
        moves[0] += 1
        late = time.perf_counter() - limit[0] if limit[0] else 0
        if late > 0:
            seen.setdefault(str(event.widget), collections.Counter())[
                f"{event.width}x{event.height}+{event.x}+{event.y}"] += 1
        if late > 1.5:
            print("Widgets whose size or place keeps changing:", file=sys.stderr)
            flips = sorted((n for n in seen if len(seen[n]) > 1), key=lambda n: (n.count("."), n))
            for name in flips[:14]:
                try:
                    text = str(root.nametowidget(name).cget("text"))[:30]
                except (tk.TclError, KeyError):
                    text = ""
                print(f"  {name} '{text}' {dict(seen[name].most_common(4))}", file=sys.stderr)
            print(f"  ({len(flips)} of {len(seen)} widgets with events)", file=sys.stderr)
            faulthandler.dump_traceback(file=sys.stderr, all_threads=False)
            sys.stderr.flush()
            os._exit(3)
    root.bind_all("<Configure>", moved, add="+")
    ds.SYSTEM.set_theme(theme)
    root.update()
    if ds.SYSTEM.theme.name != theme:
        raise SystemExit(f"Not checked: the look is {ds.SYSTEM.theme.name}, not {theme}")

    def do(where, action, quiet=.05):
        """Run one step and wait until no layout event has come for ``quiet`` seconds."""
        with open(out + ".at", "w") as handle:
            handle.write(where)
        faulthandler.dump_traceback_later(STEP_LIMIT + 8, exit=True)     # a freeze without layout events
        began = time.perf_counter()
        limit[0] = began + STEP_LIMIT
        action()
        longest = last = time.perf_counter() - began
        last, count = time.perf_counter(), moves[0]
        while time.perf_counter() - last < quiet:
            before = time.perf_counter()
            busy = root.tk.dooneevent(DONT_WAIT)
            longest = max(longest, time.perf_counter() - before)
            if moves[0] != count:
                last, count = time.perf_counter(), moves[0]
            if not busy:
                time.sleep(.002)
        limit[0] = None
        faulthandler.cancel_dump_traceback_later()
        report["steps"] += 1
        if longest * 1000 > report["slowest_ms"]:
            report["slowest_ms"], report["slowest"] = round(longest * 1000), where

    def rest(where):
        do(where, lambda: None, .45)

    pages = [("Setup " + name, lambda n=name: app.select_setup_step(n)) for name in app.setup_step_buttons]
    pages += [(label, button.invoke) for label, button in app.nav_buttons.items()]
    pages += [(caption, lambda c=caption, l=label: app.select_workspace(c, l)) for caption, label in
              (("Fixture Inventory", "Fixtures"), ("Bulk Patch", "Patch"), ("Pixel Mapping", "Effects"), ("Network Routing", "Hardware"))]
    if kind.startswith("resize"):
        ds.SYSTEM.set_scale(int(value))
        widths = list(range(1920, 1149, -step))
        for index, (name, open_page) in enumerate(pages):
            do(f"{name}: open", open_page)
            for number, width in enumerate(widths if index % 2 == 0 else widths[::-1]):
                height = 720 if number % 2 else 1000
                do(f"{name}: {width}x{height} at {value} %", lambda: root.geometry(f"{width}x{height}+0+0"))
            rest(f"{name}: after resizing at {value} %")
    else:
        root.geometry(f"{value}+0+0")
        for name, open_page in pages:
            do(f"{name}: open", open_page)
            for scale in (*ds.SCALES, 100):
                do(f"{name}: {value} to {scale} %", lambda: ds.SYSTEM.set_scale(scale))
            for look in (*ds.THEMES, theme):
                do(f"{name}: {value} {look}", lambda: ds.SYSTEM.set_theme(look))
            rest(f"{name}: {value} after text sizes and themes")
    with open(out, "w") as handle:
        json.dump(report, handle)
    root.destroy()


def run(job):
    kind, value, step, show, theme = job
    out = tempfile.mktemp(suffix=".json")
    result = subprocess.run([sys.executable, os.path.abspath(__file__), "--child", kind, str(value), str(step),
                             show or "", theme, out], capture_output=True, text=True,
                            timeout=2400)
    if os.path.exists(out):
        with open(out) as handle:
            return json.load(handle)
    where = open(out + ".at").read() if os.path.exists(out + ".at") else "start"
    return {"kind": kind, "value": value, "stuck": where, "exit": result.returncode, "stack": result.stderr[-6000:]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--step", type=int, default=16, help="pixels between window widths")
    parser.add_argument("--quick", action="store_true", help="48 px steps")
    parser.add_argument("--jobs", type=int, default=max(1, min(4, (os.cpu_count() or 2) // 2)))
    parser.add_argument("--show", help="a COPY of a show to use instead of the demo")
    parser.add_argument("--json")
    parser.add_argument("--theme", default="Midnight", help="the look the windows are resized in")
    parser.add_argument("--only", help="run only jobs whose name contains this, e.g. 'resize 125'")
    parser.add_argument("--child", nargs=6, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        kind, value, step, show, theme, out = args.child
        child(kind, value, int(step), show, theme, out)
        return 0
    import design_system as ds
    step = 48 if args.quick else args.step
    jobs = [("resize" + state, scale, step, args.show, args.theme) for state in ("", " selected") for scale in ds.SCALES]
    jobs += [("change" + state, f"{w}x{h}", step, args.show, args.theme) for state in ("", " selected") for w, h in SIZES]
    jobs = [job for job in jobs if not args.only or args.only in f"{job[0]} {job[1]}"]
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        reports = list(pool.map(run, jobs))
    failed = False
    for report in reports:
        bad = report.get("stuck") or report.get("errors")
        failed = failed or bool(bad)
        title = f"{report['kind']} {report['value']}"
        if report.get("stuck"):
            print(f"FROZE  {title}: {report['stuck']} (exit {report['exit']})\n{report['stack']}")
        else:
            print(f"{'PROBLEM' if bad else 'ok':7s}{title}: {report['steps']} steps, longest stall "
                  f"{report['slowest_ms']} ms ({report['slowest']})")
            for item in sorted(set(report["errors"])):
                print("   error:", item)
    if args.json:
        with open(args.json, "w") as handle:
            json.dump(reports, handle, indent=1)
    print("Layout check " + ("FAILED" if failed else "passed"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
