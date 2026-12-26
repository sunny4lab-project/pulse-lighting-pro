"""Universal USB DMX interface discovery, identification and connection state.

No Tk and no manufacturer-specific code: protocols live in usb_dmx_families. The
manager lists serial ports, identifies interfaces with each family's read-only
queries, selects the best validated driver automatically, keeps universe
assignments, runs RDM discovery where the family supports it, and reports
communication status. It never sends DMX levels: output is armed only through
Installation Output, which takes its USB routes from the identities reported here.

Probing safety: a port is probed automatically only when its USB descriptor names
a family with a query protocol. Other FTDI or serial devices are listed and probed
only on an operator request, because raw interfaces put bytes onto the DMX line.
"""
import capacity
from dataclasses import dataclass, field, replace
import queue
import threading
import time

import usb_dmx_families
from usb_dmx_families import AUTO, InterfaceFamily, family_named, matching_families

PROBE_TIMEOUT = .12
HEARTBEAT_SECONDS = 2.0
CONNECT_ATTEMPTS = 3            # open the port / ask for identity up to three times before reporting
CONNECT_RETRY_SECONDS = .3
SCAN_SECONDS = 3.0
MAX_UNIVERSE = capacity.UNIVERSES

# Communication states shown to the operator.
NOT_CONNECTED, CONNECTED, NO_RESPONSE, UNPLUGGED, BUSY, IN_OUTPUT, FAULT, UNSUPPORTED = (
    "Not connected", "Connected", "No response", "Unplugged", "Busy", "In use by output", "Fault", "Unsupported")
NODE_CHECK_SECONDS = 10.0         # unicast ArtPoll to assigned Art-Net nodes
NODE_SILENT_SECONDS = 25.0
USB_LIST_EVERY = 5               # plain USB (non-serial) devices are listed every fifth scan


@dataclass
class Device:
    port: str
    vid: int | None = None
    pid: int | None = None
    usb_serial: str = ""
    usb_manufacturer: str = ""
    usb_product: str = ""
    description: str = ""
    manufacturer: str = ""
    model: str = ""
    family: str = ""
    case_serial: str = ""
    firmware: str = ""
    drivers: tuple = ()         # validated drivers, best first; the first is chosen automatically
    driver: str = ""
    driver_auto: bool = True
    rdm: str = "Unknown"
    rdm_detail: str = ""
    rdm_responders: tuple = ()
    rdm_scan: str = ""
    rdm_stats: dict = field(default_factory=dict)
    rdm_auto_done: bool = False      # automatic discovery already ran since the interface appeared
    rdm_details: dict = field(default_factory=dict)   # uid -> what the fixture reports about its channels
    identified: bool = False
    probe_note: str = ""
    auto_probe: bool = False
    candidate: bool = False
    present: bool = True
    unsupported: bool = False        # a known DMX interface with no driver in this build: listed, never opened
    status: str = NOT_CONNECTED
    status_detail: str = ""
    latency_ms: float | None = None

    @property
    def key(self):
        """Stable identity: the case serial once known, then the USB serial, then the port."""
        if self.case_serial:
            return f"case:{self.case_serial}"
        if self.usb_serial:
            return f"usb:{self.usb_serial}"
        return f"port:{self.port}"

    @property
    def title(self):
        if self.model:
            return f"{self.manufacturer} {self.model}".strip()
        return self.usb_product or self.description or "Serial device"


def describe_port(info):
    """A Device from a pyserial ListPortInfo (or anything with the same attributes)."""
    device = Device(port=info.device, vid=info.vid, pid=info.pid, usb_serial=info.serial_number or "",
                    usb_manufacturer=info.manufacturer or "", usb_product=getattr(info, "product", None) or "",
                    description=info.description or "")
    matches = matching_families(device)
    device.candidate = bool(matches)
    probing = [family for family, mode in matches if mode == AUTO and type(family).probe is not InterfaceFamily.probe]
    device.auto_probe = bool(probing)
    if not matches:
        device.probe_note = "Not a recognised DMX interface"
        return device
    family, mode = matches[0]
    if not device.auto_probe and mode == AUTO:
        # Recognised from the descriptor alone (no identity protocol, e.g. Open DMX).
        device = apply_identity(device, family, {})
        device.probe_note = ("Recognised from its USB descriptor · driver " + device.driver + " selected automatically"
                             if device.drivers else "Recognised from its USB descriptor: no USB serial to bind a route")
    elif device.auto_probe:
        device.manufacturer = device.usb_manufacturer
        device.probe_note = "Identity check pending"
    else:
        device.manufacturer = device.usb_manufacturer or "USB serial interface"
        device.probe_note = "Not probed automatically: confirm it is a DMX interface, then probe"
    return device


def is_candidate(device):
    return device.candidate


def describe_unsupported(port, known, *, vid=None, pid=None, serial="", manufacturer="", product="", description=""):
    """A listed-only Device for a known interface this build cannot drive."""
    return Device(port=port, vid=vid, pid=pid, usb_serial=serial or "", usb_manufacturer=manufacturer or "",
                  usb_product=product or "", description=description or "", manufacturer=manufacturer or "",
                  model=known.name, unsupported=True, status=UNSUPPORTED, status_detail=known.reason,
                  probe_note=f"Not supported: {known.reason}", rdm="Not supported")


def identify(device, port, *, manual=False):
    """Probe with each family that may own the device. Returns an updated Device.

    Automatic probes use only families named by the descriptor; a manual probe
    (operator confirmed) tries every family with a query protocol.
    """
    tried = [family for family, mode in matching_families(device) if mode == AUTO] if not manual else list(usb_dmx_families.FAMILIES)
    for family in tried:
        if not family.queryable:
            continue
        identity = family.probe(port)
        if identity is not None:
            return apply_identity(device, family, identity)
    if manual:
        raw = next((family for family, _mode in matching_families(device) if not family.queryable), None)
        if raw is not None:
            result = apply_identity(device, raw, {})
            result.probe_note = ("No identity protocol answered: offered as a raw FTDI DMX line (host-timed). "
                                 "Use it only if this adapter is wired for DMX.")
            return result
    return replace(device, identified=False, probe_note="No interface protocol answered the identity queries")


def apply_identity(device, family, identity):
    """Fill manufacturer, model, drivers (auto-selected) and RDM capability from a probe."""
    device = replace(device)
    manufacturer, model, drivers, rdm, detail = family.describe(device, identity)
    device.family = family.name
    device.manufacturer, device.model = manufacturer, model
    device.case_serial = identity.get("case_serial", "")
    device.firmware = identity.get("firmware", "")
    device.identified = True
    device.drivers = tuple(drivers)
    if device.driver_auto or device.driver not in device.drivers:
        device.driver, device.driver_auto = (device.drivers[0] if device.drivers else ""), True
    device.rdm, device.rdm_detail = rdm, detail
    device.probe_note = (f"Identity verified · driver {device.driver} selected automatically" if drivers
                         else f"Identified, but no validated driver for firmware {device.firmware}"
                         if device.firmware else "Identified, but no validated driver")
    return device


def open_serial(port_name):
    import serial
    return serial.Serial(port_name, 57600, timeout=PROBE_TIMEOUT, write_timeout=.05)


def list_serial_ports():
    from serial.tools import list_ports
    return list(list_ports.comports())


# ----- manager ----------------------------------------------------------------
@dataclass
class Assignment:
    universe: int
    key: str
    driver: str
    usb: str = ""          # the interface's USB serial when assigned: follows it before identification


class HardwareManager:
    """Device inventory, assignments and connections, worked by one background thread."""

    def __init__(self, *, lister=list_serial_ports, opener=open_serial, store=None, clock=time.monotonic,
                 usb_lister=None):
        self.lister, self.opener, self.store, self.clock = lister, opener, store, clock
        if usb_lister is None:
            from usb_known_devices import usb_devices
            usb_lister = usb_devices
        self.usb_lister = usb_lister     # plain USB devices (non-serial interfaces such as uDMX)
        self._scans = 0
        self._usb_seen = []
        self.usb_note = ""
        self.sleep = time.sleep          # short settling pauses on the worker thread (tests replace it)
        self.auto_rdm = True             # discover RDM fixtures once when an interface appears
        self.check_nodes = True          # unicast ArtPoll to assigned Art-Net nodes (network only)
        self.lock = threading.RLock()
        self.devices = {}               # key -> Device
        self.connections = {}           # key -> open serial handle
        self.assignments = {}           # universe -> Assignment
        self.output_ports = set()       # port names held by an armed output session
        self.network_nodes = {}        # key -> NetworkNode
        self.network_note = ""
        self.sacn_sources = []          # other sACN sources found by universe discovery
        self.node_seen = {}             # network node key -> last ArtPollReply time
        self.node_checked = None
        self._next_node_check = 0.0
        self.last_scan = None
        self.scan_error = ""
        self.version = 0
        self._jobs = queue.Queue()
        self._worker = None
        self._closed = False
        self._next_heartbeat = 0.0
        if store is not None:
            from network_nodes import NetworkNode
            for universe, record in store.load().items():
                self.assignments[universe] = Assignment(universe, record["key"], record.get("driver", ""),
                                                        record.get("usb", ""))
                if record["key"].startswith("net:"):
                    import network_route
                    try:
                        route = network_route.parse(record["key"])
                        network_route.check(route)
                    except ValueError:
                        continue                       # kept as it is; routes() says that it is not understood
                    self.network_nodes[record["key"]] = NetworkNode(source="Saved assignment", **route)

    # -- worker plumbing
    def _submit(self, job, *args):
        if self._closed:
            return
        with self.lock:
            self._jobs.put((job, args))
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._run, name="Pulse USB DMX", daemon=True)
                self._worker.start()

    def _run(self):
        """Work queued jobs, then exit after a short idle period so no thread lingers."""
        while not self._closed:
            try:
                job, args = self._jobs.get(timeout=2)
            except queue.Empty:
                with self.lock:
                    if self._jobs.empty():
                        self._worker = None
                        return
                continue
            try:
                job(*args)
            except Exception as exc:  # keep the worker alive; surface the fault
                with self.lock:
                    self.scan_error = f"{type(exc).__name__}: {exc}"
                    self.version += 1

    def busy(self):
        return not self._jobs.empty()

    def request_scan(self):
        self._submit(self.scan)

    def request(self, action, key):
        self._submit(getattr(self, action), key)

    def request_inspect(self, key, uid):
        self._submit(self.rdm_inspect, key, uid)

    def tick(self):
        """Called by the UI timer: rescans and heartbeats when due. Cheap when idle."""
        now = self.clock()
        if self._jobs.empty():
            if self.last_scan is None or now - self.last_scan >= SCAN_SECONDS:
                self.last_scan = now
                self._submit(self.scan)
            elif self.connections and now >= self._next_heartbeat:
                self._next_heartbeat = now + HEARTBEAT_SECONDS
                self._submit(self.heartbeat)
            elif self.check_nodes and now >= self._next_node_check and any(
                    a.key.startswith("net:Art-Net:") for a in list(self.assignments.values())):
                self._next_node_check = now + NODE_CHECK_SECONDS
                self._submit(self.check_network_nodes)
            elif self.auto_rdm:
                key = self._auto_rdm_candidate()
                if key is not None:
                    with self.lock:
                        if key in self.devices:
                            self.devices[key] = replace(self.devices[key], rdm_auto_done=True)
                    self._submit(self.rdm_discover, key)

    def _auto_rdm_candidate(self):
        """An identified RDM-capable interface not yet discovered automatically, and not in output use."""
        with self.lock:
            for key, device in self.devices.items():
                if (device.present and device.identified and device.rdm == "Supported" and not device.rdm_auto_done
                        and device.port not in self.output_ports and not device.rdm_scan.endswith("…")):
                    return key
        return None

    # -- discovery
    def scan(self):
        try:
            infos = self.lister()
            error = ""
        except (ImportError, OSError) as exc:
            infos, error = [], str(exc)
        from usb_known_devices import unsupported_match
        found = {}
        if self._scans % USB_LIST_EVERY == 0:
            try:
                self._usb_seen, self.usb_note = self.usb_lister()
            except (OSError, ValueError, RuntimeError) as exc:
                self._usb_seen, self.usb_note = [], f"USB device list unavailable: {exc}"
        self._scans += 1
        for info in infos:
            fresh = describe_port(info)
            known = unsupported_match(info.vid, info.pid, info.manufacturer or "",
                                      getattr(info, "product", None) or "", info.description or "")
            if known is not None and any(mode == AUTO for _family, mode in matching_families(fresh)):
                known = None             # a supported protocol family names it: identify it normally
            if not is_candidate(fresh) or known is not None:
                if known is not None:
                    listed = describe_unsupported(info.device, known, vid=info.vid, pid=info.pid,
                                                  serial=info.serial_number, manufacturer=info.manufacturer,
                                                  product=getattr(info, "product", None), description=info.description)
                    found[listed.key] = listed
                continue
            with self.lock:
                known = self._find(fresh)
            if known is not None:
                device = replace(known, port=fresh.port, present=True, description=fresh.description)
                if device.status == UNPLUGGED:
                    device.status, device.status_detail = NOT_CONNECTED, "Plugged in again"
                    device.rdm_auto_done = False         # a replugged line may have changed
            else:
                device = fresh
            if device.auto_probe and not device.identified and device.port not in self.output_ports \
                    and device.key not in self.connections:
                before = device.key
                device = self._identify(device)
                if device.key != before:
                    with self.lock:
                        self._rekey_assignments(before, device.key)
            found[device.key] = device
        serial_ids = {(d.vid, d.pid, d.usb_serial) for d in found.values()}
        for usb in self._usb_seen:
            known = unsupported_match(usb.vid, usb.pid, usb.manufacturer, usb.product)
            if known is None or (usb.vid, usb.pid, usb.serial) in serial_ids:
                continue
            listed = describe_unsupported(usb.location, known, vid=usb.vid, pid=usb.pid, serial=usb.serial,
                                          manufacturer=usb.manufacturer, product=usb.product)
            found.setdefault(listed.key, listed)
        with self.lock:
            for key, device in self.devices.items():
                if key not in found and not device.unsupported:
                    gone = replace(device, present=False, status=UNPLUGGED, status_detail="Not enumerated by the system")
                    handle = self.connections.pop(key, None)
                    if handle is not None:
                        _close(handle)
                    found[key] = gone
            self.devices = found
            self._settle_assignments()
            self.scan_error = error
            self.version += 1

    def _find(self, fresh):
        for device in self.devices.values():
            if fresh.usb_serial and device.usb_serial == fresh.usb_serial:
                return device
        for device in self.devices.values():
            if device.port == fresh.port and not device.usb_serial:
                return device
        return None

    def _identify(self, device, manual=False):
        try:
            handle = self.opener(device.port)
        except (OSError, ValueError, ImportError) as exc:
            return replace(device, status=BUSY, status_detail=f"Port could not be opened: {exc}")
        try:
            return identify(device, handle, manual=manual)
        except OSError as exc:
            return replace(device, status=FAULT, status_detail=str(exc))
        finally:
            _close(handle)

    def probe_now(self, key):
        """Operator-requested identity probe of a device that is not probed automatically."""
        with self.lock:
            device = self.devices.get(key)
        if device is None or device.unsupported or not device.present or key in self.connections \
                or device.port in self.output_ports:
            return
        result = self._identify(device, manual=True)
        with self.lock:
            self.devices.pop(key, None)
            self.devices[result.key] = result
            self._rekey_assignments(key, result.key)
            self._settle_assignments()
            self.version += 1

    def _rekey_assignments(self, old, new):
        if old == new:
            return
        for assignment in self.assignments.values():
            if assignment.key == old:
                assignment.key = new
        self._save()

    @staticmethod
    def _aliases(device):
        """Every key this interface has been known by: its case serial once identified, its USB
        serial before that, and its port when it reports no serial at all."""
        aliases = {device.key, f"port:{device.port}"}
        if device.usb_serial:
            aliases.add(f"usb:{device.usb_serial}")
        return aliases

    def _settle_assignments(self):
        """Keep each universe on its interface when the interface's key changes.

        An interface is listed by USB serial (or port) until its identity is read, then by its
        case serial. Without this, a universe assigned before identification, or saved under
        the case serial while the interface is still being identified, appeared unassigned.
        Called with the lock held."""
        changed = False
        for assignment in self.assignments.values():
            if assignment.key.startswith("net:"):
                continue
            if assignment.key in self.devices:
                serial = self.devices[assignment.key].usb_serial
                if serial and not assignment.usb:          # assignments saved by earlier versions
                    assignment.usb, changed = serial, True
                continue
            owner = next((device for device in self.devices.values()
                          if assignment.key in self._aliases(device)
                          or (assignment.usb and device.usb_serial == assignment.usb)), None)
            if owner is not None:
                assignment.key = owner.key
                changed = True
        if changed:
            self._save()

    # -- connection
    def connect(self, key):
        with self.lock:
            device = self.devices.get(key)
        if device is None or device.unsupported or not device.present or key in self.connections:
            return
        if device.port in self.output_ports:
            self._update(key, status=IN_OUTPUT, status_detail="Installation Output owns this port")
            return
        handle = None
        for attempt in range(CONNECT_ATTEMPTS):
            try:
                handle = self.opener(device.port)
                break
            except (OSError, ValueError, ImportError) as exc:
                # The port can be held for a moment (an automatic scan, another program releasing it).
                if attempt == CONNECT_ATTEMPTS - 1:
                    self._update(key, status=BUSY, status_detail=f"Port could not be opened: {exc}")
                    return
                self.sleep(CONNECT_RETRY_SECONDS)
        started = self.clock()
        family = family_named(device.family)
        if family is not None and not family.queryable:
            with self.lock:
                self.devices[key] = replace(device, status=CONNECTED, latency_ms=None,
                                            status_detail="Port open · no identity protocol (raw FTDI)")
                self.connections[key] = handle
                self.version += 1
            return
        identity, problem = None, "The interface did not answer its identity queries"
        for attempt in range(CONNECT_ATTEMPTS if family is not None else 0):
            # Interfaces often miss the first query just after the port opens; ask again briefly.
            try:
                identity = family.probe(handle)
            except OSError as exc:
                identity, problem = None, str(exc)
                break
            if identity is not None:
                break
            self.sleep(CONNECT_RETRY_SECONDS / 3)
        if identity is None:
            _close(handle)
            self._update(key, status=NO_RESPONSE, status_detail=problem)
            return
        refreshed = apply_identity(device, family, identity)
        if device.case_serial and refreshed.case_serial != device.case_serial:
            _close(handle)
            self._update(key, status=FAULT, status_detail="A different interface answered on this port")
            return
        refreshed.status, refreshed.status_detail = CONNECTED, "Identity verified · read-only heartbeat"
        refreshed.latency_ms = round((self.clock() - started) * 1000, 1)
        with self.lock:
            self.devices.pop(key, None)
            self.devices[refreshed.key] = refreshed
            self.connections[refreshed.key] = handle
            self._rekey_assignments(key, refreshed.key)
            self._settle_assignments()
            self.version += 1

    def disconnect(self, key):
        with self.lock:
            handle = self.connections.pop(key, None)
        if handle is not None:
            _close(handle)
        self._update(key, status=NOT_CONNECTED, status_detail="Disconnected by operator", latency_ms=None)

    def heartbeat(self):
        with self.lock:
            held = list(self.connections.items())
        for key, handle in held:
            started = self.clock()
            with self.lock:
                family = family_named(self.devices[key].family) if key in self.devices else None
            try:
                answered = family is not None and family.heartbeat(handle)
            except OSError as exc:
                with self.lock:
                    self.connections.pop(key, None)
                _close(handle)
                self._update(key, status=FAULT, status_detail=f"Communication lost: {exc}", latency_ms=None)
                continue
            if not answered:
                self._update(key, status=NO_RESPONSE, status_detail="Heartbeat not answered", latency_ms=None)
            else:
                self._update(key, status=CONNECTED, status_detail="Responding to heartbeat",
                             latency_ms=round((self.clock() - started) * 1000, 1))

    def rdm_discover(self, key):
        """RDM discovery on the interface's line, where its family supports it.

        Discovery and GET requests only (no SET, no DMX levels). Always on a freshly
        opened port; a connected interface is reconnected afterwards.
        """
        with self.lock:
            device = self.devices.get(key)
            handle = self.connections.get(key)
        family = family_named(device.family) if device else None
        if device is None or family is None or not device.present or device.port in self.output_ports:
            return
        self._update(key, rdm_scan="Discovering…", rdm_auto_done=True)
        # Discover on a freshly opened port, the path proven on a physical ENTTEC DMX USB Pro.
        # A connected interface is released for the scan and reconnected afterwards.
        reconnect = handle is not None
        if reconnect:
            with self.lock:
                self.connections.pop(key, None)
            _close(handle)
            self._update(key, status=NOT_CONNECTED, status_detail="Paused for RDM discovery", latency_ms=None)
        handle = None
        owned = True
        try:
            for attempt in range(CONNECT_ATTEMPTS):
                try:
                    handle = self.opener(device.port)
                    break
                except (OSError, ValueError, ImportError):
                    if attempt == CONNECT_ATTEMPTS - 1:
                        raise
                    self.sleep(CONNECT_RETRY_SECONDS)
            controller = family.rdm_controller(handle, device)
            if controller is None:
                self._update(key, rdm_scan=f"RDM discovery is not available: {device.rdm_detail or device.rdm}")
                return
            seen = tuple(dict(responder, seen=True) for responder in controller.discover())
            with self.lock:
                earlier = [r for r in self.devices.get(key, device).rdm_responders if r.get("address")]
            repeated = ""
            if len(seen) < len(earlier):
                # Fewer fixtures than this line answered before: scan once more before reporting
                # (part of the same operator-approved discovery; discovery and GETs only).
                again = tuple(dict(responder, seen=True) for responder in controller.discover())
                if len(again) > len(seen):
                    seen = again
                repeated = f"rescanned once: {len(earlier)} answered before"
            stamp = time.strftime("%H:%M:%S")
            summary = getattr(controller, "summary", "")
            # A scan that misses fixtures found earlier on this line does not discard them:
            # they stay listed, marked as not seen in the latest scan.
            with self.lock:
                current = self.devices.get(key, device)
            uids = {responder["uid"] for responder in seen}
            kept = tuple(dict(responder, seen=False) for responder in current.rdm_responders
                         if responder.get("uid") not in uids and responder.get("address"))
            note = (f"{len(seen)} RDM device{'s' if len(seen) != 1 else ''} found at {stamp}"
                    + (f" ({summary})" if summary else "") + (f" · {repeated}" if repeated else ""))
            if kept:
                note += f" · {len(kept)} more from an earlier scan kept (not seen this time)"
            self._update(key, rdm_responders=seen + kept, rdm_scan=note,
                         rdm_stats=getattr(controller, "stats", {}))
        except (OSError, ValueError, RuntimeError, TimeoutError, PermissionError, ImportError) as exc:
            self._update(key, rdm_scan=f"RDM discovery failed: {exc}")
        finally:
            if handle is not None:
                _close(handle)
            if reconnect:
                self.connect(key)

    def rdm_inspect(self, key, uid):
        """Read-only GETs asking one discovered fixture to describe its channels.

        Runs on a freshly opened port like discovery; a connected interface is reconnected.
        """
        with self.lock:
            device = self.devices.get(key)
            handle = self.connections.get(key)
        family = family_named(device.family) if device else None
        label = f"{uid >> 32:04X}:{uid & 0xFFFFFFFF:08X}"
        if device is None or family is None or not device.present or device.port in self.output_ports:
            return

        def record(entry):
            with self.lock:
                current = self.devices.get(key)
                if current is not None:
                    self.devices[key] = replace(current, rdm_details=dict(current.rdm_details, **{label: entry}))
                    self.version += 1

        record({"state": "reading"})
        reconnect = handle is not None
        if reconnect:
            with self.lock:
                self.connections.pop(key, None)
            _close(handle)
            self._update(key, status=NOT_CONNECTED, status_detail="Paused to read fixture details", latency_ms=None)
        handle = None
        try:
            for attempt in range(CONNECT_ATTEMPTS):
                try:
                    handle = self.opener(device.port)
                    break
                except (OSError, ValueError, ImportError):
                    if attempt == CONNECT_ATTEMPTS - 1:
                        raise
                    self.sleep(CONNECT_RETRY_SECONDS)
            controller = family.rdm_controller(handle, device)
            if controller is None or not hasattr(controller, "inspect"):
                raise PermissionError(f"RDM is not available: {device.rdm_detail or device.rdm}")
            report = controller.inspect(uid)
            report["state"] = "done"
            report["read_at"] = time.strftime("%H:%M:%S")
            record(report)
        except (OSError, ValueError, RuntimeError, TimeoutError, PermissionError, ImportError) as exc:
            record({"state": "failed", "error": str(exc) or type(exc).__name__})
        finally:
            if handle is not None:
                _close(handle)
            if reconnect:
                self.connect(key)

    def release_for_output(self, ports=None):
        """Close every held port (or the given ones) so an output session can own it."""
        with self.lock:
            held = [(k, h) for k, h in self.connections.items()
                    if ports is None or self.devices.get(k, Device("")).port in ports]
            for key, _handle in held:
                self.connections.pop(key, None)
        for key, handle in held:
            _close(handle)
            self._update(key, status=NOT_CONNECTED, status_detail="Released for output", latency_ms=None)

    def mark_output(self, ports):
        with self.lock:
            self.output_ports = set(ports)
            for key, device in self.devices.items():
                if device.port in self.output_ports:
                    self.devices[key] = replace(device, status=IN_OUTPUT, status_detail="Installation Output owns this port")
                elif device.status == IN_OUTPUT:
                    self.devices[key] = replace(device, status=NOT_CONNECTED, status_detail="Output disarmed")
            self.version += 1

    def _update(self, key, **changes):
        with self.lock:
            if key in self.devices:
                self.devices[key] = replace(self.devices[key], **changes)
                self.version += 1

    # -- assignments
    def device_for(self, universe):
        assignment = self.assignments.get(universe)
        return self.devices.get(assignment.key) if assignment else None

    def universe_of(self, key):
        return next((u for u, a in self.assignments.items() if a.key == key), None)

    def assign(self, key, universe, driver=None):
        """Assign one identified, supported interface to one universe. Raises ValueError."""
        if key.startswith("net:"):
            return self._assign_network(key, universe)
        with self.lock:
            device = self.devices.get(key)
            if device is not None and device.unsupported:
                raise ValueError(f"{device.title} is not supported: {device.status_detail}")
            if device is None or not device.identified:
                raise ValueError("Identify the interface before assigning it")
            driver = driver or device.driver
            if driver not in device.drivers:
                raise ValueError(f"{device.title} has no supported driver")
            universe = capacity.universe_number(universe)
            other = self.assignments.get(universe)
            if other is not None and other.key != key:
                holder = self.devices.get(other.key)
                raise ValueError(f"Universe {universe} is already assigned to "
                                 f"{holder.title if holder else 'another interface'}")
            for number in [u for u, a in self.assignments.items() if a.key == key]:
                del self.assignments[number]
            self.assignments[universe] = Assignment(universe, key, driver, device.usb_serial or "")
            self.devices[key] = replace(device, driver=driver)
            self.version += 1
            self._save()

    def assign_many(self, key, universes):
        """Several universes to one network node, all or none. ValueError names the ones that belong to another interface."""
        with self.lock:
            node = self.network_nodes.get(key)
            if node is None:
                raise ValueError("Add or discover the network node first")
            universes = [capacity.universe_number(u, node.protocol) for u in universes]
            taken = [u for u in universes if u in self.assignments and self.assignments[u].key != key]
            if taken:
                raise ValueError(f"Already assigned to another interface: universe {capacity.universe_spans(taken)}")
            for universe in universes:
                self.assignments[universe] = Assignment(universe, key, node.protocol)
            self.version += 1
            self._save()

    def _assign_network(self, key, universe):
        with self.lock:
            node = self.network_nodes.get(key)
            if node is None:
                raise ValueError("Add or discover the network node first")
            universe = capacity.universe_number(universe, node.protocol)
            other = self.assignments.get(universe)
            if other is not None and other.key != key:
                raise ValueError(f"Universe {universe} is already assigned")
            # A node can carry several universes, so earlier assignments stay.
            self.assignments[universe] = Assignment(universe, key, node.protocol)
            self.version += 1
            self._save()

    def add_network_node(self, protocol, host, name="", via="", priority=100):
        """One receiver by its address, or "multicast" (sACN, by a named network interface)."""
        import network_route
        from network_nodes import NetworkNode, unicast_host
        if protocol not in ("Art-Net", "sACN"):
            raise ValueError("Choose Art-Net or sACN")
        host = network_route.MULTICAST if str(host).strip().casefold() == network_route.MULTICAST else unicast_host(host)
        node = NetworkNode(protocol, host, name=name, via=via, priority=network_route.priority_number(priority))
        network_route.check(node.route)
        with self.lock:
            self.network_nodes.setdefault(node.key, node)
            self.version += 1
        return node.key

    def discover_network(self, discover=None, discover_sources=None):
        """Network discovery job: ArtPoll lists Art-Net nodes, sACN universe discovery lists other
        sACN sources (listen only). Operator-added receivers are kept."""
        from network_nodes import discover_artnet, discover_sacn
        try:
            nodes, note = (discover or discover_artnet)()
        except OSError as exc:
            nodes, note = [], f"Art-Net discovery failed: {exc}"
        try:
            if discover_sources is not None:
                sources, source_note = discover_sources()
            else:
                from network_dmx import persistent_cid
                sources, source_note = discover_sacn(own_cid=persistent_cid())
        except OSError as exc:
            sources, source_note = [], f"sACN discovery failed: {exc}"
        stamp = time.strftime("%H:%M:%S")
        now = self.clock()
        with self.lock:
            for node in nodes:
                self.network_nodes[node.key] = node
                self.node_seen[node.key] = now
            self.sacn_sources = list(sources)
            parts = [note or f"{len(nodes)} Art-Net node{'s' if len(nodes) != 1 else ''} answered at {stamp}"]
            parts.append(f"{len(sources)} other sACN source{'s' if len(sources) != 1 else ''}" if sources
                         else source_note or "no other sACN sources")
            self.network_note = " · ".join(parts)
            self.version += 1

    def request_network_discovery(self):
        self.network_note = "Discovering Art-Net nodes and sACN sources…"
        self.version += 1
        self._submit(self.discover_network)

    def check_network_nodes(self, discover=None):
        """Liveness of assigned Art-Net nodes: a unicast ArtPoll to each (discovery only, never DMX).

        Safe while output runs: it uses its own socket and asks the node, not the DMX line.
        A node that stops answering is reported; output is not stopped, because the node may
        still be passing DMX."""
        import network_route
        from network_nodes import discover_artnet
        with self.lock:
            hosts = sorted({network_route.parse(a.key)["host"] for a in self.assignments.values()
                            if a.key.startswith("net:Art-Net:")})
        if not hosts:
            return
        try:
            nodes, _note = (discover or discover_artnet)(timeout=1.0, targets=tuple(hosts))
        except OSError:
            nodes = []
        now = self.clock()
        with self.lock:
            for node in nodes:
                if node.key not in {f"net:Art-Net:{known.host}" for known in self.network_nodes.values()}:
                    self.network_nodes[node.key] = node
                self.node_seen[node.key] = now
            self.node_checked = now
            self.version += 1

    def node_state(self, key, now=None):
        """'Answering', 'Not answering' or 'Not checked' for a network node (Art-Net only)."""
        if not key.startswith("net:Art-Net:"):
            return "Not checked"
        now = self.clock() if now is None else now
        seen = self.node_seen.get(key.partition("@")[0])              # it answers for itself, whatever interface was chosen
        if seen is not None and now - seen <= NODE_SILENT_SECONDS:
            return "Answering"
        return "Not answering" if self.node_checked is not None else "Not checked"

    def universes_of(self, key):
        return sorted(u for u, a in self.assignments.items() if a.key == key)

    def set_driver(self, key, driver):
        with self.lock:
            device = self.devices.get(key)
            if device is None or driver not in device.drivers:
                raise ValueError("Choose a driver this interface supports")
            self.devices[key] = replace(device, driver=driver, driver_auto=False)
            for assignment in self.assignments.values():
                if assignment.key == key:
                    assignment.driver = driver
            self.version += 1
            self._save()

    def unassign(self, universe):
        with self.lock:
            if self.assignments.pop(int(universe), None) is not None:
                self.version += 1
                self._save()

    def _save(self):
        if self.store is not None:
            try:
                self.store.save({u: {"key": a.key, "driver": a.driver, **({"usb": a.usb} if a.usb else {})}
                                 for u, a in self.assignments.items()})
            except (OSError, ValueError) as exc:
                self.scan_error = f"Assignments not saved: {exc}"

    def routes(self):
        """Installation Output routes for every assigned, present and identified interface."""
        import network_interfaces
        import network_route
        routes, problems, there = {}, {}, {}
        with self.lock:
            for universe, assignment in sorted(self.assignments.items()):
                if assignment.key.startswith("net:"):
                    try:
                        route = network_route.parse(assignment.key)
                        network_route.check(route)
                    except ValueError as exc:
                        problems[universe] = f"Network receiver not understood: {exc}"
                        continue
                    if route.get("via"):
                        if route["via"] not in there:
                            there[route["via"]] = network_interfaces.find(route["via"])
                        if there[route["via"]] is None:
                            problems[universe] = f"Network interface {route['via']} is away or has no address"
                            continue
                    routes[str(universe)] = route
                    continue
                device = self.devices.get(assignment.key)
                if device is None or not device.present:
                    problems[universe] = "Assigned interface is not plugged in"
                elif not device.identified or assignment.driver not in device.drivers:
                    problems[universe] = "Assigned interface is not identified with a supported driver"
                else:
                    from hardware_drivers import USB_DRIVERS
                    routes[str(universe)] = USB_DRIVERS[assignment.driver].route(device)
        return routes, problems

    def refresh_routes(self, routes):
        """Follow a reviewed USB route to the port where its case serial is plugged in now."""
        updated = {}
        with self.lock:
            by_serial = {d.case_serial: d for d in self.devices.values() if d.case_serial and d.present}
        for universe, route in routes.items():
            device = by_serial.get(route.get("case_serial"))
            updated[universe] = dict(route, port=device.port) if device and "port" in route else route
        return updated

    def snapshot(self):
        with self.lock:
            return (self.version, [replace(d) for d in self.devices.values()],
                    {u: replace(a) for u, a in self.assignments.items()}, self.scan_error)

    def report(self):
        """A plain record of what this computer detected, for supervised acceptance."""
        import platform
        _version, devices, assignments, error = self.snapshot()
        nodes, note = self.network_snapshot()
        routes, problems = self.routes()
        return {
            "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "platform": {"system": platform.system(), "release": platform.release(), "machine": platform.machine()},
            "scan_error": error,
            "usb_interfaces": [{
                "port": d.port, "present": d.present, "usb_id": f"{d.vid:04X}:{d.pid:04X}" if d.vid is not None and d.pid is not None else None,
                "usb_serial": d.usb_serial, "manufacturer": d.manufacturer, "model": d.model, "family": d.family,
                "case_serial": d.case_serial, "firmware": d.firmware, "identified": d.identified,
                "drivers": list(d.drivers), "driver": d.driver, "driver_selected_automatically": d.driver_auto,
                "rdm": d.rdm, "rdm_detail": d.rdm_detail, "rdm_scan": d.rdm_scan, "rdm_stats": dict(d.rdm_stats), "rdm_details": dict(d.rdm_details), "rdm_responders": list(d.rdm_responders),
                "communication": d.status, "communication_detail": d.status_detail, "identity_note": d.probe_note,
            } for d in devices],
            "network_nodes": [{"protocol": n.protocol, "host": n.host, "name": n.name, "long_name": n.long_name,
                               "oem": n.oem, "interface": n.via, "priority": n.priority, "output_universes": list(n.universes), "source": n.source} for n in nodes],
            "network_note": note,
            "sacn_sources": [{"host": n.host, "name": n.name, "cid": n.long_name, "universes": list(n.universes)}
                             for n in self.sacn_sources],
            "network_node_state": {n.key: self.node_state(n.key) for n in nodes},
            "assignments": {str(u): {"key": a.key, "driver": a.driver} for u, a in sorted(assignments.items())},
            "routes": routes,
            "route_problems": {str(u): text for u, text in problems.items()},
            "note": "Detection record only. Physical acceptance results are recorded by the supervising engineer.",
        }

    def network_snapshot(self):
        with self.lock:
            return list(self.network_nodes.values()), self.network_note

    def close(self):
        self._closed = True
        with self.lock:
            held, self.connections = list(self.connections.values()), {}
        for handle in held:
            _close(handle)


def _close(handle):
    try:
        handle.close()
    except (OSError, AttributeError):
        pass


class AssignmentStore:
    """Universe assignments kept in the operator settings folder (no files to prepare)."""

    def __init__(self, path=None):
        self.path = path

    def _path(self):
        if self.path:
            return self.path
        from operator_preferences import preferences_path
        return preferences_path().parent / "usb-dmx.json"

    def load(self):
        import json
        try:
            data = json.loads(self._path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        result = {}
        for universe, record in (data.get("assignments") or {}).items() if isinstance(data, dict) else ():
            if (str(universe).isdigit() and 1 <= int(universe) <= MAX_UNIVERSE and isinstance(record, dict)
                    and isinstance(record.get("key"), str)):
                result[int(universe)] = {"key": record["key"], "driver": str(record.get("driver", ""))}
                if isinstance(record.get("usb"), str) and record["usb"].isprintable() and len(record["usb"]) <= 64:
                    result[int(universe)]["usb"] = record["usb"]
        return result

    def save(self, assignments):
        import json
        path = self._path()
        data = {"assignments": {str(u): r for u, r in sorted(assignments.items())}}
        payload = json.dumps(data, indent=2, sort_keys=True).encode()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(payload)
        tmp.replace(path)
