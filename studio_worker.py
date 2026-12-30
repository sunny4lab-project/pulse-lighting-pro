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
        self.reading = threading.RLock()                   # drawing and asking may want the same photo
        self.photos, self.views, self.gpu, self.gpu_said = {}, {}, None, ""
        self.boxes = None                                  # people found in the last photo asked about
        self.step, self.took = None, None                  # for "Automatic": pixels skipped, and how long pictures take

    def photo(self, path, bend=0.0):
        """The photo, straightened by ``bend`` (photo_lens.py), at most 2400 pixels wide."""
        with self.reading:
            return self._photo(path, bend)

    def _photo(self, path, bend):
        from PIL import Image, ImageOps
        if (path, bend) in self.photos:
            return self.photos[path, bend]
        if bend:
            import photo_lens
            return self._keep((path, bend), photo_lens.straighten(self.photo(path), bend))
        if not os.path.isfile(path):
            raise ValueError(f"The photo “{os.path.basename(path)}” is no longer where it was. Put it back, or add it again.")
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
        if min(picture.size) < 64:
            raise ValueError("That photo is too small to mark a stage in")
        return self._keep((path, 0.0), picture)

    def _keep(self, key, picture):
        while len(self.photos) >= 8:
            self.photos.pop(next(iter(self.photos)))
        self.photos[key] = picture
        return picture

    def renderer(self, wanted):
        """The graphics chip, or None for the processor. Tried once; a failure is remembered and told."""
        if not wanted:
            return None
        if self.gpu is None:
            try:
                import stage_gpu
                self.gpu = stage_gpu.Renderer()
                self.gpu_said = self.gpu.name
            except Exception as error:
                self.gpu, self.gpu_said = False, str(error)[:120] or type(error).__name__
        return self.gpu or None

    def pace(self, quality, fast_chip, moving):
        """Pixels skipped for a quality. Automatic keeps a picture near 40 ms, whatever the computer."""
        import stage_render
        if quality != "Automatic":
            step = stage_render.QUALITY[quality]
            return 1 if fast_chip and quality == "Balanced" else step
        if self.step is None:
            self.step = 1 if fast_chip else 2
        if self.took is not None:
            if self.took > .09 and self.step < 4:
                self.step, self.took = self.step * 2, None
            elif self.took < .018 and self.step > (1 if fast_chip else 2):
                self.step, self.took = self.step // 2, None
        return max(2, self.step) if moving else self.step

    def do_open(self, m, _body):
        picture = self.photo(m["path"])
        return {"size": picture.size}, b""

    def do_show(self, m, _body):
        picture = self.photo(m["path"], m.get("bend", 0.0)).resize((m["width"], m["height"]))
        return {"width": m["width"], "height": m["height"]}, picture.tobytes()

    def do_frame(self, m, _body):
        """One picture of light: ``matrix`` metres to pixels of the wanted size; ``path`` a photo, or None for the 3D stage.

        ``textures`` [{"path", "bend", "matrix"}]: photos to dress the 3D stage with. ``boxes``: risers, LED walls and so on."""
        import numpy as np
        import stage_render
        from PIL import Image
        began = time.perf_counter()
        gpu = self.renderer(m.get("engine", "Automatic") == "Automatic")
        step = self.pace(m["quality"], gpu is not None, m.get("moving", False))
        bend, textures = m.get("bend", 0.0), m.get("textures") or []
        key = json.dumps([m["matrix"], m["width"], m["height"], m["dims"], step, m["path"], bend, textures, m.get("boxes") or []])
        if key not in self.views:
            while len(self.views) >= 4:
                old, _albedo = self.views.pop(next(iter(self.views)))
                if self.gpu:
                    self.gpu.forget(old)
            boxes = [] if m["path"] else m.get("boxes") or []
            view = stage_render.View(m["matrix"], m["width"], m["height"], m["dims"], step, closed=not m.get("open"), boxes=boxes)
            if m["path"]:
                albedo = self.surface(self.photo(m["path"], bend).resize((view.w, view.h)))
            elif textures:
                albedo = view.photo_albedo([(self.surface(self.photo(t["path"], t["bend"])), t["matrix"]) for t in textures[:4]])
            else:
                albedo = view.stage_albedo()
            self.views[key] = view, albedo
        view, albedo = self.views[key]
        drawing = time.perf_counter()                           # building a view happens once; the pace follows the drawing
        beams = [stage_render.beam(b["from"], b["to"], b["colour"], b["level"], b["angle"], m["dims"]) for b in m["beams"][:256]]
        settings = {"haze": m["haze"], "room": m["room"], "air": m.get("air", stage_render.AIRS[0]), "clock": m.get("clock", 0.0),
                    "cover": m.get("cover", False)}
        engine = "graphics chip"
        try:
            image = gpu.render(view, albedo, beams, **settings) if gpu else None
        except Exception as error:                              # a driver that gives up: go on without it
            self.gpu, self.gpu_said, image = False, str(error)[:120], None
        if image is None:
            engine, image = "processor", stage_render.render(view, albedo, beams, **settings)
        if step > 1:
            image = np.asarray(Image.fromarray(image).resize((m["width"], m["height"]), Image.BILINEAR))
        spent, now = time.perf_counter() - drawing, time.perf_counter()
        self.took = spent if self.took is None else .8 * self.took + .2 * spent
        return {"width": m["width"], "height": m["height"], "engine": engine, "chip": self.gpu_said if gpu or self.gpu is False else "", "step": step,
                "ms": round(spent * 1000, 1), "build_ms": round((now - began - spent) * 1000, 1)}, image.tobytes()

    @staticmethod
    def surface(picture):
        """A photo as surface colours: a dim one is brightened so that its lightest tenth is a light surface."""
        import numpy as np
        import stage_render
        albedo = stage_render.linear(np.asarray(picture))
        return np.clip(albedo * min(6.0, .65 / max(.02, float(np.percentile(albedo.max(-1), 92)))), .02, 1)

    def do_flatten(self, m, _body):
        """The stage floor seen from straight above, or the back wall from straight in front: the photo with its perspective
        taken out. ``matrix`` metres to photo pixels; the answer is ``width`` x ``height`` for the whole floor or wall."""
        import numpy as np
        from photo_lens import sample
        picture = np.asarray(self.photo(m["path"], m.get("bend", 0.0)))
        W, D, H = m["dims"]
        a, b = np.meshgrid((np.arange(m["width"]) + .5) / m["width"], (np.arange(m["height"]) + .5) / m["height"])
        plane = np.stack([a * W, (1 - b) * D, 0 * a, 1 + 0 * a], -1) if m["plane"] == "floor" \
            else np.stack([a * W, 0 * a + D, (1 - b) * H, 1 + 0 * a], -1)
        p = plane @ np.asarray(m["matrix"], float).T
        middle = p[m["height"] // 2, m["width"] // 2, 2]
        if (p[..., 2] * middle <= 0).any():
            raise ValueError("Part of that surface lies behind the camera")
        flat = sample(picture, p[..., 0] / p[..., 2], p[..., 1] / p[..., 2])
        return {"width": m["width"], "height": m["height"]}, flat.tobytes()

    def small(self, m, most=1000):
        """(a smaller copy, how many photo pixels one of its pixels is)."""
        full = self.photo(m["path"], m.get("bend", 0.0))
        picture = full.copy()
        picture.thumbnail((most, most))
        return picture, full.width / picture.width

    def do_shapes(self, m, _body):
        import numpy as np
        from fixture_finder import shapes
        picture, scale = self.small(m)
        found = shapes(np.asarray(picture), None if m.get("floor") is None else m["floor"] / scale)
        for f in found:
            f.update({k: f[k] * scale for k in ("left", "top", "right", "bottom")})
            if f.get("line"):
                f["line"] = [v * scale for v in f["line"]]
        return {"items": found}, b""

    def do_judge(self, m, _body):
        """Is this photo usable? Light, sharpness and, on a Mac, what Apple's model takes it for."""
        import numpy as np
        import studio_ai
        picture, _scale = self.small(m, 800)
        grey = np.asarray(picture.convert("L"), "f4")
        edges = np.abs(4 * grey[1:-1, 1:-1] - grey[:-2, 1:-1] - grey[2:, 1:-1] - grey[1:-1, :-2] - grey[1:-1, 2:])
        head = {"light": round(float(grey.mean()) / 255, 3), "sharp": round(float(np.percentile(edges, 99)), 1), "labels": None}
        try:
            head["labels"] = studio_ai.labels(picture)
        except studio_ai.AIError:
            pass
        return head, b""

    def do_status(self, m, _body):
        import studio_ai
        return {"claude": studio_ai.reachable(m["key"], m.get("base_url")), "vision": studio_ai.vision_available()}, b""

    def do_spots(self, m, _body):
        import numpy as np
        from fixture_finder import bright_spots
        picture, scale = self.small(m)
        spots = bright_spots(np.asarray(picture), None if m.get("floor") is None else m["floor"] / scale)
        return {"spots": [{**s, "x": s["x"] * scale, "y": s["y"] * scale, "size": s["size"] * scale} for s in spots]}, b""

    def do_text(self, m, _body):
        """The words of a label, a chart photo or a manual (.pdf, .txt, .csv), read on this computer."""
        path = m["path"]
        if not os.path.isfile(path):
            raise ValueError(f"The file “{os.path.basename(path)}” is no longer where it was.")
        if os.path.getsize(path) > LARGEST:
            raise ValueError("That file is larger than 40 MB")
        with open(path, "rb") as source:
            head = source.read(5)
        if head == b"%PDF-":
            return {"text": _pdf_text(path, m.get("pages") or 60), "from": "pdf"}, b""
        if path.casefold().endswith((".txt", ".csv", ".tsv", ".md")):
            with open(path, encoding="utf-8", errors="replace") as source:
                return {"text": source.read(400_000), "from": "text"}, b""
        import studio_ai
        return {"text": studio_ai.read_text(self.photo(path)), "from": "photo"}, b""

    def do_chart(self, m, _body):
        """Claude reads the picture; what this computer reads in it goes along, to compare."""
        import studio_ai
        picture = self.photo(m["path"])
        found, model, usage = studio_ai.read_chart(picture, m["key"], m.get("base_url"), m.get("patience", 120.0))
        try:
            words = studio_ai.read_text(picture)
        except studio_ai.AIError:
            words = None
        return {"found": found, "model": model, "usage": usage, "text": words}, b""

    def do_usage(self, _m, _body):
        """What this process has used so far, for the speed check."""
        try:
            import resource
            most = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024 if sys.platform == "darwin" else 1024)
        except ImportError:
            most = None
        return {"cpu_seconds": time.process_time(), "most_memory_mb": most}, b""

    def do_song(self, m, _body):
        """Tempo and moments of a song file on this computer; for the show designer, in a worker of its own."""
        import song_file
        return {"heard": song_file.analyse(m["path"])}, b""

    def do_people(self, m, _body):
        import studio_ai
        return {"people": studio_ai.people(self.photo(m["path"], m.get("bend", 0.0)))}, b""

    def outgoing(self, m):
        """(the picture as it would be sent, people blurred in it or None): what ``do_preview`` shows is what ``do_see`` sends."""
        import studio_ai
        picture = self.photo(m["path"], m.get("bend", 0.0))
        key = m["path"], m.get("bend", 0.0)
        if self.boxes is None or self.boxes[0] != key:
            try:
                self.boxes = key, studio_ai.people(picture)
            except studio_ai.AIError:
                self.boxes = key, None
        boxes = self.boxes[1]
        if boxes:
            picture = studio_ai.hide(picture, boxes)
        return studio_ai.hide_below(picture, m["below"]), None if boxes is None else sum(b["kind"] == "person" for b in boxes)

    def do_preview(self, m, _body):
        import ai_answers
        import studio_ai
        picture, hidden = self.outgoing(m)
        jpeg, size = studio_ai.as_sent(picture)
        # The fingerprint of what would be sent: an answer kept for exactly this picture need not be paid for again.
        mark = ai_answers.fingerprint(studio_ai.MODEL, studio_ai.QUESTIONS, "photo", jpeg)
        return {"mark": mark, "sent": size, "width": m["width"], "height": m["height"], "hidden": hidden}, picture.resize((m["width"], m["height"])).tobytes()

    def do_see(self, m, _body):
        import studio_ai
        picture, _hidden = self.outgoing(m)
        items, model, usage = studio_ai.see(picture, m["key"], m.get("base_url"), m.get("patience", 120.0))
        return {"items": items, "model": model, "usage": usage}, b""

    def do_scenes(self, m, _body):
        import studio_ai
        recipes, model, usage = studio_ai.scenes(m["question"], m["zones"], m["key"], m.get("base_url"), m.get("patience", 120.0))
        return {"recipes": recipes, "model": model, "usage": usage}, b""


def _pdf_text(path, pages):
    try:
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError
    except ImportError as error:
        raise ValueError("This version cannot open PDF files. Copy the chart's text and paste it.") from error
    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError("That PDF is locked with a password")
        text = []
        for page in list(reader.pages)[:pages]:                  # one page at a time: long manuals stay small in memory
            text.append(page.extract_text(extraction_mode="layout") or "")
            if sum(map(len, text)) > 400_000:
                break
    except PyPdfError as error:
        raise ValueError("That PDF cannot be read. Copy the chart's text and paste it, or take a photo of the page.") from error
    joined = "\n".join(text)
    if len(joined.strip()) < 20:
        raise ValueError("That PDF holds only pictures. Take a screenshot or photo of the chart's page and open that.")
    return joined


# Questions to the internet can take minutes. Each has a thread of its own, so that pictures go on being drawn meanwhile.
ONLINE = ("see", "scenes", "status", "chart")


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
    sending = threading.Lock()

    def answer(message, body):
        try:
            head, out = getattr(work, "do_" + message["op"])(message, body)
        except Exception as error:                         # whatever happens to a picture is told, never fatal
            head, out = {"error": str(error)[:300] or type(error).__name__, "usage": getattr(error, "usage", None),
                         "certain": getattr(error, "certain", True), "kind": getattr(error, "kind", "")}, b""
        try:
            with sending:
                _send(connection, {"id": message["id"], **head}, out)
            return True
        except (OSError, ValueError):
            return False

    while True:
        try:
            message, body = _receive(connection)
        except (EOFError, OSError):
            return 0                                       # the console closed or ended
        if message["op"] in ONLINE:
            threading.Thread(target=answer, args=(message, body), daemon=True).start()
        elif not answer(message, body):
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
        # Without close_fds=False macOS copies the program's memory map first (fork), and no DMX frame goes out meanwhile.
        self.process = subprocess.Popen(command, close_fds=sys.platform == "win32", stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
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
            done({"error": "The picture process stopped. If the picture does not come back, close and open the studio."}, b"")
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
                done({"error": "The picture process stopped. If the picture does not come back, close and open the studio."}, b"")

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


SAMPLE = ("1 Pan", "2 Tilt", "3 Dimmer", "4 Red", "5 Green", "6 Blue")


def sample_chart(folder):
    """The same small DMX chart as a PDF with text and as a picture: for the self-check and the tests. Returns both paths."""
    from PIL import Image, ImageDraw, ImageFont
    pdf, picture = os.path.join(folder, "chart.pdf"), os.path.join(folder, "chart.png")
    words = "BT /F1 14 Tf 72 720 Td 20 TL " + " ".join(f"({line}) Tj T*" for line in SAMPLE) + " ET"
    parts = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
             "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
             f"<< /Length {len(words)} >>\nstream\n{words}\nendstream", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    data, places = b"%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        places.append(len(data))
        data += f"{number} 0 obj\n{part}\nendobj\n".encode()
    start = len(data)
    data += f"xref\n0 {len(parts) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{p:010} 00000 n \n".encode() for p in places)
    data += f"trailer << /Size {len(parts) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    with open(pdf, "wb") as out:
        out.write(data)
    sheet = Image.new("RGB", (700, 520), "white")
    draw, font = ImageDraw.Draw(sheet), ImageFont.load_default(34)
    for line, text in enumerate(SAMPLE):
        draw.text((60, 40 + 72 * line), text, font=font, fill="black")
    sheet.save(picture)
    return pdf, picture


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
    worker.ask("scenes", keep("Claude connection"), question="x", zones=[], key="")
    pdf, chart = sample_chart(folder)
    worker.ask("text", keep("chart in a PDF"), path=pdf)
    worker.ask("text", keep("chart in a photo (Apple Vision)"), path=chart)
    end = time.monotonic() + seconds
    while len(answers) < 6 and time.monotonic() < end:
        worker.poll()
        time.sleep(.02)
    worker.close()
    for name in ("chart in a PDF", "chart in a photo (Apple Vision)"):
        head = answers.get(name, ({"error": "no answer"},))[0]
        read = " ".join(head.get("text", "").replace("|", " ").split())
        if "error" not in head and read != " ".join(SAMPLE):
            head["error"] = f"read as {read[:80]}"
    for left in (path, pdf, chart):
        os.unlink(left)
    os.rmdir(folder)
    for name in ("light", "photo", "people (Apple Vision)", "chart in a PDF", "chart in a photo (Apple Vision)", "Claude connection"):
        head = answers.get(name, ({"error": "no answer"},))[0]
        # Without a key the connection must say exactly that; it means the package is there.
        good = "Add a Claude API key" in head.get("error", "") if name.startswith("Claude") else "error" not in head
        by = f" (drawn by the {head['engine']}{': ' + head['chip'] if head.get('chip') else ''})" if head.get("engine") else ""
        print(f"{name}: {'works' + by if good else head.get('error')}")
    return 0 if {"light", "photo", "chart in a PDF"} <= {n for n, a in answers.items() if "error" not in a[0]} else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
