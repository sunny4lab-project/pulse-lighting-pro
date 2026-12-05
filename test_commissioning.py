from dataclasses import replace
from datetime import datetime, timedelta, timezone
import base64
import json
from dataclasses import asdict
import time
import unittest
from unittest.mock import patch

import commissioning
from enttec_rdm import SimulatedWidget
from rdm_discovery import SimulatedRdmBus
from test_production_preview import ENTRY


class CommissioningTests(unittest.TestCase):
    def test_signed_pretest_scope_cannot_be_changed(self):
        from commissioning_permit import verify_permit
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key=Ed25519PrivateKey.generate()
        scope={"kind":"read-only-rdm","case_serial":"12345678","usb_serial":"usb-id",
               "review_id":"test","isolation_evidence":"isolated work order",
               "expires":(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()}
        payload=json.dumps(scope).encode()
        envelope={"payload":base64.b64encode(payload).decode(),
                  "signature":base64.b64encode(key.sign(payload)).decode()}
        public=key.public_key().public_bytes_raw()
        self.assertEqual(verify_permit(json.dumps(envelope).encode(),public),scope)
        port=SimulatedWidget(SimulatedRdmBus({}))
        with (patch("commissioning_permit.machine_review_key",return_value=public),
              patch("commissioning._open_serial",return_value=port)):
            _,reader=commissioning.connect_permitted(json.dumps(envelope).encode(),
                {"port":"COM1","serial":"usb-id","model":"DMX USB Pro"},lambda:True)
        from rdm_protocol import request
        with self.assertRaisesRegex(ValueError,"discovery and GET"):
            reader.exchange(request(0x123400000001,reader.controller_uid,0,0x30,0x00F0,b"\0\x01"))
        envelope["payload"]=base64.b64encode(payload.replace(b"usb-id",b"xxxxxx")).decode()
        with self.assertRaisesRegex(ValueError,"signature"):
            verify_permit(json.dumps(envelope).encode(),public)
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
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key=Ed25519PrivateKey.generate()
        raw=json.dumps({"kind":"single-fixture","case_serial":"12345678","usb_serial":"usb-id",
                        "review_id":"test","isolation_evidence":"isolated work order","chart_evidence":"chart",
                        "safe_state_evidence":"reviewed safe state","firmware":"2.4",
                        "expires":(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat(),
                        "fixture":asdict(entry),"attribute_ranges":{"Pan":[0x3400,0x3500]}}).encode()
        permit=json.dumps({"payload":base64.b64encode(raw).decode(),
                           "signature":base64.b64encode(key.sign(raw)).decode()}).encode()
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
        with (patch("commissioning_permit.machine_review_key",return_value=key.public_key().public_bytes_raw()),
              patch("commissioning._open_serial",return_value=port)):
            _,session=commissioning.connect_permitted(permit,{"port":"COM1","serial":"usb-id","model":"DMX USB Pro"},
                                                       lambda:True)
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
