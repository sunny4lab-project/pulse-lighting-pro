"""RDM packet discovery over an injected, half-duplex exchange callable."""
import struct

from rdm_protocol import decode_discovery, request, uid_bytes, unique_branch
from usb_discovery import device_info

BROADCAST = (1 << 48) - 1
MUTE, UNMUTE = 2, 3
DEVICE_INFO, MODEL_DESCRIPTION, MANUFACTURER_LABEL = 0x0060, 0x0080, 0x0081
SUPPORTED_PARAMETERS, SOFTWARE_VERSION_LABEL = 0x0050, 0x00C0
PERSONALITY_DESCRIPTION, SENSOR_DEFINITION, SENSOR_VALUE = 0x00E1, 0x0200, 0x0201
DMX_START_ADDRESS, IDENTIFY_DEVICE = 0x00F0, 0x1000
DEVICE_INFO_FORMAT = ">HHHIHBBHHB"


class RdmDiscovery:
    """The exchange receives wire bytes and returns reply bytes or None on silence."""

    def __init__(self, source_uid, exchange):
        uid_bytes(source_uid)
        if source_uid == BROADCAST:
            raise ValueError("Controller UID cannot be broadcast")
        self.source = source_uid
        self.exchange = exchange
        self.transaction = -1
        self.passes = 0
        self.collisions = 0
        self.unresolved = []
        self.interrupted = ""
        self.silent_retries = 0

    def _next(self):
        self.transaction = (self.transaction + 1) % 256
        return self.transaction

    def _command(self, uid, command, pid, data=b""):
        transaction = self._next()
        reply = self.exchange(request(uid, self.source, transaction, command, pid, data))
        if uid == BROADCAST or reply is None:
            return None
        reply = bytes(reply)
        if (len(reply) < 26 or reply[:2] != b"\xcc\x01" or reply[2] + 2 != len(reply)
                or reply[2] != 24 + reply[23] or reply[3:9] != uid_bytes(self.source)
                or reply[9:15] != uid_bytes(uid) or reply[15] != transaction
                or reply[16] != 0 or reply[18:20] != b"\0\0"
                or reply[20] != command + 1 or reply[21:23] != pid.to_bytes(2, "big")
                or sum(reply[:-2]) & 65535 != int.from_bytes(reply[-2:], "big")):
            raise ValueError("Invalid RDM acknowledgment")
        return reply[24:-2]

    def _unmute_all(self, times=3):
        # Broadcast requests get no reply, so a lost one cannot be detected: send it a few times.
        # Fixtures left muted by an interrupted scan would otherwise stay silent (0 found).
        for _ in range(times):
            self._command(BROADCAST, 0x10, UNMUTE)

    def discover_uids(self, limit=1024, max_queries=65536, max_passes=4, silent_retries=2):
        if type(limit) is not int or limit < 1 or type(max_queries) is not int or max_queries < 1:
            raise ValueError("Discovery limits must be positive integers")
        found = set()
        self.queries = 0
        self.passes = 0
        self.collisions = 0
        self.unresolved = []
        self.interrupted = ""
        self.silent_retries = 0
        try:
            self._unmute_all()
            # Responders already found stay muted, so each further pass only hears those a
            # collision or a lost reply hid. Stop after a pass that adds nothing and heard
            # nothing it could not resolve; a pass that heard responders but found none
            # (replies lost on the line) is repeated.
            for _ in range(max_passes + silent_retries):
                if self.passes >= max_passes:
                    break
                self.passes += 1
                before, collisions, queries_before = len(found), self.collisions, self.queries
                try:
                    self._discovery_pass(found, limit, max_queries)
                except (OSError, TimeoutError, RuntimeError) as exc:
                    # Keep every responder already found; report why the scan stopped early.
                    self.interrupted = str(exc) or type(exc).__name__
                    break
                heard_unresolved = self.collisions > collisions and len(found) == before
                if not found and self.queries == queries_before + 1 and self.silent_retries < silent_retries:
                    # The whole line was silent on the very first branch (seen once on the Mac
                    # Mini just after the port opened, 0 of 8 fixtures found): un-mute again and
                    # repeat instead of reporting an empty line. Not counted as a pass.
                    self.silent_retries += 1
                    self.passes -= 1
                    self._unmute_all()
                    continue
                if len(found) == before and not heard_unresolved:
                    break
        finally:
            try:
                self._unmute_all()
            except OSError:
                pass                          # responders unmute themselves on the next scan
        return sorted(found)

    def _discovery_pass(self, found, limit, max_queries):
        pending = [(0, BROADCAST - 1)]
        while pending:
            lower, upper = pending.pop()
            self.queries += 1
            if self.queries > max_queries:
                raise RuntimeError("RDM discovery query budget exhausted")
            for _ in range(2):                    # as in the physically verified PR #15
                reply = self.exchange(unique_branch(self.source, self._next(), lower, upper))
                if reply is not None:
                    break
            if reply is None:
                continue
            try:
                uid = decode_discovery(reply)
                if not lower <= uid <= upper or uid in found or uid == self.source:
                    raise ValueError("Unexpected discovery UID")
                for _ in range(3):
                    ack = self._command(uid, 0x10, MUTE)
                    if ack is not None and len(ack) in (2, 8):
                        break
                else:
                    raise ValueError("Responder failed to acknowledge mute")
            except ValueError:
                self.collisions += 1
                if lower == upper:
                    # A single UID that keeps answering unreadably: note it, keep searching.
                    self.unresolved.append(lower)
                    continue
                middle = (lower + upper) // 2
                pending.extend(((middle + 1, upper), (lower, middle)))
                continue
            found.add(uid)
            if len(found) > limit:
                raise RuntimeError("RDM discovery responder limit exceeded")
            # A valid response can hide a second responder. Recheck after muting.
            pending.append((lower, upper))

    def device_info(self, uid):
        for _ in range(3):
            payload = self._command(uid, 0x20, DEVICE_INFO)
            if payload is not None:
                break
        if payload is None:
            raise TimeoutError(f"No DEVICE_INFO reply from {uid:012X}")
        info = device_info(payload)
        info["manufacturer_id"] = uid >> 32
        for key, pid in (("manufacturer", MANUFACTURER_LABEL), ("model", MODEL_DESCRIPTION),
                         ("firmware_label", SOFTWARE_VERSION_LABEL)):
            try:
                label = self._command(uid, 0x20, pid)
            except ValueError:
                label = None
            info[key] = label.rstrip(b"\0").decode("utf-8", "replace") if label else ""
        try:
            payload = self._command(uid, 0x20, SUPPORTED_PARAMETERS)
            info["supported_parameters"] = (
                [pid for (pid,) in struct.iter_unpack(">H", payload)] if payload is not None else None
            )
        except (ValueError, struct.error):
            info["supported_parameters"] = None
        return info

    def personality_description(self,uid,personality,footprint):
        if uid==BROADCAST or not 1<=personality<=255:
            return None
        payload=self._command(uid,0x20,PERSONALITY_DESCRIPTION,bytes([personality]))
        if payload is None:
            return None
        if not 3<=len(payload)<=35 or payload[0]!=personality or int.from_bytes(payload[1:3],"big")!=footprint:
            raise ValueError("RDM personality description disagrees with device information")
        return payload[3:].rstrip(b"\0").decode("utf-8","replace")

    def sensor_definition(self,uid,sensor):
        if uid==BROADCAST or type(sensor) is not int or not 0<=sensor<=254:
            raise ValueError("A sensor query requires a unicast UID and sensor index 0–254")
        payload=self._command(uid,0x20,SENSOR_DEFINITION,bytes([sensor]))
        if payload is None:
            return None
        if not 13<=len(payload)<=45 or payload[0]!=sensor:
            raise ValueError("Invalid RDM sensor definition reply")
        keys=("type","unit","prefix","range_min","range_max","normal_min","normal_max","recording")
        values=struct.unpack(">BBBhhhhB",payload[1:13])
        return dict(zip(keys,values)) | {"label":payload[13:].rstrip(b"\0").decode("utf-8","replace")}

    def sensor_value(self,uid,sensor):
        if uid==BROADCAST or type(sensor) is not int or not 0<=sensor<=254:
            raise ValueError("A sensor query requires a unicast UID and sensor index 0–254")
        payload=self._command(uid,0x20,SENSOR_VALUE,bytes([sensor]))
        if payload is None:
            return None
        if len(payload)!=9 or payload[0]!=sensor:
            raise ValueError("Invalid RDM sensor value reply")
        return dict(zip(("present","minimum","maximum","recorded"),struct.unpack(">hhhh",payload[1:])))

    def configure_simulated(self,uid,*,authorize,address=None,identify=None):
        if (type(getattr(self.exchange,"__self__",None)) is not SimulatedRdmBus
                or getattr(self.exchange,"__func__",None) is not SimulatedRdmBus.exchange
                or authorize() is not True):
            raise PermissionError("Configuration requires explicit authorization and a simulated RDM bus")
        if uid==BROADCAST or (address is None)==(identify is None):
            raise ValueError("Choose one unicast configuration operation")
        if address is not None:
            footprint=self.device_info(uid)["footprint"]
            if type(address) is not int or not 1<=address<=513-footprint:
                raise ValueError("DMX address does not fit the fixture footprint")
            pid,data=DMX_START_ADDRESS,address.to_bytes(2,"big")
        else:
            if type(identify) is not bool:
                raise ValueError("Identify must be on or off")
            pid,data=IDENTIFY_DEVICE,bytes([identify])
        if self._command(uid,0x30,pid,data)!=b"":
            raise TimeoutError("RDM configuration was not acknowledged")


class SimulatedRdmBus:
    """Communicates through packets while modeling silence, mute and collisions."""

    def __init__(self, fixtures):
        self.fixtures = dict(fixtures)
        self.muted = set()
        self.collisions = 0
        self.commands = []                 # (command class, pid) of every unicast request, for tests
        self._overflow = {}

    def exchange(self, packet):
        destination = int.from_bytes(packet[3:9], "big")
        command = packet[20]
        pid = int.from_bytes(packet[21:23], "big")
        if command == 0x10 and pid == 1 and destination == BROADCAST:
            lower = int.from_bytes(packet[24:30], "big")
            upper = int.from_bytes(packet[30:36], "big")
            uids = [uid for uid in self.fixtures if lower <= uid <= upper and uid not in self.muted]
            if not uids:
                return None
            if len(uids) > 1:
                self.collisions += 1
                return b"\xfe\xaa"
            encoded = bytes(part for value in uid_bytes(uids[0]) for part in (value | 0xaa, value | 0x55))
            checksum = sum(encoded).to_bytes(2, "big")
            return b"\xfe" * 7 + b"\xaa" + encoded + bytes(
                part for value in checksum for part in (value | 0xaa, value | 0x55))
        if destination == BROADCAST and command == 0x10 and pid == UNMUTE:
            self.muted.clear()
            return None
        if destination not in self.fixtures:
            return None
        circuit_fixture = self.fixtures[destination]
        self.commands.append((command, pid))
        response_type = 0
        if command == 0x10 and pid == MUTE:
            self.muted.add(destination)
            data = b"\0\0"
        elif command == 0x20 and pid == DEVICE_INFO:
            data = struct.pack(DEVICE_INFO_FORMAT, 0x0100, circuit_fixture["model_id"], 0, 1,
                               circuit_fixture["footprint"], circuit_fixture.get("personality", 1),
                               circuit_fixture.get("personality_count", 1), circuit_fixture["address"], 0,
                               len(circuit_fixture.get("sensors", ())))
        elif command == 0x20 and pid == SENSOR_VALUE and packet[23] == 1:
            sensor=packet[24]
            values=circuit_fixture.get("sensors", ())
            if sensor>=len(values):
                return None
            data=struct.pack(">Bhhhh",sensor,*values[sensor])
        elif command==0x20 and pid==SENSOR_DEFINITION and packet[23]==1:
            sensor=packet[24]
            definition=circuit_fixture.get("sensor_definitions",{}).get(sensor)
            if definition is None:
                return None
            fields,label=definition
            data=struct.pack(">BBBBhhhhB",sensor,*fields)+label.encode()[:32]
        elif command==0x20 and pid==PERSONALITY_DESCRIPTION and packet[23]==1:
            number=packet[24]
            mode=circuit_fixture.get("personality_names",{}).get(number)
            if mode is None:
                return None
            data=struct.pack(">BH",number,circuit_fixture["footprint"])+mode.encode()[:32]
        elif command == 0x30 and pid == DMX_START_ADDRESS and packet[23] == 2:
            address=int.from_bytes(packet[24:26],"big")
            if not 1<=address<=513-circuit_fixture["footprint"]:
                return None
            circuit_fixture["address"]=address
            data=b""
        elif command == 0x30 and pid == IDENTIFY_DEVICE and packet[23] == 1 and packet[24] in (0,1):
            circuit_fixture["identified"]=bool(packet[24])
            data=b""
        elif command == 0x20 and pid in (MODEL_DESCRIPTION, MANUFACTURER_LABEL, SOFTWARE_VERSION_LABEL):
            label_key = {MODEL_DESCRIPTION: "model", MANUFACTURER_LABEL: "manufacturer",
                         SOFTWARE_VERSION_LABEL: "firmware_label"}[pid]
            data = circuit_fixture.get(label_key, "").encode()[:32]
        elif command == 0x20 and pid == SUPPORTED_PARAMETERS and not (
                circuit_fixture.get("supported_parameters") is None and circuit_fixture.get("nack_unknown")):
            capabilities = circuit_fixture.get("supported_parameters")
            if capabilities is None:
                return None
            data = b"".join(pid.to_bytes(2, "big") for pid in capabilities)
        elif command == 0x20 and pid in (0x0070, 0x0120, 0x0121, 0x0122) and pid in circuit_fixture.get(
                "supported_parameters", ()):
            slots = circuit_fixture.get("slots", [])          # (type, label id, description, default)
            if pid == 0x0070:
                data = b"".join(code.to_bytes(2, "big") for code in circuit_fixture.get("product_details", []))
            elif pid == 0x0120:
                data = b"".join(struct.pack(">HBH", offset, kind, label)
                                for offset, (kind, label, _text, _value) in enumerate(slots))
            elif pid == 0x0122:
                data = b"".join(struct.pack(">HB", offset, value) for offset, (_k, _l, _t, value) in enumerate(slots))
            else:
                offset = int.from_bytes(packet[24:26], "big")
                if offset >= len(slots):
                    data, response_type = (0x0006).to_bytes(2, "big"), 2
                else:
                    data = offset.to_bytes(2, "big") + slots[offset][2].encode()[:32]
            chunk = circuit_fixture.get("overflow")
            if chunk and len(data) > chunk and response_type == 0:
                sent = self._overflow.get((destination, pid), 0)
                if sent + chunk < len(data):
                    self._overflow[(destination, pid)] = sent + chunk
                    data, response_type = data[sent:sent + chunk], 3
                else:
                    self._overflow.pop((destination, pid), None)
                    data = data[sent:]
        elif command == 0x20 and circuit_fixture.get("nack_unknown"):
            data, response_type = (0x0000).to_bytes(2, "big"), 2       # NACK: unknown PID
        else:
            return None
        response = (bytes((0xcc, 1, 24 + len(data))) + packet[9:15] + packet[3:9]
                    + bytes((packet[15], response_type, 0, 0, 0, command + 1)) + packet[21:23]
                    + bytes((len(data),)) + data)
        return response + (sum(response) & 65535).to_bytes(2, "big")
