"""Local MIDI, OSC and keyboard mapping profiles with explicit one-shot learning."""
import json
import math
import re
import os
import tempfile
from pathlib import Path
from collections import deque
from integration_core import validate_command

FIELDS = {
    "cue": ("bank", "slot"), "fader": ("bank", "slot", "value"), "master": ("value",),
    "intensity": ("fixture", "value"), "stack": (), "group": ("name",),
    "palette": ("category", "name"), "effect": ("name",),
    "group_master": ("name", "value"), "attribute": ("fixture", "attribute", "value"),
    "effect_depth": ("value",),
    "automation": ("name",), "blackout": (), "transport": ("name",), "look": ("name",), "part": ("number",),
}
LIMIT = 256


def validate_trigger(source, trigger):
    if not isinstance(trigger, str):
        raise ValueError("Invalid trigger")
    if source == "OSC" and re.fullmatch(r"/[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*", trigger) and len(trigger) <= 200:
        return source, trigger
    if source == "MIDI" and len(trigger) <= 16:
        match = re.fullmatch(r"(note|cc|pc):(\d{1,2}):(\d{1,3})", trigger)
        if match and 1 <= int(match[2]) <= 16 and 0 <= int(match[3]) <= 127:
            return source, f"{match[1]}:{int(match[2])}:{int(match[3])}"
    if source == "Key":
        from key_triggers import allowed
        if allowed(trigger):
            return source, trigger
        raise ValueError("Pulse uses this key itself, or it cannot be used. Free are F2 to F10, the number block and "
                         "the letters a b c d e f i j k m n q u v w x y z, each also with Shift")
    raise ValueError("Use an OSC address or MIDI note:channel:number / cc:channel:number / pc:channel:number")


class IntegrationProfiles:
    def __init__(self, queue):
        self.queue = queue
        self.routes = {}
        self.scales = {}
        self.learning = None
        self.learned = None
        self.allow_blackout = False
        self.events = deque(maxlen=80)

    def bind(self, source, trigger, action, args, scale=None, replace=False):
        key = validate_trigger(source, trigger)
        if action not in FIELDS or not isinstance(args, dict) or set(args) != set(FIELDS[action]):
            raise ValueError("Invalid mapping action or fields")
        args = validate_command(action, args)
        if key not in self.routes and len(self.routes) >= LIMIT:
            raise ValueError("Mapping limit reached")
        if key in self.routes and not replace:
            raise ValueError("Trigger is already mapped")
        if scale is not None:
            if source == "Key":
                raise ValueError("A key is pressed or not: it cannot move a value")
            if (not isinstance(scale, (list, tuple)) or len(scale) != 5
                    or type(scale[0]) is not int or not 0 <= scale[0] < (1 if source == "MIDI" else 8)
                    or any(type(v) not in (int, float) or not -1e9 <= v <= 1e9 for v in scale[1:])
                    or scale[1] >= scale[2] or "value" not in args):
                raise ValueError("Invalid continuous mapping range or argument index")
            for endpoint in scale[3:]:
                validate_command(action, {**args, "value": round(endpoint)})
        self.routes[key] = action, args
        if scale is None:
            self.scales.pop(key, None)
        else:
            self.scales[key] = tuple(scale)

    def dispatch(self, source, trigger, values=()):
        try:
            key = validate_trigger(source, trigger)
        except ValueError:
            return False
        if self.learning == source:
            self.learning = None
            self.learned = key
            self.events.append((*key,"Learned"))
            return True
        mapping = self.routes.get(key)
        if mapping is None:
            return False
        if mapping[0] == "blackout" and not self.allow_blackout:
            self.events.append((*key,"Blackout denied"))
        else:
            args = mapping[1]
            if key in self.scales:
                index, left, right, low, high = self.scales[key]
                if (index >= len(values) or type(values[index]) not in (int, float)
                        or not math.isfinite(values[index])):
                    self.events.append((*key, "Missing or invalid numeric argument"))
                    return True
                fraction = min(1, max(0, (values[index] - left) / (right - left)))
                args = {**args, "value": round(low + fraction * (high - low))}
            accepted=self.queue.submit(mapping[0], **args)
            self.events.append((*key,f"Queued {mapping[0]}" if accepted else "Queue full"))
        return True

    def payload(self):
        """As kept in a file. Version 3 only when something is in it that an older Pulse does not know: that one then refuses it instead of guessing."""
        new = any(source == "Key" or trigger.startswith("pc:") or action in ("transport", "look", "part")
                  for (source, trigger), (action, _args) in self.routes.items())
        return {"version": 3 if new else 2, "mappings": [
            {"source": source, "trigger": trigger, "action": action, "args": dict(args),
             "scale": list(self.scales[source, trigger]) if (source, trigger) in self.scales else None}
            for (source, trigger), (action, args) in sorted(self.routes.items())]}

    def save(self, path):
        path = Path(path)
        payload = self.payload()
        descriptor, temp = tempfile.mkstemp(dir=path.parent, prefix=".pulse-mapping-")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as output:
                json.dump(payload, output, indent=2)
            os.replace(temp, path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)

    def load(self, path):
        with Path(path).open("rb") as source:
            data = source.read(256 * 1024 + 1)
        if len(data) > 256 * 1024:
            raise ValueError("Profile exceeds 256 KiB")
        self.take(json.loads(data))

    def take(self, payload):
        """All of it or nothing. What it may black out is never part of a profile: a person allows that anew."""
        if not isinstance(payload, dict) or type(payload.get("version")) is not int or payload["version"] not in (1, 2, 3):
            raise ValueError("Unsupported integration profile")
        items = payload.get("mappings")
        if not isinstance(items, list) or len(items) > LIMIT:
            raise ValueError("Invalid mapping list")
        staged = IntegrationProfiles(self.queue)
        for item in items:
            if not isinstance(item, dict) or set(item) not in ({"source", "trigger", "action", "args"}, {"source", "trigger", "action", "args", "scale"}):
                raise ValueError("Malformed mapping")
            before = len(staged.routes)
            staged.bind(**item)
            if len(staged.routes) == before:
                raise ValueError("Duplicate trigger")
        self.routes = staged.routes
        self.scales = staged.scales
        self.learning = self.learned = None
        self.allow_blackout = False
