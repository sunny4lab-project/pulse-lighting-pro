"""Offline fixture patch exchange. Every applied migration is simulation-only."""
import capacity
import csv
import io
import json

from fixture_intelligence import parse_profile
from patch_engine import Fixture


FIELDS = ("name", "universe", "address", "group", "profile", "footprint", "channels")
MAX_BYTES = 16 * 1024 * 1024


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field: {key}")
        result[key] = value
    return result


def _integer(value, field, maximum):
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 3:
        value = int(value)
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError(f"{field} must be 1–{maximum}")
    return value


def _label(value, field):
    if not isinstance(value, str) or not value.strip() or not value.isprintable() or len(value) > 128:
        raise ValueError(f"Enter a printable {field} of up to 128 characters")
    return value.strip()


def read_patch(path, profiles):
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Patch file exceeds 16 MiB")
    source = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        document = json.loads(source, object_pairs_hook=_unique)
        if (not isinstance(document, dict) or document.get("format") != "pulse-fixture-patch-v1"
                or not isinstance(document.get("fixtures"), list)):
            raise ValueError("Expected a Pulse fixture patch v1 object")
        rows = document["fixtures"]
    elif path.suffix.lower() in {".csv", ".tsv"}:
        reader = csv.DictReader(io.StringIO(source), delimiter="\t" if path.suffix.lower() == ".tsv" else ",",
                                strict=True)
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)) or not {"name", "universe", "address"} <= set(headers):
            raise ValueError("Expected unique CSV/TSV headers including name, universe and address")
        rows = reader
    else:
        raise ValueError("Choose a CSV, TSV or JSON patch")
    fixtures = {}
    for number, row in enumerate(rows, 1):
        try:
            if not isinstance(row, dict) or None in row or any(value is None for value in row.values()):
                raise ValueError("Malformed fixture row")
            name = _label(row.get("name"), "fixture name")
            if name in fixtures:
                raise ValueError(f"Duplicate fixture {name}")
            universe = _integer(row.get("universe"), "Universe", capacity.UNIVERSES)
            address = _integer(row.get("address"), "Address", 512)
            group = _label(row.get("group") or "All", "group")
            model = _label(row.get("profile") or name, "profile name")
            channels = row.get("channels")
            if channels:
                channels = json.loads(channels, object_pairs_hook=_unique) if isinstance(channels, str) else channels
                profile = parse_profile(json.dumps({"model": model, "footprint": row.get("footprint"),
                                                   "channels": channels}))
            else:
                profile = profiles.get(model.casefold())
                if profile is None:
                    raise ValueError(f"No exact profile match for {model}")
                if row.get("footprint") and _integer(row["footprint"], "Footprint", 512) != profile["footprint"]:
                    raise ValueError(f"Footprint disagrees with profile {model}")
            width = profile["footprint"]
            if address + width > 513:
                raise ValueError(f"{name} crosses the end of universe {universe}")
            fixtures[name] = Fixture(name, universe, address, width, dict(profile["channels"]), group)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Fixture row {number}: {exc}") from exc
    if not fixtures:
        raise ValueError("Patch contains no fixtures")
    return fixtures


def plan_patch(patch, incoming):
    for name, fixture in incoming.items():
        if name in patch.fixtures:
            removed = patch.fixtures[name].channels.keys() - fixture.channels.keys()
            if removed:
                raise ValueError(f"{name}: cannot remove existing attributes ({', '.join(sorted(removed))}); "
                                 "saved cues and stage settings may refer to them")
    fixtures = patch.fixtures | incoming
    universes = {}
    for fixture in fixtures.values():
        universes.setdefault(fixture.universe, []).append(fixture)
    for universe, entries in universes.items():
        entries.sort(key=lambda fixture: fixture.address)
        for previous, current in zip(entries, entries[1:]):
            if current.address < previous.address + previous.footprint:
                raise ValueError(f"Universe {universe}, slot {current.address}: "
                                 f"{previous.name} overlaps {current.name}")
    return fixtures


def apply_patch(patch, incoming):
    fixtures = plan_patch(patch, incoming)
    levels = patch.levels | {
        name: {channel: patch.levels.get(name, {}).get(channel, 0) for channel in fixture.channels}
        for name, fixture in incoming.items()
    }
    patch.blackout = True
    patch.simulation_only = True
    patch.fixtures = fixtures
    patch.levels = levels


def write_patch(path, fixtures):
    rows = [{"name": f.name, "universe": f.universe, "address": f.address, "group": f.group,
             "profile": "", "footprint": f.footprint, "channels": f.channels}
            for f in fixtures.values()]
    if path.suffix.lower() == ".json":
        path.write_text(json.dumps({"format": "pulse-fixture-patch-v1", "fixtures": rows},
                                   indent=2) + "\n", encoding="utf-8")
    elif path.suffix.lower() in {".csv", ".tsv"}:
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, FIELDS, delimiter="\t" if path.suffix.lower() == ".tsv" else ",")
            writer.writeheader()
            for row in rows:
                writer.writerow(row | {"channels": json.dumps(row["channels"])})
    else:
        raise ValueError("Choose CSV, TSV or JSON")
