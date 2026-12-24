"""Finding lights in a stage photo without AI, and matching what was found to fixtures (Phase 6, step 6B).

``bright_spots`` is ordinary picture arithmetic: small areas much brighter than what surrounds them, high in the picture. It
finds lamps that are ON and pointing towards the camera. It cannot find a dark fixture, a truss or a stage edge, and it takes
a window or a reflection for a lamp. Its confidence is a score from size, contrast and roundness, not a probability.
``match_library`` compares words (a model name read or typed) with the installed fixture profiles.
"""
import math

try:
    import numpy as np
except ImportError:
    np = None

METHOD = "Bright spots (fixed arithmetic, not AI)"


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


def bright_spots(picture, floor_line=None, most=24):
    """[{"x", "y", "size", "confidence", "why"}] in the picture's pixels, best first. ``floor_line``: ignore below this row."""
    data = np.asarray(picture, "f4")[..., :3]
    height, width = data.shape[:2]
    light = data.max(-1)
    small, wide = max(1, width // 500), max(6, width // 40)
    core = _blur(light, small)
    around = _blur(light, wide)
    contrast = core - around
    limit = max(45.0, float(contrast.mean() + 4 * contrast.std()))
    mask = (contrast > limit) & (core > 180)
    if floor_line is not None:
        mask[int(max(0, min(height, floor_line))):] = False
    found, seen = [], np.zeros_like(mask)
    ys, xs = np.nonzero(mask)
    for y, x in zip(ys.tolist(), xs.tolist()):
        if seen[y, x]:
            continue
        stack, cells = [(y, x)], []
        seen[y, x] = True
        while stack:
            cy, cx = stack.pop()
            cells.append((cy, cx))
            for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                if 0 <= ny < height and 0 <= nx < width and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        area = len(cells)
        if area < 4 or area > width * height * .01:
            continue
        cy, cx = (sum(c[i] for c in cells) / area for i in (0, 1))
        tall = max(c[0] for c in cells) - min(c[0] for c in cells) + 1
        broad = max(c[1] for c in cells) - min(c[1] for c in cells) + 1
        round_ = min(tall, broad) / max(tall, broad) * min(1, area / (tall * broad * .6))
        strength = min(1, float(contrast[int(cy), int(cx)]) / 160)
        above = 1 - cy / height
        score = max(.05, min(.9, .15 + .35 * strength + .3 * round_ + .2 * above))
        found.append({"x": cx, "y": cy, "size": math.sqrt(area), "confidence": round(score, 2),
                      "why": f"bright and {'round' if round_ > .6 else 'long'}, {'high' if above > .5 else 'low'} in the picture"})
    found.sort(key=lambda s: -s["confidence"])
    kept = []
    for spot in found:                                       # rings and flares round one lamp count once
        if all(math.dist((spot["x"], spot["y"]), (k["x"], k["y"])) > 1.5 * wide for k in kept):
            kept.append(spot)
    return kept[:most]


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
