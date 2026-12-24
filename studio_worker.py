"""A process of its own for the Stage Studio's heavy work: pictures and AI (Phase 6).

The console sends DMX from a thread that shares Python's lock with everything else in the program. Drawing light and running
models would compete for it, so they run here instead: another process, at low priority, that knows nothing of the show file,
the output or the hardware. If it stops or hangs, the studio's picture stops and nothing else does.

Messages are a JSON line, optionally followed by raw bytes, over a private local connection with a one-time key. No pickles.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from multiprocessing.connection import Client, Listener

LARGEST = 40 * 1024 * 1024


def _send(connection, head, body=b""):
    connection.send_bytes(json.dumps(head).encode("utf-8") + b"\n" + body)


def _receive(connection):
    head, _line, body = connection.recv_bytes().partition(b"\n")
    return json.loads(head), body


# ----- inside the worker ------------------------------------------------------------------------------------------------

class Work:
    def __init__(self):
        self.photos, self.views = {}, {}

    def photo(self, path):
        from PIL import Image, ImageOps
        if path in self.photos:
            return self.photos[path]
        if os.path.getsize(path) > LARGEST:
            raise ValueError("That file is larger than 40 MB")
        try:
            with Image.open(path) as source:
                picture = ImageOps.exif_transpose(source).convert("RGB")
        except (OSError, ValueError, Image.DecompressionBombError):
            if sys.platform != "darwin":
                raise ValueError("That file is not a photo this computer can read") from None
            with tempfile.TemporaryDirectory(prefix="pulse-photo-") as folder:        # HEIC and others the Mac can read
                out = os.path.join(folder, "photo.png")
                if subprocess.run(["/usr/bin/sips", "-s", "format", "png", path, "--out", out], capture_output=True).returncode \
                        or not os.path.exists(out):
                    raise ValueError("That file is not a photo this Mac can read") from None
                with Image.open(out) as source:
                    picture = source.convert("RGB")
        picture.thumbnail((2400, 2400))
        while len(self.photos) >= 4:
            self.photos.pop(next(iter(self.photos)))
        self.photos[path] = picture
        return picture

    def do_open(self, m, _body):
        picture = self.photo(m["path"])
        return {"size": picture.size}, b""

    def do_show(self, m, _body):
        picture = self.photo(m["path"]).resize((m["width"], m["height"]))
        return {"width": m["width"], "height": m["height"]}, picture.tobytes()

    def do_frame(self, m, _body):
        """One picture of light: ``matrix`` metres to pixels of the wanted size; ``path`` a photo, or None for the 3D stage."""
        import numpy as np
        import stage_render
        from PIL import Image
        step = stage_render.QUALITY[m["quality"]]
        key = json.dumps([m["matrix"], m["width"], m["height"], m["dims"], step, m["path"]])
        if key not in self.views:
            while len(self.views) >= 4:
                self.views.pop(next(iter(self.views)))
            view = stage_render.View(m["matrix"], m["width"], m["height"], m["dims"], step)
            if m["path"]:
                albedo = stage_render.linear(np.asarray(self.photo(m["path"]).resize((view.w, view.h))))
                # A dim photo is brightened so that its lightest tenth is a light surface; the lighting then darkens it again.
                albedo = np.clip(albedo * min(6.0, .65 / max(.02, float(np.percentile(albedo.max(-1), 92)))), .02, 1)
            else:
                albedo = view.stage_albedo()
            self.views[key] = view, albedo
        view, albedo = self.views[key]
        beams = [stage_render.beam(b["from"], b["to"], b["colour"], b["level"], b["angle"], m["dims"]) for b in m["beams"][:256]]
        image = stage_render.render(view, albedo, beams, haze=m["haze"], room=m["room"])
        if step > 1:
            image = np.asarray(Image.fromarray(image).resize((m["width"], m["height"]), Image.BILINEAR))
        return {"width": m["width"], "height": m["height"]}, image.tobytes()

    def do_spots(self, m, _body):
        import numpy as np
        from fixture_finder import bright_spots
        picture = self.photo(m["path"]).copy()
        full = picture.width
        picture.thumbnail((1000, 1000))
        scale = full / picture.width
        spots = bright_spots(np.asarray(picture), None if m.get("floor") is None else m["floor"] / scale)
        return {"spots": [{**s, "x": s["x"] * scale, "y": s["y"] * scale, "size": s["size"] * scale} for s in spots]}, b""

    def do_people(self, m, _body):
        import studio_ai
        return {"people": studio_ai.people(self.photo(m["path"]))}, b""

    def do_see(self, m, _body):
        import studio_ai
        picture, hidden = self.photo(m["path"]), None
        try:
            boxes = studio_ai.people(picture)
            picture, hidden = studio_ai.hide(picture, boxes), len(boxes)
        except studio_ai.AIError:
            if not m.get("without_hiding"):
                raise studio_ai.AIError("People in the photo cannot be hidden on this computer, so it was not sent.") from None
        items, model = studio_ai.see(picture, m["key"], m.get("base_url"))
        return {"items": items, "model": model, "hidden": hidden}, b""

    def do_scenes(self, m, _body):
        import studio_ai
        recipes, model = studio_ai.scenes(m["request"], m["zones"], m["groups"], m["key"], m.get("base_url"))
        return {"recipes": recipes, "model": model}, b""


def main(address_file):
    try:
        os.nice(10)
    except (AttributeError, OSError):
        pass
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)      # below normal
    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ[name] = "1"
    with open(address_file, encoding="utf-8") as source:
        told = json.load(source)
    address = told["address"] if isinstance(told["address"], str) else tuple(told["address"])
    connection, work = Client(address, authkey=bytes.fromhex(told["key"])), Work()
    while True:
        try:
            message, body = _receive(connection)
        except (EOFError, OSError):
            return 0                                       # the console closed or ended
        try:
            head, out = getattr(work, "do_" + message["op"])(message, body)
        except Exception as error:                         # whatever happens to a picture is told, never fatal
            head, out = {"error": str(error)[:300] or type(error).__name__}, b""
        try:
            _send(connection, {"id": message["id"], **head}, out)
        except OSError:
            return 0


# ----- inside the console -----------------------------------------------------------------------------------------------

class Worker:
    """Asks the other process and hands answers to callbacks. ``poll`` is called from the window's timer; nothing waits."""

    def __init__(self):
        self.connection, self.error, self.waiting, self.next_id = None, None, {}, 1
        self.queued, self.lock, self.closed = [], threading.Lock(), False
        self.folder = tempfile.mkdtemp(prefix="pulse-studio-")
        key = os.urandom(32)
        family = "AF_PIPE" if sys.platform == "win32" else "AF_UNIX"
        address = None if sys.platform == "win32" else os.path.join(self.folder, "link")
        self.listener = Listener(address, family, authkey=key)
        self.address_file = os.path.join(self.folder, "address.json")
        with os.fdopen(os.open(self.address_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as out:
            json.dump({"address": self.listener.address, "key": key.hex()}, out)
        if getattr(sys, "frozen", False):
            command = [sys.executable, "--studio-worker", self.address_file]
        else:
            command = [sys.executable, os.path.abspath(__file__), self.address_file]
        self.process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        try:
            connection = self.listener.accept()
        except Exception as error:
            self.error = str(error) or "The picture process did not start"
            return
        with self.lock:
            if self.closed:
                connection.close()
                return
            self.connection = connection
            for head in self.queued:
                _send(connection, head)
            self.queued.clear()

    @property
    def alive(self):
        return not self.closed and self.error is None and self.process.poll() is None

    def ask(self, op, done, **settings):
        """``done(head, body)`` is called later from ``poll``; ``head`` holds "error" when it went wrong."""
        if not self.alive:
            done({"error": "The picture process stopped. Close and open the studio."}, b"")
            return
        head = {"id": self.next_id, "op": op, **settings}
        self.waiting[self.next_id] = done
        self.next_id += 1
        with self.lock:
            if self.connection is None:
                self.queued.append(head)
                return
        try:
            _send(self.connection, head)
        except OSError as error:
            self.error = str(error)

    def poll(self):
        while self.connection is not None and self.waiting:
            try:
                if not self.connection.poll(0):
                    break
                head, body = _receive(self.connection)
            except (EOFError, OSError):
                self.error = "The picture process stopped"
                break
            done = self.waiting.pop(head.get("id"), None)
            if done:
                done(head, body)
        if self.waiting and not self.alive:
            waiting, self.waiting = self.waiting, {}
            for done in waiting.values():
                done({"error": "The picture process stopped. Close and open the studio."}, b"")

    def close(self):
        if self.closed:
            return
        with self.lock:
            self.closed = True
            if self.connection is not None:
                self.connection.close()
        self.waiting.clear()
        try:
            self.process.terminate()                       # only this worker, which this object started
            self.process.wait(3)
        except (OSError, subprocess.TimeoutExpired):
            self.process.kill()
        self.listener.close()
        for name in ("address.json", "link"):
            try:
                os.unlink(os.path.join(self.folder, name))
            except OSError:
                pass
        try:
            os.rmdir(self.folder)
        except OSError:
            pass


def self_check(seconds=60):
    """``--studio-check``: does this build (packaged, too) start the process, draw light and reach its models? One line each."""
    import stage_render
    from stage3d import Camera
    if not stage_render.available():
        print("picture engine: missing")
        return 1
    dims, answers, folder = (12.0, 8.0, 5.0), {}, tempfile.mkdtemp(prefix="pulse-studio-check-")
    from PIL import Image
    path = os.path.join(folder, "check.png")
    Image.new("RGB", (320, 200), (90, 90, 90)).save(path)
    camera = Camera(dims, 320, 200)
    worker = Worker()
    keep = lambda name: lambda head, body: answers.update({name: (head, len(body))})
    worker.ask("frame", keep("light"), matrix=stage_render.camera_matrix(lambda *p: camera.project(p)[:2]).tolist(), width=320, height=200,
               dims=dims, path=None, quality="Balanced", haze=.3, room=.1,
               beams=[{"from": [6, 6, 4], "to": [6, 3, 0], "colour": [255, 0, 0], "level": 1, "angle": 20}])
    worker.ask("open", keep("photo"), path=path)
    worker.ask("people", keep("people (Apple Vision)"), path=path)
    worker.ask("scenes", keep("Claude connection"), request="x", zones=[], groups=[1], key="")
    end = time.monotonic() + seconds
    while len(answers) < 4 and time.monotonic() < end:
        worker.poll()
        time.sleep(.02)
    worker.close()
    os.unlink(path), os.rmdir(folder)
    for name in ("light", "photo", "people (Apple Vision)", "Claude connection"):
        head = answers.get(name, ({"error": "no answer"},))[0]
        # Without a key the connection must say exactly that; it means the package is there.
        good = "Add a Claude API key" in head.get("error", "") if name.startswith("Claude") else "error" not in head
        print(f"{name}: {'works' if good else head.get('error')}")
    return 0 if {"light", "photo"} <= {n for n, a in answers.items() if "error" not in a[0]} else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
