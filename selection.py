"""Fixture selection and cloning, independent of the GUI.

Selections are ordered: the order fixtures were picked in (or the order a selection tool
produced) is kept, so ordered tools (odd/even, halves, outside-in, reverse) and the effect
spread follow it. Nothing here sends output.
"""
from dataclasses import replace

import capacity

TOOLS = ("All", "None", "Invert", "Odd", "Even", "First half", "Second half", "Outside in",
         "Centre out", "Reverse")


def patch_order(patch, names=None):
    """Names in patch order (universe, address), optionally limited to ``names``."""
    pool = patch.fixtures if names is None else [n for n in names if n in patch.fixtures]
    return sorted(pool, key=lambda n: (patch.fixtures[n].universe, patch.fixtures[n].address, n))


def apply_tool(tool, current, pool):
    """The new ordered selection after ``tool``.

    ``current`` is the ordered selection (or empty), ``pool`` the ordered fixtures the tool works
    on (the visible inventory). Odd, Even, halves, Outside in, Centre out and Reverse act on the
    current selection when there is one, otherwise on the whole pool, as on lighting consoles.
    """
    current = [n for n in current if n in pool] if current else []
    base = current or list(pool)
    if tool == "All":
        return list(pool)
    if tool == "None":
        return []
    if tool == "Invert":
        chosen = set(current)
        return [n for n in pool if n not in chosen]
    if tool == "Odd":
        return base[0::2]
    if tool == "Even":
        return base[1::2]
    half = (len(base) + 1) // 2
    if tool == "First half":
        return base[:half]
    if tool == "Second half":
        return base[len(base) // 2:]          # an odd count shares the middle fixture
    if tool == "Outside in":
        result, left, right = [], 0, len(base) - 1
        while left <= right:
            result.append(base[left])
            if right != left:
                result.append(base[right])
            left, right = left + 1, right - 1
        return result
    if tool == "Centre out":
        return list(reversed(apply_tool("Outside in", base, base)))
    if tool == "Reverse":
        return list(reversed(base))
    raise ValueError(f"Unknown selection tool {tool!r}")


def pairs(selection):
    """Mirror pairs of an ordered selection: (first, last), (second, second-last) …"""
    return [(selection[i], selection[-1 - i]) for i in range(len(selection) // 2)]


def free_address(patch, universe, footprint, start=1, max_universe=capacity.UNIVERSES):
    """The first (universe, address) at or after ``universe``/``start`` with ``footprint`` free slots."""
    found = capacity.free_place(capacity.occupancy(patch.fixtures.values()), footprint, universe, start)
    if found[0] > max_universe:
        raise ValueError("No free DMX addresses for the clone")
    return found


def clone_name(patch, name, taken=(), reached=None):
    """'Spot 3' -> 'Spot 4' (the next free number), else 'Name copy', 'Name copy 2' …

    ``reached``: a dict kept over many calls, so that a thousand clones do not count from the start each time."""
    import re
    reached = {} if reached is None else reached
    match = re.match(r"^(.*?)(\d+)$", name)
    stem, digits = match.groups() if match else (f"{name} copy", "")
    number = max(int(digits) if digits else 0, reached.get((stem, len(digits)), 0))
    while True:
        number += 1
        candidate = f"{stem}{number:0{len(digits)}d}" if digits else stem if number == 1 else f"{stem} {number}"
        if candidate not in patch.fixtures and candidate not in taken:
            reached[stem, len(digits)] = number
            return candidate


def plan_clones(patch, names, copies=1):
    """Fixtures for ``copies`` clones of each of ``names`` (same type, group and programmed
    values), each at the next free address after its source. Nothing is added yet."""
    staged, taken, reached, places = [], set(), {}, {}
    used = capacity.occupancy(patch.fixtures.values())
    order = patch_order(patch, names)
    for _ in range(copies):
        for name in order:
            source = patch.fixtures[name]
            new_name = clone_name(patch, name, taken, reached)
            # Channels only fill up: the next copy of the same light starts where the last one was put.
            universe, address = places[name] = capacity.free_place(used, source.footprint, *places.get(name, (source.universe, source.address)))
            used.setdefault(universe, bytearray(capacity.SLOTS))[address - 1:address - 1 + source.footprint] = b"\1" * source.footprint
            taken.add(new_name)
            staged.append((name, replace(source, name=new_name, universe=universe, address=address)))
    return staged


def clone(patch, names, copies=1):
    """Add the planned clones, all or none; returns [(source, clone name)]. Programmed values are copied."""
    staged = plan_clones(patch, names, copies)
    patch.add_many(fixture for _source, fixture in staged)
    for source, fixture in staged:
        patch.levels[fixture.name] = dict(patch.levels[source])
    return [(source, fixture.name) for source, fixture in staged]


def copy_values(patch, source, targets, attributes=None):
    """Copy ``source``'s programmed values to ``targets`` (only the attributes each one has)."""
    values = patch.levels[source]
    keys = values.keys() if attributes is None else [k for k in attributes if k in values]
    for name in targets:
        if name != source and name in patch.levels:
            patch.levels[name].update({k: values[k] for k in keys if k in patch.levels[name]})
