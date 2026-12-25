"""Groups inside groups: "Bars > Left > Upper" lies in "Bars > Left", which lies in "Bars".

A group is still one line of text in the show, so older versions open such a show and see each full name as a group of its own.
Choosing a group takes everything inside it. Its master works on everything inside it too: levels multiply on the way down."""
BETWEEN = " > "


def tidy(name):
    """One way to write a path; ValueError when a step has no name."""
    steps = [" ".join(step.split()) for step in str(name).split(">")]
    if not all(steps):
        raise ValueError("Each step of a group needs a name, such as Bars > Left")
    return BETWEEN.join(steps)


def inside(group, name):
    """Is ``group`` the group ``name`` or somewhere inside it?"""
    return group == name or (BETWEEN in group and group.startswith(name + BETWEEN))


def above(group):
    """["Bars", "Bars > Left"] for "Bars > Left > Upper"."""
    steps = group.split(BETWEEN)
    return [BETWEEN.join(steps[:n]) for n in range(1, len(steps))]


def master_of(masters, group):
    """0-100: the group's master times those of the groups it lies in. The same number as before for a group without a path."""
    level = masters.get(group, 100)
    if masters and BETWEEN in group:
        for name in above(group):
            level = level * masters.get(name, 100) / 100
    return level


def all_groups(fixtures):
    """Every group and every group above it, in alphabetical order, parents first."""
    found = {f.group for f in fixtures}
    return sorted(found | {name for group in found if BETWEEN in group for name in above(group)}, key=lambda name: name.casefold().split(BETWEEN))
