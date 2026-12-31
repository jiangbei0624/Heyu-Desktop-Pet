"""Build indexed frame streams from Blender RGBA output. Independent WebP frames
permit immediate random access and bounded-memory decoding, even during a throw.
Usage: python tools/pack.py all|ready|idle ... ; python tools/pack.py verify
"""

import io
import json
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

BASE = Path(__file__).resolve().parents[1]
ASSETS = BASE / "src" / "assets"
SRC = BASE / "frames"
CAT = json.loads((ASSETS / "catalog.json").read_text("utf8"))
SIGN = b"HY31"
ALL = [c["key"] for c in CAT["actions"]] + CAT["support"] + list(CAT.get("variants", {}).values())


def one(row):
    path, p, key = row
    ax, ay, dx, x, y, z, *crown = p
    with Image.open(path) as im:
        assert im.mode == "RGBA", (path, im.mode)
        alpha = im.getchannel("A")
        x0, y0, x1, y1 = alpha.point([0] * 5 + [255] * 251).getbbox()
        if min(x0, y0, im.width - x1, im.height - y1) < 2:
            raise ValueError(("image touches edge", path, (x0, y0, x1, y1), im.size))
        # Preserve a filtering border and the anti-aliased alpha channel.
        box = (x0 - 2, y0 - 2, x1 + 2, y1 + 2)
        img = im.crop(box)
    f = io.BytesIO()
    img.save(f, "WEBP", quality=96, method=3, lossless=False, alpha_quality=100)
    data = f.getvalue()
    cx = x * 0.875 if key in ("situp", "situpL") else 0
    if key in ("tea", "tea_out"):
        cx = (x + 194) * 0.875
    if key in ("sleep", "wake", "stir", "turn", "turnrise"):
        cx = (x - 224) * 0.875 * (1 - min(1, abs(z) / 150)) - 194 * min(1, abs(z) / 150)
    return [
        len(data),
        round(box[0] - ax, 3),
        round(box[1] - ay, 3),
        *img.size,
        dx,
        round(cx, 3),
        *crown,
    ], data


def make(key, ready=False):
    folder = SRC / key
    path = ASSETS / (key + ".hya")
    fn = folder / "map.json"
    if not fn.exists() and ready:
        return
    spec = json.loads(fn.read_text("utf8"))
    if ready and (
        not all(spec["p"]) or (path.exists() and path.stat().st_mtime > fn.stat().st_mtime)
    ):
        return
    assert spec["key"] == key and len(spec["p"]) == spec["n"] and all(spec["p"])
    tasks = [(folder / f"{i:04d}.png", p, key) for i, p in enumerate(spec.pop("p"))]
    if key == "crane":
        start = SRC / "crane_in"
        early = start / "map.json"
        if ready and not early.exists():
            return
        entry = json.loads(early.read_text("utf8"))
        if ready and not all(entry["p"]):
            return
        assert entry["fps"] == spec["fps"] and all(entry["p"])
        tasks = [(start / f"{i:04d}.png", p, key) for i, p in enumerate(entry["p"])] + tasks
        spec["n"] = len(tasks)
    t = time.perf_counter()
    tmp = path.with_suffix(".tmp")
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows, content = zip(*pool.map(one, tasks))
    meta = json.dumps({**spec, "frames": rows}, separators=(",", ":")).encode()
    with open(tmp, "wb") as fd:
        fd.write(SIGN)
        fd.write(struct.pack("<I", len(meta)))
        fd.write(meta)
        for b in content:
            fd.write(b)
    tmp.replace(path)
    print(
        key,
        spec["n"],
        round(path.stat().st_size / 1048576, 2),
        "MiB",
        round(time.perf_counter() - t, 1),
        "seconds",
        flush=True,
    )
    if key == "idle":
        # Build only the Windows icon from the first rendered pose.
        with Image.open(tasks[0][0]) as im:
            icon = im.crop((154, 90, 430, 366))
            icon.save(
                ASSETS / "heyu.ico", sizes=[(k, k) for k in (16, 24, 32, 48, 64, 96, 128, 256)]
            )


def check():
    total = 0
    for key in ALL:
        with (ASSETS / (key + ".hya")).open("rb") as f:
            assert f.read(4) == SIGN
            info = json.loads(f.read(struct.unpack("<I", f.read(4))[0]))
            assert info["key"] == key and info["n"] == len(info["frames"])
            for size, x, y, w, h, dx, cx, *crown in info["frames"]:
                assert len(crown) == (1 if key in ("stunned", "seatin", "situp", "situpL") else 0)
                data = f.read(size)
                with Image.open(io.BytesIO(data), formats=["WEBP"]) as im:
                    assert im.size == (w, h) and im.mode == "RGBA"
                    im.load()
                    assert im.getchannel("A").getextrema() == (0, 255)
                total += 1
            assert not f.read(1)
        print(key, "checked", len(info["frames"]), flush=True)
    print("ALL FRAMES OK", total)


if __name__ == "__main__":
    for k in sys.argv[1:]:
        if k == "verify":
            check()
        else:
            for a in ALL if k in ("all", "ready") else [k]:
                make(a, k == "ready")
