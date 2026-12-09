"""RDM discovery on an imperfect physical line (collisions, widget errors, lost replies).

Found on 2026-12-08 with eight RDM fixtures on an ENTTEC DMX USB Pro: repeat scans
found 8, then 0, then 6. A collided discovery reply from real fixtures is usually
garbage rather than the neat collision pattern of the simulated bus, and the widget
may flag it as corrupted. Both used to be read as silence (or abort the scan), which
skips every fixture in that branch.
"""
import random
import unittest

from enttec_rdm import EnttecRdm, SimulatedWidget
from rdm_discovery import BROADCAST, RdmDiscovery, SimulatedRdmBus

RESPONSE = {"model_id": 0x42, "footprint": 19, "manufacturer": "Test", "model": "Wash", "firmware_label": "1",
            "personality": 1, "personality_count": 2, "supported_parameters": [0x00E0],
            "personality_names": {1: "19ch"}, "sensors": [], "sensor_definitions": {}}
# The eight UIDs recorded from the physical rig (HARDWARE_VERIFICATION.md).
RIG = [0x009BD8BC419F, 0x009BB43C2796, 0x009B6DBA5CCB, 0x009BB69C457B,
       0x009B1EADFCD4, 0x009BE1547966, 0x009B2AA32BA9, 0x009B0AFE8196]


class RealLineBus(SimulatedRdmBus):
    """Collisions return line garbage; optionally some replies are lost."""

    def __init__(self, fixtures, *, garbage=True, lose_every=0, seed=7):
        super().__init__(fixtures)
        self.garbage, self.lose_every = garbage, lose_every
        self.random = random.Random(seed)
        self.count = 0

    def exchange(self, packet):
        reply = super().exchange(packet)
        discovery = packet[20] == 0x10 and int.from_bytes(packet[21:23], "big") == 1
        if discovery and reply == b"\xfe\xaa" and self.garbage:
            return bytes(self.random.randrange(256) for _ in range(self.random.randrange(1, 24)))
        if discovery and reply is not None and self.lose_every:
            self.count += 1
            if self.count % self.lose_every == 0:
                return None
        return reply


class FlaggingWidget(SimulatedWidget):
    """Reports a receive error on collided discovery replies, as a real widget may."""

    def write(self, message):
        label, payload = message[1], message[4:-1]
        if label == 11:
            response = self.bus.exchange(payload)
            if response is not None:
                from enttec_rdm import widget_packet
                status = 0 if response.startswith(b"\xfe" * 7) else 1
                self.received.extend(widget_packet(5, bytes([status]) + response))
            return len(message)
        return super().write(message)


def scan(bus, widget_class=SimulatedWidget):
    reader = object.__new__(EnttecRdm)           # as WidgetRdmController builds its reader
    reader._initialize(widget_class(bus), .12)
    reader.probe()
    client = RdmDiscovery(reader.controller_uid, reader.exchange)
    return client.discover_uids(limit=128, max_queries=4096), client, reader


class LatePort:
    """A serial port whose RDM replies arrive `delay` seconds after the request (USB latency)."""

    def __init__(self, widget, delay):
        import time
        self.widget, self.delay, self.time = widget, delay, time
        self.pending = []                                   # (release time, bytes)

    def write(self, data):
        before = len(self.widget.received)
        written = self.widget.write(data)
        reply = bytes(self.widget.received[before:])
        del self.widget.received[before:]
        if reply:
            self.pending.append((self.time.monotonic() + (self.delay if data[1] in (7, 11) else 0), reply))
        return written

    def _ready(self):
        now = self.time.monotonic()
        ready = b"".join(chunk for due, chunk in self.pending if due <= now)
        self.pending = [(due, chunk) for due, chunk in self.pending if due > now]
        return ready

    @property
    def in_waiting(self):
        self.buffered = getattr(self, "buffered", b"") + self._ready()
        return len(self.buffered)

    def read(self, count):
        deadline = self.time.monotonic() + .12             # the serial read timeout
        while True:
            self.buffered = getattr(self, "buffered", b"") + self._ready()
            if self.buffered or self.time.monotonic() >= deadline:
                chunk, self.buffered = self.buffered[:count], self.buffered[count:]
                return chunk
            self.time.sleep(.002)

    def reset_input_buffer(self):
        self.buffered = b""
        now = self.time.monotonic()
        self.pending = [(due, chunk) for due, chunk in self.pending if due > now]


def scan_late(bus, delay):
    reader = object.__new__(EnttecRdm)
    reader._initialize(LatePort(SimulatedWidget(bus), delay), .12)
    reader.probe()
    client = RdmDiscovery(reader.controller_uid, reader.exchange)
    return client.discover_uids(limit=128, max_queries=4096), client, reader


def fixtures():
    return {uid: dict(RESPONSE, address=1 + 19 * index) for index, uid in enumerate(RIG)}


class LineTests(unittest.TestCase):
    def test_garbled_collisions_still_find_every_fixture(self):
        found, client, reader = scan(RealLineBus(fixtures()))
        self.assertEqual(found, sorted(RIG))
        self.assertGreater(reader.stats["answered"], 0)

    def test_collisions_flagged_by_the_widget_are_split_not_fatal(self):
        found, _client, reader = scan(RealLineBus(fixtures(), garbage=False), FlaggingWidget)
        self.assertEqual(found, sorted(RIG))
        self.assertGreater(reader.stats["widget_errors"], 0)

    def test_lost_replies_are_recovered_by_another_pass(self):
        for lose_every in (3, 5, 7):
            with self.subTest(lose_every=lose_every):
                found, client, _reader = scan(RealLineBus(fixtures(), lose_every=lose_every))
                self.assertEqual(found, sorted(RIG))

    def test_a_pass_that_heard_fixtures_but_found_none_is_repeated(self):
        """Physical 22:42: whole range answered (collision), both halves silent -> 0 found, 1 pass."""
        class LostHalves(RealLineBus):
            def exchange(self, packet):
                discovery = packet[20] == 0x10 and int.from_bytes(packet[21:23], "big") == 1
                if discovery:
                    self.count += 1
                    if self.count in (2, 3):              # the replies to both halves are lost once
                        super().exchange(packet)
                        return None
                return super().exchange(packet)

        found, client, reader = scan(LostHalves(fixtures()))
        self.assertEqual(found, sorted(RIG))
        self.assertGreaterEqual(client.passes, 2)

    def test_replies_arriving_late_are_still_heard(self):
        """Physical 22:42: replies came after a 60 ms window. 120 ms (PR #15) found all eight."""
        import enttec_rdm
        self.assertGreaterEqual(enttec_rdm.DISCOVERY_REPLY_SECONDS, .1)
        found, client, reader = scan_late(RealLineBus(fixtures()), delay=.08)
        self.assertEqual(found, sorted(RIG))

    def test_repeated_scans_find_all_eight_every_time(self):
        for seed in range(10):
            with self.subTest(seed=seed):
                bus = RealLineBus(fixtures(), lose_every=4 + seed % 3, seed=seed)
                found, _client, _reader = scan(bus)
                self.assertEqual(found, sorted(RIG))
                self.assertEqual(bus.muted, set())            # everyone unmuted for the next scan

    def test_an_interrupted_scan_keeps_what_it_found(self):
        bus = RealLineBus(fixtures(), garbage=False)
        reader = object.__new__(EnttecRdm)
        reader._initialize(SimulatedWidget(bus), .12)
        reader.probe()
        calls = [0]
        real = reader.exchange

        def flaky(packet):
            calls[0] += 1
            if calls[0] == 40:
                raise OSError("write timeout")
            return real(packet)

        client = RdmDiscovery(reader.controller_uid, flaky)
        found = client.discover_uids(limit=128, max_queries=4096)
        self.assertTrue(found and set(found) <= set(RIG))
        self.assertIn("write timeout", client.interrupted)

    def test_passes_stop_when_nothing_new_is_found(self):
        found, client, _reader = scan(SimulatedRdmBus(fixtures()))
        self.assertEqual(found, sorted(RIG))
        self.assertEqual(client.passes, 2)          # one pass finds all, the second confirms
        found, client, _reader = scan(SimulatedRdmBus({}))
        self.assertEqual((found, client.passes), ([], 1))

    def test_fixtures_are_unmuted_after_the_scan(self):
        bus = SimulatedRdmBus(fixtures())
        scan(bus)
        self.assertEqual(bus.muted, set())
        found, _client, _reader = scan(bus)         # a second scan still finds them all
        self.assertEqual(found, sorted(RIG))

    def test_silent_line_reports_silence(self):
        found, _client, reader = scan(SimulatedRdmBus({}))
        self.assertEqual(found, [])
        self.assertGreater(reader.stats["silent"], 0)
        self.assertEqual(reader.stats["answered"], 0)

    def test_controller_summary_for_the_operator(self):
        from usb_dmx_families import WidgetRdmController
        widget = SimulatedWidget(RealLineBus(fixtures()))
        controller = object.__new__(WidgetRdmController)
        reader = EnttecRdm(widget, simulated=True)
        reader.probe()
        controller.reader, controller.controller_uid = reader, reader.controller_uid
        responders = controller.discover()
        self.assertEqual(len(responders), 8)
        self.assertIn("collisions", controller.summary)
        self.assertEqual(controller.stats["passes"], 2)


if __name__ == "__main__":
    unittest.main()
