"""Connects listening (music_listen, atmosphere) and the rules (auto_lights) with a console. No widgets here: the page is music_workspace.

Nothing works around the ordinary ways: a scene is taken with the same GO as by hand, and following the music is one number that the engine
multiplies into the brightness of the chosen groups at the very end, below masters, limits and blackout."""
import math
import time

import auto_lights
from atmosphere import Atmosphere
from music_shape import Shape
from music_listen import Beat, FASTEST, SLOWEST

FRESH = .6                                                  # seconds; older sound is no sound
AHEAD = .05                                                 # a frame needs that long to become light
TICK_MS = 100
NOBODY = frozenset()                                        # always the same one, see _less
KEY = "music"                                               # in the show file; an older Pulse reads past it
EMPTY = {"scenes": {}, "order": []}


def load(path, cues, groups):
    """From a saved show. What is damaged is left out: it must never stop a show from opening."""
    from show_project import read_file
    data = read_file(path)
    raw = data.get(KEY) if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        return auto_lights.check(EMPTY, cues, groups)
    kept = {}
    for name in ("scenes", "order", "links", "fade", "least_seconds", "follow", "own", "protected", "lost", "rules"):
        if name in raw:
            try:
                auto_lights.check({name: raw[name]}, cues, groups)
            except (ValueError, TypeError, AttributeError, KeyError):
                continue
            kept[name] = raw[name]
    return auto_lights.check(kept, cues, groups)


class MusicDeck:
    def __init__(self, app, clock=time.monotonic):
        self.app, self.clock = app, clock
        self.auto = auto_lights.Automation(auto_lights.check(EMPTY, {}, set()))
        self.guess, self.next_guess = Atmosphere(), 0.0
        self.shape, self._heard_at, self._part = Shape(), None, None        # _part: the scene the automatic's own lights have, in Hybrid
        self._sets = {}
        self.taps, self.tapped = [], None
        self._share, self._share_at, self._names = 1.0, None, None      # _share: of the lights without a rule of their own
        self._shares, self._found, self._split = {}, None, None        # the same for each rule; the answer for this frame; who has which rule
        self._cues = None
        self.firing, self._levels = False, None
        from presenter_link import SlideLink
        self.slides, self._slide, self._told = SlideLink(), None, None
        self.learning, self.learned = False, None
        self._bpm, self._colour, self._turn, self._bar = None, None, 0, None

    @property
    def settings(self):
        return self.auto.settings

    # ----- the show -----
    def groups(self):
        from group_paths import all_groups
        return set(all_groups(self.app.patch.fixtures.values()))

    def use(self, settings):
        """Another show, or other settings: the automatic is off afterwards when it is another show."""
        self.auto = auto_lights.Automation(settings)
        self.guess, self._cues, self._names = Atmosphere(), None, None
        self.shape, self._heard_at, self._part, self._sets = Shape(), None, None, {}

    def change(self, **more):
        """Settings chosen by a person; ValueError when they cannot be."""
        self.auto.settings = auto_lights.check({**self.settings, **more}, self.app.cues, self.groups())
        self._names, self._sets = None, {}

    def tidy(self):
        """Scenes that were deleted and groups that are gone disappear here too."""
        now = tuple(self.app.cues), len(self.app.patch.fixtures)
        if now != self._cues:
            self._cues = now
            at = self.auto.at
            self.change()
            self.auto.at = min(at, len(self.settings["order"]) - 1) if at is not None and self.settings["order"] else None
            if self.auto.offer is not None and self.auto.offer[0] not in self.app.cues:
                self.auto.dismiss()

    # ----- what is heard -----
    def beat(self, now):
        """(beat, where it comes from): from another program's MIDI clock, from the sound, or tapped."""
        sync = getattr(self.app, "sync", None)
        if sync is not None and sync.source == "MIDI Clock":
            bpm = sync.tempo() if sync.transport != "stopped" else None
            if bpm:
                share = sync._midi_count / 24
                return Beat(60 / bpm, sync._midi[-1] - (share % 1) * 60 / bpm, int(share)), "MIDI clock"
        heard = self._sound(now)
        if heard is not None and heard["the beat"] is not None:
            return heard["the beat"], "tapped" if heard["tapped"] else "sound"
        return (self.tapped, "tapped") if self.tapped is not None else (None, "")

    def _sound(self, now):
        audio = getattr(self.app, "audio", None)
        heard = getattr(audio, "heard", None)
        if audio is None or audio.stream is None or heard is None or now - heard[0] > FRESH:
            return None
        return heard[1]

    def heard(self, now=None):
        """What MusicListener.report says, at this moment; None without a sound and without a beat."""
        now = self.clock() if now is None else now
        sound, (beat, where) = self._sound(now), self.beat(now)
        if sound is None and beat is None:
            return None
        found = dict(sound) if sound is not None else {"sure": 0.0, "level": -100.0, "strength": 1.0, "pauses": 0.0, "voice": 0.0, "bass": 0.0, "middle": 0.0, "high": 0.0, "silent": False, "tapped": where == "tapped"}
        found.pop("the beat", None)
        if beat is None:
            return {**found, "bpm": None, "beat": None, "phase": None, "next": None, "from": ""}
        number, share = beat.at(now)
        return {**found, "bpm": 60 / beat.period, "beat": number, "phase": share, "next": beat.next(now), "from": where, "sure": found["sure"] if where == "sound" else 1.0}

    def tap(self, now=None):
        """The count by hand: told to the listener when there is sound, and used by itself when there is none."""
        now = self.clock() if now is None else now
        audio = getattr(self.app, "audio", None)
        if audio is not None and audio.stream is not None and hasattr(audio, "asked"):
            audio.asked.append(("tap", now))
        self.taps = [t for t in self.taps if now - t < 2.5][-7:] + [now]
        if len(self.taps) >= 4:
            period = (self.taps[-1] - self.taps[0]) / (len(self.taps) - 1)
            if 60 / FASTEST * .8 <= period <= 60 / SLOWEST * 1.25:
                self.tapped = Beat(period, now, len(self.taps) - 1)
                return 60 / period
        return None

    def set_tempo(self, bpm, now=None):
        """The tempo typed as a number; ValueError when no song goes at it."""
        bpm = auto_lights.number(bpm, SLOWEST, FASTEST, "Beats a minute")
        self.taps, self.tapped = [], Beat(60 / bpm, self.clock() if now is None else now)
        audio = getattr(self.app, "audio", None)
        if audio is not None and audio.stream is not None and hasattr(audio, "asked"):
            audio.asked.append(("tempo", bpm))
        return bpm

    def forget_taps(self):
        self.taps, self.tapped = [], None
        audio = getattr(self.app, "audio", None)
        if audio is not None and hasattr(audio, "asked"):
            audio.asked.append(("forget", 0))

    # ----- people -----
    def touched(self, what, lights=None):
        """``lights``: which ones a person changed, when that is known. In Hybrid the others are his anyway."""
        if self.auto.mode == "Hybrid" and lights is not None and self.own().isdisjoint(lights):
            return
        if not self.firing:
            self.auto.touched(self.clock(), what)

    def choose(self, mode):
        """A person with the right to play chooses. False when he may not."""
        if mode != "Off" and not self.app.command_allowed("play"):
            return False
        self.auto.choose(mode)
        self._part = None
        if mode != "Off":
            self.think_again()
        return True

    def think_again(self):
        """What is heard now counts anew: after choosing a mode, and when the lights are given back."""
        slide = self.slide()
        if slide is not None:
            self._slide = slide
            self.auto.slides(slide[0], slide[1], True, self.active())
        if self.guess.kind is not None and self.auto.offer is None:
            self.auto.heard(self.guess.kind, self.guess.reason, self.clock(), self.active())

    def give_back(self):
        self.auto.give_back()
        self.think_again()

    def part(self, number):
        """From another program: part 1, 2, 3 of the order of service begins; 0 is the next one. Nothing while the automatic is off."""
        if self.auto.mode == "Off" or not self.settings["order"]:
            return False
        number = (0 if self.auto.at is None else self.auto.at + 1) if number == 0 else number - 1
        if number >= len(self.settings["order"]):
            return False
        self.auto.go_to(number)
        return True

    def slide(self):
        """(song, part, number): read by the link, or told by another program (/pulse/slide). None when nobody knows."""
        return self.slides.now if self.slides.on else self._told

    def told(self, song, part):
        """Another program says what is on; an empty song: nothing."""
        self._told = (song, part, 0) if song else None

    def signal(self, source, trigger):
        """A MIDI note, control or program change, or an OSC address. True when it was meant for here and nobody else should act on it."""
        words = f"{source} {trigger}"
        if self.learning:
            self.learning, self.learned = False, words
            return True
        return self.auto.signal(words, self.active())

    def why_held(self, now=None):
        paused = getattr(self.app, "cue_advance_paused", lambda: False)()
        return "An output fault is not acknowledged yet" if paused else self.auto.held(self.clock() if now is None else now, self.app.patch.blackout)

    def take(self):
        """A person takes the proposal."""
        if self.auto.offer is None or not self.app.command_allowed("play"):
            return False
        return self._go(self.auto.offer[0], False)

    def _go(self, scene, by_itself):
        import scene_part
        self.firing = True
        try:
            if self.auto.mode == "Hybrid":
                if not scene_part.take(self.app, scene, self.own(), self.settings["fade"], self.limits()):
                    return False
                self._part = scene
            else:
                kept = self.protected()
                self.app.go_cue(scene, scheduled=by_itself, fade=self.settings["fade"], names=frozenset(self.app.patch.fixtures) - kept if kept else None,
                                limits=self.limits())
        finally:
            self.firing = False
        if self.active() != scene:
            return False
        self.auto.took(scene, self.clock(), by_itself)
        return True

    def active(self):
        """The scene of the lights the automatic has: in Hybrid only its own ones."""
        return self._part if self.auto.mode == "Hybrid" else self.app.active_cue

    # ----- time -----
    def tick(self):
        """Some times a second, on whatever page the console is."""
        now = self.clock()
        self.tidy()
        self.auto.missing = self._unprotected()
        levels = dict(self.app.group_masters), dict(self.app.faders), frozenset(self.app.flashes)
        if self._levels is not None and levels != self._levels:
            self.touched("a level was moved")
        self._levels = levels
        sound = self._sound(now)
        audio = getattr(self.app, "audio", None)
        if sound is not None:
            self._heard_at = now
        elif audio is None or audio.stream is None:
            self._heard_at = None                           # a person closed the input: that is no failure
        elif self._heard_at is not None and now - self._heard_at >= self.settings["lost"]["after"]:
            self._heard_at = None                           # once for each time the sound goes away
            self.auto.lost(self.active())
        if sound is not None and now >= self.next_guess:
            self.next_guess = now + .25
            heard = self.heard(now)
            changed, moments = self.guess.hear(heard, now), self.shape.hear(heard, now)
            for moment in moments:
                self.auto.moment(moment, self.active())
            if changed and not (moments and self.auto.offer is not None):
                self.auto.heard(changed, self.guess.reason, now, self.active())
        elif sound is None and self.guess.past and now - self.guess.past[-1][0] > 5:
            self.guess = Atmosphere()                       # the input is away: nothing is known, and the lights stay as they are
        slide = self.slide()
        if slide is not None and slide[:2] != (self._slide or (None, None))[:2]:
            new = self._slide is None or slide[0] != self._slide[0]
            self._slide = slide
            self.auto.slides(slide[0], slide[1], new, self.active())
        automatic = self.auto.mode in auto_lights.BY_ITSELF
        stale = self.auto.offer is not None and (self.auto.origin == "sound" and sound is None or self.auto.origin == "slides" and slide is None)
        self.with_tempo(now)
        if self.why_held(now) or stale:
            # Nothing waits behind a blackout, a fault or a person to happen the moment it ends, nor after the music is gone.
            if automatic:
                self.auto.dismiss()
            return
        scene = self.auto.due(now, fading=self.app.transition is not None or self.app.hold_started is not None, active=self.active())
        if scene is not None and not self._go(scene, True):
            self.auto.dismiss()

    # ----- colours and effects in time -----
    def with_tempo(self, now):
        """The speed of the running effects, and the next colour when its bar has come."""
        app, follow = self.app, self.settings["follow"]
        audio = getattr(app, "audio", None)
        if audio is not None and audio.sensitivity != follow["sensitivity"]:
            audio.configure_sensitivity(follow["sensitivity"])
        heard = self.heard(now + AHEAD + follow["timing"])
        going = self.auto.follows(heard, now, app.patch.blackout) and heard["sure"] >= .4
        self._bpm = heard["bpm"] if going and follow["effects"] else None
        app.effects.pace = self.pace
        import pixel_looks
        layer = getattr(app, "pixel_layer", None)
        owner = getattr(layer, "__self__", None)
        ours = self._colour is not None and (owner is self._colour or isinstance(owner, pixel_looks.Fade) and owner.target is self._colour)
        if self._colour is not None and not ours:
            self._colour = None                              # somebody started a pixel look or stopped everything: his colours stand
        if self._colour is None and getattr(app, "pixel_player", None) is not None:
            return
        palettes = [p for p in follow["palettes"] if p in app.palettes.get("Color", {})]
        if not going or not palettes or not follow["groups"]:
            if self._colour is not None:
                self._colour, self._bar = None, None
                app.pixel_layer = pixel_looks.Fade(app, None, 1.0).layer
            return
        bar = heard["beat"] // (4 * follow["bars"])
        if self._colour is not None and bar == self._bar:
            return
        if self._colour is None and layer is not None and not isinstance(owner, pixel_looks.Fade):
            return                                           # the older Pixel Map window plays: not over it
        self._bar = bar
        name = palettes[self._turn % len(palettes)]
        self._turn += 1
        if self._colour is not None and self._colour.name == name:
            return
        names = self.names()
        colour = pixel_looks.Colours(name, {light: row for light, row in app.palettes["Color"][name].items() if light in names})
        if colour.rows:
            fade = pixel_looks.Fade(app, colour, max(.3, 60 / heard["bpm"]))              # over one beat
            self._colour, app.pixel_layer = colour, fade.layer

    def pace(self, layer):
        """Asked by the effect engine for every step."""
        if self._bpm is None or self.auto.mode == "Off":
            return layer.rate
        hybrid, kept = self.auto.mode == "Hybrid", self.protected()
        if hybrid or kept:                                  # an effect that reaches a light of somebody else keeps its own speed
            found = self.app.effects.targets_of(layer, self.app.patch)
            if not kept.isdisjoint(found) or hybrid and not self.own().issuperset(found):
                return layer.rate
        return self.auto.pace(layer, self._bpm)

    # ----- the light -----
    def _of(self, what):
        """The lights of a list of groups in the settings, kept until the patch changes."""
        groups, lights = self.settings[what], list(self.app.patch.fixtures.values())
        if not groups:
            return NOBODY
        if what not in self._sets or self._sets[what][0] != lights:
            from group_paths import inside
            self._sets[what] = lights, frozenset(f.name for f in lights if any(inside(f.group, g) for g in groups))
        return self._sets[what][1]

    def protected(self):
        return self._of("protected")

    def _unprotected(self):
        """The first protected group that no light is in; "" when all are there."""
        if not self.settings["protected"]:
            return ""
        from group_paths import inside
        there = {f.group for f in self.app.patch.fixtures.values()}
        return next((g for g in self.settings["protected"] if not any(inside(name, g) for name in there)), "")

    def own(self):
        """Hybrid: the lights the automatic has."""
        return self._less("own lights", self._of("own"), self.protected())

    def names(self):
        """The lights of the chosen groups that may follow the music."""
        names = self._less("names", self._chosen(), self.protected())
        return self._less("names in hybrid", names, self.own(), both=True) if self.auto.mode == "Hybrid" else names

    def _less(self, what, lights, others, both=False):
        """``lights`` without ``others`` (``both``: only those in both), as the same set for as long as nothing changes: it is asked for every frame."""
        kept = self._sets.get(what)
        if kept is None or kept[0] is not lights or kept[1] is not others:
            kept = self._sets[what] = lights, others, lights & others if both else lights - others
        return kept[2]

    def _chosen(self):
        fixtures = self.app.patch.fixtures
        now = list(fixtures.values())
        if self._names is None or self._names[0] != now:
            from group_paths import inside
            groups = self.settings["follow"]["groups"]
            self._names = now, frozenset(f.name for f in now if any(inside(f.group, g) for g in groups))
        return self._names[1]

    def _rules(self):
        """[(group or "", its lights)]: every light belongs to the rule nearest to it. "" are the lights without one. Kept until patch or settings change."""
        rules, lights = self.settings["rules"], list(self.app.patch.fixtures.values())
        if self._split is None or self._split[0] is not rules or self._split[1] != lights:
            from group_paths import inside
            nearest = sorted(rules, key=len, reverse=True)          # "Bars > Left" before "Bars"
            parts = {}
            for f in lights:
                parts.setdefault(next((g for g in nearest if inside(f.group, g)), ""), []).append(f.name)
            self._split = rules, lights, {group: frozenset(names) for group, names in parts.items()}
        return self._split[2]

    def limits(self):
        """{light: (lowest, highest brightness)}, 0 to 255, for a scene the automatic takes; protected lights are not touched at all."""
        found, kept = {}, self.protected()
        for group, names in self._rules().items():
            rule = self.settings["rules"].get(group, {})
            if "least" in rule or "most" in rule:
                pair = round(rule.get("least", 0) * 2.55), round(rule.get("most", 100) * 2.55)
                found.update((name, pair) for name in names - kept)
        return found

    def _parts(self):
        """[(group or "", its rule or None, its lights that follow the music, lowest brightness)]"""
        names, rules = self.names(), self.settings["rules"]
        if not rules:
            return [("", None, names, 0)]
        key = names, rules, self._rules()
        if self._sets.get("parts", (None,))[0] != key:
            self._sets["parts"] = key, [(group, rules.get(group), names & lights, round(rules.get(group, {}).get("least", 0) * 2.55))
                                        for group, lights in key[2].items() if names & lights]
        return self._sets["parts"][1]

    def share(self):
        """((lights, what is left of their light, a brightness it never goes below), ...) for the frame that is made now; None when nothing is taken away."""
        now = self.clock()
        if self._share_at is not None and 0 <= now - self._share_at < .002:           # the same frame, asked twice
            return self._found
        follow, heard = self.settings["follow"], None
        on = self.auto.mode != "Off" and follow["on"] and bool(follow["groups"])
        if on:
            heard = self.heard(now + AHEAD + follow["timing"])
        passed = min(.2, now - self._share_at) if self._share_at is not None else .04
        found, before = [], {**self._shares, "": self._share}
        self._share, self._shares = 1.0, {}
        for group, rule, names, lowest in self._parts():
            wanted, was = self.auto.share(heard, now, blackout=self.app.patch.blackout, rule=rule) if on else 1.0, before.get(group, 1.0)
            # Quick on the beat; when the music or the automatic ends the light comes back within half a second, not at once.
            most = passed * (12.0 if wanted < 1 else 2.5)
            left = min(1.0, was + most) if wanted > was + most else max(0.0, was - passed * 12.0, wanted)
            if group:
                self._shares[group] = left
            else:
                self._share = left
            if left < 1 and names:
                found.append((names, left, lowest))
        self._share_at, self._found = now, tuple(found) or None
        return self._found


def share_of(app):
    """For the engine. It must never fail because of the music."""
    deck = getattr(app, "music", None)
    if deck is None:
        return None
    try:
        found = deck.share()
    except Exception:
        return None
    return tuple(part for part in found if part[0] and math.isfinite(part[1])) or None if found else None
