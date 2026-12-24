"""What a scene means for THIS rig: its fixtures, its stage, movement limits, colours and the cameras (Phase 6). Arithmetic, no AI.

``facts`` collects what is known of the lights. ``review`` returns [(weight, sentence)] with weight "good", "note" or "warn".
Brightness is relative: lamps are not measured, so it can compare two places on the stage but it cannot give lux, and it can
only compare places whose lights the operator chose or calibrated. Every sentence that rests on a guess says so.
"""
import math

from scene_sequences import nearly_white, relation

PEOPLE = ("Pulpit", "Choir", "Worship leader", "Musicians", "Altar")
SPEAKING = ("Pulpit", "Worship leader")
REFERENCE, NOMINAL = 5.0, 18.0


def facts(studio):
    """From an open Stage Studio: {fixture: {"origin", "target", "known", "angle", "has", "calibrated", "placed"}}."""
    app, result = studio.app, {}
    for name, (origin, placed) in studio.rig().items():
        target, known = studio.target(name, origin, (0, 0))
        channels = set(app.patch.fixtures[name].channels)
        result[name] = {"origin": origin, "target": target, "known": known and placed, "angle": studio.beam_angle(name),
                        "angle_known": name in studio.data["angles"], "placed": placed,
                        "colour": {"Red", "Green", "Blue"} <= channels, "dimmer": "Dimmer" in channels, "white": "White" in channels,
                        "moves": {"Pan", "Tilt"} <= channels, "calibrated": name in app.stage_calibrations}
    return result


def light_at(point, origin, target, angle):
    """Relative light of one full beam on something at ``point`` that faces the audience."""
    d = [p - o for p, o in zip(point, origin)]
    axis = [t - o for t, o in zip(target, origin)]
    far, long = math.hypot(*d), math.hypot(*axis)
    if far < .1 or long < 1e-6:
        return 0.0
    along = sum(a * b for a, b in zip(d, axis)) / long
    if along <= 0:
        return 0.0
    spread = math.tan(math.radians(angle / 2))
    ratio = math.sqrt(max(0.0, far * far - along * along)) / (along * spread)
    gain = min(6.0, (math.tan(math.radians(NOMINAL / 2)) / spread) ** 2) ** .5
    return math.exp(-2 * ratio * ratio) * gain * REFERENCE ** 2 / (far * far)


def zone_light(zone, frame, known):
    """(mean, evenness 0-1, (r, g, b) share) of the light on people in a zone. ``frame``: {fixture: (colour, level)}."""
    points = [(zone["x"] + dx * zone["width"], zone["y"] + dy * zone["depth"], zone["height"])
              for dx, dy in ((0, 0), (-.35, 0), (.35, 0), (0, -.3), (0, .3))]
    totals, colour = [], [0.0, 0.0, 0.0]
    for point in points:
        total = 0.0
        for name, (rgb, level) in frame.items():
            f = known.get(name)
            if f is None or not f["known"] or level <= 0:
                continue
            light = light_at(point, f["origin"], f["target"], f["angle"]) * level
            if light < 1e-4:
                continue
            linear = [(c / 255) ** 2.2 * light for c in rgb]
            colour = [a + b for a, b in zip(colour, linear)]
            total += .2126 * linear[0] + .7152 * linear[1] + .0722 * linear[2]
        totals.append(total)
    mean, top = sum(totals) / len(totals), max(colour) or 1.0
    return mean, (min(totals) / max(totals) if max(totals) > 0 else 0.0), tuple(c / top for c in colour)


def review(scene, known, zones, frame, rig=None):
    """[(weight, sentence)] about one scene on this rig."""
    said, recipe = [], scene.recipe
    lights = list(known)
    plain = [n for n in lights if not known[n]["colour"]]
    if recipe["colours"] and plain:
        said.append(("note", f"{len(plain)} of {len(lights)} lights cannot change colour; they only follow the brightness"))
    undimmed = [n for n in lights if not known[n]["dimmer"]]
    if recipe["intensity"] is not None and undimmed:
        said.append(("warn", f"{len(undimmed)} lights have no brightness channel and will not follow it"))
    if recipe["movement"]:
        moving = {n for e in scene.effects if e["shape"] == "Wave" for n in scene.effect_targets("Wave", _Channels.of(known))}
        said.append(("note", f"{len(moving)} heads move") if moving else ("note", "No light in this show can move for this scene"))
        swing = into_the_front(scene, known, moving)
        if swing:
            said.append(("warn", f"{len(swing)} heads may sweep over the front rows: check the swing with somebody standing there"))
    if recipe["colours"] and len(recipe["colours"]) == 2:
        said.append(("good", "The two colours are " + relation(*recipe["colours"])))
    guessed = [n for n in lights if not known[n]["known"]]
    if guessed:
        said.append(("note", f"Where {len(guessed)} lights point is not known, so they are left out of the camera check"))
    people = [z for z in zones if z["kind"] in PEOPLE and any(known.get(n, {}).get("known") for n in z["fixtures"])]
    levels = []
    for zone in people:
        mean, even, colour = zone_light(zone, frame, known)
        if mean <= .002:
            said.append(("warn", f"{zone['name']}: no light reaches the faces"))
            continue
        levels.append((mean, zone["name"]))
        if even < .5:
            said.append(("note", f"{zone['name']}: uneven, the darkest spot gets {even * 100:.0f} % of the brightest"))
        if min(colour) < .35 and zone["kind"] in SPEAKING:
            shade = ("red", "green", "blue")[colour.index(max(colour))]
            said.append(("warn", f"{zone['name']}: strongly {shade} light on faces; skin will look unnatural on camera"))
        elif zone["kind"] in SPEAKING:
            said.append(("good", f"{zone['name']}: near-white light on faces, fit for cameras"))
    if len(levels) > 1:
        high, low = max(levels), min(levels)
        stops = math.log2(high[0] / low[0])
        if stops > 1.5:
            said.append(("warn", f"{high[1]} gets about {stops:.1f} camera stops more light than {low[1]}: one of them will be too dark or too bright"))
        else:
            said.append(("good", f"The zones are within {stops:.1f} camera stops of each other"))
    elif not people:
        said.append(("note", "No zone for people has a light with a known aim, so faces and cameras cannot be judged"))
    if recipe["part"] in ("Sermon", "Scripture reading", "Conference") and recipe["colours"] and not nearly_white(recipe["colours"][0]):
        said.append(("warn", "Strong colour while somebody speaks: near white is easier on faces and cameras"))
    order = {"warn": 0, "note": 1, "good": 2}
    return sorted(said, key=lambda s: order[s[0]])


class _Channels:
    """Just enough of a fixture for Scene.effect_targets."""

    def __init__(self, f):
        self.channels = [*(("Pan", "Tilt") if f["moves"] else ()), *(("Red", "Green", "Blue") if f["colour"] else ()),
                         *(("Dimmer",) if f["dimmer"] else ())]

    @classmethod
    def of(cls, known):
        return {n: cls(f) for n, f in known.items()}


def into_the_front(scene, known, moving):
    """Calibrated heads whose swing passes over people in front of the stage (y < 0, below 2 m)."""
    depth = max((e["depth"] for e in scene.effects if e["shape"] == "Wave"), default=0) / 100
    result = []
    for name in moving:
        f = known[name]
        if not f["calibrated"]:
            continue
        ox, oy, oz = f["origin"]
        tx, ty, tz = f["target"]
        reach, tilt = math.hypot(tx - ox, ty - oy), math.atan2(oz - tz, math.hypot(tx - ox, ty - oy))
        if reach < 1e-6 or ty >= oy:
            continue
        swung = tilt - depth * math.radians(90)              # half of a usual 180 degree tilt range, towards the audience
        for down in (oz, oz - 2.0):
            y = oy - (down / math.tan(swung) if swung > .02 else 99) * (oy - ty) / reach
            if y < 0:
                result.append(name)
                break
    return result
