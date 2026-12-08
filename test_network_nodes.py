import struct
import tempfile
import unittest
from pathlib import Path

from network_nodes import NetworkNode, artpoll_packet, discover_artnet, parse_artpoll_reply, unicast_host
from usb_dmx import AssignmentStore, HardwareManager


def reply(ip=(10, 0, 0, 5), net=0, sub=0, swout=(0, 1), output=True, name=b"Stage Node A"):
    data = bytearray(239)
    data[0:8] = b"Art-Net\0"
    struct.pack_into("<H", data, 8, 0x2100)
    data[10:14] = bytes(ip)
    data[18], data[19] = net, sub
    data[20], data[21] = 0x12, 0x34
    data[26:26 + len(name)] = name
    data[44:44 + 14] = b"Stage Node A 4"
    struct.pack_into(">H", data, 172, len(swout))
    for index, value in enumerate(swout):
        data[174 + index] = 0x80 if output else 0x40
        data[190 + index] = value
    return bytes(data)


class FakeSocket:
    def __init__(self, replies, busy=False):
        self.replies, self.busy, self.sent, self.bound, self.closed = list(replies), busy, [], None, False

    def setsockopt(self, *args):
        pass

    def bind(self, address):
        if self.busy and address[1] == 6454:
            raise OSError("in use")
        self.bound = address

    def settimeout(self, value):
        pass

    def sendto(self, data, address):
        self.sent.append((data, address))

    def recvfrom(self, size):
        if self.replies:
            return self.replies.pop(0), ("10.0.0.5", 6454)
        raise TimeoutError

    def close(self):
        self.closed = True


class ArtPollTests(unittest.TestCase):
    def test_poll_packet(self):
        packet = artpoll_packet()
        self.assertEqual(packet[:8], b"Art-Net\0")
        self.assertEqual(struct.unpack_from("<H", packet, 8)[0], 0x2000)
        self.assertEqual(len(packet), 14)

    def test_reply_maps_port_addresses_to_app_universes(self):
        node = parse_artpoll_reply(reply(net=0, sub=1, swout=(0, 3)))
        self.assertEqual((node.host, node.name, node.oem), ("10.0.0.5", "Stage Node A", "1234"))
        self.assertEqual(node.universes, (17, 20))     # port-address 16 and 19 -> app universes 17 and 20

    def test_input_only_ports_and_other_packets_are_ignored(self):
        self.assertEqual(parse_artpoll_reply(reply(output=False)).universes, ())
        self.assertIsNone(parse_artpoll_reply(b"Art-Net\0" + bytes(300)))
        self.assertIsNone(parse_artpoll_reply(reply(ip=(0, 0, 0, 0))))

    def test_discovery_collects_unique_nodes(self):
        sock = FakeSocket([reply(), reply(), reply(ip=(10, 0, 0, 9))])
        ticks = iter(range(100))
        nodes, note = discover_artnet(timeout=5, sock_factory=lambda: sock, clock=lambda: next(ticks))
        self.assertEqual([n.host for n in nodes], ["10.0.0.5", "10.0.0.9"])
        self.assertEqual(sock.sent[0][1], ("255.255.255.255", 6454))
        self.assertTrue(sock.closed)
        self.assertEqual(note, "")

    def test_busy_port_is_reported(self):
        sock = FakeSocket([], busy=True)
        ticks = iter(range(100))
        _nodes, note = discover_artnet(timeout=2, sock_factory=lambda: sock, clock=lambda: next(ticks))
        self.assertIn("in use", note)

    def test_unicast_validation(self):
        self.assertEqual(unicast_host(" 192.168.1.20 "), "192.168.1.20")
        for bad in ("255.255.255.255", "239.255.0.1", "0.0.0.0", "127.0.0.1", "node.local"):
            with self.assertRaises(ValueError):
                unicast_host(bad)


class ManagerNetworkTests(unittest.TestCase):
    def setUp(self):
        self.store = AssignmentStore(Path(tempfile.mkdtemp()) / "usb-dmx.json")
        self.manager = HardwareManager(lister=lambda: [], opener=None, store=self.store)

    def test_discovered_and_manual_nodes_become_routes_and_persist(self):
        self.manager.discover_network(lambda: ([parse_artpoll_reply(reply())], ""))
        artnet = "net:Art-Net:10.0.0.5"
        sacn = self.manager.add_network_node("sACN", "10.0.0.20")
        self.manager.assign(artnet, 1)
        self.manager.assign(artnet, 2)
        self.manager.assign(sacn, 3)
        routes, problems = self.manager.routes()
        self.assertEqual(routes, {"1": {"protocol": "Art-Net", "host": "10.0.0.5"},
                                  "2": {"protocol": "Art-Net", "host": "10.0.0.5"},
                                  "3": {"protocol": "sACN", "host": "10.0.0.20"}})
        self.assertEqual(problems, {})
        self.assertEqual(self.manager.universes_of(artnet), [1, 2])
        reloaded = HardwareManager(lister=lambda: [], opener=None, store=self.store)
        self.assertEqual(reloaded.routes()[0], routes)

    def test_rules(self):
        with self.assertRaises(ValueError):
            self.manager.add_network_node("sACN", "239.255.0.1")
        with self.assertRaises(ValueError):
            self.manager.add_network_node("DMX-512", "10.0.0.2")
        with self.assertRaises(ValueError):
            self.manager.assign("net:Art-Net:10.9.9.9", 1)
        key = self.manager.add_network_node("Art-Net", "10.0.0.7")
        self.manager.assign(key, 4)
        other = self.manager.add_network_node("sACN", "10.0.0.8")
        with self.assertRaises(ValueError):
            self.manager.assign(other, 4)

    def test_report_records_detection_and_routes(self):
        import json
        key = self.manager.add_network_node("sACN", "10.0.0.20")
        self.manager.assign(key, 2)
        report = json.loads(json.dumps(self.manager.report()))
        self.assertEqual(report["routes"], {"2": {"protocol": "sACN", "host": "10.0.0.20"}})
        self.assertEqual(report["network_nodes"][0]["host"], "10.0.0.20")
        self.assertIn("Physical acceptance results", report["note"])

    def test_discovery_failure_is_reported(self):
        def broken():
            raise OSError("network unreachable")
        self.manager.discover_network(broken)
        self.assertIn("network unreachable", self.manager.network_snapshot()[1])


if __name__ == "__main__":
    unittest.main()
