import json
import os
import tempfile
from dataclasses import asdict
from enterprise_pool import EnterprisePatch
from patch_engine import Fixture

def save_show(path, patch, cues, positions=None):
    data={"version":1,"fixtures":[asdict(f) for f in patch.fixtures.values()],
          "levels":patch.levels,"cues":[{"bank":b,"slot":s,"levels":v} for (b,s),v in cues.items()]}
    data["positions"]=validate_positions(positions or {},patch)
    directory=os.path.dirname(os.path.abspath(path))
    fd,tmp=tempfile.mkstemp(dir=directory,prefix=".pulse-",suffix=".tmp")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as out:
            json.dump(data,out,allow_nan=False)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def load_show(path, include_positions=False):
    if os.path.getsize(path)>64*1024*1024:raise ValueError('Show file too large')
    with open(path,encoding="utf-8") as src: data=json.load(src)
    if data["version"]!=1: raise ValueError("Unsupported show format")
    patch=EnterprisePatch()
    for f in data["fixtures"]: patch.add(Fixture(**f))
    def validate(levels):
        for name,values in levels.items():
            if name not in patch.fixtures: raise ValueError("Unknown fixture")
            for k,v in values.items():
                if k not in patch.levels[name] or type(v) is not int or not 0<=v<=255:
                    raise ValueError("Invalid channel value")
        return levels
    for n,values in validate(data["levels"]).items(): patch.levels[n].update(values)
    cues={}
    for c in data["cues"]:
        b,s=c["bank"],c["slot"]
        if type(b) is not int or type(s) is not int or not 1<=b<=9999 or not 0<=s<10:
            raise ValueError("Invalid executor")
        if (b,s) in cues: raise ValueError("Duplicate executor")
        cues[b,s]=validate(c["levels"])
    patch.blackout=True
    positions=validate_positions(data.get("positions",{}),patch)
    return (patch,cues,positions) if include_positions else (patch,cues)

def validate_positions(positions,patch):
    result={}
    for name,xy in positions.items():
        if name not in patch.fixtures:continue
        if not isinstance(xy,(list,tuple)) or len(xy)!=2 or any(type(v) not in (int,float) or not 0<=v<=1 for v in xy):
            raise ValueError("Invalid stage position")
        result[name]=tuple(xy)
    return result
