"""In-process Art-Net and sACN receiver loopback for preview fixtures."""
from fixture_pixels import layout, merge, physical, real_channels
from output_transport import RoutedOutput


class SimulatedReceivers:
    def __init__(self):
        self.frames = {}

    def sendto(self, packet, address):
        _, port = address
        if port == 6454 and packet[:10] == b"Art-Net\0\0P" and len(packet) == 530:
            universe = int.from_bytes(packet[14:16], "little") + 1
            slots = packet[18:]
            if int.from_bytes(packet[16:18], "big") != len(slots):
                raise ValueError("Invalid ArtDmx length")
            protocol = "Art-Net"
        elif port == 5568 and packet[4:16] == b"ASC-E1.17\0\0\0" and len(packet) == 638:
            universe = int.from_bytes(packet[113:115], "big")
            slots = packet[126:]
            if packet[125] != 0 or int.from_bytes(packet[123:125], "big") != len(slots) + 1:
                raise ValueError("Invalid sACN property values")
            protocol = "sACN"
        else:
            raise ValueError("Unexpected DMX packet")
        self.frames[(protocol, universe)] = slots
        return len(packet)


def _final(levels, intensity, channels):
    """Segments and a calculated dimmer worked out, as the real output does."""
    found = layout(channels)
    if found is None:
        return levels
    values = dict(levels)
    merge(values, found)
    return physical(values, intensity, channels)


def simulate_network(patch, intensity, universes=None):
    """Send both protocols to memory and return decoded slot data."""
    receivers = SimulatedReceivers()
    frames = {}
    for name, fixture in patch.fixtures.items():
        if universes is not None and fixture.universe not in universes:
            continue
        frame = frames.setdefault(fixture.universe, bytearray(512))
        values = _final(patch.levels[name], intensity[name], fixture.channels)
        for attribute, offset in real_channels(fixture.channels).items():
            value = intensity[name] if attribute == "Dimmer" else values[attribute]
            frame[fixture.address + offset - 2] = value
    for protocol in ("Art-Net", "sACN"):
        routes = {universe: (protocol, "192.0.2.1") for universe in frames}
        RoutedOutput(receivers, routes).send(frames)
    return receivers.frames
