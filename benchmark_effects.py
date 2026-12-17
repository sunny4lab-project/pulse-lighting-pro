"""Effect-layer cost per output frame at 8, 32, 128 and 512 fixtures (no Tk, no output).

    python benchmark_effects.py [--frames 400]

Each rig runs three layers at once (Circle on odd heads, Color Chase on even, Pulse on all) and
resolves every fixture per frame, as the DMX output does. Reports the mean and 99th-percentile
time per frame, the share of a 44 Hz frame budget, and the memory the layers add.
"""
import argparse
import statistics
import time
import tracemalloc
from types import SimpleNamespace

from effect_layers import EffectEngine
from lighting_state import resolve_app
from patch_engine import Fixture, Patch
from selection import apply_tool, patch_order

HEAD = {"Pan": 1, "PanFine": 2, "Tilt": 3, "TiltFine": 4, "Dimmer": 5, "Red": 6, "Green": 7, "Blue": 8, "White": 9,
        "Zoom": 10}


class Var:
    def __init__(self, value): self.value = value
    def get(self): return self.value


def rig(count):
    patch = Patch()
    for i in range(count):
        patch.add(Fixture(f"Head {i + 1}", 1 + i // 51, 1 + (i % 51) * 10, 10, dict(HEAD), "Heads"))
    patch.blackout = False
    return SimpleNamespace(patch=patch, pattern=Var("Static"), effect_rate=Var(.5), effect_depth=Var(32),
                           effect_spread=Var(360), effect_phase=Var(0), preview_effect_name=None,
                           effect_start=0.0, effects=EffectEngine())


def measure(count, frames):
    app = rig(count)
    names = patch_order(app.patch)
    levels = {n: 200 for n in names}
    for _ in range(20):                                     # warm-up without layers
        resolve_app(app, levels, 0.0)
    baseline = []
    for k in range(frames // 4):
        start = time.perf_counter()
        resolve_app(app, levels, k / 44)
        baseline.append(time.perf_counter() - start)
    app.effects.add("Circle", apply_tool("Odd", [], names), rate=.25, depth=25)
    app.effects.add("Color Chase", apply_tool("Even", [], names), rate=.5, depth=100)
    app.effects.add("Pulse", names, rate=1, depth=50)
    samples = []
    for k in range(frames):
        start = time.perf_counter()
        resolve_app(app, levels, k / 44)
        samples.append(time.perf_counter() - start)
    tracemalloc.start()                                     # memory measured apart from timing
    for k in range(20):
        resolve_app(app, levels, (frames + k) / 44)
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    samples.sort()
    p99 = samples[int(len(samples) * .99) - 1]
    mean = statistics.mean(samples)
    return count, statistics.mean(baseline) * 1000, mean * 1000, p99 * 1000, mean * 44 * 100, peak / 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--frames", type=int, default=400)
    args = parser.parse_args()
    print(f"{'fixtures':>8} {'no layers':>10} {'3 layers':>9} {'p99':>8} {'CPU @44Hz':>10} {'layer RAM':>10}")
    for count in (8, 32, 128, 512):
        n, base, mean, p99, share, kib = measure(count, args.frames)
        print(f"{n:>8} {base:>8.2f}ms {mean:>7.2f}ms {p99:>6.2f}ms {share:>9.1f}% {kib:>8.0f}KiB")


if __name__ == "__main__":
    main()
