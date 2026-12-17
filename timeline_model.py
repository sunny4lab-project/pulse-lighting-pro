"""Timeline sequence editing, independent of the GUI (no Tk).

The sequence is ``app.cue_stack``: [(bank, executor, wait)], where wait is the seconds from the
previous cue's start (the show-file format since 0.1). Editing works on absolute start times and
converts back, so dragging one cue never moves the others.
"""
MAX_WAIT = 3600.0
SNAPS = (0.0, .1, .5, 1.0, 5.0)


def starts(stack):
    total, result = 0.0, []
    for _bank, _slot, wait in stack:
        total += wait
        result.append(total)
    return result


def from_starts(entries):
    """[(bank, slot, start)] sorted by start -> [(bank, slot, wait)]."""
    result, previous = [], 0.0
    for bank, slot, start in entries:
        wait = round(max(0.0, start - previous), 3)
        if wait > MAX_WAIT:
            raise ValueError(f"Cues can be at most {MAX_WAIT:g} s apart")
        result.append((bank, slot, wait))
        previous = start
    return result


def snap(seconds, step):
    return round(round(seconds / step) * step, 3) if step else round(seconds, 3)


def move(stack, index, start, step=0.0):
    """Move cue ``index`` to ``start`` seconds (snapped). Other cues keep their times; the
    sequence re-sorts by time, so dragging past a neighbour reorders. Returns (stack, new index)."""
    if not 0 <= index < len(stack):
        raise IndexError(index)
    times = starts(stack)
    entries = [(b, s, t) for (b, s, _w), t in zip(stack, times)]
    bank, slot, _old = entries.pop(index)
    moved = (bank, slot, max(0.0, snap(start, step)))
    # Stable: an equal time keeps the moved cue after the cues already there.
    position = sum(1 for e in entries if e[2] <= moved[2])
    entries.insert(position, moved)
    return from_starts(entries), position


def reorder(stack, index, direction):
    """Swap a cue with its neighbour, keeping the two time slots (Earlier / Later)."""
    other = index + direction
    if not (0 <= index < len(stack) and 0 <= other < len(stack)):
        return list(stack), index
    times = starts(stack)
    entries = [(b, s, t) for (b, s, _w), t in zip(stack, times)]
    (b1, s1, t1), (b2, s2, t2) = entries[index], entries[other]
    entries[index], entries[other] = (b2, s2, t1), (b1, s1, t2)
    return from_starts(entries), other


def insert(stack, key, at, wait):
    """Insert a stored cue at position ``at`` with ``wait`` before it; later cues keep their times."""
    times = starts(stack)
    entries = [(b, s, t) for (b, s, _w), t in zip(stack, times)]
    previous = entries[at - 1][2] if at > 0 else 0.0
    start = previous + wait
    entries.insert(at, (key[0], key[1], start))
    entries.sort(key=lambda e: e[2])
    return from_starts(entries), entries.index((key[0], key[1], start))


def remove(stack, index):
    """Remove a cue from the sequence; later cues keep their times."""
    times = starts(stack)
    entries = [(b, s, t) for i, ((b, s, _w), t) in enumerate(zip(stack, times)) if i != index]
    return from_starts(entries)


def length(stack, timing_for):
    """Seconds until the last cue's transition is complete (delay + longest fade)."""
    if not stack:
        return 0.0
    bank, slot, _wait = stack[-1]
    fade_in, fade_out, delay, _follow = timing_for((bank, slot))
    return starts(stack)[-1] + delay + max(fade_in, fade_out)


def spans(stack, timing_for, tail=5.0):
    """(start, end) of each cue block: until the next cue fires; the last one until its
    transition ends (at least ``tail`` seconds)."""
    times = starts(stack)
    result = []
    for index, start in enumerate(times):
        if index + 1 < len(times):
            end = times[index + 1]
        else:
            fade_in, fade_out, delay, _follow = timing_for(stack[index][:2])
            end = start + max(tail, delay + max(fade_in, fade_out))
        result.append((start, max(end, start + .2)))
    return result
