from dataclasses import dataclass
import json

import fixture_pixels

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
    fixture_pixels.check_channels(channels,footprint)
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
    if "kind" in profile:                                   # what sort of light the maker says it is; nothing depends on it
        from capabilities import KINDS
        if profile["kind"] not in KINDS:
            raise ValueError(f"kind is one of {', '.join(KINDS)}")
        result["kind"]=profile["kind"]
    if "rdm" in profile:
        rdm=profile["rdm"]
        if not isinstance(rdm,dict) or set(rdm)!={"manufacturer_id","model_id","personality"}:
            raise ValueError("RDM identity requires manufacturer_id, model_id and personality")
        for key,low,high in (("manufacturer_id",1,65534),("model_id",0,65535),("personality",1,255)):
            if type(rdm[key]) is not int or not low<=rdm[key]<=high:
                raise ValueError(f"Invalid RDM {key}")
        result["rdm"]=dict(rdm)
    if "ranges" in profile:
        result["ranges"]=validate_ranges(profile["ranges"],footprint)
    if "defaults" in profile:
        defaults=profile["defaults"]
        if (not isinstance(defaults,dict) or len(defaults)>footprint
                or any(not isinstance(k,str) or not k.isascii() or not k.isdecimal() or len(k)>3
                       or not 1<=int(k)<=footprint or type(v) is not int or not 0<=v<=255
                       for k,v in defaults.items())):
            raise ValueError("Documented defaults are {channel: value} with values 0-255")
        result["defaults"]={str(int(k)):v for k,v in defaults.items()}
    if "protected" in profile:
        protected=profile["protected"]
        if (not isinstance(protected,list) or len(protected)>footprint
                or any(type(n) is not int or not 1<=n<=footprint for n in protected)):
            raise ValueError("Protected command channels are channel numbers within the footprint")
        result["protected"]=sorted(set(protected))
    if "intensity" in profile:
        intensity=profile["intensity"]
        if (not isinstance(intensity,list) or len(intensity)>footprint
                or any(type(n) is not int or not 1<=n<=footprint for n in intensity)):
            raise ValueError("Intensity channels are channel numbers within the footprint")
        result["intensity"]=sorted(set(intensity))
    if "certainty" in profile:
        # How each channel's function is known. Missing for profiles made before this was recorded.
        certainty=profile["certainty"]
        if (not isinstance(certainty,dict) or len(certainty)>footprint
                or any(not isinstance(k,str) or not k.isascii() or not k.isdecimal() or len(k)>3
                       or not 1<=int(k)<=footprint or v not in CERTAINTY for k,v in certainty.items())):
            raise ValueError("Certainty is verified, inferred or unknown for channels of the footprint")
        result["certainty"]={str(int(k)):v for k,v in certainty.items()}
    if "checked" in profile:
        # Who saw which channel do what on the real fixture: {"<channel>": "name, date"}.
        checked=profile["checked"]
        if (not isinstance(checked,dict) or len(checked)>footprint
                or any(not isinstance(k,str) or not k.isascii() or not k.isdecimal() or len(k)>3 or not 1<=int(k)<=footprint
                       or not isinstance(v,str) or not v.strip() or len(v)>120 or not v.isprintable() for k,v in checked.items())):
            raise ValueError("Checked channels name who saw them and when")
        result["checked"]={str(int(k)):v.strip() for k,v in checked.items()}
        wrong=[k for k,v in result.get("certainty",{}).items() if v=="verified" and k not in result["checked"]]
        if wrong:
            raise ValueError(f"Channel {wrong[0]} is called verified, but nobody is named who saw it")
    elif "verified" in result.get("certainty",{}).values():
        raise ValueError("A verified channel names who saw it work")
    if "revision" in profile:
        # A later, separately kept version of a profile (the earlier file stays as it was).
        revision=profile["revision"]
        if type(revision) is not int or not 1<=revision<=999:
            raise ValueError("revision is a whole number 1-999")
        result["revision"]=revision
    if "supersedes" in profile:
        note=profile["supersedes"]
        if not isinstance(note,str) or not note.strip() or len(note)>200 or not note.isprintable():
            raise ValueError("supersedes is a short note naming the earlier profile")
        result["supersedes"]=note.strip()
    if "defaults_checked" in profile:
        # Where the importer looked for default values and found none (e.g. a Lightkey project's
        # Defaults Preset): shown with every slot that has no evidence. Never a value.
        note=profile["defaults_checked"]
        if not isinstance(note,str) or len(note)>200:
            raise ValueError("defaults_checked is a short note")
        result["defaults_checked"]=note
    return result


CERTAINTY = ("verified", "inferred", "unknown")


def validate_ranges(ranges,footprint):
    """Documented DMX value ranges per channel: {"<channel>": [[low, high, label], ...]}.

    They describe what the fixture's chart says each value does (for the mapping review).
    Pulse never derives a channel function from them; a range the chart labels as inactive
    (no function, closed, off) is offered as evidence for the proposed safe frame, which the
    operator reviews before arming."""
    if not isinstance(ranges,dict) or len(ranges)>footprint:
        raise ValueError("Documented ranges must be an object keyed by channel")
    result={}
    for key,entries in ranges.items():
        if (not isinstance(key,str) or not key.isascii() or not key.isdecimal() or len(key)>3
                or not 1<=int(key)<=footprint):
            raise ValueError("Documented ranges must use channel numbers within the footprint")
        if not isinstance(entries,list) or not 1<=len(entries)<=64:
            raise ValueError("Each documented channel needs 1–64 ranges")
        kept=[]
        for entry in entries:
            if (not isinstance(entry,list) or len(entry)!=3 or any(type(n) is not int for n in entry[:2])
                    or not 0<=entry[0]<=entry[1]<=255 or not isinstance(entry[2],str)
                    or not entry[2].strip() or len(entry[2])>64 or not entry[2].isprintable()):
                raise ValueError("Each documented range is [low, high, label] with 0 ≤ low ≤ high ≤ 255")
            kept.append([entry[0],entry[1],entry[2].strip()])
        result[str(int(key))]=kept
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
