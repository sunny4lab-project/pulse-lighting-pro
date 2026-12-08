"""Universal USB DMX interface discovery, identification and connection state.

No Tk. The manager lists serial ports, identifies DMX interfaces with read-only
widget queries, matches them to the validated drivers in hardware_drivers, keeps
universe assignments and reports communication status. It never sends DMX levels:
output is armed only through Installation Output, which takes its USB routes from
the identities the devices reported here.

Probing safety: a port is probed automatically only when its USB descriptor names a
widget-API interface (ENTTEC DMX USB Pro, DMXking, Eurolite PRO). Other FTDI or
serial devices are listed but probed only on an operator request, because raw
FTDI interfaces put any bytes straight onto the DMX line.
"""
from dataclasses import dataclass, replace
import queue
import threading
import time

from enttec_rdm import widget_packet

FTDI_VID = 0x0403
WIDGET_HINTS = ("DMX USB PRO", "ULTRADMX", "DMXKING", "USB-DMX512 PRO", "USB-DMX512-PRO")
DMX_HINTS = WIDGET_HINTS + ("OPEN DMX", "DMX", "ENTTEC", "EUROLITE", "DMX4ALL", "UDMX")
DMXKING_MANUFACTURER = 0x6A6B
DMXKING_MODELS = {3: "ultraDMX Micro"}
PROBE_TIMEOUT = .12
HEARTBEAT_SECONDS = 2.0
SCAN_SECONDS = 3.0
MAX_UNIVERSE = 256

# Communication states shown to the operator.
NOT_CONNECTED, CONNECTED, NO_RESPONSE, UNPLUGGED, BUSY, IN_OUTPUT, FAULT = (
    "Not connected", "Connected", "No response", "Unplugged", "Busy", "In use by output", "Fault")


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
    protocol: str = ""          # wire protocol family that answered: "ENTTEC widget", "DMXking widget" or ""
    case_serial: str = ""
    firmware: str = ""
    drivers: tuple = ()         # supported driver names, best first
    driver: str = ""
    rdm: str = "Unknown"
    rdm_detail: str = ""
    identified: bool = False
    probe_note: str = ""
    auto_probe: bool = False
    present: bool = True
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


def descriptor_text(device):
    return " ".join((device.usb_manufacturer, device.usb_product, device.description)).upper()


def describe_port(info):
    """A Device from a pyserial ListPortInfo (or anything with the same attributes)."""
    device = Device(port=info.device, vid=info.vid, pid=info.pid, usb_serial=info.serial_number or "",
                    usb_manufacturer=info.manufacturer or "", usb_product=getattr(info, "product", None) or "",
                    description=info.description or "")
    text = descriptor_text(device)
    device.auto_probe = any(hint in text for hint in WIDGET_HINTS)
    candidate = device.auto_probe or device.vid == FTDI_VID or any(hint in text for hint in DMX_HINTS)
    if "OPEN DMX" in text:
        device.manufacturer, device.model = "ENTTEC", "Open DMX USB"
        device.rdm, device.rdm_detail = "Not supported", "Open DMX USB has no RDM support"
        device.probe_note = "Host-timed interface: no supported driver in this build"
    elif candidate:
        device.manufacturer = device.usb_manufacturer or ("FTDI-based interface" if device.vid == FTDI_VID else "")
        device.probe_note = ("Identity check pending" if device.auto_probe
                             else "Not probed automatically: confirm it is a DMX interface, then probe")
    else:
        device.probe_note = "Not a recognised DMX interface"
    return device


def is_candidate(device):
    return device.probe_note != "Not a recognised DMX interface"


# ----- read-only widget queries -------------------------------------------------
def _read_reply(port, label):
    header = port.read(4)
    if len(header) != 4 or header[0] != 0x7E or header[1] != label:
        return None
    size = int.from_bytes(header[2:4], "little")
    if size > 600:
        return None
    data = port.read(size + 1)
    if len(data) != size + 1 or data[-1] != 0xE7:
        return None
    return data[:-1]


def _query(port, label, payload=b""):
    packet = widget_packet(label, payload)
    if port.write(packet) != len(packet):
        raise OSError("Incomplete identity request")
    return _read_reply(port, label)


def _drain(port):
    try:
        port.reset_input_buffer()
    except (AttributeError, OSError):
        pass


def probe(port):
    """Identify a widget-API interface with read-only queries. Sends no DMX.

    Returns a dict with protocol, manufacturer, model, case_serial, firmware and
    dmxking_model, or raises LookupError when nothing answers.
    """
    _drain(port)
    identity = {}
    maker = _query(port, 77)
    if maker is not None and len(maker) >= 2 and int.from_bytes(maker[:2], "little") == DMXKING_MANUFACTURER:
        identity["protocol"] = "DMXking widget"
        identity["manufacturer"] = maker[2:].split(b"\0")[0].decode("ascii", "replace").strip() or "DMXking"
        model = _query(port, 78)
        if model is not None and len(model) >= 2:
            number = int.from_bytes(model[:2], "little")
            identity["dmxking_model"] = number
            name = model[2:].split(b"\0")[0].decode("ascii", "replace").strip()
            identity["model"] = DMXKING_MODELS.get(number) or name or f"model {number}"
    _drain(port)
    firmware = _query(port, 3, bytes(2))
    serial = _query(port, 10)
    if firmware is None or serial is None or len(firmware) < 2 or len(serial) != 4:
        if identity:
            raise LookupError("DMXking answered its identity request but not the widget serial and firmware")
        raise LookupError("No widget identity reply")
    identity.setdefault("protocol", "ENTTEC widget")
    identity["firmware"] = f"{firmware[1]}.{firmware[0]}"
    identity["firmware_major"] = firmware[1]
    identity["case_serial"] = serial[::-1].hex()
    return identity


def apply_identity(device, identity):
    """Fill model, drivers and RDM capability from a probe result."""
    from hardware_drivers import EnttecUsbProDriver, DmxkingMicroDriver
    device = replace(device)
    text = descriptor_text(device)
    device.protocol = identity["protocol"]
    device.case_serial = identity["case_serial"]
    device.firmware = identity["firmware"]
    device.identified = True
    major = identity["firmware_major"]
    drivers = []
    if identity["protocol"] == "DMXking widget":
        device.manufacturer = identity.get("manufacturer") or "DMXking"
        device.model = identity.get("model", "")
        if identity.get("dmxking_model") == 3:
            drivers.append(DmxkingMicroDriver.protocol)
        device.rdm, device.rdm_detail = "Not supported", "The DMXking driver in this build sends DMX output only"
    else:
        if "ENTTEC" in text or "DMX USB PRO" in text:
            device.manufacturer = "ENTTEC"
            device.model = "DMX USB Pro Mk2" if ("MK2" in text or "MKII" in text) else "DMX USB Pro"
        else:
            device.manufacturer = device.usb_manufacturer or "Unbranded"
            device.model = (device.usb_product or "USB DMX interface") + " (ENTTEC Pro protocol)"
        if device.model.startswith("DMX USB Pro Mk2"):
            device.rdm, device.rdm_detail = "Device capable", "Mk2 RDM transport is not supported in this build"
        elif (major, int(device.firmware.split(".")[1])) == (2, 4):
            device.rdm, device.rdm_detail = "Supported", "Firmware 2.4 RDM controller · read-only via Hardware Commissioning"
        else:
            device.rdm, device.rdm_detail = "Firmware update needed", f"RDM needs ENTTEC firmware 2.4 (device reports {device.firmware})"
    if identity["protocol"] == "ENTTEC widget" or major in (1, 2):
        if EnttecUsbProDriver.firmware_supported(major):
            drivers.append(EnttecUsbProDriver.protocol)
    device.drivers = tuple(drivers)
    if device.driver not in device.drivers:
        device.driver = device.drivers[0] if device.drivers else ""
    device.probe_note = ("Identity verified" if drivers else
                         f"Identified, but no supported driver for firmware {device.firmware}")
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


class HardwareManager:
    """Device inventory, assignments and connections, worked by one background thread."""

    def __init__(self, *, lister=list_serial_ports, opener=open_serial, store=None, clock=time.monotonic):
        self.lister, self.opener, self.store, self.clock = lister, opener, store, clock
        self.lock = threading.RLock()
        self.devices = {}               # key -> Device
        self.connections = {}           # key -> open serial handle
        self.assignments = {}           # universe -> Assignment
        self.output_ports = set()       # port names held by an armed output session
        self.last_scan = None
        self.scan_error = ""
        self.version = 0
        self._jobs = queue.Queue()
        self._worker = None
        self._closed = False
        self._next_heartbeat = 0.0
        if store is not None:
            for universe, record in store.load().items():
                self.assignments[universe] = Assignment(universe, record["key"], record.get("driver", ""))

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

    # -- discovery
    def scan(self):
        try:
            infos = self.lister()
            error = ""
        except (ImportError, OSError) as exc:
            infos, error = [], str(exc)
        found = {}
        for info in infos:
            fresh = describe_port(info)
            if not is_candidate(fresh):
                continue
            with self.lock:
                known = self._find(fresh)
            if known is not None:
                device = replace(known, port=fresh.port, present=True, description=fresh.description)
                if device.status == UNPLUGGED:
                    device.status, device.status_detail = NOT_CONNECTED, "Plugged in again"
            else:
                device = fresh
            if device.auto_probe and not device.identified and device.port not in self.output_ports \
                    and device.key not in self.connections:
                device = self._identify(device)
            found[device.key] = device
        with self.lock:
            for key, device in self.devices.items():
                if key not in found:
                    gone = replace(device, present=False, status=UNPLUGGED, status_detail="Not enumerated by the system")
                    handle = self.connections.pop(key, None)
                    if handle is not None:
                        _close(handle)
                    found[key] = gone
            self.devices = found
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

    def _identify(self, device):
        try:
            handle = self.opener(device.port)
        except (OSError, ValueError, ImportError) as exc:
            return replace(device, status=BUSY, status_detail=f"Port could not be opened: {exc}")
        try:
            return apply_identity(device, probe(handle))
        except LookupError as exc:
            return replace(device, identified=False, probe_note=str(exc))
        except OSError as exc:
            return replace(device, status=FAULT, status_detail=str(exc))
        finally:
            _close(handle)

    def probe_now(self, key):
        """Operator-requested identity probe of a device that is not probed automatically."""
        with self.lock:
            device = self.devices.get(key)
        if device is None or not device.present or key in self.connections or device.port in self.output_ports:
            return
        result = self._identify(device)
        with self.lock:
            self.devices.pop(key, None)
            self.devices[result.key] = result
            self._rekey_assignments(key, result.key)
            self.version += 1

    def _rekey_assignments(self, old, new):
        if old == new:
            return
        for assignment in self.assignments.values():
            if assignment.key == old:
                assignment.key = new
        self._save()

    # -- connection
    def connect(self, key):
        with self.lock:
            device = self.devices.get(key)
        if device is None or not device.present or key in self.connections:
            return
        if device.port in self.output_ports:
            self._update(key, status=IN_OUTPUT, status_detail="Installation Output owns this port")
            return
        try:
            handle = self.opener(device.port)
        except (OSError, ValueError, ImportError) as exc:
            self._update(key, status=BUSY, status_detail=f"Port could not be opened: {exc}")
            return
        started = self.clock()
        try:
            identity = probe(handle)
        except (LookupError, OSError) as exc:
            _close(handle)
            self._update(key, status=NO_RESPONSE, status_detail=str(exc))
            return
        refreshed = apply_identity(device, identity)
        if device.case_serial and refreshed.case_serial != device.case_serial:
            _close(handle)
            self._update(key, status=FAULT, status_detail="A different interface answered on this port")
            return
        refreshed.driver = device.driver if device.driver in refreshed.drivers else refreshed.driver
        refreshed.status, refreshed.status_detail = CONNECTED, "Identity verified · read-only heartbeat"
        refreshed.latency_ms = round((self.clock() - started) * 1000, 1)
        with self.lock:
            self.devices.pop(key, None)
            self.devices[refreshed.key] = refreshed
            self.connections[refreshed.key] = handle
            self._rekey_assignments(key, refreshed.key)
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
            try:
                _drain(handle)
                reply = _query(handle, 3, bytes(2))
            except OSError as exc:
                with self.lock:
                    self.connections.pop(key, None)
                _close(handle)
                self._update(key, status=FAULT, status_detail=f"Communication lost: {exc}", latency_ms=None)
                continue
            if reply is None:
                self._update(key, status=NO_RESPONSE, status_detail="Heartbeat not answered", latency_ms=None)
            else:
                self._update(key, status=CONNECTED, status_detail="Responding to heartbeat",
                             latency_ms=round((self.clock() - started) * 1000, 1))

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
        with self.lock:
            device = self.devices.get(key)
            if device is None or not device.identified:
                raise ValueError("Identify the interface before assigning it")
            driver = driver or device.driver
            if driver not in device.drivers:
                raise ValueError(f"{device.title} has no supported driver")
            if not 1 <= int(universe) <= MAX_UNIVERSE:
                raise ValueError(f"Choose a universe from 1 to {MAX_UNIVERSE}")
            universe = int(universe)
            other = self.assignments.get(universe)
            if other is not None and other.key != key:
                holder = self.devices.get(other.key)
                raise ValueError(f"Universe {universe} is already assigned to "
                                 f"{holder.title if holder else 'another interface'}")
            for number in [u for u, a in self.assignments.items() if a.key == key]:
                del self.assignments[number]
            self.assignments[universe] = Assignment(universe, key, driver)
            self.devices[key] = replace(device, driver=driver)
            self.version += 1
            self._save()

    def set_driver(self, key, driver):
        with self.lock:
            device = self.devices.get(key)
            if device is None or driver not in device.drivers:
                raise ValueError("Choose a driver this interface supports")
            self.devices[key] = replace(device, driver=driver)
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
                self.store.save({u: {"key": a.key, "driver": a.driver} for u, a in self.assignments.items()})
            except (OSError, ValueError) as exc:
                self.scan_error = f"Assignments not saved: {exc}"

    def routes(self):
        """Installation Output routes for every assigned, present and identified interface."""
        routes, problems = {}, {}
        with self.lock:
            for universe, assignment in sorted(self.assignments.items()):
                device = self.devices.get(assignment.key)
                if device is None or not device.present:
                    problems[universe] = "Assigned interface is not plugged in"
                elif not device.identified or assignment.driver not in device.drivers:
                    problems[universe] = "Assigned interface is not identified with a supported driver"
                else:
                    routes[str(universe)] = {"protocol": assignment.driver, "port": device.port,
                                             "case_serial": device.case_serial, "firmware": device.firmware}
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
