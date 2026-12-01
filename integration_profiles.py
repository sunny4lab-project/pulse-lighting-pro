"""Local MIDI and OSC mapping profiles with explicit one-shot learning."""
import json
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
    "automation": ("name",), "blackout": (),
}
LIMIT = 256


def validate_trigger(source, trigger):
    if not isinstance(trigger, str):
        raise ValueError("Invalid trigger")
    if source == "OSC" and re.fullmatch(r"/[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*", trigger) and len(trigger) <= 200:
        return source, trigger
    if source == "MIDI" and len(trigger) <= 16:
        match = re.fullmatch(r"(note|cc):(\d{1,2}):(\d{1,3})", trigger)
        if match and 1 <= int(match[2]) <= 16 and 0 <= int(match[3]) <= 127:
            return source, f"{match[1]}:{int(match[2])}:{int(match[3])}"
    raise ValueError("Use an OSC address or MIDI note:channel:number / cc:channel:number")


class IntegrationProfiles:
    def __init__(self, queue):
        self.queue = queue
        self.routes = {}
        self.learning = None
        self.learned = None
        self.allow_blackout = False
        self.events = deque(maxlen=80)

    def bind(self, source, trigger, action, args):
        key = validate_trigger(source, trigger)
        if action not in FIELDS or not isinstance(args, dict) or set(args) != set(FIELDS[action]):
            raise ValueError("Invalid mapping action or fields")
        args = validate_command(action, args)
        if key not in self.routes and len(self.routes) >= LIMIT:
            raise ValueError("Mapping limit reached")
        self.routes[key] = action, args

    def dispatch(self, source, trigger):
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
            accepted=self.queue.submit(mapping[0], **mapping[1])
            self.events.append((*key,f"Queued {mapping[0]}" if accepted else "Queue full"))
        return True

    def save(self, path):
        path = Path(path)
        payload = {"version": 1, "mappings": [
            {"source": source, "trigger": trigger, "action": action, "args": args}
            for (source, trigger), (action, args) in sorted(self.routes.items())]}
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
        payload = json.loads(data)
        if not isinstance(payload, dict) or type(payload.get("version")) is not int or payload["version"] != 1:
            raise ValueError("Unsupported integration profile")
        items = payload.get("mappings")
        if not isinstance(items, list) or len(items) > LIMIT:
            raise ValueError("Invalid mapping list")
        staged = IntegrationProfiles(self.queue)
        for item in items:
            if not isinstance(item, dict) or set(item) != {"source", "trigger", "action", "args"}:
                raise ValueError("Malformed mapping")
            before = len(staged.routes)
            staged.bind(**item)
            if len(staged.routes) == before:
                raise ValueError("Duplicate trigger")
        self.routes = staged.routes
        self.learning = self.learned = None
        self.allow_blackout = False
