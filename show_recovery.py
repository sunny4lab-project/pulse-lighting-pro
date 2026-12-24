"""Project-scoped autosave snapshots. Existing show files are never overwritten."""
from hashlib import sha256
from pathlib import Path
import re
import tempfile
import time

_NAME=re.compile(r"snapshot-[0-9]{20}\.json\Z")


def recovery_directory(project):
    project=Path(project)
    return project.with_name(project.name+".recovery")


def snapshots(directory):
    return sorted((p for p in Path(directory).iterdir() if _NAME.fullmatch(p.name)
                   and p.is_file() and not p.is_symlink()),reverse=True)


def fingerprint(path):
    digest=sha256()
    with Path(path).open("rb") as source:
        for block in iter(lambda:source.read(65536),b""):
            digest.update(block)
    return digest.digest()


def save_snapshot(project, writer, retain):
    if type(retain) is not int or not 1<=retain<=20:
        raise ValueError("Keep between 1 and 20 recovery versions")
    directory=recovery_directory(project)
    directory.mkdir(exist_ok=True)
    if directory.is_symlink():
        raise ValueError("Recovery directory must be a regular directory")
    existing=snapshots(directory)
    with tempfile.TemporaryDirectory(dir=directory,prefix=".write-") as staging:
        candidate=Path(staging)/"snapshot.json"
        writer(candidate)
        if not existing or fingerprint(candidate)!=fingerprint(existing[0]):
            candidate.replace(directory/f"snapshot-{time.time_ns():020d}.json")
    import leftovers
    leftovers.clean(directory)
    versions=snapshots(directory)
    for old in versions[retain:]:
        old.unlink()
    return len(versions[:retain])
