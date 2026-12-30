"""Phase 8C check: a show designed for a real show file, on a copy, without output.

    python verify_show_designer.py SHOW [--light GROUP=front|colour|alone ...]

Opens a copy of SHOW, designs the usual order of each kind of show, adds it as cues, plays every cue at the end of its fade, saves and opens it again.
It fails when a cue sets any channel but colour, brightness and aim, when an old cue or a light left alone changes, or when the original file changes.
Simulated: it says nothing about how the lights look.
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile

FOLDER = tempfile.mkdtemp(prefix="pulse-designer-check-")
os.environ["XDG_CONFIG_HOME"] = os.environ["LOCALAPPDATA"] = FOLDER
os.environ["PULSE_STUDIO_NO_KEY"] = "1"
MAY = {"Dimmer", "Red", "Green", "Blue", "White", "Amber", "Pan", "Tilt", "PanFine", "TiltFine"}


def mark(path):
    with open(path, "rb") as source:
        return hashlib.sha256(source.read()).hexdigest()


def main():
    import tkinter as tk
    from pathlib import Path
    from unittest import mock
    import color_mix
    import light_roles
    import scene_suggest
    import show_designer as designer
    from enterprise_console import EnterpriseConsole
    from show_project import load_show
    source = sys.argv[1]
    chosen = dict(item.split("=") for item in sys.argv[3:]) if sys.argv[2:3] == ["--light"] else {}
    first, problems = mark(source), []
    copy = Path(FOLDER) / "copy.json"
    shutil.copy(source, copy)
    root = tk.Tk()
    app = EnterpriseConsole(root)
    app.command_allowed = lambda *_a, **_k: True                      # as a signed-in Administrator
    with mock.patch("enterprise_console.filedialog.askopenfilename", return_value=str(copy)), mock.patch("enterprise_console.messagebox.askyesno", return_value=True):
        app.open_project()
    root.update()
    app.studio_layout["roles"].update(chosen)
    print(f"{len(app.patch.fixtures)} lights, {len(app.cues)} cues")
    for group, names, role, why in light_roles.by_group(app):
        print(f"  {group or 'No group'} ({len(names)}): {light_roles.WORDS[role]}{' - ' + why if why else ''}")
    old = json.loads(json.dumps({str(k): v for k, v in app.cues.items()}))
    alone = light_roles.of(app)["alone"]
    order_before = list(app.music.settings["order"])
    for kind in designer.KINDS:
        before = {n: dict(v) for n, v in app.patch.levels.items()}
        items = designer.design(designer.read(designer.usual(kind), kind), scene_suggest.rig_of(app), several=True)
        keys, ordered = designer.accept_show(app, items)
        print(f"{kind}: {len(items)} parts, {sum(map(len, keys))} cues, banks {keys[0][0][0]} to {keys[-1][-1][0]}" + (", order of service set" if ordered else ""))
        for sentence in designer.facts(items, app):
            print("   note:", sentence)
        for item, slots in zip(items, keys):
            for key, (scene, _seconds) in zip(slots, item.steps):
                cue = app.cues[key]
                if set(cue) != set(app.patch.fixtures) - alone:
                    problems.append(f"{kind}, {item.name}: not the right lights in cue {key}")
                dark = 0
                for name, values in cue.items():
                    changed = {k for k, v in values.items() if v != before[name].get(k)}
                    wrong = {k for k in changed if k not in MAY and color_mix.tint(k) is None}
                    if wrong:
                        problems.append(f"{kind}, {item.name}, {name}: sets {sorted(wrong)}")
                    dark += not (values.get("Dimmer", 255) and (not color_mix.can(values, "All lamps") or any(color_mix.seen(values))))
                if dark:
                    problems.append(f"{kind}, {item.name}: {dark} lights stay dark")
                app.cue_timing[key] = {**app.cue_timing[key], "fade_in": 0.0, "fade_out": 0.0}
                app.go_cue(key)
                got = {n: dict(app.patch.levels[n]) for n in cue}
                if got != cue:
                    problems.append(f"{kind}, {item.name}: the lights are not what cue {key} says")
        app.effects.load([])
        for name, values in before.items():
            app.patch.levels[name].update(values)
        app.active_cue = app.cue_baseline = None
    if {k: v for k, v in ((str(k), v) for k, v in json.loads(json.dumps({str(k): v for k, v in app.cues.items()})).items()) if k in old} != old:
        problems.append("a cue that was there has changed")
    if order_before and app.music.settings["order"] != order_before:
        problems.append("the order of service that was there has changed")
    saved = Path(FOLDER) / "saved.json"
    app.write_project(saved)
    if load_show(str(saved))[1] != app.cues:
        problems.append("the saved show does not have the same cues")
    if mark(source) != first:
        problems.append("THE ORIGINAL FILE CHANGED")
    print(f"{len(app.cues)} cues saved and opened again; the original file is unchanged" if mark(source) == first else "ORIGINAL CHANGED")
    for problem in problems[:40]:
        print("PROBLEM:", problem)
    print("Show designer:", "FAILED" if problems else "PASSED", "(simulated, no output)")
    sys.stdout.flush()
    os._exit(bool(problems))


if __name__ == "__main__":
    main()
