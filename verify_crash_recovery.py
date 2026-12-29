"""Unexpected shutdown during a live show: the program is killed outright (SIGKILL / TerminateProcess), then started again.

    python verify_crash_recovery.py SHOW.json [PROFILE_DIR]

Output runs to the mock ENTTEC of verify_hardware_output.py; no serial port and no network interface is used.
  1. The show plays live with effects, a value is edited and not saved, the console's own autosave runs (15 s, its shortest
     setting), and the process is killed in the middle of playback.
  2. A new process: output is off and blackout is on, the saved show is byte for byte as saved and opens, and the recovery copy
     has the unsaved edit and opens too.
  3. The process is killed 12 times at random moments while it does nothing but save: the show opens every time.
What the interface or the fixtures do on the DMX line while the program is gone is hardware behaviour: see the rig checklist.
"""
import hashlib
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
EDIT = 77


def digest(path):
    with open(path, "rb") as source:
        return hashlib.sha256(source.read()).hexdigest()


def play(show, profiles):
    """Child: a live show until it is killed."""
    import verify_hardware_output as vho
    from verify_service_rehearsal import load_real_show
    if profiles:
        shutil.copytree(profiles, os.path.join(vho.CONFIG, "PulseLightingPro", "fixture_profiles"), dirs_exist_ok=True)
    rig = vho.Rig(8)
    app = rig.app
    load_real_show(rig, show)
    rig.start()
    app.write_project(show)
    print("SAVED", digest(show), flush=True)
    app.autosave_project, app.autosave_due = show, None
    app.autosave_seconds.set(15)
    order = sorted(app.cues)
    busiest = max(order, key=lambda key: len(app.cue_effects.get(key) or []))
    app.go_cue(busiest)
    rig.run(3)
    name = next(iter(app.patch.fixtures))
    app.program_attributes({"Dimmer": EDIT}, names=[name])
    live = app.live_output                                 # running but dark means: a fault, then the automatic reconnect
    print("LIVE", live.running, app.patch.blackout, len(app.effects.layers),
          f"reconnects={live.reconnects} fault={getattr(live, 'interrupted', None) or app.installation_fault or 'none'}"
          f" message={live.message}", flush=True)
    while True:
        rig.run(1)
        if os.path.isdir(show + ".recovery") and any(n.startswith("snapshot-") for n in os.listdir(show + ".recovery")):
            print("AUTOSAVED", app.live_output.running, flush=True)


def save_forever(show):
    from show_project import load_show
    from verify_hardware_output import Rig
    rig = Rig(8)
    rig.app.restore_project(show, recovery=False, confirm=False)
    assert load_show(show)
    print("SAVING", flush=True)
    while True:
        rig.app.write_project(show)


def reopen(show):
    """Child: a fresh start after the crash."""
    import tkinter as tk
    from enterprise_console import EnterpriseConsole
    from show_recovery import recovery_directory, snapshots
    root = tk.Tk()
    root.withdraw()
    app = EnterpriseConsole(root)
    root.update()
    live = getattr(app, "live_output", None)
    assert app.patch.blackout and not app.armed and not (live is not None and live.running), "Started with output on"
    app.restore_project(show, recovery=False, confirm=False)
    cues, first = len(app.cues), next(iter(app.patch.fixtures))
    assert cues and app.patch.blackout, "The saved show did not open in blackout"
    if os.path.isdir(recovery_directory(show)):
        app.restore_project(str(snapshots(recovery_directory(show))[0]), recovery=True, confirm=False)
        assert app.patch.levels[first]["Dimmer"] == EDIT, "The recovery copy lacks the unsaved edit"
        assert len(app.cues) == cues and app.patch.blackout and not app.armed
        print("RECOVERED the unsaved edit;", end=" ")
    print("REOPENED", len(app.patch.fixtures), cues, flush=True)
    os._exit(0)


def child(*arguments, config=None):
    env = dict(os.environ)
    if config:
        env["XDG_CONFIG_HOME"] = env["LOCALAPPDATA"] = config
    return subprocess.Popen([sys.executable, os.path.abspath(__file__), *arguments], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, env=env)


def until(process, word, seconds):
    """Read the child's lines up to the one that starts with ``word``."""
    end, seen = time.monotonic() + seconds, []
    while time.monotonic() < end:
        line = process.stdout.readline()
        if not line:
            break
        seen.append(line.strip())
        if line.startswith(word):
            return line.strip()
    process.kill()
    raise SystemExit(f"No {word}: " + "\n".join(seen[-12:]))


def main(source, profiles=""):
    folder = tempfile.mkdtemp(prefix="pulse-crash-")
    show = os.path.join(folder, "Service.json")
    shutil.copyfile(source, show)
    process = child("--play", show, profiles)
    saved = until(process, "SAVED", 60).split()[1]
    live = until(process, "LIVE", 60)
    assert live.split()[1:3] == ["True", "False"], live
    assert until(process, "AUTOSAVED", 60).split()[1] == "True", "Output was not running when autosave ran"
    time.sleep(random.uniform(.2, 1.5))
    process.kill()
    process.wait()
    assert digest(show) == saved, "The saved show changed"
    print(f"Killed during live playback with {live.split()[3]} effect layer(s); the saved show is unchanged")
    config = tempfile.mkdtemp(prefix="pulse-crash-config-")
    print("New start: output off, blackout on;", until(child("--reopen", show, config=config), "RECOVERED", 60))
    shutil.rmtree(show + ".recovery")
    for _round in range(12):
        process = child("--save", show)
        until(process, "SAVING", 60)
        time.sleep(random.uniform(.02, .6))
        process.kill()
        process.wait()
        from show_project import load_show
        assert load_show(show)[1], "The show did not open after a kill during saving"
    until(child("--reopen", show, config=config), "REOPENED", 60)
    left = [name for name in os.listdir(folder) if name.endswith(".tmp")]
    print(f"Killed 12 times while saving: the show opened every time ({len(left)} unfinished temporary file(s) left beside it)")
    print("Crash recovery check passed (simulated: mock ENTTEC, no physical output)")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "--play":
        play(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "")
    elif mode == "--save":
        save_forever(sys.argv[2])
    elif mode == "--reopen":
        reopen(sys.argv[2])
    elif mode:
        main(*sys.argv[1:3])
    else:
        raise SystemExit(__doc__)
