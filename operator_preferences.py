"""Allowlisted local preferences. Hardware and integration state are excluded."""
import json
import os
from pathlib import Path
import tempfile


DEFAULTS={"autosave_seconds":120,"autosave_versions":5,"stage_quality":"Realistic",
          "audio_device":"System default"}

def validate_preferences(values):
    if not isinstance(values,dict):
        return dict(DEFAULTS)
    result=dict(DEFAULTS)
    seconds=values.get("autosave_seconds")
    if type(seconds) is int and (seconds==0 or 15<=seconds<=3600):
        result["autosave_seconds"]=seconds
    versions=values.get("autosave_versions")
    if type(versions) is int and 1<=versions<=20:
        result["autosave_versions"]=versions
    quality=values.get("stage_quality")
    if quality in ("2D","Performance","Realistic","Off"):
        result["stage_quality"]=quality
    if values.get("stage_detail") in ("Low","Medium","High"):       # "Automatic" is what an older file without it means
        result["stage_detail"]=values["stage_detail"]
    if values.get("color_mixing") in ("All lamps","Red, green and blue only"):       # "Automatic" (color_mix.MODES) likewise
        result["color_mixing"]=values["color_mixing"]
    place=values.get("presenter")                            # program, address and port reached last; never connected to by itself
    if isinstance(place,(list,tuple)) and len(place)==3:
        from presenter_link import PROGRAMS, check_place
        try:
            if place[0] in PROGRAMS:
                result["presenter"]=[place[0],*check_place(*place[1:])]
        except (ValueError,TypeError):
            pass
    device=values.get("audio_device")
    if isinstance(device,str) and 0<len(device)<=256 and device.isprintable():
        result["audio_device"]=device
    window=values.get("window")
    if (isinstance(window,(list,tuple)) and len(window)==4 and all(type(v) is int for v in window)
            and 320<=window[0]<=16384 and 240<=window[1]<=16384
            and all(-32768<=v<=32768 for v in window[2:])):
        result["window"]=list(window)
    if type(values.get("ui_scale")) is int and 50<=values["ui_scale"]<=200:
        # 100–200 % in steps of 25; settings saved by older versions (80–150 %) map to the nearest step.
        from design_system import normalise_scale
        result["ui_scale"]=normalise_scale(values["ui_scale"])
    if isinstance(values.get("theme"),str):
        from design_system import THEMES                      # never a list of its own: Workbench was forgotten at every start
        if values["theme"] in THEMES:
            result["theme"]=values["theme"]
    if isinstance(values.get("joystick"),dict):
        from joystick import clean
        result["joystick"]=clean(values["joystick"])
    if type(values.get("sidebar_collapsed")) is bool:
        result["sidebar_collapsed"]=values["sidebar_collapsed"]
    if type(values.get("compact_navigation")) is bool:
        result["compact_navigation"]=values["compact_navigation"]
    if type(values.get("independent_lines")) is bool:         # one interface that fails does not stop the others
        result["independent_lines"]=values["independent_lines"]
    if type(values.get("auto_rdm_discovery")) is bool:
        result["auto_rdm_discovery"]=values["auto_rdm_discovery"]
    # Workspace layout (Figma 80:1358 / 80:1036 / 80:1485 shells): last mode, page and setup step,
    # what the Live deck shows, and which mode opens at start.
    if values.get("workspace_mode") in ("Live","Program","Setup"):
        result["workspace_mode"]=values["workspace_mode"]
    page=values.get("workspace_page")
    if isinstance(page,str) and 0<len(page)<=40 and page.isprintable():
        result["workspace_page"]=page
    if values.get("setup_step") in ("Connections","Fixture patch","DMX monitor","Advanced"):
        result["setup_step"]=values["setup_step"]
    if values.get("start_mode") in ("Last used","Live","Program","Setup"):
        result["start_mode"]=values["start_mode"]
    deck=values.get("live_layout")
    if isinstance(deck,dict):
        checked={}
        if deck.get("view") in ("3D","Top","Front"):
            checked["view"]=deck["view"]
        for key in ("preview","looks","cue_cards"):
            if type(deck.get(key)) is bool:
                checked[key]=deck[key]
        if checked:
            result["live_layout"]=checked
    return result

def preferences_path():
    base=os.environ.get("LOCALAPPDATA") if os.name=="nt" else os.environ.get("XDG_CONFIG_HOME")
    return (Path(base) if base else Path.home()/".config")/"PulseLightingPro"/"preferences.json"

def load_preferences(path=None):
    path=Path(path) if path else preferences_path()
    try:
        with path.open("rb") as source:
            data=source.read(8193)
        if len(data)<=8192:
            return validate_preferences(json.loads(data))
    except (OSError,ValueError):
        pass
    return dict(DEFAULTS)

def save_preferences(values,path=None):
    path=Path(path) if path else preferences_path()
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(dir=path.parent,prefix=".pulse-settings-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as target:
            json.dump(validate_preferences(values),target)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temp,path)
    finally:
        Path(temp).unlink(missing_ok=True)
