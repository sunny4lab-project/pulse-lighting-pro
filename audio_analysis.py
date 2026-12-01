import math
from collections import deque

class AudioAnalysis:
    """Normalized PCM blocks supplied by a future audio-device adapter."""
    def __init__(self):
        self.energy=0.0
        self.previous=0.0
        self.last_onset=None
        self.intervals=deque(maxlen=8)
    def feed(self,samples,now):
        total=0.0
        count=0
        for sample in samples:
            x=float(sample)
            if not math.isfinite(x): continue
            x=max(-1,min(1,x))
            total+=x*x
            count+=1
            if count>=16384: break
        rms=math.sqrt(total/max(1,count))
        self.energy+=(rms-self.energy)*(.35 if rms>self.energy else .08)
        onset=rms>max(.08,self.previous*1.6) and (self.last_onset is None or now-self.last_onset>.25)
        if onset:
            if self.last_onset is not None:
                interval=now-self.last_onset
                if .25<=interval<=1.5:self.intervals.append(interval)
                else:self.intervals.clear()
            self.last_onset=now
        self.previous=rms
        bpm=60/(sum(self.intervals)/len(self.intervals)) if len(self.intervals)>=3 and now-self.last_onset<3 else None
        return {"energy":self.energy,"tempo_estimate":bpm,"last_onset":self.last_onset}
