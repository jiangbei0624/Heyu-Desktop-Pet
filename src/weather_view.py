"""User-initiated lookup; a slow connection never blocks the Tk/animation thread."""

import queue
import threading
import time
import webbrowser

import weather
from paper import BLUSH, INK, PAPER, RED, SOFT
from sheets import TEAL, Sheet, Surface
from weather_art import glyph, landscape

POPULAR = ("北京", "上海", "广州", "深圳", "杭州", "成都", "武汉", "南京")
JOBS = threading.BoundedSemaphore(2)


def lookup(value, result, cancel):
    # No Tk objects cross into this worker, including objects retained by callbacks.
    try:
        if isinstance(value, weather.Place):
            spots = [value]
        else:
            spots = weather.search(value)
        if not cancel.is_set():
            result.put(weather.fetch(spots[0]) if len(spots) == 1 else spots)
    except weather.WeatherError as error:
        result.put(str(error))
    except Exception:
        result.put("暂时查不到天气，请稍后再试。")
    finally:
        JOBS.release()


class WeatherSheet(Sheet):
    def __init__(self, host):
        super().__init__(host, "weather", "查天气", 452, 540)
        self.report = weather.read_cache(self.host.cache)
        self.job = None
        self.last = None
        self.timer = None
        self.age_timer = None
        self.top = top = Surface(self, 0, 0, 452, 100)
        self.body = Surface(self, 0, 100, 452, 396)
        self.footer = footer = Surface(self, 0, 496, 452, 44)
        top.text(20, 25, "天气", 21, INK, True, "w")
        top.text(84, 27, "城市、区县或拼音", 12, SOFT, False, "w")
        top.button(
            "cities",
            344,
            10,
            88,
            32,
            "常用城市",
            self.choose_city,
            fill=PAPER,
            color=RED,
            size=13,
            bold=True,
        )
        self.entry = top.field(20, 51, 324, 38, size=15)
        self.entry.bind("<Return>", lambda e: self.query())
        top.button("query", 352, 51, 80, 38, "查询", self.query, primary=True, size=14)
        footer.line(20, 0, 432)
        footer.button(
            "credit",
            13,
            5,
            162,
            32,
            "天气数据  Open-Meteo  ↗",
            self.credit,
            fill=PAPER,
            color=SOFT,
            size=12,
        )
        footer.text(432, 21, "地名  AreaCity · GeoNames", 11, SOFT, False, "e")
        if self.report:
            self.replace(self.report.place.name)
            if self.report.fresh(time.time()):
                self.draw_report(cached=True)
            else:
                self.request(self.report.place)
        else:
            self.home()
        self.show(self.entry)
        self.entry.selection_range(0, "end")

    def credit(self):
        webbrowser.open("https://open-meteo.com/")

    def replace(self, text):
        self.entry.delete(0, "end")
        self.entry.insert(0, text)

    def home(self, warning=""):
        v = self.body
        v.clear()
        v.picture(landscape(self.n(412), self.n(174), "fair", False), 226, 93)
        v.pet("wave", 335, 94, 116, 135)
        v.text(40, 74, "想看哪里的天气？", 19, "#263956", True, "w")
        v.text(40, 111, "告诉我地名就好。", 14, "#415775", False, "w")
        v.text(20, 210, "常用城市", 15, INK, True, "w")
        for i, name in enumerate(POPULAR):
            v.button(
                name,
                20 + (i % 4) * 105,
                234 + (i // 4) * 44,
                97,
                36,
                name,
                lambda q=name: self.query(q),
                fill="#eceae7",
                bold=True,
            )
        v.text(
            226, 353, warning or "由你选择城市，鹤玉不会自动定位。", 13, RED if warning else SOFT
        )

    def choose_city(self):
        self.cancel()
        self.replace("")
        self.home()
        self.entry.focus_set()

    def query(self, text=None):
        if text:
            self.replace(text)
        try:
            term = weather.normalize(self.entry.get())
        except weather.WeatherError as e:
            self.cancel()
            self.home(str(e))
            return
        self.request(term)

    def request(self, value):
        self.cancel()
        self.last = value
        if not JOBS.acquire(blocking=False):
            self.error("前一次查询还在收尾，请稍后重试。")
            return
        result = queue.SimpleQueue()
        cancel = threading.Event()
        self.job = (result, cancel, time.monotonic() + 17)
        try:
            threading.Thread(
                target=lookup, args=(value, result, cancel), name="HeyuWeather", daemon=True
            ).start()
        except RuntimeError:
            JOBS.release()
            self.cancel()
            self.error("暂时无法启动天气查询。")
            return
        v = self.body
        v.clear()
        v.pet("curious", 226, 122, 128, 140)
        text = value.name if isinstance(value, weather.Place) else value
        v.text(226, 238, v.fit("正在查询 " + text + " 的天气…", 406, 16, True), 16, INK, True)
        v.button("cancel", 177, 275, 98, 34, "取消", self.back)
        self.timer = self.win.after(60, self.poll)

    def cancel(self):
        if self.age_timer:
            self.win.after_cancel(self.age_timer)
            self.age_timer = None
        if self.timer:
            self.win.after_cancel(self.timer)
            self.timer = None
        if self.job:
            self.job[1].set()
            self.job = None

    def poll(self):
        self.timer = None
        if not self.job:
            return
        result, cancel, deadline = self.job
        try:
            answer = result.get_nowait()
        except queue.Empty:
            if time.monotonic() < deadline:
                self.timer = self.win.after(60, self.poll)
                return
            cancel.set()
            answer = "查询超时，请稍后重试。"
        self.job = None
        if isinstance(answer, str):
            self.error(answer)
        elif isinstance(answer, list):
            self.options(answer, 0)
        else:
            self.report = answer
            saved = weather.write_cache(self.host.cache, answer)
            self.draw_report(warning="" if saved else "本次天气已查询，但没能保存到本机。")

    def back(self):
        self.cancel()
        if self.report:
            self.replace(self.report.place.name)
            self.draw_report(cached=True)
        else:
            self.home()

    def error(self, reason):
        if self.report:
            self.draw_report(cached=True, warning=reason)
        else:
            v = self.body
            v.clear()
            v.pet("curious", 226, 115, 124, 136)
            v.text(226, 222, reason, 14, INK, True)
            v.button("back", 102, 265, 112, 36, "返回", self.back)
            v.button(
                "retry", 226, 265, 122, 36, "重试", lambda: self.request(self.last), primary=True
            )

    def select(self, p):
        self.replace(p.name)
        self.request(p)

    def options(self, places, start):
        v = self.body
        v.clear()
        v.text(20, 30, "找到了几个同名地点", 17, INK, True, "w")
        v.text(432, 31, "请选择一个", 12, SOFT, False, "e")
        for i, p in enumerate(places[start : start + 6]):
            v.button(
                ("city", i),
                20,
                60 + i * 44,
                412,
                37,
                v.fit(p.label, 382, 14),
                lambda spot=p: self.select(spot),
                left=True,
                size=14,
            )
        v.button("back", 20, 339, 82, 34, "返回", self.back, fill=PAPER, color=SOFT)
        if start > 0:
            v.button("prev", 250, 339, 84, 34, "上一页", lambda: self.options(places, start - 6))
        if start + 6 < len(places):
            v.button("next", 345, 339, 87, 34, "下一页", lambda: self.options(places, start + 6))

    def draw_report(self, cached=False, warning=""):
        v = self.body
        v.clear()
        r = self.report
        now = time.time()
        old = r.stale(now)
        if not old:

            def refresh_stamp():
                self.age_timer = None
                if r.stale(time.time()):
                    self.draw_report(cached=True, warning=warning)
                else:
                    self.age_timer = self.win.after(30000, refresh_stamp)

            self.age_timer = self.win.after(30000, refresh_stamp)
        label, kind = weather.sky(r.code)
        night = not r.is_day
        fg, sub = ("#fff9ed", "#d7e3ef") if night else ("#24384d", "#385269")
        v.picture(landscape(self.n(412), self.n(174), kind, night), 226, 93)
        v.pet("fan" if r.feels > 27 else ("wave" if not night else "bow"), 335, 98, 120, 131)
        v.text(38, 33, v.fit(r.place.label, 181, 16, True), 16, fg, True, "w")
        temp = f"{r.temp:.1f}°C"
        size = 37 if len(temp) <= 6 else 32 if len(temp) == 7 else 28
        temp_line = v.text(38, 81, temp, size, fg, True, "w")
        end = v.cv.bbox(temp_line)[2] / self.s
        v.text(end + 13, 84, label, 15, fg, True, "w")
        v.text(38, 126, f"体感 {r.feels:g}°C   湿度 {r.humidity}%", 13, sub, False, "w")
        v.text(38, 151, f"风速 {r.wind:g} km/h", 13, sub, False, "w")
        if warning:
            v.text(20, 203, v.fit(warning, 332, 12, True), 12, RED, True, "w")
        elif old:
            v.text(20, 203, "以下是上次的数据，请留意日期。", 13, RED, True, "w")
        else:
            v.text(20, 203, r.tip(), 13, INK, False, "w")
        v.button(
            "refresh",
            359,
            188,
            73,
            30,
            "重试" if warning else "刷新",
            lambda: self.request(self.last if warning and cached and self.last else r.place),
            fill=BLUSH,
            color=RED,
            bold=True,
        )
        v.text(20, 244, "三日预报", 16, INK, True, "w")
        v.text(
            432,
            246,
            ("缓存  ·  " if cached or old else "")
            + r.observed.strftime("当地 %Y/%m/%d %H:%M" if old else "当地 %m/%d %H:%M"),
            12,
            RED if old or warning else SOFT,
            False,
            "e",
        )
        v.line(20, 265, 432)
        for i, day in enumerate(r.days):
            y = 286 + 42 * i
            name, icon = weather.sky(day.code)
            title = day.day.strftime("%m/%d") if old else ("今天", "明天", "后天")[i]
            v.text(22, y, title, 14, INK, True, "w")
            v.picture(glyph(icon, self.n(30)), 106, y)
            v.text(132, y, name, 13, INK, False, "w")
            v.text(280, y, "降水 " + (f"{day.rain}%" if day.rain is not None else "—"), 12, TEAL)
            v.text(430, y, f"{round(day.low)}°  ~  {round(day.high)}°", 14, INK, True, "e")
            if i < 2:
                v.line(20, y + 21, 432, "#ebe6df")

    def close(self):
        self.cancel()
        super().close()
