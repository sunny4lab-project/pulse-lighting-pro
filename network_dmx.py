import struct
import uuid

def artnet_packet(universe, frame, sequence=1):
    if not 1 <= universe <= 256 or len(frame) != 512:
        raise ValueError("Invalid universe or frame")
    return (b"Art-Net\0"+struct.pack("<H",0x5000)+struct.pack(">H",14)
            +bytes([sequence,0])+struct.pack("<H",universe-1)
            +struct.pack(">H",512)+bytes(frame))

def sacn_packet(universe, frame, cid, sequence=0, terminated=False):
    if not 1 <= universe <= 256 or len(frame)!=512 or len(cid)!=16:
        raise ValueError("Invalid sACN frame")
    dmp=struct.pack(">HB B H H H",0x7000|523,2,0xa1,0,1,513)+b"\0"+bytes(frame)
    framing=(struct.pack(">HI",0x7000|600,2)+b"Pulse Lighting Pro".ljust(64,b"\0")
             +struct.pack(">BHBBH",100,0,sequence,0x40 if terminated else 0,universe)+dmp)
    return struct.pack(">HH",16,0)+b"ASC-E1.17\0\0\0"+struct.pack(">HI",0x7000|622,4)+cid+framing

class NetworkOutput:
    def __init__(self, sock):
        self.sock=sock
        self.cid=uuid.uuid4().bytes
        self.sequence=0
    def send(self, frames, protocol, host):
        if protocol not in ("Art-Net","sACN"):
            raise ValueError("Unsupported protocol")
        self.sequence=(self.sequence+1)%256
        for universe, frame in frames.items():
            if protocol=="Art-Net":
                packet=artnet_packet(universe,frame,self.sequence or 1)
                port=6454
            else:
                packet=sacn_packet(universe,frame,self.cid,self.sequence)
                port=5568
            self.sock.sendto(packet,(host,port))
