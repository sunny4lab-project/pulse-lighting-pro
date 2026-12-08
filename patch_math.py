"""Pure DMX patch helpers for the Patch workspace (no Tk)."""


def universe_usage(fixtures, universe):
    """Fixtures in a universe, the slot -> fixture names map and the conflicting fixture names."""
    members = sorted((f for f in fixtures if f.universe == universe), key=lambda f: (f.address, f.name))
    slots = {}
    for fixture in members:
        for slot in range(fixture.address, fixture.address + fixture.footprint):
            slots.setdefault(slot, []).append(fixture.name)
    conflicts = {name for names in slots.values() if len(names) > 1 for name in names}
    return members, slots, conflicts
