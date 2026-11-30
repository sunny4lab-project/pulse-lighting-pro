import unittest
from patch_engine import Patch,Fixture
from fixture_attributes import set_position,set_attributes

class AttributeTests(unittest.TestCase):
    def setUp(self):
        self.p=Patch()
        self.p.add(Fixture("A",1,1,4,{"Dimmer":1,"Pan":2,"PanFine":3,"Prism":4}))
        self.p.add(Fixture("B",1,5,2,{"Dimmer":1,"Pan":2}))
    def test_position(self):
        set_position(self.p,["A","B"],"Pan",32768)
        self.assertEqual(self.p.levels["A"]["Pan"],128)
        self.assertEqual(self.p.levels["A"]["PanFine"],0)
        self.assertEqual(self.p.levels["B"]["Pan"],128)
    def test_limits(self):
        set_position(self.p,["A"],"Pan",65535,{"A":{"Pan":(0,258)}})
        self.assertEqual((self.p.levels["A"]["Pan"],self.p.levels["A"]["PanFine"]),(1,2))
    def test_mixed(self):
        self.assertEqual(set_attributes(self.p,["A","B"],{"Prism":123}),1)
    def test_invalid(self):
        with self.assertRaises(ValueError): set_position(self.p,["A"],"Pan",65536)
