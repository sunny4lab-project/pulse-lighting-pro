"""Simulation attribute controls. Channel mappings must be verified manually."""
def set_position(patch, names, axis, value, limits=None):
    if axis not in ("Pan","Tilt") or type(value) is not int or not 0<=value<=65535:
        raise ValueError("Invalid position")
    staged=[]
    for name in dict.fromkeys(names):
        channels=patch.levels[name]
        if axis not in channels: continue
        low,high=(limits or {}).get(name,{}).get(axis,(0,65535))
        if not 0<=low<=high<=65535: raise ValueError("Invalid movement limits")
        bounded=max(low,min(high,value))
        fine=axis+"Fine"
        if fine in channels:
            staged.append((name,axis,bounded>>8))
            staged.append((name,fine,bounded&255))
        else:
            staged.append((name,axis,round(bounded/257)))
    for name,key,v in staged: patch.levels[name][key]=v
    return len(staged)

def set_attributes(patch,names,values):
    if any(type(v) is not int or not 0<=v<=255 for v in values.values()):
        raise ValueError("Invalid attribute level")
    staged=[(n,k,v) for n in dict.fromkeys(names) for k,v in values.items() if k in patch.levels[n]]
    for n,k,v in staged: patch.levels[n][k]=v
    return len(staged)
