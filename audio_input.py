import time
from queue import Queue, Empty, Full
from audio_analysis import AudioAnalysis

class AudioInput:
    def __init__(self):
        self.blocks=Queue(maxsize=2)
        self.analysis=AudioAnalysis()
        self.stream=None
        self.last=None
    def devices(self):
        import sounddevice as sd
        return [(i,d["name"]) for i,d in enumerate(sd.query_devices()) if d["max_input_channels"]>0]
    def start(self,device=None,channel=1):
        self.stop()
        import sounddevice as sd
        info=sd.query_devices(device,"input")
        if type(channel) is not int or not 1<=channel<=info["max_input_channels"]:
            raise ValueError("Selected input channel is not available on this device")
        samplerate=info["default_samplerate"]
        self.analysis=AudioAnalysis()
        def callback(indata,frames,timing,status):
            block=(time.monotonic(),indata[:,channel-1].copy())
            try:self.blocks.put_nowait(block)
            except Full:pass
        stream=sd.InputStream(device=device,channels=channel,samplerate=samplerate,blocksize=1024,dtype="float32",callback=callback)
        try:stream.start()
        except Exception:
            stream.close()
            raise
        self.stream=stream
    def poll(self):
        while True:
            try:stamp,block=self.blocks.get_nowait()
            except Empty:break
            self.last=(stamp,self.analysis.feed(block,stamp))
        if self.last and time.monotonic()-self.last[0]<.5:return self.last[1]
        return None
    def stop(self):
        stream,self.stream=self.stream,None
        try:
            if stream:
                try:stream.stop()
                finally:stream.close()
        finally:
            self.last=None
            while True:
                try:self.blocks.get_nowait()
                except Empty:break
