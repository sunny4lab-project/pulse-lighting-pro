import math
from collections import deque

class AudioAnalysis:
    """Normalized PCM blocks supplied by a future audio-device adapter."""
    def __init__(self, rate=None):
        self.energy=0.0
        self.previous=0.0
        self.last_onset=None
        self.intervals=deque(maxlen=8)
        self.coefficients=tuple(1-math.exp(-math.tau*cutoff/rate) for cutoff in (180,2200)) if rate else ()
        self.low=self.mid=0.0
    def feed(self,samples,now):
        total=0.0
        count=0
        peak=0.0
        low_total=mid_total=high_total=0.0
        for sample in samples:
            x=float(sample)
            if not math.isfinite(x): continue
            x=max(-1,min(1,x))
            total+=x*x
            peak=max(peak,abs(x))
            if self.coefficients:
                self.low+=(x-self.low)*self.coefficients[0]
                self.mid+=(x-self.mid)*self.coefficients[1]
                low_total+=self.low**2
                mid_total+=(self.mid-self.low)**2
                high_total+=(x-self.mid)**2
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
        return {"energy":self.energy,"tempo_estimate":bpm,"last_onset":self.last_onset,
                "rms":rms,"peak":peak,"silent":rms<.005,"onset":onset,
                "bands":tuple(math.sqrt(value/max(1,count)) for value in (low_total,mid_total,high_total))
                if self.coefficients else None}
