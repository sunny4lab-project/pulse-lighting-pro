"""Continuous simulated service rehearsal (Phase 4): output on for longer than a service.

    verify_service_rehearsal.py [--minutes 150] [--fixtures 32] [--json out.json]

The rig is the isolated one of verify_hardware_output.py: USB universes go to mock widgets in this
process and network universes to 127.0.0.1. Nothing reaches a physical interface; no RDM is sent.

A scripted service runs in a loop for the whole time, on the real Tk main loop:
  the twelve service segments as cues (GO, Previous, HOLD / Resume), quick looks from the service
  template, effect layers added and stopped, group masters, blackout on and off (output must keep
  running), Save show with a backup every minute plus autosave snapshots, and remote commands over
  OSC on 127.0.0.1 (cue, master, blackout).
With --fault-every N the mock ENTTEC is unplugged for 3 s every N minutes: output must stop
writing and hold blackout (also when the operator presses Blackout off, GO or a quick look and a
remote sends a master change during the fault), reopen by itself when it is plugged back in still in blackout (never
the previous look), and the operator then releases blackout. Timing during a fault window is
counted separately; it is not mixed into the normal-operation figures.
Every minute it records DMX timing (late, dropped, longest interval, jitter, write errors), CPU,
memory, the longest Tk stall and the number of Tk widgets, so growth over time is visible.
The watchdog keeps its normal setting; nothing is relaxed. A fault is reported, never hidden.

The verdict (qualification.py) is strict: any late or dropped frame, a write error while the interface is plugged in, an
unplug test that is missing or did not recover, growing memory, a long pause or an error means FAILED (exit 1). The run
reserves the computer; when other programs were busy, or the source is not a clean commit, it is NOT QUALIFYING (exit 2).
"""
import argparse
import json
import os
import socket
import struct
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import rehearsal_measure as measure


def osc(address, tags="", *values):
    def text(value):
        data = value.encode() + b"\0"
        return data + b"\0" * (-len(data) % 4)
    packet = text(address) + text("," + tags)
    for kind, value in zip(tags, values):
        packet += struct.pack(">i" if kind == "i" else ">f", value)
    return packet


def widget_count(root):
    count, stack = 0, [root]
    while stack:
        widget = stack.pop()
        count += 1
        stack.extend(widget.winfo_children())
    return count


def load_real_show(rig, path):
    """Open a copy of a saved show in the isolated rig and answer the hold question as the owner did (0)."""
    import shutil
    from quick_output import save_hold
    app = rig.app
    copy = os.path.join(tempfile.mkdtemp(prefix="pulse-rehearsal-show-"), os.path.basename(path))
    shutil.copyfile(path, copy)
    app.set_black(True)
    app.patch.fixtures.clear()
    app.restore_project(copy, recovery=False, confirm=False)
    if not app.patch.fixtures:
        raise SystemExit(f"The show did not open: {path}")
    universes = sorted({f.universe for f in app.patch.fixtures.values()})
    from verify_hardware_output import FakeHardware
    rig.hardware, rig.universes, rig.heads = FakeHardware(universes), universes, list(app.patch.fixtures)
    app.hardware = rig.hardware
    rig.patcher.stop()
    from unittest import mock
    rig.patcher = mock.patch("hardware_drivers._open_serial", rig.hardware.open)
    rig.patcher.start()

    def start():
        app.set_black(True)
        app.select_workspace(rig.page, "Hardware")
        live = app.live_output
        if not live.start() and live.pending_holds:
            for item in list(live.pending_holds):
                save_hold(item["key"], 0, "rehearsal: the owner's recorded value")
            live.start()
        if not live.running:
            raise SystemExit(f"Output did not start: {live.message}")
        app.set_black(False)
        rig.run(2.0)
    rig.start = start


def light(rig, app):
    """{light: brightness} from the last frame of every universe, USB and network, also for lights without a dimmer and for bars."""
    return measure.light(app.patch.fixtures, measure.last_frames(rig))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--minutes", type=float, default=150)
    parser.add_argument("--fixtures", type=int, default=32)
    parser.add_argument("--json")
    parser.add_argument("--fault-every", type=float, default=0,
                        help="minutes between simulated USB unplug / replug faults (0: none)")
    parser.add_argument("--show", help="rehearse a COPY of this show (its fixtures, cues, fades and effects) instead of a made-up rig")
    parser.add_argument("--profiles", help="with --show: the operator's fixture_profiles folder (copied)")
    parser.add_argument("--studio", action="store_true", help="Phase 6: with the Stage Studio drawing moving scenes throughout")
    parser.add_argument("--window-work", action="store_true",
                        help="also resize the window and switch workspaces during playback, and blackout in the middle of a fade")
    parser.add_argument("--trace", action="store_true",
                        help="log each late frame and each operator action with its time, to find what lines up")
    args = parser.parse_args()

    import qualification
    with qualification.Reserved(f"a {args.minutes:g}-minute service rehearsal"):
        return rehearse(args, qualification)


def rehearse(args, qualification):
    source = qualification.source(HERE)
    print(json.dumps({"source": source}), flush=True)
    import verify_hardware_output as vho
    import service_template as st
    from output_stats import FrameTiming
    from show_recovery import save_snapshot

    if args.profiles:
        import shutil
        shutil.copytree(args.profiles, os.path.join(vho.CONFIG, "PulseLightingPro", "fixture_profiles"), dirs_exist_ok=True)
    rig = vho.Rig(args.fixtures)
    app, root = rig.app, rig.root
    if args.show:
        load_real_show(rig, args.show)
        args.fixtures = len(app.patch.fixtures)
    folder = tempfile.mkdtemp(prefix="pulse-rehearsal-")
    show = os.path.join(folder, "Rehearsal.json")
    names = list(app.patch.fixtures)
    template = st.defaults()
    keys = st.cue_slots(len(template["segments"]))
    if args.show:
        keys = []                                # the show brings its own cues, fades and effects
    # The service order as cues (recorded in this temporary rig only).
    for key, look in zip(keys, template["segments"]):
        for name in names:
            app.patch.levels[name].update(st.look_values(look, app.patch.levels[name]))
        app._record_cue(*key)
        app.cue_names[key] = look["name"]
        app.cue_timing[key] = {"fade_in": min(look["fade"], 2.0), "fade_out": min(look["fade"], 2.0)}
    app.write_project(show)
    app.autosave_project = show
    if not args.show:
        app.groups.configure(values=["All", "Front", "Rear"])
    masters = sorted({f.group for f in app.patch.fixtures.values()}) if args.show else ["Front"]
    port = app.osc_input.start(0)
    sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    write_errors = measure.WriteErrors(f"U{rig.universes[0]}", "USB device removed", lambda: rig.hardware.widgets["mock-enttec"].unplugged)
    write_errors.listen(FrameTiming)
    rig.start()
    live = app.live_output
    session = live.session
    write_errors.expected, write_errors.unexpected = 0, []
    base = os.path.splitext(args.json)[0] if args.json else os.path.join(folder, "rehearsal")
    here = [f for f in app.patch.fixtures.values() if f.universe == rig.universes[0]]
    witness = measure.FrameWitness(rig.hardware.widgets["mock-enttec"], here, base + ".frames.bin")
    session.timing = type(session.timing)(session.interval)
    interval = session.interval
    watch = qualification.HostWatch()
    looks = template["looks"]
    trace = []
    if args.trace:
        timing = session.timing
        original = timing.record

        def record(now=None, routes=()):
            before = timing._last
            original(now, routes)
            if before is not None and timing._last - before > 1.5 * timing.target:
                trace.append((round(time.monotonic() - began, 3), "LATE", round((timing._last - before) * 1000, 1)))
        timing.record = record
    state = {"step": 0, "last": time.perf_counter(), "stall": 0.0, "stall_minute": 0.0, "errors": [],
             "counts": {}, "blackout_checks": 0, "blackout_failures": 0, "faults": [], "seen_lit": set(), "long_pauses": []}
    samples = []
    began, started_at = time.monotonic(), time.time()
    end = began + args.minutes * 60

    def pulse():
        now = time.perf_counter()
        gap = now - state["last"]
        if gap > .4 and len(state["long_pauses"]) < 200:     # to find the cause: when, and what was done before
            state["long_pauses"].append({"at_s": round(time.monotonic() - began, 1), "ms": round(gap * 1000), "after": state.get("doing"),
                                         "ms_in_action": state.get("doing_ms")})
        state["stall"] = max(state["stall"], gap)
        state["stall_minute"] = max(state["stall_minute"], gap)
        state["last"] = now
        root.after(10, pulse)

    actions = ("go", "look", "go", "effect", "group", "go", "remote", "blackout", "go", "hold",
               "look", "previous", "remote_cue", "stop_effects", "go", "master")
    if args.window_work:
        actions += ("resize", "workspace", "go", "fade_blackout", "workspace", "resize", "go", "layers")
    pages = list(app.nav_buttons)
    sizes = ("1280x720", "1536x960", "1366x768", "1776x1000")

    def act():
        step = state["step"]
        state["step"] += 1
        kind = actions[step % len(actions)]
        started = time.perf_counter()
        note_session()
        if state["in_fault"]:                     # an injected fault is being checked: stand by
            if time.monotonic() < end:
                root.after(2500, act)
            return
        try:
            if not live.running:
                state["faults"].append({"at_s": round(time.monotonic() - began), "message": live.message})
                if not live.start():                      # an operator would press Output again
                    raise RuntimeError(f"output did not restart: {live.message}")
            if kind == "go":
                app.go_next_cue()
            elif kind == "previous":
                app.go_previous_cue()
            elif kind == "hold":
                app.hold_cue()
                root.after(700, app.hold_cue)            # resume
            elif kind == "look":
                st.apply_look(app, looks[step % len(looks)] if looks[step % len(looks)]["name"] != "Blackout"
                              else looks[0])
            elif kind == "effect":
                app.effects.add(("Circle", "Wave", "Color Chase")[step % 3], names[: max(1, len(names) // 2)])
                while len(app.effects.layers) > 4:
                    app.effects.remove(app.effects.layers[0].id)
            elif kind == "stop_effects":
                st.apply_look(app, next(l for l in looks if l["name"] == "Static look"))
            elif kind == "group":
                app.group_masters[masters[step % len(masters)]] = (0, 50, 100)[step % 3]
            elif kind == "master":
                app.master.set((100, 80, 100, 60)[step % 4])
            elif kind == "blackout":
                state["seen_lit"].update(n for n, value in light(rig, app).items() if value)
                app.set_black(True)
                state["blackout_checks"] += 1
                state["blackout_pending"] = True

                def check_and_restore():
                    if state["in_fault"]:
                        # An injected fault began after this blackout: the fault check owns the
                        # blackout now (found in the 110-minute run: releasing it here raced the check).
                        state["blackout_checks"] -= 1
                        state["blackout_pending"] = False
                        return
                    try:
                        lit = [n for n, value in light(rig, app).items() if value]
                        if not (live.running and app.patch.blackout) or lit:
                            state["blackout_failures"] += 1
                            state["errors"].append(f"blackout left light on {lit[:3]}")
                    finally:
                        app.set_black(False)
                        state["blackout_pending"] = False
                root.after(1500, check_and_restore)
            elif kind == "resize":
                root.geometry(sizes[step % len(sizes)] + "+0+0")
            elif kind == "workspace":
                app.select_mode("Live") if step % 5 == 0 else app.nav_buttons[pages[step % len(pages)]].invoke()
            elif kind == "layers":                    # movement, colour and intensity at the same time
                for shape, rate, depth in (("Wave", .15, 15), ("Color Wave", .1, 60), ("Pulse", .1, 25)):
                    app.effects.add(shape, names, rate=rate, depth=depth)
                while len(app.effects.layers) > 5:
                    app.effects.remove(app.effects.layers[0].id)
            elif kind == "fade_blackout":             # blackout while a cue fades: dark at once, and it stays dark
                app.go_next_cue()
                state["blackout_pending"] = True

                def mid_fade():
                    state["seen_lit"].update(n for n, value in light(rig, app).items() if value)
                    app.set_black(True)
                    state["blackout_checks"] += 1
                    state["counts"]["blackout_mid_fade"] = state["counts"].get("blackout_mid_fade", 0) + 1
                    root.after(250, after_blackout)

                def after_blackout():
                    lit = [n for n, value in light(rig, app).items() if value]
                    if not live.running or not app.patch.blackout or lit:
                        state["blackout_failures"] += 1
                        state["errors"].append(f"blackout in a fade left light on {lit[:3]}")
                    app.set_black(False)
                    state["blackout_pending"] = False
                root.after(500, mid_fade)
            elif kind == "remote":
                sender.sendto(osc("/pulse/master/90"), ("127.0.0.1", port))
            elif kind == "remote_cue":
                sender.sendto(osc("/pulse/cue", "ii", 1, 1 + step % 10), ("127.0.0.1", port))
        except Exception as exc:
            state["errors"].append(f"{kind}: {exc}")
        state["counts"][kind] = state["counts"].get(kind, 0) + 1
        state["doing"], state["doing_ms"] = f"{kind} (step {step})", round((time.perf_counter() - started) * 1000)
        if args.trace:
            trace.append((round(time.monotonic() - began, 3), kind, round((time.perf_counter() - started) * 1000, 1)))
        if time.monotonic() < end:
            root.after(2500, act)

    fault_log = []
    state["in_fault"] = False

    def fault():
        if state.get("blackout_pending"):
            root.after(500, fault)                # let a running blackout check finish first
            return
        widget = rig.hardware.widgets["mock-enttec"]
        timing = live.session.timing if live.session is not None else session.timing
        errors_before, unplugged_at = combined()["write_errors"], time.monotonic()
        record = {"at_min": round((time.monotonic() - began) / 60, 1), "late_before": timing.late}
        state["in_fault"] = True
        widget.unplugged = True
        rig.hardware.plugged = False

        alone = bool(getattr(live.session, "independent", False))       # several lines: only this one goes, the others go on
        record["independent"] = alone
        others_before = rig.hardware.widgets["mock-dmxking"].packets + sum(rig.receivers.counts.values())

        def operator_during_fault():
            # The operator (and a remote) try to bring the look back while the interface is gone:
            # release Blackout, GO, a quick look. None of these may release blackout.
            app.set_black(False)
            app.go_next_cue()
            st.apply_look(app, looks[0])
            sender.sendto(osc("/pulse/master/100"), ("127.0.0.1", port))
            root.after(200, lambda: record.__setitem__("blackout_after_manual_commands", bool(app.patch.blackout)))

        def check_unplugged():
            record["stopped_or_waiting"] = bool((not live.running) or getattr(live, "waiting", False))
            record["blackout_held"] = bool(app.patch.blackout)
            if alone:
                record["only_this_line_lost"] = bool(live.running and [l.universes for l in live.session.lost_lines()] == [(rig.universes[0],)])
                record["others_went_on"] = rig.hardware.widgets["mock-dmxking"].packets + sum(rig.receivers.counts.values()) - others_before > 50
            record["message"] = str(live.message)[:120]
            widget.unplugged = False
            rig.hardware.plugged = True
            root.after(3000, check_replugged)

        def check_replugged():
            record["reopened"] = bool(live.running and not getattr(live, "waiting", False))
            record["still_blackout_after_reopen"] = bool(app.patch.blackout)
            record["ok"] = (record["stopped_or_waiting"] and record["blackout_held"] and record["reopened"]
                            and record["still_blackout_after_reopen"]
                            and record.get("blackout_after_manual_commands") is True)
            if alone:
                lines = live.session.dark_lines() if live.session is not None else []
                here = {n: f for n, f in app.patch.fixtures.items() if f.universe == rig.universes[0]}
                record["back_and_dark"] = [l.universes for l in lines] == [(rig.universes[0],)] and not any(measure.light(here, measure.last_frames(rig)).values())
                record["ok"] = bool(record["only_this_line_lost"] and record["others_went_on"] and record["reopened"] and record["back_and_dark"])
                live.release_lines()                 # the operator releases the line that came back
            app.set_black(False)                     # the operator releases blackout
            now_timing = live.session.timing if live.session is not None else session.timing
            record["late_in_fault_window"] = now_timing.late - record["late_before"] \
                if now_timing is timing else None
            state["in_fault"] = False
            record["write_errors_in_window"] = combined()["write_errors"] - errors_before
            record["window_s"] = round(time.monotonic() - unplugged_at, 1)
            fault_log.append(record)
            if args.trace:
                trace.append((round(time.monotonic() - began, 3), "fault", record["ok"]))
        root.after(1500, operator_during_fault)
        root.after(3000, check_unplugged)
        plan_fault()

    def save():
        started = time.perf_counter()
        try:
            app.save_show()
            save_snapshot(show, app.write_project, 5)
            state["counts"]["save"] = state["counts"].get("save", 0) + 1
            state["doing"], state["doing_ms"] = "save", round((time.perf_counter() - started) * 1000)
        except Exception as exc:
            state["errors"].append(f"save: {exc}")
        if args.trace:
            trace.append((round(time.monotonic() - began, 3), "save", round((time.perf_counter() - started) * 1000, 1)))
        if time.monotonic() < end:
            root.after(60000, save)
    planned = qualification.unplug_times(args.minutes, args.fault_every)
    faults_requested = len(planned)

    def plan_fault():
        if planned:                                          # counted from the start, so that no delay adds up
            root.after(max(1, round((began + planned.pop(0) * 60 - time.monotonic()) * 1000)), fault)
    plan_fault()

    # Each reopen after a fault starts a new output session with its own counters: keep them all.
    sessions = [session]

    def note_session():
        if live.session is not None and live.session is not sessions[-1]:
            sessions.append(live.session)

    def combined():
        note_session()
        return qualification.combine_sessions([item.timing.summary() for item in sessions])

    def reading():
        witness.flush()
        if args.trace:
            trace.append((round(time.monotonic() - began, 3), "sample", 0))
        timing = combined()
        memory, memory_kind = qualification.memory_mb()
        samples.append({"minute": round((time.monotonic() - began) / 60, 1), "memory_mb": memory, "memory_kind": memory_kind,
                        "others_percent": watch.others(), "widgets": widget_count(root),
                        "late": timing["late"], "dropped": timing["dropped"],
                        "max_interval_ms": timing["max_interval_ms"], "jitter_ms": timing["jitter_ms"],
                        "write_errors": timing["write_errors"], "rate_hz": timing["rate_hz"],
                        "tk_stall_ms": round(state["stall_minute"] * 1000, 1), "output_running": live.running,
                        "effects": len(app.effects.layers)})
        state["stall_minute"] = 0.0
        print(json.dumps(samples[-1]), flush=True)

    def callback_failed(kind, exc, trace_back):
        """Anything that fails inside the window's own callbacks is an error of the run, not only a line in the log."""
        state["errors"].append(f"callback: {kind.__name__}: {exc}")
        traceback.print_exception(kind, exc, trace_back)
    root.report_callback_exception = callback_failed
    sample = qualification.keep_reading(root.after, reading, state["errors"], round(args.minutes))

    studio_pictures = [0]

    def studio(step=0):
        """--studio: the Stage Studio draws two moving scenes at best quality, from another side every 5 s, all the time."""
        import scene_suggest
        import stage_studio
        window = stage_studio.open_studio(app)
        if step == 0:
            window.compare = True
            original = window.worker.poll
            window.worker.poll = lambda: (studio_pictures.__setitem__(0, studio_pictures[0] + bool(window.worker.waiting)), original())
        window.data["render"]["quality"] = "Best"
        window.show_suggestions(scene_suggest.generate(("Fast praise", "Slow praise")[step % 2], scene_suggest.rig_of(app)))
        window.look_from(*stage_studio.VIEWPOINTS[step % len(stage_studio.VIEWPOINTS)][1:])
        if time.monotonic() < end:
            root.after(5000, lambda: studio(step + 1))

    if args.studio:
        root.after(3000, studio)
    root.after(10, pulse)
    root.after(500, act)
    root.after(60000, save)
    root.after(1, sample)
    cpu = rig.run(args.minutes * 60 + 2)
    elapsed, ended_at = (time.monotonic() - began) / 60, time.time()
    witness.flush()
    timing = combined()
    nothing = {"memory_mb": None, "memory_kind": None, "widgets": None, "minute": None}
    first, last = (samples[0], samples[-1]) if samples else (nothing, nothing)
    result = {
        "minutes": args.minutes, "fixtures": args.fixtures, "universes": len(rig.universes),
        "cpu_percent_mean": cpu, "frames": timing["frames"], "dmx_late": timing["late"],
        "dmx_dropped": timing["dropped"], "dmx_max_interval_ms": timing["max_interval_ms"],
        "dmx_jitter_ms": timing["jitter_ms"], "dmx_rate_hz": timing["rate_hz"],
        "output_sessions": timing["sessions"],
        "write_errors": timing["write_errors"], "write_errors_expected": write_errors.expected,
        "write_errors_unexpected": write_errors.unexpected[:50], "frame_interval_s": interval, "started_at": started_at, "ended_at": ended_at,
        "process": os.getpid(), "long_pauses": state["long_pauses"], "processors": os.cpu_count(), "readings": len(samples), "readings_missed": sample.missed,
        "lights_judged_in_blackout": len(light(rig, app)), "lights_never_seen_lit": sorted(set(light(rig, app)) - state["seen_lit"]),
        "output_faults": state["faults"],
        "output_running_at_end": live.running, "tk_longest_stall_ms": round(state["stall"] * 1000, 1),
        "elapsed_minutes": round(elapsed, 2), "frames_due": int((elapsed * 60 - sum(f["window_s"] for f in fault_log)) / interval),
        "faults_requested": faults_requested,
        "memory_mb_start": first["memory_mb"], "memory_mb_end": last["memory_mb"], "last_reading_minute": last["minute"], "memory_kind": first["memory_kind"],
        "source": source, "source_at_end": qualification.source(HERE),
        "widgets_start": first["widgets"], "widgets_end": last["widgets"],
        "blackout_checks": state["blackout_checks"], "blackout_failures": state["blackout_failures"],
        "actions": state["counts"], "errors": state["errors"][:50], "error_count": len(state["errors"]),
        "injected_faults": fault_log, "injected_faults_ok": all(f.get("ok") for f in fault_log),
        "late_in_fault_windows": sum(f.get("late_in_fault_window") or 0 for f in fault_log),
        "studio": bool(args.studio), "studio_polls_with_work": studio_pictures[0],
        "trace": trace, "loopback_sequence_errors": rig.receivers.sequence_errors, "timing_clean": timing["late"] == 0
        and timing["dropped"] == 0, "samples": samples,
        "isolation": "mock USB widgets in-process and Art-Net/sACN to 127.0.0.1; no physical output",
    }
    rig.close()
    program, host = qualification.rehearsal_limits(result), qualification.host_limits(result)
    verdict = result["verdict"] = qualification.verdict(program, host)
    result["limits"] = [{"what": n, "value": v, "limit": l, "met": m is True} for n, v, l, m in [*program, *host]]
    if args.json:
        with open(args.json, "w", encoding="utf-8") as out:
            json.dump(result, out, indent=1)
    summary = {k: v for k, v in result.items() if k not in ("samples", "limits")}
    print(json.dumps(summary, indent=1))
    print("The program:\n" + qualification.table(program))
    print("The computer and the source:\n" + qualification.table(host))
    print(f"Service rehearsal {verdict} (simulated; mock USB and loopback only)")
    return qualification.CODES[verdict]


if __name__ == "__main__":
    sys.exit(main())
