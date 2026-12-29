"""Keep DMX output on time while the console is busy (Phase 4 timing defect).

Codex measured 35 late intervals in 15 s, a 63 ms maximum and an expired heartbeat while the console
was under concurrent load. The output frames are paced by their own thread, so the causes are outside
the frame code: the thread waits for Python's interpreter lock behind the GUI, the operating system
schedules it like any background thread, Windows sleeps in 15.6 ms steps, and macOS App Nap throttles
the timers of an app whose window is covered (the church Mac runs Pulse behind other windows).

While output runs, this module:

* gives the interpreter lock back every 1 ms instead of 5 ms (``sys.setswitchinterval``), so the
  output thread is not kept waiting behind a long GUI redraw;
* raises the output thread's priority: on macOS the real-time class that audio programs use, on Windows "highest".
  macOS "user interactive" was not enough: on a busy Mac, or with the program behind other windows, a 40 ms wait took
  up to 117 ms (diagnose_timing.py on GitHub's Macs), and 40 ms in the real-time class on the same machine;
* on macOS, keeps the program's other threads at a steady priority. The output thread needs Python's lock, and a busy Mac
  takes the processor away from an ordinary thread for up to 20 ms at a time, lock and all: that was the last late frame on
  GitHub's Intel Mac (63 ms), and it repeats on any Mac with more busy programs than processors. A steady thread is not
  pushed back for having worked, so it gives the lock back in time: 58-68 ms at worst before, 40-43 ms after, with 24 busy
  programs on 10 processors. Every thread gets the level of an ordinary front window, far below audio and the system. The
  helpers had a lower one at first (31): the thread that listens to music then lost the processor to other front programs for
  20 to 50 ms while it held the lock (seen twice in a 40-minute test on 28 December 2026, docs/phase8/REPORT.md);
* asks Windows for 1 ms timer resolution (``timeBeginPeriod(1)``); and
* tells macOS the app is doing latency-critical, user-initiated work, so App Nap and timer
  coalescing leave it alone (``NSProcessInfo beginActivityWithOptions:reason:``).

Everything is undone when output stops. Fault detection is untouched: the heartbeat watchdog keeps
its limits, and every call fails soft (the output still runs, with the platform's normal scheduling,
and ``state()`` reports what took effect)."""
import ctypes
import ctypes.util
import sys
import threading
import weakref

_lock = threading.Lock()
_active = 0
_saved_switch = None
_mac_activity = None
_windows_period = False
_report = {}
_realtime = weakref.WeakSet()                   # threads that asked for real time themselves: never touched below
_steadied = weakref.WeakKeyDictionary()         # thread -> (policy, priority) as it was

STEADY_PRIORITY = 47                            # what macOS gives a front window's thread, without the decay: whoever holds the lock needs it

SWITCH_INTERVAL = 0.001

# NSActivityUserInitiated (0x00FFFFFF, which includes NSActivityIdleSystemSleepDisabled, so the Mac
# does not idle-sleep during a show; the display may still sleep) | NSActivityLatencyCritical
# (0xFF00000000, no timer coalescing).
_MAC_OPTIONS = 0x00FFFFFF | 0xFF00000000


def _mac_begin():
    objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
    ctypes.cdll.LoadLibrary(ctypes.util.find_library("Foundation"))
    objc.objc_getClass.restype = ctypes.c_void_p
    objc.objc_getClass.argtypes = [ctypes.c_char_p]
    objc.sel_registerName.restype = ctypes.c_void_p
    objc.sel_registerName.argtypes = [ctypes.c_char_p]
    send = objc.objc_msgSend
    cls = objc.objc_getClass

    def message(receiver, selector, *args, restype=ctypes.c_void_p, argtypes=()):
        send.restype = restype
        send.argtypes = [ctypes.c_void_p, ctypes.c_void_p, *argtypes]
        return send(receiver, objc.sel_registerName(selector), *args)

    info = message(cls(b"NSProcessInfo"), b"processInfo")
    reason = message(cls(b"NSString"), b"stringWithUTF8String:", b"Pulse Lighting Pro DMX output",
                     argtypes=(ctypes.c_char_p,))
    token = message(info, b"beginActivityWithOptions:reason:", ctypes.c_uint64(_MAC_OPTIONS), reason,
                    argtypes=(ctypes.c_uint64, ctypes.c_void_p))
    if not token:
        raise OSError("beginActivityWithOptions returned nothing")
    message(token, b"retain")
    return info, token, message


def _mac_end(activity):
    info, token, message = activity
    message(info, b"endActivity:", token, argtypes=(ctypes.c_void_p,))
    message(token, b"release")


class _Priority(ctypes.Structure):
    _fields_ = [("priority", ctypes.c_int), ("opaque", ctypes.c_char * 4)]


def _pthread():
    libc = ctypes.CDLL(None)
    libc.pthread_setschedparam.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    libc.pthread_getschedparam.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    return libc


def _steady_threads():
    """Give every thread of this program that can hold Python's lock a priority that does not decay. Returns how many."""
    libc, SCHED_RR, done = _pthread(), 2, 0
    for thread in threading.enumerate():
        if not thread.is_alive() or thread in _realtime or thread in _steadied:
            continue
        policy, was = ctypes.c_int(), _Priority()
        wanted = _Priority(STEADY_PRIORITY)
        if libc.pthread_getschedparam(thread.ident, ctypes.byref(policy), ctypes.byref(was)) == 0 \
                and libc.pthread_setschedparam(thread.ident, SCHED_RR, ctypes.byref(wanted)) == 0:
            _steadied[thread] = policy.value, was.priority
            done += 1
    return done


def steady_new_threads():
    """Called now and then while output runs: helper threads come and go (the USB worker every few seconds)."""
    with _lock:
        if _active and type(_report.get("macos_steady_threads")) is int:
            try:
                _report["macos_steady_threads"] += _steady_threads()
            except (AttributeError, OSError, TypeError, ctypes.ArgumentError) as exc:
                _report["macos_steady_threads"] = f"unavailable: {exc}"


def _release_threads():
    libc = _pthread()
    for thread, (policy, priority) in list(_steadied.items()):
        if thread.is_alive() and thread not in _realtime:
            libc.pthread_setschedparam(thread.ident, policy, ctypes.byref(_Priority(priority)))
    _steadied.clear()


def begin_output():
    """Output started. Calling it again while active changes nothing (like settle_memory)."""
    global _active, _saved_switch, _mac_activity, _windows_period
    with _lock:
        if _active:
            return dict(_report)
        _active = 1
        _report.clear()
        _saved_switch = sys.getswitchinterval()
        sys.setswitchinterval(SWITCH_INTERVAL)
        _report["switch_interval_ms"] = SWITCH_INTERVAL * 1000
        if sys.platform == "win32":
            try:
                _windows_period = ctypes.windll.winmm.timeBeginPeriod(1) == 0
                _report["windows_timer_1ms"] = _windows_period
            except (AttributeError, OSError) as exc:
                _report["windows_timer_1ms"] = f"unavailable: {exc}"
        elif sys.platform == "darwin":
            try:
                _mac_activity = _mac_begin()
                _report["macos_app_nap"] = "off while output runs"
            except (AttributeError, OSError, TypeError) as exc:
                _mac_activity = None
                _report["macos_app_nap"] = f"could not be turned off: {exc}"
            try:
                _report["macos_steady_threads"] = _steady_threads()
            except (AttributeError, OSError, TypeError, ctypes.ArgumentError) as exc:
                _report["macos_steady_threads"] = f"unavailable: {exc}"
        return dict(_report)


def end_output():
    global _active, _saved_switch, _mac_activity, _windows_period
    with _lock:
        if not _active:
            return
        _active = 0
        if _saved_switch is not None:
            sys.setswitchinterval(_saved_switch)
            _saved_switch = None
        if _windows_period:
            try:
                ctypes.windll.winmm.timeEndPeriod(1)
            except (AttributeError, OSError):
                pass
            _windows_period = False
        if _mac_activity is not None:
            try:
                _mac_end(_mac_activity)
            except (AttributeError, OSError, TypeError):
                pass
            _mac_activity = None
        if _steadied:
            try:
                _release_threads()
            except (AttributeError, OSError, TypeError, ctypes.ArgumentError):
                pass
        _report.clear()


class _Timebase(ctypes.Structure):
    _fields_ = [("numer", ctypes.c_uint32), ("denom", ctypes.c_uint32)]


def _mac_realtime():
    """Put the calling thread in macOS's time-constraint class; 0 when it took effect.

    The thread says what it needs: a frame about every 40 ms, a few milliseconds of work, soon after it wakes. It sleeps
    between frames, so it cannot starve anything, and macOS itself takes the class away from a thread that never sleeps."""
    libc = ctypes.CDLL(None)
    base = _Timebase()
    if libc.mach_timebase_info(ctypes.byref(base)) != 0 or not base.numer:
        return -1
    ticks = [int(ms * 1_000_000 * base.denom / base.numer) for ms in (40, 5, 10)]      # period, work, due within
    policy = (ctypes.c_uint32 * 4)(*ticks, 1)
    libc.pthread_self.restype = ctypes.c_void_p
    libc.pthread_mach_thread_np.argtypes = [ctypes.c_void_p]
    libc.pthread_mach_thread_np.restype = ctypes.c_uint32
    libc.thread_policy_set.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
    THREAD_TIME_CONSTRAINT_POLICY = 2
    return libc.thread_policy_set(libc.pthread_mach_thread_np(libc.pthread_self()), THREAD_TIME_CONSTRAINT_POLICY,
                                  policy, 4)


def boost_output_thread():
    """Called on the output thread itself when it starts. Returns what took effect."""
    try:
        if sys.platform == "darwin":
            _realtime.add(threading.current_thread())
            refused = _mac_realtime()
            if refused == 0:
                return "macOS real-time"
            libc = ctypes.CDLL(None)
            QOS_CLASS_USER_INTERACTIVE = 0x21
            result = libc.pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0)
            return "macOS QoS user-interactive" if result == 0 else f"QoS refused ({result})"
        if sys.platform == "win32":
            kernel = ctypes.windll.kernel32
            THREAD_PRIORITY_HIGHEST = 2
            ok = kernel.SetThreadPriority(kernel.GetCurrentThread(), THREAD_PRIORITY_HIGHEST)
            return "Windows thread priority highest" if ok else "priority refused"
    except (AttributeError, OSError, TypeError) as exc:
        return f"normal priority ({exc})"
    return "normal priority (Linux: raising it needs administrator rights)"


def state():
    with _lock:
        return {"active": _active, **_report}
