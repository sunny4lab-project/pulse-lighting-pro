import unittest

from enterprise_pool import EnterprisePatch
from enttec_rdm import EnttecRdm,SimulatedWidget
from fixture_discovery import overlaps,plan_additions,simulated_scan
from patch_exchange import apply_patch
from rdm_discovery import RdmDiscovery,SimulatedRdmBus
from usb_discovery import interface_identity


class FixtureDiscoveryTests(unittest.TestCase):
    def test_mock_widget_identity_and_transport_are_separately_checked(self):
        self.assertIn("no RDM",interface_identity("Open DMX USB","ENTTEC","")[1])
        self.assertIn("unverified",interface_identity("FTDI","FTDI","")[1])
        for firmware,capable in (((1,44),False),((2,4),True),((3,0),False)):
            port=SimulatedWidget(SimulatedRdmBus({}),firmware=firmware)
            with self.assertRaises(PermissionError):
                EnttecRdm(port)
            adapter=EnttecRdm(port,simulated=True)
            self.assertEqual(adapter.probe()["rdm_controller"],capable)
            if capable:
                self.assertEqual(adapter.controller_uid,0x454E12345678)
                device=RdmDiscovery(adapter.controller_uid,adapter.exchange)
                self.assertEqual(device.discover_uids(),[])
                port.short_write=True
                with self.assertRaisesRegex(OSError,"Incomplete"):
                    device.discover_uids()
        with self.assertRaises(PermissionError):
            EnttecRdm(object(),simulated=True)

    def test_discovered_profile_and_sensors_across_usb_framing(self):
        rows,identity,collisions=simulated_scan()
        self.assertEqual(identity["serial"],"12345678")
        self.assertGreater(collisions,0)
        self.assertEqual(rows[0].info["personality_label"],"16-channel preview")
        self.assertEqual(rows[0].sensors[0]["definition"]["label"],"Temperature")
        self.assertEqual(rows[0].sensors[0]["value"]["present"],23)
        self.assertEqual(len(rows[0].candidates),1)
        self.assertFalse(rows[-1].candidates)

    def test_overlap_unmatched_and_existing_patch_never_apply_partially(self):
        patch=EnterprisePatch()
        rows,_,_=simulated_scan(sample_overlap=True)
        self.assertEqual(overlaps(rows),{rows[0].uid,rows[1].uid})
        with self.assertRaises(ValueError):
            plan_additions(patch,rows,[rows[0].uid],1,"Front")
        rows,_,_=simulated_scan()
        with self.assertRaises(ValueError):
            plan_additions(patch,rows,[rows[0].uid,rows[-1].uid],1,"Front")
        self.assertFalse(patch.fixtures)
        incoming=plan_additions(patch,rows,[rows[0].uid,rows[1].uid],7,"Front")
        apply_patch(patch,incoming)
        self.assertEqual([(f.universe,f.address) for f in patch.fixtures.values()],[(7,1),(7,17)])
        self.assertTrue(patch.simulation_only and patch.blackout)
        with self.assertRaisesRegex(ValueError,"already"):
            plan_additions(patch,rows,[rows[0].uid],7,"Front")
