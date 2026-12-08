import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import usb_dmx
from usb_dmx import (CONNECTED, FAULT, NO_RESPONSE, NOT_CONNECTED, UNPLUGGED, AssignmentStore,
                     HardwareManager, apply_identity, describe_port, probe)


def port_info(device, *, vid=0x0403, pid=0x6001, serial="A1", manufacturer="ENTTEC", product="DMX USB PRO",
              description="DMX USB PRO"):
    return SimpleNamespace(device=device, vid=vid, pid=pid, serial_number=serial, manufacturer=manufacturer,
                           product=product, description=description)


class FakeWidget:
    """Answers the read-only widget queries like an ENTTEC or DMXking interface."""

    def __init__(self, *, firmware=(2, 4), case_serial="01234567", dmxking=None, silent=False):
        self.firmware, self.case_serial, self.dmxking, self.silent = firmware, case_serial, dmxking, silent
        self.out = bytearray()
        self.closed = False
        self.unplugged = False
        self.writes = []

    def write(self, data):
        if self.unplugged:
            raise OSError("device removed")
        self.writes.append(bytes(data))
        label = data[1]
        if self.silent:
            return len(data)
        payload = None
        if label == 3:
            payload = bytes((self.firmware[1], self.firmware[0], 9, 1, 40))
        elif label == 10:
            payload = bytes.fromhex(self.case_serial)[::-1]
        elif label == 77 and self.dmxking:
            payload = (0x6A6B).to_bytes(2, "little") + b"DMXking.com"
        elif label == 78 and self.dmxking:
            payload = self.dmxking.to_bytes(2, "little") + b"ultraDMX Micro"
        if payload is not None:
            self.out += b"\x7e" + bytes([label]) + len(payload).to_bytes(2, "little") + payload + b"\xe7"
        return len(data)

    def read(self, size):
        chunk, self.out[:] = bytes(self.out[:size]), self.out[size:]
        return chunk

    def reset_input_buffer(self):
        self.out.clear()

    def close(self):
        self.closed = True


class IdentificationTests(unittest.TestCase):
    def test_descriptor_classification(self):
        self.assertTrue(describe_port(port_info("COM3")).auto_probe)
        generic = describe_port(port_info("COM4", manufacturer="FTDI", product="FT232R USB UART",
                                          description="USB Serial Port"))
        self.assertFalse(generic.auto_probe)
        self.assertTrue(usb_dmx.is_candidate(generic))
        open_dmx = describe_port(port_info("COM5", product="Open DMX USB", description="Open DMX USB"))
        self.assertEqual((open_dmx.model, open_dmx.rdm, open_dmx.auto_probe), ("Open DMX USB", "Not supported", False))
        modem = describe_port(port_info("COM9", vid=0x1234, manufacturer="Acme", product="Modem", description="Modem"))
        self.assertFalse(usb_dmx.is_candidate(modem))

    def test_enttec_pro_with_rdm_firmware(self):
        device = apply_identity(describe_port(port_info("COM3")), probe(FakeWidget(firmware=(2, 4))))
        self.assertEqual((device.manufacturer, device.model, device.case_serial, device.firmware),
                         ("ENTTEC", "DMX USB Pro", "01234567", "2.4"))
        self.assertEqual((device.drivers, device.driver, device.rdm), (("ENTTEC",), "ENTTEC", "Supported"))

    def test_enttec_old_firmware_needs_update_for_rdm(self):
        device = apply_identity(describe_port(port_info("COM3")), probe(FakeWidget(firmware=(1, 44))))
        self.assertEqual(device.drivers, ("ENTTEC",))
        self.assertEqual(device.rdm, "Firmware update needed")

    def test_mk2_has_no_driver_in_this_build(self):
        info = port_info("COM6", product="DMX USB PRO Mk2", description="DMX USB PRO Mk2")
        device = apply_identity(describe_port(info), probe(FakeWidget(firmware=(4, 13))))
        self.assertEqual((device.model, device.drivers, device.rdm), ("DMX USB Pro Mk2", (), "Device capable"))

    def test_dmxking_micro(self):
        info = port_info("COM7", manufacturer="DMXking.com", product="ultraDMX Micro", description="ultraDMX Micro")
        device = apply_identity(describe_port(info), probe(FakeWidget(firmware=(1, 7), dmxking=3)))
        self.assertEqual((device.manufacturer, device.model), ("DMXking.com", "ultraDMX Micro"))
        self.assertEqual(device.drivers, ("DMXking ultraDMX Micro", "ENTTEC"))
        self.assertEqual(device.rdm, "Not supported")

    def test_unbranded_pro_protocol_clone(self):
        info = port_info("COM8", manufacturer="Eurolite", product="USB-DMX512 PRO", description="USB-DMX512 PRO")
        device = apply_identity(describe_port(info), probe(FakeWidget(firmware=(1, 44))))
        self.assertEqual(device.manufacturer, "Eurolite")
        self.assertIn("ENTTEC Pro protocol", device.model)
        self.assertEqual(device.drivers, ("ENTTEC",))

    def test_probe_sends_no_dmx_and_fails_cleanly_when_silent(self):
        widget = FakeWidget(silent=True)
        with self.assertRaises(LookupError):
            probe(widget)
        self.assertTrue(all(packet[1] in (3, 10, 77, 78) for packet in widget.writes))


class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.ports = [port_info("COM3"), port_info("COM4", serial="B2", manufacturer="FTDI", product="FT232R",
                                                    description="USB Serial Port")]
        self.widgets = {"COM3": FakeWidget(), "COM4": FakeWidget(case_serial="76543210")}
        self.opened = []
        folder = tempfile.mkdtemp()
        self.store = AssignmentStore(Path(folder) / "usb-dmx.json")
        self.manager = self.make()

    def make(self):
        def opener(name):
            self.opened.append(name)
            widget = self.widgets[name]
            widget.closed = False
            return widget
        return HardwareManager(lister=lambda: list(self.ports), opener=opener, store=self.store)

    def device(self, port):
        return next(d for d in self.manager.devices.values() if d.port == port)

    def test_scan_probes_only_widget_descriptors(self):
        self.manager.scan()
        self.assertEqual(self.opened, ["COM3"])
        self.assertTrue(self.device("COM3").identified)
        self.assertFalse(self.device("COM4").identified)
        self.manager.probe_now(self.device("COM4").key)
        self.assertTrue(self.device("COM4").identified)

    def test_assign_route_unplug_and_follow_new_port(self):
        self.manager.scan()
        key = self.device("COM3").key
        self.manager.assign(key, 1)
        routes, problems = self.manager.routes()
        self.assertEqual(routes, {"1": {"protocol": "ENTTEC", "port": "COM3", "case_serial": "01234567",
                                        "firmware": "2.4"}})
        self.assertEqual(problems, {})
        self.ports = [self.ports[1]]
        self.manager.scan()
        self.assertEqual(self.manager.devices[key].status, UNPLUGGED)
        self.assertEqual(self.manager.routes()[1], {1: "Assigned interface is not plugged in"})
        self.ports = [port_info("COM11")]
        self.widgets["COM11"] = self.widgets["COM3"]
        self.manager.scan()
        self.assertEqual(self.manager.routes()[0]["1"]["port"], "COM11")
        reloaded = self.make()
        self.assertEqual(reloaded.assignments[1].key, key)

    def test_assignment_rules(self):
        self.manager.scan()
        self.manager.probe_now(self.device("COM4").key)
        a, b = self.device("COM3").key, self.device("COM4").key
        self.manager.assign(a, 1)
        with self.assertRaises(ValueError):
            self.manager.assign(b, 1)
        self.manager.assign(a, 2)
        self.assertEqual(sorted(self.manager.assignments), [2])
        with self.assertRaises(ValueError):
            self.manager.assign(a, 0)
        self.manager.unassign(2)
        self.assertEqual(self.manager.assignments, {})

    def test_unidentified_or_unsupported_cannot_be_assigned(self):
        self.manager.scan()
        with self.assertRaises(ValueError):
            self.manager.assign(self.device("COM4").key, 1)

    def test_connect_heartbeat_fault_and_release(self):
        self.manager.scan()
        key = self.device("COM3").key
        self.manager.connect(key)
        self.assertEqual(self.manager.devices[key].status, CONNECTED)
        self.manager.heartbeat()
        self.assertEqual(self.manager.devices[key].status, CONNECTED)
        self.widgets["COM3"].silent = True
        self.manager.heartbeat()
        self.assertEqual(self.manager.devices[key].status, NO_RESPONSE)
        self.widgets["COM3"].silent = False
        self.widgets["COM3"].unplugged = True
        self.manager.heartbeat()
        self.assertEqual(self.manager.devices[key].status, FAULT)
        self.assertNotIn(key, self.manager.connections)
        self.widgets["COM3"].unplugged = False
        self.manager.connect(key)
        self.manager.release_for_output({"COM3"})
        self.assertTrue(self.widgets["COM3"].closed)
        self.assertEqual(self.manager.devices[key].status, NOT_CONNECTED)

    def test_connect_rejects_a_different_interface_on_the_port(self):
        self.manager.scan()
        key = self.device("COM3").key
        self.widgets["COM3"].case_serial = "99999999"
        self.manager.connect(key)
        self.assertEqual(self.manager.devices[key].status, FAULT)
        self.assertNotIn(key, self.manager.connections)

    def test_refresh_routes_follows_case_serial(self):
        self.manager.scan()
        routes = {"1": {"protocol": "ENTTEC", "port": "COM1", "case_serial": "01234567", "firmware": "2.4"},
                  "2": {"protocol": "Art-Net", "host": "10.0.0.5"}}
        updated = self.manager.refresh_routes(routes)
        self.assertEqual(updated["1"]["port"], "COM3")
        self.assertEqual(updated["2"], routes["2"])

    def test_worker_runs_jobs_and_exits_when_idle(self):
        import time
        self.manager.request_scan()
        deadline = time.monotonic() + 5
        while (self.manager._worker is not None or not self.manager.devices) and time.monotonic() < deadline:
            time.sleep(.05)
        self.assertTrue(self.manager.devices)
        self.assertIsNone(self.manager._worker)

    def test_store_ignores_bad_records(self):
        self.store.path.write_text('{"assignments": {"1": {"key": "case:1"}, "x": {}, "999": {"key": "k"}}}')
        self.assertEqual(self.store.load(), {1: {"key": "case:1", "driver": ""}})


if __name__ == "__main__":
    unittest.main()
