"""Resolution-independent weather glyphs and the card background."""

from functools import lru_cache
from math import cos, pi, sin

from PIL import Image, ImageColor, ImageDraw


@lru_cache(maxsize=48)
def glyph(kind, pixels, night=False):
    im = Image.new("RGBA", (192, 192))
    d = ImageDraw.Draw(im)
    if kind in ("sun", "fair"):
        cx, cy, r = (98, 94, 49) if kind == "sun" else (124, 66, 34)
        if not night:
            for i in range(8):
                a = i * pi * 0.25
                v, w = cos(a), sin(a)
                d.line(
                    (cx + v * r * 1.21, cy + w * r * 1.21, cx + v * r * 1.58, cy + w * r * 1.58),
                    fill="#e3922c",
                    width=10,
                )
        else:
            r = round(r * 1.24)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#ffda83" if night else "#f8b43b")
        if night:
            d.ellipse(
                (cx - r * 0.48, cy - r * 1.42, cx + r * 1.52, cy + r * 0.58), fill=(0, 0, 0, 0)
            )
    if kind != "sun":
        y = {"fair": 116, "cloud": 108}.get(kind, 84)
        color = "#92b5cb" if not night else "#afc6e0"
        if kind == "thunder":
            color = "#647e9a"
        d.ellipse((21, y - 36, 90, y + 30), fill=color)
        d.ellipse((51, y - 66, 137, y + 20), fill=color)
        d.ellipse((103, y - 33, 170, y + 30), fill=color)
        d.rectangle((52, y, 139, y + 30), fill=color)
        if kind == "rain":
            for x in (55, 99, 143):
                d.line((x, 131, x - 13, 164), fill="#4487b2", width=12)
        if kind == "fog":
            d.rounded_rectangle((24, 127, 128, 138), 6, fill="#89a3af")
            d.rounded_rectangle((55, 151, 160, 162), 6, fill="#89a3af")
        if kind == "snow":
            for x in (55, 99, 143):
                for a in (0, pi / 3, pi * 2 / 3):
                    u, v = cos(a) * 15, sin(a) * 15
                    d.line((x - u, 148 - v, x + u, 148 + v), fill="#4e96b5", width=6)
        if kind == "thunder":
            d.polygon(
                [(95, 92), (123, 92), (103, 126), (127, 126), (78, 181), (91, 140), (66, 140)],
                fill="#f4b044",
            )
    return im.resize((pixels, pixels), Image.Resampling.LANCZOS)


@lru_cache(maxsize=8)
def landscape(w, h, kind, night):
    a, b = (
        ("#263550", "#566887")
        if night
        else (
            ("#dce9f3", "#eef3f6")
            if kind in ("rain", "fog", "thunder", "snow", "cloud")
            else ("#cde9f1", "#fff1db")
        )
    )
    top, bottom = ImageColor.getrgb(a), ImageColor.getrgb(b)
    # Render to a 3x surface and downsample only at the final DPI.
    im = Image.new("RGBA", (1236, 522))
    d = ImageDraw.Draw(im)
    for y in range(522):
        f = y / 521
        d.line((0, y, 1236, y), fill=tuple(round(a * (1 - f) + b * f) for a, b in zip(top, bottom)))
    if night:
        for x, y, r in [
            (498, 112, 5),
            (728, 55, 5),
            (588, 201, 7),
            (874, 132, 4),
            (810, 198, 6),
            (1125, 204, 5),
            (1164, 89, 8),
            (685, 174, 4),
            (935, 52, 5),
            (521, 298, 4),
            (800, 276, 3),
        ]:
            d.polygon(
                [
                    (x, y - 2 * r),
                    (x + r * 0.4, y - r * 0.3),
                    (x + r * 1.45, y),
                    (x + r * 0.4, y + r * 0.3),
                    (x, y + 2 * r),
                    (x - r * 0.4, y + r * 0.3),
                    (x - r * 1.45, y),
                    (x - r * 0.4, y - r * 0.3),
                ],
                fill="#ffe5ae",
            )
    for k, (y, shade, peak) in enumerate(
        [
            (336, "#4a617d" if night else "#c3dbd8", 0.65),
            (396, "#354a69" if night else "#aecac6", 0.53),
            (456, "#2c405c" if night else "#94b4b5", 0.38),
        ]
    ):
        edge = []
        for x in range(0, 1240, 4):
            f = x / 1236
            amp = pow(f, 2) * 1.05
            crest = (
                24 * sin(x * 0.024 + 2 * k)
                + 50 * cos(x * 0.0141 + 4 * k)
                + 75 * sin(x * 0.0057 + k)
            ) * amp
            edge.append((x, y + (1 - f) * 135 + crest - 90 * f * peak))
        d.polygon([*edge, (1236, 522), (0, 522)], fill=shade)
    d.ellipse((783, 454, 1110, 483), fill="#26394f" if night else "#779897")
    d.ellipse((834, 456, 1059, 478), fill="#23324b" if night else "#719391")
    im.alpha_composite(glyph(kind, 173, night), (611, 49))
    mask = Image.new("L", im.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 1235, 521), 43, fill=255)
    im.putalpha(mask)
    return im.resize((w, h), Image.Resampling.LANCZOS)
