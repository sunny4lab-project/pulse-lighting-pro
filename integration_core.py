from queue import Queue, Full, Empty
import math
from cue_routes import route_event

class CommandQueue:
    """Local adapter boundary; no network listener or unauthenticated remote access."""
    def __init__(self, capacity=256):
        self.queue=Queue(maxsize=capacity)
    def submit(self, action, **args):
        if action=="blackout":
            args={}
        elif action=="cue":
            if type(args.get("bank")) is not int or type(args.get("slot")) is not int or not 1<=args["bank"]<=9999 or not 0<=args["slot"]<10:
                raise ValueError("Invalid cue")
        elif action=="master":
            if type(args.get("value")) is not int or not 0<=args["value"]<=100:
                raise ValueError("Invalid master")
        elif action=="fader":
            if (type(args.get("bank")) is not int or not 1<=args["bank"]<=9999
                    or type(args.get("slot")) is not int or not 0<=args["slot"]<10
                    or type(args.get("value")) is not int or not 0<=args["value"]<=100):
                raise ValueError("Invalid executor fader")
        elif action=="bank":
            if type(args.get("value")) is not int or not 1<=args["value"]<=9999:
                raise ValueError("Invalid executor bank")
        elif action=="vendor":
            source,event=route_event(args.get("source"),args.get("event"))
            args={"source":source,"event":event}
        elif action=="intensity":
            name,value=args.get("fixture"),args.get("value")
            if not isinstance(name,str) or not 1<=len(name)<=160 or type(value) is not int or not 0<=value<=255:
                raise ValueError("Invalid fixture intensity")
            args={"fixture":name,"value":value}
        else: raise ValueError("Unsupported action")
        try: self.queue.put_nowait((action,args))
        except Full: return False
        return True
    def drain(self, limit=32):
        for _ in range(limit):
            try: yield self.queue.get_nowait()
            except Empty: return

def beam_endpoint(position, pan_degrees, tilt_degrees, distance):
    if distance<0: raise ValueError("Invalid distance")
    x,y,z=position
    p,t=math.radians(pan_degrees),math.radians(tilt_degrees)
    return (x+distance*math.cos(t)*math.cos(p),
            y+distance*math.cos(t)*math.sin(p),
            z+distance*math.sin(t))
