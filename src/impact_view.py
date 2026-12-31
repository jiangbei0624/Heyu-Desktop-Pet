"""Independent effects drawn above the real 3D animation.

All coordinates here are relative to the already-trimmed body. The frame's
crown anchor comes from the Blender head bone. Effects may extend the alpha
surface, never the physics or grab offset. No native controls or focus steals.
"""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reactions import ORBIT_PERIOD, RECOVER, SEATED, pose_time
from settings import clamp


def smooth(start, end, t):
    x = max(0, min(1, (t - start) / (end - start)))
    return x * x * (3 - 2 * x)


@lru_cache(maxsize=15)
def _type(size):
    path = Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts"
    for name in ("msyhbd.ttc", "msyh.ttc", "simhei.ttf", "simsun.ttc", "Dengb.ttf"):
        try:
            return ImageFont.truetype(str(path / name), size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _fade(im, level):
    if level >= 20:
        return im
    im = im.copy()
    im.putalpha(im.getchannel("A").point([round(x * level / 20) for x in range(256)]))
    return im


@lru_cache(maxsize=28)
def thought(line, px, to_left):
    """Compact porcelain-coloured thought balloon with two separate beads."""
    aa = 3
    n = px * aa
    font = _type(n)
    x0, y0, x1, y1 = font.getbbox(line)
    pad = round(0.91 * n)
    w = x1 - x0 + pad * 2
    h = round(1.95 * n)
    margin = round(n * 0.20)
    total = h + round(n * 1.09)
    im = Image.new("RGBA", (w + 2 * margin, total + 2 * margin))
    draw = ImageDraw.Draw(im)
    left = margin
    top = margin
    right = left + w
    base = top + h
    radius = round(h * 0.48)
    border = max(2, round(n * 0.063))
    fill = "#fff8e9"
    bronze = "#d09a61"
    shadow = (73, 41, 40, 77)

    def box(dy):
        return (left, top + dy, right, base + dy)

    draw.rounded_rectangle(box(round(n * 0.11)), radius, shadow)
    draw.rounded_rectangle(box(0), radius, fill, outline=bronze, width=border)
    draw.rounded_rectangle(
        (left + 2 * border, top + 2 * border, right - 2 * border, base - 2 * border),
        radius - border,
        outline="#ffffff",
        width=max(1, border // 2),
    )
    for x in (left + pad * 0.50, right - pad * 0.50):
        y = top + h * 0.50
        a = n * 0.10
        draw.polygon([(x - a, y), (x, y - a * 1.38), (x + a, y), (x, y + a * 1.38)], fill="#efad61")
    for j, (u, v, r) in enumerate(((1.29, 0.38, 0.21), (0.87, 0.86, 0.125))):
        x = left + (w - u * n if to_left else u * n)
        y = base + v * n
        q = r * n
        draw.ellipse((x - q, y - q + border, x + q, y + q + border), shadow)
        draw.ellipse((x - q, y - q, x + q, y + q), fill, bronze, max(1, round(border * 0.86)))
    draw.text((left + pad - x0, top + (h - y1 + y0) / 2 - y0), line, font=font, fill="#593a36")
    return im.resize((round(im.width / aa), round(im.height / aa)), Image.Resampling.LANCZOS)


@dataclass(frozen=True, slots=True)
class Sticker:
    key: tuple
    x: int
    y: int
    img: Image.Image


class ImpactView:
    def __init__(self, library):
        self.library = library
        self._ring = lru_cache(maxsize=ORBIT_PERIOD + 18)(self._read_star_frame)
        self._balloon = lru_cache(maxsize=15)(self._read_balloon)

    def clear(self):
        self._ring.cache_clear()
        self._balloon.cache_clear()
        thought.cache_clear()

    def _read_star_frame(self, i, w, h, alpha):
        img = self.library["orbit"].read(i)
        return _fade(img.resize((w, h), Image.Resampling.LANCZOS), alpha)

    def _read_balloon(self, line, px, to_left, k):
        full = thought(line, px, to_left)
        scale = k / 100.0
        # A very short spring, followed by full-resolution, stationary text.
        if k == 100:
            return full
        im = full.resize(
            (round(full.width * scale), round(full.height * scale)), Image.Resampling.LANCZOS
        )
        return _fade(im, min(20, max(0, round((scale - 0.68) * 62))))

    def layers(self, player, body):
        episode = player.daze
        if not episode or player.key not in ("situp", "carry"):
            return []
        seated = player.key == "situp"
        tick = player.frame.index if seated else -1
        # Preserve the airborne phase at contact. During the landing the
        # orbit and body share a frame index, including when a timer is late.
        elapsed = episode.phase(player.start) + tick if seated else episode.phase(player.last_tick)
        gx, gy, bw, bh = body
        g = player.layout
        s = g.scale
        c = player.cell
        cx = round((c.crown - c.left) * s)
        out = []
        after = pose_time(tick - RECOVER)
        if after < 4:
            phase = elapsed % ORBIT_PERIOD
            show = smooth(-3, 4, pose_time(elapsed)) * (1 - smooth(-6, 4, after))
            if show > 0.01:
                spot = self.library["orbit"].cells[phase]
                # At the ceiling the orbit moves just over the crimson crest.
                # Neither the actor nor the user's pointer is displaced.
                magnify = s * (0.72 + 0.28 * show)
                w, h = max(1, round(spot.w * magnify)), max(1, round(spot.h * magnify))
                x = round(cx + spot.left * magnify)
                y = round(-48 * s + spot.top * magnify)
                x = round(clamp(g.left - gx, g.right - gx - w, x))
                y = round(clamp(g.top - gy, g.floor - gy - h, y))
                key = phase, w, h, max(1, round(20 * show))
                out.append(Sticker(("ring", *key), x, y, self._ring(*key)))
        if tick >= SEATED - 1 and after < 30 and episode.phrase:
            # Keep the selected side for the entire reaction. Use the larger
            # open side instead of moving the actor to make room.
            to_left = episode.to_x > (g.left + g.right) / 2
            px = max(13, round(s * 35))
            t = pose_time(tick - SEATED)
            level = (
                0.70
                + 0.30 * smooth(-2, 5, t)
                + 0.066 * smooth(1, 5, t) * (1 - smooth(5, 10, t))
                - 0.3 * smooth(22, 30, after)
            )
            key = episode.phrase, px, to_left, round(level * 100)
            im = self._balloon(*key)
            gap = round(160 * s)
            anchor = round((0.22 * c.crown - c.left) * s)
            x = anchor - gap - im.width if to_left else anchor + gap
            x = round(clamp(g.left - gx, g.right - gx - im.width, x))
            y = max(round(8 * s), round(111 * s) - im.height)
            # Choose one lane from the whole episode, including the balloon's
            # overshoot. The head swings across the old per-frame threshold
            # during the faint, which used to teleport the text above the stars.
            full = thought(episode.phrase, px, to_left)
            room = episode.to_x - g.left if to_left else g.right - episode.to_x
            top = self.library.extents[episode.fall_clip][1]
            overhead = g.floor - g.top - (119 - top) * s
            if room < 1.07 * full.width + 181 * s + 2 and overhead > 1.07 * full.height + 2:
                y = round(-117 * s - im.height)
                x = round(clamp(g.left - gx, g.right - gx - im.width, anchor - im.width / 2))
            if im.width > g.right - g.left:
                w = g.right - g.left
                im = im.resize(
                    (w, max(1, round(im.height * w / im.width))), Image.Resampling.LANCZOS
                )
                x = g.left - gx
            y = round(clamp(g.top - gy, g.floor - gy - im.height, y))
            out.append(Sticker(("thought", *key, im.size), x, y, im))
        return out

    @staticmethod
    def combine(data, w, h, stamps):
        """Build only the union, preserving full transparency for hit testing."""
        left = min(0, *(i.x for i in stamps))
        top = min(0, *(i.y for i in stamps))
        right = max(w, *(i.x + i.img.width for i in stamps))
        bottom = max(h, *(i.y + i.img.height for i in stamps))
        canvas = Image.new("RGBA", (right - left, bottom - top))
        actor = Image.frombytes("RGBa", (w, h), data, "raw", "BGRa").convert("RGBA")
        canvas.paste(actor, (-left, -top))
        for stamp in stamps:
            canvas.alpha_composite(stamp.img, (stamp.x - left, stamp.y - top))
        return canvas.convert("RGBa").tobytes("raw", "BGRa"), canvas.width, canvas.height, left, top
