"""Transport primitives; not an armed live output controller."""
import struct
import ipaddress
from collections import deque
from threading import Lock
from time import monotonic
from capacity import valid_universe
from network_dmx import NetworkOutput

def enttec_packet(frame):
    if len(frame)!=512: raise ValueError("Expected 512 DMX slots")
    payload=b"\0"+bytes(frame)
    return b"\x7e\x06"+struct.pack("<H",len(payload))+payload+b"\xe7"

class UsbOutput:
    def __init__(self, serial_port, universe=1):
        if not valid_universe(universe): raise ValueError("Invalid universe")
        self.port=serial_port
        self.universe=universe
        self._lock=Lock()
        self._writes=deque(maxlen=32)
        self._packets=self._errors=0
        self._slots=None
        self._error=None
    def send(self, frames):
        slots=frames[self.universe]
        packet=enttec_packet(slots)
        try:
            if self.port.write(packet)!=len(packet):
                raise OSError("Incomplete USB write")
        except Exception as exc:
            with self._lock:
                self._errors+=1
                self._error=str(exc)
            raise
        with self._lock:
            self._packets+=1
            self._writes.append(monotonic())
            self._slots=bytes(slots)
    def diagnostics(self):
        with self._lock:
            times=tuple(self._writes)
            span=times[-1]-times[0] if len(times)>1 else 0
            return {"universe":self.universe,"packets_written":self._packets,"write_errors":self._errors,
                    "last_error":self._error,"host_write_hz":round((len(times)-1)/span,2) if span>0 else None,
                    "last_slots":list(self._slots) if self._slots is not None else None}

class RoutedOutput:
    def __init__(self, sock, routes, cid=None):
        self.network=NetworkOutput(sock,cid)
        self.routes={}
        for universe,(protocol,host) in routes.items():
            if protocol not in ("Art-Net","sACN"): raise ValueError("Invalid protocol")
            if not valid_universe(universe,protocol): raise ValueError("Invalid universe")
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
