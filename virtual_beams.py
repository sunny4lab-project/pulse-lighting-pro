"""Illustrative optics only; raw DMX ranges are not calibrated fixture semantics."""
import math

from functools import lru_cache
import color_mix
from light_colour import LightColour

DEFAULT_CALIBRATION = (-180.0, 180.0, -90.0, 90.0)

def optical_profile(profile, channels):
    """Validate inclusive preview-only ranges against patched attribute names."""
    if not isinstance(profile, dict) or set(profile) - {"ColorWheel", "Shutter", "Gobo", "Prism"}:
        raise ValueError("Optical mappings support ColorWheel, Shutter, Gobo and Prism")
    result = {}
    for channel, ranges in profile.items():
        if channel not in channels or not isinstance(ranges, list) or len(ranges) > 256:
            raise ValueError(f"Invalid mappings for {channel}")
        occupied = set()
        result[channel] = []
        for item in ranges:
            if not isinstance(item, (list, tuple)) or len(item) != 3:
                raise ValueError("Each mapping needs a start, end and value")
            start, end, value = item
            if type(start) is not int or type(end) is not int or not 0 <= start <= end <= 255:
                raise ValueError("Optical range must be within 0–255")
            slots = set(range(start, end + 1))
            if occupied & slots:
                raise ValueError(f"Overlapping {channel} ranges")
            occupied.update(slots)
            if channel == "ColorWheel":
                valid = (isinstance(value, (list, tuple)) and len(value) == 3 and
                         all(type(part) is int and 0 <= part <= 255 for part in value))
            elif channel == "Shutter":
                valid = value in ("open", "closed", "strobe")
            else:
                valid = type(value) is int and 0 <= value <= 12
            if not valid:
                raise ValueError(f"Invalid optical value for {channel}")
            result[channel].append([start, end, value])
    return result

def mapped_value(profile, channel, levels, default=None):
    ranges = profile.get(channel)
    if not ranges:
        return default
    level = levels.get(channel, 0)
    return next((value for low, high, value in ranges if low <= level <= high), default)

def calibration(pan_start, pan_end, tilt_start, tilt_end):
    values = tuple(float(value) for value in (pan_start, pan_end, tilt_start, tilt_end))
    if any(not math.isfinite(value) or abs(value) > 720 for value in values):
        raise ValueError("Calibration angles must be between −720 and 720 degrees")
    return values

def aim_angles(values, motion, yaw, limits):
    def fraction(axis, preview):
        fine = axis + "Fine"
        if fine in values:
            base = (values.get(axis, 128) * 256 + values[fine]) / 65535
        else:
            base = values.get(axis, 128) / 255
        return base if preview is None else max(0, min(1, base + (preview - 128) / 255))

    pan, tilt = motion if motion is not None else (None, None)
    pan_start, pan_end, tilt_start, tilt_end = limits
    heading = math.radians(yaw + pan_start + (pan_end-pan_start)*fraction("Pan", pan))
    pitch = math.radians(tilt_start + (tilt_end-tilt_start)*fraction("Tilt", tilt))
    return heading,pitch

def projected_movement(values, motion, yaw, view, limits):
    heading,pitch=aim_angles(values,motion,yaw,limits)
    horizontal = math.cos(pitch)
    x = math.sin(heading) * horizontal
    y = math.cos(heading) * horizontal if view == "Top" else -math.sin(pitch)
    return math.atan2(x, y), math.hypot(x, y)

def beam_state(values, intensity, motion=None, shutter=None, *, view="Top", yaw=0,
               limits=DEFAULT_CALIBRATION, optics=None):
    optics = optics or {}
    shutter = mapped_value(optics, "Shutter", values, shutter)
    def norm(key,default):return max(0,min(255,values.get(key,default)))/255
    angle, projection = projected_movement(values, motion, yaw, view, limits)
    length = .32 * projection
    width=(.025+.12*norm("Zoom",80))*(.2+.8*norm("Iris",255))
    frost=norm("Frost",0)
    width*=1+.6*frost
    brightness=max(0,min(255,intensity))/255
    if shutter=="closed" or projection < 1e-6:brightness=0
    # Lamps beside red, green, blue and white. A light without them is drawn exactly as before.
    others=[(value/255,color_mix.tint(channel) or color_mix.WHITE) for channel,value in values.items() if channel[:8]=="Emitter " or channel in ("Amber","Lime")]
    violet=norm("UV",0)
    default=0 if others or "UV" in values or any(channel in values for channel in ("Red","Green","Blue","White")) else 255
    rgb=[norm(channel,default) for channel in ("Red","Green","Blue")]
    white=norm("White",0)
    rgb=[min(1,c+white+share*violet+sum(value*tint[i] for value,tint in others)) for i,(c,share) in enumerate(zip(rgb,(1/3,0,1)))]
    wheel = mapped_value(optics, "ColorWheel", values)
    if wheel is not None:
        rgb = [component * filter_level / 255 for component, filter_level in zip(rgb, wheel)]
    return angle,length,width,brightness,rgb,max(frost,1-norm("Focus",255))

@lru_cache(maxsize=2048)
def beam_color(rgb, gain):
    return LightColour("#%02x%02x%02x" % tuple(round(base+(255*c-base)*gain) for c,base in zip(rgb,(16,25,37))))


def draw_beam(canvas,x,y,scale,state,*,tag="preview-beam"):
    angle,length,width,brightness,rgb,softness=state
    if brightness<=0 or not any(rgb):return
    dx,dy=math.sin(angle),math.cos(angle)
    ex,ey=x+dx*length*scale,y+dy*length*scale
    rgb=tuple(rgb)
    for spread,gain in ((1+softness*.5,.25),(1,.5),(.55,.85)):
        radius=width*scale*spread
        color=beam_color(rgb,brightness*gain)
        canvas.create_polygon(x,y,ex-dy*radius,ey+dx*radius,ex+dy*radius,ey-dx*radius,
                              fill=color,outline="",tags=tag)

def draw_effects(canvas,x,y,scale,state,values,elapsed,animate=False,*,optics=None):
    optics = optics or {}
    angle,length,width,brightness,rgb,softness=state
    if brightness<=0 or not any(rgb):
        return
    # Preview-only normalized controls, not manufacturer DMX range mappings.
    rate=min(2,max(0,values.get("Strobe",0))/255*2)
    if mapped_value(optics, "Shutter", values) == "strobe":
        rate = rate or 1
    if rate and animate and (elapsed*rate)%1>=.5:return
    facets = mapped_value(optics, "Prism", values, 3 if "Prism" not in optics and values.get("Prism",0)>0 else 0)
    offsets = tuple((i-(facets-1)/2)*.16 for i in range(facets)) if facets else (0,)
    gobo = mapped_value(optics, "Gobo", values, 5 if "Gobo" not in optics and values.get("Gobo",0)>0 else 0)
    rotation = elapsed * values.get("GoboRotation", 0) / 255 * math.tau
    for offset in offsets:
        a=angle+offset
        draw_beam(canvas,x,y,scale,(a,length,width,brightness/len(offsets),rgb,softness))
        if brightness>0 and any(rgb) and gobo:
            ex=x+math.sin(a)*length*scale
            ey=y+math.cos(a)*length*scale
            radius=max(2,width*scale*.5)
            for i in range(gobo):
                t=i*math.tau/gobo+rotation
                px=ex+math.cos(t)*radius*.6
                py=ey+math.sin(t)*radius*.6
                canvas.create_oval(px-2,py-2,px+2,py+2,fill="#101925",outline="",tags="preview-beam")
