"""Driver registry for documented USB output protocols.

Drivers validate a route before arming and return an opened writer plus its
owned handle. Network routes use the existing shared datagram transport.
Each driver also builds its route from a Hardware Manager device (route()), so
callers never need to know a protocol's fields.

Protocols:
- ENTTEC: DMX USB Pro widget API (label 6), firmware 1.x/2.x, and compatibles.
- ENTTEC DMX USB Pro Mk2 (port 1): the same documented label 6 on output port 1.
  The second port needs ENTTEC's private API key and is not supported.
- DMXking ultraDMX Micro: widget API with DMXking identity extensions.
- Open DMX (FTDI): host-timed DMX on raw FTDI interfaces (no identity protocol;
  the route is bound to the FTDI USB serial number).
"""
from capacity import valid_universe
from collections import deque
from threading import Lock
from time import monotonic, sleep

from commissioning import _open_serial, _probe
from output_transport import UsbOutput
from enttec_rdm import widget_packet


class EnttecUsbProDriver:
    protocol = "ENTTEC"

    @staticmethod
    def endpoint(route):
        required = ("port", "case_serial", "firmware")
        if any(not isinstance(route.get(key), str) or not route[key].strip() for key in required):
            raise ValueError("ENTTEC routes need a port, case serial and firmware")
        return route["port"].strip().casefold()

    @classmethod
    def open(cls, route, universe):
        port = _open_serial(route["port"].strip())
        try:
            cls.identify(port)
            firmware = _probe(port, 3, bytes(2), 5)
            serial = _probe(port, 10, b"", 4)[::-1].hex()
            if (serial != route["case_serial"] or not cls.firmware_supported(firmware[1])
                    or f"{firmware[1]}.{firmware[0]}" != route["firmware"]):
                raise ValueError(f"{cls.protocol} serial or firmware differs from the reviewed installation")
            return UsbOutput(port, universe), port
        except BaseException:
            try:
                port.close()
            except OSError:
                pass
            raise


    @staticmethod
    def identify(port):
        """Legacy ENTTEC widgets use the serial and firmware probes."""

    @staticmethod
    def firmware_supported(major):
        return major in (1, 2)

    @classmethod
    def route(cls, device):
        return {"protocol": cls.protocol, "port": device.port, "case_serial": device.case_serial,
                "firmware": device.firmware}


class DmxkingMicroDriver(EnttecUsbProDriver):
    protocol = "DMXking ultraDMX Micro"

    @staticmethod
    def identify(port):
        # Labels 77 and 78 return a two-byte ID plus up to 32 text bytes.
        for label, identity in ((77, 0x6A6B), (78, 3)):
            packet = widget_packet(label)
            if port.write(packet) != len(packet):
                raise OSError("Incomplete DMXking identity request")
            header = port.read(4)
            if len(header) != 4 or header[:2] != bytes((0x7E, label)):
                raise OSError("Invalid DMXking identity response")
            size = int.from_bytes(header[2:], "little")
            if not 2 <= size <= 34:
                raise OSError("Invalid DMXking identity length")
            data = port.read(size + 1)
            if len(data) != size + 1 or data[-1] != 0xE7:
                raise OSError("Incomplete DMXking identity response")
            if int.from_bytes(data[:2], "little") != identity:
                raise ValueError("Expected a DMXking ultraDMX Micro")

    @staticmethod
    def firmware_supported(major):
        return True


class EnttecProMk2Driver(EnttecUsbProDriver):
    """Output port 1 of a DMX USB Pro Mk2 through the documented widget label 6."""
    protocol = "ENTTEC DMX USB Pro Mk2 (port 1)"

    @staticmethod
    def firmware_supported(major):
        return major >= 3


class OpenDmxOutput:
    """Host-timed DMX frame on a raw FTDI line: break, mark after break, start code, slots."""
    BREAK_SECONDS = .001     # DMX needs >= 88 us; OS timers give about 1 ms, well inside the limit
    MAB_SECONDS = .0001

    def __init__(self, port, universe):
        if not valid_universe(universe):
            raise ValueError("Invalid universe")
        self.port, self.universe = port, universe
        self._lock = Lock()
        self._writes = deque(maxlen=32)
        self._packets = self._errors = 0
        self._slots = None
        self._error = None

    def send(self, frames):
        slots = frames[self.universe]
        if len(slots) != 512:
            raise ValueError("Expected 512 DMX slots")
        packet = b"\0" + bytes(slots)
        try:
            self.port.break_condition = True
            sleep(self.BREAK_SECONDS)
            self.port.break_condition = False
            sleep(self.MAB_SECONDS)
            if self.port.write(packet) != len(packet):
                raise OSError("Incomplete USB write")
        except Exception as exc:
            with self._lock:
                self._errors += 1
                self._error = str(exc)
            raise
        with self._lock:
            self._packets += 1
            self._writes.append(monotonic())
            self._slots = bytes(slots)

    def diagnostics(self):
        with self._lock:
            times = tuple(self._writes)
            span = times[-1] - times[0] if len(times) > 1 else 0
            return {"universe": self.universe, "packets_written": self._packets, "write_errors": self._errors,
                    "last_error": self._error, "host_write_hz": round((len(times) - 1) / span, 2) if span > 0 else None,
                    "last_slots": list(self._slots) if self._slots is not None else None}


class OpenDmxDriver:
    """Raw FTDI DMX (Open DMX style). Bound to the FTDI USB serial number."""
    protocol = "Open DMX (FTDI)"

    @staticmethod
    def endpoint(route):
        if any(not isinstance(route.get(key), str) or not route[key].strip() for key in ("port", "usb_serial")):
            raise ValueError("Open DMX routes need a port and the FTDI USB serial number")
        return route["port"].strip().casefold()

    @staticmethod
    def _usb_serial(port_name, lister=None):
        if lister is None:
            from serial.tools.list_ports import comports as lister
        for info in lister():
            if info.device == port_name:
                return info.serial_number or ""
        return None

    @classmethod
    def open(cls, route, universe, *, lister=None, opener=None):
        found = cls._usb_serial(route["port"].strip(), lister)
        if found is None:
            raise OSError(f"{route['port']} is not plugged in")
        if found != route["usb_serial"]:
            raise ValueError("Open DMX USB serial differs from the reviewed installation")
        if opener is None:
            import serial
            opener = lambda name: serial.Serial(name, 250000, bytesize=8, parity="N", stopbits=2,
                                                timeout=.1, write_timeout=.1)
        port = opener(route["port"].strip())
        try:
            return OpenDmxOutput(port, universe), port
        except BaseException:
            port.close()
            raise

    @classmethod
    def route(cls, device):
        return {"protocol": cls.protocol, "port": device.port, "usb_serial": device.usb_serial}


USB_DRIVERS = {driver.protocol: driver for driver in (EnttecUsbProDriver, EnttecProMk2Driver, DmxkingMicroDriver,
                                                      OpenDmxDriver)}
