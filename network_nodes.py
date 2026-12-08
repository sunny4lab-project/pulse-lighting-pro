"""Art-Net node discovery (ArtPoll / ArtPollReply) and network DMX node records.

Discovery sends one ArtPoll packet (a discovery request, never DMX) and lists the
nodes that answer, with the app universes their output ports carry. App universe
u is Art-Net port-address u-1 and sACN universe u (see network_dmx). sACN has no
receiver discovery in E1.31, so sACN receivers are added by unicast IPv4 address.
"""
from dataclasses import dataclass
import ipaddress
import socket
import struct
import time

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

    @property
    def key(self):
        return f"net:{self.protocol}:{self.host}"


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
            if address + 1 <= 256:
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
