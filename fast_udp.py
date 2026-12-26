"""Send many small network frames in one go.

``socket.sendto`` gives Python's interpreter lock away for every packet and has to win it back each time. With 74 universes that
is 74 chances per frame to wait behind the window, and frames came late. Here the system call is made without letting go: a
packet to the network card's queue takes about 5 microseconds and never waits (MSG_DONTWAIT). What cannot be queued at once
goes the ordinary way."""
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
elif sys.platform == "win32":
    try:
        _windows = ctypes.PyDLL("ws2_32", use_last_error=True)
        _send = _windows.sendto
        _send.restype = ctypes.c_int
        _send.argtypes = [ctypes.c_size_t, ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
    except (AttributeError, OSError):
        _send = None
# Do not wait: a flag where there is one; on Windows a socket with a time limit never waits by itself, and ``usable`` asks for one.
_NOW = getattr(socket, "MSG_DONTWAIT", 0)
_FULL = {errno.EAGAIN, errno.EWOULDBLOCK, errno.ENOBUFS, errno.EINTR, 10035, 10055, 10004}


def _error():
    return ctypes.get_last_error() if sys.platform == "win32" else ctypes.get_errno()


def _words(code):
    return ctypes.FormatError(code) if sys.platform == "win32" else os.strerror(code)


def address(host, port):
    """A sockaddr_in as the system wants it."""
    if sys.platform == "darwin":
        return struct.pack("=BBH4s8x", 16, socket.AF_INET, socket.htons(port), socket.inet_aton(host))
    return struct.pack("=HH4s8x", socket.AF_INET, socket.htons(port), socket.inet_aton(host))


def usable(sock):
    return _send is not None and type(sock) is socket.socket and sock.family == socket.AF_INET and (sys.platform != "win32" or sock.gettimeout() is not None)


def send(sock, packets, host, port):
    """Send all; OSError as ``sendto`` would raise it."""
    if not usable(sock):
        for packet in packets:
            sock.sendto(packet, (host, port))
        return
    number, where = sock.fileno(), address(host, port)
    for packet in packets:
        if _send(number, packet, len(packet), _NOW, where, 16) != len(packet):
            code = _error()
            if code in _FULL:
                sock.sendto(packet, (host, port))
            else:
                raise OSError(code, _words(code))


def send_each(sock, packets, port):
    """Send [(packet, (host, address(host, port)))], each to its own receiver. Returns how many the system could not take at once
    and had to be waited for: a full queue is the first sign that a network is too slow."""
    if not usable(sock):
        for packet, (host, _where) in packets:
            sock.sendto(packet, (host, port))
        return 0
    number, waited = sock.fileno(), 0
    for packet, (host, where) in packets:
        if _send(number, packet, len(packet), _NOW, where, 16) != len(packet):
            code = _error()
            if code not in _FULL:
                raise OSError(code, _words(code))
            waited += 1
            sock.sendto(packet, (host, port))
    return waited
