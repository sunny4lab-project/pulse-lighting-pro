"""One user at a time for the loopback test ports 6454 (Art-Net) and 5568 (sACN).

Tests and checks listen on these ports of 127.0.0.1, and send to them. Two programs at once either cannot start, or, worse, one
sends its frames into the other's receivers and is counted there. Whoever wants the ports takes this lock first and waits
for its turn. It is released when the process ends, however it ends. The console itself never takes it."""
import os
import tempfile
import threading
import time

PORTS = (6454, 5568)
LOCK = os.path.join(tempfile.gettempdir(), "pulse-mock-ports.lock")
WAIT = 180.0                    # longer than any test needs them; a long rehearsal is named in the message
_held = {"handle": None, "count": 0}
_guard = threading.RLock()


class PortsBusy(RuntimeError):
    pass


def acquire(what="a test", wait=WAIT):
    """Take the ports, waiting up to ``wait`` seconds. The same process may take them again; every take needs a release."""
    from qualification import _lock
    with _guard:
        if _held["count"]:
            _held["count"] += 1
            return
        end = time.monotonic() + wait
        while True:
            handle = open(LOCK, "a+")
            if _lock(handle):
                break
            handle.seek(0)
            who = handle.read().strip()
            handle.close()
            if time.monotonic() >= end:
                raise PortsBusy(f"The loopback test ports 6454 and 5568 are in use by {who or 'another check'}. {what} was not started.")
            time.sleep(.1)
        handle.seek(0)
        handle.truncate()
        handle.write(f"{what}, process {os.getpid()}")
        handle.flush()
        _held.update(handle=handle, count=1)


def release():
    with _guard:
        if not _held["count"]:
            return
        _held["count"] -= 1
        if not _held["count"]:
            _held["handle"].close()
            _held["handle"] = None


def hold(test, wait=WAIT):
    """For a unittest.TestCase: the ports are this test's until its clean-up is done."""
    acquire(test.id(), wait)
    test.addCleanup(release)
