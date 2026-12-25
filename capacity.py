"""What limits the size of a show: the protocols and the hardware, never a number chosen by Pulse.

There is no limit here on fixtures, groups, interfaces or nodes. How many lights one computer can carry is measured
(measure_capacity.py), not promised.

  DMX512            512 channels on one line; a light never spans two lines
  Art-Net 4         32,768 universes (15-bit port address; Pulse's universe 1 is Art-Net's 0)
  sACN, E1.31       63,999 universes (1 to 63999)
  USB interface     one line each, any universe number: the number never leaves Pulse
"""
SLOTS = 512
ARTNET_UNIVERSES = 32768
SACN_UNIVERSES = 63999
SHOW_BYTES = 1024 ** 3                                      # a guard against opening something else by mistake. 8,192 lights: 3 MB, and 2 to 3 MB a cue
UNIVERSES = SACN_UNIVERSES                                  # the highest number that any supported route can carry
NETWORK = {"Art-Net": ARTNET_UNIVERSES, "sACN": SACN_UNIVERSES}


def highest(protocol=None):
    return NETWORK.get(protocol, UNIVERSES)


def valid_universe(universe, protocol=None):
    return type(universe) is int and 1 <= universe <= highest(protocol)


def universe_words(protocol=None):
    return f"Choose a universe from 1 to {highest(protocol)}" + (f" ({protocol} has no higher number)" if protocol in NETWORK else "")


def universe_number(value, protocol=None):
    """A checked universe from a typed value; ValueError says what is allowed."""
    try:
        number = int(str(value).strip())
    except ValueError:
        number = 0
    if not valid_universe(number, protocol):
        raise ValueError(universe_words(protocol))
    return number


def universe_list(text, protocol=None):
    """[1, 2, 3, 10] from "1-3, 10"."""
    found = set()
    for part in str(text).replace("–", "-").split(","):
        first, _, last = part.partition("-")
        low = universe_number(first, protocol)
        high = universe_number(last, protocol) if last.strip() else low
        if high < low:
            raise ValueError(f"{part.strip()}: the first universe comes first")
        found.update(range(low, high + 1))
    return sorted(found)


def universe_spans(universes):
    """"1–3, 10" from [1, 2, 3, 10]: short also for hundreds."""
    spans = []
    for u in sorted(universes):
        if spans and u == spans[-1][1] + 1:
            spans[-1][1] = u
        else:
            spans.append([u, u])
    return ", ".join(f"{a}" if a == b else f"{a}–{b}" for a, b in spans)


def occupancy(fixtures, universes=None):
    """{universe: bytearray of 512, 1 where a channel is taken}: only of universes that are used."""
    used = {}
    for f in fixtures:
        if universes is None or f.universe in universes:
            line = used.get(f.universe)
            if line is None:
                line = used[f.universe] = bytearray(SLOTS)
            line[f.address - 1:f.address - 1 + f.footprint] = b"\1" * f.footprint
    return used


def free_place(used, footprint, universe=1, address=1):
    """(universe, address) of the first gap from there on. ``used``: from occupancy(). ValueError when the numbers run out."""
    if not 1 <= footprint <= SLOTS:
        raise ValueError(f"A light uses 1 to {SLOTS} channels")
    gap = bytes(footprint)
    while universe <= UNIVERSES:
        line = used.get(universe)
        at = address - 1 if line is None and address - 1 + footprint <= SLOTS else line.find(gap, address - 1) if line is not None else -1
        if at >= 0:
            return universe, at + 1
        universe, address = universe + 1, 1
    raise ValueError("No universe is left for more lights")
