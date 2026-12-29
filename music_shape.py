"""What the music is doing over time: speech, music or silence; a build-up; its peak. Plain rules on what music_listen measures.

These are guesses, and each carries how sure it is. They only tell; what follows from them is decided in auto_lights, where a person has
linked them to a scene. Everything kept here has a fixed most: a service of any length needs no more memory than its first minutes."""
from collections import deque

KINDS = ("Silence", "Speech", "Music")
MOMENTS = ("Build-up", "Peak", "Speech", "Music", "Silence")            # the words a link may name
STANDS = 3.0                                                # seconds a new answer must stand
LOOK_BACK = 10.0                                            # a build-up is looked for in this time
STEPS, EACH, RISES = 5, .7, 6.0                             # in so many steps, each louder by so many dB, all in all by so many
PEAK = .85
AFTER_BUILD = 12.0                                          # a peak belongs to the build-up that ended at most this long ago
AGAIN = 20.0                                                # the same moment is not told twice within this time
MOST = 200                                                  # lines of the history


def _ramp(value, low, high):
    return max(0.0, min(1.0, (value - low) / (high - low)))


def weigh(heard):
    """{kind: 0 to 1} for one report of MusicListener."""
    if heard["silent"]:
        return {"Silence": 1.0, "Speech": 0.0, "Music": 0.0}
    beat = _ramp(heard["sure"], .25, .55)
    speech = _ramp(heard["pauses"], .06, .2) * _ramp(heard["voice"], .3, .55) * (1 - beat)
    held = 1 - _ramp(heard["pauses"], .02, .12)               # sound without a break: a pad or an organ is music without a beat
    return {"Silence": 0.0, "Speech": speech, "Music": max(beat, .7 * held * (1 - speech))}


class Shape:
    def __init__(self):
        self.kind, self.sure = None, 0.0
        self.building = False
        self.history = deque(maxlen=MOST)                   # (when, what, how sure)
        self._next = self._since = None
        self._past = deque(maxlen=600)                      # (when, loudness in dB)
        self._built, self._told = None, {}

    def _tell(self, what, sure, now, found):
        if now - self._told.get(what, -1e9) >= AGAIN:
            self._told[what] = now
            self.history.append((now, what, round(sure, 2)))
            found.append(what)

    def hear(self, heard, now):
        """The moments that began now, usually none. ``heard``: MusicListener.report, some times a second."""
        found = []
        if self._past and not 0 <= now - self._past[-1][0] <= 5:         # the input was away: nothing is compared across the gap
            self._past.clear()
            self.building, self._built, self._next = False, None, None
        weights = weigh(heard)
        first = max(KINDS, key=weights.get)
        self.sure = weights.get(self.kind, 0.0)
        if first == self.kind or weights[first] < .3:
            self._next = None
        elif first != self._next:
            self._next, self._since = first, now
        elif now - self._since >= STANDS:
            self.kind, self.sure, self._next = first, weights[first], None
            self._tell(first, self.sure, now, found)
        self._past.append((now, heard["level"]))
        while now - self._past[0][0] > LOOK_BACK:
            self._past.popleft()
        self._rise(heard, now, found)
        return found

    def _rise(self, heard, now, found):
        """A build-up: every two seconds of the last ten are louder than the two before. A band that simply starts is one step, not five.
        Loudness, not ``strength``: that compares with the loudest moment so far, which in a build-up is always now."""
        if heard["sure"] < .3 or now - self._past[0][0] < LOOK_BACK * .9:
            self.building = False
            return
        parts = [[] for _ in range(STEPS)]
        for at, level in self._past:
            parts[min(STEPS - 1, int((at - self._past[0][0]) / LOOK_BACK * STEPS))].append(level)
        if not all(parts):
            return
        means = [sum(part) / len(part) for part in parts]
        self.building = all(b >= a + EACH for a, b in zip(means, means[1:])) and means[-1] - means[0] >= RISES
        if self.building:
            self._built = now
            self._tell("Build-up", heard["sure"], now, found)
        if heard["strength"] >= PEAK and self._built is not None and now - self._built <= AFTER_BUILD and not self.building:
            self._built = None
            self._tell("Peak", heard["sure"], now, found)
