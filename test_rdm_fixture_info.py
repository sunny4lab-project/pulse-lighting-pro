"""Fixtures describing their own channels over RDM (read-only GETs).

Simulated responders are modelled on the physical rig (RDM manufacturer 009B, model 0001,
software 13.00.00, personality 1 of 2, 19 channels). Which parameters the real fixtures
support is unknown until the in-app check runs on them; these tests cover both outcomes.
"""
import unittest

from enttec_rdm import EnttecRdm, SimulatedWidget
from rdm_discovery import RdmDiscovery, SimulatedRdmBus
from rdm_fixture_info import (DEFAULT_SLOT_VALUE, DEVICE_MODEL_DESCRIPTION, DMX_PERSONALITY_DESCRIPTION,
                              PRODUCT_DETAIL_ID_LIST, SLOT_DESCRIPTION, SLOT_INFO, inspect_fixture)

UID = 0x009BD8BC419F
BASE = {"model_id": 0x0001, "footprint": 19, "address": 1, "personality": 1, "personality_count": 2,
        "manufacturer": "Jiawei", "model": "LED WASH", "firmware_label": "13.00.00",
        "personality_names": {1: "19CH", 2: "Extended"}}
PRIMARY = 0
# A 19-slot moving wash described with E1.20 slot types and label IDs (test data, not the Jiawei chart).
SLOTS = [(PRIMARY, 0x0101, "Pan", 128), (1, 0, "Pan fine", 0), (PRIMARY, 0x0102, "Tilt", 128),
         (1, 2, "Tilt fine", 0), (3, 0, "Pan/tilt speed", 0), (PRIMARY, 0x0002, "Master dimmer", 0),
         (PRIMARY, 0x0404, "Strobe", 0), (PRIMARY, 0x0205, "Red", 0), (PRIMARY, 0x0206, "Green", 0),
         (PRIMARY, 0x0207, "Blue", 0), (PRIMARY, 0x0212, "White", 0), (PRIMARY, 0x0405, "Zoom", 0),
         (PRIMARY, 0x0504, "Colour macros", 0), (PRIMARY, 0x0504, "Auto programs", 0),
         (3, 13, "Program speed", 0), (PRIMARY, 0x0502, "Sound control", 0), (PRIMARY, 0xFFFF, "", 0),
         (PRIMARY, 0x0502, "Reset", 0), (PRIMARY, 0x0001, "Ring intensity", 0)]


def inspect(fixture, uid=UID):
    bus = SimulatedRdmBus({uid: fixture})
    client = RdmDiscovery(0x454E12345678, bus.exchange)
    return inspect_fixture(client, uid, client.device_info(uid)), bus


class NotDescribedTests(unittest.TestCase):
    """A fixture that does not report its slots: no profile, and exactly why."""

    def test_parameters_not_listed_are_reported_and_not_queried(self):
        fixture = dict(BASE, supported_parameters=[0x0060, DMX_PERSONALITY_DESCRIPTION], nack_unknown=True)
        report, bus = inspect(fixture)
        self.assertFalse(report["complete"])
        self.assertIsNone(report["profile"])
        status = report["parameters"]
        self.assertEqual(status["SUPPORTED_PARAMETERS"], "Supported")
        for name in ("DEVICE_MODEL_DESCRIPTION", "PRODUCT_DETAIL_ID_LIST", "SLOT_INFO", "DEFAULT_SLOT_VALUE"):
            self.assertEqual(status[name], "Not supported (not listed in SUPPORTED_PARAMETERS)", name)
        self.assertEqual(status["DMX_PERSONALITY_DESCRIPTION"], "Supported")
        self.assertEqual([p["description"] for p in report["personalities"]], ["19CH", "Extended"])
        self.assertIn("SLOT_INFO: Not supported", report["problems"][0])
        self.assertEqual(status["SLOT_DESCRIPTION"], "Not supported (not listed in SUPPORTED_PARAMETERS)")
        queried = {pid for _command, pid in bus.commands}
        self.assertFalse(queried & {SLOT_INFO, SLOT_DESCRIPTION, DEFAULT_SLOT_VALUE, PRODUCT_DETAIL_ID_LIST})

    def test_fixture_without_supported_parameters_gets_each_nack_reported(self):
        fixture = dict(BASE, nack_unknown=True)                 # SUPPORTED_PARAMETERS not answered
        report, _bus = inspect(fixture)
        status = report["parameters"]
        self.assertEqual(status["SUPPORTED_PARAMETERS"], "Not supported: unknown parameter (NR_UNKNOWN_PID)")
        self.assertEqual(status["SLOT_INFO"], "Not supported: unknown parameter (NR_UNKNOWN_PID)")
        self.assertEqual(status["SLOT_DESCRIPTION"], "Not supported: unknown parameter (NR_UNKNOWN_PID)")
        self.assertFalse(report["complete"])
        self.assertEqual(report["slots"], [])

    def test_only_get_requests_are_sent(self):
        fixture = dict(BASE, supported_parameters=[SLOT_INFO, SLOT_DESCRIPTION, DEFAULT_SLOT_VALUE], slots=SLOTS)
        _report, bus = inspect(fixture)
        self.assertEqual({command for command, _pid in bus.commands}, {0x20})


# SUPPORTED_PARAMETERS exactly as the physical Jiawei LED WASH (009B:0AFE8196) reported it on 2026-12-08.
JIAWEI_SUPPORTED = [0x0080, 0x0081, 0x0082, 0x00E0, 0x00E1, 0x0121, 0x0400, 0x0600, 0x0601]


class NamedOnlyTests(unittest.TestCase):
    """SLOT_DESCRIPTION without SLOT_INFO: channel names, but no declared functions."""

    def test_names_are_read_for_every_channel_but_no_profile_is_built(self):
        slots = [(PRIMARY, 0xFFFF, f"Test name {n}", 0) for n in range(1, 20)]   # placeholder text
        report, bus = inspect(dict(BASE, supported_parameters=JIAWEI_SUPPORTED, slots=slots, nack_unknown=True))
        self.assertFalse(report["complete"])
        self.assertIsNone(report["profile"])
        self.assertEqual([name["description"] for name in report["names"]], [f"Test name {n}" for n in range(1, 20)])
        self.assertEqual(report["parameters"]["SLOT_DESCRIPTION"],
                         "Answered for 19 of 19 channels; 19 with a usable name")
        self.assertEqual(report["named"], 19)
        self.assertEqual(report["parameters"]["SLOT_INFO"], "Not supported (not listed in SUPPORTED_PARAMETERS)")
        self.assertIn("does not declare its channel functions", report["problems"][0])
        self.assertEqual({command for command, _pid in bus.commands}, {0x20})
        self.assertNotIn(SLOT_INFO, {pid for _command, pid in bus.commands})

    def test_answers_without_usable_names_are_not_counted_as_names(self):
        """Physical 23:48: replies for all 19 channels, no usable descriptions."""
        for blank in ("", "\0\0\0\0", "    ", "\x01\x02"):
            with self.subTest(blank=repr(blank)):
                slots = [(PRIMARY, 0xFFFF, blank, 0) for _ in range(19)]
                report, _bus = inspect(dict(BASE, supported_parameters=JIAWEI_SUPPORTED, slots=slots,
                                            nack_unknown=True))
                self.assertEqual(report["named"], 0)
                self.assertEqual(report["parameters"]["SLOT_DESCRIPTION"],
                                 "Answered for 19 of 19 channels; 0 with a usable name")
                self.assertTrue(all(name["description"] == "" for name in report["names"]))
                raw = [item for item in report["raw"] if item["parameter"] == "SLOT_DESCRIPTION"]
                self.assertEqual(len(raw), 19)
                self.assertTrue(raw[0]["data"].startswith("00 00"))        # slot number 0, then the text bytes

    def test_listed_but_refused_slot_description_stops_after_the_first_channel(self):
        fixture = dict(BASE, supported_parameters=[0x0121], nack_unknown=True)    # listed, no slot data
        fixture["slots"] = []
        report, bus = inspect(fixture)
        self.assertEqual(report["names"], [])
        asked = [pid for _command, pid in bus.commands if pid == SLOT_DESCRIPTION]
        self.assertLessEqual(len(asked), 3)                 # first channel (with retries), then stop


class DescribedTests(unittest.TestCase):
    """A fixture that reports SLOT_INFO for every channel: a profile from its own data."""

    def setUp(self):
        self.fixture = dict(BASE, slots=SLOTS, product_details=[0x0004, 0x0101],
                            supported_parameters=[DEVICE_MODEL_DESCRIPTION, PRODUCT_DETAIL_ID_LIST,
                                                  DMX_PERSONALITY_DESCRIPTION, SLOT_INFO, SLOT_DESCRIPTION,
                                                  DEFAULT_SLOT_VALUE])

    def test_profile_from_slot_info(self):
        report, _bus = inspect(self.fixture)
        self.assertTrue(report["complete"], report["problems"])
        channels = {offset: name for name, offset in report["profile"]["channels"].items()}
        self.assertEqual(channels, {1: "Pan", 2: "PanFine", 3: "Tilt", 4: "TiltFine", 5: "MovementSpeed",
                                    6: "Dimmer", 7: "Strobe", 8: "Red", 9: "Green", 10: "Blue", 11: "White",
                                    12: "Zoom", 13: "Colour macros", 14: "Auto programs", 15: "Program speed",
                                    16: "Sound control", 17: "Undefined", 18: "Reset", 19: "Ring intensity"})
        self.assertEqual(report["profile"]["footprint"], 19)
        self.assertIn("RDM (SLOT_INFO, SLOT_DESCRIPTION)", report["profile"]["documentation"])
        self.assertIn("13.00.00", report["profile"]["documentation"])
        self.assertEqual(report["slots"][0]["default"], 128)
        self.assertEqual(report["product_details"], ["0x0004 LED", "0x0101 Colour wheel"])

    def test_multi_part_replies_are_assembled(self):
        report, _bus = inspect(dict(self.fixture, overflow=20))  # SLOT_INFO arrives in 20-byte parts
        self.assertTrue(report["complete"])
        self.assertEqual(len(report["slots"]), 19)

    def test_slot_count_must_match_the_active_personality(self):
        report, _bus = inspect(dict(self.fixture, slots=SLOTS[:18]))
        self.assertFalse(report["complete"])
        self.assertIn("describes 18 slots", report["problems"][0])

    def test_without_an_intensity_slot_its_colours_are_dimmed(self):
        slots = [slot if slot[1] not in (0x0001, 0x0002) else (PRIMARY, 0x0504, slot[2], 0) for slot in SLOTS]
        report, _bus = inspect(dict(self.fixture, slots=slots))
        self.assertTrue(report["complete"])
        self.assertEqual(report["profile"]["channels"]["Dimmer"], 0)            # calculated, never sent

    def test_through_the_enttec_widget_framing(self):
        from usb_dmx_families import WidgetRdmController
        widget = SimulatedWidget(SimulatedRdmBus({UID: self.fixture}), firmware=(2, 4))
        controller = object.__new__(WidgetRdmController)
        reader = EnttecRdm(widget, simulated=True)
        reader.probe()
        controller.reader, controller.controller_uid = reader, reader.controller_uid
        report = controller.inspect(UID)
        self.assertTrue(report["complete"])
        nacking = SimulatedWidget(SimulatedRdmBus({UID: dict(BASE, nack_unknown=True)}), firmware=(2, 4))
        reader = EnttecRdm(nacking, simulated=True)
        reader.probe()
        controller.reader, controller.controller_uid = reader, reader.controller_uid
        report = controller.inspect(UID)
        self.assertEqual(report["parameters"]["SLOT_INFO"], "Not supported: unknown parameter (NR_UNKNOWN_PID)")


if __name__ == "__main__":
    unittest.main()
