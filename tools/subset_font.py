"""A redistributable, renamed OFL subset for the reminder UI. Build-time only."""

import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

root = Path(__file__).resolve().parents[1]


def build(fontfile):
    f = TTFont(fontfile, recalcTimestamp=False)
    used = set(chr(c) for c in range(32, 127))
    # GB2312 level 1, plus all the shipped UI labels and punctuation.
    for lead in range(0xB0, 0xD8):
        for tail in range(0xA1, 0xFF):
            used.update(bytes([lead, tail]).decode("gb2312", errors="ignore"))
    for src in (root / "src").glob("*.py"):
        used.update(src.read_text("utf-8-sig"))
    for src in (root / "src/assets").glob("*.json"):
        if src.name != "places.json":
            used.update(src.read_text("utf-8-sig"))
    used.update(
        "茶鹤玉桂花提醒草莓图书馆图册书包朋友出行充电取件电话蛋糕蛋挞放学溜达散步雨伞开会交作业论文聚餐宠物喝水"
    )
    for start, end in [(0x2000, 0x2070), (0x3000, 0x3040), (0xFF01, 0xFF60)]:
        used.update(chr(c) for c in range(start, end))
    opts = subset.Options()
    opts.name_IDs = ["*"]
    opts.name_languages = ["*"]
    opts.layout_features = []
    opts.drop_tables += ["BASE", "vhea", "vmtx"]
    opts.hinting = False
    task = subset.Subsetter(options=opts)
    task.populate(unicodes=sorted(ord(c) for c in used))
    task.subset(f)
    names = {
        1: "Heyu Trial Rounded",
        2: "Bold",
        3: "HeyuTrialRounded-Bold 1.0",
        4: "Heyu Trial Rounded Bold",
        5: "Version 1.000",
        6: "HeyuTrialRounded-Bold",
        16: "Heyu Trial Rounded",
        17: "Bold",
    }
    for item in list(f["name"].names):
        if item.nameID in names:
            f["name"].setName(
                names[item.nameID], item.nameID, item.platformID, item.platEncID, item.langID
            )
    folder = root / "src/fonts"
    path = folder / "HeyuTrialRounded-Bold.ttf"
    f.save(path)
    used = sorted(TTFont(path).getBestCmap())
    (folder / "coverage.txt").write_text("".join(chr(n) for n in used), encoding="utf8")
    print("Private OFL subset", len(used), "glyphs", path.stat().st_size)


if __name__ == "__main__":
    build(
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else root / "frames/ResourceHanRoundedCN-Bold.ttf"
    )
