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
REPEATABLE = ("No function", "Reserved", "Not used")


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


def save_profile(profile, directory=None, replaced=None):
    """Write a verified profile into the operator's library and return its path.

    A working profile is never overwritten silently: when a file of the same name already holds a
    different profile, it is moved to ``superseded/`` (kept, with its time stamp) and its new path is
    appended to ``replaced`` so the caller can tell the operator."""
    profile = validate_profile(profile)
    directory = Path(directory) if directory is not None else user_directory()
    directory.mkdir(parents=True, exist_ok=True)
    stem = f"{profile['manufacturer']} {profile['model']} {profile['footprint']}CH"
    if "rdm" in profile:
        rdm = profile["rdm"]
        stem += f" RDM {rdm['manufacturer_id']:04X}-{rdm['model_id']:04X}-P{rdm['personality']}"
    if profile.get("revision", 1) > 1:
        stem += f" v{profile['revision']}"      # a new version never takes the earlier file's name
    stem = re.sub(r"[^\w .-]+", "", stem).strip()[:120] or "Fixture profile"
    target = directory / f"{stem}.json"
    if "rdm" in profile:
        # The operator's latest choice for an RDM model replaces earlier ones (kept, not deleted).
        for other in sorted(directory.glob("*.json")):
            if other == target:
                continue
            try:
                existing = _read(other)
            except (OSError, ValueError, TypeError, KeyError):
                continue
            if existing.get("rdm") == profile["rdm"] and existing.get("revision", 1) == profile.get("revision", 1):
                retired = directory / "superseded"
                retired.mkdir(exist_ok=True)
                kept = retired / f"{other.stem}-{int(os.path.getmtime(other))}.json"
                os.replace(other, kept)
                if replaced is not None:
                    replaced.append(kept)
    if target.exists():
        try:
            same = _read(target) == profile
        except (OSError, ValueError, TypeError, KeyError):
            same = False
        if not same:
            retired = directory / "superseded"
            retired.mkdir(exist_ok=True)
            kept = retired / f"{target.stem}-{int(os.path.getmtime(target))}.json"
            os.replace(target, kept)
            if replaced is not None:
                replaced.append(kept)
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


def collect_profile(manufacturer, model, mode, reference, functions):
    """Build a profile from the editor fields; every channel must be named from the manual."""
    from fixture_intelligence import validate_profile
    problems = []
    if not manufacturer.strip() or not model.strip():
        problems.append("Enter the manufacturer and model.")
    if not reference.strip():
        problems.append("Enter the manual or chart you took the channels from (for example 'User manual v2, "
                        "19CH mode table').")
    missing = [str(offset) for offset, name in enumerate(functions, start=1) if not name.strip()]
    if missing:
        problems.append("Give every channel its function from the manual (use 'No function' for unused "
                        "channels). Missing: channel " + ", ".join(missing[:12]) + ("…" if len(missing) > 12 else ""))
    channels, seen = {}, {}
    for offset, name in enumerate(functions, start=1):
        name = " ".join(name.split())
        if not name:
            continue
        if name in REPEATABLE:
            name = f"{name} (ch {offset})"
        if name.casefold() in seen:
            problems.append(f"Channel {offset} repeats '{name}' (also channel {seen[name.casefold()]}). Use a "
                            "distinct name, e.g. 'Dimmer 2'.")
            continue
        seen[name.casefold()] = offset
        channels[name] = offset
    if channels and "Dimmer" not in channels and not missing:
        import fixture_pixels
        channels = fixture_pixels.complete(channels)            # an RGB bar or PAR: Pulse dims its colours instead
        if "Dimmer" not in channels:
            problems.append("Pulse needs one channel named Dimmer (the fixture's master intensity), or colours it can dim, "
                            "to keep the fixture dark during blackout.")
    if problems:
        raise ValueError("\n".join(problems))
    documentation = f"{reference.strip()} · {mode.strip()}" if mode.strip() else reference.strip()
    return validate_profile({"manufacturer": manufacturer.strip(), "model": model.strip(),
                             "footprint": len(functions), "channels": channels, "documentation": documentation[:256]})


def show_mapping_differences(patch, profile):
    """Fixtures already in the show that look like this profile (same footprint, mostly the same
    channel names) but whose channels sit on different offsets: a sign that one of the two was
    corrected on the rig (the show's mapping is the one that was tested). Returns
    [(fixture name, {channel: (show offset, profile offset)})]."""
    wanted = profile.get("channels", {})
    found = []
    for name, fixture in getattr(patch, "fixtures", {}).items():
        if fixture.footprint != profile.get("footprint"):
            continue
        shared = set(fixture.channels) & set(wanted)
        if len(shared) < max(3, int(.7 * len(wanted))):
            continue
        moved = {key: (fixture.channels[key], wanted[key]) for key in sorted(shared)
                 if fixture.channels[key] != wanted[key]}
        if moved:
            found.append((name, moved))
    return found
