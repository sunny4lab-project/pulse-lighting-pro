"""Stage-only rendering. Read preview state and never transmit DMX."""
from group_paths import master_of
import math
from itertools import islice

from automation import preview_overlay
from playback_mix import mix_levels
from show_engine import movement_positions
from virtual_beams import DEFAULT_CALIBRATION, aim_angles, beam_state, mapped_value
from stage_haze import Haze, Image


QUALITY = {"2D": (48, 18, 1), "Performance": (64, 24, 3), "Realistic": (40, 30, 8)}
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


def physical_stage_values(app, fixtures):
    """Decode the most recent complete host transmission for visible fixtures."""
    session = getattr(app, "installation_session", None)
    if session is None:
        return None
    frames = session.last_written_frames
    if not frames:
        frames = session.plan.safe_frames()
    from fixture_pixels import from_slots
    return {
        fixture.name: from_slots(fixture.channels, lambda offset: frame[fixture.address + offset - 2])
        for fixture in fixtures
        if (frame := frames.get(fixture.universe)) is not None
    }


def stage_signature(app,fixtures):
    blackout=app.patch.blackout
    look=None if app.director_override.get() or app.auto_mode.get()=="Manual" else app.director_look
    return (blackout,app.master.get(),app.pattern.get(),app.animate_strobe.get(),app.preview_effect_name,
            str(look),app.director_group.get(),app.stage_dims, tuple((f.name,tuple(app.patch.levels[f.name].items()),
            app.positions.get(f.name),app.mounts.get(f.name),app.stage_optics.get(f.name),
            app.stage_calibrations.get(f.name),master_of(app.group_masters,f.group)) for f in fixtures),
            tuple(app.faders.items()),frozenset(app.flashes))


def render(canvas,now):
    app=canvas.app
    if canvas.quality=="Off":
        return False
    budget,_,layers=QUALITY[canvas.quality]
    canvas.stage_page=min(canvas.stage_page,max(0,(len(app.patch.fixtures)-1)//budget))
    fixtures=list(islice(app.patch.fixtures.values(),canvas.stage_page*budget,(canvas.stage_page+1)*budget))
    physical = physical_stage_values(app, fixtures)
    pattern=app.pattern.get() if physical is None else "Static"
    fx_layers=getattr(app,"effects",None)
    active=physical is None and not app.patch.blackout and (pattern!="Static" or app.preview_effect_name
             or (fx_layers is not None and fx_layers.animating)
             or app.animate_strobe.get() or app.transition
             or any(app.patch.levels[f.name].get("GoboRotation") for f in fixtures))
    key=None if active else (canvas.view,canvas.quality,canvas.edit_stage,canvas.stage_page,
                             stage_signature(app,fixtures), physical)
    if key is not None and key==canvas.beam_key:
        return False
    canvas.beam_key=key
    canvas.delete("beam")
    blackout=app.patch.blackout
    haze=Haze() if layers>3 and Image is not None and not blackout else None
    if haze is not None and canvas.haze_item is None:
        canvas.haze_item=canvas.create_image(*canvas.coords_scaled(302,122),anchor="nw")
    if haze is None and canvas.haze_item is not None:
        canvas.delete(canvas.haze_item)
        canvas.haze_item=None
    master=app.master.get()
    mixed=mix_levels(app.patch,app.cues,app.faders,app.flashes,app.group_masters,
                     master,fixtures=fixtures)
    elapsed=now-app.effect_start
    count=len(fixtures)
    stage_height=app.stage_dims[2]
    from lighting_state import resolve_app
    resolved=resolve_app(app,mixed,elapsed,names=[f.name for f in fixtures]) if physical is None else {}
    look=None if app.director_override.get() or app.auto_mode.get()=="Manual" else app.director_look
    director_group=app.director_group.get()
    animate_strobe=app.animate_strobe.get()
    heads=[]
    for i,f in enumerate(fixtures):
        index=canvas.stage_page*budget+i
        levels=app.patch.levels[f.name]
        dim=mixed[f.name]
        if physical is None:
            # Same resolved state the output encodes (effects, pixel map), then the preview-only
            # Director look on top when it is not overridden.
            levels,dim,_=resolved[f.name]
            if look is not None and director_group in ("All preview groups",f.group):
                factor=master*master_of(app.group_masters,f.group)/10000
                levels,dim=preview_overlay(levels,dim,look,app.director.mode,scale=factor)
        else:
            levels=physical.get(f.name, {})
            dim=levels.get("Dimmer", 0)
        if blackout:
            dim=0
        optics=app.stage_optics.get(f.name,{})
        x,y=fixture_position(app,f,index,len(app.patch.fixtures))
        height,yaw,_=app.mounts.get(f.name,(stage_height*.92,0,"Truss"))
        vx,vy=project(x,y,height,canvas.view,stage_height)
        moving=None
        limits=app.stage_calibrations.get(f.name,DEFAULT_CALIBRATION)
        heading,pitch=aim_angles(levels,moving,yaw,limits)
        angle,_,width,brightness,rgb,soft=beam_state(
            levels,dim,moving,
            view="Top" if canvas.view=="Top" else "Front",yaw=yaw,
            limits=limits,optics=optics)
        if animate_strobe and int(elapsed*4)%2:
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
        previous=canvas.haze_photo
        canvas.haze_photo=haze.photo(canvas,canvas.haze_spare)
        canvas.itemconfigure(canvas.haze_item,image=canvas.haze_photo)
        canvas.haze_spare=previous
    else:
        canvas.haze_photo=None
        canvas.haze_spare=None
    paint_heads(canvas,heads,layers)
    return True


def paint_heads(canvas,heads,layers):
    detailed=layers>1
    selected=canvas.stage_selection if canvas.edit_stage else None
    positions=tuple((name,x,y) for name,x,y,*_ in heads)
    key=(detailed,selected,positions)
    tag="stage-head"
    reset=key!=canvas.stage_heads_key
    if reset:
        canvas.delete(tag)
        canvas.stage_lenses.clear()
        canvas.stage_heads_key=key
        canvas.fixture_hits=list(positions)
    for name,x,y,brightness,rgb,angle in heads:
        if detailed:
            lx=x+math.sin(angle)*3-3
            ly=y+math.cos(angle)*2-3
            size=6
        else:
            lx,ly,size=x-4,y-4,8
        fill=shade(rgb,brightness) if brightness else "#252f45" if detailed else "#536481"
        if reset:
            if detailed:
                canvas.box(x-8,y-9,16,5,"#080c16","#303951",2,tag)
                canvas.ellipse(x-7,y-6,14,13,"#101725","#4b5770" if name==selected else "#20293d",tag)
            lens=canvas.ellipse(lx,ly,size,size,fill,tag=tag)
            if name==selected:
                canvas.ellipse(x-10,y-11,20,21,"","#64d7ff",tag)
                canvas.label(x+12,y-8,name,11,"#d1f2ff",tag=tag)
        else:
            lens,previous_x,previous_y,previous_fill=canvas.stage_lenses[name]
            if lx!=previous_x or ly!=previous_y:
                canvas.coords(lens,*canvas.coords_scaled(lx,ly,lx+size,ly+size))
            if fill!=previous_fill:
                canvas.itemconfigure(lens,fill=fill)
        canvas.stage_lenses[name]=(lens,lx,ly,fill)
    canvas.tag_raise(tag)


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
