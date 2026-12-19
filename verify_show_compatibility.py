"""Show-file and settings compatibility between revisions (simulated; nothing is sent).

    python verify_show_compatibility.py write OUT.json          # run with the OLD revision
    python verify_show_compatibility.py check OUT.json [SHOW.json ...]   # run with the NEW revision

``write`` builds a rich show in the running revision (church demo patch, 7 cues with names and
per-cue timing, effect layers and cue effects, palettes, stage positions, Timeline, stage views) and
saves it. ``check`` opens each show in this revision, saves it again and compares every section of
the two files; any loss or change fails. Extra SHOW.json files (operator shows) are checked the same
way. The operator's files are only read: copies are made in a temporary folder.
"""
import json
import os
import shutil
import sys
import tempfile
import time

CONFIG = tempfile.mkdtemp(prefix="pulse-compat-")
os.environ["XDG_CONFIG_HOME"] = CONFIG
os.environ["LOCALAPPDATA"] = CONFIG
IGNORED = {"saved_at", "version", "format_version", "application", "generator"}


def console():
    import tkinter as tk
    from enterprise_console import EnterpriseConsole
    root = tk.Tk()
    root.withdraw()
    app = EnterpriseConsole(root)
    app.command_allowed = lambda *a, **k: True
    root.update()
    return root, app


def write(path):
    from unittest import mock
    from church_demo import write_church_demo
    root, app = console()
    demo = os.path.join(CONFIG, "demo.json")
    write_church_demo(demo)
    with mock.patch("enterprise_console.messagebox.askyesno", return_value=True):
        app.restore_project(demo, recovery=False, confirm=False)
    root.update()
    names = list(app.patch.fixtures)
    heads = [n for n in names if "Front" in n or "Rear" in n]
    app.effects.add("Circle", heads[:8], rate=.25, depth=30)
    app.effects.add("Color Chase", names[:16], rate=.5, depth=100)
    keys = sorted(app.cues)
    if keys:
        app.set_cue_timing(keys[0], fade_in=1.5, fade_out=2.5, delay=.5, follow=4)
        app.cue_effects[keys[1]] = app.effects.to_data()
    app.positions[names[0]] = (.25, .4)
    app.write_project(path)
    root.destroy()
    print(f"wrote {path}: {len(names)} fixtures, {len(app.cues)} cues")


def canonical(path):
    with open(path, encoding="utf-8") as source:
        data = json.load(source)
    return {key: value for key, value in data.items() if key not in IGNORED}


def check(paths):
    from unittest import mock
    root, app = console()
    failures = []
    for original in paths:
        copy = os.path.join(CONFIG, "in-" + os.path.basename(original))
        shutil.copyfile(original, copy)
        with mock.patch("enterprise_console.messagebox.askyesno", return_value=True), \
                mock.patch("enterprise_console.messagebox.showerror") as error:
            app.restore_project(copy, recovery=False, confirm=False)
            root.update()
        if error.called:
            failures.append(f"{original}: open failed: {error.call_args}")
            continue
        resaved = os.path.join(CONFIG, "out-" + os.path.basename(original))
        app.write_project(resaved)
        before, after = canonical(copy), canonical(resaved)
        added = sorted(set(after) - set(before))
        for key in sorted(set(before) | set(after)):
            if key in added:
                continue                      # a section older files did not have: written with its default
            if before.get(key) != after.get(key):
                failures.append(f"{os.path.basename(original)}: section {key!r} changed on open and save")
        keep = os.environ.get("PULSE_COMPAT_OUT")
        if keep:
            shutil.copyfile(resaved, os.path.join(keep, "resaved-" + os.path.basename(original)))
        if added:
            print(f"  added with defaults: {', '.join(f'{k}={after[k]!r}' for k in added)}")
        print(f"{os.path.basename(original)}: {len(app.patch.fixtures)} fixtures, {len(app.cues)} cues, "
              f"{len(app.effects.layers)} effect layers, {len(app.cue_stack)} Timeline entries, "
              f"sections {sorted(before)} — {'same' if not any(original in f for f in failures) else 'CHANGED'}")
    root.destroy()
    if failures:
        raise SystemExit("\n".join(failures))
    print("Show compatibility check passed (simulated; operator files read only)")


if __name__ == "__main__":
    try:
        if len(sys.argv) >= 3 and sys.argv[1] == "write":
            write(sys.argv[2])
        elif len(sys.argv) >= 3 and sys.argv[1] == "check":
            check(sys.argv[2:])
        else:
            sys.exit(__doc__)
    finally:
        shutil.rmtree(CONFIG, ignore_errors=True)
