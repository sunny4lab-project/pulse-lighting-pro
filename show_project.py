import functools
import json
import os
import capacity
import tempfile
import shutil
from contextlib import contextmanager
from dataclasses import asdict
from enterprise_pool import EnterprisePatch
from patch_engine import Fixture
from stage_layout import DEFAULT_DIMENSIONS, dimensions, mounting
from show_storage import decode_show as decode_legacy_show
from virtual_beams import calibration, optical_profile
from programmer import join_palettes, split_palettes, validate_palettes, validate_timeline
from cue_routes import decode_routes, encode_routes
from dynamic_cues import validate_effect

_open_file = {}                                            # {"key", "data"} while a show is being opened


@contextmanager
def one_reading():
    """While a show is opened its file is read once, not once for each part of it."""
    _open_file["on"] = True
    try:
        yield
    finally:
        _open_file.clear()


def read_file(path):
    if os.path.getsize(path) > capacity.SHOW_BYTES:
        raise ValueError('Show file too large')
    facts = os.stat(path)
    key = (os.path.abspath(path), facts.st_mtime_ns, facts.st_size)
    if _open_file.get("key") == key:
        return _open_file["data"]
    with open(path, encoding="utf-8") as source:
        data = json.load(source)
    if _open_file.get("on"):
        _open_file.update(key=key, data=data)
    return data


PIECE = 256                                                # lights at a time


def pieces(data):
    """The same text as json.dumps(data), in pieces: thousands of lights and cues never hold up the DMX output meanwhile."""
    text = functools.partial(json.dumps, allow_nan=False)

    def table(levels):                                     # {light: values}
        names = list(levels)
        yield "{"
        for at in range(0, len(names), PIECE):
            yield (", " if at else "") + text({n: levels[n] for n in names[at:at + PIECE]})[1:-1]
        yield "}"
    yield "{"
    for number, (key, value) in enumerate(data.items()):
        yield (", " if number else "") + text(key) + ": "
        if key == "levels" and isinstance(value, dict):
            yield from table(value)
        elif key == "fixtures":
            yield "["
            for at in range(0, len(value), PIECE):
                yield (", " if at else "") + text(value[at:at + PIECE])[1:-1]
            yield "]"
        elif key == "cues":
            yield "["
            for at, cue in enumerate(value):
                yield ", {" if at else "{"
                for part, (name, content) in enumerate(cue.items()):
                    yield (", " if part else "") + text(name) + ": "
                    yield from table(content) if name == "levels" else (text(content),)
                yield "}"
            yield "]"
        else:
            yield text(value)
    yield "}"


def save_show(path, patch, cues, positions=None, *, stage_dimensions=DEFAULT_DIMENSIONS,
              mounts=None, calibrations=None, optics=None, palettes=None, timeline=None, cue_names=None,
              integration_routes=None, stage_views=None, screen_image=None, stage_targets=None, stage_layers=None,
              effects=None, cue_effects=None, cue_timing=None, timeline_settings=None, service=None, backup=False,
              studio=None, alive=None, pixel_looks=None, room_front=None, music=None):
    """``alive``: called again and again while a large show is written (the output's sign of life)."""
    data={"version":1,"fixtures":[asdict(f) for f in patch.fixtures.values()],
          "levels":patch.levels,"cues":[{"bank":b,"slot":s,"levels":v} for (b,s),v in cues.items()]}
    if patch.simulation_only:
        data["simulation_only"]=True
    if patch.favorite_cues:
        data["favorite_cues"]=sorted(patch.favorite_cues & cues.keys())
    if patch.show_favorites:
        from preview_math import validate_favorites
        data["show_favorites"]=validate_favorites(patch.show_favorites)
    from rdm_import import encode_records
    rdm=encode_records(patch)
    if rdm:
        data["rdm_fixtures"]=rdm
    import show_profiles
    profiles=show_profiles.encode(patch)
    if profiles:                                             # older versions read past them
        data[show_profiles.KEY]=profiles
    data["positions"]=validate_positions(positions or {},patch)
    stage_dimensions = dimensions(*stage_dimensions)
    data["stage"] = {"dimensions": stage_dimensions,
                     "mounts": validate_mounts(mounts or {}, patch, stage_dimensions[2]),
                     "calibrations": validate_calibrations(calibrations or {}, patch),
                     "optics": validate_optics(optics or {}, patch)}
    if stage_views:
        from stage_views import validate_views
        data["stage"]["views"] = validate_views(stage_views)
    if screen_image:
        data["stage"]["screen_image"] = validate_screen_image(screen_image)
    kept_layers = {name: layer for name, layer in (stage_layers or {}).items() if name in patch.fixtures}
    if kept_layers:                       # fixtures removed from the patch drop their layer
        data["stage"]["layers"] = validate_layers(kept_layers, patch.fixtures)
    if stage_targets:
        from position_presets import validate_targets
        data["stage"]["targets"] = {name: list(point) for name, point in
                                    validate_targets(stage_targets, stage_dimensions).items()}
    if room_front and tuple(room_front) != (0.0, 0.0):        # the 3D room: seats in front of a raised stage; older versions read past it
        data["stage"]["front"] = list(validate_front(room_front, stage_dimensions))
    if studio:
        import studio_layout
        if not studio_layout.is_empty(studio):          # Stage Studio marks and zones; older versions read past them
            kept = studio_layout.for_saving(studio, stage_dimensions, patch.fixtures)
            if kept:
                data["stage"]["studio"] = kept
    if effects:
        data["effects"] = validate_effect_layers(effects, patch)
    if timeline_settings:
        data["timeline_settings"] = validate_timeline_settings(timeline_settings)
    if cue_effects or cue_timing:
        from cue_playback import deserialise
        text = lambda items: {k if isinstance(k, str) else f"{k[0]}:{k[1]}": v for k, v in (items or {}).items()}
        checked_effects, checked_timing = deserialise(text(cue_effects), text(cue_timing), cues)
        data["cue_effects"] = {f"{b}:{s}": layers for (b, s), layers in checked_effects.items()}
        data["cue_timing"] = {f"{b}:{s}": timing for (b, s), timing in checked_timing.items()}
    if service:
        from service_template import validate as validate_service
        data["service"] = validate_service(service)          # the show's service template (looks, order)
    if pixel_looks and pixel_looks["looks"]:                 # older versions read past them
        from pixel_looks import check_all
        data["pixel_looks"] = check_all(pixel_looks, patch.fixtures, cues)
    if music:                                                # older versions read past them
        from auto_lights import check
        from group_paths import all_groups
        kept = check(music, cues, set(all_groups(patch.fixtures.values())))
        if kept != check({}, cues, set()):                   # a show that does not use it is written exactly as before
            data["music"] = kept
    data["palettes"], lamps = split_palettes(validate_palettes(palettes or {}))
    if lamps:                                                # older versions read past them
        data["palette_lamps"] = lamps
    data["timeline"] = validate_timeline(timeline or [], cues)
    data["integration_routes"]=encode_routes(integration_routes or {})
    if any(target not in cues for target in decode_routes(data["integration_routes"]).values()):
        raise ValueError("Integration mappings require stored executor cues")
    for cue in data["cues"]:
        key=(cue["bank"],cue["slot"])
        label=(cue_names or {}).get(key)
        if label is not None:
            cue["name"]=validate_cue_name(label)
        if patch.simulation_only and key in patch.dynamic_cues:
            cue["dynamic"]=validate_effect(patch.dynamic_cues[key],patch.fixtures)
    directory=os.path.dirname(os.path.abspath(path))
    fd,tmp=tempfile.mkstemp(dir=directory,prefix=".pulse-",suffix=".tmp")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as out:
            for number, piece in enumerate(pieces(data)):
                out.write(piece)
                if alive is not None and number % 16 == 0:
                    alive()
            out.flush()
            os.fsync(out.fileno())
        if backup and os.path.isfile(path):
            backup_fd, backup_tmp = tempfile.mkstemp(dir=directory, prefix=".pulse-backup-")
            os.close(backup_fd)
            try:
                shutil.copyfile(path, backup_tmp)
                os.replace(backup_tmp, os.fspath(path) + ".bak")
            finally:
                if os.path.exists(backup_tmp):
                    os.unlink(backup_tmp)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    import leftovers
    leftovers.clean(directory)              # what a killed earlier run left unfinished

def load_show(path, include_positions=False, *, include_stage=False, include_programming=False,
              include_cue_names=False, include_integration_routes=False, include_stage_views=False,
              include_screen_image=False, include_stage_targets=False, include_stage_layers=False):
    data=read_file(path)
    if data["version"]!=1: raise ValueError("Unsupported show format")
    marker=data.get("simulation_only",False)
    if type(marker) is not bool:
        raise ValueError("Invalid simulation-only marker")
    if "levels" not in data:
        patch, cues = decode_legacy_show(data, include_cues=True)
        patch.simulation_only=marker
        result = show_result(patch, cues, {}, (DEFAULT_DIMENSIONS, {}, {}, {}), include_positions, include_stage)
        result=(*result,{},[]) if include_programming else result
        if include_cue_names:
            result=(*result,{})
        result=(*result,{}) if include_integration_routes else result
        result=(*result,[]) if include_stage_views else result
        result=(*result,None) if include_screen_image else result
        result=(*result,{}) if include_stage_targets else result
        return (*result,{}) if include_stage_layers else result
    patch=EnterprisePatch()
    patch.simulation_only=marker
    if "show_favorites" in data:
        from preview_math import validate_favorites
        patch.show_favorites=validate_favorites(data["show_favorites"])
    patch.add_many(Fixture(**f) for f in data["fixtures"])
    def validate(levels):
        for name,values in levels.items():
            if name not in patch.fixtures: raise ValueError("Unknown fixture")
            for k,v in values.items():
                if k not in patch.levels[name] or type(v) is not int or not 0<=v<=255:
                    raise ValueError("Invalid channel value")
        return levels
    for n,values in validate(data["levels"]).items(): patch.levels[n].update(values)
    cues={}
    names={}
    for c in data["cues"]:
        b,s=c["bank"],c["slot"]
        if type(b) is not int or type(s) is not int or not 1<=b<=9999 or not 0<=s<10:
            raise ValueError("Invalid executor")
        if (b,s) in cues: raise ValueError("Duplicate executor")
        cues[b,s]=validate(c["levels"])
        if "dynamic" in c:
            if not patch.simulation_only:
                raise ValueError("Dynamic preview cues require a simulation-only show")
            patch.dynamic_cues[b,s]=validate_effect(c["dynamic"],patch.fixtures)
        if "name" in c:
            names[b,s]=validate_cue_name(c["name"])
    favorites=data.get("favorite_cues",[])
    if not isinstance(favorites,list) or len(favorites)>len(cues):
        raise ValueError("Invalid favorite cues")
    for item in favorites:
        if (not isinstance(item,list) or len(item)!=2 or any(type(part) is not int for part in item)
                or tuple(item) not in cues):
            raise ValueError("Favorite must refer to a stored cue")
        patch.favorite_cues.add(tuple(item))
    patch.blackout=True
    if "rdm_fixtures" in data:
        from rdm_import import decode_records
        patch.rdm_fixtures=decode_records(data["rdm_fixtures"],patch)
    if "light_profiles" in data:
        import show_profiles
        patch.show_profiles=show_profiles.decode(data["light_profiles"])
    positions=validate_positions(data.get("positions",{}),patch)
    stage = data.get("stage", {})
    dims = dimensions(*stage.get("dimensions", DEFAULT_DIMENSIONS))
    mounts = validate_mounts(stage.get("mounts", {}), patch, dims[2])
    calibrations = validate_calibrations(stage.get("calibrations", {}), patch)
    optics = validate_optics(stage.get("optics", {}), patch)
    result = show_result(patch, cues, positions, (dims, mounts, calibrations, optics), include_positions, include_stage)
    if include_programming:
        result=(*result,join_palettes(validate_palettes(data.get("palettes", {})),data.get("palette_lamps")),
                validate_timeline(data.get("timeline", []), cues))
    if include_cue_names:
        result=(*result,names)
    if include_integration_routes:
        routes=decode_routes(data.get("integration_routes",[]))
        if any(target not in cues for target in routes.values()):
            raise ValueError("Integration mappings require stored executor cues")
        result=(*result,routes)
    if include_stage_views:
        result=(*result,read_stage_views(stage))
    if include_screen_image:
        try:
            result=(*result,validate_screen_image(stage["screen_image"]) if "screen_image" in stage else None)
        except ValueError:
            result=(*result,None)
    if include_stage_targets:
        result=(*result,read_stage_targets(stage,dims))
    if include_stage_layers:
        try:
            result=(*result,validate_layers(stage.get("layers",{}),patch.fixtures))
        except ValueError:
            result=(*result,{})
    return result


def validate_effect_layers(layers, patch):
    """Effect layers as saved: validated, targets limited to patched fixtures (order kept)."""
    from effect_layers import EffectLayer
    result = []
    for item in layers:
        layer = EffectLayer.from_settings(item)
        layer.targets = tuple(name for name in layer.targets if name in patch.fixtures)
        result.append(layer.settings())
    if len({item["id"] for item in result}) != len(result):
        raise ValueError("Duplicate effect layer ids")
    return result


def validate_timeline_settings(settings):
    settings = dict(settings)
    loop, snap = settings.get("loop", False), settings.get("snap", 1.0)
    if type(loop) is not bool or type(snap) not in (int, float) or not 0 <= snap <= 60 or set(settings) - {"loop", "snap"}:
        raise ValueError("Invalid timeline settings")
    return {"loop": loop, "snap": float(snap)}


def load_timeline_settings(path):
    data = read_file(path)
    raw = data.get("timeline_settings") if isinstance(data, dict) else None
    return validate_timeline_settings(raw) if raw else {"loop": False, "snap": 1.0}


def load_cue_extras(path, cues):
    """Per-cue effect layers and timing ({}, {} for shows saved before them)."""
    data = read_file(path)
    if not isinstance(data, dict):
        return {}, {}
    from cue_playback import deserialise
    return deserialise(data.get("cue_effects", {}), data.get("cue_timing", {}), cues)


def load_effect_layers(path):
    """The effect layers of a saved show ([] for shows saved before effect layers)."""
    data = read_file(path)
    layers = data.get("effects", []) if isinstance(data, dict) else []
    if not isinstance(layers, list):
        raise ValueError("Show effects must be a list")
    from effect_layers import EffectLayer
    return [EffectLayer.from_settings(item).settings() for item in layers]


def validate_layers(layers, fixtures):
    """Stage layer per fixture (Fixtures inspector): {fixture name: layer name}."""
    if not isinstance(layers, dict) or len(layers) > len(fixtures):
        raise ValueError("Invalid stage layers")
    result = {}
    for name, layer in layers.items():
        if name not in fixtures:
            raise ValueError(f"Stage layer for unknown fixture {name}")
        if not isinstance(layer, str) or not 1 <= len(layer.strip()) <= 40 or not layer.isprintable():
            raise ValueError("Stage layer names are 1–40 printable characters")
        result[name] = layer.strip()
    return result


def read_stage_targets(stage, dims):
    """Position preset targets are setup data: a damaged entry must not stop a show from opening."""
    from position_presets import validate_targets
    try:
        return validate_targets(stage.get("targets", {}), dims)
    except ValueError:
        return {}


def validate_screen_image(path):
    """The LED screen artwork is stored as a file path, so shows stay small."""
    if not isinstance(path, str) or not 1 <= len(path) <= 1024 or not path.isprintable():
        raise ValueError("Invalid LED screen image path")
    if not path.lower().endswith((".png", ".jpg", ".jpeg")):
        raise ValueError("The LED screen image must be a PNG or JPEG")
    return path


def read_stage_views(stage):
    """Saved views are presentation only: a damaged list must not stop a show from opening."""
    from stage_views import validate_views
    try:
        return validate_views(stage.get("views", []))
    except ValueError:
        return []

def validate_cue_name(value):
    if not isinstance(value,str) or not 1<=len(value.strip())<=60 or not value.isprintable():
        raise ValueError("Cue names must be 1–60 printable characters")
    return value.strip()

def show_result(patch, cues, positions, stage, include_positions, include_stage):
    if include_stage:
        return patch, cues, positions, *stage
    return (patch,cues,positions) if include_positions else (patch,cues)

def validate_mounts(mounts, patch, stage_height):
    return {name: mounting(*values, stage_height) for name, values in mounts.items()
            if name in patch.fixtures}

def validate_calibrations(calibrations, patch):
    return {name: calibration(*values) for name, values in calibrations.items() if name in patch.fixtures}

def validate_optics(optics, patch):
    return {name: optical_profile(profile, patch.fixtures[name].channels) for name, profile in optics.items()
            if name in patch.fixtures}

def validate_front(value, dims):
    """(metres from the last row of seats' side to the front edge of the stage, height of the stage)."""
    if (not isinstance(value, (list, tuple)) or len(value) != 2 or any(type(v) not in (int, float) or v != v for v in value)
            or not 0 <= value[0] <= dims[1] or not 0 <= value[1] <= dims[2]):
        raise ValueError("Invalid front edge of the stage")
    return float(value[0]), float(value[1])


def load_front(path):
    stage = read_file(path).get("stage", {})
    return validate_front(stage["front"], dimensions(*stage.get("dimensions", DEFAULT_DIMENSIONS))) if "front" in stage else (0.0, 0.0)


def validate_positions(positions,patch):
    result={}
    for name,xy in positions.items():
        if name not in patch.fixtures:continue
        if not isinstance(xy,(list,tuple)) or len(xy)!=2 or any(type(v) not in (int,float) or not 0<=v<=1 for v in xy):
            raise ValueError("Invalid stage position")
        result[name]=tuple(xy)
    return result
