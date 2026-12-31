"""Record submissions to the RGBA desktop surface with the real display timer.
The temporary memory surface avoids borrowing the active pet or capturing the desktop.
"""

import json
import sys
from pathlib import Path
from statistics import median, pstdev, quantiles
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from impact_loop import MemoryLayer, app
from library import Library
from reactions import SWAY_END, SWAY_START, Daze


def measure(lib, direction, zoom):
    times = {}
    sizes = []
    with (
        TemporaryDirectory() as tmp,
        patch.object(app, "Layer", MemoryLayer),
        patch.object(app, "Tray", lambda *args: None),
        patch.object(app, "scale_at", lambda x, y: 1),
    ):
        profile = Path(tmp) / "pet.json"
        profile.write_text(
            json.dumps(dict(zoom=zoom, roam=False, tricks=False, sound=False, bounce=True))
        )
        ui = app.DesktopPet(lib, profile, True)
        player = ui.player
        submit = ui.layer.show

        def track(data, w, h, x, y):
            submit(data, w, h, x, y)
            i = player.frame.index
            if player.key == "situp" and SWAY_START <= i <= SWAY_END:
                times[i] = app.clock()
                sizes.append((w, h))

        ui.layer.show = track

        def begin():
            t = app.clock()
            player.x = 960
            player.daze = Daze(start=t - 0.53, caught=5, from_x=960, to_x=960, direction=direction)
            player.set_clip("situp", t)
            ui.refresh()
            ui.root.after(3050, ui.quit)

        ui.root.after(280, begin)
        ui.run()
        assert ui.layer.closed and not ui.error
        assert player.frame.index > SWAY_END and player.key == "situp"
    expected = list(range(SWAY_START, SWAY_END + 1))
    assert list(times) == sorted(times)
    gaps = sorted(set(expected) - times.keys())
    points = list(times.values())
    delays = [(b - a) * 1000 for a, b in zip(points, points[1:])]
    assert delays
    summary = [
        round(k, 2)
        for k in (
            min(delays),
            median(delays),
            quantiles(delays, n=20)[18],
            max(delays),
            pstdev(delays),
        )
    ]
    print(
        "BALANCE",
        player.daze.fall_clip,
        "zoom",
        zoom,
        "%",
        "shown",
        len(times),
        "/",
        len(expected),
        "intervals ms min/median/p95/max/sd",
        summary,
        "gaps",
        gaps,
        "largest",
        max(sizes),
        flush=True,
    )
    return gaps


if __name__ == "__main__":
    lib = Library(app.ROOT / "assets")
    for zoom in (90, 200):
        for direction in (1, -1):
            skipped = measure(lib, direction, zoom)
            if "--strict" in sys.argv:
                assert not skipped, skipped
