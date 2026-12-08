"""Pure helpers for the Timeline and Show Control workspaces. No Tk."""

TICKS = (1, 2, 5, 10, 15, 30, 60, 120, 300, 600)


def format_clock(seconds):
    seconds = max(0.0, seconds)
    return f"{int(seconds // 60):02}:{seconds % 60:04.1f}"


def block_spans(starts, fade, tail=5.0):
    """(start, end) of each cue block: until the next cue fires, the last one for its fade or tail."""
    spans = []
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else start + max(tail, fade)
        spans.append((start, max(end, start + .2)))
    return spans


def tick_step(pixels_per_second, minimum=70):
    return next((step for step in TICKS if step * pixels_per_second >= minimum), TICKS[-1])
