"""Add the show-verified v2 profile for the owner's 19-channel moving heads to the operator's library.

Adds one new file. Never replaces or moves an existing profile: if a file with the same name is
already there, it is left alone (and reported when it differs). The v1 profiles stay as they are;
RDM import then offers both and the operator chooses.

    python install_owner_profile.py            # into the console's own profile library
    python install_owner_profile.py --check    # report only
"""
import argparse
import hashlib
import shutil
import sys
from pathlib import Path

import profile_library
from fixture_intelligence import validate_profile, parse_profile

SOURCE = Path(__file__).with_name("reference_artwork") / "owner_profiles"


def install(directory=None, check=False):
    directory = Path(directory) if directory is not None else profile_library.user_directory()
    results = []
    for source in sorted(SOURCE.glob("*.json")):
        validate_profile(parse_profile(source.read_text(encoding="utf-8")))
        target = directory / source.name
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if target.exists():
            same = hashlib.sha256(target.read_bytes()).hexdigest() == digest
            results.append((source.name, "already installed" if same else "a different file has this name: left unchanged"))
            continue
        if check:
            results.append((source.name, "not installed"))
            continue
        directory.mkdir(parents=True, exist_ok=True)
        temporary = directory / f".{source.name}.tmp"
        shutil.copyfile(source, temporary)
        temporary.replace(target)
        results.append((source.name, "installed"))
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--directory")
    args = parser.parse_args(argv)
    for name, state in install(args.directory, args.check):
        print(f"{state}: {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
