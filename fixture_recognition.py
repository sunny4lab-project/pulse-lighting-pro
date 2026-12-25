"""Which light is this? (Phase 6F) Evidence from several sources, one answer, and how sure it is. No Tk, no network, no output.

Evidence: {"rdm": what the light said on the DMX cable, "text": words from its label, a manual or the operator, "footprint": n}.
How sure an answer is, in this order:
    confirmed   the light itself reported exactly the identity and personality of a profile the operator already uses;
    strong      its reported identity, or maker and model on the label, fit a library profile;
    possible    parts of the name fit. Never used without a person choosing it;
    unknown     nothing fits. Then the chart has to be read.
A photo, a label or an AI model can never reach "confirmed": they say what a light is called, not how it behaves.
"""
import re

CONFIRMED, STRONG, POSSIBLE, UNKNOWN = "confirmed", "strong", "possible", "unknown"
LEVELS = (CONFIRMED, STRONG, POSSIBLE, UNKNOWN)
WORDS = {CONFIRMED: "The light itself says so, and you already use this profile", STRONG: "Very likely. Compare it with the light's menu or manual",
         POSSIBLE: "Perhaps. Only you can tell", UNKNOWN: "Not known"}
COMMON = {"light", "lighting", "led", "moving", "head", "stage", "par", "bar", "beam", "wash", "spot", "mini", "pro", "dmx", "rgb", "rgbw",
          "series", "the", "and", "with", "co", "ltd", "inc", "generic", "copy", "in", "of"}


def _plain(text):
    return re.sub(r"[^a-z0-9]+", "", str(text or "").casefold())


def _tokens(text):
    return [t for t in re.split(r"[^a-z0-9]+", str(text or "").casefold()) if t]


def facts(text):
    """What a label or a sentence says besides names: {"footprints": [n], "watts": n or None}."""
    text = str(text or "")
    sizes = []
    for group in re.findall(r"((?:\d{1,3}\s*[/,&]\s*)*\d{1,3})\s*-?\s*(?:ch\b|chs\b|channels?\b|dmx channels?\b|chan\b)", text, re.I):
        sizes += [int(n) for n in re.findall(r"\d{1,3}", group) if 1 <= int(n) <= 512]
    watts = re.search(r"\b(\d{2,4})\s*w(?:atts?)?\b", text, re.I)
    return {"footprints": sorted(set(sizes)), "watts": int(watts.group(1)) if watts else None}


# What may follow a model on a label without making it another model.
AFTER = re.compile(r"^((?:ac|dc)\d*v?|dmx\d*|led|leds|input|power|voltage|serial|sn|no|model|made|ip\d\d|\d+(?:w|v|hz|a|ma|kg|ch|channels?|k|mm)?|"
                   r"moving|head|light|lights|par|bar|wash|spot|beam|with|and|the|in|for|of|by|max|input|output|channel|channels|mode|dimensions|weight|www|http\w*)$")


def goes_on(model, text):
    """The word on the label after the model that may make it another model ("Mega Bar 50RGB RC"), or ""."""
    whole, tokens = _plain(model), _tokens(text)
    for start in range(len(tokens)):
        joined = ""
        for end in range(start, len(tokens)):
            joined += tokens[end]
            if joined == whole:
                following = tokens[end + 1] if end + 1 < len(tokens) else ""
                return "" if not following or AFTER.match(following) else following
            if not whole.startswith(joined):
                break
    return "" if whole not in _plain(text) else "?"                  # only a part of a longer word


def _name_fit(entry, tokens, plain):
    """(level or None, reasons) for maker and model in some words."""
    maker, model = entry.profile["manufacturer"], entry.profile["model"]
    maker_words = [t for t in _tokens(maker) if t not in COMMON]
    maker_fits = bool(maker_words) and all(t in tokens for t in maker_words)
    whole = _plain(model)
    telling = [t for t in _tokens(model) if t not in COMMON and (len(t) >= 3 or any(c.isdigit() for c in t))]
    model_fits = len(whole) >= 4 and whole in plain and bool(telling)
    share = sum(t in tokens for t in telling) / len(telling) if telling else 0.0
    if model_fits and (maker_fits or (maker_words and maker_words[0] in tokens)):       # "Chauvet" is enough for "Chauvet DJ"
        return STRONG, ["maker and model are on the label"]
    if model_fits and any(c.isdigit() for c in whole) and len(whole) >= 5:
        return POSSIBLE, ["the model is on the label, the maker is not"]
    if maker_fits and share >= .5:
        return POSSIBLE, ["the maker and part of the model are on the label"]
    return None, []


def identify(entries, evidence, limit=12):
    """[{"entry", "level", "why", "score"}], best first. Nothing found gives an empty list: the light is unknown."""
    from fixture_catalog import rank
    rdm, text = evidence.get("rdm") or {}, str(evidence.get("text") or "")
    size = evidence.get("footprint") or rdm.get("footprint")
    said = facts(text)["footprints"]
    tokens, plain, found = set(_tokens(text)), _plain(text), {}

    def add(entry, level, why, score):
        old = found.get(id(entry))
        if old is None or LEVELS.index(level) < LEVELS.index(old["level"]):
            found[id(entry)] = {"entry": entry, "level": level, "why": [*(old["why"] if old else []), *why], "score": score + (old["score"] if old else 0)}
        else:
            old["why"] += [w for w in why if w not in old["why"]]
            old["score"] += score
    if rdm.get("footprint"):
        for match in rank(entries, rdm, limit=40):
            entry, reasons = match.entry, set(match.reasons)
            exact = {"RDM manufacturer", "RDM model", "personality"} <= reasons
            if exact and entry.origin == "yours":
                add(entry, CONFIRMED, ["it reported this identity and personality"], 200)
            elif {"RDM manufacturer", "RDM model"} <= reasons:
                add(entry, STRONG, ["it reported this maker and model"], 100)
            elif match.evidence:
                add(entry, POSSIBLE, [match.summary], 40)
    if tokens:
        for entry in entries:
            level, why = _name_fit(entry, tokens, plain)
            more = goes_on(entry.profile["model"], text) if level == STRONG else ""
            if more:
                level, why = POSSIBLE, [*why, f"but the label goes on with “{more}”: it may be a sister model" if more != "?" else "but only as part of a longer name"]
            if level is None:
                continue
            if size and entry.footprint != size:
                if rdm.get("footprint"):
                    continue                                    # the light itself says how many channels it uses now
                level, why = POSSIBLE, [*why, f"but this profile has {entry.footprint} channels, not {size}"]
            elif said and entry.footprint not in said:
                level, why = POSSIBLE, [*why, f"but the label names {', '.join(map(str, said))} channels, not {entry.footprint}"]
            add(entry, level, why, 60 if level == STRONG else 20)
    # A corrected profile replaces its earlier versions: only the newest one may be used without a question.
    newest = {}
    same = lambda e: (e.profile["manufacturer"], e.profile["model"], e.footprint, str(e.profile.get("rdm")))
    for f in found.values():
        newest[same(f["entry"])] = max(newest.get(same(f["entry"]), 1), f["entry"].profile.get("revision", 1))
    for f in found.values():
        if f["entry"].origin == "yours" and f["entry"].profile.get("revision", 1) < newest[same(f["entry"])]:
            f["level"], f["score"] = POSSIBLE, f["score"] - 150
            f["why"].append(f"an earlier version: version {newest[same(f['entry'])]} corrected it")
    if any(f["level"] in (CONFIRMED, STRONG) for f in found.values()) or any("the model is on the label" in " ".join(f["why"]) for f in found.values()):
        found = {k: f for k, f in found.items() if "the maker and part of the model are on the label" not in f["why"]}       # the light itself was found
    result = sorted(found.values(), key=lambda f: (LEVELS.index(f["level"]), -f["score"], f["entry"].origin != "yours", f["entry"].title.casefold(),
                                                   f["entry"].footprint))
    # Several personalities of one model: without the light's own word it stays open which one is set.
    models = {(f["entry"].profile["manufacturer"], f["entry"].profile["model"]) for f in result if f["level"] == STRONG}
    if len([f for f in result if f["level"] == STRONG]) > 1 and len(models) <= 2 and not size:
        for f in result:
            if f["level"] == STRONG:
                f["why"].append(f"look in the light's menu whether it is set to {f['entry'].footprint} channels")
    return result[:limit]


def summary(found):
    """One sentence for the operator."""
    if not found:
        return "This light is not in the library. Read its DMX chart in the next step."
    best = found[0]
    same = [f for f in found if f["level"] == best["level"]]
    if len(same) > 1 and best["level"] != CONFIRMED:
        return f"{len(same)} profiles fit equally well. Choose one: the number of channels must be the one set in the light's menu."
    return f"{best['entry'].title}, {best['entry'].footprint} channels. {WORDS[best['level']]}."


def quoted(rows, text):
    """Rows an AI model read, against the words this computer reads in the same picture: what it cannot find is not believed."""
    plain = _plain(text)
    for row in rows:
        if not row.get("function"):
            continue
        words = [t for t in _tokens(row.get("words")) if len(t) > 1 or not t.isdigit()]
        if not words or not all(_plain(w) in plain for w in words):
            row.update(function=None, certainty="unknown", why=f"The model quotes “{str(row.get('words'))[:40]}”, but this computer does not read that in the picture")
        else:
            row["why"] = f"Read by the AI model, and found in the picture: “{str(row['words'])[:40]}”"
    return rows
