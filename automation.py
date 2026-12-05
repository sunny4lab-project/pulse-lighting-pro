"""Offline scene automation. Produces suggestions, never sends DMX."""
import math
from collections import deque
from dataclasses import dataclass

@dataclass(frozen=True)
class Scene:
    name: str
    rgb: tuple
    intensity: int
    movement: int

SCENES = {
    "Prayer": Scene("Prayer",(65,55,180),70,0),
    "Praise": Scene("Praise",(230,90,30),160,20),
    "Worship": Scene("Worship",(50,75,210),100,8),
    "Sermon": Scene("Sermon",(255,225,190),180,0),
    "Offering": Scene("Offering",(180,100,40),120,8),
    "Choir ministration": Scene("Choir ministration",(225,205,255),150,4),
    "Special performance": Scene("Special performance",(105,185,255),165,24),
    "Closing": Scene("Closing",(255,240,210),150,0),
}
STYLE_RESPONSE = {"Restrained": .35, "Balanced": .65, "Expressive": 1.0}

class Director:
    def __init__(self):
        self.mode="Manual"
        self.cue="Sermon"
        self.energy=0.0
        self.style="Balanced"
        self.decisions=deque(maxlen=32)
        self._last_decision=None
        self._levels={}
        self._updated=None
    def select(self,cue):
        if cue not in SCENES: raise ValueError("Unknown cue")
        self.cue=cue
    def suggest(self, rms=0.0, seconds=0.0, *, tempo=None, onset=None, phase=None):
        decision=(self.mode,self.cue,self.style)
        if self._last_decision != decision:
            self.decisions.append((seconds,*decision))
            self._last_decision=decision
        if self.mode=="Manual":
            self._levels.clear()
            self._updated=None
            return None
        if self.mode not in ("Auto","Hybrid"): raise ValueError("Invalid mode")
        if not math.isfinite(rms) or not math.isfinite(seconds): raise ValueError("Invalid input")
        self.energy=.9*self.energy+.1*max(0,min(1,rms))
        s=SCENES[self.cue]
        response=STYLE_RESPONSE[self.style]
        rate=tempo/60 if tempo and 40<=tempo<=240 else .12
        elapsed=seconds-onset if onset is not None else seconds
        movement=s.movement*self.energy*response*math.sin((elapsed*rate if phase is None else phase)*math.tau)
        pulse=max(0,1-elapsed/.3) if onset is not None and elapsed>=0 else 0
        intensity=min(255,s.intensity+response*(self.energy*25+pulse*12)) if s.movement else s.intensity
        target=dict(zip(("Red","Green","Blue"),s.rgb)) | {"Dimmer":intensity,"Pan":128+movement,"Tilt":128}
        if self._updated is None:
            self._levels=target
        else:
            blend=1-math.exp(-max(0,min(1,seconds-self._updated))/.45)
            self._levels={key:self._levels[key]+(value-self._levels[key])*blend for key,value in target.items()}
        self._updated=seconds
        return {key:round(value) for key,value in self._levels.items()}


def preview_overlay(levels, intensity, director, mode, *, scale=1):
    """Apply a Director look to copied preview data only."""
    if director is None or mode == "Manual":
        return levels, intensity
    weight=1 if mode=="Auto" else .35
    result=dict(levels)
    for key, value in director.items():
        if key == "Dimmer" or key not in result:
            continue
        if key in ("Pan","Tilt") and key+"Fine" in result:
            coarse=key
            fine=key+"Fine"
            combined=round((1-weight)*(result[coarse]*256+result[fine])+weight*value*257)
            result[coarse],result[fine]=divmod(combined,256)
        else:
            result[key]=round((1-weight)*result[key]+weight*value)
    return result,round((1-weight)*intensity+weight*director["Dimmer"]*scale)
