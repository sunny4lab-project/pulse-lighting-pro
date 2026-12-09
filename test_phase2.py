import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from bench_output import BenchSession
from enterprise_pool import EnterprisePatch
from fixture_library import identify_candidates, load_profile
from network_preview import simulate_network
from patch_engine import Fixture
from playback_mix import mix_levels
from rdm_discovery import DEVICE_INFO, RdmDiscovery, SimulatedRdmBus


class PhaseTwoTests(unittest.TestCase):
    def test_rdm_collisions_and_identity(self):
        first = dict(model_id=7, model="Head", manufacturer="Example", footprint=16, address=23, personality=2,
                     firmware_label="1.2", supported_parameters=[0x00E0, 0x0200])
        devices = {0x123400000001: first, 0x123400000002: dict(first, address=39), 0x512300000000: first}
        bus = SimulatedRdmBus(devices)
        client = RdmDiscovery(1, bus.exchange)
        self.assertEqual(client.discover_uids(), sorted(devices))
        self.assertGreater(bus.collisions, 1)
        self.assertFalse(bus.muted)
        result = client.device_info(0x123400000001)
        self.assertEqual(tuple(result[key] for key in ("manufacturer_id", "model_id", "personality", "address")),
                         (0x1234, 7, 2, 23))
        self.assertEqual(result["model"], "Head")
        self.assertEqual(result["firmware_label"], "1.2")
        self.assertEqual(result["supported_parameters"], [0x00E0, 0x0200])
        # The query budget still stops discovery; responders found so far are kept and the
        # reason is reported instead of discarding the scan.
        partial = client.discover_uids(max_queries=1)
        self.assertTrue(set(partial) <= set(devices))
        self.assertIn("query budget", client.interrupted)
        self.assertFalse(bus.muted)

    def test_rdm_device_info_retries_silence_with_new_transaction(self):
        uid = 0x123400000001
        bus = SimulatedRdmBus({uid: dict(model_id=7, footprint=16, address=1)})
        transactions = []

        def exchange(packet):
            if int.from_bytes(packet[21:23], "big") == DEVICE_INFO:
                transactions.append(packet[15])
                if len(transactions) == 1:
                    return None
            return bus.exchange(packet)

        result = RdmDiscovery(1, exchange).device_info(uid)
        self.assertEqual(transactions, [0, 1])
        self.assertIsNone(result["supported_parameters"])

    def test_rdm_sensor_value_unsigned_index_and_signed_readings(self):
        uid=0x123400000001
        bus=SimulatedRdmBus({uid:dict(model_id=1,footprint=7,address=1,sensors=[(19,-3,32,21)])})
        client=RdmDiscovery(1,bus.exchange)
        self.assertEqual(client.device_info(uid)["sensor_count"],1)
        self.assertEqual(client.sensor_value(uid,0),dict(present=19,minimum=-3,maximum=32,recorded=21))
        self.assertIsNone(client.sensor_value(uid,1))
        with self.assertRaises(ValueError):
            client.sensor_value(uid,255)

    def test_rdm_configuration_requires_authorized_mock_transport(self):
        uid=0x123400000001
        bus=SimulatedRdmBus({uid:dict(model_id=1,footprint=7,address=1)})
        client=RdmDiscovery(1,bus.exchange)
        with self.assertRaises(PermissionError):
            client.configure_simulated(uid,address=23,authorize=lambda:False)
        with self.assertRaises(PermissionError):
            RdmDiscovery(1,lambda packet:bus.exchange(packet)).configure_simulated(
                uid,address=23,authorize=lambda:True)
        with self.assertRaises(ValueError):
            client.configure_simulated(uid,address=512,authorize=lambda:True)
        self.assertEqual(client.device_info(uid)["address"],1)
        client.configure_simulated(uid,address=23,authorize=lambda:True)
        client.configure_simulated(uid,identify=True,authorize=lambda:True)
        self.assertEqual(client.device_info(uid)["address"],23)
        self.assertTrue(bus.fixtures[uid]["identified"])

    def test_network_end_to_end_sparse_universes(self):
        patch = EnterprisePatch()
        patch.add(Fixture("One", 1, 2, 2, {"Dimmer": 1, "Red": 2}))
        patch.add(Fixture("Far", 256, 512, 1, {"Dimmer": 1}))
        patch.set_level(["One"], "Red", 150)
        patch.set_level(["One", "Far"], "Dimmer", 200)
        for blackout, expected in [(True, 0), (False, 100)]:
            patch.blackout = blackout
            frames = simulate_network(patch, mix_levels(patch, {}, {}, master=50))
            self.assertEqual(len(frames), 4)
            for protocol in ("Art-Net", "sACN"):
                self.assertEqual(frames[protocol, 1][:3], bytes((0, expected, 150)))
                self.assertEqual(frames[protocol, 256][-1], expected)

    def test_mock_disconnect_requires_new_explicitly_armed_session(self):
        patch = EnterprisePatch()
        patch.add(Fixture("Bench", 1, 1, 1, {"Dimmer": 1}))
        disconnected = Mock()
        disconnected.write.side_effect = OSError("USB removed")
        old = BenchSession(patch, disconnected, 1)
        old.controller.arm(bench_confirmed=True)
        with self.assertRaises(OSError):
            old.controller.send({1: bytes(512)})
        with self.assertRaises(OSError):
            old.close()
        disconnected.close.assert_called_once_with()
        with self.assertRaises(RuntimeError):
            old.start(bench_confirmed=True)
        reconnected = Mock()
        reconnected.write.side_effect = len
        latest = BenchSession(patch, reconnected, 1)
        try:
            with self.assertRaises(RuntimeError):
                latest.start()
            self.assertFalse(latest.controller.armed)
            latest.start(bench_confirmed=True)
        finally:
            latest.close()
        self.assertTrue(all(set(call.args[0][5:-1]) <= {0} for call in reconnected.write.call_args_list))

    def test_ofl_mode_evidence_excludes_unexpanded_matrix(self):
        fixture = {"name": "Unknown Head", "rdm": {"modelId": 5}, "modes": [
            {"name": "Simple", "shortName": "3ch", "rdmPersonalityIndex": 1, "channels": ["Dimmer", None, "Pan"]},
            {"name": "Matrix", "channels": ["Dimmer", {"insert": "matrixChannels"}]},
        ]}
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "fixture.json"
            source.write_text(json.dumps(fixture), encoding="utf-8")
            profile = load_profile(source)
        match = identify_candidates([profile], footprint=3, mode="3ch", model_id=5, personality=1)
        self.assertEqual(len(profile["modes"]), 1)
        self.assertEqual(match[0][2]["channels"], ["Dimmer", "Unused", "Pan"])
        self.assertEqual(identify_candidates([profile], footprint=2), [])
