"""Known USB DMX interfaces that this build does not drive, and how to recognise them.

Supported interfaces are recognised by the protocol families in usb_dmx_families. This
module lists the ones an operator is likely to plug in that have no validated driver, so
the Hardware page can name them and say why, instead of ignoring them.

Matching uses the USB descriptor strings the operating system reports (product,
manufacturer, description) and, where it is unambiguous, the USB vendor/product ID.
Nothing is ever sent to an unsupported interface.

Many of these are not serial ports (uDMX and SIUDI are libusb/HID devices), so the
serial-port list never shows them. ``usb_devices()`` enumerates plain USB devices where
the platform offers a cheap read-only way (pyusb when installed, sysfs on Linux, the
IOUSB registry on macOS); on other systems only serial interfaces are listed.
"""
from dataclasses import dataclass
import glob
import os
import re
import subprocess
import sys

UNSUPPORTED = "Unsupported"


@dataclass(frozen=True)
class KnownInterface:
    name: str
    reason: str
    keywords: tuple = ()          # all must appear (upper-case) in the descriptor text
    excludes: tuple = ()          # none may appear
    usb_id: tuple | None = None   # (vid, pid), only for IDs used by this product alone


# Interfaces with no validated driver in this build. Keep reasons factual and short.
KNOWN_UNSUPPORTED = (
    KnownInterface("Anyma uDMX (and uDMX clones)",
                   "uDMX uses its own libusb control protocol, not a serial widget; no driver in this build",
                   keywords=("UDMX",)),
    KnownInterface("Eurolite USB-DMX512 (non-PRO)",
                   "Not Widget Pro compatible (only the USB-DMX512 PRO is); no driver in this build",
                   keywords=("USB-DMX512",), excludes=("PRO",)),
    KnownInterface("DMX4ALL interface",
                   "DMX4ALL uses its own command protocol; no driver in this build",
                   keywords=("DMX4ALL",)),
    KnownInterface("Nicolaudie / Sunlite SIUDI",
                   "SIUDI interfaces need the manufacturer's closed driver; not supported",
                   keywords=("SIUDI",)),
    KnownInterface("Sunlite interface",
                   "Sunlite interfaces need the manufacturer's closed driver; not supported",
                   keywords=("SUNLITE",)),
    KnownInterface("Chauvet Xpress / ShowXpress interface",
                   "Chauvet's interfaces need the manufacturer's driver; not supported",
                   keywords=("CHAUVET",)),
)


def descriptor_text(manufacturer="", product="", description=""):
    return " ".join(part for part in (manufacturer, product, description) if part).upper()


def unsupported_match(vid=None, pid=None, manufacturer="", product="", description=""):
    """The KnownInterface an unsupported device is, or None."""
    text = descriptor_text(manufacturer, product, description)
    for known in KNOWN_UNSUPPORTED:
        if known.usb_id is not None and (vid, pid) == known.usb_id:
            return known
        if known.keywords and all(word in text for word in known.keywords) \
                and not any(word in text for word in known.excludes):
            return known
    return None


@dataclass(frozen=True)
class UsbDevice:
    """A plain USB device (not necessarily a serial port)."""
    location: str
    vid: int | None
    pid: int | None
    manufacturer: str = ""
    product: str = ""
    serial: str = ""


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read().strip()
    except OSError:
        return ""


def _sysfs_devices(root="/sys/bus/usb/devices"):
    found = []
    for folder in sorted(glob.glob(os.path.join(root, "*"))):
        vid, pid = _read(os.path.join(folder, "idVendor")), _read(os.path.join(folder, "idProduct"))
        if not vid or not pid:
            continue
        try:
            found.append(UsbDevice(f"usb:{os.path.basename(folder)}", int(vid, 16), int(pid, 16),
                                   _read(os.path.join(folder, "manufacturer")), _read(os.path.join(folder, "product")),
                                   _read(os.path.join(folder, "serial"))))
        except ValueError:
            continue
    return found


_IOREG_FIELD = re.compile(r'"(idVendor|idProduct|USB Vendor Name|USB Product Name|USB Serial Number|'
                          r'locationID)" = (.+)$')


def parse_ioreg(text):
    """UsbDevice records from ``ioreg -p IOUSB -l -w0`` output."""
    found, current = [], {}

    def finish():
        if "idVendor" in current and "idProduct" in current:
            found.append(UsbDevice(f"usb:{current.get('locationID', len(found))}", current["idVendor"],
                                   current["idProduct"], current.get("USB Vendor Name", ""),
                                   current.get("USB Product Name", ""), current.get("USB Serial Number", "")))

    for line in text.splitlines():
        if "+-o " in line:
            finish()
            current = {}
            continue
        match = _IOREG_FIELD.search(line.strip())
        if match:
            key, raw = match.groups()
            raw = raw.strip()
            if raw.startswith('"') and raw.endswith('"'):
                current[key] = raw[1:-1]
            else:
                try:
                    current[key] = int(raw, 0)
                except ValueError:
                    current[key] = raw
    finish()
    return found


def _pyusb_devices():
    import usb.core            # optional dependency
    import usb.util
    found = []
    for device in usb.core.find(find_all=True):
        def text(index):
            try:
                return usb.util.get_string(device, index) or "" if index else ""
            except (ValueError, usb.core.USBError, NotImplementedError):
                return ""
        found.append(UsbDevice(f"usb:{device.bus}-{device.address}", device.idVendor, device.idProduct,
                               text(device.iManufacturer), text(device.iProduct), text(device.iSerialNumber)))
    return found


def usb_devices(platform=None, runner=subprocess.run):
    """Plain USB devices, read-only. Returns ([UsbDevice], note)."""
    platform = platform or sys.platform
    try:
        return _pyusb_devices(), ""
    except Exception:            # pyusb missing or no backend: use the platform's own listing
        pass
    if platform.startswith("linux"):
        return _sysfs_devices(), ""
    if platform == "darwin":
        try:
            # Full path and close_fds=False: Python then uses posix_spawn. Its other way, fork, stops every thread
            # while macOS copies the application's memory map (20-37 ms every 16 s while lights run), which could
            # make one DMX frame late. Python's own files are never inherited, so nothing leaks to ioreg.
            result = runner(["/usr/sbin/ioreg", "-p", "IOUSB", "-l", "-w0"], capture_output=True, text=True, timeout=3,
                            close_fds=False)
        except (OSError, subprocess.SubprocessError) as exc:
            return [], f"USB device list unavailable: {exc}"
        return parse_ioreg(result.stdout), ""
    return [], "Non-serial USB interfaces are not listed on this system"


COMPATIBILITY = (
    # (interface, recognised by, output, RDM, evidence)
    ("ENTTEC DMX USB Pro (70304)", "Widget Pro identity (serial, firmware)", "Supported · 1 universe",
     "Discovery and GET on firmware 2.4", "Protocol and mock tests; RDM verified on a physical Pro"),
    ("ENTTEC DMX USB Pro Mk2", "Widget Pro identity", "Supported on port 1", "Not verified in this build",
     "Mock tests"),
    ("DMXking ultraDMX Micro", "DMXking manufacturer and model IDs", "Supported · 1 universe",
     "Not supported (no RDM transport)", "Mock tests"),
    ("Other DMXking widgets (ultraDMX2 PRO …)", "DMXking manufacturer ID", "Port 1 through the Widget Pro driver",
     "Not supported", "Mock tests"),
    ("Eurolite USB-DMX512 PRO and Widget Pro compatibles", "Widget Pro identity", "Supported · 1 universe",
     "Firmware dependent", "Mock tests"),
    ("ENTTEC Open DMX USB and raw FTDI lines", "USB descriptor (no identity protocol)",
     "Open DMX driver (host-timed)", "Not supported", "Mock tests"),
    ("Art-Net nodes", "ArtPoll / ArtPollReply", "Unicast to the node · several universes", "—",
     "UDP loopback"),
    ("sACN (E1.31) receivers", "Entered by IP address; sACN sources found by universe discovery",
     "Unicast · several universes", "—", "UDP loopback"),
) + tuple((known.name, "USB descriptor", UNSUPPORTED, "—", known.reason) for known in KNOWN_UNSUPPORTED)
