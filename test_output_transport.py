import unittest
from output_transport import enttec_packet, UsbOutput, RoutedOutput

class Port:
    def __init__(self): self.data=[]
    def write(self,p): self.data.append(p); return len(p)
class Socket:
    def __init__(self): self.data=[]
    def sendto(self,p,addr): self.data.append((p,addr))
class TransportTests(unittest.TestCase):
    def test_usb(self):
        p=Port()
        frame=bytes([42])+bytes(511)
        UsbOutput(p,2).send({2:frame})
        self.assertEqual(p.data[0],b"\x7e\x06\x01\x02\x00"+frame+b"\xe7")
        with self.assertRaises(ValueError): enttec_packet(bytes(511))
    def test_routes(self):
        s=Socket()
        o=RoutedOutput(s,{1:("Art-Net","192.0.2.1"),2:("sACN","192.0.2.2")})
        o.send({1:bytes(512),2:bytes(512),3:bytes(512)})
        self.assertEqual([a for _,a in s.data],[("192.0.2.1",6454),("192.0.2.2",5568)])
        with self.assertRaises(ValueError): RoutedOutput(s,{1:("Art-Net","255.255.255.255")})
