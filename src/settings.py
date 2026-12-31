"""User options are private to V3.1. No migration overwrites older pets."""

import json

from rebound import DEFAULT_REBOUND, PROFILES

RATIOS = (60, 75, 90, 100, 115, 130, 150, 175, 200)
DEFAULTS = dict(roam=True, sound=True, bounce=True, tricks=True)
SLEEP_MINUTES = (1, 3, 5, 10, 15, 30, 0)
DEFAULT_SLEEP = 5


def clamp(lo, hi, value):
    return max(lo, min(hi, value)) if hi >= lo else (lo + hi) / 2


class Settings:
    def __init__(self, path=None):
        self.path = path
        self.zoom = 100
        self.rebound = DEFAULT_REBOUND
        self.options = DEFAULTS.copy()
        self.sleep_minutes = DEFAULT_SLEEP
        self.anchor = None
        if not path:
            return
        try:
            data = json.loads(path.read_text("utf8"))
            if not isinstance(data, dict):
                return
            for key in self.options:
                if type(data.get(key)) is bool:
                    self.options[key] = data[key]
            level = data.get("rebound")
            if isinstance(level, str) and level in PROFILES:
                self.rebound = level
            minutes = data.get("sleep_minutes")
            if type(minutes) is int and minutes in SLEEP_MINUTES:
                self.sleep_minutes = minutes
            z = data.get("zoom")
            if type(z) is int and z in RATIOS:
                self.zoom = z
            if all(type(data.get(f)) is int and abs(data[f]) < 100000 for f in ("cx", "foot")):
                self.anchor = data["cx"], data["foot"]
        except (ValueError, OSError):
            pass

    def save(self, x, y):
        if self.path is None:
            return
        self.anchor = (round(x), round(y))
        row = dict(
            cx=round(x),
            foot=round(y),
            zoom=self.zoom,
            rebound=self.rebound,
            sleep_minutes=self.sleep_minutes,
            **self.options,
        )
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(row, ensure_ascii=False, indent=2), encoding="utf8")
            tmp.replace(self.path)
        except OSError:
            pass


class Layout:
    """Coordinates are physical pixels. Ground origin is midway below the two shoes."""

    def __init__(self, area, dpi, zoom, library):
        self.area = tuple(area)
        self.dpi = dpi
        self.zoom = zoom
        l, t, r, b = area
        self.height = max(
            40, round(min(216 * dpi * zoom / 100, 506, (b - t) * 0.58, (r - l) * 0.43))
        )
        self.scale = self.height / library.height
        # Match the opaque contours, not the larger transparent Blender render plate.
        self.floor = b - max(2, round(3 * dpi))
        self.top = t + 3
        self.left = l + 3
        self.right = r - 3
        self.idle = self.for_bounds(library.extents["idle"])
        self.motion = self.for_bounds(library.extents.get("panic", library.extents["carry"]), True)
        self.pillow = self.motion
        if "sleep" in library:
            cells = library["sleep"].cells[library["sleep"].loop_from :]
            if "turn" in library:
                cells += library["turn"].cells
            l, t, r, b = self.for_bounds(
                (
                    min(c.left for c in cells),
                    min(c.top for c in cells),
                    max(c.right for c in cells),
                    max(c.bottom for c in cells),
                ),
                True,
            )
            # Leave room for the same standing anchor when the user wakes her.
            self.pillow = (max(l, self.idle[0]), max(t, self.idle[1]), min(r, self.idle[2]), b)

    def for_bounds(self, box, air=False):
        x, y, r, b = box
        s = self.scale
        return (
            self.left - s * (x + 2),
            self.top - s * (y + 2),
            self.right - s * (r - 2),
            self.floor - max(0, b - 2) * s if air else self.floor,
        )

    def home(self):
        return max(self.idle[0], self.right - self.height * 1.36), self.floor

    def clamp(self, x, y, drag=False):
        l, t, r, b = self.motion if drag else self.idle
        return clamp(l, r, x), clamp(t, b, y)
