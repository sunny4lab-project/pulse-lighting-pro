"""Frame timing and error statistics for the output worker (no Tk, no I/O).

The output worker calls ``record()`` after every frame it hands to the transports and
``error()`` when a route's write fails. The Hardware page reads ``summary()``. Recording
is a few arithmetic operations and a bounded deque append, so it costs nothing measurable
at 25–44 Hz.

Terms (as shown to the operator):
- rate: frames handed to the transports per second over the recent window;
- interval / jitter: mean and standard deviation of the time between frames;
- late: frames that came more than 1.5 × the target interval after the previous one;
- dropped: whole frame slots skipped (an interval of 3 × target counts 2 dropped);
- write errors: transport writes that raised, per route.
These are host-side figures. Whether a fixture received a frame is not observable on DMX.
"""
from collections import deque
from threading import Lock
import math
import time

WINDOW = 200


class FrameTiming:
    def __init__(self, interval, clock=time.perf_counter, window=WINDOW):
        self.target = float(interval)
        self.clock = clock
        self._lock = Lock()
        self._intervals = deque(maxlen=window)
        self._last = None
        self.started = None
        self.frames = 0
        self.late = 0
        self.dropped = 0
        self.max_interval = 0.0
        self.route_errors = {}
        self.route_frames = {}
        self.last_error = ""
        self.last_error_at = None

    def record(self, now=None, routes=()):
        now = self.clock() if now is None else now
        with self._lock:
            if self.started is None:
                self.started = now
            if self._last is not None:
                gap = now - self._last
                self._intervals.append(gap)
                self.max_interval = max(self.max_interval, gap)
                if gap > 1.5 * self.target:
                    self.late += 1
                    self.dropped += max(0, round(gap / self.target) - 1)
            self._last = now
            self.frames += 1
            for route in routes:
                self.route_frames[route] = self.route_frames.get(route, 0) + 1

    def error(self, route, message, now=None):
        with self._lock:
            self.route_errors[route] = self.route_errors.get(route, 0) + 1
            self.last_error = f"{route}: {message}"
            self.last_error_at = self.clock() if now is None else now

    def summary(self, now=None):
        now = self.clock() if now is None else now
        with self._lock:
            intervals = list(self._intervals)
            mean = sum(intervals) / len(intervals) if intervals else None
            jitter = (math.sqrt(sum((g - mean) ** 2 for g in intervals) / len(intervals))
                      if intervals else None)
            return {
                "target_hz": round(1 / self.target, 1),
                "rate_hz": round(1 / mean, 1) if mean else None,
                "interval_ms": round(mean * 1000, 2) if mean else None,
                "jitter_ms": round(jitter * 1000, 2) if jitter is not None else None,
                "max_interval_ms": round(self.max_interval * 1000, 1),
                "frames": self.frames,
                "late": self.late,
                "dropped": self.dropped,
                "write_errors": sum(self.route_errors.values()),
                "route_errors": dict(self.route_errors),
                "route_frames": dict(self.route_frames),
                "last_error": self.last_error,
                "last_frame_age_ms": round((now - self._last) * 1000, 1) if self._last is not None else None,
                "running_s": round(now - self.started, 1) if self.started is not None else 0.0,
            }
