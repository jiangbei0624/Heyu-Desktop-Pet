"""Small, reusable vector drawings for the reminder windows.

Coordinates are logical pixels. Rasterise once per display scale, with an
antialiased silhouette. No network requests, system themes or icon fonts.
"""

import math
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter

PAPER = "#fff9e9"
BROWN = "#493a32"
COCOA = "#614934"
TAUPE = "#77624f"
LEAF = "#36674f"
BRICK = "#a44632"
HONEY = "#ffd366"
MINT = "#e3f2d8"
OAT = "#f5ead1"
WHITE = "#fffefa"


def rgb(c):
    return tuple(bytes.fromhex(c[1:])) if isinstance(c, str) else c


def mix(a, b, t):
    return tuple(round(c + (d - c) * t) for c, d in zip(rgb(a), rgb(b)))


class Brush:
    def __init__(self, w, h, k=3, base=(0, 0, 0, 0)):
        self.k = k
        self.im = Image.new("RGBA", (round(w * k), round(h * k)), base)
        self.d = ImageDraw.Draw(self.im)

    def xy(self, coords):
        return tuple(round(c * self.k) for c in coords)

    def box(self, x, y, w, h, c, r=0):
        self.d.rounded_rectangle(
            self.xy((x, y, x + w - 1 / self.k, y + h - 1 / self.k)), round(r * self.k), fill=c
        )

    def ellipse(self, x, y, rx, ry, c):
        self.d.ellipse(self.xy((x - rx, y - ry, x + rx, y + ry)), fill=c)

    def dot(self, x, y, r, c):
        self.ellipse(x, y, r, r, c)

    def path(self, pts, c):
        self.d.polygon([self.xy(p) for p in pts], fill=c)

    def stroke(self, pts, c, w=1.6):
        self.d.line([self.xy(p) for p in pts], c, width=max(1, round(w * self.k)), joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.dot(x, y, w / 2, c)

    def arc(self, x, y, r, a, b, c, w):
        self.stroke(
            [
                (x + r * math.cos(math.radians(i)), y + r * math.sin(math.radians(i)))
                for i in range(a, b + 1, 6)
            ],
            c,
            w,
        )

    def shade(self, x, y, w, h, r, top, bottom):
        x, y, w, h = self.xy((x, y, w, h))
        mask = Image.new("L", (w, h))
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), round(r * self.k), fill=255)
        ramp = Image.new("RGB", (1, h))
        ramp.putdata([mix(top, bottom, t / (h - 1)) for t in range(h)])
        self.im.paste(ramp.resize((w, h)), (x, y), mask)

    def finish(self, width, height):
        return self.im.resize((width, height), Image.Resampling.LANCZOS)


def flare(b, x, y, r, c, ratio=1.18):
    # A four-point sparkle with gently scooped sides.
    pts = []
    for i in range(48):
        a = 2 * math.pi * i / 48
        pts.append((x + r * math.cos(a) ** 3, y + ratio * r * math.sin(a) ** 3))
    b.path(pts, c)


def star(b, x, y, r, c, angle=-0.2):
    p = []
    for i in range(10):
        a = math.tau * i / 10 - math.pi / 2 + angle
        l = r * (1 if i % 2 == 0 else 0.57)
        p.append((x + l * math.cos(a), y + l * math.sin(a)))
    b.path(p, c)
    b.stroke(p + [p[0]], c, r * 0.26)


def sprout(b, x, y, r, angle, c):
    # Two gently bent lanceolate leaves.
    def at(a, d):
        return x + math.cos(a) * d, y + math.sin(a) * d

    for off, size in ((-0.55, 0.76), (0.47, 1.0)):
        a = angle + off
        pts = [(x, y)]
        for i in range(26):
            t = i / 25 * math.pi * 2
            l = math.sin(t / 2) ** 2
            w = math.sin(t) * 0.244
            u, v = at(a, size * r * l)
            pts.append((u - math.sin(a) * w * r, v + math.cos(a) * w * r))
        b.path(pts, c)


def blossom(b, x, y, r, fill, center):
    for i in range(5):
        a = math.tau * i / 5 - 0.3
        b.dot(x + math.cos(a) * 0.58 * r, y + math.sin(a) * 0.58 * r, r * 0.47, fill)
    b.dot(x, y, r * 0.34, center)


def cloud(b, x, y, size, c):
    b.box(x, y, 46 * size, 5 * size, c, 2.5 * size)
    for a, r in [(10, 5), (19, 11), (30, 7), (39, 3)]:
        b.ellipse(x + a * size, y + 1 * size, r * size, 0.86 * r * size, c)
    b.box(x + 49 * size, y + 3 * size, 6 * size, 2 * size, c, size)


def tree(b, x, y, r, c1, c2):
    b.box(x - r * 0.118, y - r * 0.7, 0.24 * r, r * 0.83, "#a48651", r * 0.08)
    b.ellipse(x, y - r * 0.99, r * 0.62, r * 0.86, c1)
    b.ellipse(x - r * 0.18, y - r * 1.23, r * 0.42, r * 0.56, c2)


def field(b, w, base):
    # Horizon. A few bands of colour keep this readable even at tray scale.
    b.ellipse(47, base + 1, 158, 46, "#abd8b4")
    b.ellipse(0, base + 7, 120, 59, "#d2e6a1")
    b.ellipse(126, base + 18, 122, 56, "#c5df8f")
    for x, y, r in (
        (8, base - 29, 17),
        (25, base - 38, 10),
        (135, base - 37, 16),
        (153, base - 29, 9),
    ):
        tree(b, x, y, r, "#86b97a", "#a0cf7b")
    b.ellipse(103, base + 22, 130, 49, "#99cb79")
    b.ellipse(1, base + 28, 108, 65, "#a7d372")
    for x, y, r in [
        (11, base - 12, 13),
        (22, base - 6, 15),
        (134, base - 2, 15),
        (149, base - 4, 9),
    ]:
        b.dot(x, y, r, "#76b276")
        b.dot(x - 2, y - 5, r * 0.74, "#89c46e")


def sky(b, w, h, end):
    b.shade(0, 0, w, h, 0, "#85d6f0", "#feffdc")
    cloud(b, -18, 40, 1.19, "#f5fff4")
    cloud(b, 105, 32, 0.72, "#fffef3")
    cloud(b, 10, 75, 0.54, "#e7f9ee")
    cloud(b, 131, 69, 0.85, "#ffffff")
    field(b, w, end)
    # A soft transition to a solid writing area.
    k = b.k
    mask = Image.new("L", (w * k, 1))
    values = []
    for i in range(w * k):
        q = max(0, min(1, (i / k - 96) / 71))
        values.append(round(255 * q * q * (3 - 2 * q)))
    mask.putdata(values)
    b.im.paste(PAPER, (0, 0, w * k, h * k), mask.resize(b.im.size))
    for x, y, r in [
        (35, 49, 4.5),
        (121, 38, 4.7),
        (18, 65, 2),
        (30, 33, 1.6),
        (8, 56, 1.4),
        (128, 58, 1.7),
        (140, 54, 2),
    ]:
        flare(b, x, y, r, "#fffef2")


def front(b, y):
    # Meadow foreground frames the character's waist.
    for x, dy, r in [
        (-1, 6, 21),
        (14, 6, 17),
        (27, 10, 16),
        (44, 10, 13),
        (60, 11, 10),
        (93, 13, 15),
        (114, 11, 15),
        (128, 7, 13),
        (143, 10, 9),
    ]:
        b.dot(x, y + dy, r, "#acd077")
    for x, dy, r, c in [
        (9, 0, 15, "#679f63"),
        (16, -3, 21, "#559261"),
        (28, 3, 15, "#7aaf5f"),
        (132, 3, 21, "#75a967"),
        (139, 4, 15, "#8fbd64"),
        (109, 8, 14, "#699e62"),
    ]:
        sprout(b, x, y + dy, r, -1.44, c)
    for x, dy, r, c in [
        (12, -8, 4.1, WHITE),
        (27, -5, 5.2, "#ffdc83"),
        (40, 0, 4.4, WHITE),
        (118, 1, 5.4, WHITE),
        (137, -6, 4.1, "#ffdf71"),
        (10, 2, 2.4, "#ffefab"),
        (152, 0, 2.7, WHITE),
    ]:
        blossom(b, x, y + dy, r, c, "#f8a342")
    for x, dy, r in [
        (0, 19, 25),
        (19, 22, 29),
        (43, 18, 25),
        (64, 15, 20),
        (80, 12, 18),
        (103, 18, 22),
        (124, 15, 16),
        (147, 20, 20),
    ]:
        b.dot(x, y + dy, r, PAPER)
    b.box(0, y + 5, 190, 800, PAPER)


def portrait(b, clip, pose, cx, y, height, sticker=2.1):
    # The native Blender frame remains at its original proportions. The canvas
    # is a viewport for the head and raised hand, with no speech balloons.
    im = clip.read(clip.preview)
    if pose == "curious":
        im = im.crop((76, 6, min(345, im.width), im.height))
    if pose == "heart":
        im = im.crop((0, 14, im.width, min(511, im.height)))
    k = b.k
    h = round(height * k)
    w = round(h * im.width / im.height)
    im = im.resize((w, h), Image.Resampling.LANCZOS)
    x = round(cx * k - w / 2)
    y = round(y * k)
    if sticker:
        border = round(sticker * k)
        mask = Image.new("L", (w + 2 * border, h + 2 * border))
        mask.paste(im.getchannel("A"), (border, border))
        # Expand a white rim without an expensive morphological filter.
        mask = mask.filter(ImageFilter.GaussianBlur(border * 0.74)).point(
            lambda p: min(255, max(0, (p - 10) * 14))
        )
        m = Image.new("RGBA", mask.size, "#fffef5")
        m.putalpha(mask)
        b.im.alpha_composite(m, (x - border, y - border))
    b.im.alpha_composite(im, (x, y))


def flecks(b, w, y):
    # A little orbit at the top right, kept clear of the text.
    for i in range(8):
        a = (i * 9 + 16) * math.pi / 180
        b.dot(w - 4 - 43 * math.cos(a), y + 37 * math.sin(a), 0.85, "#efce8b")
    flare(b, w - 29, y + 20, 5.8, "#edb341")
    flare(b, w - 51, y + 16, 3.1, "#e7c677")
    b.dot(w - 18, y + 29, 1.7, "#edbd53")


# Cache only plain artwork. Memo text, dates and audio never enter this cache.
@lru_cache(maxsize=6)
def card(clip, pose, w, h, width, height):
    b = Brush(w, h)
    k = b.k
    edge = 14
    base = 142
    sky(b, w, h, base)
    # Darker gold bottom lip, light top rim, with no rectangular OS colour key.
    b.box(0, base, w, h - base, PAPER)
    b.box(w - 65, 0, 65, 60, PAPER)
    flecks(b, w, 13)
    art = Brush(w, h, k)
    H = {"wave": 182, "curious": 184, "heart": 191, "bow": 174, "fan": 177}.get(pose, 182)
    portrait(art, clip, pose, 76, 4, H, 2.3)
    b.im.alpha_composite(art.im)
    front(b, base)
    star(b, 23, 74, 7, "#fffdf0")
    star(b, 23, 74, 5.4, "#ffd367")
    flare(b, 31, 85, 2.5, WHITE)
    flare(b, 138, 43, 4.6, "#ffc03c")
    b.dot(17, 89, 1.45, "#fffde6")
    out = Brush(w, h, k)
    out.box(0, edge + 1, w, h - edge - 1, "#c7a76e", 31)
    out.box(0, edge, w, h - edge - 3, "#efdaaa", 31)
    out.box(0.65, edge + 0.6, w - 1.3, h - edge - 5, "#fffdf3", 30)
    mask = Image.new("L", b.im.size)
    ImageDraw.Draw(mask).rounded_rectangle(b.xy((3, edge + 3, w - 3.3, h - 7.3)), 28 * k, fill=255)
    mask = ImageChops.lighter(mask, art.im.getchannel("A").crop((0, 0, w * k, h * k)))
    # Limit the sticker extension to the top of the frame.
    ImageDraw.Draw(mask).rectangle((0, (edge + 29) * k, w * k, h * k), fill=0)
    ImageDraw.Draw(mask).rounded_rectangle(b.xy((3, edge + 3, w - 3.3, h - 7.3)), 28 * k, fill=255)
    out.im.paste(b.im, (0, 0), mask)
    # Few golden accents, deliberately left off the text and action targets.
    return out.finish(width, height)


@lru_cache(maxsize=3)
def banner(clip, pose, w, h, width, height):
    b = Brush(w, h)
    sky(b, w, h, h - 3)
    portrait(b, clip, pose, 67, 4, 131, 1.7)
    front(b, h - 5)
    star(b, 16, 45, 4, "#ffdf70")
    flare(b, 119, 32, 4, "#ffce58")
    # Header art is on the right. The portrait itself must face the reader.
    b.im = b.im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    b.d = ImageDraw.Draw(b.im)
    b.box(0, h - 5, w, 5, PAPER)
    return b.finish(width, height)


def draw_icon(b, kind, x, y, s, c):
    """Rounded strokes in a 20×20 design square centred on (x,y)."""

    def point(a, t):
        return (x + a * s, y + t * s)

    def pen(ps, w=1.85, color=c):
        b.stroke([point(*p) for p in ps], color, s * w)

    def dot(a, t, r, color=c):
        b.dot(*point(a, t), r * s, color)

    def arc(a, t, r, f, e, w=1.85):
        b.arc(*point(a, t), r * s, f, e, c, w * s)

    def block(a, t, w, h, col, r=1.5):
        b.box(*point(a, t), s * w, s * h, col, s * r)

    if kind == "check":
        pen([(-6, 0), (-1.8, 4.1), (6.8, -4.2)], 2.7)
    elif kind == "tick":
        arc(0, 0, 8, -90, 270)
        pen([(-3.6, 0.15), (-1, 2.6), (3.7, -2.6)], 2)
    elif kind in ("clock", "snooze", "alarm"):
        arc(0, 0.7, 6.9, -90, 270)
        pen([(0, -3.3), (0, 0.65), (3.2, 2.4)], 1.8)
        if kind != "clock":
            pen([(-7.7, -5), (-5.25, -7.3)], 2.35)
            pen([(7.7, -5), (5.25, -7.3)], 2.35)
            pen([(-4, 6), (-5, 7.9)], 2)
            pen([(4, 6), (5, 7.9)], 2)
    elif kind == "date":
        block(-8, -6, 16, 14, c, 3)
        block(-6.3, -2.2, 12.6, 8.4, WHITE, 1)
        for a in [-4, 4]:
            pen([(a, -8), (a, -4.2)], 2.1)
        dot(-3, 1, 0.85)
        dot(0.2, 1, 0.85)
        dot(3.5, 1, 0.85)
        dot(-3, 4, 0.85)
        dot(0.2, 4, 0.85)
    elif kind == "mic":
        block(-3.2, -8.5, 6.4, 10.6, c, 3.1)
        arc(0, -1, 6, -4, 184)
        pen([(0, 5), (0, 8)])
        pen([(-3, 8), (3, 8)])
    elif kind == "cancel":
        pen([(-4.55, -4.55), (4.55, 4.55)], 2.3)
        pen([(4.55, -4.55), (-4.55, 4.55)], 2.3)
    elif kind == "undo":
        pen([(-4.4, -6.7), (-8, -3.1), (-4.4, 0.4)], 2)
        pen([(-7.3, -3.1), (3, -3.1)])
        arc(3, 1.7, 4.8, -90, 90)
        pen([(-3.7, 6.5), (3, 6.5)])
    elif kind == "pencil":
        pen([(-5.3, 3.4), (3.9, -5.8)], 4.8)
        pen([(5.7, -7.6), (7.1, -6.2)], 2)
        b.path([point(-8.5, 8.3), point(-7.6, 5.0), point(-5, 7.2)], c)
        pen([(0.6, 7.35), (7, 7.35)], 1.6)
    elif kind == "next":
        pen([(-2.3, -4), (2.3, 0), (-2.3, 4)], 2.1)
    elif kind == "bell":
        dot(0, -6, 2.3, c)
        dot(0, 5.6, 2.3, c)
        b.ellipse(x, y - 1.1 * s, s * 5.3, s * 5.45, c)
        b.path([point(-4.8, -2), point(4.8, -2), point(6.1, 4), point(-6.1, 4)], c)
        pen([(-6.3, 4.05), (6.3, 4.05)], 2.35)
        pen([(-2.7, -1.8), (-2, -3.4)], 1.2, "#fff9dd")
        pen([(-8.1, -3.8), (-6.8, -5.9)], 1.6)
        pen([(8.1, -3.8), (6.8, -5.9)], 1.6)
    elif kind == "note":
        block(-6.5, -7.1, 13.8, 15.6, c, 2.5)
        block(-4.5, -5.2, 10, 11.65, PAPER, 1.3)
        for a in [-3, 2.5]:
            pen([(a, -8.2), (a, -4.7)], 1.8)
        pen([(-1.85, -1), (2.8, -1)], 1.55)
        pen([(-1.85, 2.7), (1, 2.7)], 1.55)
    elif kind == "shine":
        star(b, x, y, s * 7.2, c)


@lru_cache(maxsize=52)
def icon(kind, px, color):
    b = Brush(20, 20, 5)
    draw_icon(b, kind, 10, 10, 1, color)
    return b.finish(px, px)


@lru_cache(maxsize=96)
def button_image(w, h, pw, ph, style, state, focus):
    b = Brush(w, h, 3)
    # Avoid squaring off a small button even at fractional display scale.
    margin = 2.7
    if focus:
        b.box(0, 0, w, h, LEAF, h / 2)
        b.box(1.7, 1.7, w - 3.4, h - 3.4, PAPER, (h - 3.4) / 2)
    u = w - 2 * margin
    v = h - 2 * margin
    depth = 2.65 if h >= 42 else 1.7
    if style == "sun":
        face, foot, line, gloss = "#ffdb76", "#d59836", "#e5ae43", "#ffedaa"
    elif style == "leaf":
        face, foot, line, gloss = "#d9efca", "#9fc78c", "#a6c991", "#eefbe0"
    elif style == "rose":
        face, foot, line, gloss = "#ffe6d7", "#e5b59e", "#eac6ae", "#fff5e8"
    elif style == "oat":
        face, foot, line, gloss = "#faf1da", "#d9c79e", "#e3d2ac", "#fffae9"
    elif style == "milk":
        face, foot, line, gloss = "#fffef4", "#dbc596", "#e2cfa4", "#fffefa"
    else:
        face, foot, line, gloss = PAPER, PAPER, PAPER, PAPER
    if state == "hover":
        if style == "sun":
            face, line, foot, gloss = "#ffe78d", "#de9827", "#c48121", "#fff3c8"
        elif style == "soft":
            face, foot, line, gloss = "#f6e8c9", "#ead9b5", "#f1e0bf", "#faf1d7"
        else:
            face, foot, line, gloss = "#ffe8a8", "#cc9a44", "#efc468", "#fff6d8"
    if state == "down":
        face = gloss = mix(face, "#bb7a14", 0.19)
        depth = 0.5
    px = margin
    yy = margin
    radius = v / 2
    b.box(px, yy, u, v, foot, radius)
    b.box(px, yy, u, v - depth, line, radius)
    edge = 1.2 if v >= 28 else 1
    b.box(px + edge, yy + edge, u - edge * 2, v - depth - edge * 2, gloss, radius)
    if style != "soft" or state != "normal":
        lower = "#ffca53" if style == "sun" and state == "normal" else face
        b.shade(
            px + edge,
            yy + edge + 1.35,
            u - edge * 2,
            v - depth - edge * 2 - 1.35,
            radius - 2.45,
            face,
            lower,
        )
    if style == "sun" and w > 113 and h >= 40:
        flare(b, w - 22, h * 0.32, 3.4, "#fff3ab")
        flare(b, w - 29, h * 0.46, 1.6, "#fff9dc")
    return b.finish(pw, ph)


@lru_cache(maxsize=12)
def tag_image(width, height):
    b = Brush(70, 28, 4)
    b.box(0.4, 1.5, 69.2, 26, "#edaf4c", 12.7)
    b.box(0.35, 0.4, 69.3, 25.6, "#ffda75", 12.8)
    b.box(6, 2, 32, 1, "#fff4cd", 0.5)
    return b.finish(width, height)
