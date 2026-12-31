"""Listening, guessing the atmosphere, and the rules of the automatic. All sound here is made by this file: no recording, no input is opened."""
import math
import unittest

try:
    import numpy as np
except ImportError:
    np = None
import atmosphere
import auto_lights as al

RATE = 44100
FIRST = .313


def song(bpm, seconds=20, style="band", seed=0):
    """Drums and chords with the first beat at FIRST."""
    draw, count = np.random.default_rng(seed), int(RATE * seconds)
    sound, beat = np.zeros(count), 60 / bpm

    def add(at, part, gain=1.0):
        i = int(at * RATE)
        if 0 <= i < count:
            part = part[:count - i]
            sound[i:i + len(part)] += gain * part
    fall = lambda tau, length: np.exp(-np.arange(int(RATE * length)) / RATE / tau)
    t = np.arange(int(RATE * .25)) / RATE
    kick = np.sin(math.tau * (50 * t + .9 * (1 - np.exp(-t / .03)))) * fall(.07, .25)
    snare, hat = draw.normal(size=int(RATE * .18)) * fall(.05, .18) * .6, np.diff(draw.normal(size=int(RATE * .05) + 1)) * fall(.012, .05) * .25
    for n in range(int((seconds - FIRST) / beat)):
        at = FIRST + n * beat
        if style == "band":
            add(at, kick if n % 2 == 0 else snare, .8)
            add(at, hat)
            add(at + beat / 2, hat)
        if n % 4 == 0:
            hold = np.arange(int(RATE * beat * 4)) / RATE
            root = (220, 174.6, 261.6, 196)[n // 4 % 4]
            add(at, sum(np.sin(math.tau * root * m * hold) / m for m in (1, 1.25, 1.5, 2)) * np.minimum(1, hold / .01) * np.exp(-hold / 2.5) * .16)
        elif style == "ballad":
            hold = np.arange(int(RATE * beat)) / RATE
            add(at, np.sin(math.tau * 330 * hold) * np.exp(-hold / .4) * .2)
    sound += draw.normal(size=count) * .004
    return (sound / np.abs(sound).max() * .6).astype(np.float32)


def speech(seconds=20, seed=0):
    """Syllables of uneven length in sentences with pauses."""
    draw, count = np.random.default_rng(seed), int(RATE * seconds)
    sound, at = np.zeros(count), .2
    while at < seconds:
        for _syllable in range(draw.integers(5, 14)):
            length, pitch = draw.uniform(.08, .28), draw.uniform(95, 160)
            i, t = int(at * RATE), np.arange(int(RATE * length)) / RATE
            part = sum(np.sin(math.tau * pitch * k * t) / (1 + abs(pitch * k - draw.uniform(400, 1800)) / 300) for k in range(2, 22)) * np.sin(math.pi * t / length)
            part = part[:max(0, count - i)]
            sound[i:i + len(part)] += part * draw.uniform(.5, 1)
            at += length + draw.uniform(.01, .09)
        at += draw.uniform(.4, 1.3)
    return (sound / np.abs(sound).max() * .5 + draw.normal(size=count) * .001).astype(np.float32)


def pad(seconds=20, gain=.08):
    t = np.arange(int(RATE * seconds)) / RATE
    return (sum(np.sin(math.tau * f * t + f) for f in (220, 277, 330, 440)) * (1 + .2 * np.sin(math.tau * t / 7)) * gain / 4).astype(np.float32)


@unittest.skipIf(np is None, "numpy is not installed")
class Listening(unittest.TestCase):
    def hear(self, sound, block=1024, listener=None, start=0.0, every=None):
        from music_listen import MusicListener
        listener = listener or MusicListener(RATE)
        for i in range(0, len(sound), block):
            part = sound[i:i + block]
            now = start + (i + len(part)) / RATE
            listener.feed(part, now)
            if every is not None:
                every(listener, now)
        return listener

    def test_the_tempo_and_the_place_of_the_beat(self):
        for style, tempos in (("band", (62, 76, 92, 104, 120, 138)), ("ballad", (66, 80, 100, 126))):
            for bpm in tempos:
                with self.subTest(style=style, bpm=bpm):
                    listener = self.hear(song(bpm, style=style, seed=bpm))
                    found = listener.report(20.0)
                    self.assertAlmostEqual(found["bpm"], bpm, delta=bpm * .01)
                    away = ((listener.beat.anchor - FIRST) / (60 / bpm) + .5) % 1 - .5
                    self.assertLess(abs(away * 60 / bpm), .02)
                    self.assertAlmostEqual(((found["next"] - FIRST) / (60 / bpm) + .5) % 1, .5, delta=.05)

    def test_blocks_of_any_size_and_other_rates_say_the_same(self):
        for block in (64, 441, 4096):
            self.assertAlmostEqual(self.hear(song(100, 12), block).report(12)["bpm"], 100, delta=1)

    def test_speech_a_held_chord_noise_and_silence_have_no_beat(self):
        noise = np.random.default_rng(1).normal(size=RATE * 20).astype(np.float32) * .1
        for name, sound in (("chord", pad()), ("noise", noise), ("silence", np.zeros(RATE * 20, np.float32)), *((f"speech {n}", speech(seed=n)) for n in range(4))):
            counted = []
            self.hear(sound, every=lambda l, now: counted.append(l.beat is not None and l.sure > .45))
            self.assertLess(np.mean(counted), .25, name)

    def test_the_count_goes_on_through_a_break_and_then_stops(self):
        listener = self.hear(song(100, 12))
        self.hear(np.zeros(RATE * 2, np.float32), listener=listener, start=12)
        self.assertIsNotNone(listener.report(14)["bpm"])
        self.hear(np.zeros(RATE * 10, np.float32), listener=listener, start=14)
        self.assertEqual((listener.report(24)["bpm"], listener.report(24)["silent"]), (None, True))

    def test_a_new_tempo_is_followed(self):
        listener = self.hear(song(80, 14))
        self.hear(song(124, 16), listener=listener, start=14)
        self.assertAlmostEqual(listener.report(30)["bpm"], 124, delta=1.5)

    def test_a_person_can_tap_the_count(self):
        listener = self.hear(song(80, 14))
        for n in range(4):
            tapped = listener.tap(14 + n * .375)
        self.assertAlmostEqual(tapped, 160, delta=1)
        self.hear(song(80, 14), listener=listener, start=14)
        self.assertAlmostEqual(listener.report(28)["bpm"], 160, delta=3)
        listener.forget_taps()
        self.assertIsNone(listener.tap(100.0))
        for n in range(6):
            self.assertIsNone(listener.tap(200 + n * .05))                      # nobody taps a tempo that fast

    def test_a_typed_tempo_is_looked_for_in_the_sound(self):
        from music_listen import MusicListener
        listener = MusicListener(RATE)
        self.hear(song(150), listener=listener)
        self.assertAlmostEqual(60 / listener.beat.period, 150, delta=1)
        listener.told(75, 20.0)
        self.assertAlmostEqual(60 / listener.beat.period, 75, delta=.01)           # at once
        self.hear(song(150), listener=listener, start=20.0)
        self.assertAlmostEqual(60 / listener.beat.period, 75, delta=1)             # and it stays
        listener.forget_taps()
        self.hear(song(150), listener=listener, start=40.0)
        self.assertAlmostEqual(60 / listener.beat.period, 150, delta=2)

    def test_strength_follows_the_song_not_the_knob(self):
        for gain in (1.0, .1):
            sound = np.concatenate([song(100, 12) * .08, song(100, 12)]) * gain
            listener = self.hear(sound[:RATE * 24])
            loud = listener.strength()
            self.hear(song(100, 6) * .08 * gain, listener=listener, start=24)
            self.assertGreater(loud, .8)
            self.assertLess(listener.strength(), .35)

    def test_damaged_sound_does_no_harm(self):
        listener = self.hear(np.full(RATE, np.nan, np.float32))
        self.hear(np.full(RATE, 1e30, np.float32), listener=listener, start=1)
        self.assertTrue(math.isfinite(listener.level()))
        self.assertIsNone(listener.report(2)["bpm"])

    def test_the_atmosphere(self):
        for name, sound, expected in (("fast and strong", song(128, 30), "Praise"), ("slow", song(70, 30, "ballad"), "Worship"), ("talking", speech(30, 3), "Sermon"),
                                      ("nothing", np.zeros(RATE * 30, np.float32), "Transition")):
            guess = atmosphere.Atmosphere()
            changes = []
            self.hear(sound, 4410, every=lambda l, now: changes.append(guess.hear(l.report(now), now)))
            self.assertEqual(guess.kind, expected, name)
            self.assertLessEqual(len([c for c in changes if c]), 2, name)
            self.assertTrue(guess.reason)


def report(**more):
    return {"bpm": 120.0, "sure": 1.0, "beat": 8, "phase": 0.0, "next": 0, "level": -10, "strength": 1.0, "pauses": 0.0, "voice": .5, "silent": False, "tapped": False, **more}


class Rules(unittest.TestCase):
    def setUp(self):
        self.cues = {(1, n): {} for n in range(5)}
        self.settings = al.check({"scenes": {"Praise": [(1, 0), (1, 1)], "Sermon": [(1, 2)], "Worship": [(9, 9)]}, "least_seconds": 20, "order": [
            {"name": "Welcome", "scene": [1, 3], "kind": "Transition"}, {"name": "Songs", "minutes": 20}],
            "follow": {"on": True, "groups": ["Wash", "Gone"], "depth": .5}}, self.cues, {"Wash"})
        self.auto = al.Automation(self.settings)

    def test_effects_fit_the_tempo_and_never_race(self):
        import types
        for kind, most in (("movement", 1.0), ("colour", 1.2), ("intensity", 1.2)):
            for bpm in (60, 73, 100, 128, 171):
                for rate in (.05, .2, .5, 1, 2.5, 6):
                    found = self.auto.pace(types.SimpleNamespace(kind=kind, rate=rate), bpm)
                    self.assertLessEqual(found, rate * most + 1e-9)
                    self.assertGreater(found, rate * .49)
                    turns = found / (bpm / 60)
                    self.assertAlmostEqual(math.log2(turns), round(math.log2(turns)), places=6)
                    if kind == "intensity":
                        self.assertLessEqual(found, max(rate, al.FASTEST_BLOWS))
        self.assertEqual(self.auto.pace(types.SimpleNamespace(kind="colour", rate=0), 100), 0)

    def test_a_part_may_ask_for_a_kind_of_scene(self):
        self.settings["order"][1]["kind"] = "Praise"
        self.auto.choose("Suggest")
        self.auto.go_to(1)
        self.assertEqual((self.auto.offer[0], self.auto.origin), ((1, 0), "order"))
        self.auto.heard("Sermon", "", 9, (1, 0))
        self.assertEqual(self.auto.offer[0], (1, 2))                             # and then it follows what is heard

    def test_settings_are_checked(self):
        self.assertEqual((self.settings["scenes"]["Worship"], self.settings["follow"]["groups"]), ([], ["Wash"]))
        self.assertNotIn("mode", self.settings)
        self.assertEqual(al.check(self.settings, self.cues, {"Wash"}), self.settings)
        for wrong in (5, {"scenes": {"Party": []}}, {"scenes": {"Praise": [3]}}, {"fade": -1}, {"fade": float("nan")}, {"least_seconds": 1}, {"follow": {"depth": .9}},
                      {"follow": {"shape": "Strobe"}}, {"follow": {"palettes": "Red"}}, {"follow": {"bars": 3}}, {"follow": {"timing": 1}}, {"follow": {"sensitivity": 9}}, {"order": [{"name": ""}]}, {"order": [{"name": "A", "kind": "Party"}]}):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                al.check(wrong, self.cues, set())

    def test_off_does_nothing_and_suggest_only_proposes(self):
        auto = self.auto
        auto.heard("Praise", "loud", 0, None)
        self.assertIsNone(auto.offer)
        auto.choose("Suggest")
        auto.heard("Praise", "loud", 0, None)
        self.assertEqual(auto.offer[0], (1, 0))
        self.assertIsNone(auto.due(100))
        self.assertEqual((auto.accept(), auto.offer), ((1, 0), None))

    def test_automatic_waits_for_people_blackout_fades_and_time(self):
        auto = self.auto
        auto.choose("Automatic")
        auto.heard("Praise", "loud", 0, None)
        self.assertIsNone(auto.due(0, blackout=True))
        self.assertIsNone(auto.due(0, fading=True))
        self.assertEqual(auto.due(0), (1, 0))
        auto.took((1, 0), 0, True)
        auto.heard("Praise", "loud", 5, (1, 0))
        self.assertIsNone(auto.offer)                                            # a scene of this atmosphere is on already
        auto.heard("Sermon", "voice", 5, (1, 0))
        self.assertIsNone(auto.due(10))
        self.assertEqual(auto.due(20), (1, 2))
        auto.touched(21, "GO was pressed")
        self.assertIsNone(auto.offer)
        auto.heard("Sermon", "voice", 22, (1, 0))
        self.assertIsNone(auto.due(40))
        self.assertIn("GO was pressed", auto.held(40))
        self.assertEqual(auto.due(21 + al.HANDS_OFF), (1, 2))
        auto.touched(60)
        auto.give_back()
        self.assertEqual(auto.held(61), "")
        self.assertIsNone(self.auto.due(62, active=(1, 2)))

    def test_scenes_take_turns_and_unticked_ones_are_never_used(self):
        auto, seen = self.auto, []
        auto.choose("Suggest")
        for n in range(4):
            auto.heard("Praise", "", n, (1, 2))
            seen.append(auto.accept())
        self.assertEqual(seen, [(1, 0), (1, 1), (1, 0), (1, 1)])
        auto.heard("Worship", "", 9, None)
        auto.heard("Prayer", "", 9, None)
        self.assertIsNone(auto.offer)

    def test_the_order_of_service_comes_before_what_is_heard(self):
        auto = self.auto
        auto.choose("Automatic")
        auto.go_to(0)
        self.assertEqual(auto.due(0), (1, 3))
        auto.took((1, 3), 0, True)
        auto.heard("Praise", "loud", 30, (1, 3))
        self.assertIsNone(auto.offer)
        auto.go_to(1)
        self.assertIsNone(auto.offer)
        auto.heard("Praise", "loud", 40, (1, 3))
        self.assertEqual(auto.due(40), (1, 0))

    def test_the_music_only_takes_light_away_and_never_flashes_fast(self):
        auto = self.auto
        self.assertEqual(auto.share(report(), 0), 1.0)                           # Off
        auto.choose("Suggest")
        for shape in al.SHAPES:
            for every in al.EVERY:
                self.settings["follow"].update(shape=shape, every=every)
                for bpm in (55.0, 120.0, 190.0):
                    line = [auto.share(report(bpm=bpm, beat=int(n // 50), phase=n % 50 / 50), 0) for n in range(800)]
                    self.assertLessEqual(max(line), 1.0)
                    self.assertGreaterEqual(min(line), 1 - al.DEEPEST)
                    self.assertAlmostEqual(line[0], 1.0, delta=.02)
                    seconds = 16 * 60 / bpm
                    middle = (max(line) + min(line)) / 2
                    ups = sum(a < middle <= b for a, b in zip(line, line[1:]))
                    self.assertLessEqual(ups / seconds, al.FASTEST_BLOWS + .1, (shape, every, bpm))
        self.assertEqual({auto.share(h, 0, blackout=b) for h, b in ((None, False), (report(), True), (report(beat=None, bpm=None), False), (report(sure=.2, phase=.5), False))}, {1.0})
        auto.touched(0)
        self.assertEqual(auto.share(report(phase=.5), 1), 1.0)


if __name__ == "__main__":
    unittest.main()
