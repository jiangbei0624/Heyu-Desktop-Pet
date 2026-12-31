"""One-shot weather requests. Only public place names/centres reach Open-Meteo.
No system location, accounts, background polling, or access to notes.
"""

import calendar
import json
import math
import re
import time
import unicodedata
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode

from win_network import FORECAST, GEOCODE
from win_network import get as network_get

INDEX = Path(__file__).resolve().parent / "assets" / "places.json"
REFRESH_AFTER = 900
LIMIT = 262144
CURRENT = (
    "temperature_2m",
    "apparent_temperature",
    "relative_humidity_2m",
    "weather_code",
    "wind_speed_10m",
    "is_day",
)
DAILY = (
    "weather_code",
    "temperature_2m_min",
    "temperature_2m_max",
    "precipitation_probability_max",
)

# WMO codes exposed by the forecast API. The second field selects local artwork.
SKY = {
    0: ("晴", "sun"),
    1: ("大部晴朗", "fair"),
    2: ("多云", "fair"),
    3: ("阴", "cloud"),
    45: ("雾", "fog"),
    48: ("雾凇", "fog"),
    51: ("微量细雨", "rain"),
    53: ("毛毛雨", "rain"),
    55: ("密集细雨", "rain"),
    56: ("冻毛毛雨", "rain"),
    57: ("强冻毛毛雨", "rain"),
    61: ("小雨", "rain"),
    63: ("中雨", "rain"),
    65: ("大雨", "rain"),
    66: ("冻雨", "rain"),
    67: ("强冻雨", "rain"),
    71: ("小雪", "snow"),
    73: ("中雪", "snow"),
    75: ("大雪", "snow"),
    77: ("米雪", "snow"),
    80: ("小阵雨", "rain"),
    81: ("阵雨", "rain"),
    82: ("强阵雨", "rain"),
    85: ("阵雪", "snow"),
    86: ("强阵雪", "snow"),
    95: ("雷雨", "thunder"),
    96: ("雷雨伴冰雹", "thunder"),
    99: ("雷雨伴冰雹", "thunder"),
}


class WeatherError(Exception):
    """Safe text to present in the window. Never include request URLs."""


def sky(code):
    return SKY.get(code, ("天气未知", "cloud"))


def clean(text, limit):
    if (
        not isinstance(text, str)
        or len(text) > limit
        or any(unicodedata.category(c) in ("Cc", "Cs") for c in text)
    ):
        raise ValueError
    return text.strip()


def number(x, lo, hi, integer=False):
    if type(x) not in (int, float) or not lo <= x <= hi or not math.isfinite(x):
        raise ValueError
    if integer:
        if int(x) != x:
            raise ValueError
        return int(x)
    return float(x)


@dataclass(frozen=True, slots=True)
class Place:
    name: str
    region: str
    lat: float
    lon: float

    def __post_init__(self):
        if not clean(self.name, 80):
            raise ValueError
        clean(self.region, 150)
        number(self.lat, -90, 90)
        number(self.lon, -180, 180)

    @property
    def label(self):
        return " · ".join(filter(None, (self.name, self.region)))


@dataclass(frozen=True, slots=True)
class Day:
    day: date
    code: int
    low: float
    high: float
    rain: int | None


@dataclass(frozen=True, slots=True)
class Weather:
    place: Place
    fetched: int
    observed: datetime
    offset: int
    temp: float
    feels: float
    humidity: int
    wind: float
    code: int
    is_day: bool
    days: tuple[Day, ...]

    def fresh(self, now):
        return 0 <= now - self.fetched < REFRESH_AFTER and not self.stale(now)

    def stale(self, now):
        city_day = datetime.fromtimestamp(now + self.offset, timezone.utc).date()
        return self.observed.date() != city_day or abs(self.age(now)) >= 3600

    def age(self, now):
        # Compare against the selected city's local time, not the PC's zone.
        return now - (calendar.timegm(self.observed.timetuple()) - self.offset)

    def tip(self):
        kind = sky(self.code)[1]
        if kind == "thunder":
            return "听见雷声了，陪我在屋里待一会儿吧。"
        if kind == "snow":
            return "下雪啦，出门把围巾系好呀。"
        if kind == "rain":
            return "外面在下雨，出门记得带伞哦。"
        if kind == "fog":
            return "雾蒙蒙的，路上慢一点哦。"
        if not self.is_day:
            return (
                "夜里有点凉，别把外套落下啦。"
                if self.feels < 16
                else "夜色正好，来陪我看看天空吧。"
            )
        if (self.days[0].rain or 0) >= 60:
            return "今天可能下雨，包里放把伞吧。"
        if self.feels < 8:
            return "有点冷，出门记得多穿一件。"
        if self.feels >= 30:
            return "今天好热呀，记得给自己倒杯水。"
        return "要不要一起出去走走呀？"


def normalize(query):
    value = unicodedata.normalize("NFKC", query.strip())
    if (
        not value
        or len(value) > 48
        or not any(c.isalpha() for c in value)
        or any(not c.isalpha() and c not in " -·.'、’" for c in value)
    ):
        raise WeatherError("请输入城市或区县名，例如 杭州 或 深圳南山。")
    return value


@lru_cache(maxsize=1)
def local_index():
    # The index is loaded only on the first explicit search, in a worker thread.
    try:
        return json.loads(INDEX.read_text("utf8"))
    except (OSError, ValueError):
        return []


def places_near_name(query):
    q = re.sub(r"[\s'’·、-]", "", query).casefold()
    q = q.removeprefix("中国")
    hits = []
    for _depth, short, name, area, pinyin, lat, lon in local_index():
        matched = q in (short, name, pinyin)
        if not matched:
            for tail in (name, short):
                if not q.endswith(tail):
                    continue
                head = q[: -len(tail)]
                region = area.split()
                if not head or not region:
                    continue
                head = re.sub("壮族自治区|维吾尔自治区|回族自治区|自治区|自治州|[省市]", "", head)
                if head in region or head == "".join(region):
                    matched = True
                    break
        if matched:
            hits.append(Place(name, area.replace(" ", " · "), lat, lon))
    return hits


def get_json(endpoint, params):
    if endpoint not in (GEOCODE, FORECAST):
        raise ValueError
    try:
        status, raw = network_get(endpoint, urlencode(params), LIMIT)
        if status == 429:
            raise WeatherError("天气查询有点频繁，请稍后再试。")
        if status != 200:
            raise WeatherError("天气服务暂时不可用，请稍后再试。")
        if not raw or len(raw) > LIMIT:
            raise ValueError
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("error"):
            raise ValueError
        return data
    except ConnectionAbortedError:
        raise WeatherError("无法安全连接天气服务，请检查系统时间或网络。") from None
    except TimeoutError:
        raise WeatherError("天气查询超时，请检查网络后重试。") from None
    except OSError:
        raise WeatherError("连不上天气服务，请检查电脑网络后再试。") from None
    except (ValueError, RecursionError):
        raise WeatherError("没有收到完整的天气数据，请稍后再试。") from None


def search(query, request=get_json):
    value = normalize(query)
    local = places_near_name(value)
    if local:
        return local
    if len(value) < 2:
        raise WeatherError("请写出完整的城市名或区县名。")
    data = request(GEOCODE, dict(name=value, count=10, language="zh", format="json"))
    locations = []
    for item in data.get("results", []) or ():
        try:
            name = clean(item["name"], 80)
            region = []
            for key in ("country", "admin1", "admin2"):
                part = clean(item.get(key, ""), 70)
                if part and part != name and part not in region:
                    region.append(part)
            result = Place(name, " · ".join(region), item["latitude"], item["longitude"])
            if result.label not in {p.label for p in locations}:
                locations.append(result)
        except (TypeError, ValueError, KeyError, AttributeError):
            continue
    if not locations:
        raise WeatherError("没找到这个地方，试试城市全名或拼音吧。")
    return locations


def parse(place, body, fetched):
    try:
        stamp = number(fetched, 0, 32503680000, True)
        offset = number(body["utc_offset_seconds"], -50400, 50400, True)
        current = body["current"]
        forecast = body["daily"]
        now = datetime.strptime(current["time"], "%Y-%m-%dT%H:%M")
        days = []
        for i in range(3):
            day = date.fromisoformat(forecast["time"][i])
            rain = forecast["precipitation_probability_max"][i]
            low = number(forecast["temperature_2m_min"][i], -120, 80)
            high = number(forecast["temperature_2m_max"][i], -120, 80)
            if day != now.date() + timedelta(days=i) or low > high:
                raise ValueError
            days.append(
                Day(
                    day,
                    number(forecast["weather_code"][i], 0, 999, True),
                    low,
                    high,
                    number(rain, 0, 100, True) if rain is not None else None,
                )
            )
        return Weather(
            place,
            stamp,
            now,
            offset,
            number(current["temperature_2m"], -120, 80),
            number(current["apparent_temperature"], -160, 130),
            number(current["relative_humidity_2m"], 0, 100, True),
            number(current["wind_speed_10m"], 0, 600),
            number(current["weather_code"], 0, 999, True),
            bool(number(current["is_day"], 0, 1, True)),
            tuple(days),
        )
    except (ValueError, OverflowError, KeyError, IndexError, TypeError, AttributeError):
        raise WeatherError("天气数据不完整，等一会儿再试吧。") from None


def fetch(place, request=get_json):
    body = request(
        FORECAST,
        dict(
            latitude=round(place.lat, 4),
            longitude=round(place.lon, 4),
            current=",".join(CURRENT),
            daily=",".join(DAILY),
            timezone="auto",
            forecast_days=3,
            temperature_unit="celsius",
            wind_speed_unit="kmh",
        ),
    )
    return parse(place, body, int(time.time()))


def write_cache(path, report):
    if path is None:
        return False
    # Persist a single successful city and curated measurements, never search history.
    data = asdict(report)
    data["observed"] = report.observed.strftime("%Y-%m-%dT%H:%M")
    for row in data["days"]:
        row["day"] = row["day"].isoformat()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), "utf8")
        tmp.replace(path)
        return True
    except OSError:
        return False


def read_cache(path):
    if path is None:
        return None
    try:
        if path.stat().st_size > LIMIT:
            return None
        d = json.loads(path.read_text("utf8"))
        now = dict(
            zip(
                CURRENT,
                [d["temp"], d["feels"], d["humidity"], d["code"], d["wind"], int(d["is_day"])],
                strict=True,
            )
        )
        now["time"] = d["observed"]
        daily = {
            key: [r[k] for r in d["days"]]
            for key, k in zip(("time", *DAILY), ("day", "code", "low", "high", "rain"), strict=True)
        }
        body = {"current": now, "daily": daily, "utc_offset_seconds": d["offset"]}
        return parse(Place(**d["place"]), body, d["fetched"])
    except (WeatherError, ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError):
        return None
