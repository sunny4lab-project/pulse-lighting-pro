"""Ordinary USB joysticks: flight sticks, and the desk joysticks that steer cameras. Read from the operating system itself, nothing to install.

  macOS     IOKit's HID manager, only devices that call themselves joystick, game pad or multi-axis controller: never a keyboard or a mouse
  Windows   the joystick part of winmm, up to 16 devices
  Linux     /dev/input/js*

``read`` gives {axis: 0 to 1} of the first one, or None. Which axis is which differs from stick to stick: joystick.Learner finds out."""
import ctypes
import ctypes.util
import glob
import os
import struct
import sys
import time

LOOK_AGAIN = 2.0
AXES = {0x30: "x", 0x31: "y", 0x32: "z", 0x33: "rx", 0x34: "ry", 0x35: "rz", 0x36: "slider", 0x37: "dial", 0x38: "wheel"}      # HID usage of the desktop page


class Mac:
    KINDS = (4, 5, 8)                                       # joystick, game pad, multi-axis controller
    UTF8, INT32 = 0x08000100, 3

    def __init__(self):
        cf = self.cf = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
        io = self.io = ctypes.CDLL(ctypes.util.find_library("IOKit"))
        P, L, U = ctypes.c_void_p, ctypes.c_long, ctypes.c_uint32
        for library, name, result, kinds in (
                (cf, "CFRelease", None, (P,)), (cf, "CFRetain", P, (P,)), (cf, "CFStringCreateWithCString", P, (P, ctypes.c_char_p, U)),
                (cf, "CFStringGetCString", ctypes.c_bool, (P, ctypes.c_char_p, L, U)), (cf, "CFNumberCreate", P, (P, L, P)),
                (cf, "CFDictionaryCreateMutable", P, (P, L, P, P)), (cf, "CFDictionarySetValue", None, (P, P, P)),
                (cf, "CFArrayGetCount", L, (P,)), (cf, "CFArrayGetValueAtIndex", P, (P, L)), (cf, "CFSetGetCount", L, (P,)), (cf, "CFSetGetValues", None, (P, P)),
                (io, "IOHIDManagerCreate", P, (P, U)), (io, "IOHIDManagerSetDeviceMatching", None, (P, P)), (io, "IOHIDManagerCopyDevices", P, (P,)),
                (io, "IOHIDDeviceOpen", ctypes.c_int, (P, U)), (io, "IOHIDDeviceClose", ctypes.c_int, (P, U)), (io, "IOHIDDeviceGetProperty", P, (P, P)),
                (io, "IOHIDDeviceCopyMatchingElements", P, (P, P, U)), (io, "IOHIDDeviceGetValue", ctypes.c_int, (P, P, P)),
                (io, "IOHIDElementGetUsagePage", U, (P,)), (io, "IOHIDElementGetUsage", U, (P,)), (io, "IOHIDElementGetType", ctypes.c_int, (P,)),
                (io, "IOHIDElementGetLogicalMin", L, (P,)), (io, "IOHIDElementGetLogicalMax", L, (P,)), (io, "IOHIDValueGetIntegerValue", L, (P,))):
            call = getattr(library, name)
            call.restype, call.argtypes = result, kinds
        self.keys = [ctypes.addressof(ctypes.c_char.in_dll(cf, n)) for n in ("kCFTypeDictionaryKeyCallBacks", "kCFTypeDictionaryValueCallBacks")]
        self.device, self.elements = None, []

    def word(self, text):
        return self.cf.CFStringCreateWithCString(None, text.encode(), self.UTF8)

    def devices(self, kind):
        """Devices of one kind, kept: whoever takes them releases them."""
        cf, io = self.cf, self.io
        manager = io.IOHIDManagerCreate(None, 0)
        wanted = cf.CFDictionaryCreateMutable(None, 0, *self.keys)
        try:
            for name, number in (("DeviceUsagePage", 1), ("DeviceUsage", kind)):
                key, value = self.word(name), cf.CFNumberCreate(None, self.INT32, ctypes.byref(ctypes.c_int32(number)))
                cf.CFDictionarySetValue(wanted, key, value)
                cf.CFRelease(key)
                cf.CFRelease(value)
            io.IOHIDManagerSetDeviceMatching(manager, wanted)
            found = io.IOHIDManagerCopyDevices(manager)
            if not found:
                return []
            count = cf.CFSetGetCount(found)
            values = (ctypes.c_void_p * count)()
            cf.CFSetGetValues(found, values)
            kept = [cf.CFRetain(v) for v in values]
            cf.CFRelease(found)
            return kept
        finally:
            cf.CFRelease(wanted)
            cf.CFRelease(manager)

    def name(self, device):
        key = self.word("Product")
        words, room = self.io.IOHIDDeviceGetProperty(device, key), ctypes.create_string_buffer(256)
        self.cf.CFRelease(key)
        return room.value.decode("utf-8", "replace") if words and self.cf.CFStringGetCString(words, room, 256, self.UTF8) else "USB joystick"

    def find(self):
        self.close()
        for kind in self.KINDS:
            kept = self.devices(kind)
            for device in kept:
                if self.device is None and self.take(device):
                    continue
                self.cf.CFRelease(device)
            if self.device is not None:
                return self.name(self.device)
        return None

    def take(self, device):
        if self.io.IOHIDDeviceOpen(device, 0) != 0:
            return False
        found, elements, seen = self.io.IOHIDDeviceCopyMatchingElements(device, None, 0), [], set()
        for index in range(self.cf.CFArrayGetCount(found) if found else 0):
            element = self.cf.CFArrayGetValueAtIndex(found, index)
            usage = self.io.IOHIDElementGetUsage(element)
            if self.io.IOHIDElementGetUsagePage(element) != 1 or usage not in AXES or not 1 <= self.io.IOHIDElementGetType(element) <= 4 or usage in seen:
                continue
            low, high = self.io.IOHIDElementGetLogicalMin(element), self.io.IOHIDElementGetLogicalMax(element)
            if high > low:
                seen.add(usage)
                elements.append((AXES[usage], self.cf.CFRetain(element), low, high))
        if found:
            self.cf.CFRelease(found)
        if len(elements) < 2:                                # a knob or a pedal alone is no stick
            for _axis, element, _low, _high in elements:
                self.cf.CFRelease(element)
            self.io.IOHIDDeviceClose(device, 0)
            return False
        self.device, self.elements = device, elements
        return True

    def read(self):
        values, box = {}, ctypes.c_void_p()
        for axis, element, low, high in self.elements:
            if self.io.IOHIDDeviceGetValue(self.device, element, ctypes.byref(box)) != 0 or not box.value:
                self.close()                                 # unplugged
                return None
            values[axis] = (self.io.IOHIDValueGetIntegerValue(box) - low) / (high - low)
        return values

    def close(self):
        if self.device is not None:
            for _axis, element, _low, _high in self.elements:
                self.cf.CFRelease(element)
            self.io.IOHIDDeviceClose(self.device, 0)
            self.cf.CFRelease(self.device)
        self.device, self.elements = None, []


class Windows:
    class State(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint32) for n in ("size", "flags", "x", "y", "z", "rz", "u", "v", "buttons", "button", "hat", "a", "b")]
    ALL = 0xFF

    def __init__(self):
        self.call, self.number = getattr(ctypes, "WinDLL")("winmm").joyGetPosEx, None

    def state(self, number):
        state = self.State()
        state.size, state.flags = ctypes.sizeof(state), self.ALL
        return state if self.call(number, ctypes.byref(state)) == 0 else None

    def find(self):
        self.number = next((n for n in range(16) if self.state(n) is not None), None)
        return None if self.number is None else f"USB joystick {self.number + 1}"

    def read(self):
        state = self.state(self.number)
        return None if state is None else {axis: min(1.0, getattr(state, axis) / 65535) for axis in ("x", "y", "z", "rz", "u", "v")}

    def close(self):
        self.number = None


class Linux:
    EVENT = struct.Struct("IhBB")

    def __init__(self, places="/dev/input/js*"):
        self.places, self.file, self.axes = places, None, {}

    def find(self):
        for path in sorted(glob.glob(self.places)):
            try:
                self.file = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                continue
            self.axes = {}
            return self.name(path)
        return None

    @staticmethod
    def name(path):
        try:
            with open(f"/sys/class/input/{os.path.basename(path)}/device/name", encoding="utf-8", errors="replace") as source:
                return source.read(200).strip() or "USB joystick"
        except OSError:
            return "USB joystick"

    def read(self):
        try:
            for _ in range(512):
                data = os.read(self.file, self.EVENT.size)
                if len(data) < self.EVENT.size:
                    break
                _when, value, kind, number = self.EVENT.unpack(data)
                if kind & 2:
                    self.axes[f"a{number}"] = (value + 32768) / 65535
        except BlockingIOError:
            pass
        except OSError:
            self.close()
            return None
        return dict(self.axes)

    def close(self):
        if self.file is not None:
            os.close(self.file)
        self.file = None


class UsbStick:
    """The first joystick there is. A fault of the system's part never reaches the console: it is said in ``problem``."""

    def __init__(self, system=None, clock=time.monotonic):
        self.clock, self.name, self.problem, self.looked, self.there = clock, "", "", None, False
        try:
            self.system = system or (Mac() if sys.platform == "darwin" else Windows() if sys.platform == "win32" else Linux())
        except (OSError, AttributeError, ValueError, TypeError) as exc:
            self.system, self.problem = None, f"This computer cannot read USB joysticks: {exc}"

    def read(self):
        if self.system is None:
            return None
        try:
            if not self.there:
                now = self.clock()
                if self.looked is not None and now - self.looked < LOOK_AGAIN:
                    return None
                self.looked, name = now, self.system.find()
                if name is None:
                    return None
                self.there, self.name = True, str(name)[:120]
            values = self.system.read()
        except (OSError, ValueError, ctypes.ArgumentError) as exc:
            self.problem, values = f"{type(exc).__name__}: {exc}", None
        if values is None or any(v != v for v in values.values()):
            self.there, self.name = False, ""
            return None
        return {axis: max(0.0, min(1.0, float(v))) for axis, v in values.items()}

    def close(self):
        """Switched off: the device is given back to the system."""
        if self.there:
            self.system.close()
        self.there, self.name, self.looked = False, "", None
