"""One network line: a socket of its own, on the interface chosen for it, and what goes through it.

Each line has its own socket, so one that has no way out does not hold up the others, and the interface of one never decides for
another. Multicast leaves only by the interface that was named, one router hop at the most."""
from socket import AF_INET, IP_MULTICAST_IF, IP_MULTICAST_TTL, IPPROTO_IP, SOCK_DGRAM, inet_aton, socket
import sys
import time

import fast_udp
import network_interfaces
import network_route
from network_dmx import artnet_packet, sacn_packet

PORTS = {"Art-Net": 6454, "sACN": 5568}
IP_BOUND_IF = 25                    # macOS: leave by this interface only
DISCOVERY_SECONDS = 10.0            # E1.31, 4.3: a multicast source names its universes this often
ENDINGS = 3                         # E1.31, 6.2.6: packets that say "this source ends here"


class NetworkLine:
    """Writer of an output line (see installation_output.Line)."""

    def __init__(self, route, universes, cid=None, *, name="Pulse Lighting Pro", make=None, clock=time.monotonic):
        network_route.check(route)
        self.route, self.universes, self.cid, self.name, self.clock = dict(route), tuple(sorted(universes)), cid, name, clock
        self.protocol, self.host, self.via, self.priority = network_route.way(route)
        self.multicast = self.host == network_route.MULTICAST
        self._make = make or (lambda: socket(AF_INET, SOCK_DGRAM))
        self._sequence = dict.fromkeys(self.universes, 0)
        self._last = {}
        self._where = {}
        self._next_discovery = 0.0
        self.sock = self.interface = None
        self.packets = self.octets = self.waited = 0
        self.open()

    # ----- the way out -----
    def open(self):
        """A new socket by the interface as it is now; OSError when that is away."""
        self.close()
        self.interface = network_interfaces.need(self.via) if self.via else None
        sock = self._make()
        try:
            sock.settimeout(.05)
            if self.interface is not None:
                here = self.interface
                if sys.platform == "darwin" and here.index:
                    sock.setsockopt(IPPROTO_IP, IP_BOUND_IF, here.index)
                sock.bind((here.address, 0))
                if self.multicast:
                    sock.setsockopt(IPPROTO_IP, IP_MULTICAST_IF, inet_aton(here.address))
                    sock.setsockopt(IPPROTO_IP, IP_MULTICAST_TTL, 0 if here.loopback else 1)
        except BaseException:
            sock.close()
            raise
        self.sock = sock
        hosts = {u: network_route.group(u) if self.multicast else self.host for u in self.universes}
        self._where = {u: (host, fast_udp.address(host, PORTS[self.protocol])) for u, host in hosts.items()}

    def close(self):
        sock, self.sock = self.sock, None
        if sock is not None:
            sock.close()

    def still_there(self):
        """"" while the interface is the one the socket was opened on; else why not. The system may go on taking packets that no
        cable carries any more, so the interface itself is asked about once a second."""
        if not self.via:
            return ""
        now = network_interfaces.find(self.via)
        if now is None:
            return f"Network interface {self.via} is away or has no address"
        if (now.address, now.index) != (self.interface.address, self.interface.index):
            return f"Network interface {self.via} has a new address"
        return ""

    # ----- frames -----
    def _packet(self, universe, frame, ending=False):
        sequence = (self._sequence[universe] + 1) % 256
        if self.protocol == "Art-Net":
            sequence = sequence or 1                    # 0 would switch the order check off
            packet = artnet_packet(universe, frame, sequence)
        else:
            packet = sacn_packet(universe, frame, self.cid, sequence, terminated=ending, priority=self.priority)
        self._sequence[universe] = sequence
        return packet

    def _send(self, packets):
        sock = self.sock
        if sock is None:
            raise OSError("The line is closed")
        self.waited += fast_udp.send_each(sock, packets, PORTS[self.protocol])
        self.packets += len(packets)
        self.octets += sum(len(packet) for packet, _where in packets)

    def send(self, frames):
        self._last = {u: frames[u] for u in self.universes if u in frames}
        self._send([(self._packet(u, frame), self._where[u]) for u, frame in self._last.items()])
        if self.multicast and self.clock() >= self._next_discovery:
            self._next_discovery = self.clock() + DISCOVERY_SECONDS
            self._announce()

    def _announce(self):
        """Tells the network which universes come from here (so that other consoles can warn). Never DMX."""
        from network_nodes import SACN_DISCOVERY_GROUP, sacn_discovery_packet
        where = SACN_DISCOVERY_GROUP, fast_udp.address(SACN_DISCOVERY_GROUP, PORTS["sACN"])
        pages = [self.universes[at:at + 512] for at in range(0, len(self.universes), 512)]
        self._send([(sacn_discovery_packet(self.cid, self.name, page, number, len(pages) - 1), where) for number, page in enumerate(pages)])

    def finish(self):
        """sACN: this source ends here, so a backup console may take over at once instead of after 2.5 s."""
        if self.protocol != "sACN" or not self._last or self.sock is None:
            return
        try:
            for _ in range(ENDINGS):
                self._send([(self._packet(u, frame, ending=True), self._where[u]) for u, frame in self._last.items()])
        except OSError:
            pass                                        # receivers notice by themselves after 2.5 s
