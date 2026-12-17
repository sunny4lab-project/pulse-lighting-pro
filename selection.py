"""Fixture selection and cloning, independent of the GUI.

Selections are ordered: the order fixtures were picked in (or the order a selection tool
produced) is kept, so ordered tools (odd/even, halves, outside-in, reverse) and the effect
spread follow it. Nothing here sends output.
"""
from dataclasses import replace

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


def free_address(patch, universe, footprint, start=1, max_universe=256):
    """The first (universe, address) at or after ``universe``/``start`` with ``footprint`` free slots."""
    for u in range(universe, max_universe + 1):
        used = bytearray(513)
        for f in patch.fixtures.values():
            if f.universe == u:
                used[f.address:f.address + f.footprint] = b"\1" * f.footprint
        address = start if u == universe else 1
        while address + footprint - 1 <= 512:
            if not any(used[address:address + footprint]):
                return u, address
            address += 1
    raise ValueError("No free DMX addresses for the clone")


def clone_name(patch, name, taken=()):
    """'Spot 3' -> 'Spot 4' (the next free number), else 'Name copy', 'Name copy 2' …"""
    import re
    match = re.match(r"^(.*?)(\d+)$", name)
    if match:
        stem, digits = match.groups()
        number = int(digits) + 1
        while True:
            candidate = f"{stem}{number:0{len(digits)}d}"
            if candidate not in patch.fixtures and candidate not in taken:
                return candidate
            number += 1
    candidate, number = f"{name} copy", 2
    while candidate in patch.fixtures or candidate in taken:
        candidate, number = f"{name} copy {number}", number + 1
    return candidate


def plan_clones(patch, names, copies=1):
    """Fixtures for ``copies`` clones of each of ``names`` (same type, group and programmed
    values), each at the next free address after its source. Nothing is added yet."""
    staged, taken = [], set()

    class View:          # the patch plus the staged clones, for address and name allocation
        fixtures = dict(patch.fixtures)

    for _ in range(copies):
        for name in patch_order(patch, names):
            source = patch.fixtures[name]
            new_name = clone_name(View, name, taken)
            universe, address = free_address(View, source.universe, source.footprint, source.address)
            fixture = replace(source, name=new_name, universe=universe, address=address)
            View.fixtures[new_name] = fixture
            taken.add(new_name)
            staged.append((name, fixture))
    return staged


def clone(patch, names, copies=1):
    """Add the planned clones; returns [(source, clone name)]. Programmed values are copied."""
    staged = plan_clones(patch, names, copies)
    added = []
    try:
        for source, fixture in staged:
            patch.add(fixture)
            patch.levels[fixture.name] = dict(patch.levels[source])
            added.append((source, fixture.name))
    except ValueError:
        for _source, name in added:
            patch.fixtures.pop(name, None)
            patch.levels.pop(name, None)
        raise
    return added


def copy_values(patch, source, targets, attributes=None):
    """Copy ``source``'s programmed values to ``targets`` (only the attributes each one has)."""
    values = patch.levels[source]
    keys = values.keys() if attributes is None else [k for k in attributes if k in values]
    for name in targets:
        if name != source and name in patch.levels:
            patch.levels[name].update({k: values[k] for k in keys if k in patch.levels[name]})
