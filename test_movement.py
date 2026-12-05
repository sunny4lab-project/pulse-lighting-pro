import unittest
from show_engine import movement_positions

class MovementTests(unittest.TestCase):
    def test_bounds(self):
        for pattern in ("Circle","Figure eight","Sweep","Wave","Chase","Static"):
            for t in (0,.25,1,10):
                result=movement_positions(1024,t,pattern,depth=127)
                self.assertEqual(len(result),1024)
                self.assertTrue(all(0<=v<=255 for pair in result for v in pair))
    def test_sync(self):
        self.assertEqual(len(set(movement_positions(32,1,spread=0))),1)
    def test_static(self):
        self.assertEqual(movement_positions(2,1,"Static"),[(128,128)]*2)
    def test_invalid(self):
        with self.assertRaises(ValueError): movement_positions(1,0,depth=128)
