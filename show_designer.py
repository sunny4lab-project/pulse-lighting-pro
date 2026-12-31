"""A whole show in one go: a scene for every part of a service, a concert, a play or an event (Phase 8C). Fixed rules, NOT artificial intelligence.

It works offline and answers the same way every time. What it is given, all of it optional but the parts:
  parts     one line each, typed, pasted from a setlist, or one of the usual orders below: "Way Maker 68 bpm, blue and purple, heads still";
  lights    the patch of the show, its groups and what each group is for (light_roles.py), zones, limits and stored positions;
  a song    what song_file.py measured in a file: the scenes of that part then change where the song grows and peaks.
What comes out are ordinary suggestions (scene_suggest.py): each can be played on a copy, edited and thrown away. Only ``accept_show`` makes
cues of them, in empty banks, with output off, as one undo step. No channel is ever guessed: only colour, brightness and documented movement.
"""
import copy
import re
from dataclasses import dataclass, field

import scene_sequences
import scene_suggest
from scene_assistant import by_rules
from scene_suggest import GROUPINGS, PARTS, cook, recipes_for
from stage_proposals import ProposalError

MOST = 40                                   # parts of a show
KINDS = {                                   # the usual order: (name, part, minutes)
    "Church service": (("Pre-service", "Pre-service", 15), ("Opening prayer", "Opening prayer", 3), ("Fast praise", "Fast praise", 10), ("Slow praise", "Slow praise", 6),
                       ("Worship", "Worship", 12), ("Choir ministration", "Choir", 6), ("Scripture reading", "Scripture reading", 3), ("Offering", "Offering", 5),
                       ("Sermon", "Sermon", 40), ("Altar call", "Altar call", 8), ("Closing prayer", "Closing prayer", 3), ("Post-service", "Post-service", 15)),
    "Praise and worship": (("Guests arrive", "Pre-service", 10), ("Opening prayer", "Opening prayer", 3), ("Fast praise", "Fast praise", 10), ("Fast praise again", "Fast praise", 5),
                           ("Slow praise", "Slow praise", 6), ("Worship", "Worship", 12), ("Deep worship", "Deep worship", 10), ("Altar call", "Altar call", 8),
                           ("Closing prayer", "Closing prayer", 3), ("Guests leave", "Post-service", 10)),
    "Prayer meeting": (("Guests arrive", "Pre-service", 10), ("Opening prayer", "Opening prayer", 5), ("Slow worship", "Worship", 10), ("Scripture reading", "Scripture reading", 5),
                       ("Prayer", "Prayer", 20), ("Deep worship", "Deep worship", 10), ("Prayer again", "Prayer", 20), ("Closing prayer", "Closing prayer", 5),
                       ("Guests leave", "Post-service", 10)),
    "Choir evening": (("Doors open", "Pre-service", 20), ("Welcome", "Announcements", 5), ("Choir", "Choir", 15), ("Quiet choir song", "Choir", 5), ("Scripture reading", "Scripture reading", 3),
                      ("Choir again", "Choir", 15), ("Celebration", "Special celebration", 5), ("Bows", "Curtain call", 3), ("Guests leave", "Post-service", 15)),
    "Conference": (("Doors open", "Pre-service", 30), ("Welcome", "Announcements", 5), ("First talk", "Conference", 40), ("Break", "Pre-service", 20), ("Second talk", "Conference", 40),
                   ("Panel discussion", "Conference", 30), ("Closing words", "Closing", 5), ("Guests leave", "Post-service", 15)),
    "Special event": (("Guests arrive", "Pre-service", 20), ("Welcome", "Announcements", 5), ("Celebration", "Special celebration", 10), ("Speech", "Conference", 15),
                      ("Quiet moment", "Prayer", 5), ("Celebration again", "Special celebration", 15), ("Guests leave", "Post-service", 15)),
    "Concert": (("Doors open", "Pre-service", 30), ("Opener", "Concert opener", 5), ("Song", "Concert song", 5), ("Ballad", "Concert ballad", 5),
                ("Song again", "Concert song", 5), ("Encore", "Concert opener", 5), ("Curtain call", "Curtain call", 3), ("Guests leave", "Post-service", 15)),
    "Theatre": (("Audience arrives", "Pre-service", 20), ("Day", "Theatre day", 10), ("Evening", "Theatre evening", 10), ("Night", "Theatre night", 10),
                ("Morning", "Theatre day", 10), ("Curtain call", "Curtain call", 3), ("Audience leaves", "Post-service", 15))}
THEMES = {"As the part asks": None, "Blue and violet": ("#2a50ff", "#6a2bd8"), "Gold and red": ("#ffb84a", "#ff1a10"), "Warm and soft": ("#ffb070", "#b05090"),
          "Purple and gold": ("#6a2bd8", "#ffb84a"), "Green and gold": ("#20d060", "#ffb84a")}
# Light on people for each part: colour, brightness, whose zone. Used only when the show has such lights.
_WARM, _NEAR_WHITE = "#ffe6c8", "#fff2e0"
FRONT = {"Sermon": (_NEAR_WHITE, 90, "Pulpit"), "Scripture reading": (_NEAR_WHITE, 85, "Pulpit"), "Conference": ("#f2f0ff", 90, "Pulpit"),
         "Announcements": (_NEAR_WHITE, 80, "Pulpit"), "Choir": (_WARM, 85, "Choir"), "Altar call": (_WARM, 40, "Altar"), "Offering": (_WARM, 60, "Pulpit"),
         "Opening prayer": (_WARM, 50, "Pulpit"), "Prayer": (_WARM, 40, "Pulpit"), "Closing prayer": (_WARM, 50, "Pulpit"), "Closing": (_WARM, 75, "Pulpit"),
         "Fast praise": (_WARM, 75, "Worship leader"), "Slow praise": (_WARM, 60, "Worship leader"), "Worship": (_WARM, 45, "Worship leader"),
         "Deep worship": (_WARM, 30, "Worship leader"), "Special celebration": (_WARM, 80, "Pulpit"), "Pre-service": (_WARM, 20, None), "Post-service": (_WARM, 50, None),
         "Concert opener": (_WARM, 75, "Musicians"), "Concert song": (_WARM, 65, "Musicians"), "Concert ballad": (_WARM, 50, "Musicians"),
         "Theatre day": (_NEAR_WHITE, 80, None), "Theatre evening": ("#ffc890", 50, None), "Theatre night": ("#b8c8ff", 25, None), "Curtain call": (_NEAR_WHITE, 95, None)}
# With faces lit by lights of their own, the others need not be white and bright while somebody speaks or the choir sings.
BEHIND = {"Sermon": ((("#3a48b8", "#6a2bd8"), ("#8a5a30", "#3a48b8"), ("#2a50ff", "#3a48b8")), 30), "Scripture reading": ((("#8a5a30", "#3a48b8"), ("#3a48b8", "#8a5a30"), ("#ffb070", "#8060d0")), 35),
          "Conference": ((("#2a50ff", "#30a0ff"), ("#3a48b8", "#2a50ff"), ("#30a0ff", "#3a48b8")), 35), "Announcements": ((("#ffb070", "#8060d0"), ("#30a0ff", "#ffb070"), ("#ffb84a", "#30a0ff")), 45),
          "Choir": ((("#6a2bd8", "#ffb070"), ("#2a50ff", "#b090ff"), ("#8a2f70", "#ffb070")), 55)}
POSITIONS = {"Sermon": "pulpit", "Scripture reading": "pulpit", "Conference": "pulpit", "Announcements": "pulpit", "Choir": "choir", "Altar call": "altar"}
PLAIN = 35                                  # percent of the brightness, for lights that are always white in a scene of strong colour
_TEMPO_KINDS = {"Praise": "Fast praise", "Worship": "Worship"}
_CHURCH_SONG = "Worship"


@dataclass
class Item:
    """One part of the show. ``steps``: [[scene, seconds it stands]]; one step waits for GO."""
    name: str
    part: str
    minutes: int
    bpm: int = None
    wish: str = ""                  # what was asked for in words after the comma
    guess: str = ""                 # why the kind of part is only a guess; "" when it is known
    steps: list = field(default_factory=list)
    song: str = ""                  # the file the times were taken from
    take: int = 0                   # which of the versions of its scene; each part has three


def usual(kind):
    """The lines of a usual order, to change by hand."""
    return "\n".join(f"{name} {minutes} min" for name, _part, minutes in KINDS[kind])


def read(text, kind="Church service"):
    """[Item] from lines of text. Raises ProposalError when there is nothing in it."""
    import setlist
    names = {name.casefold(): part for name, part, _minutes in KINDS[kind]}
    song = "Concert song" if kind == "Concert" else _CHURCH_SONG
    items, lines = [], [line for line in text.splitlines() if line.strip()]
    if len(lines) > MOST:
        raise ProposalError(f"A show has at most {MOST} parts")
    for line in lines:
        head, _comma, wish = line.partition(",")
        found = setlist.read(head)
        if not found:
            continue
        entry, words = found[0], " " + found[0]["name"].casefold()
        part, guess = names.get(entry["name"].casefold()), ""
        if entry["bpm"] is not None and kind != "Theatre":
            fast = _TEMPO_KINDS[entry["kind"]]
            part = part or (("Concert song" if entry["kind"] == "Praise" else "Concert ballad") if kind == "Concert" else fast)
        if part is None:
            part = next((p for p, d in PARTS.items() if any(re.search(rf"\b{re.escape(w)}", words) for w in d["words"])), None)
        if part is None:
            part, guess = (("Theatre day", "no known kind of scene in the name") if kind == "Theatre" else
                           (song, "taken as a song, because no part of a show is in the name"))
        items.append(Item(entry["name"][:40], part, entry["minutes"], entry["bpm"], " ".join(wish.split())[:120], guess))
    if not items:
        raise ProposalError("Write one part on each line, or take one of the usual orders")
    return items


def _themed(colours, theme, turn):
    if theme is None or scene_sequences.nearly_white(colours[0]):
        return list(colours)
    pair = list(theme)
    return pair[::-1] if turn % 2 else pair


def recipe(item, rig, turn=0, theme=None):
    """(recipe, reasons) for a part; ``turn``: how many parts of the same kind came before, so that they do not look alike."""
    base = PARTS[item.part]
    made = recipes_for(item.part, item.name)[turn % 3]
    made["name"], reasons = item.name, [base["why"]]
    people = [n for n in rig["zones"].get(FRONT[item.part][2]) or [] if n not in rig["alone"]] or [n for n in rig["front"] if n not in rig["alone"]]
    others = set(rig["order"]) - set(people) - set(rig["alone"])
    if people and others:
        colour, level, zone = FRONT[item.part]
        made["front"] = {"colour": colour, "intensity": float(level), "zone": zone}
        if item.part in BEHIND:
            takes, level = BEHIND[item.part]
            made.update(colours=list(takes[turn % 3]), intensity=float(level), grouping=GROUPINGS[1])
            reasons = ["Faces in near white, a calm dim colour behind them, and nothing moves" if item.part != "Choir" else "Warm light on the singers and a richer colour behind them"]
        else:
            reasons.append("Faces keep a light of their own, apart from the colours")
    made["colours"] = _themed(made["colours"], theme, turn)
    if set(rig["plain"]) - set(people) - set(rig["alone"]) and not any(scene_sequences.nearly_white(c) for c in made["colours"]):
        made["plain"] = PLAIN
        reasons.append("Lights that cannot make colours are held back, so that they do not wash the colour out")
    aim = POSITIONS.get(item.part)
    stored = next((n for n in rig["positions"] if aim and re.search(rf"\b{aim}\b", n, re.I)), None)
    if stored:
        made["position"] = stored
        reasons.append(f"Aimed with this show's own position {stored}")
    if item.bpm:
        made["bpm"] = item.bpm
        if made["movement"] or made["colour_motion"]:
            reasons.append(f"Movement and colour take whole bars at {item.bpm} beats a minute")
    if item.wish:
        made, more = _wished(item, made, rig)
        reasons += more
    return made, reasons


def _wished(item, made, rig):
    """What the words after the comma change, measured against this part's own scene. The word lists are those of scene_assistant.py."""
    import scene_assistant as words
    text, changed = item.wish.lower(), {}
    character = next((p for p, d in PARTS.items() if words._has(d["words"], text)), None)
    if character:                                # "calm" or "slow" are words of a part: take its character, not its name
        changed.update({k: PARTS[character][k] for k in ("movement", "colour_motion", "breathing", "grouping")})
        changed.update(intensity=float(PARTS[character]["intensity"]), fade=float(PARTS[character]["fade"]), colours=list(PARTS[character]["takes"][0]))
    if words._person(text) and words.KEEP.search(text):
        changed["keep"] = by_rules(f"keep the {words._person(text)} and dim the rest", rig)[0].recipe["keep"]
        made = {k: v for k, v in made.items() if k != "front"}
    found = sorted((m.start(), value) for word, value in scene_suggest.COLOURS.items() for m in [re.search(rf"\b{word}\b", text)] if m)
    if found:
        one = found[0][1]
        changed["colours"] = [one, found[1][1] if len(found) > 1 else scene_suggest.shift(one, .06)]
        if made["grouping"] == GROUPINGS[0]:
            changed["grouping"] = GROUPINGS[1]
    level = changed.get("intensity", made["intensity"])
    if words.LOW.search(text):
        changed["intensity"] = float(max(15, round(level * .55)))
    elif words.FULL.search(text) and not re.search(r"\bbrighter\b", text):
        changed["intensity"] = 100.0
    if words.STILL.search(text):
        changed["movement"] = 0
    elif words.MOVING.search(text):
        changed["movement"] = max(1, made["movement"])
    seconds = re.search(r"\b(\d{1,2}(?:\.\d)?)[- ]?(?:s|sec|seconds?)\b", text)
    if seconds:
        changed["fade"] = min(60.0, float(seconds.group(1)))
    position = next((n for n in rig["positions"] if re.search(rf"\b{re.escape(n.lower())}\b", text)), None)
    if position:
        changed["position"] = position
    return {**made, **changed}, [f"Changed as you wrote: {item.wish}"] if changed else []


_COMPARE = re.compile(r"\b(warmer|cooler|colder|brighter|lighter|darker|dimmer|slower|calmer|gentler|faster|livelier|deeper|richer|softer|paler)\b")


def design(items, rig, theme="As the part asks", several=False):
    """The same items with scenes. ``several``: longer musical parts become a few scenes that follow each other."""
    pair, seen, result = THEMES[theme], {}, []
    for item in items:
        item = copy.copy(item)
        turn = seen.get(item.part, 0)
        seen[item.part] = turn + 1
        try:
            made, reasons = recipe(item, rig, turn + item.take, pair)
            scene = cook(made, rig, reasons)
            compared = " ".join(_COMPARE.findall(item.wish.lower()))
            if compared:                         # "warmer than usual": measured from what the rules would take
                scene = scene_sequences.adjust(scene, compared, rig)
            elif item.wish and not any(r.startswith("Changed as you wrote") for r in reasons):
                scene.reasons.append(f"Not understood and left out: “{item.wish}”")
        except ProposalError as error:
            raise ProposalError(f"{item.name}: {error}") from error
        item.steps, item.song = [[scene, 0.0]], ""
        if several and item.part in scene_sequences.SHAPE:
            item.steps = [list(step) for step in scene_sequences.sequence(scene, rig)]
        result.append(item)
    return result


def another(items, index, rig, theme="As the part asks", several=False):
    """The items with another version of one part: other colours of the same character. The third step leads back to the first.

    Always the same three, since these are rules. What was changed by hand in that part, or taken from a song, is replaced."""
    changed = [copy.copy(item) for item in items]
    changed[index].take = (changed[index].take + 1) % 3
    fresh = design(changed, rig, theme, several)[index]     # with the parts before it, so that it still differs from those of its kind
    return [fresh if n == index else item for n, item in enumerate(items)]


LEAST_GAP, LONGEST = 12.0, 10               # seconds between two scenes of a song; scenes in one bank


def to_song(item, heard, rig, title=""):
    """The item with scenes that change where the song grows and peaks. ``heard``: what song_file.analyse found."""
    length = heard["seconds"]
    if length < 2 * LEAST_GAP:
        raise ProposalError("The song is too short to follow")
    item = copy.copy(item)
    scene, _seconds = item.steps[0]
    calm = scene.recipe if len(item.steps) == 1 else recipe(item, rig)[0]
    bpm = heard["bpm"] if heard["bpm"] and 40 <= heard["bpm"] <= 240 else item.bpm
    base = {**calm, "name": item.name, **({"bpm": bpm} if bpm else {})}
    level = 60.0 if base["intensity"] is None else base["intensity"]
    marks = [(0.0, "Begin")] + [(m["at"], {"Build-up": "Rise", "Peak": "Full"}[m["what"]]) for m in heard["moments"] if m["what"] in ("Build-up", "Peak")]
    marks.append((length - max(LEAST_GAP, min(20.0, length / 10)), "End"))
    kept = []
    for at, what in sorted(marks, key=lambda m: m[0]):
        if kept and (at - kept[-1][0] < LEAST_GAP or what == kept[-1][1]):
            if what == "Full" and kept[-1][1] == "Rise" and len(kept) > 1:        # the peak matters more than the way there
                kept[-1] = (kept[-1][0], "Full")
            continue
        kept.append((at, what))
    if len(kept) > LONGEST:                                                        # the first, the last, and what lies evenly between
        step = (len(kept) - 1) / (LONGEST - 1)
        kept = [kept[round(i * step)] for i in range(LONGEST)]
    shape, steps, count = {"Begin": .65, "Rise": .85, "Full": 1.15, "End": .6}, [], {}
    for index, (at, what) in enumerate(kept):
        count[what] = count.get(what, 0) + 1
        ends = kept[index + 1][0] if index + 1 < len(kept) else length
        quiet = {"movement": min(1, base["movement"]), "colour_motion": min(1, base["colour_motion"])} if what in ("Begin", "End") else {}
        label = what if count[what] == 1 else f"{what} {count[what]}"
        made = {**base, **quiet, "intensity": float(round(max(5.0, min(100.0, level * shape[what])))), "fade": min(base["fade"], round((ends - at) / 2, 1)),
                "name": f"{item.name[:38 - len(label)]}: {label}"}
        why = f"{int(at // 60)}:{int(at % 60):02d} in the song" + {"Rise": ", it grows here", "Full": ", its strongest moment", "Begin": "", "End": ", ready for what follows"}[what]
        fresh = cook(made, rig, [why], scene.source)
        steps.append([fresh, round(ends - at - fresh.look["fade"], 1)])
    item.steps, item.bpm, item.song = steps, bpm, title
    item.minutes = max(1, round(length / 60))
    return item


def change_all(items, words, rig):
    """"a bit warmer, slower" for every scene of the show."""
    return [_with_steps(item, [[scene_sequences.adjust(scene, words, rig), seconds] for scene, seconds in item.steps]) for item in items]


def _with_steps(item, steps):
    item = copy.copy(item)
    item.steps = steps
    return item


def places(app, items):
    """[[cue keys]] for the items, in banks without a single cue. Scenes that follow each other never go over the end of a bank."""
    used, result = {bank for bank, _slot in app.cues}, []
    banks = (bank for bank in range(1, 10000) if bank not in used)
    bank, slot = next(banks), 0
    for item in items:
        if slot + len(item.steps) > 10:
            bank, slot = next(banks), 0
        result.append([(bank, slot + i) for i in range(len(item.steps))])
        slot += len(item.steps)
    return result


def accept_show(app, items, *, order=True):
    """Record the whole show as ordinary cues; all or nothing, one undo step, only while output is off. Returns (keys, order set?).

    Every part waits for GO; only the scenes inside one part follow each other. ``order``: also make it the order of service when the show has
    none; an order that is there is never replaced."""
    import cue_playback
    from stage_proposals import _one_step, _put_back, accept, require_output_off
    require_output_off(app)
    if not items or not all(item.steps for item in items):
        raise ProposalError("Design the show first")
    keys, saved, undo = places(app, items), app.programmer_state(), list(app.history.undo_stack)

    def change():
        for item, slots in zip(items, keys):
            for index, (key, (scene, seconds)) in enumerate(zip(slots, item.steps)):
                accept(app, scene, key)
                fade = scene.look["fade"]
                app.cue_timing[key] = cue_playback.validate_timing({"fade_in": fade, "fade_out": fade, "follow": float(seconds) if index < len(slots) - 1 else None})
        app.refresh_executor_labels()
    try:
        _one_step(app, change)
    except Exception:
        app.restore_programmer(saved)
        _put_back(app.history.undo_stack, undo)
        raise
    deck = getattr(app, "music", None)
    if not order or deck is None or deck.settings["order"]:
        return keys, False
    set_order(app, items, keys)
    return keys, True


def set_order(app, items, keys):
    app.music.change(order=[{"name": item.name, "minutes": item.minutes, "kind": None, "scene": slots[0]} for item, slots in zip(items, keys)])


def forget_order(app, items, keys):
    """After Undo: take the order away again if it is still the one that ``accept_show`` made."""
    deck = getattr(app, "music", None)
    if deck is not None and [i["name"] for i in deck.settings["order"]] == [item.name for item in items] and [i["scene"] for i in deck.settings["order"]] in ([k[0] for k in keys], [None] * len(keys)):
        deck.change(order=[])
        return True
    return False


def facts(items, app):
    """[sentence] about the whole show, for the person who decides."""
    import light_roles
    rows = light_roles.by_group(app)
    said = []
    if not any(role == "front" for _g, _n, role, _w in rows) and not any(z["kind"] in ("Pulpit", "Choir") and z["fixtures"] for z in (getattr(app, "studio_layout", None) or {}).get("zones", [])):
        said.append("No light is chosen for people, so every light gets the same colour and faces may be coloured. Choose one under Your lights.")
    plain = [n for g, names, role, _w in rows if role == "colour" for n in names if not {"Red", "Green", "Blue"} <= set(app.patch.fixtures[n].channels)]
    if plain:
        said.append(f"{len(plain)} lights cannot mix colours with the channels Pulse knows ({', '.join(plain[:8])}{' and more' if len(plain) > 8 else ''}). "
                    "They stay white, or on their colour wheel as it is now, and are held back in scenes of strong colour.")
    heads = [n for n, f in app.patch.fixtures.items() if {"Pan", "Tilt"} <= set(f.channels)]
    if heads and not any(scene.look["position"] for item in items for scene, _s in item.steps):
        said.append(f"The {len(heads)} moving heads keep the aim they have in the Programmer now. Aim them first, or store positions called Pulpit, Choir and Altar.")
    return said
