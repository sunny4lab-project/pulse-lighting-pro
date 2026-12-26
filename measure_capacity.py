"""How many lights this computer carries: measured, not promised.

    python measure_capacity.py [--sizes 8 32 ... 8192] [--seconds 10] [--json out.json] [--code FOLDER]

A mixed rig (heads, washes with and without a dimmer, 8-segment bars, front lights, blinders) runs with movement and colour on
every light that has them. USB lines are pretended interfaces in this process; Art-Net and sACN go to receivers on this
computer in a process of their own, as real nodes would be. Nothing reaches a real interface and no RDM is sent.
Every size runs in a new process. It stops before a size that the computer has no free memory for.
--code: measure another version of Pulse with the same ruler.
"""
import argparse
import json
import multiprocessing
import os
import socket
import statistics
import struct
import subprocess
import sys
import tempfile
import threading
import time

SIZES = (8, 32, 128, 512, 1024, 2048, 4096, 8192, 16384)
HEAD = {"Dimmer": 1, "Pan": 2, "PanFine": 3, "Tilt": 4, "TiltFine": 5, "Red": 6, "Green": 7, "Blue": 8, "White": 9, "Zoom": 10, "Shutter": 11}
RGBW = {"Dimmer": 1, "Red": 2, "Green": 3, "Blue": 4, "White": 5, "Strobe": 6}
RGB = {"Dimmer": 0, "Red": 1, "Green": 2, "Blue": 3}
BAR = {**{f"Pixel {n + 1} {c}": 3 * n + i + 1 for n in range(8) for i, c in enumerate(("Red", "Green", "Blue"))}, "Dimmer": 0, "Red": 0, "Green": 0, "Blue": 0}
FRONT = {"Dimmer": 1}
BLINDER = {"Dimmer": 1, "Strobe": 2}
LARGE_RIG_PAGES = ("Fixture Inventory", "Fixtures"), ("Bulk Patch", "Patch"), ("Pixel Mapping", "Effects"), ("Network Routing", "Hardware")
KINDS = (("Head", HEAD, 11, 3), ("Wash", RGBW, 6, 2), ("PAR", RGB, 3, 1), ("Bar", BAR, 24, 1), ("Front", FRONT, 1, 1))      # name, channels, size, how many of 8


def receive(ports, pipe):
    """The nodes: counts what arrives and what is missing, for each universe."""
    stop, counts, last, missing, held = threading.Event(), {}, {}, {}, []       # each by sender: another test must not be counted here

    def listen(port):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 22)
        sock.bind(("127.0.0.1", port))
        sock.settimeout(.2)
        held.append(sock)
        while not stop.is_set():
            try:
                data, sender = sock.recvfrom(700)
            except OSError:
                continue
            if port == 6454:
                key, number, turn = ("A", struct.unpack_from("<H", data, 14)[0]), data[12], 255
            else:
                key, number, turn = ("S", struct.unpack_from(">H", data, 113)[0]), data[111], 256
            key = (sender, *key)
            if key in last:
                missing[sender] = missing.get(sender, 0) + (number - last[key] - 1) % turn
            last[key] = number
            counts[key] = counts.get(key, 0) + 1
    threads = [threading.Thread(target=listen, args=(p,), daemon=True) for p in ports]
    for t in threads:
        t.start()
    time.sleep(.3)
    pipe.send("ready")
    while True:
        word = pipe.recv()
        if word == "reset":
            counts.clear(), last.clear(), missing.clear()
            pipe.send("done")
        elif word == "report":
            by_sender = {}
            for (sender, *key), number in list(counts.items()):
                by_sender.setdefault(sender, {})[tuple(key)] = number
            # Every line of the output has a socket, and so a sender, of its own. A second sender for a universe is another program.
            ours, foreign, lost = {}, 0, 0
            for sender in sorted(by_sender, key=lambda s: -sum(by_sender[s].values())):
                if by_sender[sender].keys() & ours.keys():
                    foreign += sum(by_sender[sender].values())
                    continue
                ours.update(by_sender[sender])
                lost += missing.get(sender, 0)
            pipe.send((ours, lost, foreign))
        else:
            stop.set()
            return


class Nodes:
    """Stands where the rig's own receivers stood; the listening happens elsewhere."""
    sequence_errors, counts, frames = 0, {}, {}

    def __init__(self):
        try:
            import mock_ports
            mock_ports.acquire("capacity measurement")
        except ImportError:
            pass
        self.pipe, theirs = multiprocessing.get_context("spawn").Pipe()
        self.process = multiprocessing.get_context("spawn").Process(target=receive, args=((6454, 5568), theirs), daemon=True)
        self.process.start()
        self.pipe.recv()

    def ask(self, word):
        self.pipe.send(word)
        return self.pipe.recv()

    def close(self):
        self.pipe.send("stop")
        self.process.join(3)


def build(patch, count):
    from patch_engine import Fixture
    kinds = [k for k in KINDS for _ in range(k[3])]
    universe, address, made = 1, 1, []
    for n in range(count):
        name, channels, size, _share = kinds[n % 8]
        if address + size - 1 > 512:
            universe, address = universe + 1, 1
        made.append(Fixture(f"{name} {n + 1:04}", universe, address, size, dict(channels), name + "s"))
        address += size
    if hasattr(patch, "add_many"):
        patch.add_many(made)
    else:
        for f in made:
            patch.add(f)
    return [f.name for f in made if f.name.startswith("Head")], sorted({f.universe for f in made})


def ms(began):
    return round((time.perf_counter() - began) * 1000, 1)


def one(count, seconds):
    import verify_hardware_output as v
    import qualification
    result = {"lights": count}

    def patch(app, n):
        from enterprise_pool import EnterprisePatch
        app.patch = EnterprisePatch()
        began = time.perf_counter()
        heads, universes = build(app.patch, n)
        result["patch_ms"] = ms(began)
        began = time.perf_counter()
        app.refresh_table()
        result["tables_ms"] = ms(began)
        return heads, universes
    v.build_patch, v.LoopbackReceivers = patch, Nodes
    rig = v.Rig(count)
    app, root = rig.app, rig.root
    try:
        rig.run(.5)
        result["universes"], result["channels"] = len(rig.universes), sum(f.footprint for f in app.patch.fixtures.values())
        slow = {}
        for label, caption in (("Dashboard", "Dashboard"), ("Programmer", "Enterprise programmer"), ("Patch", "Patch Manager"), ("Fixtures", "Fixtures"),
                               ("Effects", "Effects Engine"), ("Timeline", "Timeline"), ("Show Control", "Show Control"), ("Hardware", "Network Center"), ("Live", "Live Console"),
                               *((label + ": " + caption, caption) for caption, label in LARGE_RIG_PAGES)):
            began = time.perf_counter()
            app.select_workspace(caption, label.partition(":")[0])
            root.update()
            slow[label] = ms(began)
        result["pages_ms"] = slow
        names = list(app.patch.fixtures)
        began = time.perf_counter()
        app.set_selection(names)
        root.update()
        result["select_all_ms"] = ms(began)
        began = time.perf_counter()
        app.program_attributes({"Dimmer": 120})
        root.update()
        result["edit_all_ms"] = ms(began)
        app.set_selection(names[:1])
        try:                                                 # Phase 7 only
            import pixel_engine
            import stage_overview
            pixels = pixel_engine.PixelMap(app.patch, names)
            pixels.values("Ripple", 0)
            began = time.perf_counter()
            pixels.values("Ripple", .3)
            result["pixel_dots"], result["pixel_map_ms"] = len(pixels), ms(began)
            began = time.perf_counter()
            _names, places, colours = stage_overview.dots(app)
            stage_overview.picture(places, colours, 1200, 700, 3)
            result["overview_ms"] = ms(began)
        except ImportError:
            pass
        path = os.path.join(tempfile.mkdtemp(), "size.json")
        began = time.perf_counter()
        app.write_project(path)
        result["save_ms"], result["file_kb"] = ms(began), os.path.getsize(path) // 1024
        began = time.perf_counter()
        app.restore_project(path, recovery=False, confirm=False)
        root.update()
        result["open_ms"] = ms(began)
        rig.heads = [n for n in app.patch.fixtures if n.startswith("Head")]
        began = time.perf_counter()
        rig.start()
        live = app.live_output
        result["output_on_ms"] = ms(began) - 2000
        if live.running:
            begun = live.session.timing.summary()                        # from the very first frame: starting is part of the show
            result["start_late"], result["start_longest_gap_ms"] = begun["late"], begun["max_interval_ms"]
        if not live.running:
            raise RuntimeError(live.message)
        # How long one new set of values takes, and how many reach the output in a second.
        times, submitted, plain = [], [0], live.installation.snapshot
        quick = getattr(live.installation, "frames", None)              # Phase 7; older versions work it out in two steps
        door = "submit_frames" if quick else "submit"
        session, submit = live.session, getattr(live.session, door)

        def counted(*a, **k):
            submitted[0] += 1
            return submit(*a, **k)
        setattr(session, door, counted)
        for _ in range(8):
            began = time.perf_counter()
            quick(app) if quick else live.installation.plan.encode(plain(app, clamp=True))
            times.append(ms(began))
        result["values_ms"] = round(statistics.median(times), 1)
        rig.run(1)
        rig.receivers.ask("reset")
        session.timing = type(session.timing)(session.interval)
        stall, last = [0.0], [time.perf_counter()]

        def pulse():
            now = time.perf_counter()
            stall[0], last[0] = max(stall[0], now - last[0]), now
            root.after(10, pulse)
        pulse()
        submitted[0] = 0
        result["cpu_percent"] = rig.run(seconds)
        timing = session.timing.summary()
        counts, missing, foreign = rig.receivers.ask("report")
        result.update({"new_values_a_second": round(submitted[0] / seconds, 1), "rate_hz": timing["rate_hz"], "frames": timing["frames"], "late": timing["late"], "dropped": timing["dropped"],
                       "longest_gap_ms": timing["max_interval_ms"], "write_errors": timing["write_errors"], "window_pause_ms": round(stall[0] * 1000, 1),
                       "network_universes": len(counts), "network_packets": sum(counts.values()), "network_missing": missing, "network_from_others": foreign,
                       "message": live.message[:120], "running": live.running})
        # A cue of every light, faded in over three seconds, on top of the running effects.
        for slot, level in ((0, 40), (1, 220)):
            for values in app.patch.levels.values():
                for key in ("Dimmer", "Red", "Green", "Blue"):
                    if key in values:
                        values[key] = level
            app.cues[1, slot] = {n: dict(v) for n, v in app.patch.levels.items()}
            app.cue_names[1, slot], app.cue_timing[1, slot] = f"Cue {slot}", {"fade_in": 3.0, "fade_out": 3.0}
        app.go_cue((1, 0))
        rig.run(.3)
        session.timing, submitted[0], stall[0], last[0] = type(session.timing)(session.interval), 0, 0.0, time.perf_counter()
        began = time.perf_counter()
        app.go_cue((1, 1))
        result["go_ms"] = ms(began)
        rig.run(3)
        timing = session.timing.summary()
        result.update({"fade_values_a_second": round(submitted[0] / 3, 1), "fade_late": timing["late"], "fade_longest_gap_ms": timing["max_interval_ms"], "fade_window_pause_ms": round(stall[0] * 1000, 1),
                       "memory_mb": qualification.memory_mb()[0], "ends_running": live.running})
        stage(rig, result, submitted, seconds)
    finally:
        rig.close()
    return result


def stage(rig, result, submitted, seconds):
    """The 3D stage open and its camera turning, while output runs. Versions before the large stage draw 64 lights a page."""
    app = rig.app
    try:
        import gpu_stage
        app.stage_renderer.set("GPU")
        if app.gpu_renderer() is None:
            return
        app.select_workspace("Enterprise programmer", "Visualizer")
        app.stage_view.set("3D")
        rig.run(1)
        drawn, once = [], app.render_stage

        def counted(*a, **k):
            began = time.perf_counter()
            if once(*a, **k):
                drawn.append(ms(began))
        app.render_stage = counted
        session = app.live_output.session
        session.timing, submitted[0] = type(session.timing)(session.interval), 0
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            app.stage_orbit = app.stage_orbit[0] + 2, app.stage_orbit[1]
            rig.run(.1)
        timing, large = session.timing.summary(), getattr(app, "large_stages", {}).get(app.stage)
        result.update({"stage_pictures_a_second": round(len(drawn) / seconds, 1), "stage_ms": round(statistics.median(drawn), 1) if drawn else None,
                       "stage_lights": len(large.at) if large is not None and large.item else min(64, len(app.patch.fixtures)), "stage_detail": large._detail().name if large is not None else None,
                       "stage_late": timing["late"], "stage_longest_gap_ms": timing["max_interval_ms"], "stage_values_a_second": round(submitted[0] / seconds, 1),
                       "stage_card": gpu_stage.shared().renderer, "stage_canvas": [app.stage.winfo_width(), app.stage.winfo_height()]})
    except Exception as exc:                                             # an older version, or no graphics card: the figures before stand
        result["stage_failed"] = f"{type(exc).__name__}: {exc}"[:200]


def free_mb():
    if sys.platform == "darwin":
        out = subprocess.run(["memory_pressure", "-Q"], capture_output=True, text=True).stdout
        share = [w for w in out.replace("%", " ").split() if w.isdigit()]
        return int(share[-1]) / 100 * os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 1048576 if share else 1e9
    return 1e9


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sizes", type=int, nargs="+", default=SIZES)
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--json")
    parser.add_argument("--code", default=os.path.dirname(os.path.abspath(__file__)))
    parser.add_argument("--one", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    sys.path.insert(0, os.path.abspath(args.code))
    if args.one:
        print("RESULT " + json.dumps(one(args.one, args.seconds)), flush=True)
        return 0
    import qualification
    qualification.stand_aside("The capacity measurement")
    results = []
    for size in args.sizes:
        qualification.stand_aside("The next capacity measurement")
        if free_mb() < 2500:
            print(f"Stopped before {size}: less than 2.5 GB of memory is free")
            break
        done = subprocess.run([sys.executable, os.path.abspath(__file__), "--one", str(size), "--seconds", str(args.seconds), "--code", args.code],
                              capture_output=True, text=True, timeout=900)
        line = next((l[7:] for l in done.stdout.splitlines() if l.startswith("RESULT ")), None)
        results.append(json.loads(line) if line else {"lights": size, "failed": (done.stderr or done.stdout)[-600:]})
        print(json.dumps(results[-1]), flush=True)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as out:
            json.dump({"code": args.code, "source": qualification.source(args.code), "results": results}, out, indent=1)
    return 1 if any("failed" in r for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
