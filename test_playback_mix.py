import unittest
from patch_engine import Patch,Fixture
from playback_mix import mix_levels

class PlaybackTests(unittest.TestCase):
    def test_mix(self):
        p=Patch()
        p.add(Fixture("A",1,1,1,{"Dimmer":1},"Front"))
        p.blackout=False
        p.set_level(["A"],"Dimmer",20)
        cues={(1,0):{"A":{"Dimmer":200}},(1,1):{"A":{"Dimmer":100}}}
        faders={(1,0):50,(1,1):100}
        self.assertEqual(mix_levels(p,cues,faders)["A"],100)
        self.assertEqual(mix_levels(p,cues,faders,[(1,0)])["A"],200)
        self.assertEqual(mix_levels(p,cues,faders,group_masters={"Front":50},master=50)["A"],25)
        p.blackout=True
        self.assertEqual(mix_levels(p,cues,faders,[(1,0)])["A"],0)
        self.assertEqual(p.levels["A"]["Dimmer"],20)
