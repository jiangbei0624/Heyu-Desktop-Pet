"""Keep props visible without snapping the character when a bubble pops in.

Offsets only affect presentation. They do not change the root motion or floor.
A gesture and its recovery are planned together to avoid a seam at their join.
"""

from functools import lru_cache


@lru_cache(maxsize=64)
def _fade(n):
    # A smooth step from 1 to 0, sampled in whole frames.
    return tuple(1 - a * a * (3 - 2 * a) for a in (i / n for i in range(n))) if n else ()


def _ease(required, radius):
    n = len(required)
    out = required.copy()
    for i, value in enumerate(required):
        if value <= 0:
            continue
        for direction, available in ((-1, i), (1, n - i - 1)):
            for d, mul in enumerate(_fade(min(available, radius))):
                j = i + direction * d
                out[j] = max(out[j], value * mul)
    return out


def _axis(bounds, radius):
    # Each pair is the minimum and maximum permitted screen offset at this frame.
    neg = [max(0, -r) for l, r in bounds]
    pos = [max(0, l) for l, r in bounds]
    if not any(neg) and not any(pos):
        return [0.0] * len(bounds)
    pushed = _ease(pos, radius)
    pulled = _ease(neg, radius)
    return [
        max(l, min(r, p - q)) if l <= r else (l + r) * 0.5
        for (l, r), p, q in zip(bounds, pushed, pulled)
    ]


def touch_edge(pixel, low, high, anchor, lo, hi, radius, hit_low, hit_high):
    """Ease out the padding of a changing pose next to a wall. Render the
    actual contact for one tick even when impact falls between two redraws."""
    if lo >= hi or low >= high:
        return pixel
    before = max(0, anchor - lo)
    after = max(0, hi - anchor)
    width = min(radius, (hi - lo) * 0.45)
    if before < width:
        if hit_low and before < 0.4 * width:
            return low
        target = low + before
        t = before / width
    elif after < width:
        if hit_high and after < 0.4 * width:
            return high
        target = high - after
        t = after / width
    else:
        return pixel
    return round(target + (pixel - target) * t * t * (3 - 2 * t))


def plan(library, key, layout, path, foot):
    clip = library[key]
    # The turn is already placed using a common envelope. Anticipating
    # the seated pose here would lift the planted boot above the floor.
    if key in ("idle", "carry", "land", "situp", "situpL"):
        return {}
    clips = [clip]
    if clip.after:
        clips.append(library[clip.after])
    s = layout.scale
    vertical = []
    horizontal = []
    # The pillow stays put while she rolls. Reserve a common envelope near an
    # edge, including the few pixels the toy gains as it moves nearer the lens.
    pillow = library.extents.get("turn") if clip.loop_from is not None else None
    for section in clips:
        for i, c in enumerate(section.cells):
            x = path.at(c)
            right = min(c.right, section.subject_right) if section.subject_right else c.right
            left, top, bottom = c.left, c.top, c.bottom
            if pillow and (
                (section is clip and i >= clip.loop_from) or (section is not clip and i < 4)
            ):
                left = min(pillow[0], left)
                top = min(pillow[1], top)
                right = max(pillow[2], right)
                bottom = max(pillow[3], bottom)
            horizontal.append(
                (layout.left - x - (left + 2) * s, layout.right - x - (right - 2) * s)
            )
            vertical.append(
                (layout.top - foot - (top + 2) * s, layout.floor - foot - (bottom - 2) * s)
            )
    radius = max(2, round(clip.fps * 0.70))
    offsets = list(zip(_axis(horizontal, radius), _axis(vertical, radius)))
    result = {}
    i = 0
    for section in clips:
        j = i + len(section.cells)
        result[section.key] = offsets[i:j]
        i = j
    return result
