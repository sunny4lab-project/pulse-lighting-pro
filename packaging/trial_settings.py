"""PyInstaller runtime hook of the Phase 8 trial package.

The trial has a settings folder of its own, PulseLightingPro-Trial10, beside the installed console's and never in it: shows,
interface assignments and preferences of the version used in services stay as they are. It starts with empty settings, and with
automatic fixture discovery off, so nothing is asked of a plugged-in DMX interface unless the operator does."""
import json
import os
from pathlib import Path


def separate(environment, windows=os.name == "nt", home=None):
    if environment.get("PULSE_EDITION"):
        return None                                     # a helper process of the trial: everything is set already
    environment["PULSE_EDITION"] = "TRIAL, not for services"
    home = home or Path.home()
    key, usual = ("LOCALAPPDATA", home / "AppData" / "Local") if windows else ("XDG_CONFIG_HOME", home / ".config")
    base = Path(environment.get(key) or usual) / "PulseLightingPro-Trial10"
    environment[key] = str(base)
    preferences = base / "PulseLightingPro" / "preferences.json"
    try:
        if not preferences.exists():
            preferences.parent.mkdir(parents=True, exist_ok=True)
            preferences.write_text(json.dumps({"auto_rdm_discovery": False}), encoding="utf-8")
    except OSError:
        pass
    return base


separate(os.environ)
