"""Manufacturer-independent USB DMX interface families.

A family knows how to recognise one wire protocol from the USB descriptor, how to
identify an interface with read-only queries, which validated output drivers in
hardware_drivers can use it (best first, which is the automatic choice), and
whether it can run RDM discovery. HardwareManager and the Hardware Manager page
only talk to this interface, so supporting another manufacturer means adding a
family (and, for output, a validated driver) here, not changing the manager or UI.

Families shipped:
- DMXking: DMXking widget extensions (labels 77/78), DMX output via its own driver.
- Widget Pro: the ENTTEC DMX USB Pro widget API, which several manufacturers
  implement (ENTTEC, Eurolite PRO and other compatibles). Serial and firmware via
  labels 10/3; RDM controller on firmware 2.4.
- Raw FTDI (Open DMX style): host-timed interfaces; recognised, no driver yet.
"""
from enttec_rdm import widget_packet

FTDI_VID = 0x0403
AUTO, MANUAL = "auto", "manual"


def descriptor(device):
    return " ".join((device.usb_manufacturer, device.usb_product, device.description)).upper()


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


def widget_query(port, label, payload=b""):
    """Send one widget request and return its reply payload, or None on silence."""
    packet = widget_packet(label, payload)
    if port.write(packet) != len(packet):
        raise OSError("Incomplete identity request")
    return _read_reply(port, label)


def drain(port):
    try:
        port.reset_input_buffer()
    except (AttributeError, OSError):
        pass


class InterfaceFamily:
    """Base class. Subclasses override what their protocol supports."""
    name = "Unknown"
    hints = ()
    widget_dmx = False   # True when DMX frames use the widget "send DMX" packet (label 6)
    queryable = True     # False when the interface has no identity protocol (raw FTDI)

    def match(self, device):
        """AUTO when the descriptor names this family, MANUAL when it may be one, else None."""
        return AUTO if any(hint in descriptor(device) for hint in self.hints) else None

    def probe(self, port):
        """Return an identity dict from read-only queries, or None if nothing answered."""
        return None

    def describe(self, device, identity):
        """Return (manufacturer, model, drivers best-first, rdm state, rdm detail)."""
        raise NotImplementedError

    def heartbeat(self, port):
        """Read-only liveness query. True when the interface answered."""
        return False

    def rdm_controller(self, port, device):
        """An object with discover() -> [responder dicts], or None if unsupported."""
        return None


class WidgetProFamily(InterfaceFamily):
    """ENTTEC DMX USB Pro widget API, implemented by several manufacturers."""
    name = "Widget Pro protocol"
    hints = ("DMX USB PRO", "USB-DMX512 PRO", "USB-DMX512-PRO", "DMXIS")
    widget_dmx = True

    def probe(self, port):
        drain(port)
        firmware = widget_query(port, 3, bytes(2))
        serial = widget_query(port, 10)
        if firmware is None or serial is None or len(firmware) < 2 or len(serial) != 4:
            return None
        return {"family": self.name, "firmware": f"{firmware[1]}.{firmware[0]}", "firmware_major": firmware[1],
                "firmware_minor": firmware[0], "case_serial": serial[::-1].hex()}

    def heartbeat(self, port):
        drain(port)
        return widget_query(port, 3, bytes(2)) is not None

    @staticmethod
    def _branding(device):
        text = descriptor(device)
        if "ENTTEC" in text or "DMX USB PRO" in text:
            return "ENTTEC", "DMX USB Pro Mk2" if ("MK2" in text or "MKII" in text) else "DMX USB Pro"
        return (device.usb_manufacturer or "Unbranded",
                (device.usb_product or "USB DMX interface") + " (Widget Pro protocol)")

    def describe(self, device, identity):
        from hardware_drivers import EnttecProMk2Driver, EnttecUsbProDriver
        manufacturer, model = self._branding(device)
        major = identity["firmware_major"]
        if model.startswith("DMX USB Pro Mk2"):
            drivers = [EnttecProMk2Driver.protocol] if EnttecProMk2Driver.firmware_supported(major) else []
            return (manufacturer, model, drivers, "Device capable",
                    "Mk2 RDM is not verified in this build; output uses port 1 only (port 2 needs ENTTEC's API key)")
        drivers = [EnttecUsbProDriver.protocol] if EnttecUsbProDriver.firmware_supported(major) else []
        if (identity["firmware_major"], identity["firmware_minor"]) == (2, 4):
            return manufacturer, model, drivers, "Supported", "RDM controller firmware 2.4: discovery and GET only"
        return (manufacturer, model, drivers, "Firmware update needed",
                f"RDM needs widget firmware 2.4 (interface reports {identity['firmware']})")

    def rdm_controller(self, port, device):
        if device.rdm != "Supported":
            return None
        return WidgetRdmController(port)


class DmxkingFamily(WidgetProFamily):
    """DMXking interfaces: widget API plus manufacturer and model extensions."""
    name = "DMXking widget"
    hints = ("ULTRADMX", "DMXKING")
    MANUFACTURER_ID = 0x6A6B
    MODELS = {3: "ultraDMX Micro"}

    def match(self, device):
        return AUTO if any(hint in descriptor(device) for hint in self.hints) else None

    def probe(self, port):
        drain(port)
        maker = widget_query(port, 77)
        if maker is None or len(maker) < 2 or int.from_bytes(maker[:2], "little") != self.MANUFACTURER_ID:
            return None
        identity = {"manufacturer": maker[2:].split(b"\0")[0].decode("ascii", "replace").strip() or "DMXking"}
        model = widget_query(port, 78)
        if model is not None and len(model) >= 2:
            number = int.from_bytes(model[:2], "little")
            identity["model_id"] = number
            text = model[2:].split(b"\0")[0].decode("ascii", "replace").strip()
            identity["model"] = self.MODELS.get(number) or text or f"model {number}"
        base = super().probe(port)
        if base is None:
            return None
        return {**base, **identity, "family": self.name}

    def describe(self, device, identity):
        from hardware_drivers import DmxkingMicroDriver, EnttecUsbProDriver
        drivers = []
        if identity.get("model_id") == 3:
            drivers.append(DmxkingMicroDriver.protocol)
        if EnttecUsbProDriver.firmware_supported(identity["firmware_major"]):
            drivers.append(EnttecUsbProDriver.protocol)
        return (identity.get("manufacturer", "DMXking"), identity.get("model", ""), drivers, "Not supported",
                "No RDM transport for this interface in this build")

    def rdm_controller(self, port, device):
        return None


class RawFtdiFamily(InterfaceFamily):
    """Host-timed FTDI interfaces (Open DMX style): no identity protocol, host-timed DMX.

    An Open DMX descriptor is recognised automatically. A generic FTDI adapter is
    offered the raw driver only after an operator probe found no widget protocol,
    because an FTDI chip alone does not prove a DMX line is attached.
    """
    name = "Raw FTDI"
    hints = ("OPEN DMX",)
    queryable = False

    def heartbeat(self, port):
        return bool(getattr(port, "is_open", True))

    def match(self, device):
        if any(hint in descriptor(device) for hint in self.hints):
            return AUTO
        return MANUAL if device.vid == FTDI_VID or "DMX" in descriptor(device) else None

    def describe(self, device, identity):
        from hardware_drivers import OpenDmxDriver
        drivers = [OpenDmxDriver.protocol] if device.usb_serial else []
        text = descriptor(device)
        if "OPEN DMX" in text:
            return "ENTTEC", "Open DMX USB", drivers, "Not supported", "Raw FTDI interfaces have no RDM support"
        return (device.usb_manufacturer or "FTDI", (device.usb_product or "USB serial interface") + " (raw FTDI)",
                drivers, "Not supported", "Raw FTDI interfaces have no RDM support")


# Probe order: the most specific protocol first.
FAMILIES = (DmxkingFamily(), WidgetProFamily(), RawFtdiFamily())


def matching_families(device):
    """[(family, mode)] for families that may own this device, most specific first."""
    return [(family, mode) for family in FAMILIES if (mode := family.match(device))]


def family_named(name):
    return next((family for family in FAMILIES if family.name == name), None)


class WidgetRdmController:
    """Physical RDM discovery through a Widget Pro RDM controller (firmware 2.4).

    Uses the existing guarded exchange, which only sends discovery and GET
    requests, and the shared RdmDiscovery algorithm. No SET commands, no DMX levels.
    """

    def __init__(self, port, timeout=.12):
        from enttec_rdm import EnttecRdm
        drain(port)  # drop any stale heartbeat bytes before the RDM exchange
        reader = object.__new__(EnttecRdm)
        reader._initialize(port, timeout)
        for attempt in range(3):
            # Just after the port opens the widget can miss its first query (seen on macOS).
            try:
                hardware = reader.probe()
                break
            except TimeoutError:
                if attempt == 2:
                    raise
                drain(port)
                reader.buffer.clear()
        if not hardware["rdm_controller"]:
            raise PermissionError("The interface did not report an RDM controller firmware")
        self.reader = reader
        self.controller_uid = reader.controller_uid

    def inspect(self, uid):
        """Read-only: what the fixture reports about its channels (rdm_fixture_info)."""
        from rdm_discovery import RdmDiscovery
        from rdm_fixture_info import inspect_fixture
        client = RdmDiscovery(self.controller_uid, self.reader.exchange)
        return inspect_fixture(client, uid, client.device_info(uid))

    def discover(self, limit=128):
        from rdm_discovery import RdmDiscovery
        client = RdmDiscovery(self.controller_uid, self.reader.exchange)
        responders = []
        uids = client.discover_uids(limit=limit, max_queries=4096)
        stats = self.reader.stats
        self.summary = (f"{client.passes} pass{'es' if client.passes != 1 else ''} · "
                        f"{stats['branch_requests']} branch queries, {stats['collisions'] + client.collisions} "
                        f"collisions, {stats['silent']} silent")
        if client.silent_retries:
            self.summary += (f" · line silent at first, un-muted and repeated {client.silent_retries} "
                             f"time{'s' if client.silent_retries != 1 else ''}")
        if client.unresolved:
            self.summary += f" · {len(client.unresolved)} UID(s) answered unreadably"
        if client.interrupted:
            self.summary += f" · stopped early ({client.interrupted}); fixtures found so far are kept"
        self.stats = dict(stats, passes=client.passes, silent_retries=client.silent_retries, unresolved=[f"{u:012X}" for u in client.unresolved])
        for uid in uids:
            try:
                info = client.device_info(uid)
                responders.append({"uid": f"{uid >> 32:04X}:{uid & 0xFFFFFFFF:08X}",
                                   "manufacturer": info.get("manufacturer") or f"ESTA {info['manufacturer_id']:04X}",
                                   "model": info.get("model") or f"Model {info['model_id']:04X}",
                                   "address": info["address"], "footprint": info["footprint"],
                                   "personality": f"{info['personality']}/{info['personality_count']}",
                                   "software": info.get("firmware_label", ""),
                                   # Raw RDM identity for profile matching and patch import.
                                   "uid_value": uid, "manufacturer_id": info["manufacturer_id"],
                                   "model_id": info["model_id"], "personality_index": info["personality"],
                                   "personality_count": info["personality_count"]})
            except (TimeoutError, ValueError) as exc:
                responders.append({"uid": f"{uid >> 32:04X}:{uid & 0xFFFFFFFF:08X}", "manufacturer": "",
                                   "model": f"No device info ({exc})", "address": None, "footprint": None,
                                   "personality": "", "software": ""})
        return responders
