"""Optional PyAudioWPatch render-loopback backend for Windows."""
from array import array


class _InputBlock:
    def __init__(self, payload, channels):
        self.values = array("f")
        self.values.frombytes(payload)
        self.channels = channels

    def __getitem__(self, key):
        _, channel = key
        return _Channel(self.values, channel, self.channels)


class _Channel:
    def __init__(self, values, index, stride):
        self.values, self.index, self.stride = values, index, stride

    def copy(self):
        return self.values[self.index::self.stride]


class _Stream:
    def __init__(self, api, stream):
        self.api, self.stream = api, stream

    @property
    def active(self):
        return self.stream.is_active()

    def start(self):
        self.stream.start_stream()

    def stop(self):
        if self.active:
            self.stream.stop_stream()

    def close(self):
        try:
            self.stream.close()
        finally:
            self.api.terminate()


class WasapiLoopbackBackend:
    TAG = "wasapi-loopback"

    def __init__(self, driver=None):
        if driver is None:
            import pyaudiowpatch as driver
        self.driver = driver

    def devices(self):
        api = self.driver.PyAudio()
        try:
            return [((self.TAG, item["index"]),
                     f'{item["name"]} [WASAPI loopback] · {item["maxInputChannels"]} in')
                    for item in api.get_loopback_device_info_generator()]
        finally:
            api.terminate()

    def _info(self, api, device):
        item = api.get_device_info_by_index(device[1])
        if not item.get("isLoopbackDevice"):
            raise ValueError("The selected device is no longer a WASAPI loopback endpoint")
        return {"name":item["name"],"max_input_channels":item["maxInputChannels"],
                "hostapi":self.TAG,"default_samplerate":item["defaultSampleRate"]}

    def describe(self, device):
        api = self.driver.PyAudio()
        try:
            return self._info(api,device)
        finally:
            api.terminate()

    def open(self, settings, callback):
        api = self.driver.PyAudio()
        try:
            info = self._info(api,settings.device)
            channels = max(settings.channels)
            if channels > info["max_input_channels"]:
                raise ValueError("Selected loopback channel is not available on this device")
            rate = int(settings.rate or info["default_samplerate"])
            index = settings.device[1]
            samples = self.driver.paFloat32
            api.is_format_supported(rate,input_device=index,input_channels=channels,input_format=samples)

            def receive(payload,frames,timing,status):
                if payload:
                    callback(_InputBlock(payload,channels),frames,timing,status)
                return None,self.driver.paContinue

            stream = api.open(rate=rate,channels=channels,format=samples,input=True,
                              input_device_index=index,frames_per_buffer=settings.blocksize,
                              stream_callback=receive,start=False)
            return _Stream(api,stream),rate
        except Exception:
            api.terminate()
            raise
