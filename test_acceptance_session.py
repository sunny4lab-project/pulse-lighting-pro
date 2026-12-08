import json
import unittest

from acceptance_session import (FAIL, NA, PASS, STEPS, AcceptanceSession, evidence_for, interface_choices)

REPORT = {
    "usb_interfaces": [
        {"port": "COM3", "present": True, "identified": True, "manufacturer": "ENTTEC", "model": "DMX USB Pro",
         "family": "Widget Pro protocol", "case_serial": "02345678", "usb_serial": "EN1", "firmware": "2.4",
         "drivers": ["ENTTEC"], "driver": "ENTTEC", "driver_selected_automatically": True, "rdm": "Supported",
         "rdm_detail": "", "rdm_scan": "1 RDM device found", "rdm_responders": [{"uid": "1234:00000001"}],
         "communication": "Connected", "communication_detail": "", "usb_id": "0403:6001", "identity_note": ""},
        {"port": "COM9", "present": True, "identified": False, "manufacturer": "FTDI", "model": "", "usb_serial": "X"}],
    "network_nodes": [{"protocol": "Art-Net", "host": "10.0.0.5", "name": "Node A", "output_universes": [1, 2],
                       "source": "ArtPoll reply"}],
    "routes": {"1": {"protocol": "ENTTEC", "port": "COM3"}, "2": {"protocol": "Art-Net", "host": "10.0.0.5"}},
}


def session():
    ticks = iter(range(10_000_000, 10_001_000))
    return AcceptanceSession(engineer="R. Lee", interface_key="case:02345678",
                             interface_summary={"model": "DMX USB Pro"}, fixture="Spot 300", clock=lambda: next(ticks))


def record_ab(s, result=PASS):
    for step in STEPS:
        if step.section in "AB":
            s.record(step.id, result, "ok" if result == PASS else "seen", "eng")


class SessionTests(unittest.TestCase):
    def test_needs_engineer_and_interface(self):
        with self.assertRaises(ValueError):
            AcceptanceSession(engineer=" ", interface_key="k", interface_summary={})
        with self.assertRaises(ValueError):
            AcceptanceSession(engineer="R", interface_key="", interface_summary={})

    def test_arming_blocked_until_supervisor_authorises_after_a_and_b(self):
        s = session()
        self.assertTrue(s.blocks_arming())
        with self.assertRaises(PermissionError):
            s.record("C2", PASS, "", "eng")
        with self.assertRaisesRegex(ValueError, "Record sections A and B"):
            s.authorize_armed_steps("Supervisor", "eng")
        record_ab(s)
        with self.assertRaises(ValueError):
            s.authorize_armed_steps(" ", "eng")
        s.authorize_armed_steps("Supervisor", "eng")
        self.assertFalse(s.blocks_arming())
        s.record("C2", PASS, "", "eng")

    def test_failed_preconditions_block_authorisation(self):
        s = session()
        record_ab(s)
        s.record("B3", FAIL, "UID did not match", "eng")
        with self.assertRaisesRegex(ValueError, "B3"):
            s.authorize_armed_steps("Supervisor", "eng")

    def test_fail_and_na_need_observations(self):
        s = session()
        with self.assertRaises(ValueError):
            s.record("A6", NA, "", "eng")
        with self.assertRaises(ValueError):
            s.record("A1", "Maybe", "x", "eng")

    def test_closed_session_stops_blocking_and_recording(self):
        s = session()
        s.close()
        self.assertFalse(s.blocks_arming())
        with self.assertRaises(ValueError):
            s.record("A1", PASS, "", "eng")

    def test_outcome_and_exports(self):
        s = session()
        self.assertEqual(s.outcome(), "Incomplete")
        record_ab(s)
        s.authorize_armed_steps("Supervisor", "eng")
        for step in STEPS:
            if step.section == "C":
                s.record(step.id, PASS, "", "eng")
        self.assertEqual(s.outcome(), "All steps recorded without failures")
        data = json.loads(json.dumps(s.to_dict()))
        self.assertEqual(len(data["steps"]), len(STEPS))
        self.assertEqual(data["armed_steps_authorization"]["supervisor"], "Supervisor")
        self.assertIn("| C8 | Emergency blackout | Pass |", s.to_markdown())


class EvidenceTests(unittest.TestCase):
    def test_choices_only_identified_interfaces_and_nodes(self):
        keys = [key for key, _label, _summary in interface_choices(REPORT)]
        self.assertEqual(keys, ["case:02345678", "net:Art-Net:10.0.0.5"])

    def test_evidence_is_detection_data_only(self):
        a2 = evidence_for("A2", "case:02345678", REPORT)
        self.assertEqual((a2["case_serial"], a2["firmware"]), ("02345678", "2.4"))
        self.assertNotIn("result", a2)
        self.assertEqual(evidence_for("B3", "case:02345678", REPORT)["rdm_responders"], [{"uid": "1234:00000001"}])
        self.assertEqual(evidence_for("B2", "net:Art-Net:10.0.0.5", REPORT)["routes"],
                         {"2": {"protocol": "Art-Net", "host": "10.0.0.5"}})
        self.assertEqual(evidence_for("C5", "case:02345678", REPORT), {})


if __name__ == "__main__":
    unittest.main()
