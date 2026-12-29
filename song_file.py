"""Listens to a song in a file on this computer, faster than it plays: tempo over time, speech or music, build-ups and peaks.

    python song_file.py SONG [--json OUT]

WAV is read directly. On a Mac the system's own converter (afconvert) opens MP3, M4A and AIFF into a temporary WAV that is deleted again; elsewhere
save the song as WAV. Nothing is sent anywhere, nothing but the measured figures is kept, and no light is touched. The same listening code
as for the sound input is used, so this also shows how well it does with a real song before anybody relies on it."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave

LONGEST = 30 * 60                                           # seconds of one file
BLOCK = 1024
OTHERS = (".mp3", ".m4a", ".aac", ".aif", ".aiff", ".flac", ".caf")


def blocks(path):
    """(rate, generator of mono blocks from -1 to 1). ValueError for what is no usable WAV."""
    import numpy as np
    try:
        source = wave.open(path, "rb")
    except (wave.Error, EOFError, OSError) as exc:
        raise ValueError(f"This file cannot be read as WAV: {exc}") from None
    channels, width, rate, count = source.getnchannels(), source.getsampwidth(), source.getframerate(), source.getnframes()
    if width not in (1, 2, 3, 4) or not 8000 <= rate <= 384000 or not 1 <= channels <= 64 or not count:
        source.close()
        raise ValueError("This kind of WAV is not supported")
    if count / rate > LONGEST:
        source.close()
        raise ValueError(f"The file is longer than {LONGEST // 60} minutes")

    def read():
        with source:
            while raw := source.readframes(BLOCK):
                raw = raw[:len(raw) - len(raw) % (width * channels)]
                if not raw:
                    return                                  # a file that was cut off
                if width == 1:
                    values = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128) / 128
                elif width == 3:
                    parts = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
                    values = ((parts[:, 0] << 8 | parts[:, 1] << 16 | parts[:, 2] << 24) >> 8).astype(np.float32) / 2 ** 23
                else:
                    values = np.frombuffer(raw, f"<i{width}").astype(np.float32) / 2 ** (8 * width - 1)
                yield values.reshape(-1, channels).mean(1)
    return rate, read()


def listen(path, stop=lambda: False):
    """{"seconds", "bpm", "tempos", "moments", "kinds"}. ``stop`` is asked often; when it says True the answer is None."""
    from collections import Counter
    from music_listen import MusicListener
    from music_shape import Shape
    rate, parts = blocks(path)
    listener, shape, done, asked = MusicListener(rate), Shape(), 0, 0.0
    kinds, counted, tempos, moments = Counter(), Counter(), [], []
    for part in parts:
        if stop():
            parts.close()
            return None
        done += len(part)
        now = done / rate
        listener.feed(part, now)
        if now - asked < .25:
            continue
        asked = now
        heard = listener.report(now)
        moments += [{"at": round(now, 1), "what": what} for what in shape.hear(heard, now)]
        if shape.kind:
            kinds[shape.kind] += 1
        if heard["bpm"] and heard["sure"] >= .4:
            bpm = round(heard["bpm"])
            counted[bpm] += 1
            if not tempos or abs(tempos[-1]["bpm"] - bpm) > 3:
                tempos.append({"at": round(now, 1), "bpm": bpm})
    total = sum(kinds.values()) or 1
    return {"seconds": round(done / rate, 1), "bpm": counted.most_common(1)[0][0] if counted else None, "tempos": tempos, "moments": moments,
            "kinds": {kind: round(n / total, 2) for kind, n in kinds.most_common()}}


def analyse(path, stop=lambda: False):
    """As ``listen``, for every kind of file this computer can open."""
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise ValueError("There is no such file")
    ending = os.path.splitext(path)[1].lower()
    if ending in (".wav", ".wave"):
        return listen(path, stop)
    tool = shutil.which("afconvert") if sys.platform == "darwin" else None
    if ending not in OTHERS or tool is None:
        raise ValueError("Please save the song as a WAV file first")
    folder = tempfile.mkdtemp(prefix="pulse-song-")
    try:
        ready = os.path.join(folder, "song.wav")
        try:
            subprocess.run([tool, "-f", "WAVE", "-d", "LEI16@44100", "-c", "1", path, ready], check=True, capture_output=True, timeout=300)
        except (subprocess.SubprocessError, OSError):
            raise ValueError("This Mac could not open the song") from None
        return listen(ready, stop)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description="Tempo, build-ups and peaks of a song on this computer")
    parser.add_argument("song")
    parser.add_argument("--json")
    args = parser.parse_args()
    try:
        found = analyse(args.song)
    except ValueError as exc:
        print(exc)
        return 1
    print(f"{found['seconds']:.0f} s · tempo {found['bpm'] or 'not found'} · " + ", ".join(f"{kind} {share:.0%}" for kind, share in found["kinds"].items()))
    for line in sorted([{**t, "what": f"{t['bpm']} beats a minute"} for t in found["tempos"]] + found["moments"], key=lambda item: item["at"]):
        print(f"  {int(line['at'] // 60)}:{line['at'] % 60:04.1f}  {line['what']}")
    if args.json:
        with open(args.json, "w") as out:
            json.dump(found, out, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
