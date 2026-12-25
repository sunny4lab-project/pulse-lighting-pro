import struct
import uuid

import fast_udp
from capacity import valid_universe

def artnet_packet(universe, frame, sequence=1):
    if not valid_universe(universe, "Art-Net") or len(frame) != 512:
        raise ValueError("Invalid universe or frame")
    return (b"Art-Net\0"+struct.pack("<H",0x5000)+struct.pack(">H",14)
            +bytes([sequence,0])+struct.pack("<H",universe-1)
            +struct.pack(">H",512)+bytes(frame))

def sacn_packet(universe, frame, cid, sequence=0, terminated=False, priority=100):
    if not valid_universe(universe, "sACN") or len(frame)!=512 or len(cid)!=16 or not 0 <= priority <= 200:
        raise ValueError("Invalid sACN frame")
    dmp=struct.pack(">HB B H H H",0x7000|523,2,0xa1,0,1,513)+b"\0"+bytes(frame)
    framing=(struct.pack(">HI",0x7000|600,2)+b"Pulse Lighting Pro".ljust(64,b"\0")
             +struct.pack(">BHBBH",priority,0,sequence,0x40 if terminated else 0,universe)+dmp)
    return struct.pack(">HH",16,0)+b"ASC-E1.17\0\0\0"+struct.pack(">HI",0x7000|622,4)+cid+framing

def persistent_cid(path=None):
    """This console's sACN source ID (CID), kept in the settings folder so receivers and
    other consoles see the same source after a restart or upgrade. A fresh ID is used
    (and not saved) when the folder cannot be written."""
    try:
        if path is None:
            from operator_preferences import preferences_path
            path = preferences_path().parent / "sacn-cid.txt"
        from pathlib import Path
        path = Path(path)
        try:
            value = uuid.UUID(path.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            value = uuid.uuid4()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(str(value), encoding="utf-8")
        return value.bytes
    except (OSError, ImportError, ValueError):
        return uuid.uuid4().bytes


class NetworkOutput:
    """Art-Net and sACN sender. Sequence numbers are kept per protocol, host and universe, so
    every receiver sees a strictly increasing sequence for each universe it listens to."""
    def __init__(self, sock, cid=None, priority=100):
        self.sock=sock
        self.cid=cid if cid is not None else uuid.uuid4().bytes
        self.priority=priority
        self.sequences={}
    @property
    def sequence(self):
        return max(self.sequences.values(), default=0)
    def send(self, frames, protocol, host):
        if protocol not in ("Art-Net","sACN"):
            raise ValueError("Unsupported protocol")
        packets=[]
        for universe, frame in frames.items():
            key=(protocol,host,universe)
            sequence=(self.sequences.get(key,0)+1)%256
            if protocol=="Art-Net":
                sequence=sequence or 1          # 0 disables Art-Net sequencing
                packets.append(artnet_packet(universe,frame,sequence))
            else:
                packets.append(sacn_packet(universe,frame,self.cid,sequence,priority=self.priority))
            self.sequences[key]=sequence
        fast_udp.send(self.sock,packets,host,6454 if protocol=="Art-Net" else 5568)
