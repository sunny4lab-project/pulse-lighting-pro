import json
import tempfile
import unittest
from pathlib import Path
from enterprise_pool import EnterprisePatch
from patch_engine import Fixture
from show_storage import save_show, load_show

class ShowStorageTests(unittest.TestCase):
    def test_roundtrip(self):
        p=EnterprisePatch()
        p.add(Fixture("Head",1,1,16,{"Dimmer":1,"Pan":2}))
        p.set_level(["Head"],"Dimmer",200)
        p.blackout=False
        cues={(2,9):{"Head":{"Dimmer":120,"Pan":64}}}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"show.json"
            save_show(path,p,cues)
            q,c=load_show(path,True)
            self.assertEqual(c,cues)
            self.assertEqual(q.levels,p.levels)
            self.assertTrue(q.blackout)
            self.assertEqual(q.frames()[1][0],0)
            data=json.loads(path.read_text())
            data["cues"][0]["levels"]["Head"]["Dimmer"]=256
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError): load_show(path,True)
    def test_legacy(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"old.json"
            path.write_text('{"version":1,"fixtures":[]}')
            p,c=load_show(path,True)
            self.assertEqual(c,{})
            self.assertTrue(p.blackout)
