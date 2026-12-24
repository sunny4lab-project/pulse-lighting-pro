"""PyInstaller start-up hook of the macOS PREVIEW app (build_local_macos.sh with PREVIEW=1).

The preview keeps its settings in ~/.config/PulseLightingPro-Preview, never in the folder of the installed console,
so trying it cannot change that console's accounts, USB assignment, installation or preferences. The first start
turns off automatic fixture discovery, so nothing is asked of a plugged-in DMX interface unless the operator does."""
import json
import os
from pathlib import Path

if not os.environ.get("XDG_CONFIG_HOME"):
    base = Path.home() / ".config" / "PulseLightingPro-Preview"
    os.environ["XDG_CONFIG_HOME"] = str(base)
    preferences = base / "PulseLightingPro" / "preferences.json"
    try:
        if not preferences.exists():
            preferences.parent.mkdir(parents=True, exist_ok=True)
            preferences.write_text(json.dumps({"auto_rdm_discovery": False}))
    except OSError:
        pass
