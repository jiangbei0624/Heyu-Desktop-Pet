"""Bounded AVIF sequences for the pet's built-in actions only.

Each packet contains a short group of full-resolution frames with one coordinate
system. Frame crops return separate images, so cached decoder state is never
mutated by the renderer. External HY31 WebP packs are handled by library.py.
"""

from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from threading import Lock

from PIL import AvifImagePlugin, Image

# Two playback workers can decode different packets simultaneously. Avoid
# creating a machine-wide thread pool per AVIF sequence.
AvifImagePlugin.DEFAULT_MAX_THREADS = 1
_MATTE = [0 if a < 9 else 255 if a > 246 else a for a in range(256)]
_open_lock = Lock()


@dataclass(frozen=True, slots=True)
class Page:
    width: int
    height: int
    count: int
    index: int
    x: int
    y: int


def entries(rows, groups):
    """Validate the packet table and yield frame-local crops and data advances."""
    if not isinstance(groups, list) or not 1 <= len(groups) <= len(rows):
        raise ValueError("动作分组数量异常")
    i = 0
    for group in groups:
        if not isinstance(group, list) or len(group) != 4 or any(type(v) is not int for v in group):
            raise ValueError("动作分组缺失")
        count, length, width, height = group
        if not (
            1 <= count <= 48
            and 32 <= length <= 8 * 1024 * 1024
            and 1 <= width <= 1600
            and 1 <= height <= 1600
            and i + count <= len(rows)
        ):
            raise ValueError("动作分组超出范围")
        for j in range(count):
            r = rows[i]
            if not isinstance(r, list) or len(r) not in (8, 9):
                raise ValueError("动作裁剪索引缺失")
            x, y, w, h = r[0], r[1], r[4], r[5]
            if any(type(v) is not int for v in (x, y, w, h)) or not (
                0 <= x < x + w <= width and 0 <= y < y + h <= height
            ):
                raise ValueError("动作裁剪超出画面")
            page = Page(width, height, count, j, x, y)
            yield [length, *r[2:]], page
            i += 1
    if i != len(rows):
        raise ValueError("动作分组不完整")


class Decoder:
    def __init__(self, path, offset, length, shape):
        with path.open("rb") as handle:
            handle.seek(offset)
            data = handle.read(length)
        if len(data) != length:
            raise ValueError("动作数据不完整")
        self.lock = Lock()
        self.image = im = Image.open(BytesIO(data), formats=["AVIF"])
        if im.mode != "RGBA" or (im.width, im.height, im.n_frames) != shape:
            im.close()
            raise ValueError("动画画面格式或尺寸异常")

    def crop(self, page, w, h):
        with self.lock:
            self.image.seek(page.index)
            result = self.image.crop((page.x, page.y, page.x + w, page.y + h))
        # Suppress sub-visible quantization noise around the cutout. The original
        # pre-rendered frames have a two-pixel transparent filtering border.
        alpha = result.getchannel("A").point(_MATTE)
        for box in [(0, 0, w, 1), (0, h - 1, w, h), (0, 0, 1, h), (w - 1, 0, w, h)]:
            alpha.paste(0, box)
        result.putalpha(alpha)
        return result


@lru_cache(maxsize=3)
def _open(path, offset, length, shape):
    return Decoder(path, offset, length, shape)


def read(path, cell):
    page = cell.page
    with _open_lock:
        decoder = _open(path, cell.offset, cell.length, (page.width, page.height, page.count))
    return decoder.crop(page, cell.w, cell.h)


def clear():
    with _open_lock:
        _open.cache_clear()
