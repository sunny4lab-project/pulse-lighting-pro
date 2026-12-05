"""Validate and replay simulation-only pixel and movement cue configurations."""
import math

from fixture_attributes import set_attributes, set_position

PIXEL_EFFECTS = ("Gradient", "Horizontal chase", "Vertical chase", "Wave", "Rainbow", "Ripple", "Audio pulse")


def _number(value, low, high):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError("Invalid dynamic cue parameter")
    return float(value)


def _point(value):
    if not isinstance(value,(tuple,list)) or len(value)!=2:
        raise ValueError("A dynamic cue point needs two coordinates")
    return [_number(axis,0,1) for axis in value]


def validate_effect(config, fixtures):
    if not isinstance(config,dict) or config.get("kind") not in ("pixel","curve"):
        raise ValueError("Invalid dynamic cue kind")
    coordinates=config.get("targets")
    if not isinstance(coordinates,dict) or not 1<=len(coordinates)<=1024:
        raise ValueError("Dynamic cues need 1–1024 fixture targets")
    targets={}
    pixel=config["kind"]=="pixel"
    required={"Red","Green","Blue"} if pixel else {"Pan","Tilt"}
    for name,point in coordinates.items():
        if name not in fixtures or not required <= fixtures[name].channels.keys():
            raise ValueError("Dynamic cue target is missing required channels")
        targets[name]=_point(point)
    result={"kind":config["kind"],"targets":targets,"rate":_number(config.get("rate"),-4,4)}
    if pixel:
        if config.get("effect") not in PIXEL_EFFECTS:
            raise ValueError("Unknown pixel effect")
        result.update(effect=config["effect"],intensity=_number(config.get("intensity"),0,1))
    else:
        nodes=config.get("nodes")
        if not isinstance(nodes,(list,tuple)) or not 3<=len(nodes)<=64:
            raise ValueError("A movement cue needs 3–64 nodes")
        result.update(nodes=[_point(point) for point in nodes], phase=_number(config.get("phase"),0,1),
                      spread=_number(config.get("spread"),0,1),
                      acceleration=_number(config.get("acceleration",0),0,1))
    return result


def render_dynamic(patch, config, elapsed, energy, limits):
    if not patch.simulation_only or patch.blackout:
        return
    from advanced_preview import curve_at, pixel_values
    phase=elapsed*config["rate"]
    targets=config["targets"]
    for index,(name,(x,y)) in enumerate(targets.items()):
        if name not in patch.levels:
            continue
        if config["kind"]=="pixel":
            values=pixel_values(config["effect"],x,y,phase,energy,"White" in patch.levels[name])
            set_attributes(patch,[name],{key:round(value*config["intensity"]) for key,value in values.items()})
        else:
            cycle=phase % 1
            eased=cycle*cycle*(3-2*cycle)
            cycle+=(eased-cycle)*config["acceleration"]
            progress=cycle+config["phase"]+index*config["spread"]/len(targets)
            for axis,value in zip(("Pan","Tilt"),curve_at(config["nodes"],progress)):
                set_position(patch,[name],axis,round(value*65535),limits)
