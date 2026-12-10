"""Read-only RDM queries that let a fixture describe its own DMX channels (ANSI E1.20).

Queries, where the fixture supports them: SUPPORTED_PARAMETERS, DEVICE_MODEL_DESCRIPTION,
PRODUCT_DETAIL_ID_LIST, DMX_PERSONALITY_DESCRIPTION, SLOT_INFO, SLOT_DESCRIPTION and
DEFAULT_SLOT_VALUE. Only GET requests are sent: nothing on the fixture changes and no
DMX levels are transmitted.

A channel gets a Pulse function only from the slot type and slot label ID the fixture
reports (E1.20 Table C-1/C-2). Slot description text is shown and used as the channel
name, never interpreted. When the fixture does not report its slots, no profile is built
and the report says exactly which parameters were unsupported.
"""
import struct

from rdm_protocol import request

GET, GET_RESPONSE = 0x20, 0x21
ACK, ACK_TIMER, NACK, ACK_OVERFLOW = 0, 1, 2, 3

SUPPORTED_PARAMETERS = 0x0050
PRODUCT_DETAIL_ID_LIST = 0x0070
DEVICE_MODEL_DESCRIPTION = 0x0080
DMX_PERSONALITY_DESCRIPTION = 0x00E1
SLOT_INFO = 0x0120
SLOT_DESCRIPTION = 0x0121
DEFAULT_SLOT_VALUE = 0x0122
PARAMETERS = {SUPPORTED_PARAMETERS: "SUPPORTED_PARAMETERS", DEVICE_MODEL_DESCRIPTION: "DEVICE_MODEL_DESCRIPTION",
              PRODUCT_DETAIL_ID_LIST: "PRODUCT_DETAIL_ID_LIST",
              DMX_PERSONALITY_DESCRIPTION: "DMX_PERSONALITY_DESCRIPTION", SLOT_INFO: "SLOT_INFO",
              SLOT_DESCRIPTION: "SLOT_DESCRIPTION", DEFAULT_SLOT_VALUE: "DEFAULT_SLOT_VALUE"}

NACK_REASONS = {0x0000: "unknown parameter (NR_UNKNOWN_PID)", 0x0001: "format error", 0x0002: "hardware fault",
                0x0003: "proxy reject", 0x0004: "write protected", 0x0005: "command class not supported",
                0x0006: "data out of range", 0x0007: "buffer full", 0x0008: "packet size unsupported",
                0x0009: "sub-device out of range", 0x000A: "proxy buffer full"}

SLOT_TYPES = {0x00: "Primary", 0x01: "Fine", 0x02: "Timing", 0x03: "Speed", 0x04: "Control", 0x05: "Index",
              0x06: "Rotation", 0x07: "Index rotate", 0xFF: "Undefined"}
SLOT_LABELS = {
    0x0001: "Intensity", 0x0002: "Master intensity", 0x0101: "Pan", 0x0102: "Tilt",
    0x0201: "Colour wheel", 0x0202: "Cyan (subtractive)", 0x0203: "Yellow (subtractive)",
    0x0204: "Magenta (subtractive)", 0x0205: "Red", 0x0206: "Green", 0x0207: "Blue",
    0x0208: "Colour correction", 0x0209: "Colour scroll", 0x0210: "Colour semaphore", 0x0211: "Amber",
    0x0212: "White", 0x0213: "Warm white", 0x0214: "Cool white", 0x0215: "UV", 0x0216: "Hue",
    0x0217: "Saturation", 0x0301: "Static gobo wheel", 0x0302: "Rotating gobo wheel", 0x0303: "Prism wheel",
    0x0304: "Effects wheel", 0x0401: "Iris", 0x0402: "Edge", 0x0403: "Frost", 0x0404: "Strobe", 0x0405: "Zoom",
    0x0406: "Framing shutter", 0x0407: "Shutter rotate", 0x0408: "Douser", 0x0409: "Barn door",
    0x0501: "Lamp control", 0x0502: "Fixture control", 0x0503: "Fixture speed", 0x0504: "Macro",
    0x0505: "Power control", 0x0506: "Fan control", 0x0507: "Heater control", 0x0508: "Fountain control",
    0xFFFF: "Undefined",
}
# Pulse functions for primary slot labels the fixture declares.
LABEL_FUNCTIONS = {0x0002: "Dimmer", 0x0001: "Dimmer", 0x0101: "Pan", 0x0102: "Tilt", 0x0201: "ColorWheel",
                   0x0202: "Cyan", 0x0203: "Yellow", 0x0204: "Magenta", 0x0205: "Red", 0x0206: "Green",
                   0x0207: "Blue", 0x0211: "Amber", 0x0212: "White", 0x0215: "UV", 0x0301: "Gobo",
                   0x0302: "Gobo", 0x0303: "Prism", 0x0404: "Strobe", 0x0405: "Zoom"}
PRODUCT_DETAILS = {0x0000: "Not declared", 0x0001: "Arc lamp", 0x0002: "Metal halide", 0x0003: "Incandescent",
                   0x0004: "LED", 0x0005: "Fluorescent", 0x0006: "Cold cathode", 0x0007: "Electroluminescent",
                   0x0008: "Laser", 0x0009: "Flash tube", 0x0100: "Colour scroller", 0x0101: "Colour wheel",
                   0x0102: "Colour change", 0x0103: "Iris / douser", 0x0104: "Dimming shutter",
                   0x0105: "Profile shutter", 0x0106: "Barn door shutter", 0x0107: "Effects disc",
                   0x0108: "Gobo rotator", 0x0200: "Video", 0x0201: "Slide", 0x0202: "Film", 0x0203: "Oil wheel",
                   0x0204: "LCD gate", 0x0300: "Fogger (glycol)", 0x0301: "Fogger (mineral oil)",
                   0x0302: "Fogger (water)", 0x0303: "CO2", 0x0304: "LN2", 0x0305: "Bubble", 0x0306: "Flame",
                   0x0307: "Pyro", 0x0308: "Snow", 0x0309: "Smoke", 0x030A: "Hazer", 0x0400: "Fan",
                   0x0401: "Heater", 0x0402: "Cooler", 0x0500: "Dimmer (sine)", 0x0600: "Non-dim",
                   0x0700: "Fixture, sun-strip", 0x0800: "Wireless data link", 0x7FFF: "Other"}


class Reply:
    def __init__(self, kind, data=b"", reason=None):
        self.kind, self.data, self.reason = kind, data, reason

    @property
    def text(self):
        if self.kind == "nack":
            reason = NACK_REASONS.get(self.reason) or (f"NACK reason 0x{self.reason:04X}" if self.reason is not None
                                                       else "NACK without a reason code")
            return f"Not supported: {reason}"
        return {"ack": "Supported", "silent": "No reply", "timer": "Deferred reply (ACK_TIMER) — not read by Pulse",
                "invalid": "Unreadable reply"}.get(self.kind, "Unreadable reply")


def get(client, uid, pid, data=b"", attempts=3, max_chunks=16):
    """One GET, assembling ACK_OVERFLOW parts. Never sends anything but GET."""
    collected = b""
    for _chunk in range(max_chunks):
        reply = None
        for _try in range(attempts):
            transaction = client._next()
            raw = client.exchange(request(uid, client.source, transaction, GET, pid, data))
            if raw is not None:
                reply = _parse(bytes(raw), client.source, uid, transaction, pid)
                break
        if reply is None:
            return Reply("silent")
        if reply.kind == "overflow":
            collected += reply.data            # E1.20: repeat the same request for the next part
            continue
        if reply.kind == "ack":
            return Reply("ack", collected + reply.data)
        return reply
    return Reply("invalid")


def _parse(reply, source, uid, transaction, pid):
    if (len(reply) < 26 or reply[:2] != b"\xcc\x01" or reply[2] + 2 != len(reply) or reply[2] != 24 + reply[23]
            or reply[3:9] != source.to_bytes(6, "big") or reply[9:15] != uid.to_bytes(6, "big")
            or reply[15] != transaction or reply[20] != GET_RESPONSE or reply[21:23] != pid.to_bytes(2, "big")
            or sum(reply[:-2]) & 0xFFFF != int.from_bytes(reply[-2:], "big")):
        return Reply("invalid")
    kind, data = reply[16], reply[24:-2]
    if kind == ACK:
        return Reply("ack", data)
    if kind == ACK_OVERFLOW:
        return Reply("overflow", data)
    if kind == NACK:
        return Reply("nack", reason=int.from_bytes(data[:2], "big") if len(data) >= 2 else None)
    if kind == ACK_TIMER:
        return Reply("timer")
    return Reply("invalid")


def _text(data):
    return data.rstrip(b"\0").decode("ascii", "replace").strip()


def description_text(data):
    """(text, note) for a description field. Text is "" unless it holds readable characters."""
    if not data:
        return "", "empty (0 bytes)"
    trimmed = data.rstrip(b"\0 ").lstrip(b"\0 ")
    if not trimmed:
        return "", f"blank ({len(data)} bytes of NUL/space)"
    text = trimmed.decode("utf-8", "replace")
    if "\ufffd" in text or not any(ch.isalnum() for ch in text) or not text.isprintable():
        return "", f"unreadable ({len(data)} bytes, not text)"
    return text.strip()[:64], f"{len(trimmed)} characters"


def hex_bytes(data, limit=48):
    shown = " ".join(f"{byte:02X}" for byte in data[:limit])
    return (shown + (" …" if len(data) > limit else "")) or "(no data)"


def inspect_fixture(client, uid, info):
    """What the fixture says about its channels. `info` is its DEVICE_INFO (RdmDiscovery.device_info)."""
    footprint, personality, count = info["footprint"], info["personality"], info["personality_count"]
    report = {"uid": f"{uid >> 32:04X}:{uid & 0xFFFFFFFF:08X}", "manufacturer": info.get("manufacturer", ""),
              "model": info.get("model", ""), "manufacturer_id": uid >> 32, "model_id": info.get("model_id"),
              "software": info.get("firmware_label", ""), "footprint": footprint, "personality": personality,
              "personality_count": count, "parameters": {}, "supported": None, "model_description": "",
              "product_details": [], "personalities": [], "slots": [], "complete": False, "problems": [],
              "profile": None, "names": [], "named": 0, "raw": []}
    status = report["parameters"]

    supported_reply = get(client, uid, SUPPORTED_PARAMETERS)
    status["SUPPORTED_PARAMETERS"] = supported_reply.text
    supported = None
    if supported_reply.kind == "ack" and len(supported_reply.data) % 2 == 0:
        supported = sorted({pid for (pid,) in struct.iter_unpack(">H", supported_reply.data)})
        report["supported"] = [f"0x{pid:04X}" for pid in supported]

    def ask(pid, data=b""):
        name = PARAMETERS[pid]
        if supported is not None and pid not in supported:
            status[name] = "Not supported (not listed in SUPPORTED_PARAMETERS)"
            return None
        reply = get(client, uid, pid, data)
        if name not in status or reply.kind == "ack":
            status[name] = reply.text
        if len(report["raw"]) < 80:            # raw parameter data, for inspection and the hardware report
            report["raw"].append({"parameter": name, "request": hex_bytes(data) if data else "",
                                  "result": reply.text, "data": hex_bytes(reply.data) if reply.kind == "ack" else ""})
        return reply.data if reply.kind == "ack" else None

    data = ask(DEVICE_MODEL_DESCRIPTION)
    if data is not None:
        report["model_description"] = _text(data)
    data = ask(PRODUCT_DETAIL_ID_LIST)
    if data is not None and len(data) % 2 == 0:
        report["product_details"] = [f"0x{code:04X} {PRODUCT_DETAILS.get(code, 'manufacturer specific')}"
                                     for (code,) in struct.iter_unpack(">H", data)]
    for number in range(1, max(1, min(count, 32)) + 1):
        data = ask(DMX_PERSONALITY_DESCRIPTION, bytes([number]))
        if data is None:
            if status.get("DMX_PERSONALITY_DESCRIPTION", "").startswith("Not supported"):
                break
            continue
        if len(data) >= 3 and data[0] == number:
            report["personalities"].append({"index": number, "slots": int.from_bytes(data[1:3], "big"),
                                            "description": _text(data[3:]), "active": number == personality})

    slots = ask(SLOT_INFO)
    entries = []
    if slots is not None:
        if len(slots) % 5:
            status["SLOT_INFO"] = "Unreadable reply (length is not a multiple of 5)"
        else:
            entries = [struct.unpack(">HBH", slots[index:index + 5]) for index in range(0, len(slots), 5)]
    defaults = {}
    data = ask(DEFAULT_SLOT_VALUE)
    if data is not None and len(data) % 3 == 0:
        defaults = {offset: value for offset, value in
                    (struct.unpack(">HB", data[index:index + 3]) for index in range(0, len(data), 3))}
    descriptions, notes = {}, {}
    if entries:
        for offset, _kind, _label in entries:
            data = ask(SLOT_DESCRIPTION, offset.to_bytes(2, "big"))
            if data is not None and len(data) >= 2 and int.from_bytes(data[:2], "big") == offset:
                descriptions[offset], notes[offset] = description_text(data[2:])
            elif status.get("SLOT_DESCRIPTION", "").startswith("Not supported"):
                break

    if not entries:
        # Without SLOT_INFO the slots are still known: the active personality's footprint.
        # A fixture that lists SLOT_DESCRIPTION can then name each channel (text only).
        if supported is not None and SLOT_DESCRIPTION not in supported:
            status["SLOT_DESCRIPTION"] = "Not supported (not listed in SUPPORTED_PARAMETERS)"
        else:
            mismatched = 0
            for offset in range(footprint):
                data = ask(SLOT_DESCRIPTION, offset.to_bytes(2, "big"))
                if data is not None and len(data) >= 2 and int.from_bytes(data[:2], "big") == offset:
                    descriptions[offset], notes[offset] = description_text(data[2:])
                elif data is not None:
                    mismatched += 1                # answered for a different slot, or too short
                elif offset == 0 and not status.get("SLOT_DESCRIPTION", "").startswith("Supported"):
                    break                          # not answered for the first channel: stop asking
            named = sum(1 for text in descriptions.values() if text)
            if descriptions or mismatched:
                # Answered is not the same as named: count only readable descriptions.
                status["SLOT_DESCRIPTION"] = (
                    f"Answered for {len(descriptions)} of {footprint} channels; {named} with a usable name"
                    + (f"; {mismatched} replies for the wrong slot" if mismatched else ""))
            report["named"] = named
        report["names"] = [{"channel": offset + 1, "description": descriptions.get(offset, ""),
                            "note": notes.get(offset, "no reply")}
                           for offset in range(footprint)] if descriptions else []
    by_offset = {offset: (kind, label) for offset, kind, label in entries}
    master = any(kind == 0 and label == 0x0002 for kind, label in by_offset.values())

    def function(offset):
        kind, label = by_offset[offset]
        if kind == 0x00:
            if label == 0x0001 and master:
                return None                        # a cell intensity beside a master intensity
            return LABEL_FUNCTIONS.get(label)
        parent = by_offset.get(label)            # secondary slots name their primary slot's offset
        parent_function = LABEL_FUNCTIONS.get(parent[1]) if parent and parent[0] == 0 else None
        if kind == 0x01 and parent_function in ("Dimmer", "Pan", "Tilt"):
            return parent_function + "Fine"
        if kind == 0x03 and parent_function in ("Pan", "Tilt"):
            return "MovementSpeed"
        if kind == 0x06 and parent_function == "Gobo":
            return "GoboRotation"
        return None

    for offset in sorted(by_offset):
        kind, label = by_offset[offset]
        if kind == 0:
            label_name = SLOT_LABELS.get(label, f"Manufacturer label 0x{label:04X}")
        else:
            label_name = f"{SLOT_TYPES.get(kind, 'Secondary')} of slot {label + 1}"
        report["slots"].append({"channel": offset + 1, "type": SLOT_TYPES.get(kind, f"0x{kind:02X}"),
                                "label_id": f"0x{label:04X}", "label": label_name,
                                "description": descriptions.get(offset, ""), "default": defaults.get(offset),
                                "function": function(offset)})

    if not entries:
        missing = [name for name in ("SLOT_INFO", "SLOT_DESCRIPTION") if not status.get(name, "").startswith("Supported")]
        report["problems"].append("The fixture does not declare its channel functions: "
                                  + "; ".join(f"{name}: {status.get(name)}" for name in missing) + ".")
    elif sorted(by_offset) != list(range(footprint)):
        report["problems"].append(f"SLOT_INFO describes {len(by_offset)} slots, but the active personality has "
                                  f"{footprint} channels")
    else:
        from fixture_formats import build_profile
        rows = [(slot["function"], slot["description"] or slot["label"]) for slot in report["slots"]]
        mode = next((p["description"] for p in report["personalities"] if p["active"] and p["description"]),
                    f"Personality {personality}")
        built, problem = build_profile(
            report["manufacturer"] or f"RDM manufacturer {uid >> 32:04X}",
            report["model"] or report["model_description"] or f"Model {info.get('model_id', 0):04X}", mode, rows,
            documentation="", source="RDM SLOT_INFO", license_name="")
        if built is None:
            report["problems"].append(f"The reported slots cannot form a Pulse profile: {problem}")
        else:
            profile = built["profile"]
            profile["documentation"] = (f"Read from the fixture by RDM (SLOT_INFO"
                                        f"{', SLOT_DESCRIPTION' if descriptions else ''}), UID {report['uid']}, "
                                        f"software {report['software'] or 'unknown'}, {mode}")[:256]
            report["profile"] = profile
            report["complete"] = True
    return report
