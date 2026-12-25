"""Answers of Claude kept on this computer (Phase 6), so that the same question is not paid for twice and works without internet.

An answer is kept with the exact question it belongs to (a fingerprint of the picture as it was sent, or of the whole text).
The picture itself is never stored. ``checked`` is set only when the operator approves it; for a photo the operator's own
corrections are then what is kept. An answer that is used again passes the same checks as a new one.
"""
import hashlib
import json
import os
import re
import time

MOST = 200


def fingerprint(*parts):
    digest = hashlib.sha256()
    for part in parts:
        data = part if isinstance(part, bytes) else str(part).encode("utf-8")
        digest.update(len(data).to_bytes(8, "big") + data)
    return digest.hexdigest()


class Answers:
    def __init__(self, folder, clock=time.time):
        self.folder, self.clock = os.path.join(str(folder), "claude-answers"), clock

    def _path(self, key):
        if not re.fullmatch(r"[0-9a-f]{64}", str(key)):
            raise ValueError("Not a fingerprint")
        return os.path.join(self.folder, key + ".json")

    def get(self, key):
        """{"kind", "title", "model", "at", "checked", "content"} or None. A damaged file counts as no answer."""
        try:
            with open(self._path(key), encoding="utf-8") as source:
                data = json.load(source)
            if isinstance(data, dict) and data.get("kind") in ("photo", "scenes") and isinstance(data.get("content"), list):
                return {"title": "", "model": "", "at": 0, "checked": False, **data, "key": key}
        except (OSError, ValueError):
            pass
        return None

    def put(self, key, kind, title, model, content, checked=False):
        """Keep an answer. Failing to keep it is no reason to lose it: returns False and the answer is used all the same."""
        try:
            os.makedirs(self.folder, exist_ok=True)
            unfinished = self._path(key) + ".new"
            with open(unfinished, "w", encoding="utf-8") as out:
                json.dump({"kind": kind, "title": str(title)[:120], "model": str(model)[:60], "at": self.clock(), "checked": bool(checked),
                           "content": content}, out)
            os.replace(unfinished, self._path(key))
            self._tidy()
            return True
        except (OSError, TypeError, ValueError):
            return False

    def approve(self, key, content=None):
        """The operator says it is right; ``content``: as corrected by the operator."""
        found = self.get(key)
        return bool(found) and self.put(key, found["kind"], found["title"], found["model"], found["content"] if content is None else content, True)

    def all(self, kind, checked=None):
        """Newest first."""
        try:
            names = [n[:-5] for n in os.listdir(self.folder) if re.fullmatch(r"[0-9a-f]{64}\.json", n)]
        except OSError:
            return []
        found = [a for a in map(self.get, names) if a and a["kind"] == kind and (checked is None or a["checked"] == checked)]
        return sorted(found, key=lambda a: -a["at"])

    def forget(self, key):
        try:
            os.unlink(self._path(key))
        except OSError:
            pass

    def _tidy(self):
        """Unchecked answers go first when there are too many."""
        every = [*self.all("photo"), *self.all("scenes")]
        for answer in sorted(every, key=lambda a: (not a["checked"], -a["at"]))[::-1][:max(0, len(every) - MOST)] if len(every) > MOST else ():
            self.forget(answer["key"])
