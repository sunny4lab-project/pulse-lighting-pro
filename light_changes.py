"""Changes to many lights at once: names that count on, another group, and taking lights out of the show.

Each one is checked first and done whole or not at all, in blackout and with output off, like every change of the patch. Nothing is sent."""
from dataclasses import replace
import re

import group_paths
from fixture_rename import rename_blockers, rename_fixtures


def allowed(app):
    """ValueError with the reason when the patch cannot be changed now."""
    live = getattr(app, "live_output", None)
    if live is not None and (live.running or getattr(live, "waiting", False)):
        raise ValueError("Turn Output off first.")
    reasons = rename_blockers(app)
    if reasons:
        raise ValueError(" ".join(reasons))
    if not app.command_allowed("patch"):
        raise ValueError("Sign in as somebody who may change the patch.")


def count_on(first, count):
    """["Wall 1", "Wall 2", ...] from "Wall 1"; "Wall 001" keeps its zeros, "Wall" starts at 1."""
    first = " ".join(str(first).split())
    if not first:
        raise ValueError("Give the first light a name.")
    if count == 1:
        return [first]
    found = re.match(r"^(.*?)(\d+)$", first)
    stem, digits = found.groups() if found else (first + " ", "1")
    return [f"{stem}{int(digits) + n:0{len(digits)}d}" for n in range(count)]


def rename_in_order(app, names, first):
    """New names in the order of ``names``. Returns the new names."""
    allowed(app)
    names = [n for n in names if n in app.patch.fixtures]
    if not names:
        raise ValueError("Select lights first.")
    wanted = count_on(first, len(names))
    rename_fixtures(app, dict(zip(names, wanted)))
    return wanted


def set_group(app, names, group):
    """Put the lights into a group ("Bars > Left"). Returns how many changed."""
    allowed(app)
    group = group_paths.tidy(group)
    if len(group) > 128 or not group.isprintable():
        raise ValueError("Group names are up to 128 printable characters.")
    fixtures = app.patch.fixtures
    changed = [n for n in names if n in fixtures and fixtures[n].group != group]
    for name in changed:
        fixtures[name] = replace(fixtures[name], group=group)
    return len(changed)


def mentions(app, names):
    """How many stored cues hold values of these lights."""
    names = set(names)
    return sum(1 for levels in app.cues.values() if not names.isdisjoint(levels))


def remove_lights(app, names):
    """Take lights out of the show, with their values in cues, palettes, effects and on the stage. Returns how many."""
    allowed(app)
    patch, gone = app.patch, {n for n in names if n in app.patch.fixtures}
    if not gone:
        raise ValueError("Select lights first.")
    without = lambda table: {k: v for k, v in table.items() if k not in gone}
    fewer = lambda layers: [dict(item, targets=[n for n in item.get("targets", ()) if n not in gone]) for item in layers]
    dynamic = {key: dict(config, targets=without(config["targets"])) for key, config in patch.dynamic_cues.items()}
    cues = {key: without(levels) for key, levels in app.cues.items()}
    palettes = {kind: {title: kept for title, members in bank.items() if (kept := without(members)) or not members} for kind, bank in app.palettes.items()}
    effects = {key: fewer(layers) for key, layers in app.cue_effects.items()}
    # Everything is worked out; from here nothing can fail.
    patch.remove(gone)
    patch.rdm_fixtures = without(patch.rdm_fixtures)
    patch.dynamic_cues = {key: config for key, config in dynamic.items() if config["targets"]}
    app.cues, app.palettes, app.cue_effects = cues, palettes, effects
    for part in ("positions", "mounts", "stage_calibrations", "stage_optics", "movement_limits", "reviewed_ranges", "stage_layers", "manual_overrides"):
        table = getattr(app, part, None)
        if isinstance(table, dict):
            setattr(app, part, without(table))
    import pixel_looks
    pixel_looks.follow(app, {}, gone)
    if app.cue_baseline is not None:
        app.cue_baseline = without(app.cue_baseline)
    for layer in app.effects.layers:
        layer.targets = tuple(n for n in layer.targets if n not in gone)
    if app.inspected_fixture in gone:
        app.inspected_fixture = None
    app.stage_markers, app.stage_render_key = {}, None
    from programmer import ProgrammerHistory
    app.history = ProgrammerHistory()                       # older steps speak of lights that are gone
    app.highlight = ()
    app.set_selection([])
    return len(gone)
