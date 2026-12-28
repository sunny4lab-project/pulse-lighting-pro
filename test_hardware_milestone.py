"""Hardware and Diagnostics milestone: isolated protocol, routing and diagnostics tests.

Everything here runs on mock serial ports, fake sockets and plain data. Nothing is
sent to a physical interface; no RDM or DMX leaves the process."""
import socket
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import usb_dmx
from usb_dmx import IN_OUTPUT, UNSUPPORTED, AssignmentStore, HardwareManager
from usb_known_devices import UsbDevice, parse_ioreg, unsupported_match
from test_usb_dmx import FakeWidget, port_info


def manager_with(ports, widgets, *, usb=(), store=None, clock=None):
    opened = []

    def opener(name):
        opened.append(name)
        return widgets[name]
    manager = HardwareManager(lister=lambda: list(ports), opener=opener, store=store,
                              usb_lister=lambda: (list(usb), ""), **({"clock": clock} if clock else {}))
    manager.sleep = lambda _s: None
    manager.opened = opened
    return manager


class UnsupportedHardwareTests(unittest.TestCase):
    def test_known_unsupported_descriptors(self):
        self.assertEqual(unsupported_match(product="uDMX").name, "Anyma uDMX (and uDMX clones)")
        self.assertEqual(unsupported_match(product="USB-DMX512").name, "Eurolite USB-DMX512 (non-PRO)")
        self.assertIsNone(unsupported_match(product="USB-DMX512 PRO"))          # Widget Pro compatible
        self.assertIsNone(unsupported_match(manufacturer="ENTTEC", product="DMX USB PRO"))

    def test_unsupported_serial_and_usb_devices_are_listed_never_opened(self):
        ports = [port_info("COM7", manufacturer="FTDI", product="DMX4ALL USB-DMX", description="DMX4ALL", serial="D4A"),
                 port_info("COM3", serial="EN1")]
        usb = [UsbDevice("usb:1-4", 0x16C0, 0x05DC, "www.anyma.ch", "uDMX", "")]
        manager = manager_with(ports, {"COM3": FakeWidget(case_serial="11111111")}, usb=usb)
        manager.scan()
        _v, devices, _a, _e = manager.snapshot()
        unsupported = {d.model: d for d in devices if d.unsupported}
        self.assertEqual(set(unsupported), {"DMX4ALL interface", "Anyma uDMX (and uDMX clones)"})
        for device in unsupported.values():
            self.assertEqual(device.status, UNSUPPORTED)
            self.assertIn("no driver", device.status_detail.lower() + device.probe_note.lower())
            with self.assertRaisesRegex(ValueError, "not supported"):
                manager.assign(device.key, 5)
            manager.connect(device.key)
        self.assertEqual(manager.opened, ["COM3"])                 # only the supported interface was probed
        report = manager.report()
        self.assertTrue(any(i["communication"] == UNSUPPORTED for i in report["usb_interfaces"]))

    def test_widget_pro_compatible_eurolite_is_identified_not_unsupported(self):
        ports = [port_info("COM4", manufacturer="Eurolite", product="USB-DMX512 PRO", description="USB-DMX512 PRO")]
        manager = manager_with(ports, {"COM4": FakeWidget(case_serial="22222222", firmware=(1, 44))})
        manager.scan()
        device = manager.snapshot()[1][0]
        self.assertFalse(device.unsupported)
        self.assertTrue(device.identified)
        self.assertEqual(device.drivers, ("ENTTEC",))

    def test_unplugged_unsupported_device_disappears(self):
        usb = [UsbDevice("usb:1-4", 0x16C0, 0x05DC, "", "uDMX", "")]
        manager = manager_with([], {}, usb=usb)
        manager.scan()
        self.assertEqual(len(manager.devices), 1)
        manager._usb_seen = []
        manager._scans = 1                     # next scan does not relist plain USB devices
        manager.scan()
        self.assertEqual(manager.devices, {})

    def test_macos_ioreg_listing(self):
        text = '''+-o uDMX@14100000  <class IOUSBHostDevice>
    {
      "idProduct" = 1500
      "USB Product Name" = "uDMX"
      "idVendor" = 5824
      "locationID" = 336592896
    }
+-o Keyboard@14200000
    {
      "idProduct" = 591
      "idVendor" = 1452
    }'''
        devices = parse_ioreg(text)
        self.assertEqual([(d.vid, d.pid, d.product) for d in devices], [(0x16C0, 0x05DC, "uDMX"), (1452, 591, "")])


class MultiInterfaceTests(unittest.TestCase):
    def test_two_usb_interfaces_and_a_node_on_four_universes_survive_restart(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        store = AssignmentStore(Path(folder.name) / "usb-dmx.json")
        ports = [port_info("COM3", serial="A1"),
                 port_info("COM4", serial="B2", manufacturer="DMXking", product="ultraDMX Micro",
                           description="ultraDMX Micro")]
        widgets = {"COM3": FakeWidget(case_serial="0000AAAA"), "COM4": FakeWidget(case_serial="0000BBBB", dmxking=3)}
        manager = manager_with(ports, widgets, store=store)
        manager.scan()
        keys = {d.port: d.key for d in manager.snapshot()[1]}
        manager.assign(keys["COM3"], 1)
        manager.assign(keys["COM4"], 2)
        node = manager.add_network_node("Art-Net", "10.0.0.21")
        manager.assign(node, 3)
        manager.assign(node, 4)
        routes, problems = manager.routes()
        self.assertEqual(problems, {})
        self.assertEqual({u: r["protocol"] for u, r in routes.items()},
                         {"1": "ENTTEC", "2": "DMXking ultraDMX Micro", "3": "Art-Net", "4": "Art-Net"})
        # Restart (or upgrade): a new manager with the interfaces plugged into swapped ports.
        swapped = [port_info("COM9", serial="A1"), port_info("COM8", serial="B2", manufacturer="DMXking",
                                                               product="ultraDMX Micro", description="ultraDMX Micro")]
        again = manager_with(swapped, {"COM9": widgets["COM3"], "COM8": widgets["COM4"]}, store=store)
        again.scan()
        routes, problems = again.routes()
        self.assertEqual(problems, {})
        self.assertEqual((routes["1"]["port"], routes["2"]["port"], routes["3"]["host"]), ("COM9", "COM8", "10.0.0.21"))

    def test_one_universe_per_usb_port_and_no_double_booking(self):
        manager = manager_with([port_info("COM3"), port_info("COM4", serial="B2")],
                               {"COM3": FakeWidget(case_serial="0000AAAA"), "COM4": FakeWidget(case_serial="0000BBBB")})
        manager.scan()
        first, second = sorted(d.key for d in manager.snapshot()[1])
        manager.assign(first, 1)
        with self.assertRaisesRegex(ValueError, "already assigned"):
            manager.assign(second, 1)
        manager.assign(first, 7)                      # moving it releases universe 1
        self.assertEqual(sorted(manager.assignments), [7])


class RdmOutputInterlockTests(unittest.TestCase):
    def test_rdm_never_opens_a_port_owned_by_output(self):
        widget = FakeWidget(case_serial="0000AAAA", firmware=(2, 4))
        manager = manager_with([port_info("COM3")], {"COM3": widget})
        manager.scan()
        key = manager.snapshot()[1][0].key
        manager.mark_output({"COM3"})
        opened = list(manager.opened)
        manager.rdm_discover(key)
        manager.rdm_inspect(key, 0x123400000001)
        manager.connect(key)
        self.assertEqual(manager.opened, opened)
        self.assertEqual(manager.devices[key].status, IN_OUTPUT)
        self.assertIsNone(manager._auto_rdm_candidate())


class FrameTimingTests(unittest.TestCase):
    def test_rate_jitter_late_and_dropped(self):
        from output_stats import FrameTiming
        timing = FrameTiming(.025, clock=lambda: 10.0)
        t = 0.0
        for gap in [.025] * 10 + [.075] + [.025] * 5:          # one stall of three frame slots
            t += gap
            timing.record(t, routes=(1, 2))
        timing.error("U1", "write timeout", now=t)
        summary = timing.summary(now=t + .004)
        self.assertEqual((summary["late"], summary["dropped"], summary["write_errors"]), (1, 2, 1))
        self.assertEqual(summary["frames"], 16)
        self.assertAlmostEqual(summary["interval_ms"], 28.33, places=1)
        self.assertEqual(summary["route_frames"], {1: 16, 2: 16})
        self.assertEqual(summary["last_frame_age_ms"], 4.0)
        self.assertGreater(summary["jitter_ms"], 0)


class FakeSocket:
    def __init__(self, incoming=()):
        self.sent, self.incoming, self.options = [], list(incoming), []

    def sendto(self, data, address):
        self.sent.append((bytes(data), address))

    def setsockopt(self, *args):
        self.options.append(args)

    def bind(self, address):
        self.bound = address

    def settimeout(self, value):
        pass

    def recvfrom(self, size):
        if self.incoming:
            return self.incoming.pop(0)
        raise socket.timeout()

    def close(self):
        pass


class NetworkProtocolTests(unittest.TestCase):
    def test_sequences_are_per_universe_and_receiver(self):
        from network_dmx import NetworkOutput
        sock = FakeSocket()
        out = NetworkOutput(sock, cid=bytes(range(16)), priority=120)
        frame = bytes(512)
        for _ in range(3):
            out.send({1: frame, 2: frame}, "sACN", "10.0.0.5")
        out.send({1: frame}, "sACN", "10.0.0.6")
        sacn = [(p[111], struct.unpack(">H", p[113:115])[0], a[0], p[108]) for p, a in sock.sent]
        self.assertEqual([s for s in sacn if s[1] == 1 and s[2] == "10.0.0.5"], [(1, 1, "10.0.0.5", 120),
                                                                               (2, 1, "10.0.0.5", 120),
                                                                               (3, 1, "10.0.0.5", 120)])
        self.assertEqual(sacn[-1][:3], (1, 1, "10.0.0.6"))
        self.assertTrue(all(p[22:38] == bytes(range(16)) for p, _a in sock.sent))
        sock.sent.clear()
        for _ in range(256):
            out.send({3: frame}, "Art-Net", "10.0.0.7")
        sequences = [p[12] for p, _a in sock.sent]
        self.assertNotIn(0, sequences)                     # 0 would switch Art-Net sequencing off

    def test_persistent_cid_survives_restart(self):
        from network_dmx import persistent_cid
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sacn-cid.txt"
            first = persistent_cid(path)
            self.assertEqual(persistent_cid(path), first)
            self.assertEqual(len(first), 16)

    def test_sacn_universe_discovery_lists_other_sources(self):
        from network_nodes import discover_sacn, parse_sacn_discovery, sacn_discovery_packet
        other, mine = bytes([7] * 16), bytes([9] * 16)
        packet = sacn_discovery_packet(other, "FOH console", [1, 2, 7])
        self.assertEqual(parse_sacn_discovery(packet, ("10.0.0.9", 5568)), (other.hex(), "FOH console", (1, 2, 7)))
        self.assertIsNone(parse_sacn_discovery(b"Art-Net\0" + bytes(200), ("x", 1)))
        clock = iter(range(100)).__next__
        sock = FakeSocket([(packet, ("10.0.0.9", 5568)),
                           (sacn_discovery_packet(mine, "Pulse", [3]), ("10.0.0.2", 5568))])
        nodes, _note = discover_sacn(timeout=5, sock_factory=lambda: sock, clock=clock, own_cid=mine)
        self.assertEqual([(n.protocol, n.host, n.name, n.universes) for n in nodes],
                         [("sACN source", "10.0.0.9", "FOH console", (1, 2, 7))])
        self.assertEqual(sock.sent, [])                    # listen only

    def test_art_net_node_liveness(self):
        from network_nodes import NetworkNode
        now = [100.0]
        manager = manager_with([], {}, clock=lambda: now[0])
        key = manager.add_network_node("Art-Net", "10.0.0.21")
        manager.assign(key, 3)
        self.assertEqual(manager.node_state(key), "Not checked")
        answering = [NetworkNode("Art-Net", "10.0.0.21", "eDMX", universes=(3,), source="ArtPoll reply")]
        polled = []
        manager.check_network_nodes(discover=lambda **kw: (polled.append(kw) or answering, ""))
        self.assertEqual(polled[0]["targets"], ("10.0.0.21",))
        self.assertEqual(manager.node_state(key), "Answering")
        now[0] += 60
        manager.check_network_nodes(discover=lambda **kw: ([], ""))
        self.assertEqual(manager.node_state(key), "Not answering")


def patch_with(*fixtures):
    from patch_engine import Fixture, Patch
    patch = Patch()
    for name, universe, address, footprint in fixtures:
        channels = {"Dimmer": 1, **{f"Slot{i}": i for i in range(2, footprint + 1)}}
        try:
            patch.add(Fixture(name, universe, address, footprint, channels))
        except ValueError:
            # Patch refuses overlaps; a show edited elsewhere can still carry one.
            patch.fixtures[name] = Fixture(name, universe, address, footprint, channels)
    return patch


class MonitorLabelTests(unittest.TestCase):
    def test_slot_labels_and_overlaps(self):
        from dmx_monitor import slot_labels
        patch = patch_with(("MH-001", 1, 1, 3), ("PAR-001", 1, 10, 2), ("PAR-002", 2, 1, 2))
        labels, overlaps = slot_labels(patch, 1)
        self.assertEqual((labels[0].fixture, labels[0].attribute, labels[0].index), ("MH-001", "Dimmer", 1))
        self.assertEqual((labels[2].attribute, labels[3]), ("Slot3", None))
        self.assertEqual(labels[10].fixture, "PAR-001")
        self.assertEqual(sum(1 for label in labels if label), 5)
        self.assertEqual(overlaps, [])


def device_with(responders, key="case:1", scan="3 RDM devices found at 14:02"):
    return SimpleNamespace(key=key, rdm_scan=scan, rdm_responders=tuple(responders))


def responder(uid, address, footprint, model="Spot", seen=True, **extra):
    return {"uid": uid, "manufacturer": "Acme", "model": model, "address": address, "footprint": footprint,
            "personality": "1/2", "software": "", "seen": seen, **extra}


class DiagnosticsTests(unittest.TestCase):
    def test_findings_for_a_line(self):
        from fixture_diagnostics import diagnose, line_scans, presence
        patch = patch_with(("MH-001", 1, 1, 21), ("MH-007", 1, 127, 21), ("MH-012", 1, 177, 21),
                           ("WASH-003", 1, 300, 10), ("WASH-004", 1, 305, 10), ("PAR-001", 2, 1, 8))
        records = {"MH-007": {"uid": "4D41:00000007"}}
        line = [responder("4D41:00000001", 1, 21),
                responder("4D41:00000007", 127, 21, seen=False),                 # earlier scan only
                responder("4D41:00000012", 177, 16, model="Spot 16ch", manufacturer_id=0x4D41, model_id=2,
                          personality_index=1),
                responder("5253:0000A1C4", 401, 23, model="Spiider", manufacturer_id=0x5253, model_id=9,
                          personality_index=2),
                responder("4D41:00000020", 450, 4), responder("4D41:00000021", 452, 4)]
        assignments = {1: SimpleNamespace(key="case:1")}
        scans = line_scans([device_with(line)], assignments)
        catalog = [{"manufacturer": "Robe", "model": "Spiider", "footprint": 23, "channels": {"Dimmer": 1},
                    "rdm": {"manufacturer_id": 0x5253, "model_id": 9, "personality": 2}}]
        routes = {"1": {"protocol": "ENTTEC"}}
        source = SimpleNamespace(name="FOH", host="10.0.0.9", universes=(2,))
        findings = diagnose(patch, scans, routes, {2: "Assigned interface is not plugged in"}, records, catalog,
                            sacn_sources=[source])
        kinds = [(f.severity, f.kind, f.fixtures or f.uid) for f in findings]
        self.assertIn(("Fault", "Patch conflict", ("WASH-003", "WASH-004")), kinds)
        self.assertIn(("Fault", "Duplicate address", "4D41:00000020,4D41:00000021"), kinds)
        self.assertIn(("Fault", "Not responding", ("MH-007",)), kinds)
        self.assertIn(("Warning", "Personality mismatch", ("MH-012",)), kinds)
        self.assertIn(("Warning", "No route", ""), kinds)
        unpatched = next(f for f in findings if f.kind == "Responding, not patched" and f.uid == "5253:0000A1C4")
        self.assertEqual(unpatched.profiles, ("Robe Spiider",))
        self.assertIn("Matching profile: Robe Spiider", unpatched.guidance)
        self.assertEqual(findings[0].severity, "Fault")
        self.assertFalse(any(f.kind == "Conflicting sACN source" for f in findings))   # U2 is not sent by sACN
        self.assertEqual(presence(patch, scans, records)["MH-001"], "RDM reply")
        self.assertEqual(presence(patch, scans, records)["MH-007"], "No RDM reply")
        self.assertEqual(presence(patch, scans, records)["PAR-001"], "Not checked")

    def test_address_mismatch_and_sacn_conflict(self):
        from fixture_diagnostics import diagnose, line_scans
        patch = patch_with(("MH-001", 1, 1, 21))
        scans = line_scans([device_with([responder("4D41:00000001", 41, 21)])], {1: SimpleNamespace(key="case:1")})
        findings = diagnose(patch, scans, {"1": {"protocol": "sACN", "host": "10.0.0.5"}}, {},
                            {"MH-001": {"uid": "4D41:00000001"}},
                            sacn_sources=[SimpleNamespace(name="Booth", host="10.0.0.9", universes=(1,))])
        self.assertEqual({f.kind for f in findings}, {"Address mismatch", "Conflicting sACN source"})

    def test_failed_or_running_scans_are_not_used(self):
        from fixture_diagnostics import line_scans
        assignments = {1: SimpleNamespace(key="case:1")}
        self.assertEqual(line_scans([device_with([], scan="Discovering…")], assignments), {})
        self.assertEqual(line_scans([device_with([], scan="RDM discovery failed: timeout")], assignments), {})
        self.assertEqual(line_scans([device_with([], scan="")], assignments), {})


class UsbListingTests(unittest.TestCase):
    def test_the_mac_listing_does_not_fork_the_console(self):
        # fork stops every thread while the memory map is copied: a DMX frame could come late every 16 s
        import types
        import usb_known_devices
        calls = []

        def runner(command, **options):
            calls.append((command, options))
            return types.SimpleNamespace(stdout="")
        with mock.patch.object(usb_known_devices, "_pyusb_devices", side_effect=ImportError):
            usb_known_devices.usb_devices("darwin", runner)
        command, options = calls[0]
        self.assertTrue(command[0].startswith("/"), "posix_spawn needs the full path")
        self.assertIs(options.get("close_fds"), False)

    def test_no_helper_that_starts_while_lights_run_forks_the_console(self):
        import pixel_video
        import secret_store
        import studio_key
        import studio_worker
        calls = []

        def runner(command, **options):
            calls.append((command, options))
            return SimpleNamespace(returncode=1, stdout="", stderr="")
        with tempfile.TemporaryDirectory() as folder:
            store = secret_store.SecretStore(Path(folder), platform="darwin", runner=runner)
            store.save("test", b"x")
            store.load("test")
            store.delete("test")
        studio_key.KeyStore(platform="darwin", runner=runner)._run(["/usr/bin/security", "help"])
        self.assertEqual(len(calls), 4)
        for command, options in calls:
            self.assertTrue(command[0].startswith("/"), "posix_spawn needs the full path")
            self.assertIs(options.get("close_fds"), False)
        for module, words in ((pixel_video, "[*command, str(self.job)]"), (studio_worker, "subprocess.Popen(command")):
            line = next(l for l in Path(module.__file__).read_text(encoding="utf-8").splitlines() if words in l and "Popen" in l)
            self.assertIn('close_fds=sys.platform == "win32"', line)


if __name__ == "__main__":
    unittest.main()
