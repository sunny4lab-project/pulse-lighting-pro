import capacity
import json
import os
import tempfile
from pathlib import Path
from enterprise_pool import EnterprisePatch
from patch_engine import Fixture

def save_show(path, patch, cues=None):
    data={"version":1,"fixtures":[{"name":f.name,"universe":f.universe,"address":f.address,"footprint":f.footprint,"channels":f.channels,"group":f.group,"levels":patch.levels[f.name]} for f in patch.fixtures.values()]}
    data["cues"]=[{"bank":b,"slot":s,"levels":v} for (b,s),v in (cues or {}).items()]
    path=Path(path)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".pulse-",suffix=".tmp")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as stream:
            json.dump(data,stream,indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def load_show(path, include_cues=False):
    path=Path(path)
    if path.stat().st_size>capacity.SHOW_BYTES: raise ValueError("Show file too large")
    data=json.loads(path.read_text(encoding="utf-8"))
    return decode_show(data, include_cues)

def decode_show(data, include_cues=False):
    if data.get("version")!=1: raise ValueError("Unsupported show format")
    patch=EnterprisePatch()
    for item in data["fixtures"]:
        f=Fixture(**{k:item[k] for k in ("name","universe","address","footprint","channels","group")})
        patch.add(f)
        for channel,value in item["levels"].items():
            patch.set_level([f.name],channel,value)
    patch.blackout=True
    cues={}
    for item in data.get("cues",[]):
        b,s=item["bank"],item["slot"]
        if type(b) is not int or type(s) is not int or not 1<=b<=9999 or not 0<=s<10 or (b,s) in cues:
            raise ValueError("Invalid executor address")
        levels={}
        for name,values in item["levels"].items():
            if name not in patch.fixtures: continue
            levels[name]={}
            for k,v in values.items():
                if k not in patch.levels[name]: continue
                if type(v) is not int or not 0<=v<=255: raise ValueError("Invalid cue level")
                levels[name][k]=v
        cues[b,s]=levels
    return (patch,cues) if include_cues else patch
