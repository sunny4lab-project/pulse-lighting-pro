"""Explicit loopback-only OSC input for preview commands."""
import socket
import struct


def _string(packet, offset):
    end = packet.find(b"\0", offset)
    if end < 0:
        raise ValueError("Unterminated OSC string")
    padded = (end + 4) & ~3
    if padded > len(packet) or any(packet[end:padded]):
        raise ValueError("Invalid OSC padding")
    return packet[offset:end].decode("ascii"), padded


def _words(packet, offset):
    """As _string, for names people write: UTF-8."""
    end = packet.find(b"\0", offset)
    if end < 0 or (end + 4) & ~3 > len(packet) or any(packet[end:(end + 4) & ~3]):
        raise ValueError("Invalid OSC text")
    return "".join(c for c in packet[offset:end].decode("utf-8", "replace") if c.isprintable()).strip()[:120], (end + 4) & ~3


def decode_command(packet):
    if not 8 <= len(packet) <= 256 or len(packet) % 4:
        raise ValueError("Invalid OSC message length")
    address, offset = _string(packet, 0)
    tags, offset = _string(packet, offset)
    tail = packet[offset:]
    if address == "/pulse/blackout" and tags == "," and not tail:
        return "blackout", {}
    if address == "/pulse/master" and tags == ",i" and len(tail) == 4:
        return "master", {"value": struct.unpack(">i", tail)[0]}
    if address == "/pulse/tempo" and tags == ",f" and len(tail) == 4:
        return "tempo", {"value": struct.unpack(">f", tail)[0]}
    if address == "/pulse/slide" and tags in (",s", ",ss"):          # any program that knows what is on: song, and part
        song, offset = _words(tail, 0)
        part, offset = _words(tail, offset) if tags == ",ss" else ("", offset)
        if offset == len(tail):
            return "slide", {"song": song, "part": part}
    if address == "/pulse/cue" and tags == ",ii" and len(tail) == 8:
        bank, slot = struct.unpack(">ii", tail)
        return "cue", {"bank": bank, "slot": slot - 1}
    if tags == "," and not tail:
        parts=address.split("/")
        if len(parts)==5 and parts[:3]==["","pulse","cue"] and all(part.isdecimal() for part in parts[3:]):
            return "cue", {"bank":int(parts[3]),"slot":int(parts[4])-1}
        if len(parts)==4 and parts[:3]==["","pulse","master"] and parts[3].isdecimal():
            return "master", {"value":int(parts[3])}
        if len(parts)==4 and parts[:3]==["","pulse","part"] and (parts[3]=="next" or parts[3].isdecimal()):
            return "part", {"number":0 if parts[3]=="next" else int(parts[3])}
        if len(parts)>=4 and parts[:2]==["","pulse"] and parts[2] in ("atem","wing","pulse-studio"):
            return "vendor",{"source":parts[2],"event":"/".join(parts[3:])}
    if address=="/pulse/event" and tags==",ss":
        source,offset=_string(tail,0)
        event,end=_string(tail,offset)
        if end==len(tail) and source in ("atem","wing","pulse-studio"):
            return "vendor",{"source":source,"event":event}
    raise ValueError("Unsupported OSC message")


class OscInput:
    def __init__(self, queue):
        self.queue = queue
        self.socket = None
        self.accepted = 0
        self.rejected = 0
        self.event_receiver = None

    def start(self, port):
        if self.socket is not None:
            raise RuntimeError("Stop OSC before rebinding")
        if type(port) is not int or not 0 <= port <= 65535:
            raise ValueError("Invalid UDP port")
        listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            listener.bind(("127.0.0.1", port))
            listener.setblocking(False)
        except OSError:
            listener.close()
            raise
        self.socket = listener
        self.accepted = self.rejected = 0
        return listener.getsockname()[1]

    def poll(self):
        if self.socket is None:
            return
        for _ in range(16):
            try:
                packet, _ = self.socket.recvfrom(257)
            except BlockingIOError:
                break
            try:
                if self.event_receiver is not None and 8<=len(packet)<=256 and len(packet)%4==0:
                    address,offset=_string(packet,0)
                    tags,offset=_string(packet,offset)
                    types = tags[1:]
                    if (tags.startswith(",") and len(types) <= 8
                            and all(kind in "if" for kind in types)
                            and len(packet) - offset == len(types) * 4
                            and self.event_receiver("OSC", address, struct.unpack_from(">" + types, packet, offset))):
                        self.accepted+=1
                        continue
                action, args = decode_command(packet)
                if self.queue.submit(action, **args):
                    self.accepted += 1
                else:
                    self.rejected += 1
            except ValueError:
                self.rejected += 1

    def stop(self):
        listener, self.socket = self.socket, None
        if listener is not None:
            listener.close()
