"""Run the shipping desktop host and Tk controls with a **temporary** profile.
--live makes a real weather call for Hangzhou. --minute tests the real one-minute preset.
This script never sends system-wide keyboard/mouse events or reads other windows.
"""

import ctypes as c
import sys
import tempfile
import time
from ctypes import wintypes as wt
from pathlib import Path
from threading import Event
from unittest.mock import patch

from PIL import ImageGrab

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base / "src"))
import desktop_pet as app
import weather
from memos import MemoBook

qa = base / "qa"
qa.mkdir(exist_ok=True)


def image(window, name):
    window.update_idletasks()
    shot = ImageGrab.grab(window=window.winfo_id())
    assert shot.size == (window.winfo_width(), window.winfo_height())
    assert shot.getextrema()[0][1] - shot.getextrema()[0][0] > 100
    shot.save(qa / ("ui319_" + name + ".png"))


def text(surface):
    return "\n".join(
        surface.cv.itemcget(item, "text")
        for item in surface.cv.find_all()
        if surface.cv.type(item) == "text"
    )


def require(ui, check=lambda: False, timeout=4, *, delay=False):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        ui.root.update()
        assert not ui.error and not ui.closing, ui.error
        if check():
            return
        time.sleep(0.004)
    assert delay, "Timed out"


def wait(ui, seconds=0.06):
    require(ui, timeout=seconds, delay=True)


def click(ui, surface, key):
    ui.root.update()
    cv = surface.buttons[key]
    assert cv.winfo_ismapped(), key
    for event in ("<ButtonPress-1>", "<ButtonRelease-1>"):
        cv.event_generate(event, x=5, y=5)
    ui.root.update()
    assert not ui.error, ui.error


def panel(ui, item, snapshot=False):
    p = ui.player
    ui.panel.open(round(p.x), round(p.y), p.layout.area, p.layout.dpi)
    wait(ui, 0.06)
    if snapshot:
        image(ui.panel.win, "panel")
    a, b, x, y = ui.panel.targets[item][:4]
    ui.panel.cv.event_generate(
        "<ButtonRelease-1>", x=ui.panel.n((a + x) * 0.5), y=ui.panel.n((b + y) * 0.5)
    )
    wait(ui)
    assert ui.panel.win is None


def offline_data(place):
    t = time.gmtime()
    return weather.parse(
        place,
        dict(
            utc_offset_seconds=0,
            current=dict(
                time=time.strftime("%Y-%m-%dT%H:%M", t),
                relative_humidity_2m=66,
                temperature_2m=19.3,
                apparent_temperature=18.5,
                wind_speed_10m=7,
                weather_code=2,
                is_day=1,
            ),
            daily=dict(
                time=[
                    time.strftime("%Y-%m-%d", time.gmtime(time.time() + i * 86400))
                    for i in range(3)
                ],
                temperature_2m_min=[12, 13, 16],
                temperature_2m_max=[21, 18, 22],
                weather_code=[2, 61, 85],
                precipitation_probability_max=[5, 84, None],
            ),
        ),
        int(time.time()),
    )


def first(profile):
    ui = app.DesktopPet(profile=profile, test=True)
    tools = ui.tools
    try:
        ui.cfg.options.update(sound=False, roam=False, tricks=False)
        ui.cfg.sleep_minutes = 0
        wait(ui)
        assert not tools.book.items and tools.timer is None
        assert not tools.cache.is_file()
        panel(ui, "weather", True)
        window = tools.weather
        image(window.win, "welcome")
        window.replace("西湖区")
        click(ui, window.top, "query")
        require(ui, lambda: window.job is None)
        assert all(("city", k) in window.body.buttons for k in [0, 1])
        image(window.win, "disambiguate")
        click(ui, window.body, "back")
        assert not tools.cache.exists()
        selected = weather.fetch if "--live" in sys.argv else offline_data
        with patch.object(weather, "fetch", selected):
            click(ui, window.body, "杭州")
            require(ui, lambda: window.job is None, 22)
        assert window.report and window.report.place.name == "杭州市", text(window.body)
        assert len(window.report.days) == 3 and "降水" in text(window.body)
        image(window.win, "weather")
        print(
            "Weather",
            "--live" in sys.argv,
            window.report.place.label,
            window.report.observed,
            "3 days",
        )
        previous = tools.cache.read_bytes()
        with patch.object(weather, "fetch", side_effect=weather.WeatherError("网络连接已断开")):
            click(ui, window.body, "refresh")
            require(ui, lambda: window.job is None)
            assert "缓存" in text(window.body) and "已断开" in text(window.body)
            assert tools.cache.read_bytes() == previous
        window.close()
        with patch.object(weather, "fetch", side_effect=AssertionError):
            tools.open_weather()
            window = tools.weather
            assert "缓存" in text(window.body) and window.job is None
        hold = Event()

        def slow(place):
            if place.name == "青岛市":
                hold.wait(3)
            return offline_data(place)

        with patch.object(weather, "fetch", slow):
            window.query("青岛")
            wait(ui, 0.12)
            window.query("成都")
            require(ui, lambda: not window.job)
            assert window.report.place.name == "成都市"
            hold.set()
            wait(ui, 0.14)
            assert weather.read_cache(tools.cache).place.name == "成都市"
            image(window.win, "day_fixture")
            window.query("上海")
            window.close()
            wait(ui, 0.1)
        assert tools.weather is None
        print("No connection, cached view, request replacement, and close while fetching OK")
        panel(ui, "notes")
        n = tools.notes
        assert n.timed and n.body.get("1.0", "end-1c") == ""
        click(ui, n.actions, "save")
        assert not tools.book.items and "写点" in text(n.form)
        n.body.insert("end", "这是一条测试备忘")
        n.set_time(time.time() - 50)
        click(ui, n.actions, "save")
        assert not tools.book.items and "过了" in text(n.form)
        click(ui, n.mode, "mode")
        click(ui, n.actions, "save")
        note = tools.book.items[0]
        assert note.due is None and not tools.timer
        click(ui, n.list, ("edit", note.id))
        n.body.insert("end", "，只保存在本机")
        click(ui, n.actions, "save")
        assert len(tools.book.items) == 1 and tools.book.items[0].text.endswith("本机")
        click(ui, n.list, ("finish", note.id))
        click(ui, n.list, ("tab", 1))
        click(ui, n.list, ("delete", note.id))
        click(ui, n.list, ("cancel", note.id))
        click(ui, n.list, ("delete", note.id))
        click(ui, n.list, ("yes", note.id))
        assert not tools.book.items
        click(ui, n.list, ("tab", 0))
        image(n.win, "empty")
        for row, preset in [("去图书馆取预约的书", 2), ("检查一下明天的课程安排", 3)]:
            n.body.insert("1.0", row)
            click(ui, n.form, ("quick", preset))
            click(ui, n.actions, "save")
        assert "09:00" in text(n.list)
        n.body.insert("1.0", "休息一下，起来活动活动。")
        t = time.time()
        click(ui, n.form, ("quick", 0))
        if "--minute" not in sys.argv:
            n.set_time(int(t) + 9, True)
        click(ui, n.actions, "save")
        alarm = tools.book.timed[0]
        assert "休息" in alarm.text
        if "--minute" in sys.argv:
            assert 59 <= alarm.due - t <= 61
        image(n.win, "notes")
        print(
            "Edit, validation, completion, delete, date presets OK. Alarm due in",
            round(alarm.due - t, 2),
            "s",
            flush=True,
        )
        # The pet genuinely goes to sleep, and its panel and layer can be hidden.
        n.close()
        ui.perform("sleep")
        clip = ui.lib["sleep"]
        require(ui, lambda: ui.player.asleep, clip.loop_from / clip.fps + 2)
        if not ui.tray:
            # A temporary Windows desktop has no Explorer shell for a tray icon.
            from types import SimpleNamespace

            ui.tray = SimpleNamespace(close=lambda: None)
        ui.toggle_visible()
        assert ui.hidden
        require(ui, lambda: tools.alert is not None, 66)
        seen = time.time()
        alert = tools.alert
        assert 0 <= seen - alarm.due < 1.5, seen - alarm.due
        assert alert.current == alarm and ui.player.asleep
        assert alert.win.winfo_ismapped()
        style = c.windll.user32.GetWindowLongW(wt.HWND(int(alert.win.frame(), 0)), -20)
        print(
            "Asleep",
            ui.player.asleep,
            "hidden",
            ui.hidden,
            "lateness",
            round(seen - alarm.due, 3),
            "style",
            hex(style),
        )
        assert (style & 0x08000008) == 0x08000008
        image(alert.win, "alert")
        click(ui, alert.v, "later")
        assert not tools.alert and 298 <= tools.book.find(alarm.id).due - time.time() <= 301
        # Accelerate only the book's clock (no changes to any Windows settings).
        tools.book.now = lambda: time.time() + 303
        tools.changed()
        assert tools.alert
        click(ui, tools.alert.v, "done")
        assert tools.book.find(alarm.id).done and not tools.alert
        assert ui.player.asleep
        print("Non-activating reminder, snooze and acknowledge OK")
    finally:
        if not ui.closing:
            ui.quit()


def second(profile):
    db = MemoBook(profile.parent / "memos_v1.sqlite3", lambda: time.time() - 500)
    stamp = int(time.time()) - 5
    a = db.save("一条错过的提醒", stamp)
    b = db.save("滚动查看全文。\n" + "鹤玉陪你一起加油！\n" * 16, stamp)
    db.close()
    ui = app.DesktopPet(profile=profile, test=True)
    try:
        tools = ui.tools
        require(ui, lambda: tools.alert is not None, 3)
        alert = tools.alert
        assert len(alert.ready) == 2 and alert.current in (a, b)
        first = alert.current.id
        click(ui, alert.v, "more")
        assert alert.current.id != first and "共 2 条" in "".join(
            alert.v.buttons["more"].itemcget(k, "text")
            for k in alert.v.buttons["more"].find_all()
            if alert.v.buttons["more"].type(k) == "text"
        )
        if alert.current.id != b.id:
            click(ui, alert.v, "more")
        assert alert.message.yview()[1] < 1
        image(alert.win, "multiple")
        tools.open_notes()
        n = tools.notes
        assert "next" in n.list.buttons
        click(ui, n.list, "next")
        assert n.page == 1
        click(ui, n.list, "prev")
        assert n.page == 0
        click(ui, alert.v, "done")
        assert len(alert.ready) == 1 and alert.current.id == a.id
        click(ui, alert.v, "done")
        assert tools.alert is None
        print(
            "Restart, simultaneous due list, long note, pagination and individual acknowledgement OK"
        )
    finally:
        if not ui.closing:
            ui.quit()
    with_local = MemoBook(profile.parent / "memos_v1.sqlite3")
    try:
        assert not with_local.ready() and sum(m.done for m in with_local.items) == 3
        print("No repeat after acknowledgement")
    finally:
        with_local.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="heyu_tools_") as td:
        profile = Path(td) / "pet_state_v31.json"
        first(profile)
        second(profile)
        assert not (profile.parent / "heyu31.log").exists()
        print("Isolated utility UI PASS")
