"""Hours with a large rig, and somebody at the window all the time. Simulated: pretended USB interfaces and receivers on this computer.

    python measure_endurance.py --lights 8192 [--minutes 60] [--json out.json]

Every two seconds one thing an operator does: another page, GO with a three-second fade, blackout and back, master, effects, a selection,
the camera of the 3D stage, a save. Once a minute a reading: memory, processor, late frames, packets missing at the receivers, the
longest pause of the window. The limits are those of qualification.py and were not changed for this. Exit 0 PASSED, 1 FAILED,
2 NOT QUALIFYING (the computer was busy with something else, or the source is not a clean commit)."""
import argparse
import json
import os
import statistics
import sys
import tempfile
import time

import measure_capacity as mc
import qualification as q

ACTIONS = ("page", "go", "camera", "master", "select", "page", "go", "effect", "camera", "blackout")
PAGES = (("Dashboard", "Dashboard"), ("Enterprise programmer", "Programmer"), ("Enterprise programmer", "Visualizer"), ("Fixtures", "Fixtures"), ("Patch Manager", "Patch"),
         ("Effects Engine", "Effects"), ("Timeline", "Timeline"), ("Show Control", "Show Control"), ("Network Center", "Hardware"), ("Enterprise programmer", "Visualizer"), ("Live Console", "Live"),
         ("Fixture Inventory", "Fixtures: inventory"), ("Bulk Patch", "Patch: bulk"), ("Pixel Mapping", "Effects: pixels"), ("Network Routing", "Hardware: routing"))


def music(app, stop):
    """--music: a made-up song without end is listened to, as from a sound input, and the lights follow it: brightness, colours and effects."""
    import threading
    from group_paths import all_groups
    from music_listen import MusicListener
    from test_music_automation import RATE, song

    class Stream:
        active = True

        def stop(self):
            pass
        close = stop
    sounds = [song(bpm, 40, style, bpm) for bpm, style in ((124, "band"), (72, "ballad"), (100, "band"))]
    groups = sorted(all_groups(app.patch.fixtures.values()))
    app.palettes["Color"] = {name: {n: dict(zip(("Red", "Green", "Blue"), rgb)) for n in app.patch.fixtures} for name, rgb in (("A", (255, 0, 60)), ("B", (0, 80, 255)), ("C", (255, 180, 60)))}
    deck, audio, said = app.music, app.audio, {"problem": "", "beats": 0, "listened": 0}
    deck.change(follow={"on": True, "groups": groups[:3], "depth": .5, "palettes": ["A", "B", "C"], "bars": 1, "effects": True})
    audio.stream, audio.poll = Stream(), lambda: None
    audio.connection, audio.rate = lambda: "Receiving", RATE
    app.command_allowed = lambda *a, **k: True
    deck.choose("Suggest")

    def listen():
        try:
            listener, began, taken, told = MusicListener(RATE), time.monotonic(), 0, 0.0
            while not stop.is_set():
                for sound in sounds:
                    for at in range(0, len(sound) - 1024, 1024):
                        taken += 1024
                        wait = began + taken / RATE - time.monotonic()
                        if wait > 0:
                            time.sleep(wait)
                        if stop.is_set():
                            return
                        now = time.monotonic()
                        listener.feed(sound[at:at + 1024], now)
                        if now - told >= .1:
                            told, audio.heard = now, (now, listener.report(now))
                            said["listened"] += 1
                            said["beats"] += audio.heard[1]["the beat"] is not None
        except Exception as exc:
            said["problem"] = f"{type(exc).__name__}: {exc}"
    threading.Thread(target=listen, daemon=True, name="Pulse audio analysis").start()
    return said


class SlowMoments:
    """What every thread of the program was doing at each frame that came after more than 48 ms (a late one: more than 60).

    One late frame in an hour could not be explained afterwards: the readings, one a minute, said only that there was one. The
    witnesses are small real-time programs that share nothing with Pulse: when one of them stood still at that moment, the
    computer stopped, not the program. They are for the report; no limit depends on them."""
    SLOW, KEPT = .048, 40

    def __init__(self, timing, minutes):
        import subprocess
        import threading
        from diagnose_lock import WITNESS
        self.moments, self.began, self.over, record = [], time.perf_counter(), False, timing.record
        self.witnesses = [subprocess.Popen([sys.executable, "-c", WITNESS, str(minutes * 60 + 60)], stdout=subprocess.PIPE, text=True,
                                           cwd=os.path.dirname(os.path.abspath(__file__)), close_fds=False) for _ in range(2)]

        def where(frame):
            places = []
            while frame is not None and len(places) < 6:
                places.append(f"{os.path.basename(frame.f_code.co_filename)}:{frame.f_lineno} {frame.f_code.co_name}")
                frame = frame.f_back
            return places

        def watched(now=None, routes=()):
            now = timing.clock() if now is None else now
            last = timing._last
            record(now, routes)
            if last is not None and now - last > self.SLOW and not self.over and len(self.moments) < self.KEPT:
                names = {t.ident: t.name for t in threading.enumerate()}
                self.moments.append((last, now, {names.get(i, "?"): where(f) for i, f in sys._current_frames().items() if i != threading.get_ident()}))
        timing.record = watched

    def report(self):
        stood = []
        for one in self.witnesses:
            one.terminate()
            for line in one.communicate()[0].splitlines():
                times = line.split()
                if len(times) == 2:
                    stood.append((float(times[0]), float(times[1])))
        return [{"minute": round((b - self.began) / 60, 2), "gap_ms": round((b - a) * 1000, 1), "threads": threads,
                 "witness_stood_still_ms": round(1000 * max((min(b, d) - max(a, c) for c, d in stood if c < b and d > a), default=0), 1)}
                for a, b, threads in self.moments]


def run(lights, minutes, with_music=False):
    import verify_hardware_output as v

    def patch(app, n):
        from enterprise_pool import EnterprisePatch
        app.patch = EnterprisePatch()
        found = mc.build(app.patch, n)
        app.refresh_table()
        return found
    v.build_patch, v.LoopbackReceivers = patch, mc.Nodes
    here = os.path.dirname(os.path.abspath(__file__))
    r = {"lights": lights, "minutes": minutes, "source": q.source(here), "errors": [], "samples": [], "memory": [], "actions": {}, "blackout_checks": 0, "blackout_failures": 0}
    rig = v.Rig(lights)
    app, root, slow = rig.app, rig.root, None
    try:
        r["universes"] = len(rig.universes)
        width = math_columns(lights)
        for i, f in enumerate(app.patch.fixtures.values()):              # hung in rows, so that the 3D stage has work to do
            app.positions[f.name] = (i % width + .5) / width, (i // width + .5) / (lights // width + 1)
            app.mounts[f.name] = 4.5, 0.0, "Truss"
        for slot, level in ((0, 60), (1, 220)):
            app.cues[1, slot] = {n: {k: level if k in ("Dimmer", "Red", "Green", "Blue") else x for k, x in values.items()} for n, values in app.patch.levels.items()}
            app.cue_names[1, slot], app.cue_timing[1, slot] = f"Cue {slot}", {"fade_in": 3.0, "fade_out": 3.0}
        rig.heads = [n for n in app.patch.fixtures if n.startswith("Head")]
        app.stage_view.set("3D")
        for _ in range(3):
            root.update()                                                # the window is drawn before anybody can switch Output on
        rig.start()
        live, session = app.live_output, app.live_output.session
        slow = SlowMoments(session.timing, minutes)
        names, path = list(app.patch.fixtures), os.path.join(tempfile.mkdtemp(), "endurance.json")
        submitted, submit = [0], session.submit_frames

        def counted(frames):
            submitted[0] += 1
            return submit(frames)
        session.submit_frames = counted
        import threading
        quiet = threading.Event()
        heard = music(app, quiet) if with_music else None
        followed = {"dimmed": 0, "coloured": 0, "looks": 0}
        rig.receivers.ask("reset")
        began, state = time.monotonic(), {"step": 0, "page": 0, "stall": 0.0, "worst": 0.0, "last": time.perf_counter(), "minute": 0, "sets": 0, "cpu": time.process_time(), "at": time.monotonic()}
        watch = q.HostWatch()

        def pulse():
            now = time.perf_counter()
            state["stall"], state["last"] = max(state["stall"], now - state["last"]), now
            root.after(10, pulse)

        def dark():
            """Blackout was pressed 200 ms ago: every byte must be the home frame's."""
            home, sent = session.plan.safe_frames(), session.last_written_frames
            r["blackout_checks"] += 1
            if any(sent.get(u) != frame for u, frame in home.items()):
                r["blackout_failures"] += 1
            app.set_black(False)

        def act():
            what = ACTIONS[state["step"] % len(ACTIONS)]
            state["step"] += 1
            r["actions"][what] = r["actions"].get(what, 0) + 1
            try:
                if what == "page":
                    caption, label = PAGES[state["page"] % len(PAGES)]
                    state["page"] += 1
                    app.select_workspace(caption, label.partition(":")[0])
                elif what == "go":
                    app.go_cue((1, state["step"] // 5 % 2))
                elif what == "camera":
                    app.stage_orbit = (app.stage_orbit[0] + 7) % 360 - 180, 15 + state["step"] % 40
                elif what == "master":
                    app.master.set(100 if state["step"] % 20 < 10 else 70)
                elif what == "select":
                    app.set_selection(names[state["step"] % 50::50])
                elif what == "effect":
                    layer = app.effects.layers[0]
                    app.effects.update(layer.id, rate=.2 + state["step"] % 5 / 10)
                else:
                    app.set_black(True)
                    root.after(200, dark)
                if state["step"] % 150 == 0:                             # every five minutes
                    app.write_project(path)
                    r["actions"]["save"] = r["actions"].get("save", 0) + 1
            except Exception as exc:
                r["errors"].append(f"{what}: {type(exc).__name__}: {exc}"[:200])
            if heard is not None:
                app.music.give_back()                                    # every step of this operator would stop the following for 30 s
                followed["looks"] += 1
                followed["dimmed"] += app.music._share < .999
                followed["coloured"] += app.music._colour is not None
            root.after(2000, act)

        def reading():
            counts, missing, foreign = rig.receivers.ask("report")
            timing, now = session.timing.summary(), time.monotonic()
            large = app.large_stages.get(app.stage) if hasattr(app, "large_stages") else None
            r["samples"].append({"minute": round((now - began) / 60, 2), "memory_mb": q.memory_mb()[0], "others_percent": watch.others(), "late": timing["late"], "dropped": timing["dropped"],
                                 "max_interval_ms": timing["max_interval_ms"], "write_errors": timing["write_errors"], "network_packets": sum(counts.values()), "network_missing": missing, "network_from_others": foreign,
                                 "new_values_a_second": round((submitted[0] - state["sets"]) / max(.001, now - state["at"]), 1), "cpu_percent": round((time.process_time() - state["cpu"]) / max(.001, now - state["at"]) * 100, 1),
                                 "window_pause_ms": round(state["stall"] * 1000, 1), "stage_ms": round(large.took * 1000, 1) if large else None, "stage_detail": large._detail().name if large else None, "output_running": live.running})
            state.update(sets=submitted[0], cpu=time.process_time(), at=now, worst=max(state["worst"], state["stall"]), stall=0.0)
            print(json.dumps(r["samples"][-1]), flush=True)
        def memory():
            if state["page"]:
                r["memory"].append([round((time.monotonic() - began) / 60, 2), PAGES[(state["page"] - 1) % len(PAGES)][1], q.memory_mb()[0]])
            root.after(5000, memory)
        take = q.keep_reading(root.after, reading, r["errors"], minutes)
        memory()
        take()
        pulse()
        root.after(1000, act)
        r["mean_cpu_percent"] = rig.run(minutes * 60 + .5)
        r["elapsed_minutes"], r["readings_missed"] = round((time.monotonic() - began) / 60, 2), take.missed
        timing = session.timing.summary()
        slow.over = True                                                 # from here on this tool itself starts programs
        counts, missing, foreign = rig.receivers.ask("report")
        r.update({"frames": timing["frames"], "late": timing["late"], "dropped": timing["dropped"], "longest_gap_ms": timing["max_interval_ms"], "write_errors": timing["write_errors"], "rate_hz": timing["rate_hz"],
                  "network_packets": sum(counts.values()), "network_missing": missing, "window_pause_ms": round(max(state["worst"], state["stall"]) * 1000, 1), "output_running_at_end": live.running and live.session is session,
                  "message": live.message[:160], "new_values_a_second": round(submitted[0] / (r["elapsed_minutes"] * 60), 1), "source_at_end": q.source(here)})
        if heard is not None:
            quiet.set()
            r["music"] = {**heard, **followed}
            if heard["problem"]:
                r["errors"].append(f"listening: {heard['problem']}")
    finally:
        if slow is not None:
            r["slow_moments"] = slow.report()
        rig.close()
    return r


def math_columns(count):
    return max(1, round((count * 1.7) ** .5))


def memory_growth(r):
    """(page, MB): the last quarter of an hour against minutes 15 to 30, every page with itself, and of those the worst.

    Memory follows the page on the screen: with 16,384 lights 780 MB while the 3D stage shows and 505 MB on the others, given back each
    time. One reading a minute met other pages in one quarter than in the other: 38.9 MB of "growth" in a run whose mean rose by 3.4."""
    worst = None, None
    for page in sorted({p for _at, p, _mb in r["memory"]}):
        early = [mb for at, p, mb in r["memory"] if p == page and 15 <= at < 30]
        late = [mb for at, p, mb in r["memory"] if p == page and at >= r["minutes"] - 15]
        if not early or not late:
            return page, None                                  # a page without readings proves nothing
        more = round(statistics.median(late) - statistics.median(early), 1)
        if worst[1] is None or more > worst[1]:
            worst = page, more
    return worst


def limits(r):
    due = int(r["elapsed_minutes"] * 60 * 25)
    lines = [("length, minutes", r["elapsed_minutes"], f"at least {r['minutes']:g}", r["elapsed_minutes"] >= r["minutes"]),
             ("frames", r["frames"], f"at least 99 % of {due}", r["frames"] >= .99 * due), ("late frames", r["late"], "0", r["late"] == 0), ("dropped frames", r["dropped"], "0", r["dropped"] == 0),
             ("write errors", r["write_errors"], "0", r["write_errors"] == 0), ("packets missing at the receivers", r["network_missing"], "0", r["network_missing"] == 0),
             ("output ran to the end", r["output_running_at_end"], "yes", r["output_running_at_end"] is True), ("blackout checks", r["blackout_checks"], "at least 1", r["blackout_checks"] > 0),
             ("failed blackout checks", r["blackout_failures"], "0", r["blackout_failures"] == 0), ("errors in actions", len(r["errors"]), "0", not r["errors"]),
             ("longest window pause, ms", r["window_pause_ms"], f"at most {q.WINDOW_PAUSE_MS}", r["window_pause_ms"] <= q.WINDOW_PAUSE_MS),
             ("longest time without a reading, minutes", q.longest_without_reading(r), f"at most {q.READING_GAP_MINUTES:g}", q.longest_without_reading(r) <= q.READING_GAP_MINUTES)]
    if "music" in r:
        m = r["music"]
        lines += [("beat known, share of the time", round(m["beats"] / max(1, m["listened"]), 2), "at least 0.8", m["beats"] >= .8 * m["listened"]),
                  ("steps with coloured lights", m["coloured"], f"at least half of {m['looks']}", m["coloured"] >= .5 * m["looks"])]
    if r["minutes"] >= 60:
        page, growth = memory_growth(r)
        lines.append((f"memory growth, MB (the worst page: {page})", growth, f"at most {q.MEMORY_GROWTH_MB}", growth is not None and growth <= q.MEMORY_GROWTH_MB))
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--lights", type=int, required=True)
    parser.add_argument("--minutes", type=int, default=60)
    parser.add_argument("--music", action="store_true", help="listen to a made-up song all the time and let the lights follow it")
    parser.add_argument("--json")
    args = parser.parse_args()
    with q.Reserved(f"an endurance run of {args.minutes} minutes with {args.lights} lights"):
        r = run(args.lights, args.minutes, args.music)
    program, host = limits(r), q.host_limits(r)
    r["limits"], r["verdict"] = [list(line) for line in program + host], q.verdict(program, host)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as out:
            json.dump(r, out, indent=1)
    print("The program:\n" + q.table(program) + "\nThe computer and the source:\n" + q.table(host))
    for moment in r["slow_moments"]:
        print("slow moment: " + json.dumps(moment))
    print(f"{args.lights} lights, {args.minutes} minutes: {r['verdict']} (simulated)")
    return q.CODES[r["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
