import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import usb_dmx
from usb_dmx import (BUSY, CONNECTED, FAULT, NO_RESPONSE, NOT_CONNECTED, UNPLUGGED, AssignmentStore,
                     HardwareManager, describe_port, identify)
from usb_dmx_families import FAMILIES, InterfaceFamily, WidgetProFamily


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
        self.assertEqual((open_dmx.model, open_dmx.rdm, open_dmx.auto_probe, open_dmx.drivers, open_dmx.identified),
                         ("Open DMX USB", "Not supported", False, ("Open DMX (FTDI)",), True))
        modem = describe_port(port_info("COM9", vid=0x1234, manufacturer="Acme", product="Modem", description="Modem"))
        self.assertFalse(usb_dmx.is_candidate(modem))

    def test_enttec_pro_with_rdm_firmware_selects_driver_automatically(self):
        device = identify(describe_port(port_info("COM3")), FakeWidget(firmware=(2, 4)))
        self.assertEqual((device.manufacturer, device.model, device.case_serial, device.firmware),
                         ("ENTTEC", "DMX USB Pro", "01234567", "2.4"))
        self.assertEqual((device.drivers, device.driver, device.driver_auto, device.rdm),
                         (("ENTTEC",), "ENTTEC", True, "Supported"))

    def test_old_firmware_needs_update_for_rdm(self):
        device = identify(describe_port(port_info("COM3")), FakeWidget(firmware=(1, 44)))
        self.assertEqual(device.drivers, ("ENTTEC",))
        self.assertEqual(device.rdm, "Firmware update needed")

    def test_mk2_uses_its_documented_first_port(self):
        info = port_info("COM6", product="DMX USB PRO Mk2", description="DMX USB PRO Mk2")
        device = identify(describe_port(info), FakeWidget(firmware=(4, 13)))
        self.assertEqual((device.model, device.drivers, device.rdm),
                         ("DMX USB Pro Mk2", ("ENTTEC DMX USB Pro Mk2 (port 1)",), "Device capable"))
        self.assertIn("port 2 needs", device.rdm_detail)

    def test_dmxking_prefers_its_own_driver(self):
        info = port_info("COM7", manufacturer="DMXking.com", product="ultraDMX Micro", description="ultraDMX Micro")
        device = identify(describe_port(info), FakeWidget(firmware=(1, 7), dmxking=3))
        self.assertEqual((device.manufacturer, device.model, device.family), ("DMXking.com", "ultraDMX Micro", "DMXking widget"))
        self.assertEqual((device.drivers, device.driver), (("DMXking ultraDMX Micro", "ENTTEC"), "DMXking ultraDMX Micro"))
        self.assertEqual(device.rdm, "Not supported")

    def test_other_manufacturers_on_the_widget_protocol(self):
        info = port_info("COM8", manufacturer="Eurolite", product="USB-DMX512 PRO", description="USB-DMX512 PRO")
        device = identify(describe_port(info), FakeWidget(firmware=(1, 44)))
        self.assertEqual((device.manufacturer, device.family), ("Eurolite", "Widget Pro protocol"))
        self.assertEqual(device.driver, "ENTTEC")

    def test_manual_probe_finds_an_unbranded_widget(self):
        generic = describe_port(port_info("COM4", manufacturer="FTDI", product="FT232R", description="USB Serial"))
        self.assertFalse(identify(generic, FakeWidget()).identified)
        self.assertTrue(identify(generic, FakeWidget(), manual=True).identified)

    def test_silent_device_sends_only_identity_queries(self):
        widget = FakeWidget(silent=True)
        device = identify(describe_port(port_info("COM3")), widget)
        self.assertFalse(device.identified)
        self.assertTrue(all(packet[1] in (3, 10, 77, 78) for packet in widget.writes))

    def test_silent_generic_ftdi_is_offered_as_raw_line_only_after_manual_probe(self):
        generic = describe_port(port_info("COM4", manufacturer="FTDI", product="FT232R", description="USB Serial"))
        self.assertFalse(identify(generic, FakeWidget(silent=True)).identified)
        raw = identify(generic, FakeWidget(silent=True), manual=True)
        self.assertEqual((raw.identified, raw.family, raw.drivers), (True, "Raw FTDI", ("Open DMX (FTDI)",)))
        self.assertIn("wired for DMX", raw.probe_note)

    def test_routes_come_from_each_driver(self):
        from hardware_drivers import USB_DRIVERS
        mk2 = identify(describe_port(port_info("COM6", product="DMX USB PRO Mk2", description="DMX USB PRO Mk2")),
                       FakeWidget(firmware=(4, 13)))
        self.assertEqual(USB_DRIVERS[mk2.driver].route(mk2),
                         {"protocol": "ENTTEC DMX USB Pro Mk2 (port 1)", "port": "COM6", "case_serial": "01234567",
                          "firmware": "4.13"})
        raw = describe_port(port_info("COM5", serial="FT77", product="Open DMX USB", description="Open DMX USB"))
        self.assertEqual(USB_DRIVERS[raw.driver].route(raw),
                         {"protocol": "Open DMX (FTDI)", "port": "COM5", "usb_serial": "FT77"})

    def test_families_are_pluggable(self):
        class AcmeFamily(InterfaceFamily):
            name, hints = "Acme", ("ACME DMX",)
            def probe(self, port):
                return {"case_serial": "acme0001", "firmware": "3.1"}
            def describe(self, device, identity):
                return "Acme", "DMX One", [], "Not supported", ""
        original = usb_dmx_families_module().FAMILIES
        try:
            usb_dmx_families_module().FAMILIES = (AcmeFamily(),) + original
            device = identify(describe_port(port_info("COM2", vid=0x1234, manufacturer="Acme", product="ACME DMX",
                                                      description="ACME DMX")), FakeWidget())
            self.assertEqual((device.manufacturer, device.model, device.family), ("Acme", "DMX One", "Acme"))
        finally:
            usb_dmx_families_module().FAMILIES = original


def usb_dmx_families_module():
    import usb_dmx_families
    return usb_dmx_families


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

    def test_assignment_follows_the_interface_while_its_port_is_held_by_another_program(self):
        """Physical report 2026-12-08: the universe assignment disappeared from the RDM import window.
        At start-up an interface whose port another program holds is listed by USB serial until
        it can be identified; its saved universe now stays with it."""
        self.manager.scan()
        key = self.device("COM3").key
        self.manager.assign(key, 8)
        self.assertEqual(self.store.load()[8], {"key": key, "driver": "ENTTEC", "usb": "A1"})
        held = {"COM3"}
        widgets = self.widgets

        def opener(name):
            if name in held:
                raise OSError("[Errno 16] Resource busy")
            return widgets[name]
        restarted = HardwareManager(lister=lambda: list(self.ports), opener=opener, store=self.store)
        restarted.scan()
        busy = next(d for d in restarted.devices.values() if d.port == "COM3")
        self.assertFalse(busy.identified)
        self.assertEqual(busy.key, "usb:A1")
        self.assertEqual(restarted.universe_of(busy.key), 8)          # previously: no universe assigned
        self.assertEqual(restarted.routes()[1], {8: "Assigned interface is not identified with a supported driver"})
        held.clear()
        restarted.scan()                                              # identified once the port is free
        self.assertEqual(restarted.universe_of(key), 8)
        self.assertEqual(restarted.routes()[0]["8"]["case_serial"], "01234567")

    def test_assignments_saved_without_usb_serial_still_load(self):
        self.store.path.write_text('{"assignments": {"3": {"key": "case:01234567", "driver": "ENTTEC"}}}')
        manager = self.make()
        manager.scan()
        self.assertEqual(manager.universe_of("case:01234567"), 3)
        self.assertEqual(self.store.load()[3]["usb"], "A1")              # learned from the identified interface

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

    def test_connect_rides_out_a_briefly_busy_port_and_a_missed_first_answer(self):
        """Regression: Connect needed several clicks on a real ENTTEC DMX USB Pro (macOS)."""
        self.manager.scan()
        key = self.device("COM3").key
        self.manager.sleep = lambda seconds: None
        widget, attempts = self.widgets["COM3"], []
        original = self.manager.opener

        def flaky_open(name):
            attempts.append(name)
            if len(attempts) == 1:
                raise OSError("[Errno 16] Resource busy")
            return original(name)

        silent_queries = [2]                              # the first two identity queries go unanswered
        real_write = widget.write

        def write(data):
            if data[1] == 3 and silent_queries[0]:
                silent_queries[0] -= 1
                return len(data)
            return real_write(data)

        self.manager.opener, widget.write = flaky_open, write
        self.manager.connect(key)
        self.assertEqual(self.manager.devices[key].status, CONNECTED)
        self.assertEqual(len(attempts), 2)

    def test_connect_still_reports_a_silent_or_held_port(self):
        self.manager.scan()
        key = self.device("COM3").key
        pauses = []
        self.manager.sleep = pauses.append
        self.widgets["COM3"].silent = True
        self.manager.connect(key)
        self.assertEqual(self.manager.devices[key].status, NO_RESPONSE)
        self.assertTrue(self.widgets["COM3"].closed)
        self.widgets["COM3"].silent = False

        def held(name):
            raise OSError("[Errno 16] Resource busy")
        self.manager.opener = held
        self.manager.connect(key)
        self.assertEqual(self.manager.devices[key].status, BUSY)
        self.assertLess(sum(pauses), 2)                   # the operator waits about a second at most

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

    def test_rdm_discovery_on_a_supported_interface(self):
        from enttec_rdm import SimulatedWidget
        from rdm_discovery import SimulatedRdmBus
        responder = {"model_id": 1, "footprint": 16, "manufacturer": "Maker", "model": "Spot", "firmware_label": "1.0",
                     "personality": 1, "personality_count": 2, "supported_parameters": [0x0060]}
        bus = SimulatedRdmBus({0x123400000001: dict(responder, address=1), 0x123400000002: dict(responder, address=17)})
        self.widgets["COM3"] = SimulatedWidget(bus, firmware=(2, 4), serial=bytes.fromhex("67452301"))
        self.widgets["COM3"].close = lambda: None
        self.manager.scan()
        key = self.device("COM3").key
        self.assertEqual(self.manager.devices[key].rdm, "Supported")
        self.manager.rdm_discover(key)
        found = self.manager.devices[key].rdm_responders
        self.assertEqual([r["uid"] for r in found], ["1234:00000001", "1234:00000002"])
        self.assertEqual([r["address"] for r in found], [1, 17])
        self.assertIn("2 RDM devices found", self.manager.devices[key].rdm_scan)

    def rdm_rig(self):
        from enttec_rdm import SimulatedWidget
        from rdm_discovery import SimulatedRdmBus
        responder = {"model_id": 1, "footprint": 19, "manufacturer": "Maker", "model": "Wash", "firmware_label": "1",
                     "personality": 1, "personality_count": 2, "supported_parameters": [0x0060]}
        bus = SimulatedRdmBus({0x009B00000000 + n: dict(responder, address=1 + 19 * n) for n in range(8)})
        widget = SimulatedWidget(bus, firmware=(2, 4), serial=bytes.fromhex("43963002"))
        widget.closed = False
        widget.close = lambda: setattr(widget, "closed", True)
        widget.reset_input_buffer = lambda: widget.received.clear()
        self.widgets["COM3"] = widget
        self.manager.sleep = lambda seconds: None
        return widget

    def test_connected_discovery_uses_a_fresh_port_and_reconnects(self):
        """Regression: discovery on the long-open connection found 0 on a real ENTTEC; a fresh port found 8."""
        self.rdm_rig()
        self.manager.auto_rdm = False
        self.manager.scan()
        key = self.device("COM3").key
        self.manager.connect(key)
        held = self.manager.connections[key]
        opened = len(self.opened)
        self.manager.rdm_discover(key)
        self.assertEqual(len(self.manager.devices[key].rdm_responders), 8)
        self.assertGreater(len(self.opened), opened)            # a fresh port for the scan, then the reconnect
        self.assertEqual(self.manager.devices[key].status, CONNECTED)
        self.assertIn(key, self.manager.connections)
        self.assertIsNot(held, None)

    def test_a_scan_that_misses_fixtures_keeps_the_earlier_ones(self):
        widget = self.rdm_rig()
        self.manager.auto_rdm = False
        self.manager.scan()
        key = self.device("COM3").key
        self.manager.rdm_discover(key)
        self.assertEqual(len(self.manager.devices[key].rdm_responders), 8)
        for uid in list(widget.bus.fixtures)[:2]:
            widget.bus.fixtures.pop(uid)                       # two fixtures silent on this scan
        self.manager.rdm_discover(key)
        responders = self.manager.devices[key].rdm_responders
        self.assertEqual(len(responders), 8)
        self.assertEqual(sum(r["seen"] is False for r in responders), 2)
        self.assertIn("2 more from an earlier scan kept", self.manager.devices[key].rdm_scan)

    def test_first_query_missed_after_opening_is_retried(self):
        widget = self.rdm_rig()
        self.manager.auto_rdm = False
        self.manager.scan()
        key = self.device("COM3").key
        real_write, missed = widget.write, [1]

        def write(message):
            if message[1] == 3 and missed[0]:
                missed[0] -= 1
                return len(message)                            # the first identity query goes unanswered
            return real_write(message)
        widget.write = write
        self.manager.rdm_discover(key)
        self.assertEqual(len(self.manager.devices[key].rdm_responders), 8)

    def test_reading_fixture_channels_uses_a_fresh_port_and_reconnects(self):
        from test_rdm_fixture_info import BASE, SLOTS
        widget = self.rdm_rig()
        described = 0x009B00000003
        widget.bus.fixtures[described] = dict(BASE, address=58, slots=SLOTS,
                                              supported_parameters=[0x0120, 0x0121, 0x0122])
        self.manager.auto_rdm = False
        self.manager.scan()
        key = self.device("COM3").key
        self.manager.connect(key)
        self.manager.rdm_inspect(key, described)
        report = self.manager.devices[key].rdm_details["009B:00000003"]
        self.assertEqual(report["state"], "done")
        self.assertTrue(report["complete"])
        self.assertEqual(self.manager.devices[key].status, CONNECTED)
        self.manager.rdm_inspect(key, 0x009B00000001)            # a fixture that reports no slots
        report = self.manager.devices[key].rdm_details["009B:00000001"]
        self.assertFalse(report["complete"])
        self.assertIn("SLOT_INFO", report["problems"][0])
        self.assertIn("rdm_details", self.manager.report()["usb_interfaces"][0])

    def test_automatic_discovery_runs_once_per_interface_and_again_after_replug(self):
        self.rdm_rig()
        submitted = []
        self.manager._submit = lambda job, *args: submitted.append((job.__name__, args))
        self.manager.scan()
        key = self.device("COM3").key
        self.manager.last_scan = self.manager.clock()            # no rescan due
        self.manager.tick()
        self.assertEqual(submitted, [("rdm_discover", (key,))])
        self.manager.tick()
        self.assertEqual(len(submitted), 1)                       # only once
        self.ports = []
        self.manager._submit = lambda job, *args: job(*args)
        self.manager.scan()                                       # unplugged
        self.ports = [port_info("COM3")]
        self.manager.scan()                                       # plugged in again
        self.manager._submit = lambda job, *args: submitted.append((job.__name__, args))
        self.manager.last_scan = self.manager.clock()
        self.manager.tick()
        self.assertEqual(submitted[-1], ("rdm_discover", (key,)))

    def test_automatic_discovery_off_or_port_in_output(self):
        self.rdm_rig()
        submitted = []
        self.manager.scan()
        self.manager._submit = lambda job, *args: submitted.append(job.__name__)
        self.manager.last_scan = self.manager.clock()
        self.manager.auto_rdm = False
        self.manager.tick()
        self.manager.auto_rdm = True
        self.manager.output_ports = {"COM3"}
        self.manager.tick()
        self.assertEqual(submitted, [])

    def test_rdm_discovery_refused_where_unsupported(self):
        self.widgets["COM3"].firmware = (1, 44)
        self.manager.scan()
        key = self.device("COM3").key
        self.manager.rdm_discover(key)
        self.assertIn("not available", self.manager.devices[key].rdm_scan)
        self.assertEqual(self.manager.devices[key].rdm_responders, ())

    def test_raw_interface_connects_without_sending_anything(self):
        self.ports = [port_info("COM5", serial="FT77", product="Open DMX USB", description="Open DMX USB")]
        self.widgets["COM5"] = FakeWidget()
        self.manager.scan()
        self.assertEqual(self.opened, [])
        key = self.device("COM5").key
        self.manager.assign(key, 3)
        self.assertEqual(self.manager.routes()[0]["3"]["protocol"], "Open DMX (FTDI)")
        self.manager.connect(key)
        self.manager.heartbeat()
        self.assertEqual(self.manager.devices[key].status, CONNECTED)
        self.assertEqual(self.widgets["COM5"].writes, [])

    def test_store_ignores_bad_records(self):
        self.store.path.write_text('{"assignments": {"1": {"key": "case:1"}, "x": {}, "64000": {"key": "k"}}}')
        self.assertEqual(self.store.load(), {1: {"key": "case:1", "driver": ""}})


if __name__ == "__main__":
    unittest.main()


class OpenDmxDriverTests(unittest.TestCase):
    class Port:
        def __init__(self):
            self.events, self.closed = [], False
        @property
        def break_condition(self):
            return None
        @break_condition.setter
        def break_condition(self, value):
            self.events.append(("break", value))
        def write(self, data):
            self.events.append(("write", bytes(data)))
            return len(data)
        def close(self):
            self.closed = True

    def lister(self, serial="FT77"):
        return lambda: [SimpleNamespace(device="COM5", serial_number=serial)]

    def test_frame_is_break_mab_start_code_and_slots(self):
        from hardware_drivers import OpenDmxDriver
        port = self.Port()
        route = {"protocol": "Open DMX (FTDI)", "port": "COM5", "usb_serial": "FT77"}
        self.assertEqual(OpenDmxDriver.endpoint(route), "com5")
        writer, handle = OpenDmxDriver.open(route, 2, lister=self.lister(), opener=lambda name: port)
        frame = bytes(range(256)) * 2
        writer.send({2: frame})
        self.assertEqual(port.events[:2], [("break", True), ("break", False)])
        self.assertEqual(port.events[2], ("write", b"\0" + frame))
        self.assertEqual(writer.diagnostics()["packets_written"], 1)

    def test_refuses_a_different_or_missing_interface(self):
        from hardware_drivers import OpenDmxDriver
        route = {"protocol": "Open DMX (FTDI)", "port": "COM5", "usb_serial": "FT77"}
        with self.assertRaisesRegex(ValueError, "differs"):
            OpenDmxDriver.open(route, 1, lister=self.lister("OTHER"), opener=lambda name: self.Port())
        with self.assertRaisesRegex(OSError, "not plugged in"):
            OpenDmxDriver.open(route, 1, lister=lambda: [], opener=lambda name: self.Port())
        with self.assertRaises(ValueError):
            OpenDmxDriver.endpoint({"protocol": "Open DMX (FTDI)", "port": "COM5"})
