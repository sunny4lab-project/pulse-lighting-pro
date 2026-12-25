"""DMX output monitor data: per-universe slot values, slot labels and their source (no Tk).

Three sources, always named to the operator:
- "Transmitted": the frames the output worker last handed to the interfaces (Output ON);
- "Preview": what Output would send now, built from the same automatic setup, resolver and
  encoder as live output, but never sent (Output OFF);
- "Unavailable": a preview could not be built (the reason is given).
DMX has no return path, so transmitted values are never "confirmed". Fixture presence is
reported separately from RDM replies (fixture_diagnostics).
"""
from dataclasses import dataclass

PREVIEW_HOST = "192.0.2.1"       # TEST-NET-1 placeholder: lets the preview build routes; never opened


@dataclass(frozen=True)
class SlotLabel:
    fixture: str
    attribute: str
    index: int        # 1-based slot within the fixture
    footprint: int
    address: int


def slot_labels(patch, universe):
    """512 entries (None for unpatched slots) and [(slot, [fixture names])] for overlaps."""
    labels = [None] * 512
    owners = {}
    for fixture in sorted(patch.fixtures.values(), key=lambda f: (f.address, f.name)):
        if fixture.universe != universe:
            continue
        names = {offset: attribute for attribute, offset in fixture.channels.items() if offset}
        for index in range(1, fixture.footprint + 1):
            slot = fixture.address + index - 1
            if not 1 <= slot <= 512:
                continue
            owners.setdefault(slot, []).append(fixture.name)
            if labels[slot - 1] is None:
                labels[slot - 1] = SlotLabel(fixture.name, names.get(index, f"Slot {index}"), index,
                                             fixture.footprint, fixture.address)
    overlaps = [(slot, names) for slot, names in sorted(owners.items()) if len(names) > 1]
    return labels, overlaps


def patched_universes(patch):
    return sorted({f.universe for f in patch.fixtures.values()})


class MonitorSource:
    """Reads the current frames for the monitor. Cheap to call a few times a second."""

    def __init__(self, app):
        self.app = app
        self._preview = None          # (signature, Installation or exception)

    def _live_session(self):
        app = self.app
        live = getattr(app, "live_output", None)
        if live is not None and live.running and live.session is not None:
            return live.session
        session = getattr(app, "installation_session", None)
        if getattr(app, "installation_active", False) and session is not None:
            return session
        return None

    def timing(self):
        session = self._live_session()
        timing = getattr(session, "timing", None) if session is not None else None
        return timing.summary() if timing is not None else None

    def _preview_installation(self):
        from installation_output import Installation
        from quick_output import LiveOutput, auto_config
        patch = self.app.patch
        signature = (id(patch), Installation.patch_signature(patch), patch.simulation_only)
        if self._preview is not None and self._preview[0] == signature:
            return self._preview[1]
        try:
            records, catalog = LiveOutput(self.app)._sources()
            config = auto_config(patch, None, records, catalog)
            config = dict(config, routes={str(u): {"protocol": "Art-Net", "host": PREVIEW_HOST}
                                          for u in patched_universes(patch)})
            built = Installation(patch, config)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            built = exc
        self._preview = (signature, built)
        return built

    def frames(self):
        """(source, {universe: bytes}, note)."""
        session = self._live_session()
        if session is not None:
            frames = dict(getattr(session, "last_written_frames", {}) or {})
            blackout = getattr(session, "_blackout_latched", False)
            note = "Sent to the interfaces" + (" · BLACKOUT (safe frame)" if blackout else "")
            return "Transmitted", frames, note
        app = self.app
        if not app.patch.fixtures:
            return "Unavailable", {}, "Patch fixtures to monitor their channels"
        built = self._preview_installation()
        if isinstance(built, Exception):
            return "Unavailable", {}, f"Preview unavailable: {built}"
        try:
            if app.patch.blackout:
                frames = built.plan.safe_frames()
                note = "Output off · BLACKOUT: the safe frame Output would send"
            else:
                frames = built.plan.encode(built.snapshot(app, clamp=True))
                note = "Output off · what Output would send now (not transmitted)"
        except (ValueError, KeyError, TypeError) as exc:
            self._preview = None
            return "Unavailable", {}, f"Preview unavailable: {exc}"
        return "Preview", frames, note
