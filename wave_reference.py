"""Bounded offline analysis of PCM exports, including Pulse Studio DAW WAV."""
from array import array
import sys
import time
import wave

from audio_analysis import AudioAnalysis


class WaveReference:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.stream=None
        self.name=""
        self.position=0
        self.finished=False

    def start(self,path,channel=1):
        candidate=wave.open(str(path),"rb")
        try:
            if (candidate.getcomptype()!="NONE" or candidate.getsampwidth() not in (1,2,3,4)
                    or not 8000<=candidate.getframerate()<=192000
                    or not 1<=candidate.getnchannels()<=32
                    or not 1<=channel<=candidate.getnchannels()
                    or candidate.getnframes()<=0):
                raise ValueError("Choose an uncompressed PCM WAV with a valid rate and capture channel")
        except Exception:
            candidate.close()
            raise
        self.stop()
        self.stream=candidate
        self.name=str(path)
        self.channel=channel-1
        self.analysis=AudioAnalysis()
        self.started=self.clock()
        self.position=0
        self.finished=False

    def poll(self):
        if self.stream is None or self.finished:
            return None
        stream=self.stream
        now=self.clock()
        rate=stream.getframerate()
        target=min(stream.getnframes(),int(max(0,now-self.started)*rate))
        if target<=self.position:
            return None
        count=min(target-self.position,rate//8)
        stream.setpos(target-count)
        data=stream.readframes(count)
        self.position=target
        width,stride=stream.getsampwidth(),stream.getsampwidth()*stream.getnchannels()
        offset=self.channel*width
        if width==1:
            samples=((sample-128)/128 for sample in data[offset::stride])
        elif width in (2,4):
            values=array("h" if width==2 else "i")
            values.frombytes(data)
            if sys.byteorder!="little":
                values.byteswap()
            scale=2**(width*8-1)
            samples=(sample/scale for sample in values[self.channel::stream.getnchannels()])
        else:
            samples=(int.from_bytes(data[i:i+3],"little",signed=True)/8388608
                     for i in range(offset,len(data)-2,stride))
        result=self.analysis.feed(samples,now)
        self.finished=target==stream.getnframes()
        return result

    def stop(self):
        if self.stream is not None:
            self.stream.close()
            self.stream=None
        self.finished=False
