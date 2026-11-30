import json
import os
import tempfile
from pathlib import Path
from enterprise_pool import EnterprisePatch
from patch_engine import Fixture

def save_show(path, patch):
    data={"version":1,"fixtures":[{"name":f.name,"universe":f.universe,"address":f.address,"footprint":f.footprint,"channels":f.channels,"group":f.group,"levels":patch.levels[f.name]} for f in patch.fixtures.values()]}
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

def load_show(path):
    path=Path(path)
    if path.stat().st_size>64*1024*1024: raise ValueError("Show file too large")
    data=json.loads(path.read_text(encoding="utf-8"))
    if data.get("version")!=1: raise ValueError("Unsupported show format")
    patch=EnterprisePatch()
    for item in data["fixtures"]:
        f=Fixture(**{k:item[k] for k in ("name","universe","address","footprint","channels","group")})
        patch.add(f)
        for channel,value in item["levels"].items():
            patch.set_level([f.name],channel,value)
    patch.blackout=True
    return patch
