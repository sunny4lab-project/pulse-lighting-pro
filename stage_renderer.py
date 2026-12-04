"""Stage-only rendering. Read preview state and never transmit DMX."""
import math
from itertools import islice

from automation import preview_overlay
from playback_mix import mix_levels
from show_engine import movement_positions
from virtual_beams import DEFAULT_CALIBRATION, aim_angles, beam_state, mapped_value
from stage_haze import Haze, Image


QUALITY = {"2D": (48, 18, 1), "Performance": (64, 24, 3), "Realistic": (40, 24, 8)}
STAGE = (302, 122, 714, 392)


def fixture_position(app, fixture, index, count):
    default=((index % 16 + .5)/min(16,count), .18+ .63*(index//16)/max(1,(count-1)//16))
    return app.positions.get(fixture.name,default)


def project(x,y,height, view, stage_height):
    if view=="Top":
        return 344+x*625,147+y*337
    if view=="2D":
        return 344+x*625,448-height/max(.1,stage_height)*281
    depth_scale=1-.24*y
    return 658+(x-.5)*625*depth_scale, 447-y*44-height/max(.1,stage_height)*(285-y*55)

def trace_stage(x,y,height, heading,pitch,dims):
    """Find the first contact with the room bounds using one aim for every camera."""
    width,depth,ceiling=dims
    start=(x*width,y*depth,height)
    pitch_cos=math.cos(pitch)
    direction=(math.sin(heading)*pitch_cos,math.cos(heading)*pitch_cos,math.sin(pitch))
    candidates=[]
    for i,(origin,unit,bound) in enumerate(zip(start,direction,dims)):
        if abs(unit)>1e-7:
            limit=bound if unit>0 else 0
            candidates.append((max(0,(limit-origin)/unit),i,unit<0))
    travel,axis,negative=min(candidates, default=(0,0,False))
    end=tuple(origin+travel*unit for origin,unit in zip(start,direction))
    return end[0]/width,end[1]/depth,end[2],axis==2 and negative,travel

def shade(rgb,gain,background=(4,9,21)):
    return "#%02x%02x%02x"%tuple(round(base+(255*channel-base)*min(1,gain))
                                 for base,channel in zip(background,rgb))


def stage_signature(app,fixtures):
    blackout=app.patch.blackout
    look=None if app.director_override.get() or app.auto_mode.get()=="Manual" else app.director_look
    return (blackout,app.master.get(),app.pattern.get(),app.animate_strobe.get(),app.preview_effect_name,
            str(look),app.director_group.get(),app.stage_dims, tuple((f.name,tuple(app.patch.levels[f.name].items()),
            app.positions.get(f.name),app.mounts.get(f.name),app.stage_optics.get(f.name),
            app.stage_calibrations.get(f.name),app.group_masters.get(f.group)) for f in fixtures),
            tuple(app.faders.items()),frozenset(app.flashes))


def render(canvas,now):
    app=canvas.app
    if canvas.quality=="Off":
        return False
    budget,_,layers=QUALITY[canvas.quality]
    canvas.stage_page=min(canvas.stage_page,max(0,(len(app.patch.fixtures)-1)//budget))
    fixtures=list(islice(app.patch.fixtures.values(),canvas.stage_page*budget,(canvas.stage_page+1)*budget))
    pattern=app.pattern.get()
    active= not app.patch.blackout and (pattern!="Static" or app.preview_effect_name
             or app.animate_strobe.get() or app.transition
             or any(app.patch.levels[f.name].get("GoboRotation") for f in fixtures))
    key=None if active else (canvas.view,canvas.quality,canvas.edit_stage,canvas.stage_page,
                             stage_signature(app,fixtures))
    if key is not None and key==canvas.beam_key:
        return False
    canvas.beam_key=key
    canvas.delete("beam")
    canvas.fixture_hits=[]
    haze=Haze() if layers>3 and Image is not None and not app.patch.blackout else None
    haze_image=(canvas.create_image(*canvas.coords_scaled(302,122),anchor="nw",tags="beam")
                if haze is not None else None)
    master=app.master.get()
    mixed=mix_levels(app.patch,app.cues,app.faders,app.flashes,app.group_masters,
                     master,fixtures=fixtures)
    elapsed=now-app.effect_start
    count=len(fixtures)
    stage_height=app.stage_dims[2]
    motion=movement_positions(count,elapsed,pattern,app.effect_rate.get(),app.effect_depth.get(),
                              app.effect_spread.get(),app.effect_phase.get(),start=canvas.stage_page*budget,
                              total=len(app.patch.fixtures)) if active and pattern!="Static" else ()
    look=None if app.director_override.get() or app.auto_mode.get()=="Manual" else app.director_look
    heads=[]
    for i,f in enumerate(fixtures):
        index=canvas.stage_page*budget+i
        levels=app.patch.levels[f.name]
        dim=mixed[f.name]
        if look is not None and app.director_group.get() in ("All preview groups",f.group):
            factor=master*app.group_masters.get(f.group,100)/10000
            levels,dim=preview_overlay(levels,dim,look,app.director.mode,scale=factor)
        levels,dim=app.preview_effect(levels,dim,index,elapsed)
        if app.patch.blackout:
            dim=0
        optics=app.stage_optics.get(f.name,{})
        x,y=fixture_position(app,f,index,len(app.patch.fixtures))
        height,yaw,_=app.mounts.get(f.name,(stage_height*.92,0,"Truss"))
        vx,vy=project(x,y,height,canvas.view,stage_height)
        moving=motion[i] if motion else None
        limits=app.stage_calibrations.get(f.name,DEFAULT_CALIBRATION)
        heading,pitch=aim_angles(levels,moving,yaw,limits)
        angle,_,width,brightness,rgb,soft=beam_state(
            levels,dim,moving,
            view="Top" if canvas.view=="Top" else "Front",yaw=yaw,
            limits=limits,optics=optics)
        strobe=levels.get("Strobe",0)>0 or mapped_value(optics,"Shutter",levels)=="strobe" or app.animate_strobe.get()
        if strobe and app.animate_strobe.get() and int(elapsed*4)%2:
            brightness=0
        if brightness and any(rgb):
            prisms=mapped_value(optics,"Prism",levels,3 if levels.get("Prism",0) and "Prism" not in optics else 0)
            prisms=max(1,min(prisms,4 if layers>3 else 2))
            for facet in range(prisms):
                direction=heading+(facet-(prisms-1)/2)*.15
                end_x,end_y,end_height,floor,travel=trace_stage(x,y,height,direction,pitch,app.stage_dims)
                if travel<.02:
                    continue
                tx,ty=project(end_x,end_y,end_height,canvas.view,stage_height)
                gobo=mapped_value(optics,"Gobo",levels,5 if levels.get("Gobo",0) and "Gobo" not in optics else 0)
                rotation=elapsed*levels.get("GoboRotation",0)*math.tau/255
                draw_light(canvas,vx,vy,tx,ty,max(4,width*min(340,80+travel*38)),
                           brightness/(prisms**.48),rgb,soft,layers,gobo,rotation,haze,floor)
        heads.append((f.name,vx,vy,brightness,rgb,angle))
    if haze is not None:
        canvas.haze_photo=haze.photo(canvas)
        canvas.itemconfigure(haze_image,image=canvas.haze_photo)
    else:
        canvas.haze_photo=None
    for name,x,y,brightness,rgb,angle in heads:
        selected=canvas.edit_stage and canvas.stage_selection==name
        if layers>1:
            canvas.box(x-8,y-9,16,5,"#080c16","#303951",2,"beam")
            canvas.ellipse(x-7,y-6,14,13,"#101725","#4b5770" if selected else "#20293d","beam")
            lx=x+math.sin(angle)*3
            ly=y+math.cos(angle)*2
            canvas.ellipse(lx-3,ly-3,6,6,shade(rgb,brightness) if brightness else "#252f45",tag="beam")
        else:
            canvas.ellipse(x-4,y-4,8,8,shade(rgb,brightness) if brightness else "#536481",tag="beam")
        if selected:
            canvas.ellipse(x-10,y-11,20,21,"","#64d7ff","beam")
            canvas.label(x+12,y-8,name,11,"#d1f2ff",tag="beam")
        canvas.fixture_hits.append((name,x,y))
    return True


def draw_light(canvas,x,y,tx,ty,radius,brightness,rgb,soft,layers,gobo,rotation,haze,floor):
    dx,dy=tx-x,ty-y
    length=max(1,math.hypot(dx,dy))
    nx,ny=-dy/length,dx/length
    if haze is not None:
        haze.beam(x,y,tx,ty,radius,brightness,rgb,soft)
    elif layers==1:
        canvas.line(x,y,tx,ty,color=shade(rgb,brightness*.7),tag="beam")
    else:
        for i in range(layers):
            fraction=(i+.5)/layers
            spread=(1.30-fraction*1.10)*(1+soft*.28)*radius
            gain=brightness*(.06+.61*fraction**1.7)
            # The shaft widens gradually and fades along its length.
            for start,end,fade in ((0,.33,1.14),(.33,.69,.88),(.69,1,.62)) if layers>3 else ((0,1,.84),):
                ax,ay=x+dx*start,y+dy*start
                bx,by=x+dx*end,y+dy*end
                near=1+spread*start
                far=1+spread*end
                canvas.create_polygon(*canvas.coords_scaled(ax-nx*near,ay-ny*near,ax+nx*near,ay+ny*near,
                    bx+nx*far,by+ny*far,bx-nx*far,by-ny*far),fill=shade(rgb,gain*fade),outline="",tags="beam")
    ratio=.23 if floor and canvas.view!="Top" else .82
    if haze is not None:
        haze.pool(tx,ty,radius,ratio,brightness,rgb)
        if floor and canvas.view!="Top":
            haze.pool(tx,ty+7,radius*1.48,.17,brightness*.20,rgb)
    elif layers>3 and floor and canvas.view!="Top":
        for step in range(3):
            width=radius*(1.5-step*.28)
            canvas.ellipse(tx-width,ty+4+step*5,width*2,max(2,width*.16),
                           shade(rgb,brightness*(.14-step*.035)),tag="beam")
    if haze is None:
        for spread,gain in ((1.15,.19),(.84,.42),(.58,.78)) if layers>1 else ((.65,.55),):
            w=radius*spread
            canvas.ellipse(tx-w,ty-w*ratio,w*2,w*ratio*2,shade(rgb,brightness*gain),tag="beam")
    for i in range(gobo):
        angle=rotation+i*math.tau/gobo
        gx=tx+math.cos(angle)*radius*.62
        gy=ty+math.sin(angle)*radius*.62*ratio
        size=max(2,radius*.24)
        canvas.ellipse(gx-size/2,gy-size*ratio/2,size,max(2,size*ratio),shade(rgb,brightness),tag="beam")
