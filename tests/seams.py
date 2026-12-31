"""Compare premultiplied motion at joins in presentation coordinates. No resampling."""

import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base / "src"))
from dreams import wake_route
from library import Library
from reactions import (
    CATCH,
    CYCLE,
    RECOVER,
    SEATED,
    SETTLE,
    SINK_AT,
    SIT_LENGTH,
    SWAY_END,
    SWAY_START,
    TOUCH_FRAMES,
    landing_offset,
)

folder = base / "src" / "assets"
lib = Library(folder)


def frame(k, i):
    clip = lib[k]
    a = clip.cells[i]
    pix = clip.read(i).convert("RGBa")
    canvas = Image.new("RGBa", (1400, 960))
    canvas.paste(pix, (700 + round(a.left), 800 + round(a.top)))
    return Image.frombytes("RGBA", canvas.size, canvas.tobytes())


def compare(a, i, b, j):
    aa = frame(a, i)
    bb = frame(b, j)
    diff = ImageChops.difference(aa, bb)
    stat = ImageStat.Stat(diff)
    return round(sum(stat.sum) / 4 / 170000, 3)


for key, clip in lib.items():
    if key in (
        "carry",
        "panic",
        "turn",
        "turnrise",
        "stir",
        "settle",
        "sleep",
        "stunned",
        "orbit",
        "seatin",
    ):
        continue
    end = clip.after or "idle"
    if end not in lib:
        continue
    print(
        "%12s> %-10s    %5.2f  %5.2f  %5.2f"
        % (key, end, compare(key, -2, key, -1), compare(key, -1, end, 0), compare(end, 0, end, 1))
    )
    if clip.exposed:
        print("  entry", compare("idle", 0, key, 0))

for a, i, b, j in [
    ("sleep", 239, "sleep", 132),
    ("sleep", 239, "turn", 0),
    ("turn", 161, "turn", 54),
    ("turn", 215, "sleep", 132),
    ("turnrise", 23, "wake", 0),
    ("idle", 0, "panic", 0),
    ("panic", 7, "panic", CATCH + 2 * CYCLE),
    ("panic", 109, "stunned", 109),
]:
    print(a, i, "->", b, j, compare(a, i, b, j))
for bank in range(5):
    first = CATCH + bank * CYCLE
    print("panic loop", bank, compare("panic", first + CYCLE - 1, "panic", first))
for phase in (0, 8, 15, 19, 23, 31, 54, 91, 125, 151, 162, 183, 195, 207, 215):
    route = wake_route(phase)
    print(
        "wake from",
        phase,
        compare("turn", phase, "turnrise", route[0]),
        compare("turnrise", route[5], "turnrise", route[6])
        if len(route) > 6
        else compare("turnrise", route[5], "wake", 0),
    )
for i in range(CATCH + 2 * CYCLE, CATCH + 3 * CYCLE, 4):
    start = landing_offset(i)
    print(
        "settle",
        i,
        compare("panic", i, "settle", start),
        compare("settle", start + SETTLE - 1, "land", SETTLE),
    )
    start = landing_offset(i, TOUCH_FRAMES)
    print(
        "seatin",
        i,
        compare("stunned", i, "seatin", start),
        compare("seatin", start + TOUCH_FRAMES - 1, "situp", TOUCH_FRAMES),
        compare("seatin", start + TOUCH_FRAMES - 1, "situpL", TOUCH_FRAMES),
    )
for bank in ("situp", "situpL"):
    for i in (
        TOUCH_FRAMES,
        TOUCH_FRAMES + 1,
        16,
        SWAY_START,
        22,
        30,
        38,
        42,
        49,
        51,
        55,
        56,
        60,
        65,
        75,
        84,
        96,
        101,
        110,
        124,
        146,
        156,
        SWAY_END,
        SWAY_END + 5,
        184,
        SINK_AT,
        SINK_AT + 5,
        SEATED,
        SEATED + 12,
        RECOVER,
        RECOVER + 13,
        SIT_LENGTH - 1,
    ):
        print("stumble and sit", bank, i, compare(bank, i - 1, bank, i))
    print("return", bank, compare(bank, SIT_LENGTH - 1, "idle", 0))
