"""Position presets for the Fixtures workspace (Figma 48:906, "Position presets").

A preset aims each selected moving head at a configured stage target. The aim is worked out
from the fixture's stage placement (plan position and mounting height and yaw) and its pan/tilt
calibration (the angles DMX 0 and full reach), the same geometry the Visualizer draws with.
Nothing is guessed: a preset whose target is not configured is unavailable, and a fixture
without mounting or calibration is left where it is and reported. Movement limits (the
console's per-fixture limits and the reviewed Installation Output ranges) are respected: an aim
outside them is not sent.

Stage targets are stored with the show: name -> (x, y) as fractions of the stage plan, the same
convention as fixture positions, and a height in metres above the stage floor.
"""
import math

TARGETS = ("Center", "Stage Left", "Stage Right", "Pulpit", "Band", "Audience")
# Formations spread the selection between two targets, ordered by the fixtures' stage position.
FORMATIONS = {"Cross Left": ("Stage Left", "Center", True),
              "Cross Right": ("Center", "Stage Right", True),
              "Fan Out": ("Stage Left", "Stage Right", False)}
PRESETS = (*TARGETS, *FORMATIONS)
MAX_TARGETS = 64


class AimError(ValueError):
    pass


def validate_targets(targets, dims):
    """{name: (x, y, height)} with x, y plan fractions and a height inside the stage."""
    if not isinstance(targets, dict) or len(targets) > MAX_TARGETS:
        raise ValueError("Invalid stage targets")
    result = {}
    for name, point in targets.items():
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40 or not name.isprintable():
            raise ValueError("Stage target names are 1–40 printable characters")
        if (not isinstance(point, (list, tuple)) or len(point) != 3
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in point)):
            raise ValueError(f"Stage target {name} needs x, y and height")
        x, y, z = (float(v) for v in point)
        if not (0 <= x <= 1 and 0 <= y <= 1 and 0 <= z <= dims[2]):
            raise ValueError(f"Stage target {name} must be on the stage plan and below the stage height")
        result[name.strip()] = (x, y, z)
    return result


def required_targets(preset):
    if preset in FORMATIONS:
        return FORMATIONS[preset][:2]
    return (preset,)


def fixture_setup(app, name):
    """What a fixture is missing for aimed presets, as operator words (empty when ready)."""
    fixture = app.patch.fixtures[name]
    missing = []
    if not {"Pan", "Tilt"} <= fixture.channels.keys():
        return ["no pan/tilt"]
    if name not in app.positions:
        missing.append("stage position")
    if name not in app.mounts:
        missing.append("mounting")
    if name not in app.stage_calibrations:
        missing.append("pan/tilt calibration")
    return missing


def limits_for(app, name):
    """16-bit (low, high) per axis: the console's movement limits and the reviewed output ranges."""
    result = {}
    for axis in ("Pan", "Tilt"):
        low, high = 0, 65535
        for source in (getattr(app, "movement_limits", {}).get(name, {}),
                       (getattr(app, "reviewed_ranges", None) or {}).get(name, {})):
            bounds = source.get(axis)
            if bounds:
                low, high = max(low, int(bounds[0])), min(high, int(bounds[1]))
        result[axis] = (low, high)
    return result


def _current(levels, axis):
    coarse = levels.get(axis, 128)
    fine = levels.get(axis + "Fine")
    return coarse * 257 if fine is None else coarse * 256 + fine


def aim(origin, yaw, calibration, target, current=(32768, 32768), limits=None):
    """16-bit (pan, tilt) that points a fixture at origin (metres) with this yaw and calibration
    at target (metres). The beam direction is (sin h cos p, cos h cos p, sin p), with
    h = yaw + pan_start + span * pan_fraction and p = tilt_start + span * tilt_fraction."""
    vx, vy, vz = (t - o for t, o in zip(target, origin))
    if math.hypot(vx, vy, vz) < 1e-3:
        raise AimError("is at the target")
    heading = math.degrees(math.atan2(vx, vy))
    pitch = math.degrees(math.atan2(vz, math.hypot(vx, vy)))
    pan_start, pan_end, tilt_start, tilt_end = calibration
    if pan_end == pan_start or tilt_end == tilt_start:
        raise AimError("has an empty pan or tilt calibration")
    limits = limits or {"Pan": (0, 65535), "Tilt": (0, 65535)}
    reachable = []
    # The same direction is reached with (h, p) or (h + 180, 180 - p), each modulo 360.
    for h, p in ((heading, pitch), (heading + 180, 180 - pitch)):
        for turn in range(-3, 4):
            tilt_fraction = (p + 360 * turn - tilt_start) / (tilt_end - tilt_start)
            if not 0 <= tilt_fraction <= 1:
                continue
            for spin in range(-3, 4):
                pan_fraction = (h - yaw + 360 * spin - pan_start) / (pan_end - pan_start)
                if 0 <= pan_fraction <= 1:
                    reachable.append((round(pan_fraction * 65535), round(tilt_fraction * 65535)))
    if not reachable:
        raise AimError("cannot reach the target within its pan/tilt calibration")
    allowed = [(pan, tilt) for pan, tilt in reachable
               if limits["Pan"][0] <= pan <= limits["Pan"][1] and limits["Tilt"][0] <= tilt <= limits["Tilt"][1]]
    if not allowed:
        raise AimError("would leave its movement limits")
    return min(allowed, key=lambda value: abs(value[0] - current[0]) + abs(value[1] - current[1]))


def _target_points(app, preset, names):
    """Each fixture's target point in metres, or an error message for the whole preset."""
    W, D, _H = app.stage_dims
    targets = getattr(app, "stage_targets", {}) or {}
    needed = [target for target in required_targets(preset) if target not in targets]
    if needed:
        raise AimError(f"Set the {' and '.join(needed)} stage target{'s' if len(needed) > 1 else ''} first "
                       "(Position presets → + Target).")
    def metres(point):
        return (point[0] * W, point[1] * D, point[2])
    if preset not in FORMATIONS:
        point = metres(targets[preset])
        return {name: point for name in names}
    first, second, crossed = FORMATIONS[preset]
    ends = sorted((metres(targets[first]), metres(targets[second])), key=lambda p: (p[0], p[1]))
    ordered = sorted(names, key=lambda name: (app.positions[name][0], app.positions[name][1], name))
    if crossed:
        ordered.reverse()
    count = len(ordered)
    result = {}
    for index, name in enumerate(ordered):
        t = .5 if count == 1 else index / (count - 1)
        result[name] = tuple(a + (b - a) * t for a, b in zip(*ends))
    return result


def plan(app, preset, names):
    """(values, skipped): {name: (pan, tilt)} to send and {name: reason} for fixtures left alone."""
    if preset not in PRESETS:
        raise AimError(f"Unknown position preset {preset}")
    movers = [name for name in names if {"Pan", "Tilt"} <= app.patch.fixtures[name].channels.keys()]
    skipped = {name: "has no pan/tilt" for name in names if name not in movers}
    if not movers:
        raise AimError("Select moving fixtures (with pan and tilt) first.")
    ready = []
    for name in movers:
        missing = fixture_setup(app, name)
        if missing:
            skipped[name] = "needs " + " and ".join(missing)
        else:
            ready.append(name)
    if not ready:
        raise AimError("No selected fixture is set up for aimed presets: " +
                       "; ".join(f"{name} {reason}" for name, reason in list(skipped.items())[:4]))
    points = _target_points(app, preset, ready)
    W, D, _H = app.stage_dims
    values = {}
    for name in ready:
        x, y = app.positions[name]
        height, yaw, _kind = app.mounts[name]
        levels = app.patch.levels[name]
        try:
            values[name] = aim((x * W, y * D, height), yaw, app.stage_calibrations[name], points[name],
                               (_current(levels, "Pan"), _current(levels, "Tilt")), limits_for(app, name))
        except AimError as exc:
            skipped[name] = str(exc)
    return values, skipped


def preset_state(app, preset, names):
    """('ready' | 'setup', short note) for the preset button and its tooltip."""
    targets = getattr(app, "stage_targets", {}) or {}
    needed = [target for target in required_targets(preset) if target not in targets]
    if needed:
        return "setup", f"Needs the {' and '.join(needed)} target"
    movers = [name for name in names if {"Pan", "Tilt"} <= app.patch.fixtures[name].channels.keys()]
    if not movers:
        return "setup", "Select moving fixtures"
    unready = [name for name in movers if fixture_setup(app, name)]
    if len(unready) == len(movers):
        return "setup", "Selected fixtures need mounting or calibration"
    if unready:
        return "ready", f"{len(unready)} of {len(movers)} need setup and stay put"
    return "ready", f"Aims {len(movers)} fixture{'s' if len(movers) != 1 else ''}"


def recall(app, preset, names=None):
    """Aim the programmer selection. Returns (moved names, {skipped name: reason})."""
    names = list(app.programmer_targets() if names is None else names)
    values, skipped = plan(app, preset, names)
    if values:
        app.program_fixture_positions(values)
    return sorted(values), skipped
