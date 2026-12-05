"""Driver registry for documented USB output protocols.

Drivers validate a route before arming and return an opened writer plus its
owned handle. Network routes use the existing shared datagram transport.
"""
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


USB_DRIVERS = {driver.protocol: driver for driver in (EnttecUsbProDriver, DmxkingMicroDriver)}
