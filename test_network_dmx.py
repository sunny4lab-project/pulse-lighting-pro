import unittest
from network_dmx import artnet_packet,sacn_packet,NetworkOutput
class NetworkTests(unittest.TestCase):
    def test_artnet(self):
        p=artnet_packet(256,bytes(512))
        self.assertEqual(len(p),530)
        self.assertEqual(p[:8],b"Art-Net\0")
        self.assertEqual(p[14:18],b"\xff\x00\x02\x00")
    def test_sacn(self):
        p=sacn_packet(256,bytes(512),bytes(16))
        self.assertEqual(len(p),638)
        self.assertEqual(p[113:115],b"\x01\x00")
        self.assertEqual(p[123:125],b"\x02\x01")
    def test_sparse(self):
        class Sock:
            def __init__(self): self.sent=[]
            def sendto(self,p,a): self.sent.append((p,a))
        s=Sock()
        NetworkOutput(s).send({1:bytes(512),256:bytes(512)},"Art-Net","127.0.0.1")
        self.assertEqual(len(s.sent),2)
        self.assertEqual(s.sent[1][0][14:16],b"\xff\x00")
