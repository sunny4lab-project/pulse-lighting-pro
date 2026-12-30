"""The left stick of a game controller, read from the operating system itself: nothing has to be installed.

  macOS     the GameController framework (Xbox, PlayStation, Nintendo and "MFi" controllers). The system gives values only while Pulse is in front
  Windows   XInput (Xbox controllers and those that say they are one)
  Linux     /dev/input/js*

``read`` gives (right, up, fine): -1 to 1 each, and whether the left shoulder key is held. None: no controller. Nothing is ever sent to it."""
import ctypes
import ctypes.util
import glob
import os
import struct
import sys
import time

LOOK_AGAIN = 2.0                                            # seconds between two searches while there is none


class Mac:
    def __init__(self):
        framework = ctypes.util.find_library("GameController")
        if not framework:
            raise OSError("This macOS has no game controller support")
        ctypes.CDLL(framework)
        self.objc = ctypes.CDLL(ctypes.util.find_library("objc"))
        self.objc.objc_getClass.restype = self.objc.sel_registerName.restype = ctypes.c_void_p
        self.objc.objc_getClass.argtypes = self.objc.sel_registerName.argtypes = [ctypes.c_char_p]
        self.controllers = self.objc.objc_getClass(b"GCController")
        if not self.controllers:
            raise OSError("This macOS has no game controller support")
        self.names, self.calls = {}, {}

    def ask(self, thing, what, result=ctypes.c_void_p, *values):
        """One Objective-C message. nil answers nil, as in Objective-C."""
        if not thing:
            return result(0).value
        kinds = tuple(ctypes.c_ulong for _ in values)
        call = self.calls.get((result, kinds))
        if call is None:
            call = self.calls[result, kinds] = ctypes.CFUNCTYPE(result, ctypes.c_void_p, ctypes.c_void_p, *kinds)(("objc_msgSend", self.objc))
        name = self.names.setdefault(what, self.objc.sel_registerName(what.encode()))
        return call(thing, name, *values)

    def find(self):
        found = self.ask(self.controllers, "controllers")
        for index in range(self.ask(found, "count", ctypes.c_ulong) or 0):
            one = self.ask(found, "objectAtIndex:", ctypes.c_void_p, index)
            pad = self.ask(one, "extendedGamepad")
            if pad:
                words = self.ask(self.ask(one, "vendorName"), "UTF8String", ctypes.c_char_p)
                return pad, (words or b"Game controller").decode("utf-8", "replace")
        return None

    def read(self, pad):
        # Asked for anew each time: a controller that was unplugged is no longer in the list.
        now = self.find()
        if now is None:
            return None
        stick = self.ask(now[0], "leftThumbstick")
        value = lambda axis: self.ask(self.ask(stick, axis), "value", ctypes.c_float)
        fine = self.ask(self.ask(now[0], "leftShoulder"), "isPressed", ctypes.c_bool)
        return value("xAxis"), value("yAxis"), bool(fine)


class Windows:
    class Pad(ctypes.Structure):
        _fields_ = [("packet", ctypes.c_uint32), ("buttons", ctypes.c_uint16), ("lt", ctypes.c_uint8), ("rt", ctypes.c_uint8),
                    ("lx", ctypes.c_int16), ("ly", ctypes.c_int16), ("rx", ctypes.c_int16), ("ry", ctypes.c_int16)]
    LEFT_SHOULDER = 0x0100

    def __init__(self):
        for name in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
            try:
                self.call = getattr(ctypes, "WinDLL")(name).XInputGetState
                return
            except (OSError, AttributeError):
                continue
        raise OSError("Windows has no XInput here")

    def state(self, index):
        pad = self.Pad()
        return pad if self.call(index, ctypes.byref(pad)) == 0 else None

    def find(self):
        return next(((index, "Xbox controller") for index in range(4) if self.state(index) is not None), None)

    def read(self, index):
        pad = self.state(index)
        if pad is None:
            return None
        return max(-1.0, pad.lx / 32767), max(-1.0, pad.ly / 32767), bool(pad.buttons & self.LEFT_SHOULDER)


class Linux:
    EVENT = struct.Struct("IhBB")

    def __init__(self, places="/dev/input/js*"):
        self.places, self.file, self.path = places, None, None
        self.axes, self.keys = {}, {}

    def find(self):
        for path in sorted(glob.glob(self.places)):
            try:
                self.file = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                continue
            self.path, self.axes, self.keys = path, {}, {}
            return path, "Game controller"
        return None

    def read(self, _path):
        try:
            for _ in range(256):
                data = os.read(self.file, self.EVENT.size)
                if len(data) < self.EVENT.size:
                    break
                _when, value, kind, number = self.EVENT.unpack(data)
                (self.axes if kind & 2 else self.keys)[number] = value
        except BlockingIOError:
            pass
        except OSError:
            os.close(self.file)
            self.file = None
            return None
        return max(-1.0, self.axes.get(0, 0) / 32767), max(-1.0, -self.axes.get(1, 0) / 32767), bool(self.keys.get(4))


class Gamepad:
    """The first controller there is. A fault of the system's part never reaches the console: it is said in ``problem``."""

    def __init__(self, system=None, clock=time.monotonic):
        self.clock, self.found, self.name, self.problem, self.looked = clock, None, "", "", None
        try:
            self.system = system or (Mac() if sys.platform == "darwin" else Windows() if sys.platform == "win32" else Linux())
        except OSError as exc:
            self.system, self.problem = None, str(exc)

    def read(self):
        if self.system is None:
            return None
        try:
            if self.found is None:
                now = self.clock()
                if self.looked is not None and now - self.looked < LOOK_AGAIN:
                    return None
                self.looked = now
                found = self.system.find()
                if found is None:
                    return None
                self.found, self.name = found
            values = self.system.read(self.found)
        except (OSError, ValueError, ctypes.ArgumentError) as exc:
            self.problem, values = f"{type(exc).__name__}: {exc}", None
        if values is None or any(v != v for v in values[:2]):
            self.found, self.name = None, ""
            return None
        return tuple(max(-1.0, min(1.0, float(v))) for v in values[:2]) + (values[2],)
