"""Parse one Mandarin reminder. Pure functions, local dates, never writes notes."""

import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from memos import MAX_TEXT, MemoError, parse_local

DIGITS = {c: str(i) for i, c in enumerate("零一二三四五六七八九")}
DIGITS.update({"〇": "0", "两": "2", "俩": "2", "幺": "1", "洞": "0"})
N = r"[零〇一二两三四五六七八九幺十百千万\d]"
NUM = N + r"{1,8}"
SMALL = N + r"{1,3}"
WEEK = r"(?:下下|下个|下|本|这|这个)?(?:星期|周|礼拜)[一二三四五六日天1-7]"
DAY = r"今天|今日|今儿|明天|明日|后天|大后天|今晚|今早|明早|明晚|今夜|明儿"
CALENDAR = rf"(?:(?:(?:{N}{{4}})年)?{SMALL}月)?{SMALL}[号日]"
DATE = re.compile(rf"{WEEK}|{DAY}|{CALENDAR}|\d{{4}}-\d{{1,2}}-\d{{1,2}}")
PART = r"凌晨|清晨|早晨|早上|早间|上午|中午|午后|下午|傍晚|晚上|晚间|夜里|夜晚|深夜|半夜"
CLOCK = re.compile(
    rf"(?P<part>{PART})?(?P<hour>{SMALL})(?:"
    rf"[:：](?P<minutes>[0-9]{{1,2}})(?:[:：](?P<seconds>[0-9]{{1,2}}))?"
    rf"|[点时](?!间|候|长|钟后|小时)(?:钟)?"
    rf"(?:(?P<half>半)|(?P<quarter>[一三13])刻|(?:过)?(?P<minute>{SMALL})(?:分钟?|分)?)?"
    rf"(?:(?P<second>{SMALL})秒(?:钟)?)?)"
)
AFTER = re.compile(
    rf"(?P<prefix>(?:再)?过|等|倒计时)?"
    rf"(?:(?P<days>{NUM})天)?"
    rf"(?:(?P<hours>{NUM}(?:\.5)?)?个?(?P<half>半)?(?:小时|钟头)(?P<trailing_half>半)?)?"
    rf"(?:(?P<mins>{NUM})分(?:钟)?(?P<half_min>半)?|(?P<quarters>{SMALL})刻钟|(?P<min_half>半分钟))?"
    rf"(?:(?P<secs>{NUM})秒(?:钟)?)?"
    rf"(?P<end>之后|以后|过后|后|(?=[,，、。]?(?:再|记得|准时|给我|请你|帮我)?(?:提醒|叫我|喊我|通知我|提个醒))|(?(prefix)(?=.)|(?!)))"
)
CANCEL = re.compile(
    r"^(?:不用了?|取消(?:吧|提醒|录音|了)?|算了吧?|停止(?:录音)?|不设置了|别记了|不要了|关闭)$"
)
REPEAT = re.compile(
    r"每天|每日|每个?(?:周|星期|月|礼拜|工作日|小时|早上|晚上)|每隔|每"
    + NUM
    + "(?:天|分钟|秒|小时)|工作日|定期|重复提醒|每逢"
)
LEAD = re.compile(
    r"^(?:[嗯呃啊哦呀]|你好|请你|麻烦你|麻烦|请|帮我|给我|帮忙|替我|记得|记住|记一下|记下|我要|我想|需要你|"
    r"(?:设置|添加|新增|创建|建|设|定|安排|记)(?:一[条个次]|个)?(?:新的?)?(?:提醒|备忘录?|闹钟|定时器|计时器)|"
    r"给我提个醒|提个醒|提一下醒|提醒一下我|提醒我一下|提醒我|提醒下我|提醒一下|提醒|叫我|喊我|通知我|到时候|到时|记着|要记得|记得要|"
    r"定时|准时|一下|再|在(?=今天|明天|上午|下午|晚上|中午|早上|凌晨|\d)|"
    r"(?:鹤玉|贺玉|鹤羽|鹤宇|鹤雨|和玉|何玉|小鹤)(?:啊|呀)?)"
)
TAIL = re.compile(
    r"(?:的时候|时请|帮我|请你|请|在|于|到|等到|到时候|一下|记得|再|给我|提醒我一下|提醒我|提醒|叫我|通知我|喊我|吧|哦|呀|啊|就行了|谢谢)$"
)
TRIM = " \t\r\n。！？，、.!,?：:；;~～"
UNSURE = "时间没听清，请补上日期和时间。"


@dataclass(frozen=True, slots=True)
class Intent:
    raw: str
    text: str = ""
    due: int | None = None
    reason: str = ""
    cancel: bool = False
    day: date | None = None

    @property
    def clear(self):
        return bool(self.text and self.due is not None and not self.reason and not self.cancel)


def num(s):
    if not s:
        return 0
    val = "".join(DIGITS.get(c, c) for c in s)
    if val.isdecimal() and len(val) <= 8:
        return int(val)
    if not val or len(val) > 8:
        raise ValueError
    # Chinese tens, hundreds and thousands, including 一百零五 and 一千二.
    count = 0
    last = 100000
    recent = ""
    for c in val:
        if c.isdecimal():
            recent += c
            continue
        unit = {"十": 10, "百": 100, "千": 1000, "万": 10000}.get(c)
        if not unit or unit >= last or (not recent and (unit != 10 or count)):
            raise ValueError
        count += int(recent or "1") * unit
        last = unit
        recent = ""
    if recent:
        count += int(recent) * (last // 10 if last >= 100 and len(recent) == 1 else 1)
    return count


def normalized(raw):
    s = unicodedata.normalize("NFKC", raw).strip(TRIM)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"(\d{4}-\d{1,2}-\d{1,2})[ T](?=\d{1,2}:)", r"\1，", s)
    s = re.sub(r"(?<![A-Za-z]) | (?![A-Za-z])", "", s)
    return s.translate(
        str.maketrans(
            {
                "兩": "两",
                "記": "记",
                "請": "请",
                "給": "给",
                "間": "间",
                "頭": "头",
                "動": "动",
                "點": "点",
                "鐘": "钟",
                "時": "时",
                "後": "后",
                "禮": "礼",
                "週": "周",
                "號": "号",
                "個": "个",
                "幫": "帮",
                "裏": "里",
                "俩": "两",
            }
        )
    )


def strip_lead(s):
    s = s.strip(TRIM)
    while True:
        match = LEAD.match(s)
        if not match:
            break
        s = s[match.end() :].strip(TRIM)
    return s


def extract(s, start, end):
    a = strip_lead(s[:start])
    b = s[end:].strip(TRIM)
    if a in ("今天的", "明天的"):
        a = a[:-1]
    while a and (match := TAIL.search(a)):
        a = a[: match.start()].strip(TRIM)
    b = re.sub(
        r"^(?:的时候|的时候再|时候|整|到时|要记得|记得要|的提醒|的闹钟|的备忘|提醒内容是|内容是|帮我设个提醒)",
        "",
        b,
    )
    b = strip_lead(b)
    b = re.sub(r"^的(?=会议|会面|作业|复习|工作|课|约会|电话)", "", b)
    b = re.sub(
        r"(?:请提醒我|记得提醒我|提醒我一下|再提醒我|提醒我|提醒一下|谢谢你|谢谢|就行了|就好)$",
        "",
        b,
    ).strip(TRIM)
    if b in (
        "一下",
        "我",
        "有个事",
        "的",
        "一下我",
        "到了",
        "时间到了",
        "吧",
        "哦",
        "啊",
        "闹钟",
        "的闹钟",
        "的提醒",
        "叫我",
    ):
        b = ""
    if a in (
        "定",
        "设",
        "我",
        "一条",
        "到",
        "过",
        "等",
        "给",
        "定个",
        "设个",
        "想",
        "还有",
        "现在是",
        "时间是",
        "几点了",
        "时间",
    ):
        a = ""
    return (a + b).strip(TRIM)


def after_value(m):
    g = m.groupdict()
    h = g["hours"] or ""
    fractional = h.endswith(".5")
    hours = num(h[:-2] if fractional else h)
    if sum(bool(b) for b in (fractional, g["half"], g["trailing_half"])) > 1:
        raise ValueError
    half = int(bool(fractional or g["half"] or g["trailing_half"]))
    return (
        num(g["days"]) * 86400
        + hours * 3600
        + half * 1800
        + num(g["mins"]) * 60
        + num(g["quarters"]) * 900
        + 30 * bool(g["min_half"] or g["half_min"])
        + num(g["secs"])
    )


def date_value(word, today):
    if not word:
        return today
    if word in ("今天", "今日", "今儿", "今早", "今晚", "今夜"):
        return today
    if word in ("明天", "明日", "明早", "明晚", "明儿"):
        return today + timedelta(days=1)
    if word in ("后天", "大后天"):
        return today + timedelta(days=2 if word == "后天" else 3)
    if re.fullmatch(WEEK, word):
        weekday = 6 if word[-1] in "日天" else num(word[-1]) - 1
        if word.startswith("下下"):
            adj = 14 + weekday - today.weekday()
        elif word.startswith("下"):
            adj = 7 + weekday - today.weekday()
        elif word.startswith(("本", "这")):
            adj = weekday - today.weekday()
        else:
            adj = (weekday - today.weekday()) % 7
        return today + timedelta(days=adj)
    if "-" in word:
        return date(*map(int, word.split("-")))
    m = re.fullmatch(rf"(?:(?:(?P<y>{N}{{4}})年)?(?P<m>{SMALL})月)?(?P<d>{SMALL})[号日]", word)
    if not m:
        raise ValueError
    year = num(m["y"]) if m["y"] else today.year
    month = num(m["m"]) if m["m"] else today.month
    day = num(m["d"])
    if not m["y"] and (month, day) < (today.month, today.day):
        if m["m"]:
            year += 1
        else:
            year += month == 12
            month = month % 12 + 1
    return date(year, month, day)


def time_value(match, part):
    g = match.groupdict()
    raw = g["hour"]
    hour = num(raw)
    minute = (
        30
        if g["half"]
        else (num(g["quarter"]) * 15 if g["quarter"] else num(g["minute"] or g["minutes"]))
    )
    second = num(g["second"] or g["seconds"])
    if hour > 23 or minute >= 60 or second >= 60:
        raise ValueError
    if part in ("下午", "午后", "晚上", "晚间", "傍晚", "夜里", "夜晚", "深夜", "半夜"):
        if 1 <= hour < 12:
            hour += 12
        elif hour == 12 and part not in ("下午", "午后"):
            return 0, minute, second, 1
        elif hour < 12:
            raise ValueError
    elif part == "中午":
        if 1 <= hour <= 3:
            hour += 12
        elif not 10 <= hour <= 15:
            raise ValueError
    elif part:
        if hour == 12 and part == "凌晨":
            hour = 0
        elif hour > 12:
            raise ValueError
    return hour, minute, second, 0


def parse(text, now):
    """Only unambiguous, future one-off requests are eligible for auto-save."""
    source = normalized(text)
    if len(source) > 360:
        return Intent(source[:360], source[:MAX_TEXT], reason="这句话有点长，请只说一条短提醒。")
    s = strip_lead(source).replace("半个小时", "半小时").replace("半个钟头", "半钟头")
    if CANCEL.fullmatch(s) or CANCEL.fullmatch(source):
        return Intent(source, cancel=True)
    if not s:
        return Intent(source, reason="请告诉我时间和要做的事。")
    if REPEAT.search(s):
        return Intent(source, s, reason="目前支持单次提醒，请选一个具体时间。")
    if re.search(
        r"别提醒|不(?:要|用)提醒|取消提醒|删除提醒|把提醒取消|别叫我|取消刚才|不要叫我", s
    ):
        return Intent(source, cancel=True)
    # Keep original event words while permitting ASR punctuation between date/time.
    s = re.sub(r"(?<=[天晚晨午上号日])[,，、。](?=[凌上早下晚中\d零一二三四五六七八九十两])", "", s)
    s = re.sub(r"(?<=[天晚晨午上号日])的(?=(?:下午|上午|早上|晚上|凌晨|中午))", "", s)
    s = re.sub(r"(?<=点)[，,](?=(?:半|[一三]刻|[零一二三四五六七八九十两]{1,3}分))", "", s)
    now_date = datetime.fromtimestamp(now).date()
    try:
        dates = list(DATE.finditer(s))
        times = list(CLOCK.finditer(s))
        relative = [
            m
            for m in AFTER.finditer(s)
            if any(
                m[k]
                for k in (
                    "days",
                    "hours",
                    "half",
                    "trailing_half",
                    "mins",
                    "quarters",
                    "min_half",
                    "secs",
                )
            )
            and not any(clock.start() <= m.start() < clock.end() for clock in times)
        ]
        if len(relative) + len(times) > 1 or len(dates) > 1 or (relative and dates):
            return Intent(source, s, reason="听到了多个时间，请确认一条提醒的时间。")
        if relative:
            m = relative[0]
            seconds = after_value(m)
            event = extract(s, m.start(), m.end())
            if not 1 <= seconds <= 31536000:
                return Intent(source, event, reason="请把间隔设在一秒到一年内。")
            due = math.ceil(now) + seconds
            warning = ""
            if m.start() and (
                s[m.start() - 1] in "负.-点每周零一二三四五六七八九十百千万两"
                or s[m.start() - 1].isdecimal()
            ):
                warning = "请确认提醒的时间间隔。"
        elif times:
            m = times[0]
            if (
                m["minute"]
                and not m["minutes"]
                and m.end() < len(s)
                and s[m.end()]
                in (
                    "个",
                    "次",
                    "章",
                    "份",
                    "号",
                    "件",
                    "杯",
                    "本",
                    "支",
                    "千",
                    "斤",
                    "天",
                    "块",
                    "小",
                    "遍",
                    "集",
                    "楼",
                    "页",
                    "瓶",
                    "包",
                    "张",
                    "道",
                )
            ):
                return Intent(source, s, reason="时间和数量可能连在一起了，请确认。")
            d = dates[0] if dates else None
            word = d.group() if d else ""
            target = date_value(word, now_date)
            implicit = {
                "明早": "早上",
                "明晚": "晚上",
                "今早": "早上",
                "今晚": "晚上",
                "今夜": "晚上",
            }.get(word)
            part = m["part"] or implicit
            hour, minute, second, roll = time_value(m, part)
            target += timedelta(days=roll)
            if d:
                # Remove the date separately to handle “明天提醒我下午三点交作业”.
                left = extract(s, m.start(), m.end())
                event = strip_lead(left.replace(word, "", 1).strip(TRIM))
            else:
                event = extract(s, m.start(), m.end())
            warning = ""
            if (
                1 <= hour <= 12
                and not part
                and not m["minutes"]
                and not m["hour"].startswith(("0", "零"))
            ):
                warning = "请确认是上午还是下午。"
                if not word and hour < 12 and hour <= datetime.fromtimestamp(now).hour < hour + 12:
                    hour += 12
            dt = datetime(target.year, target.month, target.day, hour, minute, second)
            if not word and dt.timestamp() <= now:
                dt += timedelta(days=1)
                warning = "今天这个时间已过，是否改到明天？"
            due = parse_local(dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M:%S"), now)
            if m.end() < len(s) and s[m.end()] in "到至左右多前差几后":
                warning = "时间不够明确，请确认。"
            if word and re.fullmatch(CALENDAR, word) and (target - now_date).days > 180:
                warning = "请确认月份和年份。"
        elif dates and (dates[0].start() == 0 or re.search("提醒|叫我|喊我|通知我", source)):
            d = dates[0]
            day = date_value(d.group(), now_date)
            return Intent(
                source,
                extract(s, d.start(), d.end()),
                reason="已听到日期，请补上具体时间。",
                day=day,
            )
        else:
            return Intent(source, s, reason=UNSURE)
    except (ValueError, OverflowError, OSError, MemoError):
        return Intent(source, s, reason="时间已过或日期无效，请重新选择。")
    if not event or event in (
        "现在是",
        "时间是",
        "时间",
        "现在",
        "几点了",
        "几点钟",
        "多少点",
        "明天的",
        "今天的",
    ):
        event = ""
        warning = "要提醒你做什么呢？"
    elif len(event) > MAX_TEXT:
        warning = "内容太长，请精简后再保存。"
    elif re.search(
        r"或者|或是|改成|改到|不对|取消|不是|应该是|不要|大概|左右|之前|提前|分别|每隔|差不多|好像|推迟|延后|大约|[零一二三四五六七八九十两0-9]几|等一等|如果|每个|每晚|每早|每月|每年|每[一二三四五六七八九十两0-9]|半天后|[0-9零一二三四五六七八九十两]分之|上周|昨天|前天|刚才|当地时间|北京时间|美国时间|伦敦时间",
        s,
    ):
        warning = "这句话有几种理解，请确认时间和内容。"
    return Intent(source, event, due, warning)
