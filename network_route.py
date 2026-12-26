"""Where a universe goes over the network: protocol, receiver, the interface it leaves by, and the sACN priority.

Written in one line of text, so it fits where Pulse has always kept a node (net:Art-Net:10.0.0.5):

    net:sACN:10.0.0.5              one receiver, the way this computer's system chooses
    net:sACN:10.0.0.5@en5#120      by interface en5, priority 120
    net:sACN:multicast@en5         every receiver on en5 that listens to the universe

Older versions refuse the longer forms instead of sending somewhere else."""
from ipaddress import IPv4Address
import re

MULTICAST = "multicast"
PRIORITY = 100                      # E1.31: 0 to 200, 100 when nobody chose
NAME = re.compile(r"[\w{}.:-]{1,64}\Z")


def group(universe):
    """The multicast address of a universe (E1.31, 9.3.1)."""
    if not 1 <= universe <= 63999:
        raise ValueError("sACN universes go from 1 to 63999")
    return f"239.255.{universe >> 8}.{universe & 255}"


def priority_number(value):
    try:
        number = int(str(value).strip())
    except ValueError:
        raise ValueError("Priority is a number from 0 to 200") from None
    if not 0 <= number <= 200:
        raise ValueError("Priority is a number from 0 to 200")
    return number


def check(route):
    """ValueError when a network route is not one Pulse may send to. One receiver, or multicast by a named interface."""
    protocol, host, via, priority = route.get("protocol"), route.get("host"), route.get("via", ""), route.get("priority", PRIORITY)
    if protocol not in ("Art-Net", "sACN"):
        raise ValueError("Unknown output protocol")
    if not isinstance(via, str) or via and not NAME.match(via):
        raise ValueError("Choose the network interface from the list")
    if type(priority) is not int or not 0 <= priority <= 200:
        raise ValueError("Priority is a number from 0 to 200")
    if protocol != "sACN" and "priority" in route:
        raise ValueError("Only sACN has a priority")
    if host == MULTICAST:
        if protocol != "sACN":
            raise ValueError("Only sACN has multicast")
        if not via:
            raise ValueError("Choose the network interface for multicast")
        return
    address = IPv4Address(host)
    if address.is_multicast or address.is_unspecified or str(address) == "255.255.255.255":
        raise ValueError("Use an explicit unicast receiver")


def key(protocol, host, via="", priority=PRIORITY):
    return f"net:{protocol}:{host}" + (f"@{via}" if via else "") + (f"#{priority}" if protocol == "sACN" and priority != PRIORITY else "")


def parse(text):
    """The route behind ``key``."""
    _net, protocol, rest = text.split(":", 2)
    rest, _mark, priority = rest.partition("#")
    host, _mark, via = rest.partition("@")
    route = {"protocol": protocol, "host": host}
    if via:
        route["via"] = via
    if priority:
        route["priority"] = priority_number(priority)
    return route


def way(route):
    """What makes two universes share one line."""
    return route["protocol"], route["host"], route.get("via", ""), route.get("priority", PRIORITY)


def words(route):
    """For people: "sACN multicast by en5, priority 120"."""
    host = route["host"]
    text = f"{route['protocol']} {host}" + (f" by {route['via']}" if route.get("via") else "")
    return text + (f", priority {route['priority']}" if route.get("priority", PRIORITY) != PRIORITY else "")
