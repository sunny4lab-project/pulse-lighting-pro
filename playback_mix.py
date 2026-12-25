"""Preview-only intensity playback. Never sends DMX."""
from group_paths import master_of

def mix_levels(patch,cues,faders,flashes=(),group_masters=None,master=100,*,fixtures=None):
    group_masters=group_masters or {}
    if not 0<=master<=100 or any(not 0<=v<=100 for v in group_masters.values()) or any(not 0<=v<=100 for v in faders.values()):
        raise ValueError("Master and fader values must be 0–100")
    active=set(flashes)
    sources=[(cues[key],100 if key in active else faders[key]) for key in set(faders)|active
             if key in cues and (key in active or faders[key])]
    fixtures=patch.fixtures.values() if fixtures is None else fixtures
    if patch.blackout or master==0:
        return {fixture.name:0 for fixture in fixtures}
    result={}
    for fixture in fixtures:
        name=fixture.name
        level=patch.levels[name].get("Dimmer",0)
        for cue,amount in sources:
            intensity=cue.get(name,{}).get("Dimmer",0)
            level=max(level,round(intensity*amount/100))
        result[name]=round(level*master*master_of(group_masters,fixture.group)/10000)
    return result
