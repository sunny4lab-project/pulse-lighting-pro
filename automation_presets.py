"""Ways for the automatic to behave, under a name, for every show on this computer (Phase 8B).

A preset holds how fast, how deep and how often. It never holds what belongs to one place: groups, protected groups, scenes, the order, the room's
sensitivity and timing. And it never switches anything on: neither the automatic nor the light that follows the music."""
import auto_lights

FILE, MOST = "automation-presets.json", 40
FOLLOW = ("shape", "every", "depth", "bars", "effects", "palettes")
BUILT_IN = {
    "Calm: long fades, light that breathes": {"fade": 8.0, "least_seconds": 60.0, "follow": {"shape": "Breathe", "every": "Every bar", "depth": .15, "bars": 8, "effects": False}},
    "Worship: slow and soft": {"fade": 6.0, "least_seconds": 40.0, "follow": {"shape": "Breathe", "every": "Every bar", "depth": .25, "bars": 4, "effects": True}},
    "Praise: on the beat": {"fade": 2.0, "least_seconds": 20.0, "follow": {"shape": "Pulse", "every": "Every beat", "depth": .35, "bars": 4, "effects": True}},
    "Concert: strong and quick": {"fade": 1.0, "least_seconds": 12.0, "follow": {"shape": "Steps", "every": "Every beat", "depth": .5, "bars": 2, "effects": True}},
}


def path():
    from operator_preferences import preferences_path
    return preferences_path().with_name(FILE)


def of(settings):
    return {"fade": settings["fade"], "least_seconds": settings["least_seconds"], "follow": {name: settings["follow"][name] for name in FOLLOW}}


def checked(preset):
    if not isinstance(preset, dict) or not isinstance(preset.get("follow", {}), dict):
        raise ValueError("Unknown preset")
    return of(auto_lights.check({"fade": preset.get("fade", 4.0), "least_seconds": preset.get("least_seconds", 20.0),
                                 "follow": {k: v for k, v in preset.get("follow", {}).items() if k in FOLLOW}}, {}, set()))


def load():
    """Own presets. A damaged one is left out, a damaged file is as none."""
    from sync_desk import name_of, read
    try:
        entries = read(path())
    except (OSError, ValueError):
        return {}
    found = {}
    for name, entry in list(entries.items())[:MOST] if isinstance(entries, dict) else ():
        try:
            found[name_of(name)] = checked(entry)
        except (ValueError, TypeError, AttributeError):
            pass
    return found


def save(name, settings):
    from sync_desk import name_of, write
    name, own = name_of(name), load()
    if name in BUILT_IN:
        raise ValueError("This name belongs to a preset of Pulse. Choose another")
    if name not in own and len(own) >= MOST:
        raise ValueError(f"At most {MOST} presets. Delete one first")
    write(path(), {**own, name: of(settings)})
    return name


def delete(name):
    from sync_desk import write
    own = load()
    own.pop(name, None)
    write(path(), own)


def take(deck, name, colours):
    """Use one. Color palettes this show does not have are left out; without any the show's own choice stays."""
    preset = checked(BUILT_IN[name]) if name in BUILT_IN else load()[name]
    follow = dict(preset["follow"])
    follow["palettes"] = [p for p in follow["palettes"] if p in colours] or deck.settings["follow"]["palettes"]
    deck.change(fade=preset["fade"], least_seconds=preset["least_seconds"], follow={**deck.settings["follow"], **follow})
