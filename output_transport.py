"""Transport primitives; not an armed live output controller."""
import struct
import ipaddress
from network_dmx import NetworkOutput

def enttec_packet(frame):
    if len(frame)!=512: raise ValueError("Expected 512 DMX slots")
    payload=b"\0"+bytes(frame)
    return b"\x7e\x06"+struct.pack("<H",len(payload))+payload+b"\xe7"

class UsbOutput:
    def __init__(self, serial_port, universe=1):
        if not 1<=universe<=256: raise ValueError("Invalid universe")
        self.port=serial_port
        self.universe=universe
    def send(self, frames):
        packet=enttec_packet(frames[self.universe])
        if self.port.write(packet)!=len(packet): raise IOError("Incomplete USB write")

class RoutedOutput:
    def __init__(self, sock, routes):
        self.network=NetworkOutput(sock)
        self.routes={}
        for universe,(protocol,host) in routes.items():
            if type(universe) is not int or not 1<=universe<=256: raise ValueError("Invalid universe")
            if protocol not in ("Art-Net","sACN"): raise ValueError("Invalid protocol")
            addr=ipaddress.IPv4Address(host)
            if addr.is_unspecified or addr.is_multicast or str(addr)=="255.255.255.255":
                raise ValueError("Explicit unicast destination required")
            self.routes[universe]=(protocol,str(addr))
    def send(self, frames):
        groups={}
        for u,frame in frames.items():
            if u in self.routes:
                groups.setdefault(self.routes[u],{})[u]=frame
        for (protocol,host),batch in groups.items():
            self.network.send(batch,protocol,host)
