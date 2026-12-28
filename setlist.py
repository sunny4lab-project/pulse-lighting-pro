"""An order of service from a pasted list: one line, one part. Plain rules, nothing is sent anywhere, and a person sees and changes the result
before it is kept.

    1. Welcome 5 min                 a scene with that name is taken when the show has one
    2. Way Maker 68 bpm              a song: up to 99 beats a minute a worship scene, from 100 on a praise scene
    Great Are You Lord               a song without a tempo: from the music
    10:45 Sermon - "Grace" (35 min)"""
import re

MOST = 40
FAST = 100
_WORDS = (("Sermon", r"sermon|message|preach\w*|homily|teaching|word of god|the word|scripture|bible reading|pr[eé]dica\w*|mensaje"),
          ("Prayer", r"prayer\w*|pray|altar call|altar|intercession|communion|benediction|oraci[oó]n"),
          ("Transition", r"welcome|announcements?|pre-?service|walk-?in|walk-?out|countdown|offering|tithes?|video|closing|dismissal|post-?service|greeting|bienvenida|anuncios|ofrenda"))
_KINDS = [(kind, re.compile(rf"(?<!\w)(?:{words})(?!\w)", re.I)) for kind, words in _WORDS]
_LEAD = re.compile(r"^\s*(?:[-*•·–—]+\s*|\(?\d{1,2}[.)]\s+)*(?:\d{1,2}[:.]\d{2}\s*(?:[ap]\.?m\.?)?\s*[-–—:]?\s*)?(?:[-*•·–—]+\s*|\(?\d{1,2}[.)]\s+)*", re.I)
_BPM = re.compile(r"[\[(,;/–—-]*\s*(?<!\d)(\d{2,3})(?:\.\d+)?\s*bpm\b\s*[\])]?", re.I)
_MINUTES = re.compile(r"[\[(,;/–—-]*\s*(?<!\d)(\d{1,3})\s*(?:min(?:ute)?s?\b\.?|')\s*[\])]?", re.I)


def read(text, scenes=()):
    """[{"name", "minutes", "kind", "scene", "bpm"}]. ``scenes``: [(name, key)] of the show."""
    found = []
    named = {" ".join(name.casefold().split()): key for name, key in reversed(list(scenes))}
    for line in text.splitlines():
        line = "".join(c if c.isprintable() else " " for c in line)[:300]
        line = line[_LEAD.match(line).end():]
        bpm, minutes = _BPM.search(line), _MINUTES.search(_BPM.sub(" ", line))
        rest = _MINUTES.sub(" ", _BPM.sub(" ", line))
        name = " ".join(rest.split()).strip(" -–—,;:/|")[:60].strip()
        if not any(c.isalnum() for c in name):
            continue
        tempo = int(bpm.group(1)) if bpm and 40 <= int(bpm.group(1)) <= 240 else None
        plain = name.casefold()
        kind = next((k for k, words in _KINDS if words.search(name)), None) if tempo is None else None         # a tempo makes it a song, whatever it is called
        scene = named.get(plain) if tempo is None else None
        if scene is None and kind is not None:                     # "Offering and song" finds the scene "Offering"
            scene = next((key for words, key in named.items() if re.search(rf"(?<!\w){re.escape(words)}(?!\w)", plain)), None)
        if tempo is not None:
            kind = "Praise" if tempo >= FAST else "Worship"
        length = int(minutes.group(1)) if minutes else 5
        found.append({"name": name, "minutes": max(1, min(600, length)), "kind": kind if scene is None else None, "scene": scene, "bpm": tempo})
        if len(found) == MOST:
            break
    return found
