"""The 3D room (Phase 8): the owner's sample 2, driven by the open show. It is a web page of this computer, drawn by the browser in
its own process, so drawing never holds up the DMX output.

What it can do: show the show's own state, select lights and groups, and aim the selected heads at a point in the room, through the
programmer with its permission, movement limits and undo. It cannot start output, release blackout, fire scenes or change levels.

Only this computer can reach it: it listens on 127.0.0.1 and every address carries a random key made for this run.
Positions, mounting and calibration are the show's own. A light without them is drawn at an estimated place and says so."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import queue
import secrets
from threading import Condition, Thread
import time

import capacity  # noqa: F401  (keeps the import order of the other pages)
from playback_mix import mix_levels
from virtual_beams import DEFAULT_CALIBRATION, aim_angles

FILES = Path(__file__).with_name("reference_artwork") / "room3d"
MOST = 256                                                   # lights drawn; more would only be a cloud of beams
EVERY_MS = 50                                                # 20 states a second; the page moves smoothly between them
LARGEST_ASK = 32768
# How a head hangs decides where the middle of its tilt points. The turn of the head on its clamp is not known without a test at the
# light: until a calibration is stored for it the aim on the picture is an estimate.
HUNG, STANDING = (-270.0, 270.0, -225.0, 45.0), (-270.0, 270.0, -45.0, 225.0)
WARM, COOL, AMBER = (1.0, .78, .52), (.86, .93, 1.0), (1.0, .55, .1)
FULL = {"Red": (1, 0, 0), "Green": (0, 1, 0), "Blue": (0, 0, 1), "White": (1, .97, .92), "Amber": AMBER, "UV": (.35, 0, 1), "Cyan": (0, 1, 1),
        "Magenta": (1, 0, 1), "Yellow": (1, 1, 0), "Lime": (.7, 1, 0)}


def kind_of(channels, mount):
    if {"Pan", "Tilt"} <= channels.keys():
        return "beam" if mount == "Floor" else "wash" if any(n.startswith("Emitter ") for n in channels) else "head"
    if "Tilt" in channels or any(n.startswith("Pixel ") for n in channels):
        return "bar"
    return "spot"


def colour_of(values, channels):
    """(r, g, b), the strongest part at 1, and how much of the light the colours let out (0-1)."""
    total, seen = [0.0, 0.0, 0.0], False
    for name in channels:
        tint = FULL.get(name)
        if tint is None and name.startswith("Emitter "):
            tint = WARM if "warm" in name.casefold() else COOL
        if tint is None or name not in values:
            continue
        seen = True
        for i in range(3):
            total[i] += values[name] / 255 * tint[i]
    if not seen:
        return (1.0, .9, .76), 1.0                            # a plain front light
    most = max(total)
    if most <= 0:
        return (0.0, 0.0, 0.0), 0.0
    return tuple(part / most for part in total), min(1.0, most)


class Room:
    """What is asked about the show. No Tk, no network: everything here runs in the console's own thread."""

    def __init__(self, app):
        self.app, self.held = app, None

    def place(self, name, number, count):
        """(x, y, z) in metres, its mount and yaw, and whether the show really says so."""
        app = self.app
        width, depth, height = app.stage_dims
        known = name in app.positions and name in app.mounts
        x, y = app.positions.get(name, ((number + .5) / max(1, count), .5))
        z, yaw, mount = app.mounts.get(name, (height, 0.0, "Ceiling"))
        return (x * width, y * depth, z), mount, yaw, known

    def room(self):
        """The measures around the lights: how far the front edge of the platform is from the lowest y, and how high it is."""
        width, depth, height = self.app.stage_dims
        edge, platform = getattr(self.app, "room_front", (0.0, 0.0))
        return {"width": width, "depth": depth, "height": height, "edge": min(edge, depth), "platform": platform}

    def lights(self):
        fixtures = list(self.app.patch.fixtures.values())[:MOST]
        found = []
        for i, f in enumerate(fixtures):
            (x, y, z), mount, yaw, known = self.place(f.name, i, len(fixtures))
            found.append({"n": f.name, "g": f.group, "k": kind_of(f.channels, mount), "p": [round(v, 3) for v in (x, y, z)], "m": mount,
                          "known": known, "aimed": f.name in self.app.stage_calibrations, "a": f"{f.universe} / {f.address}"})
        return found

    def signature(self):
        app = self.app
        return (list(app.patch.fixtures.values()), dict(app.positions), dict(app.mounts), dict(app.stage_calibrations), tuple(app.stage_dims), getattr(app, "room_front", None),
                len(app.patch.fixtures))

    def scene(self):
        width, depth, _height = self.app.stage_dims                # the show keeps them as parts of the plan, and a height
        targets = {name: [x * width, y * depth, z] for name, (x, y, z) in (getattr(self.app, "stage_targets", {}) or {}).items()}
        return {"room": self.room(), "lights": self.lights(), "targets": targets, "total": len(self.app.patch.fixtures), "show": self.app.show_name.get()}

    def calibration(self, name, mount):
        return self.app.stage_calibrations.get(name) or (STANDING if mount == "Floor" else HUNG)

    def state(self):
        """Every light: [brightness, r, g, b, direction x, y, z, zoom], in the order of the scene. The same values Output sends."""
        from lighting_state import resolve_app
        app = self.app
        fixtures = list(app.patch.fixtures.values())[:MOST]
        mixed = mix_levels(app.patch, app.cues, app.faders, app.flashes, app.group_masters, app.master.get(), fixtures=fixtures)
        resolved = resolve_app(app, mixed, time.monotonic() - getattr(app, "effect_start", time.monotonic()), names=[f.name for f in fixtures])
        chosen = set(app.programmer_targets()) if app.programmer_selected.get() else set()
        rows, picked = [], []
        for i, f in enumerate(fixtures):
            values, level, _changed = resolved[f.name]
            (r, g, b), share = colour_of(values, f.channels)
            _p, mount, yaw, _known = self.place(f.name, i, len(fixtures))
            if "Pan" in f.channels or "Tilt" in f.channels:
                heading, pitch = aim_angles(values, None, yaw, self.calibration(f.name, mount))
            else:
                heading, pitch = math.radians(yaw), math.radians(-42)
            way = (math.sin(heading) * math.cos(pitch), math.cos(heading) * math.cos(pitch), math.sin(pitch))
            shown = 0 if app.patch.blackout else level / 255 * share
            rows.append([round(v, 3) for v in (shown, r, g, b, *way, values.get("Zoom", 90) / 255)])
            if f.name in chosen:
                picked.append(i)
        live = getattr(app, "live_output", None)
        return {"l": rows, "s": picked, "dark": bool(app.patch.blackout), "out": bool(live is not None and live.running)}

    # ----- what the page may ask for -----
    def do(self, ask):
        """One request of the page. Returns words for the operator, or ""."""
        if not isinstance(ask, dict):
            return ""
        what = ask.get("do")
        if what == "select":
            names = [n for n in ask.get("names", ()) if isinstance(n, str) and n in self.app.patch.fixtures][:MOST]
            now = list(self.app.programmer_targets()) if ask.get("add") and self.app.programmer_selected.get() else []
            if ask.get("add") and len(names) == 1 and names[0] in now:
                now.remove(names[0])
                names = []
            self.app.set_selection([*now, *names])
            return ""
        if what == "group":
            from group_paths import inside
            from selection import patch_order
            group = ask.get("group")
            names = [n for n in patch_order(self.app.patch) if isinstance(group, str) and inside(self.app.patch.fixtures[n].group, group)]
            if names:
                self.app.set_selection(names)
            return ""
        if what == "aim":
            return self.aim(ask.get("at"))
        return ""

    def aim(self, at):
        """Point the selected heads at a place in the room (metres, as in the show). They turn at once when Output is on."""
        from position_presets import AimError, _current, aim, limits_for
        app = self.app
        width, depth, height = app.stage_dims
        if not isinstance(at, list) or len(at) != 3 or any(type(v) not in (int, float) or not math.isfinite(v) for v in at):
            return "Click a place in the room"
        at = [min(max(float(v), 0.0), top) for v, top in zip(at, (width, depth, height))]
        names = [n for n in app.programmer_targets() if {"Pan", "Tilt"} <= app.patch.fixtures[n].channels.keys()] if app.programmer_selected.get() else []
        if not names:
            return "Select one or more moving heads first"
        if not app.command_allowed("play"):
            return "Sign in on the console first"
        order = {n: i for i, n in enumerate(app.patch.fixtures)}
        values, left, guessed = {}, [], 0
        for name in names:
            origin, mount, yaw, _known = self.place(name, order[name], len(order))
            guessed += name not in app.stage_calibrations
            levels = app.patch.levels[name]
            try:
                values[name] = aim(origin, yaw, self.calibration(name, mount), at, (_current(levels, "Pan"), _current(levels, "Tilt")), limits_for(app, name))
            except AimError as error:
                left.append(f"{name} {error}")
        if values:
            app.program_fixture_positions(values)
        words = f"{len(values)} head{'' if len(values) == 1 else 's'} turned"
        if guessed:
            words += ". Estimated aim: check it at the lights"
        if left:
            words += f". Not turned: {left[0]}" + (f" and {len(left) - 1} more" if len(left) > 1 else "")
        return words


class RoomServer:
    """The page and its two lines to the console: states out, requests in. The network threads never touch the show."""

    def __init__(self, app):
        self.app, self.room, self.key = app, Room(app), secrets.token_urlsafe(24)
        self.news, self.latest, self.number, self.scene, self.scene_number = Condition(), "", 0, "", 0
        self.asked, self.viewers, self.closed, self.signature, self.job, self.slowest = queue.Queue(64), 0, False, None, None, 0.0
        room = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            timeout = 20

            def log_message(self, *_a):
                pass

            def allowed(self):
                """The right key, asked under this computer's own address: a page from elsewhere can do neither."""
                parts = self.path.split("?")[0].split("/")
                here = self.headers.get("Host", "") == f"127.0.0.1:{room.port}"
                origin = self.headers.get("Origin")
                if not here or origin not in (None, f"http://127.0.0.1:{room.port}") or len(parts) != 3 or not secrets.compare_digest(parts[1].encode(), room.key.encode()):
                    self.reply(404, b"", "text/plain")
                    return None
                return parts[2]

            def reply(self, code, body, kind):
                self.send_response(code)
                for name, value in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                                    ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY"),
                                    ("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'")):
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                name = self.allowed()
                if name is None:
                    return
                kinds = {"": ("room.html", "text/html; charset=utf-8"), "room.js": ("room.js", "text/javascript; charset=utf-8"), "three.min.js": ("three.min.js", "text/javascript; charset=utf-8")}
                if name in kinds:
                    file, kind = kinds[name]
                    self.reply(200, (FILES / file).read_bytes(), kind)
                elif name == "live":
                    self.stream()
                else:
                    self.reply(404, b"", "text/plain")

            def stream(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                sent, scene = 0, 0
                with room.news:
                    room.viewers += 1
                try:
                    while not room.closed:
                        with room.news:
                            room.news.wait_for(lambda: room.closed or room.number != sent, 5)
                            now, state, told, about = room.number, room.latest, room.scene_number, room.scene
                        if told != scene:
                            self.wfile.write(f"event: scene\ndata: {about}\n\n".encode())
                            scene = told
                        self.wfile.write(f"data: {state}\n\n".encode() if state and now != sent else b": still here\n\n")
                        self.wfile.flush()
                        sent = now
                except OSError:
                    pass                                      # the page was closed
                finally:
                    with room.news:
                        room.viewers -= 1

            def do_POST(self):
                name = self.allowed()
                if name is None:
                    return
                try:
                    size = int(self.headers.get("Content-Length", ""))
                    if name != "ask" or self.headers.get("Content-Type") != "application/json" or not 0 < size <= LARGEST_ASK:
                        raise ValueError
                    ask = json.loads(self.rfile.read(size))
                    answer = queue.Queue(1)
                    room.asked.put_nowait((ask, answer))
                    words = answer.get(timeout=3)
                except (ValueError, RecursionError):
                    self.close_connection = True
                    self.reply(400, b"{}", "application/json")
                    return
                except (queue.Full, queue.Empty):
                    words = "The console is busy. Try again"
                self.reply(200, json.dumps({"say": words}).encode(), "application/json")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        Thread(target=self.server.serve_forever, daemon=True, name="Pulse 3D room").start()
        self.tick()

    @property
    def address(self):
        return f"http://127.0.0.1:{self.port}/{self.key}/"

    def tick(self):
        """In the console's thread: answer what the page asked, then hand over the newest state. Nothing is worked out while nobody looks."""
        self.job = None
        if self.closed:
            return
        while True:
            try:
                ask, answer = self.asked.get_nowait()
            except queue.Empty:
                break
            try:
                words = self.room.do(ask)
            except (ValueError, KeyError, TypeError) as error:
                words = str(error)
            answer.put(words)
        if self.viewers:
            began = time.perf_counter()
            try:
                self.publish()
            except (ValueError, KeyError) as error:             # the show is being changed at this moment: next time
                self.trouble = str(error)
            self.slowest = max(self.slowest, time.perf_counter() - began)
        self.job = self.app.r.after(EVERY_MS if self.viewers else 250, self.tick)

    def publish(self):
        signature = self.room.signature()
        scene = None
        if signature != self.signature:
            self.signature = signature
            scene = json.dumps(self.room.scene(), separators=(",", ":"))
        state = json.dumps(self.room.state(), separators=(",", ":"))
        with self.news:
            if scene is not None:
                self.scene, self.scene_number = scene, self.scene_number + 1
            self.latest, self.number = state, self.number + 1
            self.news.notify_all()

    def close(self):
        self.closed = True
        if self.job is not None:
            try:
                self.app.r.after_cancel(self.job)
            except Exception:                                   # the window is gone already
                pass
        with self.news:
            self.news.notify_all()
        self.server.shutdown()
        self.server.server_close()


def open_room(app, show=True):
    """Start the page's server once, and open it in the browser."""
    server = getattr(app, "room_server", None)
    if server is None or server.closed:
        server = app.room_server = RoomServer(app)
    if show:
        import webbrowser
        webbrowser.open(server.address)
    return server
