"""Manufacturer-independent capture interface and PortAudio implementation."""
from dataclasses import dataclass
import sys


@dataclass(frozen=True)
class CaptureSettings:
    device: object = None
    channels: tuple = (1,)
    rate: int | None = None
    blocksize: int = 1024

    def __post_init__(self):
        if (not isinstance(self.channels, tuple) or not 1 <= len(self.channels) <= 16
                or any(type(channel) is not int or not 1 <= channel <= 256 for channel in self.channels)
                or len(set(self.channels)) != len(self.channels)):
            raise ValueError("Select 1–16 distinct input channels within 1–256")
        if self.rate is not None and (type(self.rate) is not int or not 8000 <= self.rate <= 384000):
            raise ValueError("Invalid capture rate")
        if type(self.blocksize) is not int or not 0 <= self.blocksize <= 8192:
            raise ValueError("Buffer must be 0–8192 frames; 0 uses the host default")


class PortAudioBackend:
    def __init__(self, driver=None):
        if driver is None:
            import sounddevice as driver
        self.driver = driver

    def describe(self, device):
        return self.driver.query_devices(device, "input")

    def devices(self):
        hosts = self.driver.query_hostapis()
        return [(i, f'{item["name"]} [{hosts[item["hostapi"]]["name"]}] · {item["max_input_channels"]} in')
                for i, item in enumerate(self.driver.query_devices()) if item["max_input_channels"] > 0]

    def open(self, settings, callback):
        info = self.describe(settings.device)
        channels = max(settings.channels)
        if channels > info["max_input_channels"]:
            raise ValueError("Selected input channel is not available on this device")
        rate = settings.rate or info["default_samplerate"]
        self.driver.check_input_settings(device=settings.device, channels=channels,
                                         samplerate=rate, dtype="float32")
        stream = self.driver.InputStream(device=settings.device, channels=channels, samplerate=rate,
                                         blocksize=settings.blocksize, dtype="float32", callback=callback)
        return stream, rate


class SystemAudioBackend:
    def __init__(self):
        self.capture = PortAudioBackend()
        self.loopback = None
        if sys.platform == "win32":
            try:
                from wasapi_loopback import WasapiLoopbackBackend
                self.loopback = WasapiLoopbackBackend()
            except ImportError:
                pass

    def devices(self):
        return self.capture.devices() + (self.loopback.devices() if self.loopback is not None else [])

    def _choose(self, device):
        if isinstance(device, tuple) and len(device) == 2 and device[0] == "wasapi-loopback":
            if self.loopback is None:
                raise ValueError("WASAPI loopback needs optional PyAudioWPatch on Windows")
            return self.loopback
        return self.capture

    def describe(self, device):
        return self._choose(device).describe(device)

    def open(self, settings, callback):
        return self._choose(settings.device).open(settings,callback)
