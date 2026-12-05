"""Optional Pillow compositor for soft, transparent stage haze."""
import math
from functools import lru_cache

try:
    from PIL import Image, ImageTk
except ImportError:
    Image=ImageTk=None


@lru_cache(maxsize=1)
def alpha_gradient():
    width,height=112,64
    data=bytearray()
    for y in range(height):
        across=abs(y-(height-1)/2)/(height/2)
        for x in range(width):
            along=x/(width-1)
            spread=.045+.85*along
            cutoff=min(1,along*17,(1-along)*14)
            opacity=math.exp(-4.6*(across/spread)**2)*cutoff*(1-.83*along)
            data.append(round(205*opacity))
    return Image.frombytes("L",(width,height),bytes(data))


class Haze:
    def __init__(self):
        self.offset=(302,122)
        self.scale=.58
        self.frame=Image.new("RGBA",(414,228))

    def beam(self,x,y,tx,ty,radius,gain,rgb,soft):
        dx,dy=tx-x,ty-y
        length=max(3,round(math.hypot(dx,dy)*self.scale))
        width=max(5,round(radius*(2.9+soft)*self.scale))
        mask=shaft_mask(length,width)
        mask=mask.rotate(-math.degrees(math.atan2(dy,dx)),Image.Resampling.BILINEAR,expand=True)
        mask=apply_opacity(mask,gain)
        beam=Image.new("RGBA",mask.size,tuple(round(255*v) for v in rgb))
        beam.putalpha(mask)
        px=round(((x+tx)/2-self.offset[0])*self.scale-mask.width/2)
        py=round(((y+ty)/2-self.offset[1])*self.scale-mask.height/2)
        self.frame.alpha_composite(beam,(px,py))

    def pool(self,x,y,radius,ratio,gain,rgb):
        width=max(3,round(2.8*radius*self.scale))
        height=max(3,round(width*ratio))
        glow=pool_sprite(width,height,gain,tuple(round(255*v) for v in rgb))
        self.frame.alpha_composite(glow,(round((x-self.offset[0])*self.scale-width/2),
                                         round((y-self.offset[1])*self.scale-height/2)))

    def photo(self,canvas,reusable=None):
        w,h=(max(1,round(size*canvas.scale_factor)) for size in (714,392))
        frame=self.frame.resize((w,h),Image.Resampling.BILINEAR)
        if reusable is not None and (reusable.width(),reusable.height())==(w,h):
            reusable.paste(frame)
            return reusable
        return ImageTk.PhotoImage(frame,master=canvas)


@lru_cache(maxsize=1)
def pool_gradient():
    side=48
    values=bytearray()
    for y in range(side):
        for x in range(side):
            radius=math.hypot((x+.5)*2/side-1,(y+.5)*2/side-1)
            values.append(round(222*max(0,1-radius)**1.2))
    return Image.frombytes("L",(side,side),bytes(values))


@lru_cache(maxsize=256)
def opacity_table(gain):
    return bytes(round(i*gain) for i in range(256))


def apply_opacity(mask,gain):
    # The exact 8-bit lookup can run in bytes.translate without Pillow's
    # per-call Python rounding loop.
    return Image.frombytes("L",mask.size,mask.tobytes().translate(opacity_table(gain)))


@lru_cache(maxsize=64)
def shaft_mask(length,width):
    return alpha_gradient().resize((length,width),Image.Resampling.BILINEAR)


@lru_cache(maxsize=96)
def pool_sprite(width,height,gain,rgb):
    alpha=pool_gradient().resize((width,height),Image.Resampling.BILINEAR)
    alpha=apply_opacity(alpha,gain)
    glow=Image.new("RGBA",alpha.size,rgb)
    glow.putalpha(alpha)
    return glow
