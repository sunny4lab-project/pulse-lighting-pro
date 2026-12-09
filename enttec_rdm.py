"""ENTTEC 70304 widget framing for an isolated, mock-verified RDM controller."""
from struct import pack
from time import monotonic


def widget_packet(label, payload=b""):
    if len(payload)>600:
        raise ValueError("Oversize ENTTEC payload")
    return b"\x7e"+bytes([label])+pack("<H",len(payload))+payload+b"\xe7"


# 60 ms proved too short on a physical ENTTEC DMX USB Pro on macOS (replies arrived after it);
# 120 ms is the window that found all eight fixtures of the acceptance rig.
DISCOVERY_REPLY_SECONDS=.12


class EnttecRdm:
    """A bounded, read-only RDM exchange. The app exposes no physical serial factory."""

    def __init__(self,port,*,simulated=False,timeout=.12):
        if simulated is not True or type(port) is not SimulatedWidget:
            raise PermissionError("Physical RDM is locked pending interface acceptance")
        self._initialize(port,timeout)

    def _initialize(self,port,timeout):
        if not .01<=timeout<=.5:
            raise ValueError("Invalid ENTTEC response deadline")
        self.port=port
        self.timeout=timeout
        self.buffer=bytearray()
        self.controller_uid=None
        # What the line did during the last discovery, for the operator and the hardware report.
        self.stats={"branch_requests":0,"answered":0,"collisions":0,"silent":0,"widget_errors":0,
                    "get_requests":0,"get_failed":0}

    def _send(self,label,payload=b""):
        message=widget_packet(label,payload)
        if self.port.write(message)!=len(message):
            raise OSError("Incomplete ENTTEC widget write")

    def _receive(self,deadline):
        # Parse what is already buffered before checking the deadline: a physical
        # serial read can return the reply exactly when the deadline passes.
        while True:
            start=self.buffer.find(0x7e)
            if start<0:
                self.buffer.clear()
            elif start:
                del self.buffer[:start]
            if len(self.buffer)>=4:
                length=int.from_bytes(self.buffer[2:4],"little")
                if length>600:
                    del self.buffer[0]
                    continue
                end=4+length
                if len(self.buffer)>end:
                    if self.buffer[end]!=0xe7:
                        del self.buffer[0]
                        continue
                    label,payload=self.buffer[1],bytes(self.buffer[4:end])
                    del self.buffer[:end+1]
                    return label,payload
            if monotonic()>=deadline:
                return None
            # Read only what is waiting (at least one byte), so a reply shorter than
            # the request size returns as soon as it arrives instead of at the timeout.
            try:
                waiting=int(getattr(self.port,"in_waiting",0) or 0)
            except (OSError,TypeError,ValueError):
                waiting=0
            chunk=self.port.read(max(1,min(waiting,128)))
            if not chunk:
                return None  # nothing arrived within the serial read timeout
            self.buffer.extend(chunk)

    def _query(self,label,payload=b""):
        self._send(label,payload)
        deadline=monotonic()+self.timeout
        while (reply:=self._receive(deadline)) is not None:
            if reply[0]==label:
                return reply[1]
        raise TimeoutError(f"No ENTTEC widget reply for label {label}")

    def probe(self):
        firmware=self._query(3,b"\x00\x00")
        serial=self._query(10)
        if len(firmware)!=5 or len(serial)!=4 or any(n>9 for b in serial for n in (b>>4,b&15)):
            raise ValueError("ENTTEC did not report a valid firmware and case serial")
        major,minor=firmware[1],firmware[0]
        self.controller_uid=None
        if (major,minor)==(2,4):
            self.controller_uid=int.from_bytes(b"EN"+serial[::-1],"big")
        return {"serial":serial[::-1].hex(),"firmware":f"{major}.{minor}",
                "rdm_controller":self.controller_uid is not None}

    def exchange(self,packet):
        if self.controller_uid is None:
            raise PermissionError("Verify the widget RDM firmware before discovery")
        if (len(packet)<26 or packet[:2]!=b"\xcc\x01" or
                int.from_bytes(packet[9:15],"big")!=self.controller_uid or packet[20] not in (0x10,0x20)):
            raise ValueError("Only controller discovery and GET requests are supported")
        discovery=packet[20:23]==b"\x10\x00\x01"
        if discovery:
            # A late reply to the previous branch must not be read as this branch's answer.
            self.buffer.clear()
            try:
                self.port.reset_input_buffer()
            except (AttributeError,OSError):
                pass
        self._send(11 if discovery else 7,packet)
        if not discovery and packet[3:9]==b"\xff"*6:
            return None
        stats=self.stats
        stats["branch_requests" if discovery else "get_requests"]+=1
        # Responders answer a discovery branch within about 3 ms (E1.20); allow for USB latency.
        deadline=monotonic()+(min(self.timeout,DISCOVERY_REPLY_SECONDS) if discovery else self.timeout)
        while (reply:=self._receive(deadline)) is not None:
            label,payload=reply
            if label==12:
                # The widget's own "no RDM response" report: the request went unanswered.
                break
            if label!=5 or len(payload)<1:
                continue
            status,data=payload[0],payload[1:]
            if discovery:
                if data.startswith(b"\xcc") and len(data)>=26:
                    continue                    # a late reply to an earlier request
                if status:
                    # E1.20: anything heard during a discovery branch means at least one
                    # responder answered. A corrupted reply is a collision; split the branch.
                    stats["widget_errors"]+=1
                    stats["collisions"]+=1
                    return data or b"\x00"
                if not data:
                    continue
                stats["answered"]+=1
                return data                      # undecodable data is a collision for the caller
            if status:
                stats["widget_errors"]+=1
                stats["get_failed"]+=1
                return None                     # a corrupted GET reply is retried by the caller
            if data.startswith(b"\xcc") and len(data)>=26 and data[15]==packet[15]:
                return data
        if discovery:
            stats["silent"]+=1
        else:
            stats["get_failed"]+=1
        return None


class SimulatedWidget:
    """Wrap the existing responder bus in USB widget packets, including split reads."""

    def __init__(self,bus,*,firmware=(2,4),serial=b"\x78\x56\x34\x12"):
        self.bus=bus
        self.firmware=firmware
        self.serial=serial
        self.received=bytearray()
        self.short_write=False
        self.receive_status=0

    def write(self,message):
        if self.short_write:
            return len(message)-1
        label,payload=message[1],message[4:-1]
        if label==3:
            self.received.extend(widget_packet(3,bytes(self.firmware[::-1])+b"\x09\x01\x28"))
        elif label==10:
            self.received.extend(widget_packet(10,self.serial))
        elif label in (7,11):
            response=self.bus.exchange(payload)
            if response is not None:
                self.received.extend(widget_packet(5,bytes([self.receive_status])+response))
        return len(message)

    def read(self,count):
        count=min(count,11)
        chunk=bytes(self.received[:count])
        del self.received[:count]
        return chunk
