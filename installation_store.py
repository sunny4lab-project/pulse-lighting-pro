"""Durable storage for reviewed Installation Output configurations.

A stored configuration only restores the *reviewed* fixture envelopes and
routes. It never arms output: the operator must still arm from blackout and
confirm the routes, exactly as for a freshly entered configuration.
"""
import json
import os
from pathlib import Path
import tempfile

from operator_preferences import preferences_path

MAX_BYTES = 512 * 1024 * 1024          # a guard against a wrong file, not a limit on lights: 8,192 need about 40 MB


def remembered_path():
    return preferences_path().parent / "installation.json"


def read_config(path):
    """Read and parse a configuration file without validating it against a patch."""
    with Path(path).open("rb") as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Installation configuration is too large")
    config = json.loads(raw)
    if not isinstance(config, dict) or not isinstance(config.get("fixtures"), list) \
            or not isinstance(config.get("routes"), dict):
        raise ValueError("Installation configuration needs fixtures and routes")
    return config


def write_config(config, path):
    """Atomically write a configuration so a crash never leaves a partial file."""
    path = Path(path)
    data = json.dumps(config, indent=2 if len(config.get("fixtures", ())) <= 256 else None, sort_keys=True).encode("utf-8")
    if len(data) > MAX_BYTES:
        raise ValueError("Installation configuration is too large")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".pulse-installation-")
    try:
        with os.fdopen(fd, "wb") as target:
            target.write(data)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def remember(config, path=None):
    path = Path(path or remembered_path())
    write_config(config, path)
    facts = path.stat()
    _routes.update(facts=(str(path), facts.st_mtime_ns, facts.st_size), routes=dict(config.get("routes", {})))


_routes = {"facts": None, "routes": {}}


def stored_routes(path=None):
    """Only the routes of the stored set-up, for windows that show them again and again. The file (40 MB with 8,192 lights) is read
    anew only when it has changed: reading it took the DMX output's lock for up to 80 ms."""
    path = Path(path or remembered_path())
    try:
        facts = path.stat()
        facts = (str(path), facts.st_mtime_ns, facts.st_size)
    except OSError:
        return {}
    if _routes["facts"] != facts:
        config = load_remembered(path)
        _routes.update(facts=facts, routes=dict(config.get("routes", {})) if config else {})
    return dict(_routes["routes"])


def load_remembered(path=None):
    """Return the last reviewed configuration, or None if none is stored or readable."""
    try:
        return read_config(path or remembered_path())
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return None
