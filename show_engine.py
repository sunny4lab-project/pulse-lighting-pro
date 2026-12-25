from fixture_pixels import is_colour, may_send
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
        if not f.channels["Dimmer"]:                 # calculated: the master dims its colours
            for name,offset in f.channels.items():
                if offset and (is_colour(name) or may_send(name,f.channels)):
                    i=f.address+offset-2
                    frames[f.universe][i]=round(frames[f.universe][i]*master/100)
            continue
        i=f.address+f.channels["Dimmer"]-2
        frames[f.universe][i]=round(frames[f.universe][i]*master/100)
    return frames

MOVEMENT_PATTERNS=("Static","Wave","Chase","Circle","Figure eight","Sweep","Fan","Random movement")

def movement_positions(count, elapsed, pattern="Circle", rate=.5, depth=32, spread=360, phase_offset=0,
                       *, start=0,total=None):
    """Return bounded preview pan/tilt pairs, never send physical output."""
    if type(count) is not int or count<0 or not 0<=rate<=10 or not 0<=depth<=127 or not 0<=spread<=360 or not 0<=phase_offset<=360:
        raise ValueError("Invalid movement parameters")
    total=count if total is None else total
    if type(start) is not int or type(total) is not int or start<0 or total<start+count:
        raise ValueError("Invalid fixture range")
    result=[]
    for i in range(count):
        index=i+start
        phase=2*math.pi*elapsed*rate+math.radians(phase_offset+spread*index/max(1,total))
        if pattern=="Circle": x,y=math.cos(phase),math.sin(phase)
        elif pattern=="Figure eight": x,y=math.sin(phase),math.sin(2*phase)
        elif pattern=="Sweep": x,y=math.sin(phase),0
        elif pattern=="Wave": x,y=math.sin(phase),math.cos(phase)*.5
        elif pattern=="Chase": x,y=(1 if phase%(2*math.pi)<math.pi/2 else -1),0
        elif pattern=="Fan":
            separation=(2*index/max(1,total-1)-1)*spread/360 if total>1 else 0
            x,y=separation,.45*math.sin(phase)*abs(separation)
        elif pattern=="Random movement":
            x=math.sin(phase*.73+index*2.399)*math.cos(phase*.19+index)
            y=math.cos(phase*.47+index*1.618)*math.sin(phase*.27+index)
        elif pattern=="Static": x,y=0,0
        else: raise ValueError("Unknown movement pattern")
        result.append(tuple(max(0,min(255,round(128+depth*v))) for v in (x,y)))
    return result
