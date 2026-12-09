"""Build the bundled offline fixture library from Open Fixture Library and QLC+ checkouts.

    python tools/build_fixture_library.py <open-fixture-library checkout> <qlcplus checkout>

Writes reference_artwork/fixture_library/library.json.gz and SOURCES.json. Both
upstream libraries are redistributable: Open Fixture Library under the MIT License,
QLC+ fixture definitions under the Apache License 2.0 (see LICENSES.md). Channel
functions are taken only from what each definition declares (fixture_formats.py).
"""
import gzip
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fixture_formats import ofl_profiles, qxf_profiles  # noqa: E402
from fixture_intelligence import validate_profile         # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "reference_artwork" / "fixture_library"


def commit(path):
    return subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()


def main(ofl, qlc):
    ofl, qlc = Path(ofl), Path(qlc)
    entries, skipped, fixtures = [], 0, {"Open Fixture Library": 0, "QLC+": 0}
    manufacturers = json.loads((ofl / "fixtures" / "manufacturers.json").read_text(encoding="utf-8"))
    for path in sorted((ofl / "fixtures").glob("*/*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if "redirectTo" in data or "modes" not in data:
            continue                                   # an alias for another fixture
        profiles, rejected = ofl_profiles(data, path.parent.name, manufacturers,
                                          source="Open Fixture Library", license_name="MIT")
        skipped += len(rejected)
        fixtures["Open Fixture Library"] += bool(profiles)
        for item in profiles:
            item["meta"]["reference"] = f"ofl:{path.parent.name}/{path.stem}"
            entries.append(item)
    for path in sorted((qlc / "resources" / "fixtures").glob("*/*.qxf")):
        try:
            profiles, rejected = qxf_profiles(path.read_bytes(), source="QLC+ fixture library",
                                              license_name="Apache-2.0")
        except ValueError:
            skipped += 1
            continue
        skipped += len(rejected)
        fixtures["QLC+"] += bool(profiles)
        for item in profiles:
            item["meta"]["reference"] = f"qlc:{path.parent.name}/{path.stem}"
            entries.append(item)
    for item in entries:
        item["profile"] = validate_profile(item["profile"])        # every bundled profile validates
    OUT.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"version": 1, "entries": entries}, separators=(",", ":"), sort_keys=True)
    with gzip.GzipFile(OUT / "library.json.gz", "wb", mtime=0) as out:
        out.write(payload.encode("utf-8"))
    sources = {"open_fixture_library": {"repository": "https://github.com/OpenLightingProject/open-fixture-library",
                                        "commit": commit(ofl), "license": "MIT"},
               "qlcplus": {"repository": "https://github.com/mcallegari/qlcplus", "commit": commit(qlc),
                           "license": "Apache-2.0"},
               "fixtures": fixtures, "profiles": len(entries), "modes_not_representable": skipped}
    (OUT / "SOURCES.json").write_text(json.dumps(sources, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(sources, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:3])
