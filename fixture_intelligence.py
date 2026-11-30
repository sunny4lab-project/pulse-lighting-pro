from dataclasses import dataclass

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
    footprint=int(profile["footprint"])
    channels=dict(profile["channels"])
    if not 1<=footprint<=512 or "Dimmer" not in channels:
        raise ValueError("Verified dimmer and footprint required")
    if any(type(v) is not int or not 1<=v<=footprint for v in channels.values()) or len(set(channels.values()))!=len(channels):
        raise ValueError("Invalid channel offsets")
    return {"manufacturer":str(profile.get("manufacturer","Unknown")),
            "model":str(profile["model"]),"footprint":footprint,"channels":channels}
