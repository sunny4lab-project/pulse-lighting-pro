"""Phase 7 network lines: sACN multicast, the interface a line leaves by, source priority, faults and figures.

Everything stays in this computer: 127.0.0.1 and multicast on the loopback interface with a reach of 0 hops."""
import socket
import struct
import time
import unittest
import unittest.mock

import mock_ports
import network_interfaces
import network_lines
import network_route as nr
from network_nodes import SACN_DISCOVERY_GROUP, NetworkNode, parse_sacn_discovery

LOOP = next((one for one in network_interfaces.interfaces() if one.loopback), None)
CID = bytes(range(16))


def listener(universes, extra=()):
    """A receiver that joined the groups of these universes, as a node does."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)     # tests read after sending: Windows' own 64 KB lost packets
    sock.bind(("", 5568))
    sock.settimeout(.5)
    for group in [*(nr.group(u) for u in universes), *extra]:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(group) + socket.inet_aton("127.0.0.1"))
    return sock


def heard(sock):
    """{universe: [(priority, sequence, options, first slots)]}"""
    result = {}
    while True:
        try:
            data = sock.recvfrom(1500)[0]
        except TimeoutError:
            return result
        if data[18:22] == b"\0\0\0\4":
            result.setdefault(struct.unpack_from(">H", data, 113)[0], []).append((data[108], data[111], data[112], bytes(data[126:129])))
        else:
            result.setdefault("discovery", []).append(parse_sacn_discovery(data, ("127.0.0.1", 5568)))


class RouteText(unittest.TestCase):
    def test_a_route_reads_back_exactly_and_old_ones_are_unchanged(self):
        self.assertEqual(NetworkNode("Art-Net", "10.0.0.5").key, "net:Art-Net:10.0.0.5")
        self.assertEqual(nr.parse("net:sACN:10.0.0.5"), {"protocol": "sACN", "host": "10.0.0.5"})
        for route in ({"protocol": "sACN", "host": "multicast", "via": "en5"}, {"protocol": "sACN", "host": "10.0.0.5", "via": "eth0.7", "priority": 150},
                      {"protocol": "Art-Net", "host": "10.0.0.5", "via": "{4D36E972-E325-11CE-BFC1-08002BE10318}"}):
            nr.check(route)
            self.assertEqual(nr.parse(nr.key(**route)), route)

    def test_what_may_never_be_sent_to_is_refused(self):
        for route in ({"protocol": "Art-Net", "host": "multicast", "via": "en5"}, {"protocol": "sACN", "host": "multicast"}, {"protocol": "sACN", "host": "239.255.0.1"},
                      {"protocol": "Art-Net", "host": "255.255.255.255"}, {"protocol": "Art-Net", "host": "0.0.0.0"}, {"protocol": "sACN", "host": "10.0.0.5", "priority": 201},
                      {"protocol": "sACN", "host": "10.0.0.5", "priority": True}, {"protocol": "Art-Net", "host": "10.0.0.5", "priority": 100},
                      {"protocol": "sACN", "host": "10.0.0.5", "via": "en5 #9"}, {"protocol": "KiNET", "host": "10.0.0.5"}):
            with self.subTest(route=route), self.assertRaises(ValueError):
                nr.check(route)

    def test_every_universe_has_the_group_of_the_standard(self):
        self.assertEqual([nr.group(u) for u in (1, 255, 256, 63999)], ["239.255.0.1", "239.255.0.255", "239.255.1.0", "239.255.249.255"])
        self.assertRaises(ValueError, nr.group, 64000)

    def test_this_computer_names_its_interfaces(self):
        self.assertIsNotNone(LOOP)
        self.assertEqual(network_interfaces.find(LOOP.id), LOOP)
        self.assertIsNone(network_interfaces.find("no-such-interface"))
        self.assertRaises(OSError, network_interfaces.need, "no-such-interface")


class Lines(unittest.TestCase):
    def setUp(self):
        mock_ports.hold(self)

    def line(self, universes, **route):
        line = network_lines.NetworkLine({"protocol": "sACN", "host": "multicast", "via": LOOP.id, **route}, universes, CID)
        self.addCleanup(line.close)
        return line

    def test_multicast_reaches_each_universe_in_its_own_group_with_its_priority(self):
        ears = listener((7, 300), (SACN_DISCOVERY_GROUP,))
        self.addCleanup(ears.close)
        line = self.line((7, 300, 301), priority=150)                 # nobody listens to 301
        line.send({u: bytes([u % 256]) * 512 for u in (7, 300, 301)})
        line.send({u: bytes(512) for u in (7, 300, 301)})
        got = heard(ears)
        self.assertEqual(got[7], [(150, 1, 0, b"\7\7\7"), (150, 2, 0, b"\0\0\0")])
        self.assertEqual([first for *_x, first in got[300]], [b"\x2c\x2c\x2c", b"\0\0\0"])
        self.assertNotIn(301, got)
        self.assertEqual(got["discovery"], [(CID.hex(), "Pulse Lighting Pro", (7, 300, 301))])            # once, not with every frame
        self.assertEqual((line.packets, line.octets), (7, 6 * 638 + 126))

    def test_the_end_is_said_so_that_a_backup_takes_over(self):
        ears = listener((9,))
        self.addCleanup(ears.close)
        line = self.line((9,))
        line.finish()                                                  # nothing was sent: nothing to end
        line.send({9: bytes(512)})
        line.finish()
        self.assertEqual([(options, sequence) for _p, sequence, options, _f in heard(ears)[9]], [(0, 1), (0x40, 2), (0x40, 3), (0x40, 4)])

    def test_unicast_by_a_named_interface(self):
        ears = listener(())
        self.addCleanup(ears.close)
        line = self.line((3,), host="127.0.0.1")
        self.assertEqual(line.sock.getsockname()[0], "127.0.0.1")
        line.send({3: b"\5" * 512})
        self.assertEqual(heard(ears), {3: [(100, 1, 0, b"\5\5\5")]})

    def test_a_lost_interface_is_noticed_even_when_the_system_goes_on_accepting(self):
        line = self.line((3,))
        self.assertEqual(line.still_there(), "")
        with unittest.mock.patch.object(network_interfaces, "find", return_value=None):
            self.assertIn("is away", line.still_there())
            self.assertRaises(OSError, line.open)
            self.assertRaises(OSError, line.send, {3: bytes(512)})
        line.open()
        line.send({3: bytes(512)})
        with unittest.mock.patch.object(network_interfaces, "find", return_value=network_interfaces.Interface(LOOP.id, "127.0.0.9")):
            self.assertIn("new address", line.still_there())


class Together(unittest.TestCase):
    """USB, unicast and multicast at the same time, each by itself."""

    def setUp(self):
        mock_ports.hold(self)
        from patch_engine import Fixture
        from production_preview import OutputPlan, PatchEntry
        from output_transport import UsbOutput
        self.usb = usb = type("Port", (), {"packets": [], "away": False, "close": lambda s: None})()
        usb.packets = []

        def write(data):
            if usb.away:
                raise OSError("USB device removed")
            usb.packets.append(bytes(data))
            return len(data)
        usb.write = write
        self.plan = OutputPlan([PatchEntry(f"L{u}", u, 1, "Test", {"model": "One", "manufacturer": "Test", "footprint": 1, "channels": {"Dimmer": 1}}, (0,), {}, {})
                                for u in (1, 2, 3, 4)])
        self.routes = {"1": {"protocol": "ENTTEC", "port": "x", "case_serial": "1", "firmware": "2.4"}, "2": {"protocol": "Art-Net", "host": "127.0.0.1"},
                       "3": {"protocol": "sACN", "host": "multicast", "via": LOOP.id}, "4": {"protocol": "sACN", "host": "multicast", "via": LOOP.id, "priority": 50}}
        patcher = unittest.mock.patch("hardware_drivers.EnttecUsbProDriver.open", lambda route, universe: (UsbOutput(usb, universe), usb))
        patcher.start()
        self.addCleanup(patcher.stop)

    def output(self, **options):
        from installation_output import InstallationOutput
        out = InstallationOutput(type("Plan", (), {"plan": self.plan, "routes": self.routes})(), **{"independent": True, **options})
        self.addCleanup(out.close)
        return out

    def test_each_way_out_is_a_line_with_its_own_figures(self):
        ears = listener((3, 4))
        self.addCleanup(ears.close)
        out = self.output()
        lit = {u: bytes([200]) + bytes(511) for u in (1, 2, 3, 4)}
        began, sent = time.monotonic(), 0
        while time.monotonic() - began < 1.3:
            out._emit(lit)
            sent += 1
            time.sleep(.02)
        pace = sent / (time.monotonic() - began)               # what this computer managed, however slow it is
        rows = {r["universes"]: r for r in out.reports()}
        self.assertEqual(list(rows), [(1,), (2,), (3,), (4,)])
        for universe, octets in ((1, 518), (2, 530), (3, 638), (4, 638)):
            row = rows[universe,]
            self.assertEqual((row["state"], row["errors"], row["waited"]), ("Sending", 0, 0))
            self.assertAlmostEqual(row["frames_a_second"], pace, delta=pace * .35)
            self.assertAlmostEqual(row["kilobits_a_second"], row["frames_a_second"] * octets * 8 / 1000, delta=octets * 8 / 1000 * 2 + 1)
        self.assertIn("multicast", rows[3,]["title"])
        self.assertIn("priority 50", rows[4,]["title"])
        got = heard(ears)
        self.assertEqual(({p for p, *_r in got[3]}, {p for p, *_r in got[4]}), ({100}, {50}))
        self.assertEqual(len(got[3]), rows[3,]["frames"])

    def test_an_interface_that_goes_takes_only_its_own_line_and_returns_dark(self):
        out = self.output()
        lit, home = {u: bytes([200]) + bytes(511) for u in (1, 2, 3, 4)}, self.plan.safe_frames()
        out._emit(lit)
        real = network_interfaces.find
        with unittest.mock.patch.object(network_interfaces, "find", return_value=None):
            out.look_at_interfaces()
            self.assertEqual([l.universes for l in out.lost_lines()], [(3,), (4,)])
            out._emit(lit)
            self.assertEqual(sorted(out.last_written_frames), [1, 2])
            self.assertRaises(OSError, out.bring_back, out.lost_lines()[0], self.routes["3"])
        self.assertIs(network_interfaces.find, real)
        for line in out.lost_lines():
            out.bring_back(line, self.routes[str(line.universes[0])])
        out._emit(lit)
        self.assertEqual({u: f[0] for u, f in out.last_written_frames.items()}, {1: 200, 2: 200, 3: home[3][0], 4: home[4][0]})
        out.release_lines()
        out._emit(lit)
        self.assertEqual({f[0] for f in out.last_written_frames.values()}, {200})

    def test_an_interface_that_is_away_at_the_start_joins_later(self):
        real = network_interfaces.find
        with unittest.mock.patch.object(network_interfaces, "find", return_value=None):
            out = self.output()
            self.assertEqual([l.universes for l in out.lost_lines()], [(3,), (4,)])
            with self.assertRaises(OSError):                          # the old rule: all or nothing
                self.output(independent=False)
        network_interfaces.find = real
        line = out.lost_lines()[0]
        out.bring_back(line, self.routes["3"])
        out._emit(self.plan.safe_frames())
        self.assertEqual((line.report()["state"], line.returns), ("Held dark", 1))

    def test_the_old_rule_stops_everything(self):
        out = self.output(independent=False)
        with unittest.mock.patch.object(network_interfaces, "find", return_value=None):
            self.assertRaises(OSError, out.look_at_interfaces)

    def test_blackout_and_the_end_reach_the_multicast_line(self):
        ears = listener((3,))
        self.addCleanup(ears.close)
        out = self.output(watchdog=2.0)
        out.arm(confirm_simulated=True)
        out.release_blackout(confirm_simulated=True)
        out.submit_frames({u: bytes([200]) + bytes(511) for u in (1, 2, 3, 4)})
        time.sleep(.2)
        out.blackout()
        time.sleep(.1)
        out.close()
        got = heard(ears)[3]
        self.assertIn(b"\xc8\0\0", [f for *_x, f in got])
        self.assertEqual([(o, f) for _p, _s, o, f in got[-3:]], [(0x40, b"\0\0\0")] * 3)
        self.assertEqual([s for _p, s, *_x in got], list(range(1, len(got) + 1)))


class Manager(unittest.TestCase):
    def manager(self, saved=None):
        from usb_dmx import HardwareManager
        store = type("Store", (), {"kept": saved or {}, "load": lambda s: s.kept, "save": lambda s, a: setattr(s, "kept", a)})()
        manager = HardwareManager(store=store)
        self.addCleanup(manager.close)
        return manager, store

    def test_a_multicast_receiver_is_kept_and_its_missing_interface_is_said(self):
        manager, store = self.manager()
        key = manager.add_network_node("sACN", "multicast", via=LOOP.id, priority="120")
        manager.assign_many(key, [5, 6])
        self.assertRaises(ValueError, manager.add_network_node, "sACN", "multicast")
        self.assertRaises(ValueError, manager.add_network_node, "Art-Net", "multicast", via=LOOP.id)
        again, _store = self.manager(store.kept)
        route = {"protocol": "sACN", "host": "multicast", "via": LOOP.id, "priority": 120}
        self.assertEqual(again.routes(), ({"5": route, "6": route}, {}))
        with unittest.mock.patch.object(network_interfaces, "find", return_value=None):
            routes, problems = again.routes()
        self.assertEqual((routes, sorted(problems)), ({}, [5, 6]))
        self.assertIn(LOOP.id, problems[5])

    def test_a_receiver_written_by_a_later_version_is_kept_not_guessed(self):
        record = {"key": "net:sACN:10.0.0.5@en5#900", "driver": "sACN"}
        manager, _store = self.manager({4: record})
        routes, problems = manager.routes()
        self.assertEqual((routes, list(problems)), ({}, [4]))
        self.assertEqual(manager.assignments[4].key, record["key"])


if __name__ == "__main__":
    unittest.main()
