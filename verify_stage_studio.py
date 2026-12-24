"""Phase 6: Stage Studio beside a live show (simulated interface only; nothing reaches a real one, no photo leaves this computer).

    verify_stage_studio.py SHOW.json [--profiles DIR] [--json out.json]

  1. A steady look runs to the mock ENTTEC. For as long as that lasts everything in the studio is used: photos, finding, zones,
     parts, scenes, sequences, partial redo, undo, every view. EVERY frame sent must be byte for byte the same, the show must
     be the same, and whatever would change the show must be refused.
  2. The program is killed (SIGKILL) with unsaved studio work; the recovery copy must hold it and open.
  3. Processor, graphics chip, memory, pace of the pictures and the longest pause of the window: without the studio, and with it
     drawing two moving scenes without a break, by graphics chip and by processor only.
"""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
DIMS = (12.0, 8.0, 5.0)


class NoReceivers:
    """This check has no network universe, so it leaves the Art-Net and sACN ports alone (another check may hold them)."""
    sequence_errors, counts, frames = 0, {}, {}

    def close(self):
        pass


def make_rig(show, profiles):
    import verify_hardware_output as vho
    from verify_service_rehearsal import load_real_show
    vho.LoopbackReceivers = NoReceivers
    if profiles:
        shutil.copytree(profiles, os.path.join(vho.CONFIG, "PulseLightingPro", "fixture_profiles"), dirs_exist_ok=True)
    rig = vho.Rig(4)
    load_real_show(rig, show)
    return rig


def drawn_photo(folder, orbit=(0, 14), name="stage.png"):
    """A drawn stage whose truth is known, eight lamps on a truss."""
    from PIL import Image, ImageDraw
    from stage3d import Camera
    camera = Camera(DIMS, 1600, 1000, orbit)
    see = lambda p: camera.project(p)[:2]
    picture = Image.new("RGB", (1600, 1000), (34, 33, 36))
    draw = ImageDraw.Draw(picture)
    draw.polygon([see(p) for p in ((0, 0, 0), (12, 0, 0), (12, 8, 0), (0, 8, 0))], fill=(96, 66, 44))
    draw.polygon([see(p) for p in ((0, 8, 0), (12, 8, 0), (12, 8, 5), (0, 8, 5))], fill=(74, 40, 46))
    draw.line([see((.6, 6.5, 4.5)), see((11.4, 6.5, 4.5))], fill=(150, 152, 158), width=5)
    for i in range(8):
        u, v = see((1.6 + 1.257 * i, 6.5, 4.2))
        draw.ellipse([u - 7, v - 7, u + 7, v + 7], fill=(255, 250, 235))
    path = os.path.join(folder, name)
    picture.save(path)
    return path, see


def click(studio, point):
    import types
    pane, k = studio.panes[0], studio.panes[0].w / studio.photo["size"][0]
    studio.press(types.SimpleNamespace(x=pane.x + point[0] * k, y=pane.y + point[1] * k))
    studio.release()


def wait(rig, ready, seconds=20):
    end = time.monotonic() + seconds
    while not ready():
        if time.monotonic() > end:
            raise SystemExit("Nothing happened: " + rig.app.stage_studio.status.cget("text"))
        rig.run(.05)


def mark(rig, studio, path, see):
    count = len(studio.data["photos"])
    studio.show_step("Photos")
    studio.add_photo(path)
    wait(rig, lambda: len(studio.data["photos"]) > count)
    rig.run(.3)
    for corner in ((0, 0, 0), (12, 0, 0), (12, 8, 0), (0, 8, 0)):
        click(studio, see(corner))
    studio.height.set("5")
    studio.above.set("back left")
    for corner in ((0, 8, 5), (12, 8, 5)):
        click(studio, see(corner))
    assert studio.stage is not None, studio.status.cget("text")


def use_everything(rig, studio, folder):
    """Every function of the studio, while output runs. Returns what was refused."""
    app, refused = rig.app, []
    path, see = drawn_photo(folder)
    mark(rig, studio, path, see)
    studio.look_flat("floor"), rig.run(.3), studio.look_flat(None)
    studio.show_step("Find")
    studio.height.set("4.2")
    studio.find_spots()
    wait(rig, lambda: len(studio.found) >= 8)
    studio.find_shapes()
    rig.run(1)
    studio.link_item(studio.found[0], next(iter(app.patch.fixtures)))
    studio.change_item(studio.found[0], linked="confirmed")
    studio.use_found()
    studio.accept_places()
    refused.append(("place lights", studio.message_text.get()))
    studio.forget_places()
    studio.use_areas()
    studio.set_mode("zone")
    click(studio, see((6, 3, 0)))
    studio.data["zones"][0]["fixtures"] = list(app.patch.fixtures)[:2]
    studio.new_part()
    for part in ("Fast praise", "Deep worship", "Conference"):
        studio.part.set(part)
        studio.show_step("Scenes")
        studio.generate()
        rig.run(.4)
        for aspect in ("Colours", "Movement", "Brightness"):
            studio.again(studio.scenes[0], aspect)
            rig.run(.1)
        studio.change_words.set("a bit warmer and dimmer")
        studio.change_in_words(studio.scenes[1])
        studio.keep(studio.scenes[0])
        studio.make_sequence(studio.scenes[0])
        studio.play_sequence()
        studio.advance_sequence(studio.running[1] + 1000)
        rig.run(.3)
        for what, call in (("add as cue", lambda: studio.add(studio.scenes[0])), ("add a sequence", studio.add_sequence),
                           ("to Programmer", lambda: studio.hand_over(studio.scenes[0]))):
            studio.tell("")
            call()
            refused.append((what, studio.message_text.get()))
        studio.show_step("Check")
        rig.run(.1)
    for request in ("Create a slow blue and purple worship scene", "Keep the pastor illuminated while dimming the rest of the stage"):
        studio.brief.set(request)
        studio.suggest()
        rig.run(.2)
    studio.toggle_compare(), rig.run(.4), studio.toggle_compare()
    for key in sorted(app.cues)[:4]:
        studio.look_at(studio.cue_words(key), key)
        rig.run(.2)
    studio.look_at("What the console shows now", None)
    from studio_scene_steps import VIEWPOINTS
    for _name, orbit, zoom in VIEWPOINTS:
        studio.look_from(orbit, zoom)
        rig.run(.2)
    for flat in ("Top", "Front"):
        studio.look_from((0, 12), 1.0, flat)
        rig.run(.2)
    studio.set_wear(True), studio.set_cover(True), rig.run(.4), studio.set_cover(False)
    for _ in range(12):
        studio.undo()
    for _ in range(6):
        studio.redo()
    rig.run(.3)
    return refused


def unchanged(show, profiles, folder):
    import stage_studio
    import verify_hardware_output as vho
    rig = make_rig(show, profiles)
    app = rig.app
    rig.start()
    app.effects.load([])
    first = sorted(app.cues)[0]
    app.go_cue(first)
    rig.run(8)                                             # its fade is over
    app.effects.load([])                                   # a still look, so that any foreign value shows
    rig.run(1.5)
    frames, original = {}, vho.MockWidget.write

    def write(self, data):
        if data[1] == 6:
            frames[bytes(data[5:517])] = frames.get(bytes(data[5:517]), 0) + 1
        return original(self, data)
    vho.MockWidget.write = write
    before = app.programmer_state(), dict(app.positions), dict(app.mounts), dict(app.stage_calibrations), app.active_cue
    combined = lambda: app.live_output.session.timing.summary()
    late = combined()["late"]
    studio = stage_studio.open_studio(app)
    rig.run(1)
    refused = use_everything(rig, studio, folder)
    studio.close()
    rig.run(1)
    after = app.programmer_state(), dict(app.positions), dict(app.mounts), dict(app.stage_calibrations), app.active_cue
    timing = combined()
    result = {"frames": sum(frames.values()), "different_frames": len(frames), "show_unchanged": before == after,
              "refused": [r for r in refused], "all_refused": all("output off" in words for _what, words in refused),
              "late": timing["late"] - late, "output_running": app.live_output.running}
    vho.MockWidget.write = original
    rig.close()
    return result


def child_play(show, profiles):
    """Child of the crash check: unsaved studio work, then wait to be killed."""
    import stage_studio
    rig = make_rig(show, profiles)
    app = rig.app
    app.write_project(show)
    app.autosave_project, app.autosave_due = show, None
    app.autosave_seconds.set(15)
    studio = stage_studio.open_studio(app)
    rig.run(1)
    path, see = drawn_photo(os.path.dirname(show))
    mark(rig, studio, path, see)
    studio.set_mode("zone")
    click(studio, see((6, 3, 0)))
    studio.new_part()
    studio.generate()
    studio.keep(studio.scenes[0])
    print("WORKED", flush=True)
    while True:
        rig.run(1)
        if os.path.isdir(show + ".recovery") and any(n.startswith("snapshot-") for n in os.listdir(show + ".recovery")):
            print("AUTOSAVED", flush=True)


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def crash(show, profiles, folder):
    from show_recovery import snapshots
    copy = os.path.join(folder, "Crash.json")
    shutil.copyfile(show, copy)
    process = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--child", copy, "--profiles", profiles or ""],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lines, end = [], time.monotonic() + 90
    while time.monotonic() < end:
        line = process.stdout.readline()
        lines.append(line.strip())
        if line.startswith("AUTOSAVED") or not line:
            break
    worker = subprocess.run(["pgrep", "-P", str(process.pid)], capture_output=True, text=True).stdout.split()
    process.send_signal(signal.SIGKILL)
    process.wait()
    if not lines[-1].startswith("AUTOSAVED"):
        raise SystemExit("The crash check did not get as far as an autosave: " + " | ".join(lines[-8:]))
    time.sleep(2)
    left = [p for p in worker if alive(int(p))]
    import studio_layout
    from show_project import load_show
    newest = str(max(snapshots(copy + ".recovery"), key=lambda p: os.stat(p).st_mtime))
    fixtures = load_show(newest)[0].fixtures                 # it opens
    with open(newest, encoding="utf-8") as source:
        stage = json.load(source)["stage"]
    dims = next(tuple(v) for k, v in stage.items() if k.startswith("dim"))
    data = studio_layout.load(newest, dims, fixtures)
    return {"photos": len(data["photos"]), "corners": len(data["photos"][0]["corners"]), "zones": len(data["zones"]),
            "parts": len(data["structures"]), "kept_scenes": len(data["scenes"]), "picture_processes_left": len(left)}


def usage(rig, studio):
    """(memory in MB at most, processor seconds) of the picture process, by its own account."""
    answer = []
    studio.worker.ask("usage", lambda head, _body: answer.append(head))
    wait(rig, lambda: answer)
    return answer[0]["most_memory_mb"] or 0.0, answer[0]["cpu_seconds"]


def chip_load():
    """How busy the graphics chip is, percent, for the whole computer (macOS only)."""
    import re
    if sys.platform != "darwin":
        return None
    out = subprocess.run(["ioreg", "-r", "-d", "1", "-c", "IOAccelerator"], capture_output=True, text=True).stdout
    found = re.findall(r'"Device Utilization %"=(\d+)', out)
    return max(map(int, found)) if found else None


def benchmark(show, profiles, seconds):
    import scene_suggest
    import stage_studio
    rig = make_rig(show, profiles)
    app, root = rig.app, rig.root
    combined = lambda: app.live_output.session.timing.summary()
    rig.start()
    app.go_cue(max(app.cues, key=lambda k: len(app.cue_effects.get(k) or [])))
    rig.run(6)
    results = []
    for name, engine in (("without the studio", None), ("graphics chip", "Automatic"), ("processor only", "Processor only")):
        studio = None
        if engine:
            studio = stage_studio.open_studio(app)
            studio.select_photo(None)
            studio.data["render"].update(engine=engine, quality="Automatic")
            studio.compare = True
            studio.show_suggestions(scene_suggest.generate("Fast praise", scene_suggest.rig_of(app)))
            rig.run(5)
        gaps, last, chip, drawn = [], [time.monotonic()], [], [0]
        if studio:
            original = studio.worker.poll

            def poll(original=original, studio=studio):
                waiting = len(studio.worker.waiting)
                original()
                drawn[0] += waiting - len(studio.worker.waiting)
            studio.worker.poll = poll

        def beat():
            now = time.monotonic()
            gaps.append(now - last[0])
            last[0] = now
            if len(gaps) < seconds * 150:
                beat.timer = root.after(5, beat)
        beat()
        t0, own0 = combined(), time.process_time()
        worker0 = usage(rig, studio) if studio else (0, 0)
        began = time.monotonic()
        while time.monotonic() - began < seconds:
            rig.run(2)
            load = chip_load()
            if load is not None:
                chip.append(load)
        spent, t1 = time.monotonic() - began, combined()
        root.after_cancel(beat.timer)
        worker1 = usage(rig, studio) if studio else (0, 0)
        gaps = sorted(g * 1000 for g in gaps[1:])
        results.append({"case": name, "seconds": round(spent, 1), "console_cpu_percent": round((time.process_time() - own0) / spent * 100, 1),
                        "picture_process_cpu_percent": round((worker1[1] - worker0[1]) / spent * 100, 1),
                        "picture_process_memory_mb": round(worker1[0]), "graphics_chip_percent": round(sum(chip) / len(chip), 1) if chip else None,
                        "pictures_a_second": round(drawn[0] / spent, 1), "one_picture_ms": round(1000 * sum(studio.rate) / len(studio.rate), 1) if studio and studio.rate else None,
                        "engine": studio.engine if studio else "", "window_gap_ms_median": round(gaps[len(gaps) // 2], 1),
                        "window_gap_ms_99": round(gaps[int(len(gaps) * .99)], 1), "window_gap_ms_max": round(gaps[-1], 1),
                        "dmx_frames": t1["frames"] - t0["frames"], "dmx_late": t1["late"] - t0["late"], "dmx_max_ms_so_far": t1["max_interval_ms"]})
        print(json.dumps(results[-1]), flush=True)
        if studio:
            studio.close()
            rig.run(1)
    rig.close()
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("show", nargs="?")
    parser.add_argument("--profiles", default="")
    parser.add_argument("--json")
    parser.add_argument("--seconds", type=float, default=40)
    parser.add_argument("--child")
    parser.add_argument("--part", choices=("unchanged", "benchmark", "crash"))
    args = parser.parse_args()
    if args.child:
        return child_play(args.child, args.profiles)
    folder = tempfile.mkdtemp(prefix="pulse-studio-check-")
    if args.part == "unchanged":
        print("RESULT " + json.dumps(unchanged(args.show, args.profiles, folder)))
        return 0
    if args.part == "benchmark":
        print("RESULT " + json.dumps(benchmark(args.show, args.profiles, args.seconds)))
        return 0
    if args.part == "crash":
        print("RESULT " + json.dumps(crash(args.show, args.profiles, folder)))
        return 0
    result = {}
    for part in ("unchanged", "benchmark"):                      # a console of its own for each: two in one process hang Tk on a Mac
        done = subprocess.run([sys.executable, os.path.abspath(__file__), args.show, "--profiles", args.profiles, "--part", part,
                               "--seconds", str(args.seconds)], capture_output=True, text=True, timeout=600)
        line = next((x for x in done.stdout.splitlines() if x.startswith("RESULT ")), None)
        if line is None:
            raise SystemExit(f"{part} stopped:\n{done.stdout[-1500:]}\n{done.stderr[-3000:]}")
        result[part] = json.loads(line[7:])
        print(part, json.dumps(result[part], indent=1), flush=True)
    result["crash"] = crash(args.show, args.profiles, folder)
    print("crash", json.dumps(result["crash"]))
    u, c = result["unchanged"], result["crash"]
    result["passed"] = (u["different_frames"] == 1 and u["show_unchanged"] and u["all_refused"] and u["late"] == 0 and u["output_running"]
                        and min(c["photos"], c["zones"], c["parts"], c["kept_scenes"]) == 1 and c["corners"] == 4
                        and c["picture_processes_left"] == 0 and all(b["dmx_late"] == 0 for b in result["benchmark"]))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as out:
            json.dump(result, out, indent=1)
    print("Stage Studio check " + ("passed" if result["passed"] else "FAILED") + " (simulated interface, no physical output)")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
