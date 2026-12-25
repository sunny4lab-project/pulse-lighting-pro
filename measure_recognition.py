"""Phase 6: how well are lights, trusses, LED walls and stage edges recognised? Prints right, wrong and missed for each finder.

    measure_recognition.py --drawn 24 [--save DIR]        drawn stages whose truth is known; says nothing about real photos
    measure_recognition.py --show SHOW.json               real photos: the truth is what the operator corrected and checked in
                                                          Stage Studio (Find). Only photos with nothing unchecked are counted
    measure_recognition.py --answers DIR                  the drawn set in DIR against answers of an AI model beside it
                                                          (NAME.answer.json: {"items": [...]} in the form of studio_ai.SEE)

A light counts as found when a mark of the right kind lies within 1.5 % of the photo's width, or inside half its size.
"""
import argparse
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import stage_render
from fixture_finder import bright_spots, family, score, shapes
from stage3d import Camera

SIZE = (1200, 750)
GROUPS = ("light", "truss or pipe", "LED wall or screen", "stage edge")


def drawn(seed):
    """(picture, truth): a church stage drawn with real perspective, beams, haze, noise, and things that can fool a finder."""
    rng = np.random.default_rng(seed)
    dims = (float(rng.uniform(8, 16)), float(rng.uniform(5, 9)), float(rng.uniform(4, 6.5)))
    W, D, H = dims
    camera = Camera(dims, *SIZE, (float(rng.uniform(-32, 32)), float(rng.uniform(8, 30))))
    see = lambda *p: camera.project(p)[:2]
    view = stage_render.View(stage_render.camera_matrix(see), *SIZE, dims, 1)
    x, y, z = (view.points[..., i] for i in range(3))
    albedo = np.full((SIZE[1], SIZE[0], 3), .02, "f4")
    floor = view.kind == 1
    on = floor & (x >= 0) & (x <= W) & (y >= 0)
    albedo[floor] = .06
    tone = rng.uniform(.6, 1.2, 3)
    albedo[on] = (np.stack([.30 * tone[0] * (1 + .1 * np.sin(y * 19)), .20 * tone[1] + 0 * y, .13 * tone[2] + 0 * y], -1))[on]
    wall = view.kind == 2
    albedo[wall] = (np.stack([.2 * tone[2] * (1 + .4 * np.sin(x * 12)), .1 + 0 * x, .14 + 0 * x], -1))[wall]
    albedo[view.kind == 3] = .12
    truth, ty, tz = [], D * float(rng.uniform(.55, .9)), H * float(rng.uniform(.75, .92))
    count = int(rng.integers(4, 13))
    xs = np.linspace(W * .1, W * .9, count) + rng.normal(0, .08, count)
    lit = rng.random(count) < .75
    colours = [(255, 240, 220), (120, 90, 255), (255, 90, 60), (90, 200, 255)]
    beams = [stage_render.beam((u, ty, tz), (u + rng.uniform(-1.5, 1.5), D * rng.uniform(.1, .5), 0), colours[int(rng.integers(4))],
                               float(rng.uniform(.4, 1)), float(rng.uniform(10, 26)), dims) for u, l in zip(xs, lit) if l]
    has_wall = rng.random() < .6
    picture = Image.fromarray(stage_render.render(view, albedo, beams, haze=float(rng.uniform(.05, .5)), room=float(rng.uniform(.15, .6))))
    draw = ImageDraw.Draw(picture)
    if has_wall:
        a, b, c, d = (W * .3, D, H * .25), (W * .7, D, H * .25), (W * .7, D, H * .75), (W * .3, D, H * .75)
        corners = [see(*p) for p in (a, b, c, d)]
        draw.polygon(corners, fill=tuple(int(v) for v in rng.integers(150, 235, 3)))
        box = [min(p[0] for p in corners), min(p[1] for p in corners), max(p[0] for p in corners), max(p[1] for p in corners)]
        truth.append({"kind": "LED wall or screen", "box": box})
    for up in (.28, .62):
        draw.line([see(W * .05, ty, tz + up), see(W * .95, ty, tz + up)], fill=(125, 128, 134), width=3)
    for i in range(30):
        q = W * (.05 + .03 * i)
        draw.line([see(q, ty, tz + .28 + .34 * (i % 2)), see(q + W * .03, ty, tz + .28 + .34 * ((i + 1) % 2))], fill=(92, 95, 100), width=2)
    ends = [*see(W * .05, ty, tz + .45), *see(W * .95, ty, tz + .45)]
    truth.append({"kind": "truss or pipe", "box": [min(ends[0], ends[2]), min(ends[1], ends[3]) - 6, max(ends[0], ends[2]), max(ends[1], ends[3]) + 6]})
    truth.append({"kind": "floor line", "box": [0, min(see(q, D, 0)[1] for q in (0, W)), SIZE[0], SIZE[1]]})    # as if the corners were marked
    front = [*see(0, 0, 0), *see(W, 0, 0)]
    truth.append({"kind": "stage edge", "box": [min(front[0], front[2]), min(front[1], front[3]) - 4, max(front[0], front[2]), max(front[1], front[3]) + 4]})
    size = abs(see(W / 2 + .16, ty, tz)[0] - see(W / 2 - .16, ty, tz)[0])
    for u, l in zip(xs, lit):
        a, b = see(u, ty, tz)
        draw.rectangle([a - size * .6, b - size, a + size * .6, b + size * .3], fill=(26, 26, 30))
        draw.ellipse([a - size * .45, b - size * .45, a + size * .45, b + size * .45], fill=(255, 252, 240) if l else (52, 54, 60))
        truth.append({"kind": "light", "on": bool(l), "box": [a - size * .6, b - size, a + size * .6, b + size * .45]})
    for _ in range(int(rng.integers(0, 4))):                      # people, and a small shiny thing low on the stage
        a, b = see(float(rng.uniform(.15, .85)) * W, float(rng.uniform(.15, .6)) * D, 0)
        tall = size * 5
        draw.rounded_rectangle([a - size * .7, b - tall * .85, a + size * .7, b], radius=int(size * .5), fill=(40, 38, 52))
        draw.ellipse([a - size * .4, b - tall, a + size * .4, b - tall * .82], fill=(168, 122, 96))
    if rng.random() < .4:
        a, b = see(W * .97, D * .5, H * .5)
        draw.rectangle([a - 14, b - 26, a + 14, b + 26], fill=(235, 238, 245))          # a small bright window
    picture = picture.filter(ImageFilter.GaussianBlur(float(rng.uniform(.3, 1.1))))
    data = np.asarray(picture, "f4") + rng.normal(0, rng.uniform(1, 6), (SIZE[1], SIZE[0], 1))
    for t in truth:
        t.update(x=(t["box"][0] + t["box"][2]) / 2, y=(t["box"][1] + t["box"][3]) / 2, w=t["box"][2] - t["box"][0], h=t["box"][3] - t["box"][1])
    return Image.fromarray(np.clip(data, 0, 255).astype("u1")), truth


def centred(item):
    if "left" in item:
        item = {**item, "x": (item["left"] + item["right"]) / 2, "y": (item["top"] + item["bottom"]) / 2}
    return item


def countable(found, truth):
    """Finds without those in an "ignore" area (fixtures that cannot be counted there) unless they hit something marked."""
    areas = [t["box"] for t in truth if t["kind"] == "ignore"]
    real = [t for t in truth if t["kind"] != "ignore"]
    inside = lambda f, b, more=0: b[0] - more <= f["x"] <= b[2] + more and b[1] - more <= f["y"] <= b[3] + more
    return [f for f in found if not any(inside(f, b) for b in areas)
            or any(family(t["kind"]) == family(f["kind"]) and inside(f, t["box"], 6) for t in real)]


def add(table, finder, kind, found, truth, width):
    found = countable([centred(f) for f in found], truth)
    result = score([centred(f) for f in found if family(f["kind"]) == kind], [t for t in truth if family(t["kind"]) == kind], .015 * width)
    row = table.setdefault((finder, kind), {"right": 0, "wrong": 0, "missed": 0})
    for key in row:
        row[key] += result[key]


def show(table):
    rows = []
    for (finder, kind), r in table.items():
        found, real = r["right"] + r["wrong"], r["right"] + r["missed"]
        rows.append({"finder": finder, "kind": kind, **r, "precision": round(r["right"] / found, 3) if found else None,
                     "recall": round(r["right"] / real, 3) if real else None})
        percent = lambda v: "   -" if v is None else f"{v * 100:3.0f} %"
        print(f"{finder:34} {kind:20} right {r['right']:4}  wrong {r['wrong']:4}  missed {r['missed']:4}  of what it named {percent(rows[-1]['precision'])}"
              f"  of what is there {percent(rows[-1]['recall'])}")
    return rows


def arithmetic(table, picture, truth, label=""):
    small = picture.convert("RGB")
    small.thumbnail((1000, 1000))
    k = picture.width / small.width
    data = np.asarray(small)
    line = next((t["box"][1] / k for t in truth if t["kind"] == "floor line"), None)
    spots = [{"kind": "light", "x": s["x"] * k, "y": s["y"] * k} for s in bright_spots(data, line)]
    add(table, "Bright spots (arithmetic)" + label, "light", spots, truth, picture.width)
    if any("on" in t for t in truth):
        add(table, "  only lamps that are on" + label, "light", spots, [t for t in truth if t.get("on", True)], picture.width)
    found = [{**f, **{e: f[e] * k for e in ("left", "top", "right", "bottom")}} for f in shapes(data, line)]
    for kind in GROUPS[1:]:
        add(table, "Edges and panels (arithmetic)" + label, kind, found, truth, picture.width)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--drawn", type=int, default=0)
    parser.add_argument("--first", type=int, default=0, help="number of the first drawn stage")
    parser.add_argument("--save")
    parser.add_argument("--answers")
    parser.add_argument("--show")
    parser.add_argument("--json")
    args = parser.parse_args()
    table = {}
    if args.answers:
        for name in sorted(n for n in os.listdir(args.answers) if n.endswith(".answer.json")):
            base = os.path.join(args.answers, name[:-12])
            with open(base + ".truth.json", encoding="utf-8") as one, open(os.path.join(args.answers, name), encoding="utf-8") as two:
                    truth, answer = json.load(one), json.load(two)
            for t in truth:
                a, b, c, d = t["box"]
                t.update(x=(a + c) / 2, y=(b + d) / 2, w=c - a, h=d - b)
            picture = Image.open(base + ".png")
            for kind in GROUPS:
                add(table, "AI model", kind, answer["items"], truth, picture.width)
            add(table, "AI model, lamps that are off", "light", [f for f in answer["items"] if not any(
                t.get("on") and abs(centred(f)["x"] - t["x"]) < max(18, t["w"]) and abs(centred(f)["y"] - t["y"]) < max(18, t["h"]) for t in truth)],
                [t for t in truth if t["kind"] == "light" and not t["on"]], picture.width)
            arithmetic(table, picture, truth)
    if args.drawn:
        for seed in range(args.first, args.first + args.drawn):
            picture, truth = drawn(seed)
            if args.save:
                os.makedirs(args.save, exist_ok=True)
                picture.save(os.path.join(args.save, f"stage-{seed:02}.png"))
                with open(os.path.join(args.save, f"stage-{seed:02}.truth.json"), "w", encoding="utf-8") as out:
                    json.dump(truth, out)
            arithmetic(table, picture, truth)
    if args.show:
        from studio_layout import load
        from show_project import load_show
        with open(args.show, encoding="utf-8") as source:
            dims = json.load(source)["stage"]["dimensions"]
        from studio_worker import Work
        used = 0
        for photo in load(args.show, dims, load_show(args.show)[0].fixtures)["photos"]:
            if not photo["items"] or not all(i["checked"] for i in photo["items"]):
                print(f"{photo['name']}: left out, not everything in it is checked")
                continue
            truth = [{"kind": i["kind"], "x": i["x"], "y": i["y"], "w": i["box"][2] - i["box"][0] if i.get("box") else 0,
                      "h": i["box"][3] - i["box"][1] if i.get("box") else 0} for i in photo["items"]]
            arithmetic(table, Work().photo(photo["path"], photo["bend"]), truth)
            used += 1
        print(f"{used} photos with an operator's truth")
    rows = show(table)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as out:
            json.dump(rows, out, indent=1)
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
