"""When may Pulse change a scene by itself, and how do lights follow the music? The rules, without Tk and without output.

Four ways to work: "Off" (manual); "Suggest" (assisted: it says which scene it would take, a person presses a key); "Automatic" (it takes
it); "Hybrid" (it takes it, but only for the groups it was given: a person keeps all the others).
What holds in every one of them:
  * only scenes a person made and ticked for an atmosphere or put into the order of service are ever used. Nothing is invented on stage;
  * whoever touches the show has it: GO, STOP, a changed value or blackout by hand stop the automatic for HANDS_OFF seconds, or until it is
    given back. Blackout is never released by it;
  * at least ``least_seconds`` between two changes, and never into a running fade;
  * lights of a protected group are never touched by it, in any way and in any mode;
  * when the sound input fails or falls silent the lights stay as they are, unless a person chose a scene for that.
Following the music only ever takes light away from the scene, never adds: a light that is off stays off, and nothing gets brighter than it
was set. Which groups, how much and how often is chosen by a person; movement gets no push from the music.
A group may have rules of its own: how it follows the music, and between which brightnesses it stays in scenes the automatic takes. The limits
are for the automatic alone: a fader, a value or a GO by hand is never held back by them."""
import math

LINKS = ("Song", "Part", "Signal")                          # a name from a presentation program, or a MIDI or OSC signal of any program
NEXT = "next"                                               # in place of a scene: the next part of the order of service
BETWEEN_SIGNALS = 1.0                                       # seconds; a signal is somebody's own timing and waits for nothing else
HEARD = "Sound"                                             # a link from a moment of music_shape ("Peak"), not from another program
SHOWN = ("Off", "Suggest", "Automatic")                     # on the approved page; Hybrid waits for its drawing
MODES = (*SHOWN, "Hybrid")
BY_ITSELF = ("Automatic", "Hybrid")
HANDS_OFF = 30.0
EVERY = {"Every beat": 1, "Every second beat": 2, "Every bar": 4}
BARS = (1, 2, 4, 8)                                         # of four beats: how often the colour changes
SHAPES = ("Pulse", "Breathe", "Steps")
DEEPEST = .6                                                # at the very most this share of the light goes away
FASTEST_BLOWS = 3.0                                         # a second. Flashing lights faster than that can cause seizures


OWN_WAYS = ("shape", "every", "depth")                     # of following the music, that a group may have for itself


def rules_of(data):
    """{group: rule}, checked. A rule holds only what differs: "least" and "most" in percent, and OWN_WAYS."""
    if not isinstance(data, dict) or len(data) > 200:
        raise ValueError("Unknown rules for groups")
    found = {}
    for group, rule in data.items():
        if not isinstance(group, str) or not 1 <= len(group) <= 160 or not isinstance(rule, dict) or set(rule) - {"least", "most", *OWN_WAYS}:
            raise ValueError("Unknown rule for a group")
        least, most = number(rule.get("least", 0), 0, 100, "The lowest brightness"), number(rule.get("most", 100), 0, 100, "The highest brightness")
        if least > most:
            raise ValueError(f"{group}: the lowest brightness is above the highest")
        clean = {**({"least": least} if least else {}), **({"most": most} if most < 100 else {})}
        if "shape" in rule:
            if rule["shape"] not in SHAPES:
                raise ValueError("Unknown way to follow the music")
            clean["shape"] = rule["shape"]
        if "every" in rule:
            if rule["every"] not in EVERY:
                raise ValueError("Unknown way to follow the music")
            clean["every"] = rule["every"]
        if "depth" in rule:
            clean["depth"] = number(rule["depth"], 0, DEEPEST, "Depth")
        if clean:
            found[group] = clean
    return found


def number(value, low, high, what):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{what} must be between {low:g} and {high:g}")
    return float(value)


def check(data, cues, groups):
    """A clean copy of the settings kept with a show. Cues and groups that are gone are left out; ValueError for what is not a setting."""
    if not isinstance(data, dict):
        raise ValueError("Unknown automation settings")

    def key(value):
        try:
            bank, slot = value
        except (TypeError, ValueError):
            raise ValueError("Unknown scene") from None
        return (bank, slot) if (bank, slot) in cues else None
    scenes = {}
    from atmosphere import KINDS
    from music_shape import MOMENTS
    for kind, keys in data.get("scenes", {}).items():
        if kind not in KINDS:
            raise ValueError("Unknown atmosphere")
        scenes[kind] = list(dict.fromkeys(k for k in map(key, keys) if k is not None))
    order = []
    for item in data.get("order", []):
        name, minutes, scene = item.get("name"), item.get("minutes", 5), key(item.get("scene") or (None, None))
        kind = item.get("kind")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60 or not name.isprintable() or kind not in (None, *KINDS):
            raise ValueError("An item of the order needs a name and a known atmosphere")
        order.append({"name": name.strip(), "minutes": number(minutes, .1, 600, "Minutes"), "kind": kind, "scene": scene})
    links = []
    for item in data.get("links", []):
        words, of, scene = item.get("words"), item.get("of"), NEXT if item.get("scene") == NEXT else key(item.get("scene"))
        if not isinstance(words, str) or not 1 <= len(words.strip()) <= 80 or not words.isprintable() or of not in (*LINKS, HEARD) \
                or of == HEARD and words not in MOMENTS:
            raise ValueError("A link needs the name of a song or of a part")
        if scene is not None:
            links.append({"words": words.strip(), "of": of, "scene": scene})
    follow = data.get("follow", {})
    if follow.get("shape", "Pulse") not in SHAPES or follow.get("every", "Every beat") not in EVERY:
        raise ValueError("Unknown way to follow the music")
    # The mode is not kept: a show never opens with something running by itself.
    palettes, bars = follow.get("palettes", []), follow.get("bars", 4)
    if not isinstance(palettes, list) or len(palettes) > 12 or any(not isinstance(p, str) or not 1 <= len(p) <= 80 for p in palettes) or bars not in BARS:
        raise ValueError("Unknown colours for the music")
    named = {}
    for what in ("own", "protected"):
        names = data.get(what, [])
        if not isinstance(names, list) or len(names) > 200 or any(not isinstance(g, str) or not 1 <= len(g) <= 160 for g in names):
            raise ValueError("Unknown groups for the automatic")
        named[what] = list(dict.fromkeys(names))
    lost = data.get("lost", {})
    if not isinstance(lost, dict):
        raise ValueError("Unknown answer to a lost sound")
    # Rules stay for the same reason as protected groups, below.
    # A protected group that is not there now stays on the list: when it comes back it must not be found unprotected.
    return {"own": [g for g in named["own"] if g in groups], "protected": named["protected"], "rules": rules_of(data.get("rules", {})),
            "lost": {"after": number(lost.get("after", 10.0), 2, 600, "Time without sound"), "scene": key(lost["scene"]) if lost.get("scene") is not None else None},
            "scenes": scenes, "order": order, "links": links, "fade": number(data.get("fade", 4.0), 0, 60, "Fade"), "least_seconds": number(data.get("least_seconds", 20.0), 5, 600, "Time between changes"),
            "follow": {"on": follow.get("on") is True, "groups": [g for g in follow.get("groups", []) if g in groups], "shape": follow.get("shape", "Pulse"),
                       "every": follow.get("every", "Every beat"), "depth": number(follow.get("depth", .3), 0, DEEPEST, "Depth"),
                       "palettes": list(dict.fromkeys(palettes)), "bars": bars, "effects": follow.get("effects") is True,
                       "timing": number(follow.get("timing", 0.0), -.2, .2, "Timing"), "sensitivity": number(follow.get("sensitivity", 1.0), .25, 4, "Sensitivity")}}


class Automation:
    def __init__(self, settings):
        self.settings, self.mode = settings, "Off"
        self.held_until, self.why_held = None, ""
        self.changed_at, self.offer, self.at = None, None, None      # offer: (scene, reason); at: number in the order of service
        self.origin = ""                                    # of the offer: "sound", "slides" or "order"
        self.turns = {}
        self.log = []
        self.missing = ""                                   # a protected group without lights: renamed? Then nothing would protect them

    # ----- people first -----
    def choose(self, mode):
        if mode not in MODES:
            raise ValueError("Unknown mode")
        self.mode, self.offer = mode, None
        self.held_until, self.why_held = None, ""

    def touched(self, now, what="the show was changed by hand"):
        """A person did something. ``what`` is shown."""
        if self.mode != "Off" and self.held_until != math.inf:
            self.held_until, self.why_held, self.offer = now + HANDS_OFF, what, None

    def take_over(self):
        """The person keeps the lights until he gives them back."""
        if self.mode != "Off":
            self.held_until, self.why_held, self.offer = math.inf, "you have the lights", None

    def give_back(self):
        self.held_until, self.why_held = None, ""

    def held(self, now, blackout=False):
        """Why it does nothing now; "" when it may."""
        if blackout:
            return "Blackout is on"
        if self.missing:
            return f"The protected group {self.missing} has no lights any more. Was it renamed?"
        if self.held_until is not None:
            if self.held_until == math.inf:
                return "You have the lights"
            if now < self.held_until:
                return f"{self.why_held[:1].upper()}{self.why_held[1:]}. It goes on in {math.ceil(self.held_until - now)} s"
            self.give_back()
        return ""

    # ----- scenes -----
    def _scene_for(self, kind, active):
        """The next ticked scene of this atmosphere, one after another; None when the active one belongs to it already."""
        keys = self.settings["scenes"].get(kind) or []
        if not keys or active in keys:
            return None
        turn = self.turns.get(kind, 0) % len(keys)
        self.turns[kind] = turn + 1
        return keys[turn]

    def heard(self, kind, reason, now, active):
        """The atmosphere changed. In an order of service the item that is running decides; what is heard only helps when it has no scene."""
        if self.mode == "Off":
            return
        item = self.item()
        if item is not None and item["scene"] is not None:
            return
        scene = self._scene_for(kind, active)
        if scene is not None:
            self.offer, self.origin = (scene, f"It sounds like {kind.lower()}: {reason}"), "sound"

    def slides(self, song, part, new_song, active):
        """The slides show another song or another part of it. A part of the service with the same name begins; else a link may name a scene."""
        if self.mode == "Off":
            return
        same = lambda a, b: a.casefold().split() == b.casefold().split()
        if new_song and song:
            number = next((n for n, item in enumerate(self.settings["order"]) if same(item["name"], song)), None)
            if number is not None and number != self.at:
                self.go_to(number)
        item = self.item()
        if item is not None and item["scene"] is not None:
            return
        named = lambda of, words: next((link["scene"] for link in self.settings["links"] if link["of"] == of and words and same(link["words"], words)), None)
        scene = named("Part", part)
        if scene is None and new_song:
            scene = named("Song", song)
        if scene == NEXT:
            self.go_to(0 if self.at is None else self.at + 1)
        elif scene is not None and scene != active:
            self.offer, self.origin = (scene, f"The slides: {song}{' · ' + part if part else ''}"), "slides"

    def signal(self, words, active):
        """A MIDI or OSC signal came in. True when a person linked it to something, also when nothing happens now."""
        scene = next((link["scene"] for link in self.settings["links"] if link["of"] == "Signal" and link["words"] == words), None)
        if scene is None:
            return False
        if self.mode == "Off":
            return True
        if scene == NEXT:
            if self.settings["order"] and (self.at is None or self.at < len(self.settings["order"]) - 1):
                self.go_to(0 if self.at is None else self.at + 1)
        elif scene != active:
            self.offer, self.origin = (scene, f"Signal: {words}"), "signal"
        return True

    def moment(self, what, active):
        """music_shape heard the beginning of something; a person may have linked it to a scene. A part of the service with its own scene comes first."""
        item = self.item()
        if self.mode == "Off" or item is not None and item["scene"] is not None:
            return
        scene = next((link["scene"] for link in self.settings["links"] if link["of"] == HEARD and link["words"] == what), None)
        if scene is not None and scene != NEXT and scene != active:
            self.offer, self.origin = (scene, f"In the music: {what.lower()}"), "sound"

    def lost(self, active):
        """The sound has been away for the time a person chose. Without a scene for it the lights stay as they are."""
        scene = self.settings["lost"]["scene"]
        if self.mode != "Off" and scene is not None and scene != active:
            self.offer, self.origin = (scene, "The sound is gone"), "lost"

    def item(self):
        return self.settings["order"][self.at] if self.at is not None and self.at < len(self.settings["order"]) else None

    def go_to(self, number):
        """A person chooses the item of the order that begins now."""
        self.at = max(0, min(len(self.settings["order"]) - 1, number)) if self.settings["order"] else None
        item = self.item()
        scene = None if item is None or self.mode == "Off" else item["scene"] if item["scene"] is not None else self._scene_for(item["kind"], None) if item["kind"] else None
        self.offer = (scene, f"{item['name']} begins") if scene is not None else None
        self.origin = "order"

    def due(self, now, *, blackout=False, fading=False, active=None):
        """The scene to take now, by itself; None nearly always. Whoever calls this fires it and then says ``took``."""
        by_signal = self.origin == "signal"
        if self.mode not in BY_ITSELF or self.offer is None or fading and (not by_signal or self.mode == "Hybrid") or self.held(now, blackout):
            return None
        if self.offer[0] == active:
            self.offer = None
            return None
        if self.changed_at is not None and now - self.changed_at < (BETWEEN_SIGNALS if by_signal else self.settings["least_seconds"]):
            return None
        return self.offer[0]

    def accept(self):
        """A person takes the proposal."""
        offer, self.offer = self.offer, None
        return offer[0] if offer else None

    def dismiss(self):
        self.offer = None

    def took(self, scene, now, by_itself):
        self.changed_at = now
        self.log = [*self.log[-99:], (now, scene, "by itself" if by_itself else "accepted", self.offer[1] if self.offer else "")]
        self.offer = None

    # ----- light with the music -----
    def follows(self, heard, now, blackout=False):
        """May the lights follow the music at this moment?"""
        return not (self.mode == "Off" or not self.settings["follow"]["on"] or heard is None or heard["beat"] is None or blackout or self.held(now))

    def pace(self, layer, bpm):
        """The speed of an effect that fits the tempo: a whole number of beats for a turn, or of turns for a beat. A movement never gets faster than it was
        set, anything else at most a fifth faster, and brightness never above three times a second because of it."""
        beat, rate = bpm / 60, layer.rate
        if rate <= 0:
            return rate
        most = rate * (1.0 if layer.kind == "movement" else 1.2)
        if layer.kind == "intensity":
            most = min(most, max(rate, FASTEST_BLOWS))
        fits = [beat * 2.0 ** n for n in range(-7, 3) if beat * 2.0 ** n <= most]
        return max(fits) if fits else rate

    def share(self, heard, now, *, blackout=False, rule=None):
        """What is left of the light of the chosen groups, 1 or less. ``heard``: MusicListener.report of this moment; ``rule``: of a group that has its own."""
        follow = {**self.settings["follow"], **{k: rule[k] for k in OWN_WAYS if k in rule}} if rule else self.settings["follow"]
        if not follow["groups"] or not self.follows(heard, now, blackout):
            return 1.0
        beats = EVERY[follow["every"]]
        while heard["bpm"] / 60 / beats > FASTEST_BLOWS:
            beats *= 2
        at = ((heard["beat"] % beats) + heard["phase"]) / beats                       # 0 on the beat, on to 1
        # With a weak beat, or at a soft place of the song, it does less.
        depth = follow["depth"] * min(1.0, max(0.0, (heard["sure"] - .3) / .3)) * (.35 + .65 * heard["strength"])
        if follow["shape"] == "Pulse":
            away = 1 - math.exp(-at * beats * 60 / heard["bpm"] / .22) if at < .93 else (1 - at) / .07          # full on the beat, falling, and up again just before
        elif follow["shape"] == "Breathe":
            away = (1 - math.cos(math.tau * at)) / 2
        else:
            away = 0.0 if at < .5 else 1.0
        return 1.0 - depth * max(0.0, min(1.0, away))
