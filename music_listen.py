"""Listens to music: tempo, where the beat is now and will be next, how strong the music is. All on this computer; nothing is recorded.

How: a hundred times a second the sound is split into 24 bands, and what became louder in any of them is added up. Blows and new notes
show in that line, a held chord does not. The spacing that repeats best in the last eight seconds is the tempo, and the places where it
fits give the beat. The next beats are counted on from there, so a light can be on time instead of late.

What it cannot know: a song felt at 70 can honestly be counted at 140. It takes the count nearest to a walking pace, and ``tap`` lets a person
say what is right. Which beat is the "one" of a bar is not found; it is the person's first tap, or simply every fourth beat."""
from collections import deque
import math

try:
    import numpy as np
except ImportError:
    np = None

FRAMES = 100                                                # looks a second
MEMORY = 8 * FRAMES                                         # what the tempo is taken from
SLOWEST, FASTEST, USUAL = 50.0, 190.0, 108.0                # beats a minute
BANDS = 24
LIGHT = .55                                                 # a tick between two beats is weaker than this share of them
SURE = .30                                                  # from here on there is a beat to follow
HOLD_SECONDS = 4.0                                          # a break in the music: the beat is counted on for that long


class Beat:
    """A steady count: ``anchor`` is the time of beat number ``number``."""
    __slots__ = ("period", "anchor", "number")

    def __init__(self, period, anchor, number=0):
        self.period, self.anchor, self.number = float(period), float(anchor), int(number)

    def at(self, now):
        """(number of the beat before ``now``, how far to the next one: 0 to 1)."""
        turns = (now - self.anchor) / self.period
        whole = math.floor(turns)
        return self.number + whole, turns - whole

    def next(self, now):
        return self.anchor + math.ceil((now - self.anchor) / self.period - 1e-9) * self.period


class MusicListener:
    def __init__(self, rate):
        if np is None:
            raise ValueError("Listening to music needs numpy")
        if not 8000 <= rate <= 384000:
            raise ValueError("Unknown sample rate")
        self.rate, self.hop = rate, rate / FRAMES
        self.window = 2 ** math.ceil(math.log2(rate * .04))
        self.shape = np.hanning(self.window).astype(np.float32)
        edges = np.geomspace(40, min(14000, rate * .46), BANDS + 1) / rate * self.window
        found = np.fft.rfftfreq(self.window) * self.window
        self.bands = np.stack([(found >= low) & (found < max(high, low + 1)) for low, high in zip(edges, edges[1:])]).astype(np.float32)
        self.middle = np.sqrt(edges[1:] * edges[:-1]) * rate / self.window
        self.parts = np.stack([self.middle < 250, (self.middle >= 250) & (self.middle < 2500), self.middle >= 2500]).astype(np.float32)
        self.tones = deque(maxlen=FRAMES)                   # the shares of bass, middle and high, a second
        self.sound = np.zeros(self.window, np.float32)
        self.waiting, self.carry = np.empty(0, np.float32), 0.0
        self.before = [np.zeros(BANDS, np.float32)] * 3
        self.rise, self.times = np.zeros(MEMORY, np.float32), deque(maxlen=MEMORY)
        self.levels = deque(maxlen=60 * FRAMES)             # loudness in dB, a minute
        self.voice = deque(maxlen=4 * FRAMES)
        self.seen, self.next_tempo = 0, FRAMES * 2
        self.beat, self.sure, self.heard, self.tapped, self.taps = None, 0.0, None, None, []
        self.sensitivity = 1.0
        self.last = None

    # ----- sound in -----
    def feed(self, samples, now):
        """``samples``: -1 to 1; ``now``: when the last of them was taken in."""
        samples = np.nan_to_num(np.asarray(samples, np.float32).ravel(), nan=0.0, posinf=0.0, neginf=0.0).clip(-1, 1)
        if self.last is not None and now - self.last > .5:          # the input was away: what was before does not belong to it
            self.rise[:] = 0
            self.times.clear()
            self.waiting = np.empty(0, np.float32)
        self.last = now
        sound = np.concatenate([self.waiting, samples])
        at = 0
        while len(sound) - at >= (step := int(self.hop + self.carry)):
            self.carry += self.hop - step
            self.sound = np.concatenate([self.sound[step:], sound[at:at + step]]) if step < self.window else sound[at + step - self.window:at + step]
            at += step
            self._look(now - (len(sound) - at) / self.rate)
        self.waiting = sound[at:]

    def _look(self, now):
        part = self.sound
        power = np.abs(np.fft.rfft(part * self.shape)) * (4 / self.window)
        bands = np.sqrt(self.bands @ (power * power))
        shown = np.log1p(bands * 300 * self.sensitivity)
        rise = float(np.maximum(shown - self.before[0], 0).sum())
        self.before = [self.before[1], self.before[2], shown]
        self.rise = np.roll(self.rise, -1)
        self.rise[-1] = rise
        # A blow shows when its beginning reaches the middle of the window; the rest was measured with blows at known times.
        self.times.append(now - self.window / 2 / self.rate - .3 / FRAMES)
        new = part[-int(self.hop):]
        loud = float(np.sqrt(np.mean(new * new)))
        self.levels.append(20 * math.log10(max(loud, 1e-5)))
        total = float((bands * bands).sum())
        self.tones.append(self.parts @ (bands * bands) / total if total > 1e-9 else np.zeros(3, np.float32))
        speaking = (self.middle > 250) & (self.middle < 3500)
        self.voice.append(float((bands[speaking] ** 2).sum()) / total if total > 1e-9 else 0.0)
        self.seen += 1
        if self.seen >= self.next_tempo:
            self.next_tempo = self.seen + FRAMES // 4
            self._tempo(now)

    # ----- tempo and beat -----
    def _line(self):
        """The rises without their slow part, all of one size."""
        line = self.rise.astype(np.float64)
        steady = np.convolve(np.pad(line, 20, mode="edge"), np.ones(41) / 41, "valid")
        line = np.maximum(line - steady, 0)
        size = line.std()
        return line / size if size > 1e-6 else line * 0

    def _tempo(self, now):
        filled = min(self.seen, MEMORY)
        line = self._line()[-filled:]
        silent = self.level() < -55
        if silent or not line.any():
            self._fade(now)
            return
        centred = line - line.mean()
        size = 2 ** math.ceil(math.log2(2 * filled))
        spread = np.fft.irfft(np.abs(np.fft.rfft(centred, size)) ** 2, size)[:filled]
        spread = spread / spread[0] * (filled / np.maximum(filled - np.arange(filled), filled / 4))
        smooth = np.convolve(np.pad(spread, 1, mode="edge"), (.25, .5, .25), "valid")      # a beat may fall between two looks
        low, high = 60 * FRAMES / FASTEST, 60 * FRAMES / SLOWEST
        lags = np.arange(low, high, .25)
        at = lambda places: np.interp(places, np.arange(filled), smooth, right=0.0)
        # A true beat also repeats after two, three and four of itself; half a beat often does as well, and is weighed below.
        fits = (at(lags) + at(2 * lags) + .5 * at(3 * lags) + at(4 * lags)) / 3.5
        speed = 60 * FRAMES / lags
        weigh = np.exp(-.5 * (np.log2(speed / USUAL) / .75) ** 2)
        score = np.maximum(fits, 0) * weigh
        best = int(score.argmax())
        if self.tapped is not None:                                                    # a person said how it is counted
            near = np.abs(np.log2(speed / self.tapped)) < .06
            best = int(np.where(near, fits, -1).argmax())
        elif self.beat is not None:                                                    # no jumping between two readings that fit alike
            near = np.abs(lags - self.beat.period * FRAMES) < 2.5
            if near.any() and score[near].max() > .75 * score[best]:
                best = int(np.where(near, score, -1).argmax())
        self.sure += (max(0.0, min(1.0, float(fits[best]) * 1.5)) - self.sure) * .5
        if self.sure < SURE:
            self._fade(now)
            return
        period = self._finer(at, float(lags[best])) / FRAMES
        if self.tapped is None:
            period = self._counted(line, period)
        self._place(line, period, now)

    def _counted(self, line, period):
        """Is this twice too fast? Then every second beat is only a tick between two real ones."""
        if 2 * period > 60 / SLOWEST:
            return period
        times = np.array(self.times)[-len(line):]
        line = line[-len(times):]
        places = np.arange(0, 2, 1 / 32) * period
        off = (times[None, :] - times[-1] - places[:, None] + period) % (2 * period) - period
        found = (np.exp(-.5 * (off / .02) ** 2) * line).sum(1)                     # what falls on each place of a double beat
        first = int(found.argmax())
        between = found[[(first + n) % 64 for n in range(29, 36)]].max()
        was = self.beat is not None and abs(math.log2(self.beat.period / (2 * period))) < .08
        return 2 * period if between < (LIGHT + .08 if was else LIGHT) * found[first] else period

    @staticmethod
    def _finer(at, lag):
        """The spacing over four and eight beats tells the fraction that one beat cannot."""
        for times in (4, 8):
            around = lag * times + np.arange(-1.5 * times / 4, 1.5 * times / 4 + .01, .05)
            found = at(around)
            if found.max() > 0:
                lag = float(around[found.argmax()]) / times
        return lag

    def _place(self, line, period, now):
        """Where the beats are: the place in the period that collects the most, the newest counting more."""
        times = np.array(self.times)[-len(line):]
        line = line[-len(times):]
        weight = line * np.exp((times - times[-1]) / 3.0)
        turn = np.exp(2j * math.pi * (times - times[-1]) / period)
        # First roughly by the whole pattern, then exactly by the blows near that place.
        places = np.arange(0, 1, 1 / 48)
        off = (np.angle(turn)[None, :] / math.tau - places[:, None] + .5) % 1 - .5
        collected = (np.exp(-.5 * (off * period / .025) ** 2) * weight).sum(1)
        best = int(collected.argmax())
        if self.beat is not None:                                                      # stay on the beat unless the other one is clearly better
            expected = ((self.beat.anchor - times[-1]) / period) % 1
            kept = np.abs((places - expected + .5) % 1 - .5) < .1
            if collected[kept].max() > .7 * collected[best]:
                best = int(np.where(kept, collected, -1).argmax())
        near = np.abs(off[best]) * period < .05
        mass = weight[near].sum()
        exact = places[best] + (float((off[best][near] * weight[near]).sum() / mass) if mass > 0 else 0.0)
        anchor = times[-1] + (exact % 1) * period
        self.heard = now
        if self.beat is None or abs(math.log2(period / self.beat.period)) > .08:
            self.beat = Beat(period, anchor)
            return
        number, share = self.beat.at(anchor)
        if share > .5:
            number, share = number + 1, share - 1
        steady = .35 if abs(share) < .2 else 1.0                                       # small errors are drawn in softly
        period = self.beat.period + (period - self.beat.period) * .35
        self.beat = Beat(period, anchor - share * self.beat.period * (1 - steady), number)

    def _fade(self, now):
        self.sure *= .8
        if self.beat is not None and (self.heard is None or now - self.heard > HOLD_SECONDS):
            self.beat = None

    def tap(self, now):
        """A person taps the beat; four taps set the count, and the first of them is the "one"."""
        self.taps = [t for t in self.taps if now - t < 2.5][-7:] + [now]
        if len(self.taps) < 4:
            return None
        period = (self.taps[-1] - self.taps[0]) / (len(self.taps) - 1)
        if not 60 / FASTEST * .8 <= period <= 60 / SLOWEST * 1.25:
            return None
        self.tapped = 60 / period
        self.beat, self.heard, self.sure = Beat(period, self.taps[-1], len(self.taps) - 1), now, max(self.sure, SURE)
        return self.tapped

    def told(self, bpm, now):
        """A person typed the tempo: from now on it is looked for in the sound. Where the beat falls is still heard."""
        self.tapped, self.taps = float(bpm), []
        if self.beat is None or abs(math.log2(60 / self.beat.period / bpm)) > .06:
            self.beat, self.heard = Beat(60 / bpm, now), now
        self.sure = max(self.sure, SURE)

    def forget_taps(self):
        if self.tapped is not None:                         # judge anew: else the count of the person would hold itself, see _tempo
            self.beat = None
        self.tapped, self.taps = None, []

    # ----- what it says -----
    def level(self):
        """Loudness of the last 0.4 s, dB below full."""
        recent = list(self.levels)[-40:]
        return 10 * math.log10(sum(10 ** (v / 10) for v in recent) / len(recent)) if recent else -100.0

    def strength(self):
        """0 to 1: the last two seconds against the quiet and loud moments of the last minute. The volume knob does not matter much."""
        if len(self.levels) < FRAMES:
            return 0.0
        levels = np.fromiter(self.levels, float)
        if levels[-2 * FRAMES:].max() < -55:
            return 0.0
        power = 10 ** (levels / 10)                                  # whole seconds against whole seconds: single blows are far above their song
        seconds = power[len(power) % FRAMES:].reshape(-1, FRAMES).mean(1)
        loudest = 10 * math.log10(float(np.percentile(seconds, 95)))
        now = 10 * math.log10(float(power[-2 * FRAMES:].mean()))
        return max(0.0, min(1.0, 1 - (loudest - now) / 24))

    def pauses(self):
        """The share of the last four seconds that is much softer than the rest of them: people breathe and stop, bands do not."""
        if len(self.levels) < 4 * FRAMES:
            return 0.0
        levels = np.fromiter(self.levels, float)[-4 * FRAMES:]
        return float((levels < np.percentile(levels, 90) - 18).mean())

    def report(self, now):
        beat = self.beat
        number, share = beat.at(now) if beat is not None else (None, None)
        bass, middle, high = (float(v) for v in np.mean(self.tones, axis=0)) if self.tones else (0.0, 0.0, 0.0)
        return {"bass": bass, "middle": middle, "high": high, "the beat": beat, "bpm": 60 / beat.period if beat is not None else None, "sure": self.sure if beat is not None else 0.0, "beat": number, "phase": share,
                "next": beat.next(now) if beat is not None else None, "level": self.level(), "strength": self.strength(), "pauses": self.pauses(),
                "voice": float(np.mean(self.voice)) if self.voice else 0.0, "silent": self.level() < -55, "tapped": self.tapped is not None}
