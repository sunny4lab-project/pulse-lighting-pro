"""What the service rehearsal measures at the far end of the output: the light a frame really gives, frame times, write errors.

Only for test tools. Nothing here is used by the lighting program, and nothing here opens an interface.
"""
import array
import threading
import time

import fixture_pixels as fp

UNPLUGGED = -1.0                                            # in the frame record: this write failed


def brightness(channels, address, frame):
    """0-255: the brightest light this fixture gives with this DMX frame; None when it has no light channel that is known.

    A fixture with a dimmer is as bright as its dimmer. One without is as bright as its brightest colour; a bar as its
    brightest segment, and a segment with a dimmer of its own is dark when that dimmer is 0, whatever its colours say."""
    value = lambda offset: frame[address + offset - 2]
    if channels.get("Dimmer"):
        return max(value(channels[n]) for n in ("Dimmer", "DimmerFine") if channels.get(n))
    found, segments = [value(channels[c]) for c in channels if channels[c] and (fp.is_colour(c) if hasattr(fp, "is_colour") else c in fp.COLOURS)], {}
    for name, offset in channels.items():
        match = fp.PIXEL.match(name)
        if match and offset:
            segments.setdefault(match.group(1), {})[match.group(2)] = value(offset)
    for parts in segments.values():
        own = parts.pop("Dimmer", None)
        colour = max(parts.values()) if parts else own
        found.append(colour if own is None else min(own, colour))
    return max(found) if found else None


def last_frames(rig):
    """{universe: the last frame that arrived}, from the pretended USB interfaces and the receivers on this computer."""
    result = {}
    for universe, route in rig.hardware.route_map.items():
        result[int(universe)] = (rig.receivers.frames.get((route["protocol"], int(universe))) if "host" in route
                                 else rig.hardware.widgets[route["port"]].last)
    return result


def light(fixtures, frames):
    """{name: brightness} of every fixture whose light can be judged. A universe that never sent anything is dark."""
    found = {name: brightness(f.channels, f.address, frames.get(f.universe) or bytes(512)) for name, f in fixtures.items()}
    return {name: value for name, value in found.items() if value is not None}


class WriteErrors:
    """Every failed write, sorted into those the unplug test causes and all others.

    Expected is only: the interface that was unplugged, with the message of a missing device, while it is unplugged."""

    def __init__(self, route, message, unplugged):
        self.route, self.message, self.unplugged = route, message, unplugged
        self.expected, self.unexpected, self._lock = 0, [], threading.Lock()

    def add(self, route, message):
        with self._lock:
            if route == self.route and message == self.message and self.unplugged():
                self.expected += 1
            else:
                self.unexpected.append({"at": round(time.time(), 1), "route": route, "message": message[:120]})

    def listen(self, timing_class):
        """From now on every session's errors pass here too. Returns a function that ends it."""
        original = timing_class.error

        def error(timing, route, message, now=None):
            self.add(route, message)
            original(timing, route, message, now)
        timing_class.error = error
        return lambda: setattr(timing_class, "error", original)


class FrameWitness:
    """Writes down when each frame reached the pretended interface and how bright its lights were.

    It does not use the program's own statistics, so observe_rehearsal.py can recalculate them from this record:
    pairs of numbers (seconds, brightness), UNPLUGGED for a failed write."""

    def __init__(self, widget, fixtures, path):
        self.path, self._lock, self._held, self._write = path, threading.Lock(), array.array("d"), widget.write
        lights, self.last = [(f.channels, f.address) for f in fixtures], None
        open(path, "wb").close()

        def write(data):
            dmx = data[1] == 6
            try:
                done = self._write(data)
            except OSError:
                if dmx:
                    self._add(UNPLUGGED)
                raise
            if dmx:
                self._add(max((brightness(c, a, widget.last) or 0 for c, a in lights), default=0))
            return done
        widget.write = write

    def _add(self, value):
        with self._lock:
            self._held.extend((time.perf_counter(), value))

    def flush(self):
        with self._lock:
            held, self._held = self._held, array.array("d")
        with open(self.path, "ab") as out:
            held.tofile(out)
