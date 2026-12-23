"""macOS start-up settings that must be in place before the first Tk window.

After a crash or a forced quit, macOS asks "… unexpectedly quit while trying to reopen its windows" before the
application's first window. The question can sit behind other windows, and Pulse does not start until someone
answers it: in a service that is a console that will not open. Pulse has no windows for macOS to restore (its own
recovery offers the autosaved show), so the question is switched off for this process only. Nothing is written to
the user's settings."""
import sys


def skip_reopen_question():
    """True when the setting is in place; False (and harmless) anywhere else."""
    if sys.platform != "darwin":
        return False
    import ctypes
    import ctypes.util
    try:
        ctypes.CDLL(ctypes.util.find_library("Foundation"))
        objc = ctypes.CDLL(ctypes.util.find_library("objc"))
        pointer = ctypes.c_void_p
        objc.objc_getClass.restype = objc.sel_registerName.restype = pointer
        objc.objc_getClass.argtypes = objc.sel_registerName.argtypes = [ctypes.c_char_p]

        def send(target, selector, *arguments, types=(), result=pointer):
            call = ctypes.CFUNCTYPE(result, pointer, pointer, *types)(("objc_msgSend", objc))
            return call(target, objc.sel_registerName(selector), *arguments)

        def cls(name):
            return objc.objc_getClass(name)
        pool = send(send(cls(b"NSAutoreleasePool"), b"alloc"), b"init")
        key = send(cls(b"NSString"), b"stringWithUTF8String:", b"ApplePersistenceIgnoreState", types=(ctypes.c_char_p,))
        yes = send(cls(b"NSNumber"), b"numberWithBool:", True, types=(ctypes.c_bool,))
        values = send(cls(b"NSDictionary"), b"dictionaryWithObject:forKey:", yes, key, types=(pointer, pointer))
        defaults = send(cls(b"NSUserDefaults"), b"standardUserDefaults")
        send(defaults, b"registerDefaults:", values, types=(pointer,), result=None)
        done = bool(send(defaults, b"boolForKey:", key, types=(pointer,), result=ctypes.c_bool))
        send(pool, b"drain", result=None)
        return done
    except (OSError, AttributeError, TypeError):
        return False
