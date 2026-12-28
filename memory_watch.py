"""Says when the computer runs short of memory, before anything breaks. It never stops output and never closes anything. No Tk.

macOS tells programs itself how tight memory is (the colour in Activity Monitor): that word is taken, because "free" memory means
little there. Windows and Linux: what a program could still get. Raspberry Pi: the Linux way."""
import ctypes
import sys

EVERY_SECONDS = 5.0
RAISE_AFTER, CLEAR_AFTER = 2, 6                  # looks in a row: a short peak is no news, and the words do not flicker
LOW, CRITICAL = (.06, 400), (.025, 150)          # share of the computer's memory, and MB: whichever is more
KEEP_UNDO = 10
WORDS = {"low": "COMPUTER MEMORY LOW: close other programs. The show goes on", "critical": "COMPUTER MEMORY ALMOST FULL: close other programs now. The show goes on"}


def _sysctl(name, kind=ctypes.c_int):
    value, size = kind(), ctypes.c_size_t(ctypes.sizeof(kind))
    if ctypes.CDLL(None).sysctlbyname(name, ctypes.byref(value), ctypes.byref(size), None, 0):
        raise OSError(name.decode())
    return value.value


class _Status(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32), *((n, ctypes.c_uint64) for n in (
        "total", "available", "total_page", "available_page", "total_virtual", "available_virtual", "extended"))]


def judge(available, total):
    for word, (share, least) in (("critical", CRITICAL), ("low", LOW)):
        if available < max(share * total, least):
            return word
    return ""


def look():
    """"" (enough), "low" or "critical"; "" as well where the system does not say."""
    try:
        if sys.platform == "darwin":
            return {2: "low", 4: "critical"}.get(_sysctl(b"kern.memorystatus_vm_pressure_level"), "")
        if sys.platform == "win32":
            status = _Status(length=ctypes.sizeof(_Status))
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return ""
            # A program gets no more once the page file is full, however much of the memory itself looks free, and the other way round.
            found = {judge(status.available / 2 ** 20, status.total / 2 ** 20), judge(status.available_page / 2 ** 20, status.total_page / 2 ** 20)}
            return "critical" if "critical" in found else "low" if "low" in found else ""
        with open("/proc/meminfo", encoding="ascii") as file:
            rows = {key: int(rest.split()[0]) / 1024 for key, _, rest in (line.partition(":") for line in file) if rest.split()}
        return judge(rows["MemAvailable"], rows["MemTotal"])
    except (OSError, AttributeError, KeyError, ValueError, IndexError):
        return ""


class Watch:
    def __init__(self, looking=look):
        self.looking, self.state, self.due = looking, "", 0.0
        self._other, self._times = "", 0

    def check(self, now):
        """The new state when it has changed, else None."""
        if now < self.due:
            return None
        self.due = now + EVERY_SECONDS
        found = self.looking()
        if found == self.state:
            self._times = 0
            return None
        self._times = self._times + 1 if found == self._other else 1
        self._other = found
        worse = ("", "low", "critical").index(found) > ("", "low", "critical").index(self.state)
        if self._times < (RAISE_AFTER if worse else CLEAR_AFTER):
            return None
        self.state, self._times = found, 0
        return found

    @property
    def words(self):
        return WORDS.get(self.state, "")


def tick(app, now):
    """About once a second from the console. When it gets tight the show is saved soon; when it is nearly full old undo steps go."""
    changed = app.memory_watch.check(now)
    if changed is None:
        return
    if changed == "low":
        app.autosave_due = min(app.autosave_due or now, now)
        app.session_due = min(app.session_due or now, now)
    elif changed == "critical":
        for stack in (app.history.undo_stack, app.history.redo_stack):
            while len(stack) > KEEP_UNDO:
                stack.popleft()
