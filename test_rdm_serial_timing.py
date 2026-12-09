"""Regression: physical RDM discovery through a port with real serial read timing.

A pyserial port waits for its full read timeout when fewer bytes than requested
are available. The RDM reader used to request 128 bytes, receive the reply only
when its own deadline had passed, and then give up without parsing it
("No ENTTEC widget reply for label 3"). The instant simulated widget hid this.
"""
import time
import unittest

from enttec_rdm import SimulatedWidget
from rdm_discovery import SimulatedRdmBus
from usb_dmx_families import WidgetRdmController

RESPONSE = {"model_id": 1, "footprint": 16, "manufacturer": "Pulse simulation", "model": "Demo head",
            "firmware_label": "Sim 1.0", "personality": 1, "personality_count": 2,
            "supported_parameters": [0x00E0], "personality_names": {1: "16-channel"},
            "sensors": [], "sensor_definitions": {}}


class SerialTimedPort:
    """SimulatedWidget behind pyserial read semantics (timeout equals the RDM deadline)."""

    def __init__(self, widget, *, timeout=.12, reports_waiting=True):
        self.widget, self.timeout, self.reports_waiting = widget, timeout, reports_waiting
        self.reads = 0

    def write(self, message):
        return self.widget.write(message)

    @property
    def in_waiting(self):
        if not self.reports_waiting:
            raise AttributeError("in_waiting")
        return len(self.widget.received)

    def read(self, count):
        self.reads += 1
        if len(self.widget.received) < count:
            time.sleep(self.timeout)  # pyserial blocks for the whole timeout on a short read
        available = bytes(self.widget.received[:count])
        del self.widget.received[:len(available)]
        return available

    def reset_input_buffer(self):
        self.widget.received.clear()


class RdmSerialTimingTests(unittest.TestCase):
    def _port(self, fixtures, **options):
        return SerialTimedPort(SimulatedWidget(SimulatedRdmBus(fixtures)), **options)

    def test_probe_succeeds_with_real_serial_read_timing(self):
        for reports_waiting in (True, False):
            with self.subTest(reports_waiting=reports_waiting):
                port = self._port({}, reports_waiting=reports_waiting)
                started = time.monotonic()
                controller = WidgetRdmController(port)
                self.assertEqual(controller.controller_uid, 0x454E12345678)
                self.assertLess(time.monotonic() - started, .1, "replies must not wait out the read timeout")

    def test_stale_heartbeat_bytes_are_dropped_before_the_exchange(self):
        port = self._port({})
        port.widget.received.extend(b"\x7e\x03\x05\x00garbage-without-end")
        self.assertEqual(WidgetRdmController(port).controller_uid, 0x454E12345678)

    def test_discovery_finds_responders_through_timed_port(self):
        fixtures = {0x123400000001: dict(RESPONSE, address=1), 0x123400000002: dict(RESPONSE, address=17)}
        responders = WidgetRdmController(self._port(fixtures)).discover()
        self.assertEqual([r["uid"] for r in responders], ["1234:00000001", "1234:00000002"])
        self.assertEqual([r["address"] for r in responders], [1, 17])
        # Raw identity used by the patch import; the display fields are unchanged.
        self.assertEqual((responders[0]["manufacturer_id"], responders[0]["model_id"],
                          responders[0]["personality_index"], responders[0]["personality_count"]), (0x1234, 1, 1, 2))
        self.assertEqual(responders[0]["personality"], "1/2")

    def test_silent_line_reports_no_devices_within_budget(self):
        started = time.monotonic()
        self.assertEqual(WidgetRdmController(self._port({})).discover(), [])
        self.assertLess(time.monotonic() - started, 5)


if __name__ == "__main__":
    unittest.main()
