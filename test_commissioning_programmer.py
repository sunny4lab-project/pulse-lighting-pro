import unittest

from commissioning_programmer import reviewed_programmer_value
from patch_engine import Fixture, Patch


class CommissioningProgrammerTests(unittest.TestCase):
    def setUp(self):
        self.patch=Patch()
        self.channels={"Dimmer":1,"Pan":2,"PanFine":3,"Tilt":4}
        self.patch.add(Fixture("Head",1,17,4,self.channels))
        self.patch.levels["Head"].update(Dimmer=200,Pan=0x34,PanFine=0x56,Tilt=65)
        self.scope={"fixture":{"name":"Head","universe":1,"address":17,
                               "profile":{"footprint":4,"channels":dict(self.channels)}},
                    "attribute_ranges":{"Dimmer":[0,255],"Pan":[0x3400,0x3500],"Tilt":[0,90]}}

    def test_shared_programmer_encodes_matching_coarse_fine_and_master(self):
        for name,expected in (("Dimmer",100),("Pan",0x3456),("Tilt",65)):
            with self.subTest(attribute=name):
                self.assertEqual(reviewed_programmer_value(self.patch,self.scope,"Head",name,50),expected)

    def test_virtual_patch_address_and_range_mismatches_fail_closed(self):
        self.patch.simulation_only=True
        with self.assertRaisesRegex(ValueError,"Virtual"):
            reviewed_programmer_value(self.patch,self.scope,"Head","Pan",100)
        self.patch.simulation_only=False
        self.scope["fixture"]["address"]=1
        with self.assertRaisesRegex(ValueError,"exactly"):
            reviewed_programmer_value(self.patch,self.scope,"Head","Pan",100)
        self.scope["fixture"]["address"]=17
        self.patch.levels["Head"]["Pan"]=255
        with self.assertRaisesRegex(ValueError,"outside"):
            reviewed_programmer_value(self.patch,self.scope,"Head","Pan",100)
