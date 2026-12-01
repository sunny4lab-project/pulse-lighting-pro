"""Illustrative optics only; raw DMX ranges are not calibrated fixture semantics."""
import math

def beam_state(values, intensity, motion=None, shutter=None):
    def norm(key,default):return max(0,min(255,values.get(key,default)))/255
    pan,tilt=motion if motion is not None else (values.get("Pan",128),values.get("Tilt",128))
    angle=(pan/255-.5)*math.tau
    length=.10+.32*max(0,min(255,tilt))/255
    width=(.025+.12*norm("Zoom",80))*(.2+.8*norm("Iris",255))
    frost=norm("Frost",0)
    width*=1+.6*frost
    brightness=max(0,min(255,intensity))/255
    if shutter=="closed":brightness=0
    rgb=[norm(k,255 if not any(c in values for c in ("Red","Green","Blue","White")) else 0) for k in ("Red","Green","Blue")]
    white=norm("White",0)
    rgb=[min(1,c+white) for c in rgb]
    return angle,length,width,brightness,rgb,max(frost,1-norm("Focus",255))

def draw_beam(canvas,x,y,scale,state):
    angle,length,width,brightness,rgb,softness=state
    if brightness<=0 or not any(rgb):return
    dx,dy=math.sin(angle),math.cos(angle)
    ex,ey=x+dx*length*scale,y+dy*length*scale
    for spread,gain in ((1+softness*.5,.25),(1,.5),(.55,.85)):
        radius=width*scale*spread
        color="#"+''.join(f"{round(base+(255*c-base)*brightness*gain):02x}" for c,base in zip(rgb,(16,25,37)))
        canvas.create_polygon(x,y,ex-dy*radius,ey+dx*radius,ex+dy*radius,ey-dx*radius,fill=color,outline="")
