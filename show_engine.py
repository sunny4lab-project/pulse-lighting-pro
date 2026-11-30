import math

def envelope(samples, previous=0.0, attack=.35, release=.08):
    samples=list(samples)
    rms=math.sqrt(sum(float(x)**2 for x in samples)/max(1,len(samples)))
    rms=min(1,max(0,rms))
    return previous+(rms-previous)*(attack if rms>previous else release)

def effect_values(count, elapsed, pattern="Wave", rate=.5, depth=32, center=128):
    if count<0 or rate<0 or not 0<=depth<=127:
        raise ValueError("Invalid effect parameters")
    result=[]
    for i in range(count):
        phase=2*math.pi*(elapsed*rate+i/max(1,count))
        if pattern=="Wave": x=math.sin(phase)
        elif pattern=="Chase": x=1 if phase%(2*math.pi)<math.pi/2 else -1
        elif pattern=="Static": x=0
        else: raise ValueError("Unknown effect")
        result.append(max(0,min(255,round(center+depth*x))))
    return result

def fade(start, target, elapsed, duration):
    t=1 if duration<=0 else min(1,max(0,elapsed/duration))
    return {n:{k:round(v+(target.get(n,{}).get(k,v)-v)*t)
               for k,v in values.items()} for n,values in start.items()}

def preview_frames(patch, master=100):
    if not 0<=master<=100: raise ValueError("Invalid master")
    frames=patch.frames()
    for f in patch.fixtures.values():
        i=f.address+f.channels["Dimmer"]-2
        frames[f.universe][i]=round(frames[f.universe][i]*master/100)
    return frames
