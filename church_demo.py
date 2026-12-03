"""Build a synthetic church rehearsal show with no real fixture personalities."""
from enterprise_pool import EnterprisePatch
from show_project import save_show


SCENES=(
    ("Prayer",(116,74,210),84,24),
    ("Praise",(255,117,32),212,64),
    ("Worship",(38,113,255),176,47),
    ("Sermon",(255,224,191),165,20),
    ("Choir",(228,164,255),156,29),
    ("Offering",(245,172,71),124,38),
    ("Closing",(120,245,200),112,30),
)
CHANNELS=dict(zip(("Dimmer","Pan","PanFine","Tilt","TiltFine","Red","Green","Blue","White",
                   "Zoom","Focus","Iris","Gobo","Prism","Shutter","Strobe"),range(1,17)))
GROUPS=("Front","Rear","Left","Right")


def write_church_demo(path):
    patch=EnterprisePatch()
    patch.simulation_only=True
    positions={}
    mounts={}
    for index,group in enumerate(GROUPS):
        names=patch.bulk_add(f"V-{group}",8,16,CHANNELS,group)
        for i,name in enumerate(names):
            spread=(i+.5)/8
            positions[name]=((spread,.16+index*.66) if index<2
                             else (.16+(.68 if index==3 else 0),.24+spread*.53))
            mounts[name]=(4.3 if index<2 else .4,180 if group=="Rear" else 0,"Truss" if index<2 else "Floor")
    cues={}
    labels={}
    palette={}
    for index,(scene,rgb,level,tilt) in enumerate(SCENES):
        key=(1,index)
        labels[key]=scene
        cue={}
        for i,name in enumerate(patch.fixtures):
            intensity=level if scene!="Sermon" or i<8 else 0
            movable=scene in ("Praise","Worship","Offering")
            cue[name]={**patch.levels[name],"Dimmer":intensity,"Pan":111+(i%8)*5,"Tilt":tilt,
                       "Red":rgb[0],"Green":rgb[1],"Blue":rgb[2],"Zoom":96,
                       "Iris":210,"Focus":180,"Gobo":78 if movable and i%3==0 else 0,
                       "Prism":60 if scene=="Praise" and i%7==0 else 0}
        cues[key]=cue
        palette[scene]={name:dict(zip(("Red","Green","Blue"),rgb)) for name in patch.fixtures}
    for name,levels in cues[1,0].items():
        patch.levels[name].update(levels)
    timeline=[(1,index,0 if index==0 else 6) for index in range(len(SCENES))]
    patch.favorite_cues={(1,0),(1,1),(1,2)}
    save_show(path,patch,cues,positions,mounts=mounts,palettes={"Color":palette},
              timeline=timeline,cue_names=labels)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("path")
    write_church_demo(parser.parse_args().path)
