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
- of these three, the worst line counts when lines have senders of their own (output_lanes);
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
        self.lines = {}                 # name -> [last frame, frames, late, dropped, longest gap] of lines with a sender of their own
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

    def line(self, name, now=None):
        """A line with a sender of its own handed over a frame. The timetable alone would not show that one interface is slow, so
        its lateness counts here as well: late, dropped and the longest gap are never better than those of the worst line."""
        now = self.clock() if now is None else now
        with self._lock:
            mine = self.lines.setdefault(name, [None, 0, 0, 0, 0.0])
            if mine[0] is not None:
                gap = now - mine[0]
                mine[4] = max(mine[4], gap)
                if gap > 1.5 * self.target:
                    mine[2] += 1
                    mine[3] += max(0, round(gap / self.target) - 1)
                self.late, self.dropped = max(self.late, mine[2]), max(self.dropped, mine[3])
                self.max_interval = max(self.max_interval, mine[4])
            mine[0], mine[1] = now, mine[1] + 1

    def line_away(self, name):
        """The line failed (that is counted as an error): the time until it is back is not a late frame."""
        with self._lock:
            if name in self.lines:
                self.lines[name][0] = None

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
                "lines": {name: {"frames": m[1], "late": m[2], "dropped": m[3], "max_interval_ms": round(m[4] * 1000, 1)}
                          for name, m in self.lines.items()},
                "last_error": self.last_error,
                "last_frame_age_ms": round((now - self._last) * 1000, 1) if self._last is not None else None,
                "running_s": round(now - self.started, 1) if self.started is not None else 0.0,
            }
