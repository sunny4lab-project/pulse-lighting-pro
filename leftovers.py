"""Removes the unfinished files a killed program leaves behind.

Every file is written beside its place under a hidden temporary name and then moved over the old one, so a file is always
whole. If the program is killed in between, the temporary one stays. ``clean`` takes away exactly those: the names this
program gives them, ordinary files only, and only after ten minutes, so another running copy is never disturbed."""
import os
import re
import stat
import time

AGE = 600                          # seconds
_RANDOM = "[a-z0-9_]{8}"           # what tempfile puts in a name
_FILE = re.compile(rf"\.pulse-{_RANDOM}\.tmp|\.profile-{_RANDOM}\.tmp"
                   rf"|\.(?:pulse-(?:backup|installation|mapping|settings|favorites)|effect-presets)-{_RANDOM}")
_FOLDER = re.compile(rf"\.write-{_RANDOM}")          # show_recovery.save_snapshot


def _old(path, now, kind):
    info = os.lstat(path)
    return kind(info.st_mode) and now - info.st_mtime > AGE


def clean(directory, now=None):
    """Remove old leftovers directly inside ``directory``; returns their names. Never raises."""
    now, removed = time.time() if now is None else now, []
    try:
        names = os.listdir(directory)
    except OSError:
        return removed
    for name in names:
        path = os.path.join(directory, name)
        try:
            if _FILE.fullmatch(name) and _old(path, now, stat.S_ISREG):
                os.unlink(path)
                removed.append(name)
            elif _FOLDER.fullmatch(name) and _old(path, now, stat.S_ISDIR):
                inside = os.listdir(path)
                if all((item == "snapshot.json" or _FILE.fullmatch(item)) and _old(os.path.join(path, item), now, stat.S_ISREG)
                       for item in inside):
                    for item in inside:
                        os.unlink(os.path.join(path, item))
                    os.rmdir(path)
                    removed.append(name)
        except OSError:
            continue                          # in use or not ours to remove: leave it
    return removed
