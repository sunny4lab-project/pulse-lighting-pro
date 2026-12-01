"""Tempo source selection and bounded clock-recovery state."""
from collections import deque
from math import isfinite
import time


class SyncClock:
    SOURCES = ("Audio", "Internal", "Tap", "MIDI Clock", "OSC")

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.source = "Audio"
        self.internal = 120.0
        self.offset = 0.0
        self._midi = deque(maxlen=25)
        self._taps = deque(maxlen=5)
        self._osc = None

    def configure(self, source, bpm, offset):
        if source not in self.SOURCES or not isfinite(bpm) or not 20 <= bpm <= 300:
            raise ValueError("Select a tempo source and 20–300 BPM")
        if not isfinite(offset) or abs(offset) > 10:
            raise ValueError("Synchronization offset must be within ±10 seconds")
        self.source, self.internal, self.offset = source, bpm, offset

    def midi_tick(self, stamp=None):
        stamp = self.clock() if stamp is None else stamp
        if self._midi and not .005 <= stamp-self._midi[-1] <= .15:
            self._midi.clear()
        self._midi.append(stamp)

    def tap(self, stamp=None):
        stamp = self.clock() if stamp is None else stamp
        if self._taps and not .2 <= stamp-self._taps[-1] <= 3:
            self._taps.clear()
        self._taps.append(stamp)

    def osc(self, bpm):
        if type(bpm) not in (int, float) or not isfinite(bpm) or not 20 <= bpm <= 300:
            raise ValueError("Invalid OSC tempo")
        self._osc = (bpm, self.clock())

    def tempo(self, audio_bpm=None):
        if self.source == "Internal":
            return self.internal
        if self.source == "Audio":
            return audio_bpm
        if self.source == "OSC":
            return self._osc[0] if self._osc and self.clock()-self._osc[1] <= 3 else None
        ticks, subdivision, minimum, expiry = ((self._midi, 24, 7, .5) if self.source == "MIDI Clock"
                                               else (self._taps, 1, 2, 10))
        if len(ticks) < minimum or self.clock()-ticks[-1] > expiry:
            return None
        bpm = 60*(len(ticks)-1)/(subdivision*(ticks[-1]-ticks[0]))
        return bpm if 20 <= bpm <= 300 else None
