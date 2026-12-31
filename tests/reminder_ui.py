"""Capture the running application's own reminder widgets with fixture data.
No audio input or interaction with the user's desktop. Run with --dpi for the scale sweep.
"""

import ctypes as c
import sys
import tempfile
from ctypes import wintypes as wt
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import font
from types import SimpleNamespace
from unittest.mock import patch

from PIL import ImageGrab

base = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(base / "tests"), str(base / "src")]
from companion_ui import app, click, wait

from memos import Memo
from reminder_card import Alarm
from voice_parse import Intent
from voice_view import VoiceCard, VoiceReview


def check_native_region(ctrl):
    """Check the mapped top-level (not just the drawing or a screenshot)."""
    u, g = c.windll.user32, c.windll.gdi32
    hwnd = wt.HWND(int(ctrl.win.frame(), 0))
    mask = ctrl.shape
    assert mask is not None
    w, h = mask.size
    assert (w, h) == (ctrl.win.winfo_width(), ctrl.win.winfo_height())
    assert (u.GetWindowLongW(hwnd, -20) & 0x08000008) == 0x08000008
    g.CreateRectRgn.restype = wt.HANDLE
    rgn = wt.HANDLE(g.CreateRectRgn(0, 0, 1, 1))
    assert rgn
    try:
        assert u.GetWindowRgn(hwnd, rgn) == 3, "expected a non-rectangular native window"
        assert not g.PtInRegion(rgn, 0, 0) and g.PtInRegion(rgn, w // 2, h // 2)
        for y in (0, ctrl.n(10), ctrl.n(17), ctrl.n(28), h // 2, h - 2):
            for x in range(0, w, 7):
                assert bool(g.PtInRegion(rgn, x, y)) == bool(mask.getpixel((x, y))), (x, y)
        for widget in ctrl.v.buttons.values():
            x = widget.winfo_rootx() - ctrl.win.winfo_rootx() + widget.winfo_width() // 2
            y = widget.winfo_rooty() - ctrl.win.winfo_rooty() + widget.winfo_height() // 2
            assert g.PtInRegion(rgn, x, y), (x, y)
    finally:
        g.DeleteObject(rgn)


def snap(ui, suffix, ctrl, name):
    wait(ui, 0.09)
    pic = ImageGrab.grab(window=ctrl.win.winfo_id())
    assert pic.size == (ctrl.win.winfo_width(), ctrl.win.winfo_height())
    if ctrl.alert:
        check_native_region(ctrl)
        pic.putalpha(ctrl.shape)
    pic.save(base / "qa" / f"valley319_{name}{suffix}.png")


def run(folder, zoom):
    ui = app.DesktopPet(profile=Path(folder) / f"preview-{zoom}" / "pf.json", test=True)
    try:
        ui.cfg.options.update(sound=False, tricks=False, roam=False)
        ui.cfg.sleep_minutes = 0
        tools = ui.tools
        v = tools.voice
        wait(ui)
        now = datetime.now().replace(hour=15, minute=30, second=0, microsecond=0)
        m = Memo(1, "去图书馆取书", int(now.timestamp()), False)
        m2 = Memo(2, "喝水", m.due, False)
        m3 = Memo(3, "带上雨伞，还有鹤玉想吃的草莓蛋糕。", m.due, False)
        m4 = Memo(
            4,
            "周末野餐清单\n野餐垫、遮阳伞、保温杯、湿巾和垃圾袋。\n记得给相机充电。\n出门前再看一眼天气预报。\n去面包店取预订的桂花糕。\n到了公园从南门进去。\n在湖边的大树下集合。\n别忘了给鹤玉拍张照片！",
            m.due,
            False,
        )
        suffix = "" if zoom == 1 else "_" + str(zoom)
        ui.player.layout.dpi = zoom
        tools.voice_card = x = VoiceCard(v, listening=True)
        x.listening()
        snap(ui, suffix, x, "prompt")
        for i in range(23):
            x.level(
                SimpleNamespace(
                    seconds=4.5, level=(0.65 if i % 2 else 0.13) * ((i * 3) % 8) * 0.17, heard=True
                )
            )
        snap(ui, suffix, x, "listen")
        x.decoding()
        snap(ui, suffix, x, "decode")
        x.saved(m)
        snap(ui, suffix, x, "saved")
        x.message("无法打开默认麦克风，请检查 Windows 麦克风权限。")
        snap(ui, suffix, x, "error")
        x.message("已撤销这条提醒。", False)
        snap(ui, suffix, x, "undo")
        x.close()
        tools.voice_review = r = VoiceReview(
            v, Intent("今天下午三点半提醒我去图书馆取书", m.text, m.due)
        )
        snap(ui, suffix, r, "review")
        r.close()
        tools.voice_review = r = VoiceReview(
            v,
            Intent(
                "明天提醒我拿快递",
                "拿快递",
                None,
                "已听到日期，请补上具体时间。",
                day=now.date() + timedelta(days=1),
            ),
        )
        snap(ui, suffix, r, "ambiguous")
        r.close()
        tools.open_notes()
        n = tools.notes
        snap(ui, suffix, n, "blank")
        for i, word in enumerate(
            ["给花盆里的小番茄浇水", "出门前带上小雨伞", "和鹤玉一起去图书馆取书"]
        ):
            tools.book.save(word, int(now.timestamp()) + 86400 + 900 * i)
        n.redraw()
        n.body.insert("1.0", "给鹤玉泡一杯桂花茶")
        snap(ui, suffix, n, "notes")
        n.reset(tools.book.items[0])
        n.redraw()
        snap(ui, suffix, n, "editnote")
        n.modify(tools.book.items[1].id, True)
        snap(ui, suffix, n, "delete")
        n.close()
        tools.alert = a = Alarm(tools, (m,))
        snap(ui, suffix, a, "due")
        print(
            "DPI",
            zoom,
            "effective",
            a.s,
            "font",
            font.Font(root=a.win, font=a.v.font(18, True)).actual()["family"],
            "shape",
            a.shape.size,
        )
        a.configure((m2,))
        snap(ui, suffix, a, "short")
        a.configure((m3, m4))
        snap(ui, suffix, a, "double")
        click(ui, a.v, "more")
        snap(ui, suffix, a, "long")
        assert a.message.yview()[1] < 1
        thumb = next(
            w for w in a.v.cv.winfo_children() if w not in a.v.buttons.values() and w != a.message
        )
        assert thumb.winfo_ismapped()
        thumb.event_generate("<Button-1>", x=thumb.winfo_width() // 2, y=thumb.winfo_height() - 3)
        wait(ui)
        assert a.message.yview()[0] > 0
        a.message.event_generate("<MouseWheel>", delta=120)
        wait(ui)
        assert a.message.yview()[1] < 1
        a.message.yview_moveto(1)
        wait(ui)
        assert a.message.yview()[1] >= 0.999
        click(ui, a.v, "more")
        snap(ui, suffix, a, "double_again")
        assert a.message is None and a.current == m3
        a.close()

    finally:
        if not ui.closing:
            ui.quit()


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as folder,
        patch(
            "win_microphone.audio_api", side_effect=AssertionError("unexpected microphone access")
        ),
    ):
        for zoom in [1, 1.25, 1.5, 2, 0.9] if "--dpi" in sys.argv else [1]:
            run(folder, zoom)
    print("Reminder views, native regions, focus flags, controls and scrolling OK")
