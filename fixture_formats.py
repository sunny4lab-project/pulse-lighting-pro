"""Read fixture definitions from Open Fixture Library, GDTF and QLC+ into Pulse profiles.

A Pulse profile names each channel offset. A channel gets a Pulse function name
(Dimmer, Pan, Red, Strobe, ...) only when the definition itself declares that
function; every other channel keeps the name the definition gives it. Pulse never
drives channels with non-standard names: Installation Output holds them at their
reviewed safe values. Nothing here infers a function from a channel's name.

Each reader returns (profiles, skipped): one profile per DMX mode it can represent,
and (mode, reason) for modes it cannot (for example a mode without an intensity
channel, or a matrix mode whose layout needs the upstream model).
"""
import io
import json
import re
import xml.etree.ElementTree as ElementTree
import zipfile

import fixture_pixels

MAX_FILE_BYTES = 8 * 1024 * 1024
STANDARD = ("Dimmer", "DimmerFine", "Pan", "PanFine", "Tilt", "TiltFine", "MovementSpeed", "Red", "Green",
            "Blue", "White", "Amber", "UV", "Cyan", "Magenta", "Yellow", "Lime", "ColorWheel", "Strobe",
            "Shutter", "Zoom", "Focus", "Gobo", "GoboRotation", "Prism")
FINE_OF = {"Dimmer": "DimmerFine", "Pan": "PanFine", "Tilt": "TiltFine"}
COLOURS = {"red": "Red", "green": "Green", "blue": "Blue", "white": "White", "amber": "Amber", "uv": "UV",
           "cyan": "Cyan", "magenta": "Magenta", "yellow": "Yellow", "lime": "Lime"}
MOVING_ATTRIBUTES = {"Pan", "Tilt"}
INTENSITY_FUNCTIONS = {"Dimmer", "DimmerFine", *COLOURS.values()}


class ProfileFormatError(ValueError):
    pass


# ----- shared ------------------------------------------------------------------
def _clean(text, fallback):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    text = "".join(ch for ch in text if ch.isprintable())[:64].strip()
    return text or fallback


def _ranges(ranges, footprint):
    """{offset: [(low, high, label), ...]} as documented -> the profile's 'ranges' field."""
    result = {}
    for offset, entries in sorted((ranges or {}).items()):
        if type(offset) is not int or not 1 <= offset <= footprint:
            continue
        kept = []
        for low, high, label in entries:
            if type(low) is int and type(high) is int and 0 <= low <= high <= 255:
                kept.append([low, high, _clean(label, "Documented range")])
        if kept:
            result[str(offset)] = sorted(kept, key=lambda item: (item[0], item[1]))[:64]
    return result


def _defaults(defaults, footprint):
    """{offset: value} as the definition declares it -> the profile's 'defaults' field."""
    return {str(offset): value for offset, value in sorted((defaults or {}).items())
            if type(offset) is int and 1 <= offset <= footprint and type(value) is int and 0 <= value <= 255}


def build_profile(manufacturer, model, mode, slots, *, documentation, source, license_name,
                  rdm_manufacturer_id=None, rdm_model_id=None, rdm_personality=None, ranges=None,
                  defaults=None, protected=None, intensity=None,
                  defaults_checked=None):
    """slots: one (declared_function or None, definition_name) per DMX offset, in order.
    ranges: optional {offset: [(low, high, label), ...]}, the DMX value ranges the definition
    documents for each channel. They are kept for the mapping review and as evidence for the
    proposed safe frame; no channel function is inferred from them.
    defaults: optional {offset: value}, the default (home) value the definition declares.
    protected: optional offsets of command / maintenance channels (reset, lamp, fans, control).

    Returns (profile, problem). A declared function is used once; a second channel declaring
    the same function keeps its own name, so no function is ever duplicated or guessed.
    """
    if not 1 <= len(slots) <= 512:
        return None, f"{len(slots)} channels"
    declared = {function for function, _name in slots if function}
    # A fine channel is only meaningful with its coarse channel in the same mode.
    slots = [(None if function in FINE_OF.values() and function[:-4] not in declared else function, name)
             for function, name in slots]
    channels, used = {}, set()
    for offset, (function, name) in enumerate(slots, start=1):
        label = None
        if function and function.casefold() not in used:
            label = function
        if label is None:
            base = _clean(name, f"Channel {offset}")
            label = base
            if label.casefold() in used or label in STANDARD:
                label = f"{base[:52]} (ch {offset})"
        used.add(label.casefold())
        channels[label] = offset
    for coarse, fine in FINE_OF.items():
        if fine in channels and coarse not in channels:
            offset = channels.pop(fine)
            channels[f"{_clean(slots[offset - 1][1], fine)[:52]} (ch {offset})"] = offset
    if "Dimmer" not in channels:
        channels = fixture_pixels.complete(channels)         # its colours are dimmed instead, when it has any
        if "Dimmer" not in channels:
            return None, "no intensity (dimmer) channel"
    elif any(map(fixture_pixels.is_segment, channels)):
        channels = fixture_pixels.complete(channels)
    try:
        fixture_pixels.check_channels(channels, len(slots))
    except ValueError as error:
        return None, str(error)
    profile = {"manufacturer": _clean(manufacturer, "Unknown"), "model": _clean(model, "Fixture")[:120],
               "footprint": len(slots), "channels": channels,
               "documentation": _clean(f"{source}: {manufacturer} {model}, mode {mode}", source)[:256]}
    documented = _ranges(ranges, len(slots))
    if documented:
        profile["ranges"] = documented
    declared = _defaults(defaults, len(slots))
    if declared:
        profile["defaults"] = declared
    commands = sorted({offset for offset in (protected or ()) if type(offset) is int and 1 <= offset <= len(slots)})
    if commands:
        profile["protected"] = commands
    # Channels the definition declares as intensity or a colour-intensity component, including
    # second dimmers or LED rings whose names had to be made unique above.
    intensity = sorted({offset for offset, (function, _name) in enumerate(slots, start=1)
                        if function and (function in INTENSITY_FUNCTIONS or fixture_pixels.is_segment(function))}
                       | {offset for offset in (intensity or ()) if type(offset) is int and 1 <= offset <= len(slots)})
    if intensity:
        profile["intensity"] = intensity
    if defaults_checked:
        profile["defaults_checked"] = str(defaults_checked)[:200]
    meta = {"mode": _clean(mode, f"{len(slots)}-channel"), "source": source, "license": license_name,
            "kind": "moving" if MOVING_ATTRIBUTES & set(channels) else "static",
            "rdm_manufacturer_id": rdm_manufacturer_id, "rdm_model_id": rdm_model_id,
            "rdm_personality": rdm_personality}
    return {"profile": profile, "meta": meta}, None


def _xml(text):
    if isinstance(text, bytes):
        text = text.decode("utf-8-sig", "replace")
    if "<!ENTITY" in text:
        raise ProfileFormatError("XML entity declarations are not accepted")
    try:
        return ElementTree.fromstring(text)
    except ElementTree.ParseError as exc:
        raise ProfileFormatError(f"Not a readable XML fixture definition: {exc}") from exc


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _children(element, name):
    return [child for child in element if _local(child.tag) == name]


def _child(element, name):
    found = _children(element, name)
    return found[0] if found else None


def _integer(text):
    if text is None:
        return None
    text = str(text).strip()
    try:
        return int(text, 16) if text.lower().startswith("0x") else int(text)
    except ValueError:
        return None


# ----- Open Fixture Library ------------------------------------------------------
def _ofl_function(channel):
    capabilities = channel.get("capabilities") or ([channel["capability"]] if "capability" in channel else [])
    types = {capability.get("type") for capability in capabilities}
    if len(types) != 1:
        return None
    kind = types.pop()
    if kind == "Intensity":
        return "Dimmer"
    if kind == "ColorIntensity":
        colours = {str(capability.get("color", "")).casefold() for capability in capabilities}
        return COLOURS.get(colours.pop()) if len(colours) == 1 else None
    if kind in ("Pan", "Tilt"):
        return kind
    if kind == "PanTiltSpeed":
        return "MovementSpeed"
    if kind in ("Zoom", "Focus", "Prism"):
        return kind
    if kind == "ShutterStrobe":
        effects = {capability.get("shutterEffect") for capability in capabilities}
        return "Shutter" if effects & {"Open", "Closed"} else "Strobe"
    if kind in ("WheelSlot", "WheelShake", "WheelRotation", "WheelSlotRotation"):
        wheels = {str(capability.get("wheel", channel.get("_name", ""))).casefold() for capability in capabilities}
        if len(wheels) == 1:
            wheel = wheels.pop()
            if "color" in wheel or "colour" in wheel:
                return "ColorWheel" if kind == "WheelSlot" else None
            if "gobo" in wheel:
                return "Gobo" if kind == "WheelSlot" else "GoboRotation" if kind == "WheelSlotRotation" else None
    return None


def _ofl_ranges(channel):
    """The DMX ranges an OFL channel documents (8-bit 'dmxRange' of each capability)."""
    if not isinstance(channel, dict):
        return []
    capabilities = channel.get("capabilities") or ([channel["capability"]] if "capability" in channel else [])
    result = []
    for capability in capabilities:
        if not isinstance(capability, dict):
            continue
        bounds = capability.get("dmxRange") or ([0, 255] if len(capabilities) == 1 else None)
        if isinstance(bounds, list) and len(bounds) == 2:
            kind = str(capability.get("type") or "")
            label = capability.get("comment") or kind
            if kind == "ShutterStrobe" and capability.get("shutterEffect"):
                label = f"{label} · shutter {capability['shutterEffect']}" if capability.get("comment") \
                    else f"Shutter {capability['shutterEffect']}"
            elif kind == "NoFunction" and capability.get("comment"):
                label = f"No function · {capability['comment']}"
            result.append((bounds[0], bounds[1], str(label)))
    return result


def _ofl_protected(channel):
    """Maintenance capabilities (reset, lamp, fan, display) mark a protected command channel."""
    if not isinstance(channel, dict):
        return False
    capabilities = channel.get("capabilities") or ([channel["capability"]] if "capability" in channel else [])
    return any(isinstance(capability, dict) and capability.get("type") == "Maintenance" for capability in capabilities)


def _ofl_default(channel):
    """(coarse, fine) default values an OFL channel declares, or None for each one it does not.

    defaultValue is a DMX value in the channel's resolution, or a percentage."""
    if not isinstance(channel, dict) or "defaultValue" not in channel:
        return None, None
    value = channel["defaultValue"]
    fine = bool(channel.get("fineChannelAliases"))
    resolution = channel.get("dmxValueResolution") or ("16bit" if fine else "8bit")
    if isinstance(value, str) and value.strip().endswith("%"):
        try:
            share = float(value.strip()[:-1]) / 100
        except ValueError:
            return None, None
        if not 0 <= share <= 1:
            return None, None
        if fine:
            full = round(share * 65535)
            return full >> 8, full & 255
        return round(share * 255), None
    if type(value) is not int or value < 0:
        return None, None
    if resolution == "8bit":
        return (value, None) if value <= 255 else (None, None)
    if resolution == "16bit" and fine and value <= 65535:
        return value >> 8, value & 255
    return None, None


def _ofl_matrix(data):
    """The segments of an Open Fixture Library matrix in reading order: [key], and {group: [keys]}."""
    matrix = data.get("matrix") or {}
    keys = []
    if isinstance(matrix.get("pixelKeys"), list):
        for layer in matrix["pixelKeys"]:
            for row in layer or []:
                keys += [key for key in row or [] if key]
    elif isinstance(matrix.get("pixelCount"), list) and len(matrix["pixelCount"]) == 3 and all(type(n) is int and n > 0 for n in matrix["pixelCount"]):
        width, height, depth = matrix["pixelCount"]
        if width * height * depth <= 512:
            several = sum(n > 1 for n in (width, height, depth))
            for z in range(1, depth + 1):
                for y in range(1, height + 1):
                    for x in range(1, width + 1):
                        keys.append(f"({x}, {y}, {z})" if several > 1 else str(max(x, y, z)))
    groups = {}
    for name, members in (matrix.get("pixelGroups") or {}).items():
        groups[name] = list(keys) if members == "all" else list(members) if isinstance(members, list) else []
    return keys, groups


def _ofl_expand(keys, data):
    """[(channel key or None, segment number or 0, template name)] of a mode with segments; ValueError when it is unclear."""
    pixels, groups = _ofl_matrix(data)
    result = []
    for key in keys:
        if key is None or isinstance(key, str):
            result.append((key, 0, ""))
            continue
        if not isinstance(key, dict) or key.get("insert") != "matrixChannels" or not isinstance(key.get("templateChannels"), list):
            raise ValueError("unknown matrix block")
        repeat = key.get("repeatFor")
        if repeat == "eachPixelGroup":
            targets = list(groups)
        elif isinstance(repeat, list):
            targets = repeat
        elif repeat == "eachPixelXYZ" or repeat == "eachPixelABC" or (isinstance(repeat, str) and repeat.startswith("eachPixel")):
            if repeat not in ("eachPixelXYZ", "eachPixelABC") and len(data.get("matrix", {}).get("pixelCount", [])) == 3 \
                    and sum(n > 1 for n in data["matrix"]["pixelCount"]) > 1:
                raise ValueError(f"matrix order {repeat} is not supported")
            targets = pixels
        else:
            raise ValueError("unknown matrix order")
        templates = key["templateChannels"]
        if not targets or len(targets) * len(templates) > 512:
            raise ValueError("empty or too large matrix")
        order = [(t, n) for n in range(1, len(targets) + 1) for t in templates] if key.get("channelOrder", "perPixel") == "perPixel" \
            else [(t, n) for t in templates for n in range(1, len(targets) + 1)]
        result += [(None if t is None else str(t).replace("$pixelKey", str(targets[n - 1])), n, "" if t is None else str(t)) for t, n in order]
    return result


def ofl_profiles(data, manufacturer_key="", manufacturers=None, *, source="Open Fixture Library",
                 license_name="MIT"):
    if not isinstance(data, dict) or not isinstance(data.get("modes"), list):
        raise ProfileFormatError("Expected an Open Fixture Library fixture (name, modes, availableChannels)")
    manufacturers = manufacturers or {}
    maker = manufacturers.get(manufacturer_key, {}) if manufacturer_key else {}
    manufacturer = maker.get("name") or data.get("manufacturer") or manufacturer_key or "Unknown"
    available = data.get("availableChannels") or {}
    functions, fines, defaults, protected = {}, {}, {}, set()
    for key, channel in available.items():
        if not isinstance(channel, dict):
            continue
        function = _ofl_function(dict(channel, _name=channel.get("name", key)))
        functions[key] = function
        coarse, fine = _ofl_default(channel)
        if coarse is not None:
            defaults[key] = coarse
        if _ofl_protected(channel):
            protected.add(key)
        for index, alias in enumerate(channel.get("fineChannelAliases") or []):
            fines[alias] = FINE_OF.get(function) if index == 0 else None
            if index == 0 and fine is not None:
                defaults[alias] = fine
            if key in protected:
                protected.add(alias)
    template_functions = {key: _ofl_function(dict(channel, _name=channel.get("name", key)))
                          for key, channel in (data.get("templateChannels") or {}).items() if isinstance(channel, dict)}
    rdm = data.get("rdm") or {}
    profiles, skipped = [], []
    for mode in data["modes"]:
        name = mode.get("name", "Unnamed")
        keys = mode.get("channels")
        if not isinstance(keys, list):
            skipped.append((name, "no channel list"))
            continue
        segments = {}
        if any(key is not None and not isinstance(key, str) for key in keys):
            try:
                expanded = _ofl_expand(keys, data)
            except ValueError as error:
                skipped.append((name, str(error)))
                continue
            keys = []
            for offset, (key, number, template) in enumerate(expanded, start=1):
                keys.append(key)
                part = functions.get(key) or template_functions.get(template)
                if number and part and (part == "Dimmer" or part in COLOURS.values()):
                    segments[offset] = fixture_pixels.pixel_name(number, part)
        slots = []
        for offset, key in enumerate(keys, start=1):
            if key is None:
                slots.append((None, f"Unused {offset}"))
            else:
                slots.append((segments.get(offset) or (functions.get(key) if key in functions else fines.get(key)), key))
        built, problem = build_profile(
            manufacturer, data.get("name", "Fixture"), name, slots, source=source, license_name=license_name,
            documentation=f"{source}: {manufacturer} {data.get('name')}",
            ranges={offset: _ofl_ranges(available.get(key)) for offset, key in enumerate(keys, start=1) if key},
            defaults={offset: defaults[key] for offset, key in enumerate(keys, start=1) if key in defaults},
            protected={offset for offset, key in enumerate(keys, start=1) if key in protected},
            rdm_manufacturer_id=maker.get("rdmId"), rdm_model_id=rdm.get("modelId"),
            rdm_personality=mode.get("rdmPersonalityIndex"))
        if built:
            built["meta"]["categories"] = list(data.get("categories", []))[:4]
            profiles.append(built)
        else:
            skipped.append((name, problem))
    return profiles, skipped


# ----- QLC+ (.qxf) -------------------------------------------------------------------
QLC_PRESETS = {
    "IntensityMasterDimmer": "Dimmer", "IntensityDimmer": "Dimmer",
    "IntensityMasterDimmerFine": "DimmerFine", "IntensityDimmerFine": "DimmerFine",
    "IntensityRed": "Red", "IntensityGreen": "Green", "IntensityBlue": "Blue", "IntensityWhite": "White",
    "IntensityAmber": "Amber", "IntensityUV": "UV", "IntensityCyan": "Cyan", "IntensityMagenta": "Magenta",
    "IntensityYellow": "Yellow", "IntensityLime": "Lime",
    "PositionPan": "Pan", "PositionPanFine": "PanFine", "PositionTilt": "Tilt", "PositionTiltFine": "TiltFine",
    "SpeedPanTiltFastSlow": "MovementSpeed", "SpeedPanTiltSlowFast": "MovementSpeed",
    "ShutterStrobeSlowFast": "Strobe", "ShutterStrobeFastSlow": "Strobe",
    "BeamZoomSmallBig": "Zoom", "BeamZoomBigSmall": "Zoom", "BeamFocusNearFar": "Focus", "BeamFocusFarNear": "Focus",
}


def _qlc_function(channel):
    preset = channel.get("Preset")
    if preset:
        return QLC_PRESETS.get(preset)
    group = _child(channel, "Group")
    if group is None:
        return None
    kind, byte = (group.text or "").strip(), (group.get("Byte") or "0").strip()
    colour = _child(channel, "Colour")
    colour = (colour.text or "").strip().casefold() if colour is not None else ""
    if kind == "Intensity":
        if colour and colour != "generic":
            return COLOURS.get(colour) if byte == "0" else None
        return "Dimmer" if byte == "0" else "DimmerFine"
    if kind in ("Pan", "Tilt"):
        return kind if byte == "0" else kind + "Fine"
    if byte != "0":
        return None
    return {"Colour": "ColorWheel", "Gobo": "Gobo", "Prism": "Prism", "Shutter": "Shutter"}.get(kind)


def _qlc_segments(mode, slots):
    """QLC+ names the heads of a mode. Two or more heads with the same colours are the segments of a bar."""
    heads = [[_integer(entry.text) for entry in _children(head, "Channel")] for head in _children(mode, "Head")]
    lit = {"Dimmer", *COLOURS.values()}
    if len(heads) < 2 or any(n is None or not 0 <= n < len(slots) for head in heads for n in head):
        return slots
    parts = [sorted(slots[n][0] for n in head if slots[n][0] in lit) for head in heads]
    every = [n for head in heads for n in head]
    if not parts[0] or any(p != parts[0] for p in parts) or len(set(parts[0])) != len(parts[0]) or len(set(every)) != len(every):
        return slots
    slots = list(slots)
    for number, head in enumerate(heads, start=1):
        for n in head:
            if slots[n][0] in lit:
                slots[n] = (fixture_pixels.pixel_name(number, slots[n][0]), slots[n][1])
    return slots


def qxf_profiles(text, *, source="QLC+ fixture definition", license_name="As supplied"):
    root = _xml(text)
    if _local(root.tag) != "FixtureDefinition":
        raise ProfileFormatError("Expected a QLC+ fixture definition (.qxf)")
    manufacturer = (_child(root, "Manufacturer").text if _child(root, "Manufacturer") is not None else "") or ""
    model = (_child(root, "Model").text if _child(root, "Model") is not None else "") or ""
    channels, documented, defaults, protected = {}, {}, {}, set()
    for channel in _children(root, "Channel"):
        label = channel.get("Name", "")
        channels[label] = _qlc_function(channel)
        documented[label] = [
            (_integer(capability.get("Min")), _integer(capability.get("Max")),
             (capability.text or "").strip() or capability.get("Preset") or "")
            for capability in _children(channel, "Capability")]
        group = _child(channel, "Group")
        kind = (group.text or "").strip() if group is not None else ""
        if not documented[label] and kind == "NoFunction":
            documented[label] = [(0, 255, "No function")]
        default = _integer(channel.get("Default"))
        if default is not None and 0 <= default <= 255:
            defaults[label] = default
        if kind == "Maintenance" or (channel.get("Preset") or "").startswith(("Reset", "Lamp", "Fan")):
            protected.add(label)
    profiles, skipped = [], []
    for mode in _children(root, "Mode"):
        name = mode.get("Name", "Mode")
        numbered = []
        for entry in _children(mode, "Channel"):
            number = _integer(entry.get("Number"))
            numbered.append((number, (entry.text or "").strip()))
        numbers = sorted(number for number, _ in numbered if number is not None)
        if not numbered or numbers != list(range(len(numbered))):
            skipped.append((name, "channel numbers are not contiguous"))
            continue
        slots = [(channels.get(label), label) for _number, label in sorted(numbered)]
        slots = _qlc_segments(mode, slots)
        built, problem = build_profile(manufacturer, model, name, slots, source=source, license_name=license_name,
                                       documentation=f"{source}: {manufacturer} {model}",
                                       ranges={offset: documented.get(label, [])
                                               for offset, (_function, label) in enumerate(slots, start=1)},
                                       defaults={offset: defaults[label] for offset, (_function, label)
                                                 in enumerate(slots, start=1) if label in defaults},
                                       protected={offset for offset, (_function, label)
                                                  in enumerate(slots, start=1) if label in protected})
        if built:
            kind = _child(root, "Type")
            built["meta"]["categories"] = [kind.text] if kind is not None and kind.text else []
            profiles.append(built)
        else:
            skipped.append((name, problem))
    return profiles, skipped


# ----- GDTF (.gdtf) ---------------------------------------------------------------------
GDTF_PROTECTED = re.compile(r"^(Control\d*|Function|DMXInput|Dummy|.*Reset.*|Lamp.*|Fans?\d*|Display.*)$")


def _gdtf_value(text, width):
    """A GDTF DMX value "value/bytes" scaled to `width` bytes, as a list of byte values (coarse first)."""
    parts = str(text or "").strip().split("/")
    if len(parts) != 2:
        return None
    value, size = _integer(parts[0]), _integer(parts[1])
    if value is None or size is None or not 1 <= size <= 4 or not 0 <= value < 256 ** size:
        return None
    if width >= size:
        value <<= 8 * (width - size)
    else:
        value >>= 8 * (size - width)
    return [(value >> (8 * (width - 1 - index))) & 255 for index in range(width)]


GDTF_ATTRIBUTES = {
    "Dimmer": "Dimmer", "Pan": "Pan", "Tilt": "Tilt", "PanTiltSpeed": "MovementSpeed",
    "PositionMSpeed": "MovementSpeed", "PanMSpeed": None,
    "ColorAdd_R": "Red", "ColorAdd_G": "Green", "ColorAdd_B": "Blue", "ColorAdd_W": "White",
    "ColorAdd_A": "Amber", "ColorAdd_UV": "UV", "ColorAdd_C": "Cyan", "ColorAdd_M": "Magenta",
    "ColorAdd_Y": "Yellow", "ColorAdd_GY": "Lime", "ColorRGB_Red": "Red", "ColorRGB_Green": "Green",
    "ColorRGB_Blue": "Blue", "Color1": "ColorWheel", "Shutter1": "Shutter", "Shutter1Strobe": "Strobe",
    "Zoom": "Zoom", "Focus1": "Focus", "Gobo1": "Gobo", "Gobo1PosRotate": "GoboRotation", "Prism1": "Prism",
}


def _gdtf_references(fixture):
    """{geometry name: [DMX offset of each copy]} for geometry that a GDTF file uses several times (the cells of a bar)."""
    top = _child(fixture, "Geometries")
    names, copies = {}, {}
    for geometry in (list(top) if top is not None else []):
        for part in geometry.iter():
            if part.get("Name"):
                names[part.get("Name")] = geometry.get("Name")
    for part in (top.iter() if top is not None else []):
        if _local(part.tag) == "GeometryReference" and part.get("Geometry"):
            starts = [_integer(b.get("DMXOffset")) for b in _children(part, "Break") if (b.get("DMXBreak") or "1") == "1"]
            copies.setdefault(part.get("Geometry"), []).append(starts[0] if starts and starts[0] else 1)
    return {name: copies[top_name] for name, top_name in names.items() if top_name in copies}


def gdtf_profiles(raw, *, source="GDTF", license_name="As supplied"):
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise ProfileFormatError("A .gdtf file is a zip archive containing description.xml") from exc
    with archive:
        info = next((item for item in archive.infolist() if item.filename == "description.xml"), None)
        if info is None:
            raise ProfileFormatError("The GDTF archive has no description.xml")
        if info.file_size > MAX_FILE_BYTES:
            raise ProfileFormatError("description.xml is too large")
        root = _xml(archive.read(info))
    fixture = root if _local(root.tag) == "FixtureType" else _child(root, "FixtureType")
    if fixture is None:
        raise ProfileFormatError("Expected a GDTF FixtureType")
    manufacturer, model = fixture.get("Manufacturer", ""), fixture.get("LongName") or fixture.get("Name", "")
    rdm_manufacturer = rdm_model = None
    personalities = {}
    protocols = _child(fixture, "Protocols")
    rdm = _child(protocols, "FTRDM") if protocols is not None else None
    if rdm is not None:
        rdm_manufacturer, rdm_model = _integer(rdm.get("ManufacturerID")), _integer(rdm.get("DeviceModelID"))
        for version in _children(rdm, "SoftwareVersionID"):
            for personality in _children(version, "DMXPersonality"):
                personalities.setdefault(personality.get("DMXMode", ""), _integer(personality.get("Value")))
    modes = _child(fixture, "DMXModes")
    references = _gdtf_references(fixture)
    profiles, skipped = [], []
    for mode in (_children(modes, "DMXMode") if modes is not None else []):
        name = mode.get("Name", "Mode")
        table, problem = {}, None
        documented, defaults, protected = {}, {}, set()
        channels = _child(mode, "DMXChannels")
        for channel in (_children(channels, "DMXChannel") if channels is not None else []):
            offsets = (channel.get("Offset") or "").strip()
            if not offsets or offsets == "None":
                continue                                   # virtual channel, no DMX slot
            if (channel.get("DMXBreak") or "1").strip() not in ("1", "Overwrite"):
                problem = "uses more than one DMX break"
                break
            numbers = [_integer(part) for part in offsets.split(",")]
            if any(number is None or not 1 <= number <= 512 for number in numbers):
                problem = "invalid channel offset"
                break
            logical = _child(channel, "LogicalChannel")
            attribute = logical.get("Attribute", "") if logical is not None else ""
            functions = _children(logical, "ChannelFunction") if logical is not None else []
            # Default: GDTF 1.0 puts it on the DMXChannel, 1.1+ on the (first) channel function.
            default = _gdtf_value(channel.get("Default") or (functions[0].get("Default") if functions else None),
                                  len(numbers))
            if default:
                for number, value in zip(numbers, default):
                    defaults[number] = value
            if any(GDTF_PROTECTED.match(function.get("Attribute", "") or attribute) for function in functions) \
                    or GDTF_PROTECTED.match(attribute):
                protected.update(numbers)
            starts = []
            for function in functions:
                begin = _gdtf_value(function.get("DMXFrom"), 1)
                label = function.get("Name") or function.get("Attribute") or attribute
                if begin:
                    starts.append((begin[0], label, function))
            starts.sort(key=lambda item: item[0])
            for index, (low, label, function) in enumerate(starts):
                high = (starts[index + 1][0] - 1) if index + 1 < len(starts) else 255
                sets = [(begin[0], set_.get("Name") or label) for set_ in _children(function, "ChannelSet")
                        for begin in [_gdtf_value(set_.get("DMXFrom"), 1)] if begin and set_.get("Name")]
                if sets:
                    sets.sort()
                    for position, (set_low, set_label) in enumerate(sets):
                        set_high = (sets[position + 1][0] - 1) if position + 1 < len(sets) else high
                        if low <= set_low <= set_high <= high:
                            documented.setdefault(numbers[0], []).append((set_low, set_high, set_label))
                elif low <= high:
                    documented.setdefault(numbers[0], []).append((low, high, label))
            function = GDTF_ATTRIBUTES.get(attribute)
            label = attribute or f"Channel {numbers[0]}"
            geometry = channel.get("Geometry", "")
            copies = references.get(geometry, [])
            if len(copies) > 1:                                # the same cell several times: one set of channels for each
                for cell, start in enumerate(copies, start=1):
                    for index, number in enumerate(numbers):
                        slot = number + start - 1
                        if slot in table or slot > 512:
                            problem = f"channel {slot} is defined twice"
                            break
                        whole = function in ("Dimmer", *COLOURS.values()) and index == 0
                        table[slot] = (fixture_pixels.pixel_name(cell, function) if whole else None,
                                       f"{label} cell {cell}" + (f" byte {index + 1}" if index else ""))
                        if index == 0 and documented.get(numbers[0]):
                            documented.setdefault(slot, documented[numbers[0]])
                        if default:
                            defaults.setdefault(slot, default[index])
                if problem:
                    break
                continue
            if geometry:
                label = f"{label} {geometry}"
            for index, number in enumerate(numbers):
                if number in table:
                    problem = f"channel {number} is defined twice"
                    break
                if index == 0:
                    table[number] = (function, label)
                else:
                    table[number] = (FINE_OF.get(function) if index == 1 else None,
                                     f"{label} {'fine' if index == 1 else f'byte {index + 1}'}")
            if problem:
                break
        if problem is None and table and sorted(table) != list(range(1, max(table) + 1)):
            problem = "channel offsets are not contiguous"
        if problem or not table:
            skipped.append((name, problem or "no DMX channels"))
            continue
        built, problem = build_profile(
            manufacturer, model, name, [table[number] for number in sorted(table)], source=source,
            license_name=license_name, documentation=f"{source}: {manufacturer} {model}",
            ranges=documented, defaults=defaults, protected=protected,
            rdm_manufacturer_id=rdm_manufacturer, rdm_model_id=rdm_model, rdm_personality=personalities.get(name))
        if built:
            profiles.append(built)
        else:
            skipped.append((name, problem))
    return profiles, skipped


# ----- any file ---------------------------------------------------------------------------
def read_profile_file(path):
    """Profiles from a Pulse profile (.json), an Open Fixture Library fixture (.json),
    a GDTF file (.gdtf), a QLC+ definition (.qxf), or a Lightkey project or profile
    (.lightkeyproj, .lightkeyfxt)."""
    from pathlib import Path
    from fixture_intelligence import parse_profile
    path = Path(path)
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ProfileFormatError("The file is larger than 8 MB")
    raw = path.read_bytes()
    suffix = path.suffix.casefold()
    origin = f"Imported {path.name[:80]}"
    if suffix in (".lightkeyproj", ".lightkeyfxt") or raw[:8] == b"bplist00" or b"NSKeyedArchiver" in raw[:4096]:
        return lightkey_profiles(raw, source=origin)
    if suffix == ".gdtf" or raw[:2] == b"PK":
        return gdtf_profiles(raw, source=origin)
    if suffix == ".qxf" or raw.lstrip()[:1] == b"<":
        return qxf_profiles(raw, source=origin)
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProfileFormatError(f"Not a readable profile file: {exc}") from exc
    if isinstance(data, dict) and "modes" in data and "availableChannels" in data:
        return ofl_profiles(data, path.parent.name, source=origin)
    profile = parse_profile(raw.decode("utf-8-sig"))           # a Pulse profile
    rdm = profile.get("rdm", {})
    return [{"profile": profile, "meta": {
        "mode": f"{profile['footprint']}-channel", "source": origin, "license": "As supplied",
        "kind": "moving" if MOVING_ATTRIBUTES & set(profile["channels"]) else "static",
        "rdm_manufacturer_id": rdm.get("manufacturer_id"), "rdm_model_id": rdm.get("model_id"),
        "rdm_personality": rdm.get("personality")}}], []


# ----- Lightkey (.lightkeyproj project, .lightkeyfxt profile) ---------------------------------
# Lightkey stores profiles as NSKeyedArchiver property lists. A channel gets a Pulse function
# only from the capability class Lightkey declares for it; custom and command capabilities keep
# their names. Cool white maps to White (Pulse has one white channel); other colour components
# keep their own names unless Pulse has the same colour.
LIGHTKEY_CAPABILITIES = {
    "LXPanCapability": "Pan", "LXPanFineCapability": "PanFine", "LXTiltCapability": "Tilt",
    "LXTiltFineCapability": "TiltFine", "LXPanTiltSpeedCapability": "MovementSpeed", "LXZoomCapability": "Zoom",
    "LXFocusCapability": "Focus", "LXIntensityCapability": "Dimmer", "LXIntensityFineCapability": "DimmerFine",
    "LXShutterStrobeCapability": "Shutter", "LXPrismCapability": "Prism", "LXColorWheelCapability": "ColorWheel",
    "LXGoboWheelCapability": "Gobo",
}
# Keys a Lightkey capability may carry its default (home) DMX value under. Only an integer stored
# under one of these keys is used; a profile without them gets no defaults (never assumed).
# A real Lightkey 5.7.x project keeps project defaults in its "Defaults Preset" (LXDefaultsPreset,
# an embedded "fpStore" property list) as angles and normalized colour: recorded, never converted.
LIGHTKEY_DEFAULT_KEYS = ("defaultValue", "defaultDMXValue", "homeValue")
LIGHTKEY_COLOURS = {"red": "Red", "green": "Green", "blue": "Blue", "white": "White", "coolwhite": "White",
                    "amber": "Amber", "uv": "UV", "cyan": "Cyan", "magenta": "Magenta", "yellow": "Yellow",
                    "lime": "Lime"}


def _lightkey_meaning(class_name, values, name):
    """A readable label for one Lightkey setting. Lightkey stores most meanings as numeric codes
    ('mode', 'type') whose values are not published; those are shown as codes, never interpreted."""
    if values.get("name"):
        return str(values["name"])
    if class_name == "LXGoboCapability" and values.get("goboIdentifier") == "builtin.open":
        return "Open (no gobo)"
    if class_name == "LXLampCapability" and "on" in values:
        return "Lamp on" if values["on"] is True or values["on"] == 1 else "Lamp off"
    if class_name == "LXShutterStrobeCapability" and values.get("mode") in (0, 1):
        # Lightkey's own profile window names these two (Pro Wash Plus: mode 1 is "Shutter Open"); the other codes are strobes.
        return "Shutter open" if values["mode"] else "Shutter closed"
    codes = ", ".join(f"{key} {values[key]}" for key in ("mode", "type") if type(values.get(key)) is int)
    return f"{name} (Lightkey {codes})" if codes else name


def lightkey_profiles(raw, *, source="Lightkey", license_name="As supplied"):
    import plistlib
    import uuid
    try:
        archive = plistlib.loads(raw)
    except (plistlib.InvalidFileException, ValueError, OverflowError) as exc:
        raise ProfileFormatError(f"Not a readable Lightkey file: {exc}") from exc
    if not isinstance(archive, dict) or not isinstance(archive.get("$objects"), list):
        raise ProfileFormatError("Expected a Lightkey project or fixture profile (keyed archive)")

    def references(value):
        """XML keyed archives write object references as {"CF$UID": n}."""
        if isinstance(value, dict):
            if set(value) == {"CF$UID"} and type(value["CF$UID"]) is int:
                return plistlib.UID(value["CF$UID"])
            return {key: references(entry) for key, entry in value.items()}
        if isinstance(value, list):
            return [references(entry) for entry in value]
        return value

    objects = references(archive["$objects"])

    def item(value):
        if isinstance(value, plistlib.UID):
            if not 0 <= value.data < len(objects):
                raise ProfileFormatError("Damaged Lightkey archive")
            return objects[value.data]
        return value

    def kind(value):
        value = item(value)
        if isinstance(value, dict) and isinstance(value.get("$class"), plistlib.UID):
            return item(value["$class"]).get("$classname")
        return None

    def array(value):
        value = item(value)
        return [item(entry) for entry in value.get("NS.objects", [])] if isinstance(value, dict) else []

    def text(value):
        value = item(value)
        if isinstance(value, dict):
            value = value.get("NS.string")
        return value if isinstance(value, str) and value != "$null" else ""

    def identity(value):
        value = item(value)
        data = value.get("NS.uuidbytes") if isinstance(value, dict) else None
        return str(uuid.UUID(bytes=bytes(data))) if isinstance(data, (bytes, bytearray)) and len(data) == 16 else None

    def params(capability):
        result = []
        for setting in array(capability.get("settings")):
            values = item(setting.get("params")) if isinstance(setting, dict) else None
            if isinstance(values, dict) and "NS.keys" in values:
                result.append({text(key): item(entry) for key, entry in zip(values["NS.keys"], values["NS.objects"])})
            else:
                result.append({})
        return result

    def dmx_range(setting):
        """A setting's DMX range: a two-element C array; Lightkey writes 255 as -1 (signed byte)."""
        bounds = item(setting.get("$0")) if isinstance(setting, dict) else None
        if not isinstance(bounds, dict):
            return None
        low, high = item(bounds.get("$0")), item(bounds.get("$1"))
        if type(low) is not int or type(high) is not int or not -128 <= low <= 255 or not -128 <= high <= 255:
            return None
        low, high = low & 255, high & 255
        return (low, high) if low <= high else None

    universes = {}
    for entry in objects:
        if kind(entry) == "LXDMXUniverse":
            universes[identity(entry.get("UUID"))] = item(entry.get("index"))
    patched = {}
    for entry in objects:
        if kind(entry) == "LXDMXFixture":
            key = (identity(entry.get("fixtureProfileUUID")), item(entry.get("personalityIndex")))
            address = item(entry.get("address"))
            if type(address) is int:
                patched.setdefault(key, []).append((universes.get(identity(entry.get("universeUUID"))), address + 1,
                                                    text(entry.get("shortName"))))

    # The project's Defaults Preset: per fixture UUID, the features Lightkey restores as defaults.
    # Its values are physical (angles, normalized colour), not DMX, so they are never converted
    # into safe values; Pulse only records whether any were stored for the patched fixtures.
    stored_defaults = None
    for entry in objects:
        if kind(entry) == "LXDefaultsPreset":
            store = item(entry.get("fpStore"))
            try:
                umbrella = plistlib.loads(bytes(store)).get("umbrellaContainers", {}) \
                    if isinstance(store, (bytes, bytearray)) else None
            except (plistlib.InvalidFileException, ValueError, OverflowError, AttributeError):
                umbrella = None
            if isinstance(umbrella, dict):
                stored_defaults = {str(key).upper(): value.get("definedFeatures") or []
                                   for key, value in umbrella.items() if isinstance(value, dict)}
    fixture_ids = {}
    for entry in objects:
        if kind(entry) == "LXDMXFixture":
            key = (identity(entry.get("fixtureProfileUUID")), item(entry.get("personalityIndex")))
            fixture_ids.setdefault(key, []).append((identity(entry.get("UUID")), text(entry.get("shortName"))))

    def defaults_note(key):
        uses = fixture_ids.get(key, [])
        if stored_defaults is None or not uses:
            return None
        names = [short or "?" for _uid, short in uses]
        span = names[0] if len(names) == 1 else f"{names[0]}…{names[-1]}"
        defined = sorted({feature for uid, _short in uses for feature in stored_defaults.get(str(uid).upper(), [])})
        if not defined:
            return (f"Lightkey Defaults Preset checked: no default values stored for {span} "
                    f"({len(names)} fixture{'s' if len(names) != 1 else ''})")
        return (f"Lightkey Defaults Preset for {span}: {', '.join(defined)} stored as angles/colour, "
                "not DMX values; not used")

    profiles, skipped = [], []
    for entry in objects:
        if kind(entry) != "LXFixtureProfile":
            continue
        manufacturer, model = text(entry.get("manufacturer")), text(entry.get("name"))
        profile_id = identity(entry.get("UUID"))
        for index, personality in enumerate(array(entry.get("personalities"))):
            footprint = item(personality.get("footprint"))
            label = text(personality.get("customName")) or f"{footprint}-channel"
            if type(footprint) is not int or not 1 <= footprint <= 512:
                skipped.append((label, "invalid footprint"))
                continue
            per_channel, documented, defaults, protected, intensity = {}, {}, {}, set(), set()
            for capability in array(personality.get("capabilities")):
                channel = item(capability.get("channel"))
                if type(channel) is not int or not 0 <= channel < footprint:
                    continue
                class_name = kind(capability) or ""
                function = LIGHTKEY_CAPABILITIES.get(class_name)
                settings = params(capability)
                name = text(capability.get("customName"))
                if class_name == "LXColorComponentCapability":
                    components = {str(values.get("componentName", "")) for values in settings}
                    component = components.pop() if len(components) == 1 else ""
                    function = LIGHTKEY_COLOURS.get(component.casefold())
                    name = name or component or "Colour"
                elif class_name == "LXCommandCapability":
                    names = [str(values.get("name")) for values in settings if values.get("name")]
                    name = name or (" / ".join(names) if names else "Command")
                    protected.add(channel + 1)
                for key in LIGHTKEY_DEFAULT_KEYS:
                    value = item(capability.get(key))
                    if type(value) is int and -128 <= value <= 255:
                        defaults[channel + 1] = value & 255
                        break
                if not name:
                    name = class_name.removeprefix("LX").removesuffix("Capability") or f"Channel {channel + 1}"
                per_channel.setdefault(channel, []).append((function, name))
                if class_name in ("LXColorComponentCapability", "LXIntensityCapability",
                                  "LXIntensityFineCapability"):
                    intensity.add(channel + 1)          # declared light output, whatever the colour name
                if class_name == "LXLampCapability":
                    protected.add(channel + 1)
                for setting, values in zip(array(capability.get("settings")), settings):
                    bounds = dmx_range(setting)
                    if bounds:
                        meaning = _lightkey_meaning(class_name, values, name)
                        documented.setdefault(channel + 1, []).append((*bounds, meaning))
            slots = []
            for channel in range(footprint):
                found = per_channel.get(channel, [])
                functions = {function for function, _name in found}
                # Several capabilities on one channel (DMX ranges): a function only when they all agree.
                function = functions.pop() if len(functions) == 1 else None
                name = " / ".join(dict.fromkeys(name for _function, name in found)) or f"Channel {channel + 1}"
                slots.append((function, name))
            built, problem = build_profile(manufacturer, model, label, slots, source=source,
                                           license_name=license_name, documentation=f"{source}: {manufacturer} {model}",
                                           ranges=documented, defaults=defaults, protected=protected,
                                           intensity=intensity, defaults_checked=defaults_note((profile_id, index)))
            if built is None:
                skipped.append((f"{model} · {label}", problem))
                continue
            uses = patched.get((profile_id, index), [])
            built["meta"]["patched"] = [{"universe": universe, "address": address, "name": short}
                                        for universe, address, short in uses]
            if uses:
                where = ", ".join(f"{short or '?'} {universe}.{address:03d}" for universe, address, short in uses[:10])
                built["profile"]["documentation"] = (f"{source}: {manufacturer} {model}, {label}; patched in the "
                                                     f"Lightkey project as {where}")[:256]
            profiles.append(built)
    if not profiles and not skipped:
        top = references(archive.get("$top", {}))
        version = text(top.get("appVersion")) if isinstance(top, dict) else ""
        fixtures = sum(kind(entry) == "LXDMXFixture" for entry in objects)
        raise ProfileFormatError(
            "The Lightkey file contains no fixture profiles ("
            + ", ".join(part for part in (f"Lightkey {version}" if version else "",
                                          f"{len(universes)} universe" + ("s" if len(universes) != 1 else ""),
                                          f"{fixtures} patched fixture" + ("s" if fixtures != 1 else "")) if part)
            + "). Add the fixtures in Lightkey, save the project and import it again.")
    return profiles, skipped
