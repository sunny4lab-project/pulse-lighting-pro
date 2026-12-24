"""Rename a patched fixture everywhere a show refers to it, as one step.

A fixture's name is the key of every per-fixture record in a show. The references are:

  patch       fixtures, programmer levels, RDM import records, dynamic cue targets
  playback    stored cue levels, palettes (presets: kind -> title -> fixture -> values),
              programmer undo/redo snapshots, the programmer selection
  stage       positions, mounting, beam calibration, optics, stage layer, the inspected fixture
  output      the console's movement limits, the reviewed ranges and the remembered
              Installation Output review (per-fixture entries)

Cue names, the timeline, favourites, integration mappings, stage targets and saved stage views
refer to executors, groups, targets or views, not fixtures, and need no change. Group masters
are keyed by group. RDM mapping confirmations are signed over the UID and patch location, not
the name, so they stay confirmed.

Every replacement structure is built first; nothing is assigned until all of them are ready,
so a failure leaves the show exactly as it was. Physical output, a running cue fade and an
unblacked-out patch refuse the rename (callers check these with ``rename_blockers``).
"""
from dataclasses import replace

MAX_NAME = 60


def validate_name(new, patch, old):
    """The cleaned new name, or ValueError. Names differing only in case are duplicates."""
    if not isinstance(new, str):
        raise ValueError("Enter a fixture name.")
    new = " ".join(new.split())
    if not new or len(new) > MAX_NAME or not new.isprintable():
        raise ValueError(f"Fixture names are 1–{MAX_NAME} printable characters.")
    if old not in patch.fixtures:
        raise ValueError(f"{old} is no longer patched.")
    clash = next((name for name in patch.fixtures if name != old and name.casefold() == new.casefold()), None)
    if clash is not None:
        raise ValueError(f"Another fixture is already called {clash}.")
    return new


def rename_blockers(app):
    """Reasons a rename (or any patch edit) must wait, in the operator's terms."""
    reasons = []
    if app.physical_session_active() if hasattr(app, "physical_session_active") else (
            getattr(app, "armed", False) or getattr(app, "installation_active", False)):
        reasons.append("Disarm physical output first.")
    if not app.patch.blackout:
        reasons.append("Press BLACKOUT first.")
    if getattr(app, "transition", None) is not None:
        reasons.append("Wait for the cue fade to finish.")
    return reasons


def _rekey(mapping, old, new):
    """A copy of mapping with old replaced by new at the same position (show order is kept)."""
    return {new if key == old else key: value for key, value in mapping.items()}


def _levels(levels, old, new):
    return {(new if name == old else name): dict(values) for name, values in levels.items()}


def _snapshot(snapshot, old, new):
    """An undo snapshot: (levels, group masters[, effect layers])."""
    levels, masters, *rest = snapshot
    rename_layers = lambda layers: [dict(item, targets=[new if n == old else n for n in item.get("targets", ())])
                                    for item in layers]
    renamed = (_levels(levels, old, new), dict(masters))
    if rest:
        renamed += (rename_layers(rest[0]),)
    if len(rest) > 1:
        renamed += (rest[1].renamed(lambda values: _levels(values, old, new), rename_layers),)
    return renamed


def _installation(config, old, new):
    """The reviewed Installation Output configuration with the fixture's entries renamed."""
    if not isinstance(config, dict) or not isinstance(config.get("fixtures"), list):
        return config
    changed = False
    fixtures = []
    for item in config["fixtures"]:
        if isinstance(item, dict):
            item = dict(item)
            if item.get("name") == old:
                item["name"], changed = new, True
            if isinstance(item.get("entry"), dict) and item["entry"].get("name") == old:
                item["entry"], changed = dict(item["entry"], name=new), True
        fixtures.append(item)
    return dict(config, fixtures=fixtures) if changed else config


def rename_fixture(app, old, new, *, installation_path=None):
    """Rename fixture old to new in the console's show. Returns the cleaned new name."""
    reasons = rename_blockers(app)
    if reasons:
        raise ValueError(" ".join(reasons))
    patch = app.patch
    new = validate_name(new, patch, old)
    if new == old:
        return new

    # Stage every replacement first.
    fixtures = {(new if name == old else name): (replace(fixture, name=new) if name == old else fixture)
                for name, fixture in patch.fixtures.items()}
    levels = _levels(patch.levels, old, new)
    rdm = _rekey(patch.rdm_fixtures, old, new)
    dynamic = {key: dict(config, targets=_rekey(config["targets"], old, new))
               for key, config in patch.dynamic_cues.items()}
    cues = {key: _levels(values, old, new) for key, values in app.cues.items()}
    palettes = {kind: {title: _rekey(members, old, new) for title, members in bank.items()}
                for kind, bank in getattr(app, "palettes", {}).items()}
    stage = {attribute: _rekey(getattr(app, attribute), old, new)
             for attribute in ("positions", "mounts", "stage_calibrations", "stage_optics",
                               "movement_limits", "reviewed_ranges", "stage_layers")
             if isinstance(getattr(app, attribute, None), dict)}
    rename_targets = lambda layers: [dict(item, targets=[new if n == old else n for n in item.get("targets", ())])
                                     for item in layers]
    cue_effects = {key: rename_targets(layers) for key, layers in getattr(app, "cue_effects", {}).items()}
    engine = getattr(app, "effects", None)
    selection_order = [new if n == old else n for n in getattr(app, "selection_order", ())]
    selection = getattr(app, "group_selection", None)
    if selection is not None:
        selection = {new if name == old else name for name in selection}
    history = getattr(app, "history", None)
    undo = redo = None
    if history is not None:
        undo = [_snapshot(item, old, new) for item in history.undo_stack]
        redo = [_snapshot(item, old, new) for item in history.redo_stack]
    remembered = None
    if installation_path is not False:
        import installation_store
        stored = installation_store.load_remembered(installation_path)
        if stored is not None:
            renamed = _installation(stored, old, new)
            if renamed is not stored:
                remembered = renamed

    # Write the remembered review first: it is the only step that can fail on I/O.
    if remembered is not None:
        import installation_store
        installation_store.remember(remembered, installation_path)
    patch.fixtures = fixtures
    patch.levels = levels
    patch.rdm_fixtures = rdm
    patch.dynamic_cues = dynamic
    app.cues = cues
    if hasattr(app, "palettes"):
        app.palettes = palettes
    for attribute, value in stage.items():
        setattr(app, attribute, value)
    if getattr(app, "studio_layout", None):
        import studio_layout
        studio_layout.rename(app.studio_layout, old, new)
    if hasattr(app, "group_selection"):
        app.group_selection = selection
    if hasattr(app, "cue_effects"):
        app.cue_effects = cue_effects
    if getattr(app, "cue_baseline", None) is not None:
        app.cue_baseline = _levels(app.cue_baseline, old, new)
    if engine is not None:                       # running layers keep phase; only names change
        for layer in engine.layers:
            layer.targets = tuple(new if n == old else n for n in layer.targets)
    if hasattr(app, "selection_order"):
        app.selection_order = selection_order
    if getattr(app, "inspected_fixture", None) == old:
        app.inspected_fixture = new
    if history is not None:
        history.undo_stack.clear()
        history.undo_stack.extend(undo)
        history.redo_stack.clear()
        history.redo_stack.extend(redo)
    if hasattr(app, "stage_markers"):
        app.stage_markers = {}
    if hasattr(app, "stage_render_key"):
        app.stage_render_key = None
    return new
