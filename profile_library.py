"""Verified fixture profiles available for automatic RDM matching.

Bundled offline profiles plus the operator's own library (next to the console
preferences). A profile saved "for this RDM model" carries the RDM manufacturer,
model and personality it was verified for, so later imports match it exactly.
"""
import json
import os
import re
import tempfile
from pathlib import Path

from fixture_intelligence import parse_profile, validate_profile

MAX_PROFILE_BYTES = 256 * 1024


def bundled_directory():
    return Path(__file__).with_name("reference_artwork") / "offline_profiles"


def user_directory():
    from operator_preferences import preferences_path
    return preferences_path().with_name("fixture_profiles")


def _read(path):
    if path.stat().st_size > MAX_PROFILE_BYTES:
        raise ValueError(f"{path.name} exceeds 256 KiB")
    return parse_profile(path.read_text(encoding="utf-8"))


def load_profiles(directories=None):
    """(profiles, problems). Unreadable files are reported, never guessed at."""
    directories = directories if directories is not None else (bundled_directory(), user_directory())
    profiles, problems = [], []
    for directory in directories:
        directory = Path(directory)
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.json")):
            try:
                profiles.append(_read(path))
            except (OSError, ValueError, TypeError, KeyError) as exc:
                problems.append(f"{path.name}: {exc}")
    return profiles, problems


def profile_for_rdm(profile, responder):
    """A copy of a verified profile bound to the responder's RDM model and personality."""
    from rdm_import import responder_key
    key = responder_key(responder)
    if key is None:
        raise ValueError("This fixture did not report its RDM identity")
    profile = validate_profile(profile)
    if profile.get("preview_only"):
        raise ValueError("Preview-only profiles cannot control physical fixtures")
    if profile["footprint"] != responder.get("footprint"):
        raise ValueError(f"The profile has {profile['footprint']} channels; the fixture reports "
                         f"{responder.get('footprint')}")
    manufacturer_id, model_id, personality = key
    return validate_profile(dict(profile, rdm={"manufacturer_id": manufacturer_id, "model_id": model_id,
                                               "personality": personality}))


def save_profile(profile, directory=None):
    """Write a verified profile into the operator's library and return its path."""
    profile = validate_profile(profile)
    directory = Path(directory) if directory is not None else user_directory()
    directory.mkdir(parents=True, exist_ok=True)
    stem = f"{profile['manufacturer']} {profile['model']} {profile['footprint']}CH"
    if "rdm" in profile:
        rdm = profile["rdm"]
        stem += f" RDM {rdm['manufacturer_id']:04X}-{rdm['model_id']:04X}-P{rdm['personality']}"
    stem = re.sub(r"[^\w .-]+", "", stem).strip()[:120] or "Fixture profile"
    target = directory / f"{stem}.json"
    fd, temporary = tempfile.mkstemp(dir=directory, prefix=".profile-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(profile, out, indent=2)
            out.write("\n")
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return target
