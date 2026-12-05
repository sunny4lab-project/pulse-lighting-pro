from dataclasses import replace
import time
import unittest
from unittest.mock import patch

import commissioning
from enttec_rdm import SimulatedWidget
from rdm_discovery import SimulatedRdmBus
from test_production_preview import ENTRY


class CommissioningTests(unittest.TestCase):
    def test_unreviewed_request_does_not_open_a_port(self):
        with patch("commissioning._open_serial") as opener:
            with self.assertRaises(PermissionError):
                commissioning.connect_reviewed(ENTRY,{"port":"COM1","serial":"usb-id"},
                    case_serial="12345678",review_id="test",authorize=lambda:True)
            with self.assertRaises(PermissionError):
                commissioning.connect_reviewed_rdm({"port":"COM1","serial":"usb-id"},
                    case_serial="12345678",review_id="test",authorize=lambda:True)
            opener.assert_not_called()

    def test_mock_review_session_sends_safe_frame_and_blocks_service_commands(self):
        entry=replace(ENTRY,profile={**ENTRY.profile,"manufacturer":"Mock manufacturer"})
        key=commissioning.evidence_key(entry,"12345678","usb-id","test")
        class Port(SimulatedWidget):
            def __init__(self):
                super().__init__(SimulatedRdmBus({}))
                self.frames=[]
                self.closed=False
            def write(self,message):
                if message[1]==6:
                    self.frames.append(message)
                return super().write(message)
            def close(self):
                self.closed=True
        port=Port()
        with patch("commissioning.REVIEWED_OUTPUT",{key}),patch("commissioning._open_serial",return_value=port):
            session=commissioning.connect_reviewed(entry,{"port":"COM1","serial":"usb-id"},
                case_serial="12345678",review_id="test",authorize=lambda:True)
        session.arm()
        try:
            with self.assertRaises(ValueError):
                session.test_attribute("Strobe",5,confirmed=True)
            with self.assertRaises(ValueError):
                session.test_attribute("Pan",0,confirmed=True)
            session.test_attribute("Pan",0x3456,confirmed=True)
            deadline=time.monotonic()+.4
            while not any(frame[10:12]==b"\x34\x56" for frame in port.frames) and time.monotonic()<deadline:
                time.sleep(.005)
            self.assertEqual(port.frames[0][9:14],bytes(entry.safe_slots))
            self.assertTrue(any(frame[10:12]==b"\x34\x56" for frame in port.frames))
        finally:
            session.close()
        self.assertTrue(port.closed)
        self.assertEqual(port.frames[-1][9:14],bytes(entry.safe_slots))
        with self.assertRaises(RuntimeError):
            session.arm()
