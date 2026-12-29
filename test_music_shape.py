"""Speech or music, build-ups and peaks, and songs from a file. All sound is made here."""
import json
import os
import sys
import tempfile
import unittest
import wave

import numpy as np

import music_shape
import song_file
from test_music_automation import RATE, pad, report, song, speech


def growing(seconds=40):
    """Soft for a while, then ever stronger, then full."""
    sound = song(120, seconds)
    t = np.arange(len(sound)) / RATE
    return (sound * np.interp(t, (0, 14, 26, 40), (.05, .05, 1, 1))).astype(np.float32)


def write(path, sound, width=2, channels=1):
    with wave.open(path, "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(width)
        out.setframerate(RATE)
        whole = np.repeat((np.clip(sound, -1, 1) * (2 ** (8 * width - 1) - 1)).astype(np.int64), channels)
        if width == 1:
            data = (whole + 128).astype(np.uint8).tobytes()
        else:
            data = whole.astype("<i8").view(np.uint8).reshape(-1, 8)[:, :width].tobytes()
        out.writeframes(data)


class Shapes(unittest.TestCase):
    def hear(self, sound):
        from music_listen import MusicListener
        listener, shape, found = MusicListener(RATE), music_shape.Shape(), []
        for i in range(0, len(sound), 4410):
            now = (i + 4410) / RATE
            listener.feed(sound[i:i + 4410], now)
            found += [(round(now, 1), what) for what in shape.hear(listener.report(now), now)]
        return shape, found, listener

    def test_what_it_is(self):
        for name, sound, kind in (("a band", song(120, 20), "Music"), ("a pad without a beat", pad(20), "Music"), ("talking", speech(30, 3), "Speech"), ("nothing", np.zeros(RATE * 10, np.float32), "Silence")):
            shape, found, _ = self.hear(sound)
            self.assertEqual(shape.kind, kind, name)
            self.assertGreater(shape.sure, .3, name)

    def test_a_build_up_and_then_its_peak(self):
        shape, found, _ = self.hear(growing())
        names = [what for _at, what in found]
        self.assertEqual([n for n in names if n in ("Build-up", "Peak")], ["Build-up", "Peak"], found)
        at = {what: when for when, what in found}
        self.assertTrue(14 < at["Build-up"] < 28 and at["Build-up"] < at["Peak"] < 40, found)

    def test_an_even_song_has_neither(self):
        starts = song(120, 40)
        starts[:RATE * 20] *= .05                            # the band comes in all at once
        for sound in (song(120, 40), song(72, 40, "ballad"), speech(40, 1), starts):
            names = [what for _at, what in self.hear(sound)[1]]
            self.assertFalse({"Build-up", "Peak"} & set(names), names)

    def test_bass_middle_and_high(self):
        t = np.arange(RATE * 2) / RATE
        for tone, part in ((80, "bass"), (800, "middle"), (6000, "high")):
            heard = self.hear((.3 * np.sin(2 * np.pi * tone * t)).astype(np.float32))[2].report(2.0)
            self.assertGreater(heard[part], .9)
            self.assertAlmostEqual(heard["bass"] + heard["middle"] + heard["high"], 1, places=2)
        heard = self.hear(np.zeros(RATE, np.float32))[2].report(1.0)
        self.assertEqual((heard["bass"], heard["middle"], heard["high"]), (0, 0, 0))

    def test_a_gap_in_the_input_is_no_build_up_and_memory_has_an_end(self):
        shape = music_shape.Shape()
        for n in range(60):
            shape.hear(report(level=-40), n * .25)
        self.assertEqual(shape.hear(report(level=-5), 100.0), [])
        for n in range(200000):
            shape.hear(report(silent=n // 100 % 2 == 0, level=-n % 40), 200 + n * .25)
        self.assertLessEqual(len(shape.history), music_shape.MOST)
        self.assertLessEqual(len(shape._past), 60)


class Files(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "Song.wav")

    def test_a_song_of_every_width(self):
        for width, channels in ((1, 1), (2, 2), (3, 1), (4, 2)):
            write(self.path, song(100, 16), width, channels)
            found = song_file.analyse(self.path)
            self.assertEqual((found["bpm"], found["seconds"]), (100, 16.0), width)
            self.assertGreater(found["kinds"]["Music"], .9)
        json.dumps(found)

    def test_what_is_no_song(self):
        for data in (b"", b"RIFF", b"words" * 100):
            with open(self.path, "wb") as out:
                out.write(data)
            with self.assertRaises(ValueError):
                song_file.analyse(self.path)
        with self.assertRaises(ValueError):
            song_file.analyse(self.path + "gone")
        write(self.path, song(100, 8))
        with open(self.path, "r+b") as out:
            out.truncate(RATE)                              # half a second is there
        self.assertLess(song_file.analyse(self.path)["seconds"], 1)

    def test_too_long_is_refused_before_it_is_read_and_it_can_be_stopped(self):
        write(self.path, song(100, 8))
        longest, song_file.LONGEST = song_file.LONGEST, 5
        self.addCleanup(setattr, song_file, "LONGEST", longest)
        with self.assertRaises(ValueError):
            song_file.analyse(self.path)
        song_file.LONGEST = longest
        self.assertIsNone(song_file.analyse(self.path, stop=lambda: True))

    @unittest.skipUnless(sys.platform == "darwin", "the Mac's own converter")
    def test_other_kinds_on_a_mac(self):
        import glob
        import subprocess
        write(self.path, song(100, 16))
        other = self.path[:-4] + ".m4a"
        subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", self.path, other], check=True, capture_output=True)
        before = set(glob.glob(os.path.join(tempfile.gettempdir(), "pulse-song-*")))
        self.assertAlmostEqual(song_file.analyse(other)["bpm"], 100, delta=1)
        self.assertEqual(set(glob.glob(os.path.join(tempfile.gettempdir(), "pulse-song-*"))), before)


if __name__ == "__main__":
    unittest.main()
