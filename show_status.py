"""What the Shows page says about the open show's file: where it is, whether it is saved, what can be recovered.
Reads file times only; nothing here writes next to a show."""
from hashlib import sha256
from pathlib import Path
import os
import tempfile
import time

from show_recovery import recovery_directory, snapshots


def fingerprint(app):
    """Digest of the show as it would be saved now, or None when it cannot be written (for example mid-edit)."""
    with tempfile.TemporaryDirectory(prefix="pulse-show-") as folder:
        path = Path(folder) / "show.json"
        try:
            app.write_project(str(path))
            return sha256(path.read_bytes()).hexdigest()
        except (OSError, ValueError, TypeError, KeyError):
            return None


def when(stamp, now=None):
    """'today at 21:04', 'yesterday at 09:30' or '12 Dec at 18:00'."""
    now = time.time() if now is None else now
    day, today = time.localtime(stamp), time.localtime(now)
    clock = time.strftime("%H:%M", day)
    if day[:3] == today[:3]:
        return f"today at {clock}"
    if day[:3] == time.localtime(now - 86400)[:3]:
        return f"yesterday at {clock}"
    return f"{day.tm_mday} {time.strftime('%b' if day.tm_year == today.tm_year else '%b %Y', day)} at {clock}"


def short_folder(path, limit=56):
    """The folder as a person reads it: ~ for home, the middle left out when it is long."""
    text = str(Path(path).parent)
    home = str(Path.home())
    if text == home or text.startswith(home + os.sep):
        text = "~" + text[len(home):]
    if len(text) <= limit:
        return text
    parts = text.split(os.sep)
    head, tail = parts[0] or os.sep + parts[1], parts[-1]
    return f"{head}{os.sep}…{os.sep}{tail[-(limit - len(head) - 4):]}"


def facts(path, now=None):
    """{'file','folder','saved','backup','versions','newest'} of a show file; missing parts are None or 0."""
    result = {"file": None, "folder": None, "saved": None, "backup": None, "versions": 0, "newest": None}
    if not path:
        return result
    path = Path(path)
    result.update(file=path.name, folder=short_folder(path))
    try:
        result["saved"] = when(path.stat().st_mtime, now)
    except OSError:
        pass
    try:
        result["backup"] = when(path.with_name(path.name + ".bak").stat().st_mtime, now)
    except OSError:
        pass
    try:
        versions = snapshots(recovery_directory(path))
        result["versions"] = len(versions)
        if versions:
            result["newest"] = when(versions[0].stat().st_mtime, now)
    except OSError:
        pass
    return result
