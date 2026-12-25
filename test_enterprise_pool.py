import unittest
from enterprise_pool import EnterprisePatch

class EnterpriseTests(unittest.TestCase):
    def test_large_patch(self):
        p=EnterprisePatch()
        names=p.bulk_add("MH",1024,16,{"Dimmer":1,"Pan":2})
        self.assertEqual(len(names),1024)
        self.assertEqual(len(p.frames()),32)
        self.assertEqual(p.fixtures[names[-1]].universe,32)
        self.assertEqual(p.fixtures[names[-1]].address,497)
        total, page=p.search(page=15)
        self.assertEqual((total,len(page)),(1024,64))
    def test_atomic_capacity(self):
        p=EnterprisePatch()
        with self.assertRaises(ValueError):
            p.bulk_add("MH",33,16,{"Dimmer":1},start_universe=p.MAX_UNIVERSES)
        self.assertEqual(len(p.fixtures),0)
    def test_reuse(self):
        p=EnterprisePatch()
        names=p.bulk_add("MH",32,16,{"Dimmer":1})
        p.remove(names[:1])
        n=p.bulk_add("MH",1,16,{"Dimmer":1})[0]
        self.assertEqual(p.fixtures[n].address,1)
    def test_invalid_profile(self):
        p=EnterprisePatch()
        with self.assertRaises(ValueError):
            p.bulk_add("MH",64,16,{"Pan":1})
        self.assertFalse(p.fixtures)
