"""Import physically discovered RDM fixtures into the patch.

RDM reports identity, personality, footprint and start address. It does not
report what each channel does, so every imported fixture uses a verified
profile, and its channel mapping must be confirmed by an operator before any
physical control (Installation Output) can use it.

Pure logic, no GUI. Discovery itself is unchanged: rows come from the Hardware
Manager's existing RDM responder results.
"""
import hashlib
import json
from dataclasses import dataclass, field

from fixture_intelligence import validate_profile
from patch_engine import Fixture
from patch_exchange import plan_patch

READY = "Ready"


@dataclass(frozen=True)
class ImportRow:
    uid: str
    responder: dict
    profile: dict = None
    match: str = ""            # how the profile was chosen
    status: str = READY
    candidates: tuple = field(default=(), compare=False)

    @property
    def ready(self):
        return self.status == READY

    @property
    def address(self):
        return self.responder.get("address")

    @property
    def footprint(self):
        return self.responder.get("footprint")

    def rdm_key(self):
        return responder_key(self.responder)


def responder_key(responder):
    """(manufacturer_id, model_id, personality) or None when the responder gave no device info."""
    values = tuple(responder.get(key) for key in ("manufacturer_id", "model_id", "personality_index"))
    return values if all(type(value) is int for value in values) else None


def _profile_identity(profile):
    return (profile["manufacturer"].casefold(), profile["model"].casefold(), profile["footprint"],
            tuple(sorted(profile["channels"].items())))


def matching_profiles(responder, profiles):
    """Verified profiles whose RDM identity and footprint equal the responder's (duplicates collapsed)."""
    key = responder_key(responder)
    if key is None:
        return ()
    found = {}
    for profile in profiles:
        rdm = profile.get("rdm")
        if (not rdm or profile.get("preview_only")
                or (rdm["manufacturer_id"], rdm["model_id"], rdm["personality"]) != key
                or profile["footprint"] != responder.get("footprint")):
            continue
        found.setdefault(_profile_identity(profile), profile)
    return tuple(found.values())


def review(patch, responders, universe, profiles, assigned=None):
    """One ImportRow per responder, with its profile match and any blocking issue.

    ``assigned`` maps a responder key (see responder_key) to a profile the operator
    chose for that RDM model and personality in this import.
    """
    if type(universe) is not int or not 1 <= universe <= 256:
        raise ValueError("Universe must be 1–256")
    profiles = [validate_profile(profile) for profile in profiles]
    assigned = assigned or {}
    imported = {record["uid"]: name for name, record in rdm_records(patch).items()}
    rows = []
    for responder in responders:
        uid = responder.get("uid", "")
        key = responder_key(responder)
        footprint, address = responder.get("footprint"), responder.get("address")
        candidates = matching_profiles(responder, profiles)
        profile, match = None, ""
        if key in assigned:
            profile, match = validate_profile(assigned[key]), "Chosen by operator"
        elif len(candidates) == 1:
            profile, match = candidates[0], "RDM identity"
        if key is None or type(footprint) is not int:
            status = "No device information from this fixture"
        elif not 1 <= footprint <= 512 or type(address) is not int or not 1 <= address <= 513 - footprint:
            status = "DMX address unassigned or outside the universe"
        elif uid in imported:
            status = f"Already patched as {imported[uid]}"
        elif profile is None:
            status = ("Several verified profiles match; choose one" if len(candidates) > 1
                      else "Needs a verified profile")
        elif profile.get("preview_only"):
            status = "Preview-only profile cannot control physical fixtures"
        elif profile["footprint"] != footprint:
            status = f"Profile has {profile['footprint']} channels; the fixture reports {footprint}"
        else:
            status = READY
        rows.append(ImportRow(uid, dict(responder), profile, match, status, candidates))
    return _mark_conflicts(patch, rows, universe)


def _addressed(row):
    """True when the responder reports a usable start address (others cannot overlap anything)."""
    return (type(row.address) is int and type(row.footprint) is int and 1 <= row.footprint <= 512
            and 1 <= row.address <= 513 - row.footprint)


def _mark_conflicts(patch, rows, universe):
    """Address overlaps with the current patch and between discovered fixtures."""
    def span(start, size):
        return start, start + size - 1

    existing = [(fixture.name, *span(fixture.address, fixture.footprint))
                for fixture in patch.fixtures.values() if fixture.universe == universe]
    marked = []
    for row in rows:
        if not row.ready:
            marked.append(row)
            continue
        first, last = span(row.address, row.footprint)
        clash = next((f"Overlaps {name} (slots {a}–{b})" for name, a, b in existing
                      if first <= b and a <= last), None)
        if clash is None:
            clash = next((f"Overlaps RDM fixture {other.uid} at {other.address:03d}" for other in rows
                          if other is not row and _addressed(other)
                          and not other.status.startswith("Already patched")
                          and first <= other.address + other.footprint - 1 and other.address <= last), None)
        marked.append(row if clash is None else ImportRow(row.uid, row.responder, row.profile, row.match,
                                                          clash, row.candidates))
    return marked


def plan_import(patch, rows, selected, universe, group):
    """Fixtures to add for the selected ready rows, validated against the whole patch."""
    if type(universe) is not int or not 1 <= universe <= 256:
        raise ValueError("Universe must be 1–256")
    group = (group or "").strip()
    if not group or len(group) > 64 or not group.isprintable():
        raise ValueError("Enter a printable group name")
    if patch.simulation_only and patch.fixtures:
        raise ValueError("This is a simulation-only show. Open an empty or physical show to import "
                         "physical fixtures.")
    selected = set(selected)
    chosen = [row for row in rows if row.uid in selected]
    if not chosen or len(chosen) != len(selected):
        raise ValueError("Select at least one discovered fixture")
    blocked = [row for row in chosen if not row.ready]
    if blocked:
        raise ValueError("Resolve these before importing:\n" +
                         "\n".join(f"{row.uid}: {row.status}" for row in blocked[:8]))
    taken = set(patch.fixtures)
    counters = {}
    incoming, records = {}, {}
    for row in sorted(chosen, key=lambda row: row.address):
        model = row.profile["model"][:56]
        number = counters.get(model, 0)
        while True:
            number += 1
            name = f"{model} {number}"
            if name not in taken:
                break
        counters[model] = number
        taken.add(name)
        incoming[name] = Fixture(name, universe, row.address, row.profile["footprint"],
                                 dict(row.profile["channels"]), group)
        manufacturer_id, model_id, personality = row.rdm_key()
        records[name] = {"uid": row.uid, "manufacturer_id": manufacturer_id, "model_id": model_id,
                         "personality": personality,
                         "profile": {key: row.profile[key] for key in ("manufacturer", "model", "documentation")
                                     if key in row.profile},
                         "confirmed": None}
        if row.profile.get("ranges"):
            records[name]["ranges"] = {key: [list(entry) for entry in entries]
                                       for key, entries in row.profile["ranges"].items()}
    plan_patch(patch, incoming)
    return incoming, records


def apply_import(patch, planned):
    """Add the planned fixtures atomically. Blackout is engaged; mappings start unconfirmed."""
    incoming, records = planned
    plan_patch(patch, incoming)
    if patch.simulation_only and not patch.fixtures:
        patch.simulation_only = False
    patch.blackout = True
    for name, fixture in incoming.items():
        patch.fixtures[name] = fixture
        patch.levels[name] = {channel: 0 for channel in fixture.channels}
    rdm_records(patch).update({name: dict(record) for name, record in records.items()})
    return list(incoming)


# ----- channel mapping confirmation -------------------------------------------
def rdm_records(patch):
    """The patch's RDM import records, pruned of fixtures that no longer exist."""
    records = getattr(patch, "rdm_fixtures", None)
    if records is None:
        records = patch.rdm_fixtures = {}
    for name in [name for name in records if name not in patch.fixtures]:
        del records[name]
    return records


def mapping_signature(fixture, record):
    payload = {"uid": record["uid"], "universe": fixture.universe, "address": fixture.address,
               "footprint": fixture.footprint, "channels": sorted(fixture.channels.items())}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def mapping_state(patch, name):
    """'confirmed', 'changed' (confirmed for a different patch) or 'unconfirmed'."""
    record = rdm_records(patch).get(name)
    if record is None:
        return None
    confirmed = record.get("confirmed")
    if not confirmed:
        return "unconfirmed"
    return "confirmed" if confirmed.get("signature") == mapping_signature(patch.fixtures[name], record) \
        else "changed"


def confirm_mapping(patch, names, operator, when):
    """Record that an operator checked these fixtures' channel mapping against the fixture."""
    records = rdm_records(patch)
    names = list(names)
    if not names or any(name not in records for name in names):
        raise ValueError("Select imported RDM fixtures to confirm")
    if not isinstance(operator, str) or not operator.strip() or len(operator) > 64:
        raise ValueError("A signed-in operator is required to confirm a channel mapping")
    for name in names:
        record = records[name]
        record["confirmed"] = {"by": operator.strip(), "at": when,
                               "signature": mapping_signature(patch.fixtures[name], record)}


def revoke_mapping(patch, names):
    records = rdm_records(patch)
    for name in names:
        if name in records:
            records[name]["confirmed"] = None


def identical_fixtures(patch, name):
    """Imported fixtures reporting the same RDM model and personality, with the same footprint."""
    records = rdm_records(patch)
    record = records[name]
    key = (record["manufacturer_id"], record["model_id"], record["personality"])
    footprint = patch.fixtures[name].footprint
    return sorted((other for other, item in records.items()
                   if (item["manufacturer_id"], item["model_id"], item["personality"]) == key
                   and patch.fixtures[other].footprint == footprint),
                  key=lambda other: (patch.fixtures[other].universe, patch.fixtures[other].address))


def remap_fixtures(patch, names, profile):
    """Give patched RDM fixtures a corrected channel layout. Universe, address, footprint and group
    stay as patched; levels return to zero, blackout is engaged and each mapping must be confirmed again."""
    from dataclasses import replace
    profile = validate_profile(profile)
    if profile.get("preview_only"):
        raise ValueError("Preview-only profiles cannot control physical fixtures")
    records = rdm_records(patch)
    names = list(dict.fromkeys(names))
    if not names or any(name not in records for name in names):
        raise ValueError("Select imported RDM fixtures")
    wrong = [name for name in names if patch.fixtures[name].footprint != profile["footprint"]]
    if wrong:
        raise ValueError(f"The corrected chart has {profile['footprint']} channels; {wrong[0]} is patched with "
                         f"{patch.fixtures[wrong[0]].footprint}. Change the fixture's personality instead.")
    for name in names:
        fixture = patch.fixtures[name]
        patch.fixtures[name] = replace(fixture, channels=dict(profile["channels"]))
        patch.levels[name] = {channel: 0 for channel in profile["channels"]}
        record = records[name]
        record["profile"] = {key: profile[key] for key in ("manufacturer", "model", "documentation") if key in profile}
        record.pop("ranges", None)
        if profile.get("ranges"):
            record["ranges"] = {key: [list(entry) for entry in entries] for key, entries in profile["ranges"].items()}
        record["confirmed"] = None
    patch.blackout = True
    return names


def mapping_problems(patch):
    """Imported fixtures whose channel mapping is not confirmed for the current patch."""
    problems = []
    for name in sorted(rdm_records(patch)):
        state = mapping_state(patch, name)
        if state == "unconfirmed":
            problems.append(f"{name}: channel mapping not confirmed")
        elif state == "changed":
            problems.append(f"{name}: patch changed since its channel mapping was confirmed")
    return problems


# ----- show file ---------------------------------------------------------------
def encode_records(patch):
    return [{"name": name, **record} for name, record in sorted(rdm_records(patch).items())]


def decode_records(data, patch):
    if not isinstance(data, list) or len(data) > 4096:
        raise ValueError("Invalid RDM fixture records")
    records = {}
    for item in data:
        if not isinstance(item, dict) or item.get("name") not in patch.fixtures or item["name"] in records:
            raise ValueError("RDM fixture records must refer to patched fixtures")
        uid = item.get("uid")
        if not isinstance(uid, str) or not 1 <= len(uid) <= 32 or not uid.isprintable():
            raise ValueError("Invalid RDM UID")
        identity = [item.get(key) for key in ("manufacturer_id", "model_id", "personality")]
        if any(type(value) is not int or not 0 <= value <= 65535 for value in identity):
            raise ValueError("Invalid RDM identity")
        profile = item.get("profile", {})
        if not isinstance(profile, dict) or any(not isinstance(value, str) or len(value) > 256
                                                for value in profile.values()):
            raise ValueError("Invalid RDM profile reference")
        confirmed = item.get("confirmed")
        if confirmed is not None and (
                not isinstance(confirmed, dict) or set(confirmed) != {"by", "at", "signature"}
                or any(not isinstance(value, str) or len(value) > 128 for value in confirmed.values())):
            raise ValueError("Invalid channel mapping confirmation")
        records[item["name"]] = {"uid": uid, "manufacturer_id": identity[0], "model_id": identity[1],
                                 "personality": identity[2], "profile": dict(profile),
                                 "confirmed": dict(confirmed) if confirmed else None}
        if "ranges" in item:
            from fixture_intelligence import validate_ranges
            records[item["name"]]["ranges"] = validate_ranges(item["ranges"], patch.fixtures[item["name"]].footprint)
    return records
