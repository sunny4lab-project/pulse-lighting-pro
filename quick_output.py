"""Live output, the way a lighting controller works: patch, press Output, control the fixtures.

`auto_config` builds the Installation Output configuration from what Pulse already knows, with no
questions: the patch, the fixture profiles (Lightkey, OFL, GDTF, QLC+, RDM imports, your library)
and the interfaces assigned in Hardware Manager. Each fixture gets a home frame, which is sent
whenever output is in blackout:

* intensity (Dimmer, DimmerFine) is always 0;
* a value the profile documents (a declared default, an off / closed / no-function range) is used;
* colour components are 0 (dark), pan and tilt sit at centre;
* a protected service channel (reset, lamp, control) gets the lowest value outside every command
  range the profile documents. If the profile labels every value as a command, Pulse does not pick
  one: Output asks once for that slot's hold value. The value is stored per fixture type and shown
  as UNVERIFIED everywhere; it is never presented as a safe value;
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
import gc
import output_scheduling
import re
import threading
import time
import tkinter as tk

from installation_output import TRANSMITTABLE_ATTRIBUTES, Installation, InstallationOutput

class ServiceHoldNeeded(ValueError):
    """Output needs the operator's hold value for service slots with no documented idle value."""

    def __init__(self, needed):
        self.needed = needed
        names = ", ".join(f"slot {n['slot']} {n['channel']} of {len(n['fixtures'])} × {n['model']}" for n in needed)
        super().__init__(f"needs a hold value for {names} (no documented idle value)")


def holds_path():
    from operator_preferences import preferences_path
    return preferences_path().parent / "service-holds.json"


def load_holds():
    import json
    try:
        data = json.loads(holds_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, dict) and type(v.get("value")) is int
            and 0 <= v["value"] <= 255} if isinstance(data, dict) else {}


def save_hold(key, value, note, operator=""):
    import json, time
    if type(value) is not int or not 0 <= value <= 255:
        raise ValueError("A DMX value from 0 to 255")
    holds = load_holds()
    holds[key] = {"value": value, "note": " ".join(str(note).split())[:160], "operator": operator,
                  "set": time.strftime("%Y-%m-%d %H:%M")}
    path = holds_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(holds, indent=2), encoding="utf-8")
    return holds[key]


def hold_key(profile, fixture, slot):
    """One hold per fixture type: the profile's manufacturer and model, or, without a profile,
    the channel layout (so identical fixtures share it)."""
    known = profile or {}
    if known.get("model"):
        return f"{known.get('manufacturer', '')}|{known['model']}|{fixture.footprint}|{slot}"
    import hashlib
    layout = ",".join(f"{name}={offset}" for name, offset in sorted(fixture.channels.items(), key=lambda i: i[1]))
    return f"layout|{hashlib.sha1(layout.encode()).hexdigest()[:12]}|{fixture.footprint}|{slot}"


def type_label(profile, fixture):
    known = profile or {}
    return known.get("model") or f"{fixture.footprint}-channel fixture"


SERVICE_COMMAND = re.compile(r"\b(reset|lamp|control|maintenance)\b", re.I)


def no_idle_slots(fixture, profile):
    """Service slots with no documented idle value: protected slots whose documented commands
    cover every value 0–255 (the rig's slot 19), and slots named as a command (reset, lamp,
    control) for which no range is documented at all, so nothing says which value is idle."""
    from safe_frame import commands_cover_channel
    profile = profile or {}
    names = {offset: name for name, offset in fixture.channels.items() if offset}
    ranges = profile.get("ranges", {})
    slots = {slot for slot in set(profile.get("protected", []))
             if 1 <= slot <= fixture.footprint and commands_cover_channel(profile, slot)}
    slots |= {slot for slot, name in names.items()
              if SERVICE_COMMAND.search(name) and not ranges.get(str(slot)) and 1 <= slot <= fixture.footprint}
    return sorted(slots)


SERVICE_NAME = re.compile(r"\b(reset|lamp|control|maintenance|fan|function|service|special)\b", re.I)
CENTRE = {"Pan", "Tilt"}
AUTO = "auto"


def home_frame(fixture, profile=None, source="", holds=None, rehearsal=False):
    """(slots, rows): the home frame and, per slot, where its value came from. A service slot with
    no documented idle value needs `holds` (key -> operator hold); without one the slot is None, or
    raises ServiceHoldNeeded through auto_config. In a rehearsal (no interface) it is never sent."""
    from safe_frame import command_conflict, propose
    rows = propose(fixture, profile, source)
    names = {offset: name for name, offset in fixture.channels.items() if offset}
    protected = set((profile or {}).get("protected", []))
    no_idle = set(no_idle_slots(fixture, profile))
    slots = []
    for row in rows:
        slot, name = row["slot"], names.get(row["slot"], "")
        base = name[:-4] if name.endswith("Fine") else name
        flags = {}
        if row["status"] == "rule":
            value, how = 0, "Intensity off"
        elif row["status"] == "documented" and base not in CENTRE:
            value, how = row["value"], "From the profile"
        elif base in CENTRE:
            value, how = (0 if name.endswith("Fine") else 128), "Centre"
        elif row["status"] == "unverified" and row["value"] is not None and base not in CENTRE:
            value, how = row["value"], "From the profile (closed / off)"
        elif slot in no_idle:
            hold = (holds or {}).get(hold_key(profile, fixture, slot))
            conflict = command_conflict(profile, slot, hold["value"]) if hold else None
            if hold:
                value = hold["value"]
                how = (f"UNVERIFIED hold value set by {hold.get('operator') or 'the operator'}"
                       + (f" ({hold['note']})" if hold.get("note") else "")
                       + f"; the profile labels this value '{conflict}'")
                flags = {"unverified": True, "conflict": conflict or "", "source": hold.get("note") or "operator hold"}
            else:
                value, how = (0 if rehearsal else None), "UNVERIFIED: no hold value yet; no documented idle value"
                flags = {"unverified": True, "needs_hold": True}
        elif slot in protected or SERVICE_NAME.search(name):
            free = [v for v in range(256) if not command_conflict(
                dict(profile or {}, protected=[slot]), slot, v)] if profile else [0]
            value, how = (free[0] if free else 0), "Service channel: outside every documented command"
        else:
            value, how = 0, "Rest at 0"
        slots.append(value)
        row.update(value=value, status=AUTO, evidence=how, **flags)
    return slots, rows


def live_ranges(fixture):
    """Every console-controllable attribute over its full range (16-bit where a fine channel exists)."""
    ranges = {}
    from installation_output import transmittable
    for attribute in sorted(name for name in fixture.channels if transmittable(name, fixture.channels)):
        wide = attribute in ("Pan", "Tilt", "Dimmer") and attribute + "Fine" in fixture.channels
        ranges[attribute] = [0, 65535 if wide else 255]
    return ranges


def auto_config(patch, routes, records=None, catalog=None, holds=None):
    """An Installation Output configuration for the whole patch, built without prompts (a service
    slot with no documented idle value raises ServiceHoldNeeded until its hold value is set)."""
    from safe_frame import profile_for
    fixtures, needed = [], {}
    holds = load_holds() if holds is None else holds
    for fixture in patch.fixtures.values():
        if "Dimmer" not in fixture.channels:
            raise ValueError(f"{fixture.name}: no dimmer channel in its patch")
        profile, source = profile_for(fixture, records or {}, catalog or [])
        slots, rows = home_frame(fixture, profile, source, holds, rehearsal=routes is None)
        for row in rows:
            if row.get("needs_hold"):
                key = hold_key(profile, fixture, row["slot"])
                item = needed.setdefault(key, {"key": key, "slot": row["slot"], "fixtures": [],
                                               "model": type_label(profile, fixture),
                                               "channel": {o: n for n, o in fixture.channels.items()}.get(row["slot"], ""),
                                               "ranges": (profile or {}).get("ranges", {}).get(str(row["slot"]), [])})
                item["fixtures"].append(fixture.name)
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
    if needed and routes is not None:
        raise ServiceHoldNeeded(list(needed.values()))
    universes = sorted({str(f.universe) for f in patch.fixtures.values()})
    if routes is None:                                 # a rehearsal: no interface needed
        return {"fixtures": fixtures, "routes": {}, "automatic": True}
    missing = [u for u in universes if u not in routes]
    if missing:
        raise ValueError(f"No interface for universe {', '.join(missing)}: assign one in Hardware")
    return {"fixtures": fixtures, "routes": {u: dict(routes[u]) for u in universes}, "automatic": True}


def unverified_slots(config):
    """[(fixture, slot)] held at an operator value that is UNVERIFIED (shown with the output)."""
    return [(record["entry"]["name"], row["slot"]) for record in config["fixtures"]
            for row in record.get("safe_review") or [] if row.get("unverified")]


def apply_holds(config, patch, records, catalog, holds=None):
    """A reviewed configuration is used as reviewed, except service slots with no documented idle
    value: their value must be a stored hold (or carry a cited source in the review); typed values
    without a source are not trusted for those slots. Returns a copy; raises ServiceHoldNeeded."""
    import copy
    from safe_frame import profile_for
    holds = load_holds() if holds is None else holds
    config = copy.deepcopy(config)
    needed = {}
    for record in config["fixtures"]:
        fixture = patch.fixtures.get(record["entry"]["name"])
        if fixture is None:
            continue
        profile, _source = profile_for(fixture, records or {}, catalog or [])
        reviewed = {row.get("slot"): row for row in record.get("safe_review") or []}
        for slot in no_idle_slots(fixture, profile):
            key = hold_key(profile, fixture, slot)
            row = reviewed.get(slot, {})
            if key in holds:
                record["entry"]["safe_slots"][slot - 1] = holds[key]["value"]
                record.setdefault("unverified_slots", []).append(slot)
            elif not str(row.get("source", "")).strip():
                item = needed.setdefault(key, {"key": key, "slot": slot, "fixtures": [], "model": type_label(profile, fixture),
                                               "channel": {o: n for n, o in fixture.channels.items()}.get(slot, ""),
                                               "ranges": (profile or {}).get("ranges", {}).get(str(slot), [])})
                item["fixtures"].append(fixture.name)
    if needed:
        raise ServiceHoldNeeded(list(needed.values()))
    return config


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


RECONNECT_MS = 1000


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
        self.pending_holds, self.unverified = [], []
        self.needs_sign_in = False
        self.waiting = False             # output was interrupted: reopen in blackout when the routes return
        self.interrupted = ""
        self.reconnects = 0
        self._watch_job = None
        # True: one interface that fails does not stop the others (with one interface nothing changes).
        self.independent = getattr(app, "operator_preferences", {}).get("independent_lines", True)
        self._recovering, self._normal_message = None, ""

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
        hardware = getattr(self.app, "hardware", None)
        if hardware is not None and hasattr(hardware, "scan") and not hardware.routes()[0] \
                and not getattr(hardware, "connections", None):
            # Output pressed before the interfaces were identified: find them now (USB query only).
            try:
                hardware.scan()
            except (OSError, ValueError, RuntimeError):
                pass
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
                installation = Installation(self.app.patch, reviewed)
            except (ValueError, KeyError, TypeError):
                installation = None                    # the patch changed: fall back to automatic
            if installation is not None:
                records, catalog = self._sources()
                reviewed = apply_holds(reviewed, self.app.patch, records, catalog)
                return Installation(self.app.patch, reviewed), reviewed
        if self.independent and routes and problems:
            routes = {**self._routes_last_used(problems), **routes}
        if problems and not routes:
            raise ValueError("; ".join(f"Universe {u}: {p}" for u, p in sorted(problems.items())))
        records, catalog = self._sources()
        config = auto_config(self.app.patch, routes, records, catalog)
        return Installation(self.app.patch, config), config

    @staticmethod
    def _routes_last_used(problems):
        """{universe: route} of assigned interfaces (USB, or a network interface by name) that are not there now, as they were last used. Such a line starts as "not
        sending" and joins, dark, when the same interface is back. Without an earlier use there is nothing to wait for."""
        from installation_store import load_remembered
        held = (load_remembered() or {}).get("routes", {})
        return {str(u): dict(held[str(u)]) for u in problems if isinstance(held.get(str(u)), dict) and ("port" in held[str(u)] or held[str(u)].get("via"))}

    def start(self):
        app = self.app
        if self.running:
            return True
        self.needs_sign_in = False
        if not app.command_allowed("hardware", notify=False):
            # The header offers the sign-in window straight away instead of an error box.
            self.needs_sign_in = True
            self.message = SIGN_IN_MESSAGE
            return False
        if app.bench_connected or getattr(app, "installation_active", False) \
                or getattr(app, "commissioning_active", False):
            self.message = "Close the USB bench test or Installation Output first"
            return False
        try:
            installation, config = self.build()
            installation.prepare(app)
            hardware = getattr(app, "hardware", None)
            if hardware is not None and hasattr(hardware, "release_for_output"):
                # Hardware Manager lets go of the interface ports this output is about to own.
                hardware.release_for_output({r["port"] for r in installation.routes.values() if "port" in r})
            if hasattr(app, "open_graphics"):
                app.open_graphics()
            # The one full look through memory (75 ms with 8,192 lights, nothing else runs meanwhile) comes before the first frame,
            # not after it: that was a late frame at every start of a large rig. settle_memory then finds almost nothing to do.
            gc.collect()
            gc.freeze()
            session = InstallationOutput(installation, watchdog=self.watchdog, independent=self.independent)
            self._keep(config)                         # before the first frame: writing the set-up of a large rig takes a second
            session.arm(confirm_simulated=True)        # arms in blackout: the home frame
        except ServiceHoldNeeded as exc:
            gc.unfreeze()
            self.pending_holds = exc.needed
            self.message = f"Output not started: {exc}"
            return False
        except (OSError, ValueError, KeyError, RuntimeError) as exc:
            gc.unfreeze()
            self.message = f"Output not started: {exc}"
            return False
        self.pending_holds = []
        self._normal_message = ""
        self.installation, self.config, self.session = installation, config, session
        zero = self.zero_positioned()
        app.live_output_active = True
        # Same ownership flags as Installation Output: Hardware Manager shows the ports as in
        # output, stops polling them and never runs automatic RDM discovery alongside.
        app.installation_active, app.installation_session = True, session
        app.installation_fault = None
        if not app.patch.blackout:
            self._release()
        unverified = unverified_slots(config) + [(r["entry"]["name"], s) for r in config["fixtures"]
                                                 for s in r.get("unverified_slots", [])]
        universes = len(installation.routes)
        self.message = (f"Output on · {len(installation.entries)} fixtures · "
                        f"{universes} universe{'s' if universes != 1 else ''}"
                        + (f" · UNVERIFIED hold on {len(unverified)} service slot(s)" if unverified else "")
                        + (f" · {len(zero)} head(s) stored at pan/tilt 0" if zero else ""))
        self.unverified = unverified
        self._say_lines()
        settle_memory()
        self._tick()
        return True

    @staticmethod
    def _keep(config):
        """The automatic set-up is kept between sessions; a reviewed one is never replaced."""
        if not config.get("automatic"):
            return
        from installation_store import load_remembered, remember
        existing = load_remembered()
        if existing is None or existing.get("automatic"):
            try:
                remember(config)
            except (OSError, ValueError):
                pass

    def zero_positioned(self):
        """Heads whose stored pan and tilt are exactly 0: they are kept there (a programmed
        position is never changed), and the operator is told before releasing blackout."""
        app, levels = self.app, self.app.patch.levels
        return sorted(n for n, f in app.patch.fixtures.items() if "Pan" in f.channels and "Tilt" in f.channels
                      and all(levels.get(n, {}).get(k, 0) == 0 for k in ("Pan", "PanFine", "Tilt", "TiltFine")
                              if k in f.channels))

    def _release(self):
        try:
            self.session.release_lines()
            self.session.release_blackout(confirm_simulated=True)
        except RuntimeError as exc:
            self.fail(str(exc))

    def blackout_now(self):
        if self.session is not None:
            self.session.blackout()

    REDRAW_WATCHDOG = 60.0

    def redraw_guard(self, active):
        """While Tk re-lays out every window after a theme or text-size change (seconds on a slow
        machine), the watchdog allows 60 s instead of 2 s; the frame being sent stays the same. The
        allowance only spans the synchronous change on the Tk thread, so a real hang still trips it."""
        session = self.session
        if session is not None and hasattr(session, "watchdog"):
            session.watchdog = self.REDRAW_WATCHDOG if active else self.watchdog

    def keepalive(self):
        session = self.session
        if session is not None and hasattr(session, "keepalive"):
            session.keepalive()

    def _tick(self):
        self._job = None
        if self.session is None:
            return
        app = self.app
        try:
            if self.session.fault:
                raise RuntimeError(self.session.fault)
            began = time.perf_counter()
            self._beats = getattr(self, "_beats", 0) + 1
            if not self.installation.unchanged(app.patch) or app.patch.simulation_only or (
                    self._beats % 25 == 0 and Installation.patch_signature(app.patch) != self.installation.signature):
                self.restart()                         # patch edited while live: rebuild, no prompt
                return
            if app.patch.blackout and not self.session._blackout_latched:
                self.session.blackout()
            elif not app.patch.blackout and self.session._blackout_latched:
                self._release()
            # Thousands of small tables live for the length of this call and go away by themselves. Python's clean-up would look
            # through them in the middle (14 ms with 8,192 lights, holding the lock the output needs): it waits until after.
            cleaning = gc.isenabled()
            gc.disable()
            try:
                frames = self.installation.frames(app)
            finally:
                if cleaning:
                    gc.enable()
            self.session.submit_frames(frames)
            if self._beats % 25 == 0:                  # about once a second: helper threads that started meanwhile
                output_scheduling.steady_new_threads()
                self._look_after_lines()
            if self._beats % 125 == 60:                # every five seconds, away from the second's other work
                tidy_memory()
        except (OSError, ValueError, KeyError, RuntimeError, MemoryError, tk.TclError) as exc:
            self.fail(str(exc) or type(exc).__name__)
            return
        self._job = app.r.after(self._until_next(began, time.perf_counter()), self._tick)

    LEAST_PAUSE_MS = 4                                 # the window gets its turn between two sets of values, however large the rig

    def _until_next(self, began, now):
        """Milliseconds until the next values. They keep a timetable: a timer that rang 2 ms late does not move all later ones (that
        made 23 of 25 sets a second, with any number of lights). More than one set behind, the timetable starts anew: nothing is made up."""
        interval = self.interval_ms / 1000
        due = getattr(self, "_due", None)
        due = began + interval if due is None or not -interval < due - began < interval else due + interval
        self._due = due
        return max(self.LEAST_PAUSE_MS, int((due - now) * 1000))

    def release_lines(self):
        """The operator lets lines that came back follow the show again. Blackout itself is not touched."""
        if self.session is not None:
            self.session.release_lines()
            self._say_lines()

    def _look_after_lines(self):
        """About once a second: try again to open what failed, in a thread of its own, so nothing waits for it."""
        session = self.session
        if self._recovering is not None and not self._recovering.is_alive():
            self._recovering = None
        session.look_at_interfaces()
        lost = session.lost_lines()
        if lost and self._recovering is None:
            hardware = getattr(self.app, "hardware", None)
            if hardware is not None and hasattr(hardware, "tick"):
                try:
                    hardware.tick()                    # rescans USB: the identity check is read-only
                except (OSError, ValueError, RuntimeError):
                    pass
            self._recovering = threading.Thread(target=self._bring_back, args=(session, lost), daemon=True, name="Pulse line recovery")
            self._recovering.start()
        self._say_lines()

    def _bring_back(self, session, lost):
        hardware = getattr(self.app, "hardware", None)
        try:
            routes, _problems = hardware.routes() if hardware is not None else (self.installation.routes, {})
        except (OSError, ValueError, RuntimeError):
            return
        for line in lost:
            route = routes.get(str(line.universes[0]))
            planned = self.installation.routes[str(line.universes[0])] if self.installation is not None else None
            if route is None or planned is None or route.get("protocol") != planned["protocol"] \
                    or route.get("case_serial") != planned.get("case_serial") or route.get("usb_serial") != planned.get("usb_serial") \
                    or any(route.get(k) != planned.get(k) for k in ("host", "via", "priority")):
                continue                               # still away, or another interface: only the one that was reviewed comes back
            try:
                if "port" in route and hasattr(hardware, "release_for_output"):
                    hardware.release_for_output({route["port"]})       # Hardware Manager looked who it is; now output owns it
                session.bring_back(line, route if line.handle is not None or "port" in route else None)
                self.reconnects += 1
            except (OSError, ValueError, KeyError, RuntimeError):
                continue

    def _say_lines(self):
        session = self.session
        lost, dark = session.lost_lines(), session.dark_lines()
        words = []
        if lost:
            words.append(f"NOT SENDING: {lost[0].title if len(lost) == 1 else f'{len(lost)} lines'} · others go on")
        if dark:
            words.append(f"HELD DARK: {dark[0].title if len(dark) == 1 else f'{len(dark)} lines'} · see Hardware")
        if words and not self._normal_message:
            self._normal_message = self.message
        if words:
            self.message = " · ".join(words)
        elif self._normal_message:
            self.message, self._normal_message = self._normal_message, ""

    def restart(self):
        self._stop_session("Patch changed")
        self.start()

    def fail(self, reason):
        """A route failed (interface unplugged, write error, node unreachable). Output stops with
        blackout latched and then waits for the routes: when they are back it reopens in blackout,
        so nothing lights up until the operator releases Blackout."""
        self._stop_session(reason)
        self.app.installation_fault = reason
        self.app.patch.blackout = True
        self.interrupted = reason
        self.waiting = True
        self.message = f"Output interrupted: {reason} · reconnecting, blackout held"
        self._schedule_watch()

    def _schedule_watch(self, delay_ms=RECONNECT_MS):
        try:
            self._watch_job = self.app.r.after(delay_ms, self._watch)
        except (tk.TclError, AttributeError):
            self._watch_job = None

    def routes_ready(self):
        """True when every patched universe has a usable route again."""
        hardware = getattr(self.app, "hardware", None)
        if hardware is None:
            return True                  # reviewed routes only: try to reopen them
        try:
            routes, problems = hardware.routes()
        except (OSError, ValueError, RuntimeError):
            return False
        needed = {str(f.universe) for f in self.app.patch.fixtures.values()}
        return bool(routes) and needed <= set(routes) and not any(str(u) in needed for u in problems)

    def _watch(self):
        self._watch_job = None
        if not self.waiting or self.running:
            return
        hardware = getattr(self.app, "hardware", None)
        if hardware is not None and hasattr(hardware, "tick"):
            try:
                hardware.tick()          # rescans USB: the identity check is read-only
            except (OSError, ValueError, RuntimeError):
                pass
        if self.routes_ready():
            self.app.patch.blackout = True        # never reopen lit, whatever happened meanwhile
            if self.start():
                self.reconnects += 1
                self.waiting = False
                self.app.installation_fault = None
                self.message = (f"Reconnected at {time.strftime('%H:%M:%S')} after: {self.interrupted} · "
                                "BLACKOUT held, release it to resume")
                return
            self.message = f"Output interrupted: {self.interrupted} · reconnect failed ({self.message}), retrying"
        self._schedule_watch()

    def stop(self, reason="Output off"):
        """Operator stop: also ends any reconnection wait."""
        self.waiting = False
        if self._watch_job is not None:
            try:
                self.app.r.after_cancel(self._watch_job)
            except (tk.TclError, AttributeError):
                pass
            self._watch_job = None
        self._stop_session(reason)

    def _stop_session(self, reason="Output off"):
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
        release_memory()
        self.message = reason


_GUARD_APP = [None]


def guard_dialog(function):
    """``function`` (a dialog) runs with the output watchdog extended; see install_dialog_guard."""
    def call(*args, **kwargs):
        live = getattr(_GUARD_APP[0], "live_output", None)
        if live is not None:
            live.keepalive()
            live.redraw_guard(True)
        try:
            return function(*args, **kwargs)
        finally:
            if live is not None:
                live.keepalive()
                live.redraw_guard(False)
    call.__wrapped__ = function
    return call


def install_dialog_guard(app):
    """Native file pickers and alerts (macOS NSOpenPanel / NSAlert, Windows common dialogs) can stop
    the Tk event loop while they are open, so the console stops feeding the output worker and the
    heartbeat watchdog would black the rig out after 2 s - in the middle of a service, because
    someone opened a show or answered a question. While such a dialog is open the watchdog allows
    60 s (``redraw_guard``) and the frame on stage stays as it was; when the dialog closes the normal
    2 s limit is back. A real freeze outside a dialog still trips the watchdog."""
    from tkinter import filedialog, messagebox
    _GUARD_APP[0] = app                    # the latest console (tests build several)
    if getattr(filedialog, "_pulse_guarded", False):
        return

    for module in (filedialog, messagebox):
        for name in dir(module):
            if name.startswith(("ask", "show")) and callable(getattr(module, name)):
                setattr(module, name, guard_dialog(getattr(module, name)))
    filedialog._pulse_guarded = True


def settle_memory():
    """While output runs, keep Python's cyclic garbage collector off the show's long-lived objects.

    A full collection walks every object of a large show (1 024 fixtures: tens of milliseconds with
    the interpreter lock held), which made the output thread miss frames about once a second
    (benchmark: 11–21 late frames in 15 s at 1 024 fixtures). The show is collected once and its
    objects frozen when output starts; new garbage is still collected as usual. Unfrozen at stop."""
    import gc
    import output_scheduling
    global _THRESHOLDS
    output_scheduling.begin_output()        # interpreter switch interval, timers, App Nap (see module)
    gc.collect()
    gc.freeze()
    if _THRESHOLDS is None:
        _THRESHOLDS = gc.get_threshold()
        first, second, _third = _THRESHOLDS
        gc.set_threshold(first, second, 100)    # full collections ten times less often while live


def tidy_memory():
    """Look through what was made since the last time, and set the rest aside. Without this Python looks through everything that a
    show has gathered since output started, all at once and with the lock held: 64 ms with 16,384 lights and a few GOs, a late frame.
    What is set aside is still freed when nobody uses it any more; only rings of objects wait until output stops."""
    gc.collect()
    gc.freeze()


def release_memory():
    import gc
    import output_scheduling
    global _THRESHOLDS
    output_scheduling.end_output()
    gc.unfreeze()
    if _THRESHOLDS is not None:
        gc.set_threshold(*_THRESHOLDS)
        _THRESHOLDS = None


_THRESHOLDS = None


SIGN_IN_MESSAGE = "Sign in with an account that can control hardware"


def ask_service_holds(app, needed, on_saved=None, parent=None):
    """The only question Output asks: a hold value for service slots that have no documented idle
    value. One row per fixture type; the value is stored and shown as UNVERIFIED."""
    from tkinter import ttk
    window = tk.Toplevel(parent or app.r)
    window.title("Service channel hold value")
    window.transient(parent or app.r)
    frame = ttk.Frame(window, padding=14)
    frame.pack(fill="both", expand=True)
    entries = []
    for item in needed:
        ranges = ", ".join(f"{low}–{high} {label}" for low, high, label in item.get("ranges") or [])
        names = item["fixtures"]
        span = names[0] if len(names) == 1 else f"{names[0]} … {names[-1]} ({len(names)} fixtures)"
        ttk.Label(frame, font=("Segoe UI", 11, "bold"),
                  text=f"{item['model']} · slot {item['slot']} {item['channel']}").pack(anchor="w")
        ttk.Label(frame, wraplength=520, justify="left", text=(
            f"{span}. " + (f"The profile labels every value of this slot as a command ({ranges})"
                           if ranges else "This is a service channel and no profile documents its values")
            + ", so Pulse cannot choose a value. Whatever you enter is sent on this slot while output is on, "
            "and it is recorded as UNVERIFIED until the fixture's own chart confirms it.")).pack(anchor="w", pady=(2, 6))
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=(0, 10))
        value, note = tk.StringVar(window), tk.StringVar(window)
        ttk.Label(row, text="Hold value").pack(side="left")
        ttk.Entry(row, textvariable=value, width=6).pack(side="left", padx=6)
        ttk.Label(row, text="Reason / source").pack(side="left")
        ttk.Entry(row, textvariable=note, width=34).pack(side="left", padx=6)
        entries.append((item, value, note))
    message = ttk.Label(frame, foreground="#ff8a9a", wraplength=520)
    message.pack(anchor="w")

    def save():
        session = getattr(getattr(app, "operators", None), "session", None)
        operator = session[0] if session else ""
        try:
            parsed = []
            for item, value, note in entries:
                text = value.get().strip()
                if not text.isdigit() or not 0 <= int(text) <= 255:
                    raise ValueError(f"Slot {item['slot']}: enter a value from 0 to 255")
                parsed.append((item["key"], int(text), note.get()))
            for key, number, reason in parsed:
                save_hold(key, number, reason, operator)
        except (ValueError, OSError) as exc:
            message.configure(text=str(exc))
            return
        window.destroy()
        if on_saved:
            on_saved()

    buttons = ttk.Frame(frame)
    buttons.pack(fill="x", pady=(8, 0))
    ttk.Button(buttons, text="Save and start output", command=save).pack(side="right")
    ttk.Button(buttons, text="Cancel", command=window.destroy).pack(side="right", padx=6)
    window.entries, window.save = entries, save
    return window
