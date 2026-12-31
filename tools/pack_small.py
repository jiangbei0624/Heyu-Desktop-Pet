"""Compact animation packets from the original Blender renders (no frame dropping).
Run with CPython + Pillow 13.0.0. Original HY31 streams supply the authored
frame anchors, timings and interaction metadata. No double compression of pixels.
"""

import argparse
import io
import json
import struct
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "src" / "assets"


def chunks(key, total):
    # Align the first random-access packet to the action's entry and split
    # frequent seek targets at natural pose boundaries.
    if key in ("panic", "stunned"):
        return [8] + [16] * 15
    if key == "sleep":
        return [33] * 4 + [36] * 3
    if key == "turn":
        return [27] * 8
    if key == "turnrise":
        return [24] + [36] * 15 + [18]
    if key == "seatin":
        return [40] * 14
    if key == "settle":
        return [36] * 9 + [12]
    if key == "stir":
        return [36] * 6
    if key in ("situp", "situpL"):
        return [10] + [42] * 6 + [38]
    if key == "orbit":
        return [20] * 4
    if key in ("tea", "chase", "chaseL"):
        limit = 36
    else:
        limit = 48
    num = (total + limit - 1) // limit
    return [(i + 1) * total // num - i * total // num for i in range(num)]


def pixel_frame(folder, key, i, c):
    if key == "crane":
        if i < 12:
            key = "crane_in"
        else:
            i -= 12
    path = folder / key / f"{i:04d}.png"
    with Image.open(path) as im:
        assert im.mode == "RGBA", path
        box = im.getchannel("A").point([0] * 5 + [255] * 251).getbbox()
        x, y, r, b = box
        cropped = im.crop((x - 2, y - 2, r + 2, b + 2))
        assert cropped.size == (c[2], c[3]), (path, cropped.size, c[2:4])
        return cropped


def apron(im):
    # Extend the local colour under the alpha matte to avoid black ringing on
    # a light desktop. This affects hidden colour, never the visible silhouette.
    mask = im.getchannel("A")
    soft = im.convert("RGBa").filter(ImageFilter.BoxBlur(10)).convert("RGBA")
    fill = Image.new("RGB", im.size, (115, 110, 109))
    fill.paste(soft.convert("RGB"), mask=soft.getchannel("A").point(lambda x: min(255, x * 4)))
    fill.paste(im.convert("RGB"), mask=mask.point(lambda x: min(255, x * 5)))
    fill.putalpha(mask)
    return fill


def geometry(rows):
    x0 = min(c[0] for c in rows)
    y0 = min(c[1] for c in rows)
    xs = [round(c[0] - x0) for c in rows]
    ys = [round(c[1] - y0) for c in rows]
    width = max(x + c[2] for x, c in zip(xs, rows))
    height = max(y + c[3] for y, c in zip(ys, rows))
    return (width + width % 2, height + height % 2), list(zip(xs, ys))


def encode(inputs):
    key, start, rows, fps, folder, q, speed = inputs
    size, xy = geometry(rows)
    seq = []
    for j, (c, (x, y)) in enumerate(zip(rows, xy)):
        plane = Image.new("RGBA", size)
        plane.paste(pixel_frame(folder, key, start + j, c), (x, y))
        seq.append(apron(plane))
    buf = io.BytesIO()
    seq[0].save(
        buf,
        "AVIF",
        save_all=True,
        append_images=seq[1:],
        duration=round(1000 / fps),
        subsampling="4:4:4",
        quality=q,
        speed=speed,
        max_threads=1,
        codec="aom",
    )
    data = buf.getvalue()
    with Image.open(io.BytesIO(data), formats=["AVIF"]) as check:
        assert check.n_frames == len(rows) and check.size == size and check.mode == "RGBA"
    return [len(rows), len(data), *size], [[x, y, *row] for (x, y), row in zip(xy, rows)], data


def stream(pool, original, frames, dest, key, q, speed):
    start = time.perf_counter()
    with (original / (key + ".hya")).open("rb") as f:
        assert f.read(4) == b"HY31"
        raw = json.loads(f.read(struct.unpack("<I", f.read(4))[0]))
    rows = [r[1:] for r in raw.pop("frames")]
    assert raw["key"] == key and len(rows) == raw["n"]
    counts = chunks(key, len(rows))
    assert sum(counts) == len(rows) and min(counts) > 0 and max(counts) <= 48, (key, counts)
    jobs = []
    offset = 0
    for count in counts:
        jobs.append((key, offset, rows[offset : offset + count], raw["fps"], frames, q, speed))
        offset += count
    groups = []
    mapping = []
    content = []
    for group, indices, data in pool.map(encode, jobs):
        groups.append(group)
        mapping.extend(indices)
        content.append(data)
    info = dict(**raw, frames=mapping, groups=groups, quality=q)
    header = json.dumps(info, separators=(",", ":")).encode()
    target = dest / (key + ".hya")
    tmp = target.with_suffix(".hya.part")
    with tmp.open("wb") as f:
        f.write(b"HY32" + struct.pack("<I", len(header)) + header)
        for data in content:
            f.write(data)
    tmp.replace(target)
    print(
        key,
        len(mapping),
        "frames",
        round(target.stat().st_size / 2**20, 3),
        "MiB",
        round(time.perf_counter() - start, 1),
        "sec",
        flush=True,
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--old", type=Path, required=True)
    p.add_argument("--frames", type=Path, required=True)
    p.add_argument("--out", type=Path, default=DEST)
    p.add_argument("--quality", type=int, default=59)
    p.add_argument("--speed", type=int, default=6)
    p.add_argument("--workers", type=int, default=9)
    p.add_argument("--again", action="store_true")
    p.add_argument("keys", nargs="*")
    a = p.parse_args()
    assert a.out.resolve() != a.old.resolve()
    a.out.mkdir(exist_ok=True, parents=True)
    from PIL import AvifImagePlugin

    AvifImagePlugin.DEFAULT_MAX_THREADS = 1
    files = {file.stem for file in a.old.glob("*.hya")}
    assert len(files) == 32
    keys = a.keys or sorted(files, key=lambda k: -(a.old / (k + ".hya")).stat().st_size)
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for k in keys:
            assert k in files
            path = a.out / (k + ".hya")
            if path.is_file() and not a.again:
                continue
            stream(pool, a.old, a.frames, a.out, k, a.quality if k != "orbit" else 76, a.speed)
    print(
        "Total",
        round(sum(f.stat().st_size for f in a.out.glob("*.hya")) / 2**20, 3),
        "MiB",
        round(time.perf_counter() - start, 2),
        "seconds",
        flush=True,
    )


if __name__ == "__main__":
    main()
