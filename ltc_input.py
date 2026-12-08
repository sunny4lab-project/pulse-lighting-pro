"""Forward SMPTE LTC decoder for an explicitly selected PCM channel."""
from collections import deque
from midi_input import Timecode

RATES={"24":24,"25":25,"29.97 drop":30000/1001,"30":30}
SYNC=tuple(map(int,"0011111111111101"))


class LTCDecoder:
    def __init__(self,sample_rate,rate):
        self.rate=rate
        self.fps=RATES[rate]
        self.half=sample_rate/(160*self.fps)
        if self.half<1.5:
            raise ValueError("LTC requires a higher sample rate")
        self.bits=deque(maxlen=80)
        self.index=0
        self.edge=None
        self.polarity=None
        self.short=False
        self.last=None

    def _bit(self,bit):
        self.bits.append(bit)
        bits=tuple(self.bits)
        if len(bits)!=80 or bits[64:]!=SYNC:
            return None
        def digit(index,length=4):
            return sum(bits[index+i]<<i for i in range(length))
        units=[digit(i) for i in (0,16,32,48)]
        if max(units)>9 or bool(bits[10])!=(self.rate=="29.97 drop"):
            return None
        frames,secs,mins,hours=(units[0]+10*digit(8,2),units[1]+10*digit(24,3),
                               units[2]+10*digit(40,3),units[3]+10*digit(56,2))
        if frames>=round(self.fps) or secs>=60 or mins>=60 or hours>=24:
            return None
        if self.rate=="29.97 drop" and mins%10 and secs==0 and frames<2:
            return None
        code=Timecode(hours,mins,secs,frames,self.rate)
        previous,self.last=self.last,code
        if previous is None:
            return None
        difference=code.seconds()-previous.seconds()
        if abs(difference-1/self.fps)<.005 or hours==mins==secs==frames==0 and previous.hour==23:
            return code
        return None

    def feed(self,samples):
        latest=None
        for index,value in enumerate(samples,self.index):
            polarity=1 if value>=.08 else -1 if value<=-.08 else self.polarity
            if polarity is not None and polarity!=self.polarity:
                if self.edge is not None:
                    distance=(index-self.edge)/self.half
                    if .55<=distance<=1.45:
                        if self.short: latest=self._bit(1) or latest
                        self.short=not self.short
                    elif 1.5<=distance<=2.55 and not self.short:
                        latest=self._bit(0) or latest
                    else:
                        self.bits.clear()
                        self.short=False
                self.edge=index
                self.polarity=polarity
            self.index=index+1
        return latest
