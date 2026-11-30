import unittest
from output_controller import OutputController

class Transport:
    def __init__(self): self.frames=[]
    def send(self,frames): self.frames.append(frames)

class ControllerTests(unittest.TestCase):
    def test_session(self):
        t=Transport()
        now=[0]
        c=OutputController(t,[1],lambda:now[0])
        self.assertFalse(c.send({1:bytes(512)}))
        self.assertEqual(t.frames,[])
        with self.assertRaises(RuntimeError): c.arm()
        c.arm(bench_confirmed=True)
        self.assertTrue(c.send({1:bytes([1])*512}))
        now[0]=1
        self.assertFalse(c.check_timeout())
        self.assertEqual(t.frames[-1],{1:bytes(512)})
        with self.assertRaises(RuntimeError): c.arm(bench_confirmed=True)
    def test_bad_frame(self):
        t=Transport()
        c=OutputController(t,[1])
        c.arm(bench_confirmed=True)
        with self.assertRaises(ValueError): c.send({2:bytes(512)})
        self.assertFalse(c.armed)
        self.assertIsNotNone(c.fault)
