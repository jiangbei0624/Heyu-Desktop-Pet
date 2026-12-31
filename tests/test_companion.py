"""Deterministic, offline checks on isolated weather and reminder data."""

import copy
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import weather as w
import win_network as net
from memos import MAX_TEXT, MemoBook, MemoError, format_time, parse_local
from weather_art import glyph, landscape

NOW = int(datetime(2028, 2, 29, 15, 45, tzinfo=timezone.utc).timestamp())
DATA = {
    "utc_offset_seconds": 28800,
    "current": {
        "time": "2028-02-29T23:45",
        "temperature_2m": 4.1,
        "apparent_temperature": 2.4,
        "relative_humidity_2m": 84,
        "wind_speed_10m": 3.2,
        "weather_code": 63,
        "is_day": 0,
    },
    "daily": {
        "time": ["2028-02-29", "2028-03-01", "2028-03-02"],
        "weather_code": [63, 1, 0],
        "temperature_2m_min": [0, 2, 3],
        "temperature_2m_max": [6, 9, 17],
        "precipitation_probability_max": [85, 0, None],
    },
}
SPOT = w.Place("杭州市", "浙江", 30.247, 120.21)


class WeatherChecks(unittest.TestCase):
    def test_city_aliases_and_coordinates(self):
        def no_network(*args):
            self.fail("local match expected")

        for term, city in [
            ("杭州", "杭州市"),
            ("杭州 市", "杭州市"),
            ("HaNgZHOU", "杭州市"),
            ("青岛", "青岛市"),
            ("大连", "大连市"),
            ("北京市", "北京市"),
            ("上海市", "上海市"),
            ("重庆", "重庆市"),
            ("重庆市渝中区", "渝中区"),
            ("吉林", "吉林市"),
            ("深圳南山", "南山区"),
            ("浙江省杭州市西湖区", "西湖区"),
            ("广东省深圳市宝安区", "宝安区"),
            ("成都", "成都市"),
            ("黑龙江省哈尔滨市", "哈尔滨市"),
        ]:
            with self.subTest(term=term):
                self.assertEqual([p.name for p in w.search(term, no_network)], [city])
        q = w.search("青岛", no_network)[0]
        self.assertEqual(q.region, "山东")
        self.assertAlmostEqual(q.lat, 36.06, delta=0.2)
        self.assertTrue(120 < q.lon < 121)

    def test_ambiguities(self):
        self.assertEqual({g.region for g in w.search("西湖区")}, {"浙江 · 杭州", "江西 · 南昌"})
        self.assertEqual(len(w.search("朝阳区")), 2)
        self.assertGreaterEqual(len(w.search("朝阳")), 3)
        self.assertEqual(w.search("北京朝阳")[0].region, "北京")
        self.assertEqual(len(w.search("西安市")), 1)

    def test_index_integrity(self):
        items = w.local_index()
        self.assertGreater(len(items), 3100)
        for _, short, name, area, py, lat, lon in items:
            self.assertTrue(short and name and py)
            self.assertTrue(0 < lat < 60 and 70 < lon < 140)
            w.Place(name, area, lat, lon)

    def test_only_query_when_needed(self):
        outside = {
            "name": "伦敦",
            "country": "英国",
            "admin1": "英格兰",
            "latitude": 51.5,
            "longitude": -0.12,
        }

        def geo(url, args):
            self.assertEqual(url, w.GEOCODE)
            self.assertEqual(args, dict(name="London", count=10, language="zh", format="json"))
            return {"results": [None, outside, outside, dict(outside, latitude=999)]}

        self.assertEqual([k.label for k in w.search("London", geo)], ["伦敦 · 英国 · 英格兰"])
        with self.assertRaises(w.WeatherError):
            w.search("Occludedville", lambda *args: {})
        for query in ("", "   ", "0", "12345", "https://invalid.test", "a\nb", "中" * 49):
            with self.assertRaises(w.WeatherError):
                w.search(query, geo)

    def test_valid_payload_and_forecast(self):
        def serve(url, params):
            self.assertEqual(url, w.FORECAST)
            self.assertEqual(params["timezone"], "auto")
            self.assertEqual(params["forecast_days"], 3)
            self.assertEqual((params["latitude"], params["longitude"]), (30.247, 120.21))
            self.assertEqual(params["wind_speed_unit"], "kmh")
            self.assertNotIn("name", params)
            return DATA

        with patch.object(w.time, "time", return_value=NOW):
            rep = w.fetch(SPOT, serve)
        self.assertEqual(rep.days[0].rain, 85)
        self.assertEqual(rep.days[1].rain, 0)
        self.assertEqual(rep.days[2].rain, None)
        self.assertEqual(rep.observed, datetime(2028, 2, 29, 23, 45))
        self.assertEqual(w.sky(rep.code)[0], "中雨")
        self.assertIn("伞", rep.tip())
        self.assertEqual(rep.age(NOW), 0)
        self.assertTrue(rep.fresh(NOW + 500))
        self.assertFalse(rep.fresh(NOW - 300))
        self.assertFalse(rep.fresh(NOW + 901))
        # Midnight at the queried location makes yesterday's forecast stale.
        self.assertTrue(rep.stale(NOW + 901))
        self.assertFalse(rep.stale(NOW + 899))

    def test_invalid_payloads(self):
        for section, field, bad in [
            ("current", "time", "invalid"),
            ("current", "is_day", 2),
            ("current", "temperature_2m", float("nan")),
            ("current", "relative_humidity_2m", -1),
            ("current", "wind_speed_10m", None),
            ("daily", "temperature_2m_min", [12, 12, 12]),
            ("daily", "weather_code", []),
            ("daily", "time", ["2028-02-29"] * 3),
            ("daily", "precipitation_probability_max", [101, 0, 50]),
        ]:
            data = copy.deepcopy(DATA)
            data[section][field] = bad
            with self.assertRaises(w.WeatherError):
                w.parse(SPOT, data, NOW)
        with self.assertRaises(w.WeatherError):
            w.parse(SPOT, {}, NOW)

    def test_timeout_offline_and_rate_limit(self):
        for exc in (OSError("offline"), TimeoutError(), ConnectionAbortedError()):
            with patch.object(w, "network_get", side_effect=exc):
                with self.assertRaises(w.WeatherError) as caught:
                    w.get_json(w.FORECAST, dict(latitude=1))
                self.assertNotIn("http", str(caught.exception))
        for result in (
            (429, b""),
            (503, b""),
            (200, b""),
            (200, b'{"error":true}'),
            (200, b"<html>"),
            (200, b" " * (w.LIMIT + 1)),
        ):
            with patch.object(w, "network_get", return_value=result):
                with self.assertRaises(w.WeatherError):
                    w.get_json(w.FORECAST, dict(latitude=1))
        with self.assertRaises(ValueError):
            w.get_json("file:///someplace", {})

    def test_network_addresses_and_query_encoding(self):
        with patch.object(net, "api") as api:
            for ep, args in [
                ("http://bad.invalid", "a=1"),
                ("file://bad", "a=2"),
                (w.FORECAST, "q=x\r\n"),
                (w.FORECAST, "q=ab#fragment"),
            ]:
                with self.assertRaises(ValueError):
                    net.get(ep, args, 80)
            api.assert_not_called()
        with patch.object(w, "network_get", return_value=(200, b'{"results":[]}')) as get:
            self.assertEqual(w.get_json(w.GEOCODE, dict(name="杭州")), {"results": []})
            get.assert_called_once_with(w.GEOCODE, "name=%E6%9D%AD%E5%B7%9E", w.LIMIT)

    def test_use_process_or_windows_proxy_without_persisting_it(self):
        host = "api.open-meteo.com"
        with patch.object(net, "getproxies_environment", return_value={}):
            self.assertEqual(net.route(host), (net.AUTOMATIC, None))
        with patch.object(
            net, "getproxies_environment", return_value={"https": "http://localhost:8765"}
        ):
            self.assertEqual(net.route(host), (net.NAMED, "localhost:8765"))
        with patch.object(
            net,
            "getproxies_environment",
            return_value={"https": "http://localhost:8765", "no": "open-meteo.com"},
        ):
            self.assertEqual(net.route(host), (net.DIRECT, None))

    def test_cache_is_local_validated_replaceable(self):
        with tempfile.TemporaryDirectory() as dr:
            path = Path(dr) / "weather.json"
            self.assertIsNone(w.read_cache(path))
            rep = w.parse(SPOT, DATA, NOW)
            self.assertTrue(w.write_cache(path, rep))
            self.assertEqual(w.read_cache(path), rep)
            self.assertFalse(path.with_suffix(".tmp").exists())
            state = json.loads(path.read_text("utf8"))
            state["place"]["lat"] = -999
            path.write_text(json.dumps(state), "utf8")
            self.assertIsNone(w.read_cache(path))
            for corrupt in ("[", "xyz", "null", "{}", "[[]]", "0" * 300000):
                path.write_text(corrupt, "utf8")
                self.assertIsNone(w.read_cache(path))
            self.assertFalse(w.write_cache(path / "no-write", rep))

    def test_weather_artwork(self):
        for kind in {v[1] for v in w.SKY.values()}:
            self.assertTrue(glyph(kind, 32).getbbox())
            self.assertTrue(glyph(kind, 54, True).getbbox())
        self.assertEqual(landscape(412, 174, "fair", True).size, (412, 174))
        self.assertEqual(w.sky(1000)[1], "cloud")


class ReminderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "memos.sqlite3"
        self.t = NOW
        self.reopen()

    def reopen(self):
        if hasattr(self, "book"):
            self.book.close()
        self.book = MemoBook(self.path, lambda: self.t)
        self.addCleanup(self.book.close)

    def test_exact_deadline_and_completion(self):
        self.assertFalse(self.path.exists())
        a = self.book.save("  把窗户关上  ", self.t + 3)
        self.assertEqual(a.text, "把窗户关上")
        self.assertFalse(self.book.ready(self.t + 2.99))
        self.t += 3
        self.assertEqual(self.book.ready(), (a,))
        self.reopen()
        self.assertEqual(self.book.ready(), (a,))
        self.book.complete(a.id)
        self.reopen()
        self.assertFalse(self.book.ready())
        self.assertTrue(self.book.find(a.id).done)

    def test_simultaneous_and_missed(self):
        rows = [self.book.save(f"备忘{i}", self.t + i // 2 + 1) for i in range(7)]
        self.t += 1
        self.assertCountEqual(self.book.ready(), rows[:2])
        self.book.complete(rows[1].id)
        self.t += 86400
        self.reopen()
        self.assertCountEqual(self.book.ready(), rows[:1] + rows[2:])
        self.book.delete(rows[0].id)
        self.assertEqual(len(self.book.ready()), 5)
        self.assertIsNone(self.book.find(rows[0].id))

    def test_snooze_and_restart(self):
        item = self.book.save("早点休息", self.t + 1)
        self.t += 12
        item = self.book.snooze(item.id)
        self.reopen()
        self.assertFalse(self.book.ready(self.t + 299))
        self.assertEqual(self.book.ready(self.t + 300), (item,))
        self.book.complete(item.id)
        with self.assertRaises(MemoError):
            self.book.snooze(item.id)

    def test_edit_delete_and_reactivate(self):
        item = self.book.save("旅行\n订车票 🚆")
        self.assertIsNone(item.due)
        self.assertFalse(self.book.ready(self.t + 12345678))
        self.book.save("车票, '记录'; --", self.t + 2, item.id)
        self.book.complete(item.id)
        self.book.save("改为高铁票", self.t + 6, item.id)
        self.reopen()
        self.assertFalse(self.book.ready(self.t + 2))
        self.assertEqual(self.book.ready(self.t + 6)[0].text, "改为高铁票")
        self.book.delete(item.id)
        with self.assertRaises(MemoError):
            self.book.save("已删除", None, item.id)
        self.reopen()
        self.assertEqual(self.book.items, ())

    def test_validation(self):
        for value in ("", "\t", "a\x00b", "问" * 181, None):
            with self.assertRaises(MemoError):
                self.book.save(value, self.t + 1)
        for value in (self.t, self.t - 1, self.t + 1.1, True, "tomorrow", 10**80):
            with self.assertRaises(MemoError):
                self.book.save("要记得", value)
        self.assertEqual(len(self.book.items), 0)
        self.book.save("长" * MAX_TEXT, self.t + 1)
        self.assertEqual(len(self.book.items), 1)

    def test_dates(self):
        local = int(datetime(2032, 2, 29, 10, 0, 5).timestamp())
        self.assertEqual(parse_local("2032/2/29", "10：00：05", NOW), local)
        self.assertEqual(format_time(local, True), "2032-02-29 10:00:05")
        self.assertEqual(parse_local("2032-02-29", "10:00", NOW), local - 5)
        for d, t in [
            ("2031-02-29", "10:33"),
            ("2032-2-29", "33:00"),
            ("2032-2-29", "-1:00"),
            ("2032-2-29", "09:72"),
            ("2032-2-29", "9"),
            ("0001-01-05", "10:00"),
            ("2032-11-30", "10:00:67"),
            ("1998-11-30", "10:00"),
            ("明天", "午时"),
        ]:
            with self.assertRaises(MemoError):
                parse_local(d, t, NOW)

    def test_invalid_storage_does_not_destroy_anything(self):
        self.path.write_bytes(b"NOT A DATABASE" * 20)
        original = self.path.read_bytes()
        self.reopen()
        self.assertTrue(self.book.error)
        with self.assertRaises(MemoError):
            self.book.save("test")
        self.assertEqual(self.path.read_bytes(), original)

    def test_clock_resample(self):
        self.book.save("A", self.t + 1)
        self.book.save("B", self.t + 6)
        self.t -= 60
        self.assertFalse(self.book.ready())
        self.t += 66
        self.assertEqual(len(self.book.ready()), 2)


if __name__ == "__main__":
    unittest.main()
