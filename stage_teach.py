"""Teach a head where the stage is: point it at corners of the stage, and Pulse works out the rest. Arithmetic, nothing is guessed from a photo.

A head that hangs with its base level turns about an upright axis. Then the spot its light makes on the floor is a turned and stretched picture of two
numbers of its pan and tilt; the stretch is its height, the turn is how it was hung, the shift is where it hangs. Three corners are enough to find these and
to notice a mistake; the fourth makes it better. Nobody has to measure the head or know its manual: the usual ranges of pan and tilt are tried, and the one
that fits is taken. How well it fits is told in metres.

It does not work for heads that stand on the floor or hang tilted: their corners do not fit, and it says so. What was taught is kept with the show
(studio_layout "taught") and changes neither the places in the plan nor the calibration there."""
import math

CORNERS = {"front left": (0, 0), "front right": (1, 0), "back left": (0, 1), "back right": (1, 1)}       # seen from the audience
PANS, TILTS = (540, 630, 360), (270, 180, 220, 300)        # degrees; the first of each is by far the most usual
GOOD, POOR = .35, 1.0                                       # metres beside the corner: fine up to here, refused from here
LEAST = 3


def check(data, fixtures):
    """What may be kept with a show: {head: {corner: [pan, tilt]}}, 0-65535."""
    result = {}
    for name, corners in (data.items() if isinstance(data, dict) else ()):
        if name in fixtures and isinstance(corners, dict):
            kept = {c: [int(v) for v in at] for c, at in corners.items()
                    if c in CORNERS and isinstance(at, (list, tuple)) and len(at) == 2 and all(type(v) is int and 0 <= v <= 65535 for v in at)}
            if kept:
                result[name] = kept
    return result


def _spot(pan, tilt, limits):
    """(across, deep) of the light on the floor for a head one metre up with no turn; None when it does not point down."""
    pan_start, pan_end, tilt_start, tilt_end = limits
    heading = math.radians(pan_start + (pan_end - pan_start) * pan / 65535)
    pitch = math.radians(tilt_start + (tilt_end - tilt_start) * tilt / 65535)
    if math.sin(pitch) > -.05:
        return None
    reach = math.cos(pitch) / -math.sin(pitch)
    return reach * math.sin(heading), reach * math.cos(heading)


def _fit(corners, dims, limits):
    """(error in metres, origin, yaw) or None."""
    spots, goals = [], []
    for corner, (pan, tilt) in corners.items():
        spot = _spot(pan, tilt, limits)
        if spot is None:
            return None
        spots.append(spot)
        goals.append((CORNERS[corner][0] * dims[0], CORNERS[corner][1] * dims[1]))
    n = len(spots)
    ms, mc = sum(s for s, _c in spots) / n, sum(c for _s, c in spots) / n
    mx, my = sum(x for x, _y in goals) / n, sum(y for _x, y in goals) / n
    size = sum((s - ms) ** 2 + (c - mc) ** 2 for s, c in spots)
    if size < 1e-6:
        return None
    a = sum((x - mx) * (s - ms) + (y - my) * (c - mc) for (s, c), (x, y) in zip(spots, goals)) / size
    b = sum((x - mx) * (c - mc) - (y - my) * (s - ms) for (s, c), (x, y) in zip(spots, goals)) / size
    height = math.hypot(a, b)
    if not .5 <= height <= 40:
        return None
    ox, oy = mx - a * ms - b * mc, my - a * mc + b * ms
    error = math.sqrt(sum((ox + a * s + b * c - x) ** 2 + (oy + a * c - b * s - y) ** 2 for (s, c), (x, y) in zip(spots, goals)) / n)
    return error, (ox, oy, height), math.degrees(math.atan2(b, a))


def solve(corners, dims):
    """{"error", "origin", "yaw", "limits"} from three or four corners; ValueError in words when they do not fit."""
    if len(corners) < LEAST:
        raise ValueError(f"has been shown {len(corners)} of at least {LEAST} corners")
    if len({tuple(at) for at in corners.values()}) < len(corners):
        raise ValueError("was given the same direction for two corners")
    fits = []                                                # the usual ranges first
    for pan in PANS:
        for tilt in TILTS:
            for way in (1, -1):
                limits = (-way * pan / 2, way * pan / 2, -90 - tilt / 2, -90 + tilt / 2)
                found = _fit(corners, dims, limits)
                if found is not None:
                    fits.append({"error": found[0], "origin": found[1], "yaw": found[2], "limits": limits})
    least = min((f["error"] for f in fits), default=POOR + 1)
    if least > POOR:
        raise ValueError("does not fit its corners. Point it at them again; a head that stands on the floor or hangs tilted cannot be taught")
    # Several ranges can fit nearly alike (from the middle of the stage all corners need the same tilt): then the most usual one is taken.
    best = next(f for f in fits if f["error"] <= max(least + .02, 1.5 * least))
    return best


def taught(app):
    layout = getattr(app, "studio_layout", None)
    return layout.setdefault("taught", {}) if layout else {}


_solved = {}


def known(app, name):
    """What is known of a head: taught, or placed, mounted and calibrated by hand; ValueError in words otherwise."""
    corners = taught(app).get(name)
    if corners:
        key = tuple(sorted((c, tuple(at)) for c, at in corners.items())), tuple(app.stage_dims[:2])
        if key not in _solved:
            if len(_solved) > 4000:
                _solved.clear()
            try:
                _solved[key] = solve(corners, app.stage_dims)
            except ValueError as error:
                _solved[key] = str(error)
        if isinstance(_solved[key], str):
            raise ValueError(_solved[key])
        return _solved[key]
    if name in app.positions and name in app.mounts and name in app.stage_calibrations:
        (x, y), (height, yaw, _kind) = app.positions[name], app.mounts[name]
        return {"error": None, "origin": (x * app.stage_dims[0], y * app.stage_dims[1], height), "yaw": yaw, "limits": app.stage_calibrations[name]}
    raise ValueError("has not been shown the corners of the stage")


def aim_at(app, name, spot):
    """(pan, tilt) that puts the light of a head on a spot, (across, deep, height) in metres; ValueError in words."""
    from position_presets import _current, aim, limits_for
    head, levels = known(app, name), app.patch.levels[name]
    return aim(head["origin"], head["yaw"], head["limits"], spot, (_current(levels, "Pan"), _current(levels, "Tilt")), limits_for(app, name))


def lands(app, name):
    """(across, deep) in metres of the light of a head on the floor now, or None."""
    from position_presets import _current
    try:
        head = known(app, name)
    except ValueError:
        return None
    levels = app.patch.levels[name]
    spot = _spot(_current(levels, "Pan"), _current(levels, "Tilt"), head["limits"])
    if spot is None:
        return None
    (ox, oy, height), turn = head["origin"], math.radians(head["yaw"])
    a, b = height * math.cos(turn), height * math.sin(turn)
    return ox + a * spot[0] + b * spot[1], oy + a * spot[1] - b * spot[0]


def teach(app, names, corner):
    """The heads point at this corner now. Returns the names; one more corner may make them ready."""
    from position_presets import _current
    if corner not in CORNERS:
        raise ValueError("Unknown corner")
    store, done = taught(app), []
    for name in names:
        levels = app.patch.levels.get(name, {})
        if "Pan" in levels and "Tilt" in levels:
            store[name] = {**store.get(name, {}), corner: [_current(levels, "Pan"), _current(levels, "Tilt")]}
            done.append(name)
    return done


def forget(app, names):
    for name in names:
        taught(app).pop(name, None)
