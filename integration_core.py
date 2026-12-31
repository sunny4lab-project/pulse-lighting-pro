from queue import Queue, Full, Empty
import math
import time
from collections import deque
from cue_routes import route_event

TRANSPORT = ("GO", "Previous", "Hold", "Stop", "Release", "Tap tempo")
# What another program may do while real output is on, once a person has allowed it: play the show, never change lights one by one.
PLAYING = frozenset(("cue", "bank", "fader", "master", "stack", "tempo", "transport", "look"))


def validate_command(action, args):
    if not isinstance(action,str):
        raise ValueError("Invalid action")
    if action=="blackout":
        args={}
    elif action=="cue":
        if type(args.get("bank")) is not int or type(args.get("slot")) is not int or not 1<=args["bank"]<=9999 or not 0<=args["slot"]<10:
            raise ValueError("Invalid cue")
    elif action=="master":
        if type(args.get("value")) is not int or not 0<=args["value"]<=100:
            raise ValueError("Invalid master")
    elif action=="part":                                    # of the order of service (music_deck); 0: the next one
        if type(args.get("number")) is not int or not 0<=args["number"]<=99:
            raise ValueError("Invalid part of the service")
    elif action=="slide":                                   # what a presentation program shows, told by itself
        if set(args)!={"song","part"} or any(not isinstance(args[k],str) or len(args[k])>120 or not (args[k]=="" or args[k].isprintable()) for k in args):
            raise ValueError("Invalid song or part")
    elif action=="tempo":
        value=args.get("value")
        if type(value) not in (int,float) or not 20<=value<=300:
            raise ValueError("Invalid tempo")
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
    elif action in ("group_master", "attribute", "effect_depth"):
        fields, limit = {
            "group_master": (("name",), 100), "attribute": (("fixture", "attribute"), 255),
            "effect_depth": ((), 100),
        }[action]
        if (set(args) != {*fields, "value"} or type(args["value"]) is not int
                or not 0 <= args["value"] <= limit
                or any(not isinstance(args[key], str) or not 1 <= len(args[key]) <= 160
                       or not args[key].isprintable() for key in fields)):
            raise ValueError("Invalid continuous lighting target")
        if action == "attribute" and args["attribute"] not in {"Dimmer", "Red", "Green", "Blue", "White", "Amber", "UV", "Pan", "Tilt"}:
            raise ValueError("Unsupported continuous fixture attribute")
    elif action=="transport" and args.get("name") not in TRANSPORT:
        raise ValueError(f"Transport is one of {', '.join(TRANSPORT)}")
    elif action in ("stack","group","palette","effect","automation","transport","look"):
        fields={"stack":(), "group":("name",), "transport":("name",), "look":("name",), "palette":("category","name"),
                "effect":("name",), "automation":("name",)}[action]
        if set(args)!=set(fields) or any(not isinstance(args[key],str) or not args[key].isprintable()
                                        or not 1<=len(args[key])<=128 for key in fields):
            raise ValueError("Invalid programming target")
    else: raise ValueError("Unsupported action")
    return dict(args)

class CommandQueue:
    """Local adapter boundary; no network listener or unauthenticated remote access."""
    def __init__(self, capacity=256):
        self.queue=Queue(maxsize=capacity)
        self.events=deque(maxlen=160)
    def log(self,direction,action,status):
        self.events.append((time.time(),direction,action,status))
    def submit(self, action, **args):
        args=validate_command(action,args)
        try: self.queue.put_nowait((action,args))
        except Full:
            self.log('Input',action,'Queue full')
            return False
        self.log('Input',action,'Accepted')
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
