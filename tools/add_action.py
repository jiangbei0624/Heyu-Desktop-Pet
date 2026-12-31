"""Convert a same-camera transparent PNG sequence into a non-executable sidecar gesture.
All frames share the same pixel-space anchor. The supplied images are never modified.
"""

import argparse
import io
import json
import re
import struct
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from library import load


def build(folder, out, key, title, fps=24, foot=None, height=None, preview=None):
    if not re.fullmatch(r"[\w-]{1,40}", key) or not 1 <= len(title) <= 12:
        raise ValueError("动作标识请用字母、数字、下划线或汉字，名称限 12 字。")
    if not 1 <= fps <= 60:
        raise ValueError("帧率范围 1 到 60。")
    imgs = sorted(
        folder.glob("*.png"),
        key=lambda p: [int(v) if v.isdecimal() else v.lower() for v in re.split(r"(\d+)", p.name)],
    )
    if not 1 <= len(imgs) <= 2048:
        raise ValueError("需要 1 至 2048 帧透明 PNG。")
    out.mkdir(exist_ok=True, parents=True)
    final = out / (key + ".hya")
    info = out / (key + ".json")
    if final.exists() or info.exists():
        raise FileExistsError("已存在同名动作，请换一个标识。")
    rows = []
    buf = io.BytesIO()
    for i, f in enumerate(imgs):
        with Image.open(f, formats=["PNG"]) as original:
            if original.width * original.height > 16000000:
                raise ValueError(f)
            frame = original.convert("RGBA")
        box = frame.getbbox()
        if not box or frame.getchannel("A").getextrema()[0] != 0:
            raise ValueError("需要透明背景且每帧可见：" + f.name)
        if i == 0:
            size = frame.size
            anchor = foot or (frame.width / 2, box[3])
            scale = 480 / (height if height else box[3] - box[1])
            if not 0 < scale < 100:
                raise ValueError("参考高度无效。")
        if frame.size != size:
            raise ValueError("画布尺寸发生变化：" + f.name)
        l, t, r, b = box
        w = round((r - l) * scale)
        h = round((b - t) * scale)
        if not (1 <= w <= 1140 and 1 <= h <= 810):
            raise ValueError("请检查参考高度或输入尺寸。")
        tile = frame.crop(box).resize((w, h), Image.Resampling.LANCZOS)
        piece = Image.new("RGBA", (w + 4, h + 4))
        piece.paste(tile, (2, 2))
        old = buf.tell()
        piece.save(buf, format="WEBP", quality=96, method=3)
        rows.append(
            [
                buf.tell() - old,
                round((l - anchor[0]) * scale, 3) - 2,
                round((t - anchor[1]) * scale, 3) - 2,
                w + 4,
                h + 4,
                0,
                0,
            ]
        )
        if buf.tell() > 120 * 1024 * 1024:
            raise ValueError("单段动作文件请控制在 120 MiB 以内。")
    spec = dict(
        key=key, title=title, kind="pose", preview=len(imgs) // 2 if preview is None else preview
    )
    index = json.dumps(
        dict(key=key, fps=fps, n=len(imgs), frames=rows), separators=(",", ":")
    ).encode()
    if not 0 <= spec["preview"] < len(imgs):
        raise ValueError("预览帧超出范围。")
    with final.open("xb") as dst:
        dst.write(b"HY31" + struct.pack("<I", len(index)) + index)
        dst.write(buf.getbuffer())
    clip = load(out, spec, external=True)
    clip.read(clip.preview)
    with info.open("x", encoding="utf8") as dst:
        json.dump(spec, dst, ensure_ascii=False, indent=2)
    return final, info


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("folder", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("key")
    cli.add_argument("title")
    cli.add_argument("--fps", type=int, default=24)
    cli.add_argument("--foot", nargs=2, type=float)
    cli.add_argument("--height", type=float)
    cli.add_argument("--preview", type=int)
    a = cli.parse_args()
    print(*build(a.folder, a.output, a.key, a.title, a.fps, a.foot, a.height, a.preview), sep="\n")
