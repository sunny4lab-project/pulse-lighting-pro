"""Trying a new profile on the real light, one function at a time (Phase 6F). No Tk, no output of its own.

Pulse sets a value only when the operator presses the key of that step, through the ordinary Programmer, and only while the
operator has Output on. Then the operator says what the light did. That answer, with a name and a date, is the only way a
channel becomes "verified". An answer given while nothing was sent changes nothing.
Unknown channels and service channels (reset, lamp, ...) have no step: they are never tried, not even slowly.
"""
import time

import fixture_pixels

HALF = 128
WATCH = {"Red": "red", "Green": "green", "Blue": "blue", "White": "white", "Amber": "amber", "UV": "violet (UV)", "Cyan": "cyan", "Magenta": "magenta",
         "Yellow": "yellow", "Lime": "lime"}
OTHER = (("Zoom", "Zoom", "Does the beam become wider and narrower?", (30, 220)), ("Focus", "Focus", "Does the edge of the beam become sharper and softer?", (30, 220)),
         ("ColorWheel", "Colour wheel", "Does the colour change?", (0, 40)), ("Gobo", "Gobo", "Does a pattern appear in the beam?", (0, 40)),
         ("Prism", "Prism", "Does the beam split into several?", (0, 200)), ("GoboRotation", "Gobo rotation", "Does the pattern turn?", (0, 200)))


def steps(profile):
    """[{"slots", "title", "ask", "values": [{attribute: value}], "flash", "moves"}] for the functions a profile names."""
    channels = profile["channels"]
    protected = set(profile.get("protected", []))
    has = lambda name: channels.get(name, 0) != 0 and channels[name] not in protected
    colours = [c for c in WATCH if has(c)]
    segments = [parts for _n, parts in (fixture_pixels.layout(channels) or {"pixels": []})["pixels"]]
    lit = {"White": 255} if has("White") else {c: 255 for c in ("Red", "Green", "Blue") if has(c)}
    if segments:
        lit = {"White": 255} if "White" in segments[0] else {c: 255 for c in ("Red", "Green", "Blue") if c in segments[0]}
    base, result = {"Dimmer": HALF, **lit}, []
    dark = {c: 0 for c in WATCH if c in channels}
    slot = lambda *names: [channels[n] for n in names if channels.get(n, 0)]
    if has("Dimmer"):
        result.append({"slots": slot("Dimmer", "DimmerFine"), "title": "Brightness", "ask": "Does the light come on at half, then go dark?",
                       "values": [base, {**base, "Dimmer": 0}]})
    for colour in colours:
        result.append({"slots": slot(colour), "title": WATCH[colour].capitalize(), "ask": f"Is the light {WATCH[colour]}, and only that?",
                       "values": [{**dark, "Dimmer": HALF, colour: 255}]})
    if segments:
        parts = [p for p in segments[0] if p != "Dimmer"]
        for part in parts:
            result.append({"slots": slot(*(p[part] for p in segments)), "title": f"All segments {WATCH[part]}", "ask": f"Is the whole bar {WATCH[part]}, and only that?",
                           "values": [{**dark, "Dimmer": HALF, **{p[q]: 255 if q in (part, "Dimmer") else 0 for p in segments for q in p}}]})
        first = parts[0] if parts else "Dimmer"
        off = {p[q]: 0 for p in segments for q in p if q != "Dimmer"}
        result.append({"slots": [], "title": "Segments in order", "ask": f"Do the {len(segments)} segments light up one after another, from one end to the other?",
                       "values": [{**dark, **off, "Dimmer": HALF, p[first]: 255, **({p["Dimmer"]: 255} if "Dimmer" in p else {})} for p in segments]})
    for axis, words in (("Pan", "from side to side"), ("Tilt", "up and down")):
        if has(axis):
            result.append({"slots": slot(axis, axis + "Fine"), "title": axis, "ask": f"Does the head turn a little {words}, and only so?", "moves": True,
                           "values": [{**base, axis: v} for v in (115, 141, 128)]})
    for name, title, ask, (one, two) in OTHER:
        if has(name):
            result.append({"slots": slot(name), "title": title, "ask": ask, "values": [{**base, name: one}, {**base, name: two}, {**base, name: 0}]})
    for name in ("Strobe", "Shutter"):
        if has(name):
            values = _documented(profile, channels[name])
            if values:
                result.append({"slots": slot(name), "title": name, "ask": "Does the light flash slowly, and stop again?", "flash": True,
                               "values": [{**base, name: values}, {**base, name: 0}]})
    return result


def _documented(profile, slot):
    """A slow flash the chart itself describes, or None: without a chart nobody knows what a value does."""
    import re
    for low, high, words in profile.get("ranges", {}).get(str(slot), []):
        if re.search(r"strobe|flash", words, re.I) and not re.search(r"no (?:strobe|flash|function)|random|pulse", words, re.I) and high > low + 9:
            return low + (high - low) // 10
    return None


def is_real(app):
    """Would the light see it now? Output on and not in blackout."""
    live = getattr(app, "live_output", None)
    return bool(live is not None and live.running and not app.patch.blackout)


def record(profile, slots, answer, who, real, clock=time.localtime):
    """The profile after an answer: "yes" makes the slots verified (only when it was real), "no" takes their function away."""
    from fixture_intelligence import validate_profile
    who = " ".join(str(who).split())[:60]
    if answer not in ("yes", "no", "unsure"):
        raise ValueError("Answer yes, no or not sure")
    if not who:
        raise ValueError("Type your name first: a check counts only with a name")
    if not real or answer == "unsure" or not slots:
        return profile
    profile = {**profile, "channels": dict(profile["channels"]), "certainty": dict(profile.get("certainty", {})), "checked": dict(profile.get("checked", {}))}
    if answer == "yes":
        for slot in slots:
            profile["certainty"][str(slot)] = "verified"
            profile["checked"][str(slot)] = f"{who}, {time.strftime('%d %B %Y', clock())}"
        return validate_profile(profile)
    names = {offset: name for name, offset in profile["channels"].items() if offset}
    for slot in slots:
        name = names.get(slot)
        if name is None:
            continue
        del profile["channels"][name]
        profile["channels"][f"Not {name} (ch {slot})"[:64]] = slot
        profile["certainty"][str(slot)] = "unknown"
        profile["checked"].pop(str(slot), None)
    real_names = {n: o for n, o in profile["channels"].items() if o}
    for fine in ("PanFine", "TiltFine", "DimmerFine"):
        if fine in real_names and fine[:-4] not in real_names:
            offset = real_names.pop(fine)
            real_names[f"Not {fine} (ch {offset})"] = offset
            profile["certainty"][str(offset)] = "unknown"
            profile["checked"].pop(str(offset), None)
    profile["channels"] = fixture_pixels.complete(real_names)
    if not profile["checked"]:
        del profile["checked"]
    if "Dimmer" not in profile["channels"]:
        raise ValueError("Without a dimmer or a colour Pulse could not make this light dark. Correct the channels instead.")
    return validate_profile(profile)


def correct_in_show(app, old, new):
    """Give every fixture of the show with exactly the ``old`` channel map the ``new`` one, in its levels and cues too.

    A value stays with its function's name; a function the light does not have disappears. Returns the names changed."""
    from dataclasses import replace
    if old == new:
        return []
    names = [n for n, f in app.patch.fixtures.items() if f.channels == old]
    start = fixture_pixels.start_levels(new)
    for name in names:
        app.patch.fixtures[name] = replace(app.patch.fixtures[name], channels=dict(new))
        app.patch.levels[name] = {k: app.patch.levels[name].get(k, start[k]) for k in new}
        for levels in app.cues.values():
            if name in levels:
                levels[name] = {k: v for k, v in levels[name].items() if k in new}
        for bank in app.palettes.values():
            for stored in bank.values():
                if name in stored:
                    stored[name] = {k: v for k, v in stored[name].items() if k in new}
        app.manual_overrides.pop(name, None)
    if names:                                               # an undo would bring back values for channels that are no longer called so
        app.history.undo_stack.clear()
        app.history.redo_stack.clear()
        app.cue_baseline = {n: {k: v for k, v in levels.items() if n not in names or k in new} for n, levels in (app.cue_baseline or {}).items()} or app.cue_baseline
    return names


def progress(profile):
    """{"verified": n, "inferred": n, "unknown": n} over all channels."""
    sure = profile.get("certainty", {})
    count = {"verified": 0, "inferred": 0, "unknown": 0}
    names = {offset: name for name, offset in profile["channels"].items() if offset}
    from fixture_formats import STANDARD
    for slot in range(1, profile["footprint"] + 1):
        name = names.get(slot, "")
        count[sure.get(str(slot), "inferred" if name in STANDARD or fixture_pixels.is_segment(name) else "unknown")] += 1
    return count
