"""Videos for the pixel map. A video is prepared once, by a helper program of its own: 25 small pictures a second in one file, which
then plays from the disk like a table of colours. Nothing is decoded during a show, and a damaged file can only stop the helper.

Who reads the video (nothing is installed for it):
  moving pictures (GIF, WebP, APNG)   Pillow, on every computer;
  MOV, MP4, M4V                       macOS itself (AVFoundation);
  everything else, and other systems  the program "ffmpeg", if the computer has it.
The sound is not used. The original is only read, never changed. The prepared copies are in the settings folder, under "videos"."""
import hashlib
import json
import mmap
import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

try:
    import numpy as np
except ImportError:
    np = None

WIDE, HIGH, RATE = 96, 54, 25
FRAME = WIDE * HIGH * 3
LONGEST = 600                                               # seconds; what comes after is left out, and said
MAGIC, HEAD = b"PULSEVID1\0", struct.Struct("<10sHHHI")
MOVING, MOVIES = (".gif", ".webp", ".png", ".apng"), (".mov", ".mp4", ".m4v")
OTHERS = (".avi", ".mkv", ".webm", ".mpg", ".mpeg", ".wmv")
FREE_MB = 1024                                              # that much of the disk stays free


def folder():
    from operator_preferences import preferences_path
    return preferences_path().parent / "videos"


def check_path(path):
    if not isinstance(path, str) or not 1 <= len(path) <= 1024 or not path.isprintable() or not path.lower().endswith(MOVING + MOVIES + OTHERS):
        raise ValueError("Not a video Pulse knows")
    return path


def check_key(key):
    if not isinstance(key, str) or len(key) != 24 or set(key) - set("0123456789abcdef"):
        raise ValueError("Unknown prepared video")
    return key


def key_of(path):
    """One name for this content at this place: a changed file is prepared again."""
    facts = os.stat(path)
    return hashlib.sha256(f"{Path(path).resolve()}|{facts.st_size}|{facts.st_mtime_ns}|{WIDE}x{HIGH}@{RATE}".encode()).hexdigest()[:24]


def ready(key):
    return folder() / f"{key}.frames"


# ----- playing -----
class Video:
    """A prepared video. ``frame`` gives a table (rows, columns, red-green-blue) without copying anything."""

    def __init__(self, path):
        if np is None:
            raise ValueError("Videos need numpy, which is not installed")
        with open(path, "rb") as file:
            magic, wide, high, self.rate, self.count = HEAD.unpack(file.read(HEAD.size))
            if (magic, wide, high) != (MAGIC, WIDE, HIGH) or not self.count or os.fstat(file.fileno()).st_size != HEAD.size + self.count * FRAME:
                raise ValueError("The prepared video is damaged. Choose the video again")
            self.data = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)
        self.seconds = self.count / self.rate

    def frame(self, at):
        """``at``: 0 to 1 through the video."""
        number = min(self.count - 1, max(0, int(at * self.count)))
        return np.frombuffer(self.data, np.uint8, FRAME, HEAD.size + number * FRAME).reshape(HIGH, WIDE, 3)


def open_key(key):
    try:
        return Video(ready(check_key(key)))
    except FileNotFoundError:
        raise ValueError("This video is not prepared on this computer yet") from None
    except (OSError, struct.error) as error:
        raise ValueError(f"The prepared video cannot be read: {error}") from error


# ----- preparing: in the helper program -----
class Writer:
    """Takes pictures with their times and writes 25 a second, each held until the next one."""

    def __init__(self, path):
        self.file, self.count, self.last = open(path, "wb"), 0, None
        self.file.write(bytes(HEAD.size))

    def add(self, seconds, rows):
        """False when it is long enough."""
        self.fill(seconds)
        self.last = np.ascontiguousarray(rows, np.uint8).tobytes()
        assert len(self.last) == FRAME
        return self.count < LONGEST * RATE

    def fill(self, seconds):
        """The picture that was there stands until then."""
        due = min(LONGEST * RATE, round(seconds * RATE))
        while self.last is not None and self.count < due:
            self.file.write(self.last)
            self.count += 1

    def end(self, seconds):
        self.fill(max(seconds, (self.count + 1) / RATE))
        self.file.seek(0)
        self.file.write(HEAD.pack(MAGIC, WIDE, HIGH, RATE, self.count))
        self.file.close()
        if not self.count:
            raise ValueError("There is no picture in this file")


def small(image):
    return np.asarray(image.convert("RGB").resize((WIDE, HIGH)))


def read_moving(path, writer, tell):
    from PIL import Image
    with Image.open(path) as image:
        count = getattr(image, "n_frames", 1)
        if count < 2:
            raise ValueError("This picture does not move. Choose Picture… for it")
        at = 0.0
        for number in range(count):
            image.seek(number)
            if not writer.add(at, small(image)):
                return "", at
            at += max(20, image.info.get("duration") or 100) / 1000
            tell(number / count)
    return "", at


def read_macos(path, writer, tell):
    import objc
    import Quartz
    from Foundation import NSURL, NSAutoreleasePool, NSBundle
    objc.loadBundle("AVFoundation", {}, bundle_path="/System/Library/Frameworks/AVFoundation.framework", scan_classes=False)
    core = {}
    objc.loadBundleFunctions(NSBundle.bundleWithPath_("/System/Library/Frameworks/CoreMedia.framework"), core, [
        ("CMSampleBufferGetTypeID", b"Q"), ("CMSampleBufferGetImageBuffer", b"^{__CVBuffer=}^{opaqueCMSampleBuffer=}"),
        ("CMSampleBufferGetPresentationTimeStamp", b"{?=qiIq}^{opaqueCMSampleBuffer=}")])
    # Without this Python takes a sample for a bare address and never gives it back: after some thousands the decoder stops.
    objc.registerCFSignature("CMSampleBufferRef", b"^{opaqueCMSampleBuffer=}", core["CMSampleBufferGetTypeID"]())
    objc.registerMetaDataForSelector(b"AVAssetReaderOutput", b"copyNextSampleBuffer", {"retval": {"already_cfretained": True}})
    make = objc.lookUpClass
    asset = make("AVURLAsset").URLAssetWithURL_options_(NSURL.fileURLWithPath_(path), None)
    tracks = asset.tracksWithMediaType_("vide")
    if not tracks:
        raise ValueError("macOS finds no picture in this file")
    if asset.hasProtectedContent():
        raise ValueError("This video is copy-protected")
    track, length = tracks[0], asset.duration()
    whole = length[0] / length[1] if length[1] else 0.0
    a, b = (round(v) for v in track.preferredTransform()[:2])                 # a phone held upright: the pictures lie on their side in the file
    turn = {(1, 0): 0, (0, 1): -1, (0, -1): 1, (-1, 0): 2}.get((a, b), 0)
    wide, high = (HIGH, WIDE) if turn in (1, -1) else (WIDE, HIGH)
    reader = make("AVAssetReader").assetReaderWithAsset_error_(asset, None)
    reader = reader[0] if isinstance(reader, tuple) else reader
    if reader is None:
        raise ValueError("macOS cannot open this video")
    out = make("AVAssetReaderTrackOutput").assetReaderTrackOutputWithTrack_outputSettings_(track, {"PixelFormatType": 1111970369, "Width": wide, "Height": high})
    out.setAlwaysCopiesSampleData_(False)
    reader.addOutput_(out)
    if not reader.startReading():
        raise ValueError("macOS cannot read this kind of video")
    at, first, number, more = 0.0, None, 0, True
    while more:
        pool = NSAutoreleasePool.alloc().init()
        sample = out.copyNextSampleBuffer()
        if sample is None:
            break
        picture, stamp = core["CMSampleBufferGetImageBuffer"](sample), core["CMSampleBufferGetPresentationTimeStamp"](sample)
        if picture is not None and stamp[1]:
            first = stamp[0] / stamp[1] if first is None else first
            at = stamp[0] / stamp[1] - first
            if writer.last is None or round(at * RATE) > writer.count:        # of 60 or 240 a second only those that are kept
                Quartz.CVPixelBufferLockBaseAddress(picture, 1)
                row = Quartz.CVPixelBufferGetBytesPerRow(picture)
                rows = np.frombuffer(bytes(Quartz.CVPixelBufferGetBaseAddress(picture).as_buffer(row * high)), np.uint8).reshape(high, row)[:, :wide * 4]
                Quartz.CVPixelBufferUnlockBaseAddress(picture, 1)
                more = writer.add(at, np.rot90(rows.reshape(high, wide, 4)[:, :, 2::-1], turn))
            number += 1
            if number % 50 == 0 and whole:
                tell(at / min(whole, LONGEST))
        del sample, picture, pool
    if reader.status() == 3:                                                  # it broke off
        if at < 1:
            raise ValueError("macOS cannot decode this video. It may be damaged")
        return f"Only the first {int(at)} s could be read; the file may be damaged there.", at
    return "", max(at, min(whole, LONGEST))


def read_ffmpeg(path, writer, tell):
    program = shutil.which("ffmpeg")
    if program is None:
        raise ValueError("This computer has no reader for this kind of video. On a Mac use MOV or MP4; elsewhere install ffmpeg, or use an animated GIF")
    # "file:" and the list of protocols: a playlist inside a file must not send ffmpeg to the network.
    process = subprocess.Popen([program, "-v", "error", "-nostdin", "-protocol_whitelist", "file", "-i", "file:" + path, "-t", str(LONGEST + 1), "-an", "-sn",
                                "-vf", f"fps={RATE},scale={WIDE}:{HIGH}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    number = 0
    try:
        while len(data := process.stdout.read(FRAME)) == FRAME:
            if not writer.add(number / RATE, np.frombuffer(data, np.uint8).reshape(HIGH, WIDE, 3)):
                break
            number += 1
            if number % 50 == 0:
                tell(0.0)
    finally:
        process.kill()
        process.wait()
    if not number:
        raise ValueError("ffmpeg cannot read this video")
    return "", number / RATE


def reader_for(path):
    kind = path.lower()
    return read_moving if kind.endswith(MOVING) else read_macos if sys.platform == "darwin" and kind.endswith(MOVIES) else read_ffmpeg


def prepare(path, goal, tell=lambda share: None):
    """Write the prepared copy; returns words to say, usually none. The copy takes its name only when it is whole."""
    check_path(path)
    goal = Path(goal)
    goal.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(goal.parent).free < (FREE_MB + LONGEST * RATE * FRAME / 2 ** 20) * 2 ** 20:
        raise ValueError("The disk is nearly full")
    part = goal.with_suffix(".part")
    writer = Writer(part)
    try:
        words, seconds = reader_for(path)(path, writer, tell)
        writer.end(seconds)
        os.replace(part, goal)
    finally:
        writer.file.close()
        part.unlink(missing_ok=True)
    if writer.count >= LONGEST * RATE:
        words = f"{words} Only the first {LONGEST // 60} minutes are used.".strip()
    return words


def main(job):
    """The helper: ``job`` names a file with {"path", "goal", "news"}."""
    with open(job, encoding="utf-8") as file:
        job = json.load(file)

    def tell(**news):
        temp = job["news"] + ".new"
        with open(temp, "w", encoding="utf-8") as file:
            json.dump(news, file)
        os.replace(temp, job["news"])
    if hasattr(os, "nice"):
        os.nice(10)                                         # the lights come first
    try:
        tell(done=True, words=prepare(job["path"], job["goal"], lambda share: tell(share=round(min(.99, share), 2))))
    except MemoryError:
        tell(error="There is not enough memory for this video")
        return 1
    except Exception as error:                              # whatever a file does to a decoder, it is told, not shown as a crash
        tell(error=str(error) or type(error).__name__)
        return 1
    return 0


# ----- preparing: seen from the console -----
class Preparing:
    """One helper at work. ``look`` never waits."""

    def __init__(self, path, command=None):
        self.path, self.key = check_path(path), key_of(path)
        self.words, self.share, self.state = "", 0.0, "working"
        self.process = None
        if ready(self.key).exists():
            self.state = "done"
            return
        folder().mkdir(parents=True, exist_ok=True)
        base = folder() / self.key
        self.job, self.news = base.with_suffix(".job"), base.with_suffix(".news")
        self.news.unlink(missing_ok=True)
        self.job.write_text(json.dumps({"path": str(Path(path).resolve()), "goal": str(ready(self.key)), "news": str(self.news)}), encoding="utf-8")
        if command is None:
            command = [sys.executable, "--video-worker"] if getattr(sys, "frozen", False) else [sys.executable, str(Path(__file__).resolve())]
        # Without close_fds=False macOS copies the program's memory map first (fork), and no DMX frame goes out meanwhile.
        self.process = subprocess.Popen([*command, str(self.job)], close_fds=sys.platform == "win32", stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
        self.began = time.monotonic()

    def look(self):
        """"working", "done" or "failed"."""
        if self.state != "working":
            return self.state
        ended = self.process.poll() is not None
        try:
            news = json.loads(self.news.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            news = {}
        self.share = news.get("share", self.share)
        if ended:
            self.words = news.get("words") or news.get("error") or ""
            self.state = "done" if news.get("done") and ready(self.key).exists() else "failed"
            if self.state == "failed" and "error" not in news:
                self.words = "The reader stopped at this file. It may be damaged"
            self._tidy()
        return self.state

    def _tidy(self):
        for path in (self.job, self.news):
            path.unlink(missing_ok=True)

    def stop(self):
        if self.state == "working":
            self.process.terminate()
            try:
                self.process.wait(3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            ready(self.key).with_suffix(".part").unlink(missing_ok=True)
            self._tidy()
            self.state, self.words = "failed", "Stopped"


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
