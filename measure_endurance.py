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


def run(lights, minutes):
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
    app, root = rig.app, rig.root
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
        names, path = list(app.patch.fixtures), os.path.join(tempfile.mkdtemp(), "endurance.json")
        submitted, submit = [0], session.submit_frames

        def counted(frames):
            submitted[0] += 1
            return submit(frames)
        session.submit_frames = counted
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
        counts, missing, foreign = rig.receivers.ask("report")
        r.update({"frames": timing["frames"], "late": timing["late"], "dropped": timing["dropped"], "longest_gap_ms": timing["max_interval_ms"], "write_errors": timing["write_errors"], "rate_hz": timing["rate_hz"],
                  "network_packets": sum(counts.values()), "network_missing": missing, "window_pause_ms": round(max(state["worst"], state["stall"]) * 1000, 1), "output_running_at_end": live.running and live.session is session,
                  "message": live.message[:160], "new_values_a_second": round(submitted[0] / (r["elapsed_minutes"] * 60), 1), "source_at_end": q.source(here)})
    finally:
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
    if r["minutes"] >= 60:
        page, growth = memory_growth(r)
        lines.append((f"memory growth, MB (the worst page: {page})", growth, f"at most {q.MEMORY_GROWTH_MB}", growth is not None and growth <= q.MEMORY_GROWTH_MB))
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--lights", type=int, required=True)
    parser.add_argument("--minutes", type=int, default=60)
    parser.add_argument("--json")
    args = parser.parse_args()
    with q.Reserved(f"an endurance run of {args.minutes} minutes with {args.lights} lights"):
        r = run(args.lights, args.minutes)
    program, host = limits(r), q.host_limits(r)
    r["limits"], r["verdict"] = [list(line) for line in program + host], q.verdict(program, host)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as out:
            json.dump(r, out, indent=1)
    print("The program:\n" + q.table(program) + "\nThe computer and the source:\n" + q.table(host))
    print(f"{args.lights} lights, {args.minutes} minutes: {r['verdict']} (simulated)")
    return q.CODES[r["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
