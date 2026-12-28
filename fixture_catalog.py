"""All fixture profiles available offline, and ranking them for a discovered fixture.

Three origins:
- "yours":   profiles the operator created, edited or chose (the profile library folder).
             A "yours" profile bound to an RDM identity is applied automatically to every
             fixture reporting that identity (rdm_import.review does this).
- "library": the bundled Open Fixture Library and QLC+ definitions. Never applied
             automatically: a match is a suggestion the operator accepts once, after which
             it is saved as "yours" for that RDM identity and applies to all identical fixtures.
- "example": the small set of profiles shipped with earlier versions.
"""
import gzip
import json
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from fixture_intelligence import parse_profile, validate_profile

LIBRARY_FILE = Path(__file__).with_name("reference_artwork") / "fixture_library" / "library.json.gz"
_bundled_cache = {}


@dataclass(frozen=True)
class Entry:
    profile: dict
    origin: str                      # "yours" | "library" | "example" | "file"
    mode: str = ""
    source: str = ""
    license: str = ""
    kind: str = "static"
    rdm_manufacturer_id: int = None
    rdm_model_id: int = None
    rdm_personality: int = None
    path: str = ""
    categories: tuple = field(default=(), compare=False)
    patched: tuple = field(default=(), compare=False)    # (universe, address) where an imported project used it

    @property
    def title(self):
        return f"{self.profile['manufacturer']} {self.profile['model']}"

    @property
    def footprint(self):
        return self.profile["footprint"]


def _kind(profile):
    return "moving" if {"Pan", "Tilt"} & set(profile["channels"]) else "static"


def entry_from_item(item, origin):
    meta = item.get("meta", {})
    profile = validate_profile(item["profile"])
    return Entry(profile, origin, meta.get("mode", ""), meta.get("source", ""), meta.get("license", ""),
                 meta.get("kind") or _kind(profile), meta.get("rdm_manufacturer_id"), meta.get("rdm_model_id"),
                 meta.get("rdm_personality"), categories=tuple(meta.get("categories", ())),
                 patched=tuple((use.get("universe"), use.get("address")) for use in meta.get("patched", ())
                               if isinstance(use, dict)))


def _library_items(text):
    """The items of a library file's "entries", one at a time.

    json.load turns the whole file (3 MB) into objects in one step that keeps Python's lock for about 30 ms, so the DMX output
    could not send meanwhile: a late frame when Fixtures was opened for the first time while lights ran."""
    start = re.search(r'"entries"\s*:\s*\[', text)
    if start is None:
        raise ValueError("no entries")
    decode, space, at, items = json.JSONDecoder().raw_decode, re.compile(r"\s*"), start.end(), []
    skip = lambda where: space.match(text, where).end()
    at = skip(at)
    while text[at:at + 1] != "]":
        item, at = decode(text, at)
        items.append(item)
        at = skip(at)
        if text[at:at + 1] == ",":
            at = skip(at + 1)
            if text[at:at + 1] == "]":
                raise ValueError("an entry is missing")
        elif text[at:at + 1] != "]":
            raise ValueError("entries are not separated")
    json.loads(text[:start.end()] + text[at:])              # what stands around them must be sound too
    return items


def bundled_entries(path=LIBRARY_FILE):
    """The bundled library, read once per process (about 5,000 profiles)."""
    key = str(path)
    if key not in _bundled_cache:
        try:
            with gzip.open(path, "rt", encoding="utf-8") as source:
                items = _library_items(source.read())
            _bundled_cache[key] = tuple(entry_from_item(item, "library") for item in items)
        except (OSError, ValueError, KeyError, TypeError):
            _bundled_cache[key] = ()
    return _bundled_cache[key]


def _profile_entry(path, origin):
    profile = parse_profile(path.read_text(encoding="utf-8"))
    rdm = profile.get("rdm", {})
    return Entry(profile, origin, profile.get("documentation", ""), "Your profile library" if origin == "yours"
                 else "Pulse examples", "", _kind(profile), rdm.get("manufacturer_id"), rdm.get("model_id"),
                 rdm.get("personality"), path=str(path))


def load_catalog(user_directory=None, *, include_library=True):
    """(entries, problems): your profiles first, then examples, then the bundled library."""
    from profile_library import bundled_directory, user_directory as default_user_directory, MAX_PROFILE_BYTES
    entries, problems = [], []
    for directory, origin in ((user_directory or default_user_directory(), "yours"), (bundled_directory(), "example")):
        directory = Path(directory)
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.json")):
            try:
                if path.stat().st_size > MAX_PROFILE_BYTES:
                    raise ValueError("larger than 256 KiB")
                entry = _profile_entry(path, origin)
                if entry.profile.get("preview_only"):
                    continue
                entries.append(entry)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                problems.append(f"{path.name}: {exc}")
    if include_library:
        entries.extend(bundled_entries())
    return entries, problems


def verified_profiles(entries):
    """Profiles the operator has chosen or written: the only ones applied automatically."""
    return [entry.profile for entry in entries if entry.origin == "yours"]


# ----- matching ------------------------------------------------------------------
@dataclass(frozen=True)
class Match:
    score: int
    reasons: tuple
    entry: Entry

    @property
    def summary(self):
        return " + ".join(self.reasons) if self.reasons else "same channel count"

    @property
    def evidence(self):
        """Specific enough to show and preselect: RDM identity, a patch in an imported show, or both names."""
        return self.score >= 40 or {"manufacturer name", "model name"} <= set(self.reasons)


def _similar(a, b):
    a, b = (a or "").casefold().strip(), (b or "").casefold().strip()
    if not a or not b:
        return 0.0
    if a == b or a in b or b in a:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def rank(entries, responder, *, limit=50):
    """Profiles with the responder's channel count, best evidence first.

    Evidence: RDM manufacturer ID, RDM model ID, RDM personality, manufacturer name and
    model name. A profile with a different channel count never matches.
    """
    footprint = responder.get("footprint")
    manufacturer_id, model_id = responder.get("manufacturer_id"), responder.get("model_id")
    personality = responder.get("personality_index")
    matches = []
    for entry in entries:
        if entry.footprint != footprint:
            continue
        score, reasons = 0, []
        same_maker = manufacturer_id is not None and entry.rdm_manufacturer_id == manufacturer_id
        if same_maker:
            score += 40
            reasons.append("RDM manufacturer")
            if model_id is not None and entry.rdm_model_id == model_id:
                score += 30
                reasons.append("RDM model")
                if personality is not None and entry.rdm_personality == personality:
                    score += 10
                    reasons.append("personality")
        maker = _similar(responder.get("manufacturer"), entry.profile["manufacturer"])
        model = _similar(responder.get("model"), entry.profile["model"])
        if maker >= .85:
            score += 10
            if not same_maker:
                reasons.append("manufacturer name")
        if model >= .85:
            score += 10
            reasons.append("model name")
        elif model >= .6:
            score += 4
        if entry.origin == "yours":
            score += 5
        if entry.patched and responder.get("address") in {address for _universe, address in entry.patched}:
            # The operator's own show patched this mode at this fixture's discovered address.
            score += 60
            reasons.append("patched at this address in your imported show")
        matches.append(Match(score, tuple(reasons), entry))
    matches.sort(key=lambda match: (-match.score, match.entry.origin != "yours", match.entry.title.casefold(),
                                    match.entry.mode.casefold()))
    return matches[:limit] if limit else matches


def suggestion(entries, responder):
    """The best library match when the evidence is specific enough to show, else None."""
    ranked = rank(entries, responder, limit=1)
    if ranked and ranked[0].score >= 40:
        return ranked[0]
    return None


def search(entries, text="", *, footprint=None, limit=400):
    words = [word for word in (text or "").casefold().split() if word]
    found = []
    for entry in entries:
        if footprint is not None and entry.footprint != footprint:
            continue
        haystack = f"{entry.title} {entry.mode} {entry.source} {' '.join(entry.categories)}".casefold()
        if all(word in haystack for word in words):
            found.append(entry)
            if len(found) >= limit:
                break
    return found
