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

MAX_FILE_BYTES = 8 * 1024 * 1024
STANDARD = ("Dimmer", "DimmerFine", "Pan", "PanFine", "Tilt", "TiltFine", "MovementSpeed", "Red", "Green",
            "Blue", "White", "Amber", "UV", "Cyan", "Magenta", "Yellow", "Lime", "ColorWheel", "Strobe",
            "Shutter", "Zoom", "Focus", "Gobo", "GoboRotation", "Prism")
FINE_OF = {"Dimmer": "DimmerFine", "Pan": "PanFine", "Tilt": "TiltFine"}
COLOURS = {"red": "Red", "green": "Green", "blue": "Blue", "white": "White", "amber": "Amber", "uv": "UV",
           "cyan": "Cyan", "magenta": "Magenta", "yellow": "Yellow", "lime": "Lime"}
MOVING_ATTRIBUTES = {"Pan", "Tilt"}


class ProfileFormatError(ValueError):
    pass


# ----- shared ------------------------------------------------------------------
def _clean(text, fallback):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    text = "".join(ch for ch in text if ch.isprintable())[:64].strip()
    return text or fallback


def build_profile(manufacturer, model, mode, slots, *, documentation, source, license_name,
                  rdm_manufacturer_id=None, rdm_model_id=None, rdm_personality=None):
    """slots: one (declared_function or None, definition_name) per DMX offset, in order.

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
        return None, "no intensity (dimmer) channel"
    profile = {"manufacturer": _clean(manufacturer, "Unknown"), "model": _clean(model, "Fixture")[:120],
               "footprint": len(slots), "channels": channels,
               "documentation": _clean(f"{source}: {manufacturer} {model}, mode {mode}", source)[:256]}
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


def ofl_profiles(data, manufacturer_key="", manufacturers=None, *, source="Open Fixture Library",
                 license_name="MIT"):
    if not isinstance(data, dict) or not isinstance(data.get("modes"), list):
        raise ProfileFormatError("Expected an Open Fixture Library fixture (name, modes, availableChannels)")
    manufacturers = manufacturers or {}
    maker = manufacturers.get(manufacturer_key, {}) if manufacturer_key else {}
    manufacturer = maker.get("name") or data.get("manufacturer") or manufacturer_key or "Unknown"
    available = data.get("availableChannels") or {}
    functions, fines = {}, {}
    for key, channel in available.items():
        if not isinstance(channel, dict):
            continue
        function = _ofl_function(dict(channel, _name=channel.get("name", key)))
        functions[key] = function
        for index, alias in enumerate(channel.get("fineChannelAliases") or []):
            fines[alias] = FINE_OF.get(function) if index == 0 else None
    rdm = data.get("rdm") or {}
    profiles, skipped = [], []
    for mode in data["modes"]:
        name = mode.get("name", "Unnamed")
        keys = mode.get("channels")
        if not isinstance(keys, list) or any(key is not None and not isinstance(key, str) for key in keys):
            skipped.append((name, "matrix mode (pixel layout not supported)"))
            continue
        slots = []
        for offset, key in enumerate(keys, start=1):
            if key is None:
                slots.append((None, f"Unused {offset}"))
            else:
                slots.append((functions.get(key) if key in functions else fines.get(key), key))
        built, problem = build_profile(
            manufacturer, data.get("name", "Fixture"), name, slots, source=source, license_name=license_name,
            documentation=f"{source}: {manufacturer} {data.get('name')}",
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


def qxf_profiles(text, *, source="QLC+ fixture definition", license_name="As supplied"):
    root = _xml(text)
    if _local(root.tag) != "FixtureDefinition":
        raise ProfileFormatError("Expected a QLC+ fixture definition (.qxf)")
    manufacturer = (_child(root, "Manufacturer").text if _child(root, "Manufacturer") is not None else "") or ""
    model = (_child(root, "Model").text if _child(root, "Model") is not None else "") or ""
    channels = {}
    for channel in _children(root, "Channel"):
        channels[channel.get("Name", "")] = _qlc_function(channel)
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
        built, problem = build_profile(manufacturer, model, name, slots, source=source, license_name=license_name,
                                       documentation=f"{source}: {manufacturer} {model}")
        if built:
            kind = _child(root, "Type")
            built["meta"]["categories"] = [kind.text] if kind is not None and kind.text else []
            profiles.append(built)
        else:
            skipped.append((name, problem))
    return profiles, skipped


# ----- GDTF (.gdtf) ---------------------------------------------------------------------
GDTF_ATTRIBUTES = {
    "Dimmer": "Dimmer", "Pan": "Pan", "Tilt": "Tilt", "PanTiltSpeed": "MovementSpeed",
    "PositionMSpeed": "MovementSpeed", "PanMSpeed": None,
    "ColorAdd_R": "Red", "ColorAdd_G": "Green", "ColorAdd_B": "Blue", "ColorAdd_W": "White",
    "ColorAdd_A": "Amber", "ColorAdd_UV": "UV", "ColorAdd_C": "Cyan", "ColorAdd_M": "Magenta",
    "ColorAdd_Y": "Yellow", "ColorAdd_GY": "Lime", "ColorRGB_Red": "Red", "ColorRGB_Green": "Green",
    "ColorRGB_Blue": "Blue", "Color1": "ColorWheel", "Shutter1": "Shutter", "Shutter1Strobe": "Strobe",
    "Zoom": "Zoom", "Focus1": "Focus", "Gobo1": "Gobo", "Gobo1PosRotate": "GoboRotation", "Prism1": "Prism",
}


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
    profiles, skipped = [], []
    for mode in (_children(modes, "DMXMode") if modes is not None else []):
        name = mode.get("Name", "Mode")
        table, problem = {}, None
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
            function = GDTF_ATTRIBUTES.get(attribute)
            label = attribute or f"Channel {numbers[0]}"
            geometry = channel.get("Geometry", "")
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
            rdm_manufacturer_id=rdm_manufacturer, rdm_model_id=rdm_model, rdm_personality=personalities.get(name))
        if built:
            profiles.append(built)
        else:
            skipped.append((name, problem))
    return profiles, skipped


# ----- any file ---------------------------------------------------------------------------
def read_profile_file(path):
    """Profiles from a Pulse profile (.json), an Open Fixture Library fixture (.json),
    a GDTF file (.gdtf) or a QLC+ definition (.qxf)."""
    from pathlib import Path
    from fixture_intelligence import parse_profile
    path = Path(path)
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ProfileFormatError("The file is larger than 8 MB")
    raw = path.read_bytes()
    suffix = path.suffix.casefold()
    origin = f"Imported {path.name[:80]}"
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
