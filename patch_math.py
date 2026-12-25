"""Pure DMX patch helpers for the Patch workspace (no Tk)."""
import fixture_pixels


def universe_usage(fixtures, universe):
    """Fixtures in a universe, the slot -> fixture names map and the conflicting fixture names."""
    members = sorted((f for f in fixtures if f.universe == universe), key=lambda f: (f.address, f.name))
    slots = {}
    for fixture in members:
        for slot in range(fixture.address, fixture.address + fixture.footprint):
            slots.setdefault(slot, []).append(fixture.name)
    conflicts = {name for names in slots.values() if len(names) > 1 for name in names}
    return members, slots, conflicts


FIXTURE_TYPES = ("Moving head", "LED bar", "Colour wash", "Dimmer", "Other")


def fixture_type(channels):
    """A plain type name worked out from a fixture's patched attributes."""
    keys = set(channels)
    if {"Pan", "Tilt"} <= keys:
        return "Moving head"
    if fixture_pixels.segments(channels):
        return "LED bar"
    if {"Red", "Green", "Blue"} <= keys:
        return "Colour wash"
    if "Dimmer" in keys or "Intensity" in keys:
        return "Dimmer"
    return "Other"


def fixture_statuses(fixtures, live_universes=()):
    """Status text per fixture name: address conflicts first, then whether output is live."""
    statuses = {}
    for universe in {f.universe for f in fixtures}:
        members, _slots, conflicts = universe_usage(fixtures, universe)
        for fixture in members:
            statuses[fixture.name] = ("Address conflict" if fixture.name in conflicts
                                      else "Output live" if universe in live_universes else "Patched")
    return statuses


def _free_start(footprint, taken, prefer):
    """Lowest start at or after `prefer` (then from 1) whose range avoids every taken range."""
    for begin in list(range(max(1, prefer), 514 - footprint)) + list(range(1, max(1, prefer))):
        end = begin + footprint - 1
        if all(end < a or begin > b for a, b in taken):
            return begin
    return None


def suggest_moves(fixtures, universe):
    """Fewest moves that clear the address overlaps in one universe.

    Fixtures keep their addresses in address order; each one that overlaps a fixture
    already kept moves to the first free start after the fixture it overlaps. Returns
    [(name, old_start, new_start)], or None when the universe has no room left.
    """
    members = sorted((f for f in fixtures if f.universe == universe), key=lambda f: (f.address, f.name))
    kept, moves = [], []
    for index, fixture in enumerate(members):
        span = (fixture.address, fixture.address + fixture.footprint - 1)
        blocking = [b for a, b in kept if not (span[1] < a or span[0] > b)]
        if not blocking:
            kept.append(span)
            continue
        later = [(f.address, f.address + f.footprint - 1) for f in members[index + 1:]]
        start = _free_start(fixture.footprint, kept + later, max(blocking) + 1)
        if start is None:
            start = _free_start(fixture.footprint, kept, max(blocking) + 1)
        if start is None:
            return None
        kept.append((start, start + fixture.footprint - 1))
        moves.append((fixture.name, fixture.address, start))
    return moves
