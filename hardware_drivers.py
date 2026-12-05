"""Driver registry for documented USB output protocols.

Drivers validate a route before arming and return an opened writer plus its
owned handle. Network routes use the existing shared datagram transport.
"""
from commissioning import _open_serial, _probe
from output_transport import UsbOutput


class EnttecUsbProDriver:
    protocol = "ENTTEC"

    @staticmethod
    def endpoint(route):
        required = ("port", "case_serial", "firmware")
        if any(not isinstance(route.get(key), str) or not route[key].strip() for key in required):
            raise ValueError("ENTTEC routes need a port, case serial and firmware")
        return route["port"].strip().casefold()

    @staticmethod
    def open(route, universe):
        port = _open_serial(route["port"].strip())
        try:
            firmware = _probe(port, 3, bytes(2), 5)
            serial = _probe(port, 10, b"", 4)[::-1].hex()
            if (serial != route["case_serial"] or firmware[1] not in (1, 2)
                    or f"{firmware[1]}.{firmware[0]}" != route["firmware"]):
                raise ValueError("ENTTEC identity or firmware differs from the reviewed installation")
            return UsbOutput(port, universe), port
        except BaseException:
            try:
                port.close()
            except OSError:
                pass
            raise


USB_DRIVERS = {driver.protocol: driver for driver in (EnttecUsbProDriver,)}
