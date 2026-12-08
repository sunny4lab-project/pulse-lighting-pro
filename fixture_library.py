"""Offline fixture identification from imported Open Fixture Library profiles."""
import json
from pathlib import Path
from difflib import SequenceMatcher

def load_profile(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data.get("name"), str) or not isinstance(data.get("modes"), list):
        raise ValueError("Expected an Open Fixture Library fixture JSON file")
    modes = []
    rdm = data.get("rdm") or {}
    channels = data.get("availableChannels") or {}
    for mode in data["modes"]:
        keys = mode.get("channels", [])
        if isinstance(keys, list) and 1 <= len(keys) <= 512:
            # OFL matrix expansion requires the upstream model. Do not guess its footprint.
            if any(key is not None and not isinstance(key, str) for key in keys):
                continue
            modes.append({"name": mode.get("name", "Unnamed"),
                          "short_name": mode.get("shortName", ""),
                          "channels": [key if key is not None else "Unused" for key in keys],
                          "footprint": len(keys), "personality": mode.get("rdmPersonalityIndex"),
                          "defined_channels": tuple(key for key in keys if key in channels)})
    if not modes:
        raise ValueError("No valid DMX modes")
    return {"name": data["name"], "categories": data.get("categories", []),
            "modes": modes, "source": str(path), "manufacturer": Path(path).parent.name,
            "model_id": rdm.get("modelId"), "firmware": rdm.get("softwareVersion")}

def identify_candidates(profiles, label="", footprint=None, mode="", model_id=None, personality=None):
    """Filter evidence; return candidates requiring manual verification."""
    mode = mode.strip().casefold()
    return [
        (score, fixture, candidate)
        for score, fixture, candidate in match_profiles(profiles, label, footprint)
        if (not mode or mode in (candidate["name"].casefold(), candidate.get("short_name", "").casefold()))
        and (model_id is None or fixture.get("model_id") == model_id)
        and (personality is None or candidate.get("personality") == personality)
    ]

def match_profiles(profiles, query, footprint=None):
    query = query.strip().casefold()
    results = []
    for p in profiles:
        for m in p["modes"]:
            if footprint is not None and m["footprint"] != footprint:
                continue
            name = (p["manufacturer"]+" "+p["name"]).casefold()
            score = (1.0 if query and query in name else SequenceMatcher(None, query, name).ratio()) if query else 0
            results.append((score, p, m))
    return sorted(results, key=lambda r: (-r[0], r[1]["name"], r[2]["name"]))

def allocate(count, footprint):
    if not 1 <= count <= 256 or not 1 <= footprint <= 512:
        raise ValueError("Count must be 1–256 and footprint 1–512")
    per = 512 // footprint
    return [(i//per+1, (i%per)*footprint+1) for i in range(count)]
