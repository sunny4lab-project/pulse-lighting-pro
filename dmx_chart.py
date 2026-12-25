"""Reading a manufacturer's DMX chart (Phase 6F). Plain text in, a draft mapping out. No Tk, no network, no output.

The text may be typed or pasted, come from a PDF, or be read from a photo of the chart by the Mac. Every row of the draft
says how sure it is and why:
    inferred  the chart's own words name this function; a person still has to agree;
    unknown   no known word, contradicting words, or a word that does not fit: it is never driven.
Nothing here is ever "verified": only a person who saw the real light can say that (fixture_check.py).
Reset, lamp and other service channels are recognised first, whatever else the row says, and are protected.
"""
import re

import fixture_pixels

MOST = 512
SERVICE = re.compile(r"\b(reset|lamp|maintenance|calibrat\w*|reboot|firmware|service|special function|control(?: channel)?|fan|display|"
                     r"system|power (?:on|off))\b", re.I)
AUTOMATIC = re.compile(r"\b(auto(?:matic)?|sound|macro|program(?:me|s)?|built[- ]?in|effect|show mode|chase|scene|function)\b", re.I)
# The order matters: the first that fits wins, so the special ones stand before the general ones.
FUNCTIONS = (
    ("PanFine", r"^(?!.*\bmsb\b).*\bpan\b.*\b(fine|16 ?bit|lsb|micro)\b|\bfine pan\b|\bx[- ]?axis fine\b"), ("TiltFine", r"^(?!.*\bmsb\b).*\btilt\b.*\b(fine|16 ?bit|lsb|micro)\b|\bfine tilt\b|\by[- ]?axis fine\b"),
    ("DimmerFine", r"\b(dimmer|dimming|intensity)\b.*\b(fine|16 ?bit|lsb)\b"),
    ("MovementSpeed", r"\b(pan|tilt|p/?t|x/?y|xy|movement|motor|head)\b.*\bspeed\b|\bspeed\b.*\b(pan|tilt|p/?t|x/?y|movement|motor)\b"),
    ("Pan", r"\bpan\b|\bx[- ]?axis\b|\bhorizontal (?:move|rot)\w*"), ("Tilt", r"\btilt\b|\by[- ]?axis\b|\bvertical (?:move|rot)\w*"),
    ("GoboRotation", r"\bgobo\b.*\b(rot\w*|index|spin)\b"), ("Gobo", r"\bgobos?\b"),
    ("Prism", r"\bprism\b(?!.*\brot)"), ("Focus", r"\bfocus\b"), ("Zoom", r"\bzoom\b"),
    ("Strobe", r"\bstrobe\b|\bflash(?: rate| speed)?\b"), ("Shutter", r"\bshutter\b"),
    ("ColorWheel", r"\bcolou?r (?:wheel|disc|disk|plate)\b"),
    ("UV", r"\b(uv|ultra ?violet|purple led)\b"), ("Amber", r"\bamber\b"), ("Lime", r"\blime\b"), ("Cyan", r"\bcyan\b"),
    ("Magenta", r"\bmagenta\b"), ("Yellow", r"\byellow\b"),
    ("Red", r"\bred\b"), ("Green", r"\bgreen\b"), ("Blue", r"\bblue\b"), ("White", r"\b(?:cool |warm |cold )?white\b"),
    ("Dimmer", r"\b(master dimmer|total dimm(?:er|ing)|dimmer|dimming|intensity|brightness|master)\b"),
)
# Words that make it another channel than the one it names: "Dimmer curve" is not the dimmer, "Red fine" is not red.
OTHERWISE = re.compile(r"\b(fine|16 ?bit|lsb|msb|speed|rate|modes?|curves?|delay|time|duration|presets?|shak\w*|select\w*|temperature|temp|cto|ctb|correction|"
                       r"response|background|bkg|virtual|group|foreground|aura|ring|halo|offset|indexing|blade|frost|iris|random|smooth\w*|fade|fading|"
                       r"snap|macros?|auto(?:matic)?|sound|program(?:me|s)?|continuous|endless|infinite|laser|options?|settings?|adjust\w*|limits?|colou?r mix\w*|crossfade|x-?fade)\b", re.I)
LETTERS = {"r": "Red", "g": "Green", "b": "Blue", "w": "White", "a": "Amber", "uv": "UV"}
ROW = re.compile(r"^\s*(?:ch(?:annel|\.)?|c|dmx|slot|kanal|no\.?|#)?\s*(\d{1,3})(?:\s*(?:-|–|to|…|\.\.\.?)\s*(?:ch(?:annel)?\s*)?(\d{1,3}))?\s*(?:[|:.)\t;,]|-\s|–\s|\s{1,})\s*(\D.*)$", re.I)
VALUES = re.compile(r"(?<![\d.])(\d{1,3})\s*(?:-|–|—|~|to|\.\.\.?|…)\s*(\d{1,3})(?![\d.])")
PIXEL_WORDS = re.compile(r"\b(?:pixel|segment|section|cell|zone|led|bar|group|part|seg|px)\s*\.?\s*#?(\d{1,3})\b", re.I)
NUMBERED = re.compile(r"\b(red|green|blue|white|amber|uv|r|g|b|w|a)\s*[-_#]?\s*(\d{1,3})\b", re.I)


class ChartError(ValueError):
    pass


def function_of(text):
    """(function or None, "inferred"/"unknown", why, protected) for the words of one row."""
    words = " ".join(str(text or "").replace("_", " ").split())
    if not words:
        return None, "unknown", "The chart says nothing about this channel", False
    if SERVICE.search(words):
        found = SERVICE.search(words).group(0)
        return None, "unknown", f"“{found}”: a service channel, protected and never driven", True
    hits = []
    for name, pattern in FUNCTIONS:
        if re.search(pattern, words, re.I):
            hits.append(name)
    whole = words.strip(" .:-").casefold()
    if not hits and whole in LETTERS:
        return LETTERS[whole], "inferred", f"The chart's letter “{words}”", False
    if not hits:
        if AUTOMATIC.search(words):
            return None, "unknown", f"“{AUTOMATIC.search(words).group(0)}”: a programme of the light itself, not driven", False
        return None, "unknown", "No function Pulse knows is named", False
    first = hits[0]
    colours = [h for h in hits if h in fixture_pixels.COLOURS]
    if len(colours) > 1 and first in fixture_pixels.COLOURS:
        return None, "unknown", f"Several colours are named ({', '.join(colours)}): a mixed or macro channel", False
    if AUTOMATIC.search(words) and first in (*fixture_pixels.COLOURS, "Dimmer", "Strobe"):
        return None, "unknown", f"“{AUTOMATIC.search(words).group(0)}” beside “{first}”: not a plain {first.lower()} channel", False
    if otherwise(first, words):
        return None, "unknown", f"“{otherwise(first, words)}” beside “{first}”: not simply the {first} channel", False
    return first, "inferred", f"The chart's words “{words[:60]}”", False


def otherwise(function, words):
    """The word that says this row is not simply ``function``, or "". Numbers count too: "Prism 2" is a second prism."""
    if function in ("PanFine", "TiltFine", "DimmerFine", "MovementSpeed", "GoboRotation"):
        found = re.search(r"\b(macros?|auto(?:matic)?|time)\b", words, re.I) or (re.search(r"\b(fine|16 ?bit|lsb)\b", words, re.I) if function == "GoboRotation" else None) \
            or (re.search(r"(?<![\d%.])\b0?[2-9]\b(?![\d%])", words) if function != "MovementSpeed" else None)
        return found.group(0) if found else ""
    if function in ("Strobe", "Shutter"):
        words = re.sub(r"\b(speed|rate)\b", " ", words, flags=re.I)
    if function in ("Pan", "Tilt"):
        words = re.sub(r"\b(msb|16 ?bit)\b", " ", words, flags=re.I)
    found = OTHERWISE.search(words) or (re.search(r"\bmaster\b", words, re.I) if function in fixture_pixels.COLOURS else None) or re.search(r"(?<![\d%.])\b0?[2-9]\b(?![\d%])", words)
    return found.group(0) if found else ""


def _segment(text):
    """(segment number, colour or Dimmer) when a row clearly belongs to a segment, else None."""
    group = PIXEL_WORDS.search(text)
    if group:
        rest = text[:group.start()] + " " + text[group.end():]
        function, _sure, _why, protected = function_of(rest)
        if not protected and function in (*fixture_pixels.COLOURS, "Dimmer"):
            return int(group.group(1)), function
    single = NUMBERED.search(text)
    if single:
        word = single.group(1).casefold()
        name = LETTERS.get(word, word.capitalize() if word != "uv" else "UV")
        return int(single.group(2)), name
    return None


def _ranges(text):
    """[(low, high, words)] of the value ranges in a piece of text."""
    found, marks = [], list(VALUES.finditer(text))
    for index, mark in enumerate(marks):
        low, high = int(mark.group(1)), int(mark.group(2))
        if low > high or high > 255:
            continue
        end = marks[index + 1].start() if index + 1 < len(marks) else len(text)
        words = " ".join(text[mark.end():end].strip(" :|;,=-–\t").split())
        found.append((low, high, words[:64]))
    return found


def split_modes(text):
    """[(title, text)]: a manual often lists several personalities, each under a heading such as "14CH mode"."""
    heading = re.compile(r"^\s*(?:(?:mode|personality)\s*[:#-]?\s*)?([^|\n]{0,40}?\b\d{1,3}\s*-?\s*ch(?:annels?|an)?\b[^|\n]{0,40})\s*:?\s*$", re.I)
    lines, parts, title, held = text.splitlines(), [], "", []
    for line in lines:
        if heading.match(line) and not re.match(r"^\s*(?:ch(?:annel)?\.?\s*)?\d{1,3}\s*[|:]", line, re.I):
            if _rows(held):
                parts.append((title, "\n".join(held)))
            title, held = " ".join(line.split()).strip(" :"), []
        else:
            held.append(line)
    if _rows(held):
        parts.append((title, "\n".join(held)))
    return parts


def _rows(lines):
    """[(first slot, last slot, words, [ranges])] in chart order."""
    rows = []
    for raw in lines:
        line = raw.replace("\u00a0", " ").rstrip()
        if not line.strip():
            continue
        mark = ROW.match(line)
        expected = rows[-1][1] + 1 if rows else 1
        if mark:
            first, last = int(mark.group(1)), int(mark.group(2) or mark.group(1))
            looks_like_values = mark.group(2) is not None and not (first == expected and last >= first and last - first < 200)
            if not looks_like_values and 1 <= first <= last <= MOST and (first == expected or (not rows and first == 1)):
                rest = mark.group(3).strip(" |:\t")
                values = _ranges(rest)
                words = VALUES.sub(" ", rest) if values else rest
                head = rest[:VALUES.search(rest).start()] if values else rest
                rows.append([first, last, " ".join((head if head.strip(" |:-–\t") else words).strip(" |:;,-–\t").split()), values])
                continue
        if rows:
            values = _ranges(line)                              # a line under a channel: one more of its value ranges
            if values:
                rows[-1][3] += values
            elif not rows[-1][2]:
                rows[-1][2] = " ".join(line.split())
    return rows


def read(text, footprint=None):
    """A draft for one personality: {"footprint", "rows": [row], "problems": [words]}.

    row: {"slot", "words", "function", "certainty", "why", "protected", "ranges"}. Raises ChartError when no chart is found."""
    if len(text) > 400_000:
        raise ChartError("That text is too long for a DMX chart")
    chart = _rows(text.splitlines())
    if not chart:
        raise ChartError("No channel list was found. A line for each channel is needed, such as “1  Pan”.")
    problems, rows = [], []
    for first, last, words, values in chart:
        for slot in range(first, last + 1):
            rows.append({"slot": slot, "words": words, "ranges": [[lo, hi, w or words or "Documented range"] for lo, hi, w in values] if first == last else []})
    size = rows[-1]["slot"]
    if footprint and footprint != size:
        problems.append(f"The light says it uses {footprint} channels, the chart lists {size}. This is another mode, or a row is missing.")
    for (first, last, words, _values) in chart:
        if last > first:
            _spread(rows, first, last, words)
    for row in rows:
        if "function" not in row:
            segment = _segment(row["words"])
            if segment and not SERVICE.search(row["words"]):
                row.update(function=fixture_pixels.pixel_name(*segment), certainty="inferred", why=f"Segment {segment[0]}, by the chart's words", protected=False)
            else:
                function, sure, why, protected = function_of(row["words"])
                row.update(function=function, certainty=sure, why=why, protected=protected)
        if any(SERVICE.search(label) for _lo, _hi, label in row["ranges"]) and not row["protected"]:
            row.update(function=None, certainty="unknown", protected=True, why="One of its values is a service command (reset, lamp, ...): protected and never driven")
    return {"footprint": size, "rows": check(rows, problems), "problems": problems}


def _spread(rows, first, last, words):
    """"4-27 RGB pixel 1-8": a row for several channels, when the arithmetic fits without a guess."""
    order = re.search(r"\b(rgbwauv|rgbwa|rgbaw|rgba|rgbw|rgb)\b", words, re.I)
    count = last - first + 1
    if order:
        letters = {"rgbwauv": ["r", "g", "b", "w", "a", "uv"]}.get(order.group(1).casefold(), list(order.group(1).casefold()))
        if count % len(letters) == 0 and count > len(letters):
            for index in range(count):
                name = fixture_pixels.pixel_name(index // len(letters) + 1, LETTERS[letters[index % len(letters)]])
                rows[first + index - 1].update(function=name, certainty="inferred", protected=False,
                                               why=f"{count // len(letters)} segments of {order.group(1).upper()}, by the chart's words “{words[:40]}”")
            return
        if count == len(letters):
            for index in range(count):
                rows[first + index - 1].update(function=LETTERS[letters[index]], certainty="inferred", protected=False, why=f"The chart's order {order.group(1).upper()}")
            return
    service = bool(SERVICE.search(words))
    for slot in range(first, last + 1):
        rows[slot - 1].update(function=None, certainty="unknown", protected=service, why=f"The chart describes channels {first} to {last} together: “{words[:40]}”")


def check(rows, problems):
    """Whoever made the rows (chart, photo or AI model): take back what cannot be right, and say why. Returns the rows."""
    seen = {}
    names = lambda: {r["function"] for r in rows if r["function"]}
    for row in rows:
        function, words = row.get("function"), row.get("words", "")
        row.setdefault("ranges", [])
        row.setdefault("protected", False)

        def refuse(why, protected=None):
            row.update(function=None, certainty="unknown", why=why)
            if protected is not None:
                row["protected"] = protected
        if row.get("certainty") not in ("inferred", "unknown") and not (row.get("certainty") == "verified" and row.get("checked")):
            row["certainty"] = "inferred" if function else "unknown"          # nobody but a person at the light can say verified
        if SERVICE.search(words) and (function or not row["protected"]):
            refuse(f"“{SERVICE.search(words).group(0)}” in the chart: a service channel, protected and never driven", True)
            continue
        if not function:
            row["certainty"] = "unknown"
            continue
        from fixture_formats import STANDARD
        if function not in STANDARD and not fixture_pixels.is_segment(function):
            refuse(f"“{function}” is not a function Pulse can drive")
            continue
        plain, _sure, _why, _protected = function_of(words)
        segment = _segment(words)
        base = function.split()[-1] if fixture_pixels.is_segment(function) else function
        if words and plain and plain != base and not (segment and segment[1] == base) and not re.search(r"\brgb", words, re.I):
            refuse(f"Suggested as {function}, but the chart's words say {plain}")
            continue
        if words and not segment and not fixture_pixels.is_segment(function) and not re.search(r"\brgb", words, re.I) and otherwise(function, words):
            refuse(f"“{otherwise(function, words)}” in the chart's words: not simply the {function} channel")
            continue
        if function in seen:
            refuse(f"{function} is already channel {seen[function]}; which one is right has to be checked")
            continue
        seen[function] = row["slot"]
    for row in rows:
        function = row["function"]
        if function in ("PanFine", "TiltFine", "DimmerFine") and function[:-4] not in names():
            row.update(function=None, certainty="unknown", why=f"A fine channel without {function[:-4]}")
    pixels = {}
    for row in rows:
        mark = fixture_pixels.PIXEL.match(row["function"] or "")
        if mark:
            pixels.setdefault(int(mark.group(1)), set()).add(mark.group(2))
    if pixels and (sorted(pixels) != list(range(1, len(pixels) + 1)) or len({frozenset(p) for p in pixels.values()}) > 1 or len(pixels) < 2):
        problems.append("The segments are not complete, so none of them is used. Correct the rows of the segments.")
        for row in rows:
            if fixture_pixels.is_segment(row["function"] or ""):
                row.update(function=None, certainty="unknown", why="Part of an incomplete set of segments")
    return rows


def profile(draft, manufacturer, model, mode="", reference="", rdm=None):
    """A Pulse profile from a reviewed draft: known functions, unknown ones under the chart's words, certainty kept."""
    from fixture_formats import _clean
    from fixture_intelligence import validate_profile
    channels, used, certainty, protected, ranges = {}, set(), {}, [], {}
    for row in draft["rows"]:
        slot, name = row["slot"], row["function"]
        if not name:
            base = _clean(row.get("words"), f"Channel {slot}")[:48]
            name = f"{base} (ch {slot})"
        if name.casefold() in used:
            name = f"{name[:50]} (ch {slot})"
        used.add(name.casefold())
        channels[name] = slot
        certainty[str(slot)] = row["certainty"]
        if row["protected"]:
            protected.append(slot)
        kept = [[lo, hi, _clean(words, "Documented range")] for lo, hi, words in row["ranges"] if 0 <= lo <= hi <= 255][:64]
        if kept:
            ranges[str(slot)] = kept
    channels = fixture_pixels.complete(channels)
    if "Dimmer" not in channels:
        raise ValueError("Pulse needs a dimmer or colours: without them it cannot make this light dark. Correct the rows first.")
    result = {"manufacturer": manufacturer.strip() or "Unknown", "model": " ".join(f"{model} {mode}".split()) or "Fixture", "footprint": draft["footprint"],
              "channels": channels, "certainty": certainty,
              "documentation": _clean(reference, "Manufacturer's DMX chart")[:256]}
    for key, value in (("protected", protected), ("ranges", ranges), ("rdm", rdm)):
        if value:
            result[key] = value
    checked = {str(r["slot"]): r["checked"] for r in draft["rows"] if r["certainty"] == "verified" and r.get("checked")}
    if checked:
        result["checked"] = checked
    return validate_profile(result)


def draft_of(item):
    """A profile as rows again, to review or correct it. Profiles from before certainty was kept count as inferred."""
    names = {offset: name for name, offset in item["channels"].items() if offset}
    from fixture_formats import STANDARD
    rows = []
    for slot in range(1, item["footprint"] + 1):
        name = names.get(slot, "")
        known = name in STANDARD or fixture_pixels.is_segment(name)
        protected = slot in item.get("protected", []) or bool(not known and SERVICE.search(name))
        sure = item.get("certainty", {}).get(str(slot), "inferred" if known else "unknown")
        rows.append({"slot": slot, "words": name, "function": name if known and not protected else None,
                     "certainty": sure if known and not protected else "unknown", "protected": protected,
                     "why": f"Seen working: {item['checked'][str(slot)]}" if sure == "verified" and str(slot) in item.get("checked", {}) else
                     "Protected and never driven" if protected else "From the profile" if known else "No function Pulse knows",
                     "ranges": [list(r) for r in item.get("ranges", {}).get(str(slot), [])],
                     **({"checked": item["checked"][str(slot)]} if str(slot) in item.get("checked", {}) else {})})
    return {"footprint": item["footprint"], "rows": rows, "problems": []}


FRIENDLY = {"Dimmer": "Brightness (dimmer)", "DimmerFine": "Brightness, fine", "PanFine": "Pan, fine", "TiltFine": "Tilt, fine", "MovementSpeed": "Movement speed",
            "ColorWheel": "Colour wheel", "GoboRotation": "Gobo rotation", "UV": "UV (violet)", "Strobe": "Strobe (flashing)"}
NOT_USED = "Not known: never used"


def friendly(function):
    """A function in the operator's words."""
    if not function:
        return NOT_USED
    mark = fixture_pixels.PIXEL.match(function)
    if mark:
        return f"Segment {mark.group(1)}: {'brightness' if mark.group(2) == 'Dimmer' else mark.group(2).lower()}"
    return FRIENDLY.get(function, function)


def choices():
    """[(friendly words, function)] a person may choose from, for the whole light."""
    from fixture_formats import STANDARD
    return [(NOT_USED, None), *((friendly(f), f) for f in STANDARD)]


def assign(draft, slot, function, protected=False):
    """The operator says what a channel is. That is worth as much as a chart: inferred, until it is seen on the light."""
    rows = [{**r} for r in draft["rows"]]
    for row in rows:
        if row["slot"] == slot:
            row.pop("checked", None)
            if protected:
                row.update(function=None, certainty="unknown", protected=True, why="Protected by you: never driven")
            else:
                row.update(function=function, certainty="inferred" if function else "unknown", protected=False, words="" if function else row["words"],
                           why="Chosen by you" if function else "Left open by you: never driven")
        elif function and row["function"] == function:
            row.update(function=None, certainty="unknown", why=f"You gave {friendly(function)} to channel {slot}")
    problems = []
    return {**draft, "rows": check(rows, problems), "problems": problems}


def fill_segments(draft, first, order, count):
    """"From channel 4: 8 segments of RGBW". Raises ChartError when it does not fit."""
    order = [LETTERS[c] for c in re.findall(r"uv|[rgbwa]", order.casefold())]
    last = first + len(order) * count - 1
    if not order or len(set(order)) != len(order) or count < 2 or first < 1 or last > draft["footprint"]:
        raise ChartError(f"{count} segments of {len(order)} channels from channel {first} would end at channel {last}; this light has {draft['footprint']}.")
    rows = [{**r} for r in draft["rows"]]
    for row in rows:
        if fixture_pixels.is_segment(row["function"] or ""):
            row.update(function=None, certainty="unknown", why="Not part of the segments you gave")
    for index in range(len(order) * count):
        rows[first - 1 + index].update(function=fixture_pixels.pixel_name(index // len(order) + 1, order[index % len(order)]), words="", certainty="inferred",
                                       protected=False, why="Segments given by you")
        rows[first - 1 + index].pop("checked", None)
    problems = []
    return {**draft, "rows": check(rows, problems), "problems": problems}


def blank(footprint):
    """A light without any chart: every channel is open and nothing is driven until somebody says what it is."""
    if type(footprint) is not int or not 1 <= footprint <= MOST:
        raise ChartError("A light uses 1 to 512 channels")
    return {"footprint": footprint, "problems": [], "rows": [{"slot": s, "words": "", "function": None, "certainty": "unknown", "why": "Not filled in yet",
                                                              "protected": False, "ranges": []} for s in range(1, footprint + 1)]}


def from_model(mode, text=None):
    """A draft from what an AI model read, after the same checks as any chart. ``text``: what this computer reads in the picture."""
    lines = sorted((c for c in mode.get("channels", []) if type(c.get("first")) is int and type(c.get("last")) is int), key=lambda c: c["first"])
    rows, expected = [], 1
    for c in lines:
        if not expected <= c["first"] <= c["last"] <= MOST:
            continue                                             # out of order, repeated or impossible: left out
        for slot in range(expected, c["first"]):
            rows.append({"slot": slot, "words": "", "function": None, "certainty": "unknown", "why": "The model read nothing for this channel", "protected": False, "ranges": []})
        whole = c["first"] == c["last"]
        words = " ".join(str(c.get("words", "")).split())[:120]
        for slot in range(c["first"], c["last"] + 1):
            rows.append({"slot": slot, "words": words, "function": (c.get("function") or None) if whole else None, "certainty": "inferred", "protected": False,
                         "why": "Read by the AI model: compare it with the chart", "ranges": [[r["low"], r["high"], str(r["words"])[:64] or words or "Range"] for r in c.get("ranges", [])
                                                                                             if whole and type(r.get("low")) is int and type(r.get("high")) is int and 0 <= r["low"] <= r["high"] <= 255]})
        if not whole:
            _spread(rows, c["first"], c["last"], words)
        expected = c["last"] + 1
    if not rows:
        raise ChartError("The model read no channel list in this picture.")
    if text is not None:
        from fixture_recognition import quoted
        quoted([r for r in rows if not fixture_pixels.is_segment(r["function"] or "")], text)
    for row in rows:
        if any(SERVICE.search(w) for _lo, _hi, w in row["ranges"]):
            row.update(function=None, certainty="unknown", protected=True, why="One of its values is a service command: protected and never driven")
    problems = []
    return {"footprint": rows[-1]["slot"], "rows": check(rows, problems), "problems": problems}
