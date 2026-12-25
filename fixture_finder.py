"""Finding lights in a stage photo without AI, and matching what was found to fixtures (Phase 6, step 6B).

``bright_spots`` is ordinary picture arithmetic: small areas much brighter than what surrounds them, high in the picture. It
finds lamps that are ON and pointing towards the camera. It cannot find a dark fixture, a truss or a stage edge, and it takes
a window or a reflection for a lamp. Its confidence is a score from size, contrast and roundness, not a probability.
``shapes`` looks for long, nearly level straight edges (a truss, the front of the stage) and large bright rectangles (an LED
wall that is on). It is arithmetic too, and takes a balcony rail or a window for them.
``match_library`` compares words (a model name read or typed) with the installed fixture profiles.
"""
import math

try:
    import numpy as np
except ImportError:
    np = None

METHOD = "Bright spots (fixed arithmetic, not AI)"
SHAPES = "Straight edges and bright panels (fixed arithmetic, not AI)"


def _blur(picture, radius):
    """Box blur by running sums; edges repeat."""
    for axis in (0, 1):
        size = min(radius, picture.shape[axis] - 1)
        padded = np.concatenate([np.repeat(picture.take([0], axis), size + 1, axis), picture,
                                 np.repeat(picture.take([-1], axis), size, axis)], axis)
        sums = np.cumsum(padded, axis, dtype="f8")
        n, width = picture.shape[axis], 2 * size + 1
        picture = (sums.take(np.arange(width, width + n), axis) - sums.take(np.arange(0, n), axis)) / width
    return picture


def _around(picture, distance):
    """The brightest of the eight places at ``distance`` round each pixel."""
    height, width = picture.shape
    result = np.zeros_like(picture)
    for k in range(8):
        dy, dx = round(distance * math.sin(k * math.pi / 4)), round(distance * math.cos(k * math.pi / 4))
        ys, xs = np.clip(np.arange(height) + dy, 0, height - 1), np.clip(np.arange(width) + dx, 0, width - 1)
        result = np.maximum(result, picture[ys][:, xs])
    return result


def bright_spots(picture, floor_line=None, most=40):
    """[{"x", "y", "size", "confidence", "why"}] in the picture's pixels, best first. ``floor_line``: ignore below this row.

    A spot counts when it is much brighter than all eight places round it, at one of three sizes: a lamp is, the edge of a
    screen, a sleeve or a beam is not."""
    light = np.asarray(picture, "f4")[..., :3].max(-1)
    height, width = light.shape
    found = []
    for size in (4, 8, 14):
        r = max(1, round(size * width / 1500))
        core = _blur(light, max(1, r // 2)).astype("f4")
        contrast = core - _around(core, 2.2 * r)
        peak = contrast
        for axis in (0, 1):                                      # the highest place within r
            padded = np.pad(peak, [(r, r) if i == axis else (0, 0) for i in (0, 1)], mode="edge")
            peak = np.max([padded.take(np.arange(i, i + light.shape[axis]), axis) for i in range(2 * r + 1)], 0)
        mask = (contrast > 70) & (core > 235) & (contrast >= peak)
        if floor_line is not None:
            mask[int(max(0, min(height, floor_line))):] = False
        for y, x in zip(*np.nonzero(mask)):
            above = 1 - y / height
            score = .15 + .45 * min(1, float(contrast[y, x]) / 200) + .25 * above
            top, left = max(0, y - r), max(0, x - r)              # a wide lamp has a flat top: take its middle, not its first pixel
            near = core[top:y + r + 1, left:x + r + 1]
            ys, xs = np.nonzero(near >= .9 * near.max())
            found.append({"x": float(left + xs.mean()), "y": float(top + ys.mean()), "size": float(2 * r), "confidence": round(min(.85, score), 2),
                          "why": f"much brighter than all round it, {'high' if above > .5 else 'low'} in the picture", "_c": float(contrast[y, x])})
    found.sort(key=lambda s: -s["_c"])
    walls, edge, kept = _panels(light), .015 * width, []
    for spot in found:
        inside = any(l - edge < spot["x"] < r + edge and t - edge < spot["y"] < b + edge for l, t, r, b, _f in walls)
        if (inside and spot["_c"] < 120) or any(math.dist((spot["x"], spot["y"]), (k["x"], k["y"])) < 1.1 * max(spot["size"], k["size"]) for k in kept):
            continue                                             # part of an LED wall, or one lamp found at two sizes
        kept.append(spot)
    return [{k: v for k, v in s.items() if k != "_c"} for s in kept[:most]]


def _level_lines(light, most=8):
    """[(left, y at left, right, y at right, share of the run that is really edge)] of long edges within 30 degrees of level."""
    height, width = light.shape
    smooth = _blur(light, 1)
    down = np.zeros_like(smooth)
    down[1:-1] = np.abs(smooth[2:] - smooth[:-2])
    across = np.zeros_like(smooth)
    across[:, 1:-1] = np.abs(smooth[:, 2:] - smooth[:, :-2])
    down[down < across * .8] = 0
    limit = max(10.0, float(np.percentile(down, 95)))
    ys, xs = np.nonzero(down >= limit)
    if len(xs) < 50:
        return []
    if len(xs) > 30000:
        pick = np.random.default_rng(0).choice(len(xs), 30000, replace=False)
        ys, xs = ys[pick], xs[pick]
    angles = np.radians(np.arange(-30, 30.5, .5))
    offset = width
    votes = np.stack([np.bincount((np.round((ys * math.cos(a) - xs * math.sin(a)) / 2) + offset).astype(int).clip(0, 3 * offset),
                                  minlength=3 * offset + 1) for a in angles])
    found = []
    for _ in range(most * 3):
        i, j = np.unravel_index(votes.argmax(), votes.shape)
        if votes[i, j] < width * .12 or len(found) >= most:
            break
        a, rho = float(angles[i]), (j - offset) * 2
        near = np.abs(ys * math.cos(a) - xs * math.sin(a) - rho) < 2.5
        columns = np.zeros(width, bool)
        columns[xs[near]] = True
        votes[max(0, i - 6):i + 7, max(0, j - 4):j + 5] = 0
        run, best, start, last = 0, (0, 0), None, None        # the longest run without a gap of more than 3 % of the width
        for x in np.nonzero(columns)[0]:
            if last is None or x - last > .03 * width:
                start = x
            last = x
            if x - start > best[1] - best[0]:
                best = (int(start), int(x))
        run = best[1] - best[0]
        if run < .25 * width:
            continue
        y = lambda x: (rho + x * math.sin(a)) / math.cos(a)
        found.append((best[0], y(best[0]), best[1], y(best[1]), float(columns[best[0]:best[1]].mean())))
    return found


def _panels(light, most=4):
    """[(left, top, right, bottom, how full)] of large bright four-sided areas, seen straight or at a slant."""
    height, width = light.shape
    cell = max(4, width // 160)
    small = light[:height // cell * cell, :width // cell * cell].reshape(height // cell, cell, width // cell, cell).mean((1, 3))
    found = []
    for limit in sorted({max(105.0, float(small.mean() + small.std())), 135.0, 165.0, 195.0}):
        mask = small > limit                                # several limits: a beam that touches the wall joins it at one of them
        seen = np.zeros_like(mask)
        for y0, x0 in zip(*np.nonzero(mask)):
            if seen[y0, x0]:
                continue
            stack, cells = [(int(y0), int(x0))], []
            seen[y0, x0] = True
            while stack:
                y, x = stack.pop()
                cells.append((y, x))
                for b, a in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                    if 0 <= b < mask.shape[0] and 0 <= a < mask.shape[1] and mask[b, a] and not seen[b, a]:
                        seen[b, a] = True
                        stack.append((b, a))
            if len(cells) < .01 * mask.size or len(cells) > .5 * mask.size:
                continue
            ys, xs = np.array(cells).T
            corners = [int(f.argmax()) for f in (xs + ys, xs - ys, -xs - ys, ys - xs)]        # the four extreme corners
            around = [(xs[i], ys[i]) for i in corners]
            area = abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(around, around[1:] + around[:1]))) / 2
            full = area and len(cells) / (area + (xs.max() - xs.min() + ys.max() - ys.min()) + 1)        # cells reach half a cell further
            box = (int(xs.min()) * cell, int(ys.min()) * cell, int(xs.max() + 1) * cell, int(ys.max() + 1) * cell)
            if .85 < full < 1.12 and box[2] - box[0] > 5 * cell and box[3] - box[1] > 3 * cell \
                    and all(overlap(box, f[:4]) < .3 for f in found):
                found.append((*box, 1 - abs(1 - full)))
    return sorted(found, key=lambda p: -(p[2] - p[0]) * (p[3] - p[1]))[:most]


def shapes(picture, floor_line=None):
    """[{"kind", "left", "top", "right", "bottom", "confidence", "why"}]: possible trusses, stage edges and bright walls."""
    light = np.asarray(picture, "f4")[..., :3].max(-1)
    height, width = light.shape
    split = floor_line if floor_line is not None else height * .6
    found, groups = [], []
    for left, y0, right, y1, share in _level_lines(light):     # both edges of one truss, or of one step, count once
        middle = (y0 + y1) / 2
        for g in groups:
            if abs(g["slope"] - (y1 - y0) / (right - left)) < .06 and abs(g["middle"] - middle) < .05 * height and min(right, g["right"]) - max(left, g["left"]) > .3 * (right - left):
                g.update(left=min(left, g["left"]), right=max(right, g["right"]), top=min(y0, y1, g["top"]),
                         bottom=max(y0, y1, g["bottom"]), share=max(share, g["share"]), lines=g["lines"] + 1)
                break
        else:
            groups.append({"middle": middle, "left": left, "right": right, "top": min(y0, y1), "bottom": max(y0, y1), "share": share,
                           "lines": 1, "slope": (y1 - y0) / (right - left), "at": (left, y0)})
    level = lambda g, x: g["at"][1] + g["slope"] * (x - g["at"][0])
    for g in groups:
        high = g["middle"] < split
        score = .15 + .3 * min(1, (g["right"] - g["left"]) / width) + .2 * g["share"] + (.2 if high == (g["lines"] > 1) else 0)
        found.append({"kind": "truss or pipe" if high else "stage edge", "left": g["left"], "right": g["right"], "top": g["top"] - 3,
                      "bottom": g["bottom"] + 3, "line": [float(v) for v in (g["left"], level(g, g["left"]), g["right"], level(g, g["right"]))],
                      "confidence": round(min(.85, score), 2),
                      "why": f"a straight edge {'high up' if high else 'low down'}" + (", doubled" if g["lines"] > 1 else "")})
    for left, top, right, bottom, full in _panels(light):
        found.append({"kind": "LED wall or screen", "left": left, "top": top, "right": right, "bottom": bottom,
                      "confidence": round(min(.8, .2 + .5 * full), 2), "why": "a large bright rectangle; may be a window"})
    return [{k: float(v) if isinstance(v, np.floating) else v for k, v in f.items()} for f in sorted(found, key=lambda f: -f["confidence"])]


def overlap(a, b):
    """Shared area / joint area of two boxes (left, top, right, bottom)."""
    wide, high = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if wide <= 0 or high <= 0:
        return 0.0
    both = wide * high
    return both / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both)


def score(found, truth, reach, uncounted=()):
    """How good a finder was: {"right", "wrong", "missed", "precision", "recall"}. Both lists: [{"kind", "x", "y"}] in pixels.

    One truth can be found once; the kinds must be the same kind of thing (``family``). ``uncounted``: areas (left, top, right,
    bottom) where fixtures cannot be counted one by one; what is found there and matches nothing is neither right nor wrong."""
    pairs = sorted((math.dist((f["x"], f["y"]), (t["x"], t["y"])), i, j) for i, f in enumerate(found) for j, t in enumerate(truth)
                   if family(f["kind"]) == family(t["kind"]))
    used_f, used_t = set(), set()
    for distance, i, j in pairs:
        limit = max(reach, .5 * max(truth[j].get("w", 0), truth[j].get("h", 0)))
        if distance <= limit and i not in used_f and j not in used_t:
            used_f.add(i), used_t.add(j)
    right = len(used_f)
    aside = sum(i not in used_f and any(b[0] <= f["x"] <= b[2] and b[1] <= f["y"] <= b[3] for b in uncounted) for i, f in enumerate(found))
    found = found[:len(found) - aside]
    return {"right": right, "wrong": len(found) - right, "missed": len(truth) - right,
            "precision": right / len(found) if found else None, "recall": right / len(truth) if truth else None}


def family(kind):
    lights = ("light", "moving head", "PAR or wash light", "LED bar", "spotlight", "strobe", "other light")
    return "light" if kind in lights else "LED wall or screen" if kind == "screen" else kind


def match_library(words, profiles, most=3):
    """[(share 0-1, "Maker Model")] installed profiles whose name looks like ``words``. A likeness of names, no more."""
    from difflib import SequenceMatcher
    text = " ".join(str(words or "").casefold().split())
    if not text:
        return []
    asked, best = set(text.split()), {}
    for profile in profiles:
        name = f"{profile.get('manufacturer', '')} {profile.get('model') or profile.get('name', '')}".strip()
        plain = name.casefold()
        shared = len(asked & set(plain.split())) / len(asked)
        best[name] = max(best.get(name, 0), 1.0 if text in plain else max(shared * .9, SequenceMatcher(None, text, plain).ratio()))
    return [(round(score, 2), name) for name, score in sorted(best.items(), key=lambda i: (-i[1], i[0]))[:most] if score >= .45]
