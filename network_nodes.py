"""Art-Net node discovery (ArtPoll / ArtPollReply) and network DMX node records.

Discovery sends one ArtPoll packet (a discovery request, never DMX) and lists the
nodes that answer, with the app universes their output ports carry. App universe
u is Art-Net port-address u-1 and sACN universe u (see network_dmx). sACN has no
receiver discovery in E1.31, so sACN receivers are added by unicast IPv4 address.
E1.31 universe discovery (``discover_sacn``) lists other sACN *sources* on the network
and the universes they send, so the operator sees when another console already drives a
universe; it only listens and never sends.
"""
from dataclasses import dataclass
import ipaddress
import socket
import struct
import time

import network_route

ARTNET_PORT = 6454
OP_POLL, OP_POLL_REPLY = 0x2000, 0x2100
HEADER = b"Art-Net\0"


@dataclass(frozen=True)
class NetworkNode:
    protocol: str          # "Art-Net" or "sACN"
    host: str
    name: str = ""
    long_name: str = ""
    oem: str = ""
    universes: tuple = ()  # app universes this node outputs (Art-Net replies only)
    source: str = "Added by operator"
    via: str = ""          # the network interface it is reached by; "" lets the system choose
    priority: int = 100    # sACN: 0 to 200, the highest source wins at the receiver

    @property
    def key(self):
        return network_route.key(self.protocol, self.host, self.via, self.priority)

    @property
    def route(self):
        return network_route.parse(self.key)


def unicast_host(text):
    """Validated unicast IPv4 address text, or ValueError."""
    address = ipaddress.IPv4Address(str(text).strip())
    if address.is_multicast or address.is_unspecified or address.is_loopback or str(address) == "255.255.255.255":
        raise ValueError("Enter the receiver's unicast IPv4 address")
    return str(address)


def artpoll_packet():
    # Flags 0x02: send ArtPollReply when node conditions change; priority 0 (all diagnostics off).
    return HEADER + struct.pack("<H", OP_POLL) + struct.pack(">H", 14) + bytes((0x02, 0))


def parse_artpoll_reply(data):
    """A NetworkNode from an ArtPollReply, or None when the packet is something else."""
    if len(data) < 207 or not data.startswith(HEADER) or struct.unpack_from("<H", data, 8)[0] != OP_POLL_REPLY:
        return None
    host = ".".join(str(b) for b in data[10:14])
    net, sub = data[18] & 0x7F, data[19] & 0x0F
    oem = f"{data[20]:02X}{data[21]:02X}"
    short = data[26:44].split(b"\0")[0].decode("ascii", "replace").strip()
    long_name = data[44:108].split(b"\0")[0].decode("ascii", "replace").strip()
    ports = min(4, struct.unpack_from(">H", data, 172)[0])
    universes = []
    for index in range(ports):
        if data[174 + index] & 0x80:   # port can output DMX from the network
            address = (net << 8) | (sub << 4) | (data[190 + index] & 0x0F)
            universes.append(address + 1)
    try:
        host = unicast_host(host)
    except ValueError:
        return None
    return NetworkNode("Art-Net", host, short, long_name, oem, tuple(sorted(set(universes))), "ArtPoll reply")


def discover_artnet(timeout=2.0, targets=("255.255.255.255",), sock_factory=None, clock=time.monotonic):
    """Send ArtPoll and collect replies for `timeout` seconds. Returns (nodes, note)."""
    sock = sock_factory() if sock_factory else socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    note = ""
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        try:
            sock.bind(("", ARTNET_PORT))     # nodes reply to port 6454
        except OSError:
            sock.bind(("", 0))
            note = "Port 6454 is in use by another Art-Net program: only replies sent back to this port are seen"
        sock.settimeout(.2)
        for target in targets:
            sock.sendto(artpoll_packet(), (target, ARTNET_PORT))
        nodes = {}
        deadline = clock() + timeout
        while clock() < deadline:
            try:
                data, _sender = sock.recvfrom(1024)
            except (socket.timeout, TimeoutError):
                continue
            node = parse_artpoll_reply(data)
            if node is not None:
                nodes[node.host] = node
        return sorted(nodes.values(), key=lambda n: tuple(int(p) for p in n.host.split("."))), note
    finally:
        sock.close()


# ----- sACN universe discovery (E1.31-2016 section 8, listen only) --------------
SACN_PORT = 5568
SACN_DISCOVERY_GROUP = "239.255.250.214"
VECTOR_ROOT_E131_EXTENDED, VECTOR_E131_EXTENDED_DISCOVERY, VECTOR_UNIVERSE_DISCOVERY_LIST = 8, 2, 1
ACN_ID = b"ASC-E1.17\0\0\0"


def sacn_discovery_packet(cid, name, universes, page=0, last=0):
    """A universe discovery packet (used by tests and loopback checks)."""
    universes = sorted(universes)
    listing = b"".join(struct.pack(">H", u) for u in universes)
    layer = struct.pack(">HIBB", 0x7000 | (8 + len(listing)), VECTOR_UNIVERSE_DISCOVERY_LIST, page, last) + listing
    framing = (struct.pack(">HI", 0x7000 | (74 + len(layer)), VECTOR_E131_EXTENDED_DISCOVERY)
               + name.encode("utf-8")[:63].ljust(64, b"\0") + bytes(4) + layer)
    return (struct.pack(">HH", 16, 0) + ACN_ID + struct.pack(">HI", 0x7000 | (22 + len(framing)),
                                                             VECTOR_ROOT_E131_EXTENDED) + cid + framing)


def parse_sacn_discovery(data, sender):
    """(cid hex, source name, universes) from a universe discovery packet, or None."""
    if len(data) < 120 or data[4:16] != ACN_ID:
        return None
    if struct.unpack_from(">I", data, 18)[0] != VECTOR_ROOT_E131_EXTENDED:
        return None
    if struct.unpack_from(">I", data, 40)[0] != VECTOR_E131_EXTENDED_DISCOVERY:
        return None
    if struct.unpack_from(">I", data, 114)[0] != VECTOR_UNIVERSE_DISCOVERY_LIST:
        return None
    cid = data[22:38].hex()
    name = data[44:108].split(b"\0")[0].decode("utf-8", "replace").strip()
    count = (len(data) - 120) // 2
    universes = tuple(u for u in struct.unpack_from(f">{count}H", data, 120) if 1 <= u <= 63999)
    return cid, name, universes


def discover_sacn(timeout=3.0, sock_factory=None, clock=time.monotonic, own_cid=None):
    """Listen for sACN universe discovery for `timeout` seconds (sources announce every 10 s).

    Returns (nodes, note): one NetworkNode per other source, protocol "sACN source". Nothing is sent.
    """
    sock = sock_factory() if sock_factory else socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    note = ""
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("", SACN_PORT))
            membership = socket.inet_aton(SACN_DISCOVERY_GROUP) + socket.inet_aton("0.0.0.0")
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, membership)
        except OSError as exc:
            return [], f"sACN discovery unavailable: {exc}"
        sock.settimeout(.2)
        sources = {}
        deadline = clock() + timeout
        while clock() < deadline:
            try:
                data, sender = sock.recvfrom(1500)
            except (socket.timeout, TimeoutError):
                continue
            parsed = parse_sacn_discovery(data, sender)
            if parsed is None or (own_cid is not None and parsed[0] == own_cid.hex()):
                continue
            cid, name, universes = parsed
            known = sources.get(cid)
            merged = tuple(sorted(set(universes) | set(known.universes if known else ())))
            sources[cid] = NetworkNode("sACN source", sender[0], name, f"CID {cid}", "", merged,
                                       "sACN universe discovery")
        if not sources:
            note = "No other sACN sources announced themselves"
        return sorted(sources.values(), key=lambda n: n.host), note
    finally:
        sock.close()


def hear_priorities(universes, seconds=1.5, sock_factory=None, clock=time.monotonic, interface="0.0.0.0"):
    """{(cid hex, universe): priority} of the sACN sources heard on these universes. Only listens; nothing is sent.

    A source does not say its priority in its announcement, only in the DMX it sends. Twenty universes at the most are joined."""
    import network_route
    universes = sorted(set(universes))[:20]
    found = {}
    if not universes:
        return found
    sock = sock_factory() if sock_factory else socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("", SACN_PORT))
            for universe in universes:
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(network_route.group(universe)) + socket.inet_aton(interface))
        except OSError:
            return found
        sock.settimeout(.2)
        deadline = clock() + seconds
        while clock() < deadline and len(found) < len(universes):
            try:
                data, _sender = sock.recvfrom(1500)
            except (socket.timeout, TimeoutError):
                continue
            if len(data) >= 126 and data[4:16] == ACN_ID and struct.unpack_from(">I", data, 18)[0] == 4 and struct.unpack_from(">I", data, 40)[0] == 2:
                universe = struct.unpack_from(">H", data, 113)[0]
                if universe in universes:
                    found[data[22:38].hex(), universe] = data[108]
        return found
    finally:
        sock.close()
