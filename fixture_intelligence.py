from dataclasses import dataclass
import json

@dataclass(frozen=True)
class Device:
    uid: int
    manufacturer: str
    model: str
    footprint: int

def discover(transport, limit=1024):
    """Transport must implement actual RDM discovery and device-info requests.
    No discovery is inferred from ordinary DMX output."""
    devices=[]
    seen=set()
    for uid in transport.discover_uids():
        if not isinstance(uid,int) or not 0<=uid<2**48 or uid in seen:
            continue
        if len(seen)>=limit: break
        seen.add(uid)
        info=transport.device_info(uid)
        footprint=int(info["footprint"])
        if 1<=footprint<=512:
            devices.append(Device(uid,str(info["manufacturer"]),str(info["model"]),footprint))
    return devices

def validate_profile(profile):
    if not isinstance(profile,dict):
        raise ValueError("Fixture profile must be a JSON object")
    footprint=profile.get("footprint")
    if isinstance(footprint,str) and footprint.isascii() and footprint.isdecimal() and len(footprint)<=3:
        footprint=int(footprint)
    channels=profile.get("channels")
    if type(footprint) is not int or not isinstance(channels,dict):
        raise ValueError("Enter a whole-number footprint and named channel offsets")
    if not 1<=footprint<=512 or "Dimmer" not in channels:
        raise ValueError("Verified dimmer and footprint required")
    if any(not isinstance(key,str) or not key.strip() or key!=key.strip() or len(key)>64
           or not key.isprintable() for key in channels):
        raise ValueError("Channel names must be 1–64 printable characters without surrounding spaces")
    if len({key.casefold() for key in channels})!=len(channels):
        raise ValueError("Channel names must be unique regardless of case")
    if any(type(v) is not int or not 1<=v<=footprint for v in channels.values()) or len(set(channels.values()))!=len(channels):
        raise ValueError("Invalid channel offsets")
    for axis in ("Dimmer","Pan","Tilt"):
        if axis+"Fine" in channels and axis not in channels:
            raise ValueError(f"{axis} fine requires its coarse channel")
    manufacturer=profile.get("manufacturer","Unknown")
    model=profile.get("model")
    if any(not isinstance(value,str) or not value.strip() or len(value)>128 or not value.isprintable()
           for value in (manufacturer,model)):
        raise ValueError("Enter printable manufacturer and model names")
    result={"manufacturer":manufacturer.strip(),"model":model.strip(),
            "footprint":footprint,"channels":dict(channels)}
    if profile.get("preview_only") is True:
        result["preview_only"]=True
    if "documentation" in profile:
        documentation=profile["documentation"]
        if not isinstance(documentation,str) or not documentation.strip() or len(documentation)>256 or not documentation.isprintable():
            raise ValueError("Enter a printable manual or chart reference")
        result["documentation"]=documentation.strip()
    if "rdm" in profile:
        rdm=profile["rdm"]
        if not isinstance(rdm,dict) or set(rdm)!={"manufacturer_id","model_id","personality"}:
            raise ValueError("RDM identity requires manufacturer_id, model_id and personality")
        for key,low,high in (("manufacturer_id",1,65534),("model_id",0,65535),("personality",1,255)):
            if type(rdm[key]) is not int or not low<=rdm[key]<=high:
                raise ValueError(f"Invalid RDM {key}")
        result["rdm"]=dict(rdm)
    return result


def parse_profile(text):
    def unique_object(pairs):
        result={}
        for key,value in pairs:
            if key in result:
                raise ValueError(f"Duplicate fixture profile field: {key}")
            result[key]=value
        return result
    return validate_profile(json.loads(text,object_pairs_hook=unique_object))


def compare_rdm_profile(profile, device):
    profile=validate_profile(profile)
    if device.get("footprint")!=profile["footprint"]:
        return "Mismatch: DMX footprint differs"
    identity=profile.get("rdm")
    if identity is None or any(device.get(key) is None for key in identity):
        return "Inconclusive: footprint agrees; complete RDM identity is unavailable"
    for key,value in identity.items():
        if device[key]!=value:
            return f"Mismatch: RDM {key.replace('_',' ')} differs"
    address=device.get("address")
    if type(address) is not int or not 1<=address<=513-profile["footprint"]:
        return "Identity agrees; address is unassigned or does not fit one universe"
    return "RDM identity agrees; channel behavior still needs physical verification"
