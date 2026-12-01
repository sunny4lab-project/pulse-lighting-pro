import math

def dimensions(width,depth,height):
    values=tuple(float(v) for v in (width,depth,height))
    if any(not math.isfinite(v) or not .1<=v<=500 for v in values):
        raise ValueError("Stage dimensions must be 0.1–500 metres")
    return values

def mounting(height,yaw,kind,stage_height):
    height,yaw=float(height),float(yaw)
    if not math.isfinite(height) or not 0<=height<=stage_height or not math.isfinite(yaw):
        raise ValueError("Invalid mounting height or orientation")
    if kind not in ("Floor","Ceiling","Truss","Wall"):raise ValueError("Invalid mounting type")
    return height,yaw%360,kind

def project(x,y,elevation,dims,view,w,h):
    width,depth,height=dims
    vertical=depth if view=="Top" else height
    scale=min(w*.8/width,h*.7/vertical)
    return w/2+(x-.5)*width*scale,h/2+((y-.5)*depth if view=="Top" else height/2-elevation)*scale
