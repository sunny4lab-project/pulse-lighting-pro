"""Which source revision this program was built from.

Packaging writes ``build_info.json`` (revision, branch, build time, builder) next to the program;
``PulseLightingPro --version`` prints it, and the packaged self-test checks that it is there. A source
checkout reports ``git rev-parse HEAD`` instead."""
import json
import subprocess
import sys
from pathlib import Path

FILE = "build_info.json"


def _bundle_folder():
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) if base else Path(__file__).resolve().parent


def build_info():
    path = _bundle_folder() / FILE
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("revision"), str):
                return {**data, "source": "packaged"}
        except (OSError, ValueError):
            pass
    try:
        revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=Path(__file__).resolve().parent,
                                  capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        revision = ""
    return {"revision": revision or "unknown", "source": "checkout"}


def write_build_info(folder, revision, branch="", builder=""):
    """Used by the packaging scripts before PyInstaller runs."""
    from datetime import datetime, timezone
    data = {"revision": revision, "branch": branch, "builder": builder,
            "built": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    Path(folder, FILE).write_text(json.dumps(data, indent=1), encoding="utf-8")
    return data


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "write":
        print(json.dumps(write_build_info(".", sys.argv[2], *sys.argv[3:5])))
    else:
        print(json.dumps(build_info()))
