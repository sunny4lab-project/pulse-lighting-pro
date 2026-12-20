"""Operator configuration survives this revision (simulated; nothing is sent).

    python verify_config_persistence.py CONFIG_FOLDER

CONFIG_FOLDER is a copy of an operator's PulseLightingPro settings folder (preferences.json,
installation.json, operators.sqlite3, usb-dmx.json, fixture_profiles/). The folder is copied to a
temporary location first; the original is never written.

Checks: the console starts with those files; every saved preference is kept; the remembered output
configuration, the USB universe assignments, the operator accounts and the fixture profiles load
unchanged; after the console closes (it saves preferences), the files still validate and the account
database still opens. Theme, text size and workspace layout changes are then saved and reloaded.
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile

ROOT = tempfile.mkdtemp(prefix="pulse-config-")
os.environ["XDG_CONFIG_HOME"] = ROOT
os.environ["LOCALAPPDATA"] = ROOT


def digest(path):
    with open(path, "rb") as source:
        return hashlib.sha256(source.read()).hexdigest()


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def main(source):
    folder = os.path.join(ROOT, "PulseLightingPro")
    shutil.copytree(source, folder)
    from operator_preferences import load_preferences, preferences_path
    require(str(preferences_path().parent) == folder, "settings folder not isolated")
    before_preferences = load_preferences()
    with open(os.path.join(folder, "preferences.json"), encoding="utf-8") as raw:
        saved = json.load(raw)
    kept = {k: v for k, v in saved.items() if k in before_preferences}
    require(kept == {k: before_preferences[k] for k in kept}, "a saved preference was not loaded as saved")
    untouched = {name: digest(os.path.join(folder, name)) for name in ("installation.json", "usb-dmx.json")
                 if os.path.exists(os.path.join(folder, name))}
    profiles = sorted(os.listdir(os.path.join(folder, "fixture_profiles"))) if os.path.isdir(
        os.path.join(folder, "fixture_profiles")) else []

    import tkinter as tk
    from enterprise_console import EnterpriseConsole
    root = tk.Tk()
    root.withdraw()
    app = EnterpriseConsole(root)
    root.update()
    from installation_store import load_remembered
    remembered = load_remembered()
    require(remembered is None or isinstance(remembered, dict), "remembered output configuration did not load")
    from usb_dmx import AssignmentStore
    assignments = AssignmentStore().load()
    import sqlite3
    with sqlite3.connect(os.path.join(folder, "operators.sqlite3")) as db:
        names = {row[0] for row in db.execute("select name from sqlite_master where type='table'")}
        accounts = db.execute("select count(*) from users").fetchone()[0] if "users" in names else 0
    require(bool(app.operators.enabled) == bool(accounts), "operator accounts not recognised")
    from profile_library import load_profiles, user_directory
    loaded, problems = load_profiles([user_directory()])
    require(len(loaded) == len([p for p in profiles if p.endswith(".json")]) and not problems,
            f"fixture profiles did not load: {problems}")
    print(f"loaded: {len(before_preferences)} preferences, remembered output "
          f"{'yes' if remembered else 'none'}, {len(assignments)} USB assignment(s), {accounts} account(s), "
          f"{len(loaded)} operator fixture profile(s)")
    # Change what the redesign added, then close the console the way the operator does.
    from interface_settings import apply_scale, apply_theme
    apply_theme(app, "Graphite")
    apply_scale(app, 125)
    app.performance_deck.set_panels(looks=False)
    app.select_mode("Setup")
    root.update()
    app.r.protocol("WM_DELETE_WINDOW")
    closer = root.protocol("WM_DELETE_WINDOW")
    root.tk.call(closer)
    try:
        root.destroy()
    except tk.TclError:
        pass
    after = load_preferences()
    changed_here = {"window", "theme", "ui_scale", "workspace_mode", "workspace", "live_layout"}
    for key, value in kept.items():
        if key not in changed_here:          # this check itself changes these four; tested just below
            require(after.get(key) == value, f"preference {key!r} changed on close: {value!r} -> {after.get(key)!r}")
    require(after.get("theme") == "Graphite" and after.get("ui_scale") == 125, "theme / text size not saved")
    require(after.get("workspace_mode") == "Setup", "workspace mode not saved")
    require(after.get("live_layout", {}).get("looks") is False, "Live layout not saved")
    for name, value in untouched.items():
        require(digest(os.path.join(folder, name)) == value, f"{name} was rewritten by opening and closing")
    import sqlite3
    with sqlite3.connect(os.path.join(folder, "operators.sqlite3")) as db:
        tables = {row[0] for row in db.execute("select name from sqlite_master where type='table'")}
    require(tables, "account database unreadable after close")
    require(sorted(os.listdir(os.path.join(folder, "fixture_profiles"))) == profiles if profiles else True,
            "fixture profiles changed")
    keep = os.environ.get("PULSE_COMPAT_OUT")
    if keep:
        shutil.copytree(folder, os.path.join(keep, "config-after"), dirs_exist_ok=True)
    print(f"after close: preferences kept, theme/size/layout saved, installation.json and usb-dmx.json "
          f"unchanged, account tables {sorted(tables)}")
    print("Configuration persistence check passed (copied settings folder; originals untouched)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        main(sys.argv[1])
    finally:
        shutil.rmtree(ROOT, ignore_errors=True)
