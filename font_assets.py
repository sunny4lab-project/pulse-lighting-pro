"""The interface typefaces of the Figma frames, bundled: Inter, and IBM Plex Sans and Mono for the Nocturne look.

Figma 80:1358, 80:1036 and 80:1485 set every text in Inter. The font files ship in ``fonts/Inter``
with their licence (SIL Open Font License 1.1, ``fonts/Inter/LICENSE.txt``), and are registered for
this process only (``fonts/IBMPlex`` in the same way, with the same licence), so the console renders the same type on Windows, macOS and Linux without
installing anything system-wide:

- Windows: ``AddFontResourceExW(..., FR_PRIVATE)`` (private to the process).
- macOS: ``CTFontManagerRegisterFontsForURL(..., kCTFontManagerScopeProcess)``.
- Linux: ``FcConfigAppFontAddFile`` (fontconfig application fonts, used by Tk's Xft).

If registration fails (a missing library, a locked-down system) the console keeps the platform's
interface font; nothing else changes.
"""
import ctypes
import ctypes.util
import os
import sys

FAMILY = "Inter"
FILES = ("Inter-Regular.ttf", "Inter-Medium.ttf", "Inter-SemiBold.ttf", "Inter-Bold.ttf",
         "IBMPlexSans-Regular.ttf", "IBMPlexSans-Medium.ttf", "IBMPlexSans-SemiBold.ttf", "IBMPlexSans-Bold.ttf",
         "IBMPlexMono-Regular.ttf", "IBMPlexMono-Medium.ttf")
_registered = None


def font_folder(family="Inter"):
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "fonts", family)


def font_paths():
    paths = [os.path.join(font_folder("Inter" if name.startswith("Inter") else "IBMPlex"), name) for name in FILES]
    return [path for path in paths if os.path.isfile(path)]


def _windows(paths):
    gdi = ctypes.WinDLL("gdi32")
    FR_PRIVATE = 0x10
    return sum(1 for path in paths if gdi.AddFontResourceExW(ctypes.c_wchar_p(path), FR_PRIVATE, None) > 0)


def _macos(paths):
    core_text = ctypes.CDLL(ctypes.util.find_library("CoreText"))
    core_foundation = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
    create_url = core_foundation.CFURLCreateFromFileSystemRepresentation
    create_url.restype = ctypes.c_void_p
    create_url.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_bool)
    register = core_text.CTFontManagerRegisterFontsForURL
    register.restype = ctypes.c_bool
    register.argtypes = (ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p)
    release = core_foundation.CFRelease
    release.argtypes = (ctypes.c_void_p,)
    done = 0
    for path in paths:
        raw = os.fsencode(path)
        url = create_url(None, raw, len(raw), False)
        if not url:
            continue
        try:
            if register(url, 1, None):            # kCTFontManagerScopeProcess
                done += 1
        finally:
            release(url)
    return done


def _linux(paths):
    name = ctypes.util.find_library("fontconfig")
    if not name:
        return 0
    fontconfig = ctypes.CDLL(name)
    add = fontconfig.FcConfigAppFontAddFile
    add.restype = ctypes.c_int
    add.argtypes = (ctypes.c_void_p, ctypes.c_char_p)
    return sum(1 for path in paths if add(None, os.fsencode(path)))


def register_fonts():
    """Register the bundled Inter files once per process. Returns how many were registered."""
    global _registered
    if _registered is not None:
        return _registered
    paths = font_paths()
    count = 0
    if paths:
        try:
            if sys.platform.startswith("win"):
                count = _windows(paths)
            elif sys.platform == "darwin":
                count = _macos(paths)
            else:
                count = _linux(paths)
        except (OSError, AttributeError, TypeError, ValueError):
            count = 0
    _registered = count
    return count
