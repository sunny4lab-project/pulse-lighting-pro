"""Live output, the way a lighting controller works: patch, press Output, control the fixtures.

`auto_config` builds the Installation Output configuration from what Pulse already knows, with no
questions: the patch, the fixture profiles (Lightkey, OFL, GDTF, QLC+, RDM imports, your library)
and the interfaces assigned in Hardware Manager. Each fixture gets a home frame, which is sent
whenever output is in blackout:

* intensity (Dimmer, DimmerFine) is always 0;
* a value the profile documents (a declared default, an off / closed / no-function range) is used;
* colour components are 0 (dark), pan and tilt sit at centre;
* a protected service channel (reset, lamp, control) gets the lowest value outside every command
  range the profile documents. If the profile labels every value as a command, 0 is used and the
  slot is marked as assumed in Advanced, because a console has to send something there;
* anything else rests at 0.

Live control is limited to the attributes a console normally drives (intensity, colour, pan/tilt,
zoom, focus, shutter, strobe, wheels, gobo, prism, speed), each over its full range. Service and
custom channels are never transmitted from the programmer: they stay at their home value. A
configuration reviewed in Advanced (Installation Output) takes precedence while it matches the
patch.

`LiveOutput` drives the existing validated output engine (InstallationOutput: worker thread, 0.5 s
watchdog, safe frame on any fault). Blackout keeps the output running and sends the home frame;
releasing blackout restores levels at once. Stop output closes the interface.
"""
import re
import tkinter as tk

from installation_output import TRANSMITTABLE_ATTRIBUTES, Installation, InstallationOutput

SERVICE_NAME = re.compile(r"\b(reset|lamp|control|maintenance|fan|function|service|special)\b", re.I)
CENTRE = {"Pan", "Tilt"}
AUTO = "auto"


def home_frame(fixture, profile=None, source=""):
    """(slots, rows): the home frame and, per slot, where its value came from."""
    from safe_frame import _ranges, command_conflict, propose
    rows = propose(fixture, profile, source)
    names = {offset: name for name, offset in fixture.channels.items()}
    protected = set((profile or {}).get("protected", []))
    slots = []
    for row in rows:
        slot, name = row["slot"], names.get(row["slot"], "")
        base = name[:-4] if name.endswith("Fine") else name
        if row["status"] == "rule":
            value, how = 0, "Intensity off"
        elif row["status"] == "documented" and base not in CENTRE:
            value, how = row["value"], "From the profile"
        elif base in CENTRE:
            value, how = (0 if name.endswith("Fine") else 128), "Centre"
        elif row["status"] == "unverified" and row["value"] is not None and base not in CENTRE:
            value, how = row["value"], "From the profile (closed / off)"
        elif slot in protected or SERVICE_NAME.search(name):
            free = [v for v in range(256) if not command_conflict(
                dict(profile or {}, protected=[slot]), slot, v)] if profile else [0]
            if free:
                value, how = free[0], "Service channel: outside every documented command"
            else:
                value, how = 0, "Service channel: assumed idle (profile labels every value as a command)"
        else:
            value, how = 0, "Rest at 0"
        slots.append(value)
        row.update(value=value, status=AUTO, evidence=how, **({"assumed": True} if "assumed" in how else {}))
    return slots, rows


def live_ranges(fixture):
    """Every console-controllable attribute over its full range (16-bit where a fine channel exists)."""
    ranges = {}
    for attribute in sorted(TRANSMITTABLE_ATTRIBUTES.intersection(fixture.channels)):
        wide = attribute in ("Pan", "Tilt", "Dimmer") and attribute + "Fine" in fixture.channels
        ranges[attribute] = [0, 65535 if wide else 255]
    return ranges


def auto_config(patch, routes, records=None, catalog=None):
    """An Installation Output configuration for the whole patch, built without prompts."""
    from safe_frame import profile_for
    fixtures = []
    for fixture in patch.fixtures.values():
        if "Dimmer" not in fixture.channels:
            raise ValueError(f"{fixture.name}: no dimmer channel in its patch")
        profile, source = profile_for(fixture, records or {}, catalog or [])
        slots, rows = home_frame(fixture, profile, source)
        known = profile or {}
        manufacturer = str(known.get("manufacturer") or "").strip() or "Patched fixture"
        model = str(known.get("model") or "").strip() or fixture.name
        ranges = live_ranges(fixture)
        movement = {axis: list(ranges[axis]) for axis in ("Pan", "Tilt") if axis in ranges}
        limits = {axis: [0, 255] for axis in ("Shutter", "Strobe") if axis in fixture.channels}
        fixtures.append({
            "entry": {"name": fixture.name, "universe": fixture.universe, "address": fixture.address,
                      "group": fixture.group,
                      "profile": {"model": model, "manufacturer": manufacturer, "footprint": fixture.footprint,
                                  "channels": dict(fixture.channels)},
                      "safe_slots": slots, "movement_limits": movement, "channel_limits": limits},
            "chart": f"Automatic setup from {source or 'the patch'}",
            "ranges": ranges, "safe_review": rows, "automatic": True})
    universes = sorted({str(f.universe) for f in patch.fixtures.values()})
    if routes is None:                                 # a rehearsal: no interface needed
        return {"fixtures": fixtures, "routes": {}, "automatic": True}
    missing = [u for u in universes if u not in routes]
    if missing:
        raise ValueError(f"No interface for universe {', '.join(missing)}: assign one in Hardware")
    return {"fixtures": fixtures, "routes": {u: dict(routes[u]) for u in universes}, "automatic": True}


def assumed_slots(config):
    """[(fixture, slot)] whose home value is assumed (shown in Advanced, never blocks output)."""
    return [(record["entry"]["name"], row["slot"]) for record in config["fixtures"]
            for row in record.get("safe_review") or [] if row.get("assumed")]


def auto_assign(hardware, universes):
    """Give patched universes that have no interface the identified, unassigned interfaces that
    are plugged in, in order (one per universe). Returns [(universe, interface title)]."""
    if hardware is None:
        return []
    with hardware.lock:
        assigned = {a.key for a in hardware.assignments.values()}
        missing = [u for u in sorted(universes) if u not in hardware.assignments]
        free = [d for key, d in sorted(hardware.devices.items())
                if d.present and d.identified and d.drivers and key not in assigned]
    done = []
    for universe, device in zip(missing, free):
        try:
            hardware.assign(device.key, universe)
            done.append((universe, device.title))
        except (ValueError, AttributeError):
            continue
    return done


def test_source(app):
    """What the fixture test steps use: the running output's setup, else the automatic setup
    without an interface (steps then rehearse in the Visualizer)."""
    from types import SimpleNamespace
    live = getattr(app, "live_output", None)
    if live is not None and live.running:
        return live.installation
    if not app.patch.fixtures:
        raise ValueError("Patch a fixture first")
    records, catalog = LiveOutput(app)._sources()
    config = auto_config(app.patch, None, records, catalog)
    entries = {r["entry"]["name"]: SimpleNamespace(safe_slots=tuple(r["entry"]["safe_slots"]))
               for r in config["fixtures"]}
    return SimpleNamespace(entries=entries, allowed={r["entry"]["name"]: r["ranges"] for r in config["fixtures"]})


class LiveOutput:
    """One click from patch to light. Runs on the Tk loop; the output worker does the timing."""

    def __init__(self, app, interval_ms=40, watchdog=2.0):
        # 2 s: a short GUI hitch (a heavy page drawing) must not stop a show; a real freeze still
        # sends the home frame through the output worker.
        self.app, self.interval_ms, self.watchdog = app, interval_ms, watchdog
        self.session = self.installation = None
        self.config = None
        self.message = "Output off"
        self._job = None

    @property
    def running(self):
        return self.session is not None

    def _routes(self):
        hardware = getattr(self.app, "hardware", None)
        if hardware is None:
            return {}, {}
        return hardware.routes()

    def _sources(self):
        from rdm_import import rdm_records
        try:
            from fixture_catalog import load_catalog
            catalog, _problems = load_catalog(include_library=False)
        except (OSError, ValueError, ImportError):
            catalog = []
        return rdm_records(self.app.patch), catalog

    def build(self):
        """The configuration to use: the remembered reviewed one while it matches, else automatic."""
        assigned = auto_assign(getattr(self.app, "hardware", None),
                               {f.universe for f in self.app.patch.fixtures.values()})
        self.assigned = assigned
        routes, problems = self._routes()
        from installation_store import load_remembered
        reviewed = load_remembered()
        if reviewed and not reviewed.get("automatic"):
            try:
                hardware = getattr(self.app, "hardware", None)
                if hardware is not None and hasattr(hardware, "refresh_routes"):
                    reviewed = dict(reviewed, routes=hardware.refresh_routes(reviewed["routes"]))
                return Installation(self.app.patch, reviewed), reviewed
            except (ValueError, KeyError, TypeError):
                pass                                   # the patch changed: fall back to automatic
        if problems and not routes:
            raise ValueError("; ".join(f"Universe {u}: {p}" for u, p in sorted(problems.items())))
        records, catalog = self._sources()
        config = auto_config(self.app.patch, routes, records, catalog)
        return Installation(self.app.patch, config), config

    def start(self):
        app = self.app
        if self.running:
            return True
        if not app.command_allowed("hardware"):
            self.message = "Sign in with an account that can control hardware"
            return False
        if app.bench_connected or getattr(app, "installation_active", False) \
                or getattr(app, "commissioning_active", False):
            self.message = "Close the USB bench test or Installation Output first"
            return False
        try:
            installation, config = self.build()
            hardware = getattr(app, "hardware", None)
            if hardware is not None and hasattr(hardware, "release_for_output"):
                # Hardware Manager lets go of the interface ports this output is about to own.
                hardware.release_for_output({r["port"] for r in installation.routes.values() if "port" in r})
            session = InstallationOutput(installation, watchdog=self.watchdog)
            session.arm(confirm_simulated=True)        # arms in blackout: the home frame
        except (OSError, ValueError, KeyError, RuntimeError) as exc:
            self.message = f"Output not started: {exc}"
            return False
        self.installation, self.config, self.session = installation, config, session
        if config.get("automatic"):
            from installation_store import load_remembered, remember
            existing = load_remembered()
            if existing is None or existing.get("automatic"):
                try:
                    remember(config)                   # kept between sessions; a reviewed one is never replaced
                except (OSError, ValueError):
                    pass
        centred = self._centre_unset_heads()
        app.live_output_active = True
        # Same ownership flags as Installation Output: Hardware Manager shows the ports as in
        # output, stops polling them and never runs automatic RDM discovery alongside.
        app.installation_active, app.installation_session = True, session
        app.installation_fault = None
        if not app.patch.blackout:
            self._release()
        assumed = assumed_slots(config)
        universes = len(installation.routes)
        self.message = (f"Output on · {len(installation.entries)} fixtures · "
                        f"{universes} universe{'s' if universes != 1 else ''}"
                        + (f" · {centred} head(s) centred" if centred else "")
                        + (f" · {len(assumed)} service slot(s) at an assumed idle value (Advanced)" if assumed else ""))
        self._tick()
        return True

    def _centre_unset_heads(self):
        """Heads whose pan and tilt are all exactly 0 (never positioned: 0/0 is an end stop) start
        at centre, like a new fixture. Recorded in the programmer history, so Undo reverts it."""
        app, levels = self.app, self.app.patch.levels
        names = [n for n, f in app.patch.fixtures.items() if "Pan" in f.channels and "Tilt" in f.channels
                 and all(levels.get(n, {}).get(k, 0) == 0 for k in ("Pan", "PanFine", "Tilt", "TiltFine")
                         if k in f.channels)]
        if not names:
            return 0
        before = app.programmer_state() if hasattr(app, "programmer_state") else None
        for name in names:
            levels[name]["Pan"] = levels[name]["Tilt"] = 128
        if before is not None and hasattr(app, "history"):
            app.history.record(before, app.programmer_state())
        return len(names)

    def _release(self):
        try:
            self.session.release_blackout(confirm_simulated=True)
        except RuntimeError as exc:
            self.fail(str(exc))

    def blackout_now(self):
        if self.session is not None:
            self.session.blackout()

    def _tick(self):
        self._job = None
        if self.session is None:
            return
        app = self.app
        try:
            if self.session.fault:
                raise RuntimeError(self.session.fault)
            if Installation.patch_signature(app.patch) != self.installation.signature \
                    or app.patch is not self.installation.patch:
                self.restart()                         # patch edited while live: rebuild, no prompt
                return
            if app.patch.blackout and not self.session._blackout_latched:
                self.session.blackout()
            elif not app.patch.blackout and self.session._blackout_latched:
                self._release()
            self.session.submit(self.installation.snapshot(app, clamp=True))
        except (OSError, ValueError, KeyError, RuntimeError, tk.TclError) as exc:
            self.fail(str(exc))
            return
        self._job = app.r.after(self.interval_ms, self._tick)

    def restart(self):
        self.stop("Patch changed")
        self.start()

    def fail(self, reason):
        self.stop(reason)
        self.app.installation_fault = reason
        self.app.patch.blackout = True
        self.message = f"Output stopped: {reason}"

    def stop(self, reason="Output off"):
        if self._job is not None:
            try:
                self.app.r.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        session, self.session = self.session, None
        if session is not None:
            session.blackout()
            try:
                session.close()
            except OSError as exc:
                reason = f"{reason} · close error: {exc}"
        self.app.live_output_active = False
        if getattr(self.app, "installation_session", None) is session or session is None:
            self.app.installation_active, self.app.installation_session = False, None
        self.message = reason
