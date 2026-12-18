"""Patch and line diagnostics: the patch compared with what RDM discovery reported (no Tk, no I/O).

Inputs are data the console already has: the patch, the RDM records of imported fixtures,
the responders the Hardware Manager found on each assigned interface's line, the routes,
and optionally the fixture profile catalogue. Nothing here sends RDM or DMX; running a
check means reading the result of the operator-approved discovery.

Findings, most serious first:
- Patch conflict: two patched fixtures share slots (both cannot be right).
- Duplicate address: two fixtures on the line report overlapping start addresses.
- Not responding: a patched fixture that was found before (or whose line was scanned) did
  not answer the latest discovery. Fixtures without RDM never answer: that is said too.
- Address mismatch: an imported fixture (known UID) reports a different start address.
- Personality mismatch: the fixture at the patched address reports another footprint.
- Responding, not patched: a fixture answered at an address no patched fixture uses.
- No route: a patched universe has no interface or node.
- Conflicting sACN source: another console announces a universe this console sends.
Each finding carries plain guidance and, for unpatched or mismatched fixtures, the
profiles in the catalogue whose RDM identity matches what the fixture reported.
"""
from dataclasses import dataclass, field

FAULT, WARNING, INFO = "Fault", "Warning", "Info"
ORDER = {FAULT: 0, WARNING: 1, INFO: 2}


@dataclass(frozen=True)
class Finding:
    severity: str
    kind: str
    where: str
    guidance: str
    universe: int | None = None
    address: int | None = None
    fixtures: tuple = ()
    uid: str = ""
    profiles: tuple = field(default=(), compare=False)


def _span(address, footprint):
    return address, address + max(1, footprint) - 1


def _overlaps(a, b):
    return a[0] <= b[1] and b[0] <= a[1]


def line_scans(hardware_devices, assignments):
    """{universe: (device, responders)} for every assigned USB interface whose line was scanned."""
    by_key = {d.key: d for d in hardware_devices}
    scans = {}
    for universe, assignment in assignments.items():
        device = by_key.get(assignment.key)
        if device is None or not device.rdm_scan or device.rdm_scan.endswith("…"):
            continue
        if not device.rdm_scan[:1].isdigit():
            continue                          # "RDM discovery failed …" / "not available"
        scans[int(universe)] = (device, tuple(device.rdm_responders))
    return scans


def _profile_names(responder, catalog):
    if not catalog:
        return ()
    from rdm_import import matching_profiles
    return tuple(f"{p['manufacturer']} {p['model']}".strip() for p in matching_profiles(responder, catalog))


def diagnose(patch, scans, routes=None, problems=None, records=None, catalog=None, sacn_sources=()):
    """[Finding] sorted by severity, universe and address."""
    findings = []
    fixtures = list(patch.fixtures.values())
    records = records or {}
    uid_of = {name: record.get("uid") for name, record in records.items() if record.get("uid")}

    # Patch conflicts (independent of any scan).
    by_universe = {}
    for fixture in fixtures:
        by_universe.setdefault(fixture.universe, []).append(fixture)
    for universe, members in sorted(by_universe.items()):
        members.sort(key=lambda f: (f.address, f.name))
        for i, first in enumerate(members):
            for second in members[i + 1:]:
                if second.address > first.address + first.footprint - 1:
                    break
                if _overlaps(_span(first.address, first.footprint), _span(second.address, second.footprint)):
                    findings.append(Finding(
                        FAULT, "Patch conflict", f"{first.name} and {second.name} · U{universe} @ {second.address}",
                        f"{first.name} uses {first.address}–{first.address + first.footprint - 1}; "
                        f"{second.name} starts at {second.address}. Move one of them in Patch.",
                        universe, second.address, (first.name, second.name)))

    # Routes.
    if routes is not None:
        for universe in sorted(by_universe):
            if str(universe) not in routes:
                reason = (problems or {}).get(universe) or "No interface or network node assigned"
                findings.append(Finding(WARNING, "No route", f"U{universe} · {len(by_universe[universe])} fixtures",
                                        f"{reason}. Assign an interface or node to universe {universe} in Hardware.",
                                        universe))

    # Line scans.
    for universe, (device, responders) in sorted(scans.items()):
        patched = by_universe.get(universe, [])
        current = [r for r in responders if r.get("seen", True)]
        located = [r for r in current if type(r.get("address")) is int and type(r.get("footprint")) is int]
        # duplicate addresses on the line
        located.sort(key=lambda r: r["address"])
        for i, first in enumerate(located):
            for second in located[i + 1:]:
                if _overlaps(_span(first["address"], first["footprint"]), _span(second["address"], second["footprint"])):
                    findings.append(Finding(
                        FAULT, "Duplicate address",
                        f"{first['model']} and {second['model']} · U{universe} @ {second['address']}",
                        f"UIDs {first['uid']} and {second['uid']} overlap ({first['address']} and {second['address']}). "
                        "Readdress one fixture, or keep both on purpose and patch them as one.",
                        universe, second["address"], uid=f"{first['uid']},{second['uid']}"))
        by_uid = {r["uid"]: r for r in current}
        claimed = set()
        for fixture in patched:
            uid = uid_of.get(fixture.name)
            responder = by_uid.get(uid) if uid else None
            if responder is None and not uid:
                responder = next((r for r in located if r["address"] == fixture.address), None)
            if responder is None:
                earlier = next((r for r in responders if r.get("uid") == uid), None) if uid else None
                if uid:
                    guidance = ("Found in an earlier scan, not in the latest one. Check power, the data cable and "
                                "terminator up to this fixture, and that it is in DMX mode."
                                if earlier is not None else
                                f"Imported with UID {uid}, but it did not answer. Check power, cabling and DMX mode.")
                    findings.append(Finding(FAULT, "Not responding", f"{fixture.name} · U{universe} @ {fixture.address}",
                                            guidance, universe, fixture.address, (fixture.name,), uid))
                else:
                    findings.append(Finding(
                        INFO, "No RDM reply", f"{fixture.name} · U{universe} @ {fixture.address}",
                        "Nothing answered at this address. If the fixture supports RDM, check power, cabling and "
                        "its address; fixtures without RDM never answer, so this can be normal.",
                        universe, fixture.address, (fixture.name,)))
                continue
            claimed.add(responder["uid"])
            address, footprint = responder.get("address"), responder.get("footprint")
            if type(address) is int and address != fixture.address:
                findings.append(Finding(
                    WARNING, "Address mismatch", f"{fixture.name} · U{universe}",
                    f"Patched at {fixture.address}; the fixture reports {address}. Set the fixture's address to "
                    f"{fixture.address}, or move it in Patch.",
                    universe, fixture.address, (fixture.name,), responder["uid"]))
            if type(footprint) is int and footprint != fixture.footprint:
                profiles = _profile_names(responder, catalog)
                findings.append(Finding(
                    WARNING, "Personality mismatch", f"{fixture.name} · U{universe} @ {fixture.address}",
                    f"The fixture reports {footprint} channels (personality {responder.get('personality') or '?'}); "
                    f"the patch expects {fixture.footprint}. Change the fixture's mode or re-patch with the "
                    "matching profile." + (f" Matching profile: {profiles[0]}." if profiles else ""),
                    universe, fixture.address, (fixture.name,), responder["uid"], profiles))
        for responder in located:
            if responder["uid"] in claimed:
                continue
            span = _span(responder["address"], responder["footprint"])
            if any(_overlaps(span, _span(f.address, f.footprint)) for f in patched):
                continue                      # reported above as a mismatch or overlap
            profiles = _profile_names(responder, catalog)
            findings.append(Finding(
                WARNING, "Responding, not patched",
                f"{responder['manufacturer']} {responder['model']} · UID {responder['uid']}".strip(),
                f"Found on U{universe} @ {responder['address']}, {responder['footprint']} ch. Import it from RDM "
                "or leave it unpatched." + (f" Matching profile: {profiles[0]}." if profiles else
                                            " No matching profile in the library yet."),
                universe, responder["address"], uid=responder["uid"], profiles=profiles))

    # Other sACN sources on universes this console sends.
    sending = {int(u) for u, route in (routes or {}).items() if route.get("protocol") == "sACN"}
    for source in sacn_sources:
        clash = sorted(sending & set(source.universes))
        if clash:
            findings.append(Finding(
                WARNING, "Conflicting sACN source", f"{source.name or source.host} · {source.host}",
                f"Also sends universe {', '.join(map(str, clash))}. Receivers merge or choose by priority; "
                "stop the other source or move one console to other universes.", clash[0]))
    findings.sort(key=lambda f: (ORDER[f.severity], f.universe or 0, f.address or 0, f.kind))
    return findings


def presence(patch, scans, records=None):
    """{fixture name: 'RDM reply' | 'No RDM reply' | 'Not checked'} for the monitor."""
    records = records or {}
    result = {}
    for fixture in patch.fixtures.values():
        scan = scans.get(fixture.universe)
        if scan is None:
            result[fixture.name] = "Not checked"
            continue
        uid = (records.get(fixture.name) or {}).get("uid")
        current = [r for r in scan[1] if r.get("seen", True)]
        hit = any(r.get("uid") == uid for r in current) if uid else any(
            r.get("address") == fixture.address for r in current)
        result[fixture.name] = "RDM reply" if hit else "No RDM reply"
    return result
