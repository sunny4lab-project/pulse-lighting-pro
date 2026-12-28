"""Which part of a service does it sound like: praise, worship, prayer, sermon or a transition? Plain rules on what music_listen measures.

These are rules a person can read, not artificial intelligence, and they are a guess: nobody can hear from loudness and rhythm alone whether a
quiet song is worship or a prayer over a piano. So every answer carries how sure it is and why, it changes slowly, and what it leads to is
decided in auto_lights: by default it only proposes."""
from collections import deque

KINDS = ("Praise", "Worship", "Prayer", "Sermon", "Transition")
MEMORY_SECONDS = 12.0
CHANGE_SECONDS = 8.0                                        # a new answer must stand this long
CLEAR = .12                                                 # and be this much better than the next one


def _ramp(value, low, high):
    """0 below ``low``, 1 above ``high``; the other way round when low > high."""
    return max(0.0, min(1.0, (value - low) / (high - low)))


def weigh(heard):
    """{kind: 0 to 1} for one report of MusicListener."""
    if heard["silent"]:
        return {"Praise": 0.0, "Worship": 0.0, "Prayer": .1, "Sermon": .1, "Transition": 1.0}
    beat = _ramp(heard["sure"], .3, .6)
    fast = _ramp(heard["bpm"] or 0, 92, 116)
    strong = _ramp(heard["strength"], .45, .8)
    speech = _ramp(heard["pauses"], .06, .2) * _ramp(heard["voice"], .35, .6) * (1 - beat)
    soft = _ramp(heard["strength"], .6, .3)
    return {"Praise": beat * fast * (.4 + .6 * strong), "Worship": beat * (1 - fast * (.4 + .6 * strong)) * (.6 + .4 * (1 - speech)),
            "Prayer": (1 - beat) * (.35 + .5 * soft) * (1 - .7 * speech), "Sermon": speech * (1 - .4 * soft), "Transition": .15 * (1 - beat)}


def why(kind, heard):
    bpm = f"{heard['bpm']:.0f} beats a minute" if heard["bpm"] else "no steady beat"
    return {"Praise": f"{bpm}, strong", "Worship": f"{bpm}, calmer", "Prayer": "no steady beat, soft", "Sermon": "one voice with pauses, no beat",
            "Transition": "nearly silent" if heard["silent"] else "nothing clear"}[kind]


class Atmosphere:
    def __init__(self):
        self.past = deque()
        self.kind, self.since, self.sure, self.reason = None, None, 0.0, ""
        self._next, self._next_since = None, None

    def hear(self, heard, now):
        """Returns the new kind when it has changed, else None. ``heard``: MusicListener.report, some times a second."""
        self.past.append((now, weigh(heard)))
        while self.past and now - self.past[0][0] > MEMORY_SECONDS:
            self.past.popleft()
        mean = {kind: sum(w[kind] for _t, w in self.past) / len(self.past) for kind in KINDS}
        first, second = sorted(mean, key=mean.get, reverse=True)[:2]
        if first == self.kind:
            self.sure, self.reason, self._next = mean[first], why(first, heard), None
            return None
        self.sure = mean.get(self.kind, 0.0)
        if mean[first] - mean[second] < CLEAR or mean[first] < .3:
            self._next = None
            return None
        if self._next != first:
            self._next, self._next_since = first, now
        if now - self._next_since < CHANGE_SECONDS:
            return None
        self.kind, self.since, self.sure, self.reason, self._next = first, now, mean[first], why(first, heard), None
        return first
