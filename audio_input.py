from collections import deque
import time
from queue import Queue, Empty, Full
from threading import Event, Thread

from audio_analysis import AudioAnalysis
from audio_backend import CaptureSettings, SystemAudioBackend
from ltc_input import LTCDecoder, RATES


class AudioInput:
    def __init__(self, backend=None, clock=time.monotonic):
        self.backend = backend
        self.clock = clock
        self.stream = None
        self.last = None
        self.settings = None
        self.rate = None
        self._stop = None
        self._worker = None
        self.identity = None
        self.overruns = 0
        self.ltc_settings = (0,"30")
        self.ltc = None
        self.sensitivity = 1.0
        self.heard = None                       # (when, MusicListener.report): tempo and beat of the first channel
        self.asked = deque(maxlen=16)           # what a person says about the beat, for the listening thread
        self.music_problem = ""

    def _backend(self):
        return self.backend if self.backend is not None else SystemAudioBackend()

    def devices(self):
        return self._backend().devices()

    def start(self, device=None, channel=1, *, channels=None, rate=None, blocksize=1024):
        settings = CaptureSettings(device, (channel,) if channels is None else tuple(channels), rate, blocksize)
        backend = self._backend()
        identity = self._identity(backend.describe(device))
        self.stop()
        blocks = Queue(maxsize=2)
        stop = Event()
        self.overruns = 0
        self.asked.clear()
        self.music_problem = ""

        def callback(indata, frames, timing, status):
            block = (self.clock(), tuple(indata[:, ch-1].copy() for ch in settings.channels))
            try:
                blocks.put_nowait(block)
            except Full:
                self.overruns += 1
                try:
                    blocks.get_nowait()
                except Empty:
                    pass
                try:
                    blocks.put_nowait(block)
                except Full:
                    pass

        stream, selected_rate = backend.open(settings, callback)
        try:
            stream.start()
        except Exception:
            stream.close()
            raise
        self.stream, self.settings, self.rate, self.identity = stream, settings, selected_rate, identity
        self._stop = stop

        def analyze():
            analyzers = [AudioAnalysis(selected_rate) for _ in settings.channels]
            decoder=None
            previous=None
            try:
                from music_listen import MusicListener
                music, told = MusicListener(selected_rate), 0.0
            except (ImportError, ValueError) as exc:
                music, self.music_problem = None, str(exc)
            while not stop.is_set():
                try:
                    stamp, block = blocks.get(timeout=.1)
                except Empty:
                    continue
                levels = {ch: analyzer.feed(samples, stamp, self.sensitivity) for ch, analyzer, samples
                          in zip(settings.channels, analyzers, block)}
                if not stop.is_set():
                    self.last = stamp, {**levels[settings.channels[0]], "channels": levels}
                    if music is not None:
                        try:
                            while self.asked:
                                what, at = self.asked.popleft()
                                if what == "tempo":
                                    music.told(at, stamp)
                                else:
                                    music.tap(at) if what == "tap" else music.forget_taps()
                            music.sensitivity = self.sensitivity
                            music.feed(block[0], stamp)
                            if stamp - told >= .1:
                                told, self.heard = stamp, (stamp, music.report(stamp))
                        except Exception as exc:           # listening may fail; the input and the lights go on
                            music, self.heard, self.music_problem = None, None, f"{type(exc).__name__}: {exc}"
                    config=self.ltc_settings
                    if config!=previous:
                        channel,frame_rate=config
                        decoder=(LTCDecoder(selected_rate,frame_rate) if channel in settings.channels
                                 and selected_rate>=8000 else None)
                        self.ltc=None
                        previous=config
                    if decoder is not None:
                        code=decoder.feed(block[settings.channels.index(config[0])])
                        if code is not None:
                            self.ltc=stamp,code

        self._worker = Thread(target=analyze, name="Pulse audio analysis", daemon=True)
        self._worker.start()

    def poll(self):
        last = self.last
        if last and self.clock()-last[0]<.5:
            return last[1]
        return None

    def connection(self):
        if self.stream is None:
            return "Stopped"
        try:
            if getattr(self.stream, "active", True) is False:
                return "Disconnected"
        except Exception:
            return "Disconnected"
        if self.last is None or self.poll() is None:
            return "Waiting for audio"
        return "Receiving"

    def ltc_timecode(self):
        sample=self.ltc
        return sample[1] if self.stream is not None and sample and self.clock()-sample[0]<.5 else None

    def configure_ltc(self,channel,rate):
        if type(channel) is not int or not 0<=channel<=256 or rate not in RATES:
            raise ValueError("Invalid LTC channel or frame rate")
        self.ltc_settings=channel,rate

    def configure_sensitivity(self,value):
        if not .25 <= value <= 4:
            raise ValueError("Detection sensitivity must be between 0.25 and 4")
        self.sensitivity=value

    def reconnect(self):
        saved = self.settings
        if saved is None:
            raise ValueError("Start an audio input first")
        info = self._backend().describe(saved.device)
        if self._identity(info) != self.identity:
            raise ValueError("Audio device changed; discover and select it again")
        self.start(saved.device, channels=saved.channels, rate=saved.rate, blocksize=saved.blocksize)

    @staticmethod
    def _identity(info):
        return tuple(info.get(field) for field in ("name","hostapi","max_input_channels"))

    def stop(self):
        stream, self.stream = self.stream, None
        worker, self._worker = self._worker, None
        if self._stop is not None:
            self._stop.set()
            self._stop = None
        try:
            if stream is not None:
                try:
                    stream.stop()
                finally:
                    stream.close()
        finally:
            if worker is not None:
                worker.join()
            self.last = self.heard = None
            self.ltc = None
