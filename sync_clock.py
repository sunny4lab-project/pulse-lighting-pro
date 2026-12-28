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
        self._reference = None
        self._phase = 0.0
        self._stamp = clock()
        self._running_bpm = self.internal
        self.active = "Internal"
        self.drift_ms = None
        self._midi_count = -1
        self.transport = None                       # "playing" or "stopped" once the other program has said so

    def midi_transport(self, kind, position=0):
        """Start, stop, continue and song position of any music program. A song position counts sixteenths, six clocks each."""
        if kind == "songpos":
            self._midi_count = position*6-1
        elif kind == "stop":
            self.transport = "stopped"
        elif kind in ("start", "continue"):
            self.transport = "playing"
            if kind == "start":
                self._midi_count = -1               # the next clock is the first beat of the song
            self._midi.clear()

    def configure(self, source, bpm, offset):
        if source not in self.SOURCES or not isfinite(bpm) or not 20 <= bpm <= 300:
            raise ValueError("Select a tempo source and 20–300 BPM")
        if not isfinite(offset) or abs(offset) > 10:
            raise ValueError("Synchronization offset must be within ±10 seconds")
        self.source, self.internal, self.offset = source, bpm, offset
        self._reference = None

    def midi_tick(self, stamp=None):
        stamp = self.clock() if stamp is None else stamp
        if self._midi and not .005 <= stamp-self._midi[-1] <= .15:
            self._midi.clear()
            if self.transport is None:              # with start and song position the count is known and a pause does not change it
                self._midi_count=-1
        self._midi.append(stamp)
        self._midi_count+=1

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

    def sample(self,audio_bpm=None,audio_onset=None):
        now=self.clock()
        tempo=self.tempo(audio_bpm)
        bpm=tempo if tempo is not None else self.internal
        self.active=self.source if tempo is not None else "Internal fallback"
        self._phase=(self._phase+max(0,now-self._stamp)*self._running_bpm/60)%1
        self._stamp,self._running_bpm=now,bpm
        if tempo is not None:
            marker=None
            if self.source=="Audio" and audio_onset is not None and 0<=now-audio_onset<=2:
                marker=(audio_onset,0)
            elif self.source=="Tap" and self._taps:
                marker=(self._taps[-1],0)
            elif self.source=="MIDI Clock":
                marker=(self._midi[-1],self._midi_count/24)
            if marker is not None:
                stamp,beat=marker
                wanted=(beat+(now-stamp-self.offset)*bpm/60)%1
                error=(wanted-self._phase+.5)%1-.5
                self.drift_ms=error*60000/bpm
                if marker!=self._reference:
                    self._phase=(self._phase+max(-.15,min(.15,error)))%1
                    self._reference=marker
            else:
                self.drift_ms=None
        else:
            self._reference=None
            self.drift_ms=None
        phase=self._phase if self._reference is not None else (self._phase-self.offset*bpm/60)%1
        return bpm,phase
