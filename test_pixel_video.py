"""Videos on the pixel map. The videos are made here: a moving GIF, and a small MOV file written by hand."""
import io
import json
import os
import struct
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import measure_capacity as mc
import pixel_looks
import pixel_video as pv
from enterprise_pool import EnterprisePatch

try:
    import numpy as np
    from PIL import Image
except ImportError:
    np = None
COLOURS = ((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255))


def picture(left, right=None, size=(160, 90)):
    image = Image.new("RGB", size, left)
    if right is not None:
        image.paste(right, (size[0] // 2, 0, size[0], size[1]))
    return image


def movie(path, pictures, seconds, turned=False):
    """A QuickTime file with one JPEG for each picture."""
    data = []
    for image in pictures:
        out = io.BytesIO()
        image.save(out, "JPEG", quality=95, subsampling=0)
        data.append(out.getvalue())
    w, h = pictures[0].size
    scale, each, count = 600, round(600 * seconds), len(data)

    def atom(kind, *parts):
        body = b"".join(parts)
        return struct.pack(">I4s", len(body) + 8, kind) + body
    matrix = struct.pack(">9i", *((0, 1 << 16, 0, -(1 << 16), 0, 0, h << 16, 0, 1 << 30) if turned else (1 << 16, 0, 0, 0, 1 << 16, 0, 0, 0, 1 << 30)))
    kept = atom(b"ftyp", b"qt  ", struct.pack(">I", 0), b"qt  ")
    media = atom(b"mdat", *data)
    places, at = [], len(kept) + 8
    for item in data:
        places.append(at)
        at += len(item)
    entry = atom(b"jpeg", bytes(6), struct.pack(">HHH4sIIHHIIIH32shh", 1, 0, 0, b"appl", 0, 512, w, h, 72 << 16, 72 << 16, 0, 1, bytes(32), 24, -1))
    table = atom(b"stbl", atom(b"stsd", struct.pack(">II", 0, 1), entry), atom(b"stts", struct.pack(">IIII", 0, 1, count, each)),
                 atom(b"stsc", struct.pack(">IIIII", 0, 1, 1, 1, 1)), atom(b"stsz", struct.pack(">III", 0, 0, count), *(struct.pack(">I", len(d)) for d in data)),
                 atom(b"stco", struct.pack(">II", 0, count), *(struct.pack(">I", p) for p in places)))
    handler = lambda kind, sub: atom(b"hdlr", struct.pack(">I4s4s12s", 0, kind, sub, bytes(12)), b"\0")
    info = atom(b"minf", atom(b"vmhd", struct.pack(">IHHHH", 1, 0, 0, 0, 0)), handler(b"dhlr", b"alis"),
                atom(b"dinf", atom(b"dref", struct.pack(">II", 0, 1), atom(b"alis", struct.pack(">I", 1)))), table)
    whole = each * count
    track = atom(b"trak", atom(b"tkhd", struct.pack(">IIIIII", 15, 0, 0, 1, 0, whole), bytes(8), struct.pack(">HHHH", 0, 0, 0, 0), matrix, struct.pack(">II", w << 16, h << 16)),
                 atom(b"mdia", atom(b"mdhd", struct.pack(">IIIIIHH", 0, 0, 0, scale, whole, 0, 0)), handler(b"mhlr", b"vide"), info))
    header = atom(b"mvhd", struct.pack(">IIIIIIH", 0, 0, 0, scale, whole, 1 << 16, 256), bytes(10), struct.pack(">9i", 1 << 16, 0, 0, 0, 1 << 16, 0, 0, 0, 1 << 30), bytes(24), struct.pack(">I", 2))
    Path(path).write_bytes(kept + media + atom(b"moov", header, track))


@unittest.skipIf(np is None, "numpy and Pillow are not installed")
class Videos(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name)
        env = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.folder / "settings"), "LOCALAPPDATA": str(self.folder / "settings")})
        env.start()
        self.addCleanup(env.stop)

    def gif(self, name="four.gif", each=200):
        path = self.folder / name
        frames = [picture(colour) for colour in COLOURS]
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=each, loop=0)
        return str(path)

    def close_to(self, rows, colour, most=12):
        self.assertLess(np.abs(rows.astype(int) - colour).max(), most)

    def test_a_moving_picture_plays_at_its_own_pace(self):
        goal, news = self.folder / "x.frames", []
        self.assertEqual(pv.prepare(self.gif(), goal, news.append), "")
        video = pv.Video(goal)
        self.assertEqual((video.count, video.rate, video.seconds), (20, 25, .8))
        for number, colour in enumerate(COLOURS):
            for part in (.02, .23):
                self.close_to(video.frame(number / 4 + part), colour)
        self.assertEqual((video.frame(1).tolist(), video.frame(5).shape), (video.frame(.99).tolist(), (pv.HIGH, pv.WIDE, 3)))
        self.assertTrue(news)
        self.assertEqual([p.name for p in self.folder.iterdir() if p.suffix == ".part"], [])

    @unittest.skipUnless(sys.platform == "darwin", "macOS reads these files")
    def test_a_mov_file_read_by_macos(self):
        try:
            import objc, Quartz                                                   # noqa: F401, E401
        except ImportError:
            self.skipTest("PyObjC is not installed")
        path, goal = self.folder / "a.mov", self.folder / "x.frames"
        movie(path, [picture(colour, (0, 0, 0)) for colour in COLOURS], .5)
        self.assertEqual(pv.prepare(str(path), goal), "")
        video = pv.Video(goal)
        self.assertEqual(video.count, 50)
        for number, colour in enumerate(COLOURS):
            rows = video.frame(number / 4 + .1)
            self.close_to(rows[:, :40], colour, 20)
            self.close_to(rows[:, 56:], (0, 0, 0), 20)
        movie(path, [picture(colour, (0, 0, 0)) for colour in COLOURS], .5, turned=True)       # filmed upright: left becomes the top
        pv.prepare(str(path), goal)
        rows = pv.Video(goal).frame(.1)
        self.close_to(rows[:20], COLOURS[0], 20)
        self.close_to(rows[34:], (0, 0, 0), 20)

    def test_what_cannot_be_read_is_said_and_leaves_nothing_behind(self):
        still, goal = self.folder / "still.png", self.folder / "x.frames"
        picture((1, 2, 3)).save(still)
        broken = self.folder / "broken.mp4"
        broken.write_bytes(b"not a video" * 1000)
        torn = self.folder / "torn.gif"
        torn.write_bytes(Path(self.gif()).read_bytes()[:200])
        for path in (still, broken, torn):
            with self.subTest(path=path.name), self.assertRaises(Exception):
                pv.prepare(str(path), goal)
            self.assertFalse(goal.exists() or goal.with_suffix(".part").exists())
        for wrong in ("", "a.txt", 5, "x\n.mov", "a" * 2000 + ".mov"):
            self.assertRaises(ValueError, pv.check_path, wrong)
        for wrong in ("", "../../../../etc/passwd12", "ABCDEF0123456789ABCDEF01", None):
            self.assertRaises(ValueError, pv.check_key, wrong)
        goal.write_bytes(b"PULSEVID1\0" + bytes(100))
        self.assertRaises(ValueError, pv.Video, goal)
        with mock.patch.object(pv.shutil, "disk_usage", return_value=types.SimpleNamespace(free=10)), self.assertRaisesRegex(ValueError, "disk"):
            pv.prepare(self.gif(), self.folder / "y.frames")

    def test_a_long_one_ends_after_the_limit(self):
        with mock.patch.object(pv, "LONGEST", 1):
            words = pv.prepare(self.gif(each=1000), self.folder / "x.frames")
        self.assertIn("Only the first", words)
        self.assertEqual(pv.Video(self.folder / "x.frames").count, 25)

    def finish(self, helper):
        end = time.monotonic() + 30
        while helper.look() == "working":
            self.assertLess(time.monotonic(), end)
            time.sleep(.02)
        return helper.state

    def test_the_helper_program(self):
        helper = pv.Preparing(self.gif())
        self.assertEqual((self.finish(helper), helper.words), ("done", ""))
        self.assertEqual([p.suffix for p in pv.folder().iterdir()], [".frames"])
        again = pv.Preparing(self.gif())                                          # written anew: another time, another copy
        self.finish(again)
        self.assertEqual(pv.Preparing(again.path).state, "done")                  # and unchanged: ready at once
        broken = self.folder / "broken.gif"
        broken.write_bytes(b"GIF89a")
        helper = pv.Preparing(str(broken))
        self.assertEqual(self.finish(helper), "failed")
        self.assertTrue(helper.words)
        crash = pv.Preparing(self.gif("c.gif"), [sys.executable, "-c", "import os; os.abort()"])
        self.assertEqual((self.finish(crash), "damaged" in crash.words), ("failed", True))
        slow = pv.Preparing(self.gif("d.gif"), [sys.executable, "-c", "import time; time.sleep(60)"])
        slow.stop()
        self.assertIsNotNone(slow.process.poll())
        self.assertEqual({p.suffix for p in pv.folder().iterdir()}, {".frames"})

    def test_a_look_with_a_video_on_the_lights(self):
        path = self.gif()
        helper = pv.Preparing(path)
        self.finish(helper)
        patch, now = EnterprisePatch(), [100.0]
        mc.build(patch, 40)
        app = types.SimpleNamespace(patch=patch, positions={}, energy=types.SimpleNamespace(get=lambda: 0.0), pixel_layer=None, pixel_player=None, pixel_looks={"looks": [], "cues": {}})
        look = pixel_looks.check({"name": "Film", "effect": "Video", "video": path, "prepared": helper.key, "speed": 1, "layout": "rows"}, patch.fixtures)
        self.assertEqual(json.loads(json.dumps(look)), look)
        player = pixel_looks.Player(app, look, lambda: now[0])
        light = next(n for n in player.map.names if n.startswith("PAR"))
        seen = []
        for _step in range(5):
            seen.append([player.layer()[light][c] for c in ("Red", "Green", "Blue")])
            now[0] += .2
        for found, colour in zip(seen, (*COLOURS, COLOURS[0])):                   # after 0.8 s from the beginning
            self.assertLess(max(abs(a - b) for a, b in zip(found, colour)), 12, seen)
        app.pixel_looks = {"looks": [look], "cues": {"1:0": "Film"}}
        os.unlink(pv.ready(helper.key))                                           # another computer: not prepared there
        pixel_looks.cue_started(app, (1, 0), 0)
        self.assertIsNone(app.pixel_player)
        self.assertIsNone(app.pixel_layer)


if __name__ == "__main__":
    unittest.main()
