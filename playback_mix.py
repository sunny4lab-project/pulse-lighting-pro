"""Preview-only intensity playback. Never sends DMX."""
def mix_levels(patch,cues,faders,flashes=(),group_masters=None,master=100):
    group_masters=group_masters or {}
    if not 0<=master<=100 or any(not 0<=v<=100 for v in group_masters.values()) or any(not 0<=v<=100 for v in faders.values()):
        raise ValueError("Master and fader values must be 0–100")
    active=set(flashes)
    result={}
    for name,fixture in patch.fixtures.items():
        level=patch.levels[name].get("Dimmer",0)
        for key in set(faders)|active:
            cue=cues.get(key,{})
            intensity=cue.get(name,{}).get("Dimmer",0)
            level=max(level,round(intensity*(100 if key in active else faders.get(key,0))/100))
        result[name]=0 if patch.blackout else round(level*master*group_masters.get(fixture.group,100)/10000)
    return result
