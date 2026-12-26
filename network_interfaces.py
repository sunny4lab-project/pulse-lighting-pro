"""This computer's network interfaces: which there are, and their IPv4 address now.

A route names the interface by what stays the same (en5, eth0, on Windows the adapter's identifier), not by its address: that
may change when the network gives out a new one. Only asks this computer; nothing is sent."""
import socket
import struct
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Interface:
    id: str                 # kept with the route
    address: str
    title: str = ""         # for people
    index: int = 0

    @property
    def loopback(self):
        return self.address.startswith("127.")

    @property
    def words(self):
        return f"{self.title or self.id} · {self.address}"


def _unix(only=""):
    import fcntl
    ask, size = (0xC0206921, 32) if sys.platform == "darwin" else (0x8915, 256)          # SIOCGIFADDR
    found = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for index, name in socket.if_nameindex():
            if only and name != only:
                continue
            try:
                answer = fcntl.ioctl(sock, ask, struct.pack(f"{size}s", name.encode()[:15]))
            except OSError:
                continue                                                                  # no IPv4 address: not usable now
            found.append(Interface(name, socket.inet_ntoa(answer[20:24]), name, index))
    return found


def _windows():
    import ctypes
    from ctypes import wintypes

    class Address(ctypes.Structure):
        pass
    Address._fields_ = [("next", ctypes.POINTER(Address)), ("ip", ctypes.c_char * 16), ("mask", ctypes.c_char * 16), ("context", wintypes.DWORD)]

    class Adapter(ctypes.Structure):
        pass
    Adapter._fields_ = [("next", ctypes.POINTER(Adapter)), ("combo", wintypes.DWORD), ("name", ctypes.c_char * 260), ("text", ctypes.c_char * 132),
                        ("length", wintypes.UINT), ("mac", ctypes.c_ubyte * 8), ("index", wintypes.DWORD), ("type", wintypes.UINT), ("dhcp", wintypes.UINT),
                        ("current", ctypes.POINTER(Address)), ("addresses", Address)]
    ask = ctypes.windll.iphlpapi.GetAdaptersInfo
    size = wintypes.ULONG(0)
    ask(None, ctypes.byref(size))
    found = [Interface("loopback", "127.0.0.1", "This computer only", 1)]
    if size.value:
        room = ctypes.create_string_buffer(size.value + 4096)
        size.value += 4096
        if ask(room, ctypes.byref(size)) == 0:
            at = ctypes.cast(room, ctypes.POINTER(Adapter))
            while at:
                one = at.contents
                address = one.addresses.ip.decode("ascii", "replace")
                if address and address != "0.0.0.0":
                    found.append(Interface(one.name.decode("ascii", "replace"), address, one.text.decode("mbcs", "replace"), one.index))
                at = one.next
    return found


def interfaces():
    """Every interface that has an IPv4 address now, this computer's own loopback last."""
    try:
        found = _windows() if sys.platform == "win32" else _unix()
    except (OSError, ImportError, AttributeError):
        found = []
    return sorted(found, key=lambda one: (one.loopback, one.id))


def find(name):
    """The interface with this identifier, or None when it is away or has no address."""
    try:
        found = _windows() if sys.platform == "win32" else _unix(name)
    except (OSError, ImportError, AttributeError):
        return None
    return next((one for one in found if one.id == name), None)


def need(name):
    """``find``, or OSError with words for the operator."""
    found = find(name)
    if found is None:
        raise OSError(f"Network interface {name} is away or has no address")
    return found
