"""Send many small network frames in one go.

``socket.sendto`` gives Python's interpreter lock away for every packet and has to win it back each time. With 74 universes that
is 74 chances per frame to wait behind the window, and frames came late. Here the system call is made without letting go: a
packet to the network card's queue takes about 5 microseconds and never waits (MSG_DONTWAIT). What cannot be queued at once
goes the ordinary way. Not on Windows: there the ordinary way is used."""
import ctypes
import errno
import os
import socket
import struct
import sys

_send = None
if sys.platform in ("darwin", "linux"):
    try:
        _send = ctypes.PyDLL(None, use_errno=True).sendto
        _send.restype = ctypes.c_ssize_t
        _send.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    except (AttributeError, OSError):
        _send = None


def address(host, port):
    """A sockaddr_in as the system wants it."""
    if sys.platform == "darwin":
        return struct.pack("=BBH4s8x", 16, socket.AF_INET, socket.htons(port), socket.inet_aton(host))
    return struct.pack("=HH4s8x", socket.AF_INET, socket.htons(port), socket.inet_aton(host))


def usable(sock):
    return _send is not None and type(sock) is socket.socket and sock.family == socket.AF_INET


def send(sock, packets, host, port):
    """Send all; OSError as ``sendto`` would raise it."""
    if not usable(sock):
        for packet in packets:
            sock.sendto(packet, (host, port))
        return
    number, where = sock.fileno(), address(host, port)
    for packet in packets:
        if _send(number, packet, len(packet), socket.MSG_DONTWAIT, where, 16) != len(packet):
            code = ctypes.get_errno()
            if code in (errno.EAGAIN, errno.EWOULDBLOCK, errno.ENOBUFS, errno.EINTR):
                sock.sendto(packet, (host, port))
            else:
                raise OSError(code, os.strerror(code))


def send_each(sock, packets, port):
    """Send [(packet, (host, address(host, port)))], each to its own receiver. Returns how many the system could not take at once
    and had to be waited for: a full queue is the first sign that a network is too slow."""
    if not usable(sock):
        for packet, (host, _where) in packets:
            sock.sendto(packet, (host, port))
        return 0
    number, waited = sock.fileno(), 0
    for packet, (host, where) in packets:
        if _send(number, packet, len(packet), socket.MSG_DONTWAIT, where, 16) != len(packet):
            code = ctypes.get_errno()
            if code not in (errno.EAGAIN, errno.EWOULDBLOCK, errno.ENOBUFS, errno.EINTR):
                raise OSError(code, os.strerror(code))
            waited += 1
            sock.sendto(packet, (host, port))
    return waited
