import math

DEFAULT_DIMENSIONS = (12.0, 8.0, 5.0)

def place_fixture_batch(names, group, positions):
    """Place new fixtures in a preview region without disturbing existing positions."""
    x0,x1,y0,y1={
        "front":(.08,.92,.1,.30),"rear":(.08,.92,.70,.90),
        "left":(.08,.27,.34,.66),"right":(.73,.92,.34,.66),
    }.get(group.casefold(),(.12,.88,.34,.66))
    occupied={tuple(value) for value in positions.values()}
    placed={}
    columns=min(32,max(8,len(names)))
    points=((round(x0+(x1-x0)*(column+.5)/columns,6),round(y0+(y1-y0)*(row+.5)/32,6))
            for row in range(32) for column in range(columns))
    for name in names:
        for xy in points:
            if xy not in occupied:
                occupied.add(xy)
                placed[name]=xy
                break
    return placed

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

def viewport(dims, view, w, h, zoom=1, offset=(0, 0)):
    width,depth,height=dims
    vertical=depth if view=="Top" else height
    scale=min(w*.8/width,h*.7/vertical)*zoom
    return w/2+offset[0]-width*scale/2, h/2+offset[1]-vertical*scale/2, scale

def project(x,y,elevation,dims,view,w,h,zoom=1,offset=(0, 0)):
    width,depth,height=dims
    left,top,scale=viewport(dims,view,w,h,zoom,offset)
    return left+x*width*scale, top+(y*depth if view=="Top" else height-elevation)*scale
