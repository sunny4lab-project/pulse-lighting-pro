"""What a light can do, read from its channels: never from its name, and never guessed.

The engine asks for these, not for kinds of light. A new kind needs a profile, no change of the program. What a light *is*
(a beam or a wash head, a blinder or a front light) cannot be seen from channels; the profile may state it as "kind"."""
import fixture_pixels as fp

KINDS = {"beam": "Moving head, beam", "wash": "Moving head, wash", "spot": "Moving head, spot", "hybrid": "Moving head, hybrid", "bar": "LED bar",
         "pixel": "Pixel bar", "front": "Front light", "spotlight": "Theatrical spotlight", "par": "PAR", "panel": "Wash panel", "blinder": "Blinder",
         "strobe": "Strobe", "other": "Other"}
BEAM = ("Zoom", "Focus", "Frost", "Iris", "Prism", "Gobo", "GoboRotation", "ColorWheel")
WORDS = {"dimmer": "its own dimmer", "colour": "colour", "segments": "segments", "movement": "pan and tilt",
         "strobe": "strobe or shutter", "beam": "beam functions"}


def of(channels):
    """{capability: detail}. Only what Pulse really drives."""
    from installation_output import transmittable
    drives = {name for name in channels if transmittable(name, channels)}
    found = {}
    if "Dimmer" in drives:
        found["dimmer"] = 16 if "DimmerFine" in channels else 8
    elif channels.get("Dimmer") == fp.CALCULATED:
        found["calculated"] = True
    segments = fp.segments(channels)
    colours = [c for c in channels if c in drives and fp.is_colour(c)]
    if segments:
        found["segments"] = len(segments)
        colours = colours or [c for c in fp.COLOURS if f"Pixel 1 {c}" in channels]
    if colours:
        found["colour"] = tuple(colours)
    if {"Pan", "Tilt"} & drives:
        found["movement"] = tuple(a for a in ("Pan", "Tilt") if a in drives)
    if {"Strobe", "Shutter"} & drives:
        found["strobe"] = tuple(a for a in ("Shutter", "Strobe") if a in drives)
    if set(BEAM) & drives:
        found["beam"] = tuple(a for a in BEAM if a in drives)
    return found


def not_driven(channels):
    """Channels that keep their resting value: named, never sent as anything else."""
    from installation_output import transmittable
    return sorted((n for n, offset in channels.items() if offset and not transmittable(n, channels) and not n.endswith("Fine")), key=lambda n: channels[n])


def sentence(channels, kind=None):
    """For the operator: "Pulse drives its own dimmer, colour (Red, Green, Blue). Kept at rest: Reset." """
    parts = []
    found = of(channels)
    no_dimmer = found.pop("calculated", False)
    for name, detail in found.items():
        words = WORDS[name]
        if isinstance(detail, tuple):
            words += f" ({', '.join(d.replace('Emitter ', '') for d in detail)})"
        elif name == "segments":
            words = f"{detail} segments"
        parts.append(words)
    rest = not_driven(channels)
    return ((f"{KINDS[kind]}. " if kind in KINDS else "") + ("Pulse drives " + ", ".join(parts) if parts else "Pulse drives nothing of it") + "."
            + (" It has no dimmer channel: Pulse dims its colours." if no_dimmer else "")
            + (f" Kept at rest: {', '.join(rest[:6])}{' …' if len(rest) > 6 else ''}." if rest else ""))
