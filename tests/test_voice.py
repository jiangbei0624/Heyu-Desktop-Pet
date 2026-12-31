"""Local intent and hardware-boundary tests. No microphone, hook or real profile."""

import ctypes as C
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sidekey as keys
import win_microphone as mm
from voice import DEFAULT_AUTO, DEFAULT_KEY, Options
from voice_asr import VoiceError
from voice_parse import num, parse
from voice_session import MAX_CAPTURE, WAIT_SPEECH, Session, VoiceWorker, capture

NOW = datetime(2026, 12, 27, 13, 0).timestamp()


class ReminderTest(unittest.TestCase):
    def check(self, phrase, expected, event):
        intent = parse(phrase, NOW)
        self.assertTrue(intent.clear, (phrase, intent))
        self.assertEqual(intent.text, event, phrase)
        self.assertEqual(intent.due, expected, phrase)

    def test_number(self):
        for phrase, n in [
            ("〇五", 5),
            ("一百零五", 105),
            ("两", 2),
            ("二〇二七", 2027),
            ("幺零", 10),
            ("十三", 13),
            ("一千二", 1200),
        ]:
            self.assertEqual(num(phrase), n)
        for word in ("十十", "三分", "十百", "三百百", "一二三四五六七八九"):
            with self.assertRaises(ValueError):
                num(word)

    def test_durations(self):
        for phrase, n in [
            ("十分钟后", 600),
            ("半分钟之后", 30),
            ("半小时以后", 1800),
            ("一个半小时后", 5400),
            ("两小时三十分钟后", 9000),
            ("一个小时二十分十五秒之后", 4815),
            ("一刻钟后", 900),
            ("二十五秒钟以后", 25),
            ("一百零五秒后", 105),
            ("两天后", 172800),
            ("两天半小时后", 174600),
            ("1.5小时后", 5400),
            ("１分２０秒后", 80),
            ("过三十秒", 30),
            ("等十分钟", 600),
            ("倒计时三十秒", 30),
            ("三分半后", 210),
        ]:
            self.check(phrase + "提醒我喝水", NOW + n, "喝水")
        r = parse("半秒后提醒我喝水", NOW)
        self.assertFalse(r.clear)

    def test_friendly_commands(self):
        for phrase, n, body in [
            ("鹤玉，帮我在半个小时后提醒我拿快递。", 1800, "拿快递"),
            ("提醒我十分钟后去喝水", 600, "去喝水"),
            ("过十五分钟通知我去取快递", 900, "去取快递"),
            ("过二十分钟给我提个醒喝水", 1200, "喝水"),
            ("过十分钟记得提醒我喝水", 600, "喝水"),
            ("快递，十分钟以后提醒我", 600, "快递"),
            ("十分钟后再提醒我拿快递", 600, "拿快递"),
            ("十分钟后提醒我给Alice Smith打电话", 600, "给Alice Smith打电话"),
            ("十分钟后叫我买两个苹果", 600, "买两个苹果"),
        ]:
            self.check(phrase, NOW + n, body)

    def test_absolute(self):
        for phrase, t, body in [
            ("明天下午三点半提醒我去图书馆取书", "2026-12-28 15:30", "去图书馆取书"),
            ("明天提醒我下午三点交作业", "2026-12-28 15:00", "交作业"),
            ("提醒我今天晚上九点四十五分给妈妈打电话", "2026-12-27 21:45", "给妈妈打电话"),
            ("明天早上七点零五分叫我起床", "2026-12-28 07:05", "起床"),
            ("后天中午十二点提醒我吃饭", "2026-12-29 12:00", "吃饭"),
            ("下周五晚上八点喊我看电影", "2027-01-01 20:00", "看电影"),
            ("大后天凌晨零点叫我收东西", "2026-12-30 00:00", "收东西"),
            ("明晚八点半提醒我拿快递", "2026-12-28 20:30", "拿快递"),
            ("明早六点叫我去跑步", "2026-12-28 06:00", "去跑步"),
            ("今天晚上十二点提醒我休息", "2026-12-28 00:00", "休息"),
            ("明天早上八点一刻记得提醒我去上课", "2026-12-28 08:15", "去上课"),
            ("明天下午三点三刻提醒我回家", "2026-12-28 15:45", "回家"),
            ("今天二十点零三分零六秒提醒我关电脑", "2026-12-27 20:03:06", "关电脑"),
            ("今天14:30:15提醒我喝水", "2026-12-27 14:30:15", "喝水"),
            ("十二月三十一号晚上八点提醒我写贺卡", "2026-12-31 20:00", "写贺卡"),
            ("一月一号上午九点半提醒我出门", "2027-01-01 09:30", "出门"),
            ("二〇二七年一月三日早上八点提醒我去上课", "2027-01-03 08:00", "去上课"),
            ("2027-01-06 09:00提醒我买票", "2027-01-06 09:00", "买票"),
        ]:
            self.check(phrase, datetime.fromisoformat(t).timestamp(), body)

    def test_auto_save_guard(self):
        for s in [
            "",
            "提醒我",
            "提醒我喝水",
            "明天上午九点提醒我",
            "今天上午八点叫我出门",
            "下午两点或三点叫我出发",
            "八点提醒我去开会",
            "早上六点提醒我看日出",
            "明天和后天下午三点提醒我开会",
            "每隔十分钟叫我走走",
            "每天早上八点叫我起床",
            "今天下午三点左右去取快递",
            "明天早上三十点叫我买书",
            "过十分钟，改成半小时后，拿水",
            "零分钟后提醒我睡觉",
            "负一分钟后提醒我出门",
            "半天后叫我睡觉",
            "下午三点半到四点提醒我读书",
            "两百天后提醒我取消活动",
            "下午三点二个苹果",
            "现在是下午两点",
            "二月三十日早上八点提醒我上课",
            "3000年三月六号早上八点去取快递",
            "9999999999秒后叫我开会",
            "明天早上八点提醒我" + "兔" * 200,
            "时间" * 300,
        ]:
            self.assertFalse(parse(s, NOW).clear, s)

    def test_missing_time(self):
        i = parse("明天提醒我拿快递", NOW)
        self.assertFalse(i.clear)
        self.assertIsNone(i.due)
        self.assertEqual(i.day, date(2026, 12, 28))
        self.assertEqual(i.text, "拿快递")

    def test_cancel(self):
        for s in (
            "算了",
            "不用了",
            "取消",
            "取消吧",
            "不要提醒我",
            "取消刚才的",
            "停止录音",
            "十分钟后不要提醒我了",
            "请取消提醒",
        ):
            i = parse(s, NOW)
            self.assertTrue(i.cancel, s)
            self.assertFalse(i.clear, s)

    def test_reference_not_decode_time(self):
        i = parse("五分钟后提醒我试一下", NOW + 0.9)
        self.assertEqual(i.due, NOW + 301)


class SettingsTests(unittest.TestCase):
    def test_pref(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "voice.json"
            a = Options(path)
            self.assertEqual((a.key, a.auto), (DEFAULT_KEY, DEFAULT_AUTO))
            self.assertFalse(path.exists())
            for key in [0, 4, 5]:
                a.key = key
                a.auto = key != 4
                self.assertTrue(a.save())
                self.assertEqual((Options(path).key, Options(path).auto), (key, a.auto))
                self.assertEqual(list(path.parent.iterdir()), [path])
            for bad in ("not json", '{"button":7,"auto":2}', "null", "[]", '{"button":true}'):
                path.write_text(bad, "utf8")
                b = Options(path)
                self.assertEqual((b.key, b.auto), (DEFAULT_KEY, DEFAULT_AUTO))

    def test_side_filter(self):
        with self.assertRaises(ValueError):
            keys.ButtonFilter(3)
        for key in [4, 5]:
            f = keys.ButtonFilter(key)
            target = key - 3
            for msg in (keys.XDOWN, keys.XUP):
                self.assertFalse(f.handle(msg, 3 - target, 12))
            self.assertFalse(f.handle(0x200, target, 13))
            self.assertFalse(f.pending.is_set())
            self.assertFalse(f.handle(keys.XUP, target, 14))
            self.assertTrue(f.handle(keys.XDOWN, target, 14.3))
            self.assertTrue(f.pending.is_set())
            f.pending.clear()
            self.assertTrue(f.handle(keys.XDOWN, target, 14.34))
            self.assertTrue(f.handle(keys.XUP, target, 14.35))
            self.assertTrue(f.handle(keys.XDOWN, target, 14.39))
            self.assertFalse(f.pending.is_set())
            self.assertTrue(f.handle(keys.XUP, target, 14.45))
            self.assertTrue(f.handle(keys.XDOWN, target, 14.6))
            self.assertTrue(f.pending.is_set())

    def test_native_callback_without_installing_any_hook(self):
        data = (C.c_ulong * 6)(0, 0, 2 << 16, 0, 0, 0)
        ptr = C.addressof(data)
        pump = threading.Event()
        callbacks = []

        def install(kind, fn, *args):
            self.assertEqual(kind, 14)
            callbacks.append(fn)
            return 77

        def loop(*args):
            pump.wait(3)
            return 0

        with patch.multiple(
            keys,
            _install=install,
            _get=loop,
            _next=lambda *a: 33,
            _post=lambda *a: pump.set(),
            _peek=lambda *a: 0,
            _remove=lambda *a: 1,
        ):
            key = keys.SideKey(5)
            try:
                call = callbacks[0]
                self.assertEqual(call(-1, keys.XDOWN, ptr), 33)
                self.assertFalse(key.take())
                self.assertEqual(call(0, keys.XDOWN, ptr), 1)
                self.assertTrue(key.take())
                self.assertFalse(key.take())
                self.assertEqual(call(0, keys.XUP, ptr), 1)
                data[2] = 1 << 16
                self.assertEqual(call(0, keys.XDOWN, ptr), 33)
                self.assertFalse(key.take())
            finally:
                key.close()
            self.assertFalse(key.thread.is_alive())


class FakeAudio:
    def __init__(self):
        self.handles = []
        self.mode = 0
        self.added = 0
        self.prepared = 0
        self.reset = 0
        self.close = 0

    def waveInGetNumDevs(self):
        return 1

    def waveInOpen(self, handle, mapper, fmt, a, b, mode):
        self.mode = mode
        if mode == mm.QUERY:
            assert handle is None
            return 0
        handle._obj.value = 123
        return 0

    def waveInStart(self, handle):
        return 0

    def waveInPrepareHeader(self, handle, ptr, size):
        assert size == 48
        self.prepared += 1
        return 0

    def waveInAddBuffer(self, handle, ptr, size):
        header = ptr._obj
        self.added += 1
        C.memset(header.data, self.added % 128, mm.BLOCK)
        header.used = mm.BLOCK
        header.flags = mm.DONE
        return 0

    def waveInReset(self, handle):
        self.reset += 1
        return 0

    def waveInUnprepareHeader(self, handle, ptr, size):
        self.prepared -= 1
        return 0

    def waveInClose(self, handle):
        self.close += 1
        return 0


class MicrophoneTests(unittest.TestCase):
    def test_format_query_wont_record(self):
        fake = FakeAudio()
        with patch.object(mm, "audio_api", return_value=fake):
            self.assertEqual(mm.query_format(), (1, 0))
            self.assertEqual(fake.mode, mm.QUERY)
            self.assertEqual(fake.added, 0)

    def test_native_buffer_contract(self):
        fake = FakeAudio()
        with patch.object(mm, "audio_api", return_value=fake):
            with mm.Microphone() as cap:
                self.assertEqual(fake.prepared, 12)
                headers = cap.buffers[:]
                for i in range(30):
                    self.assertEqual(
                        cap.read(threading.Event(), threading.Event()), bytes([i + 1]) * mm.BLOCK
                    )
            self.assertFalse(cap.handle.value)
            self.assertEqual((fake.close, fake.prepared, fake.reset), (1, 0, 1))
            self.assertTrue(all(buf.raw == bytes(mm.BLOCK) for _, buf in headers))

    def test_fails_after_open(self):
        for func in ("waveInAddBuffer", "waveInStart", "waveInPrepareHeader"):
            fake = FakeAudio()
            setattr(fake, func, lambda *args: 7)
            with patch.object(mm, "audio_api", return_value=fake), self.assertRaises(VoiceError):
                with mm.Microphone():
                    self.fail()
            self.assertEqual((fake.close, fake.prepared, fake.reset), (1, 0, 1))

    def test_unavailable(self):
        fake = FakeAudio()
        fake.waveInGetNumDevs = lambda: 0
        with (
            patch.object(mm, "audio_api", return_value=fake),
            self.assertRaisesRegex(VoiceError, "没.*麦克风"),
        ):
            with mm.Microphone():
                self.fail()
        self.assertEqual(fake.added, 0)


class Source:
    opened = 0

    def __init__(self, n=80):
        self.n = n

    def __enter__(self):
        Source.opened += 1
        return self

    def read(self, stop, cancel):
        self.n -= 1
        if self.n <= 0:
            return None
        return bytes(mm.BLOCK)

    def __exit__(self, *args):
        Source.opened -= 1


class Gate:
    def __init__(self, first=6, last=66):
        self.first, self.last = first, last
        self.pos = 0

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def push(self, chunk):
        self.pos += 1
        return self.first <= self.pos < self.last, self.pos >= self.last, 0.5


class WorkerTests(unittest.TestCase):
    def tearDown(self):
        self.assertEqual(Source.opened, 0)

    def test_cancel_early(self):
        s = Session()
        s.cancel()
        self.assertIsNone(capture(s, lambda: self.fail(), Gate))
        self.assertTrue(s.events.empty())

    def test_no_speech_or_truncated(self):
        s = Session()
        with self.assertRaises(VoiceError):
            capture(s, lambda: Source(1000), lambda: Gate(9999, 10000))
        self.assertLess(abs(WAIT_SPEECH - s.seconds), 0.04)
        self.assertFalse(s.heard)
        s = Session()
        buf = capture(s, lambda: Source(1000), lambda: Gate(10, 10000))
        self.assertTrue(s.heard and s.cut)
        self.assertEqual(len(buf), MAX_CAPTURE * 2 * 16000)

    def test_second_tap_and_cancel(self):
        for cancel_now in (False, True):
            s = Session()

            class Short(Source):
                def read(self, *args):
                    if self.n == 55:
                        if cancel_now:
                            s.cancel()
                        else:
                            s.finished.set()
                        return None
                    return super().read(*args)

            result = capture(s, Short, Gate)
            if cancel_now:
                self.assertIsNone(result)
            else:
                self.assertEqual(len(result), 25 * mm.BLOCK)

    def test_worker_serial_reuse_and_cleanup(self):
        calls = []
        samples = []

        class Model:
            def __init__(self):
                calls.append("init")

            def transcribe(self, buf):
                assert Source.opened == 0
                calls.append("asr")
                samples.append(buf)
                return "一分钟后提醒我喝水"

            def close(self):
                calls.append("free")

        worker = VoiceWorker(Source, Model, Gate)
        self.assertIsNone(worker.thread)
        try:
            for _ in range(2):
                s = worker.start()
                events = [s.events.get(timeout=1) for _ in range(3)]
                self.assertEqual([v[0] for v in events], ["listening", "decoding", "result"])
                self.assertTrue(parse(events[-1][1], NOW).clear)
        finally:
            worker.close()
        self.assertEqual(calls, ["init", "asr", "asr", "free"])
        self.assertEqual(samples, [bytearray(), bytearray()])
        self.assertFalse(worker.thread.is_alive())

    def test_cancel_during_decode(self):
        entered = threading.Event()
        allow = threading.Event()

        class Slow:
            def transcribe(self, audio):
                entered.set()
                allow.wait(2)
                return "五分钟后叫我去拿快递"

            def close(self):
                pass

        worker = VoiceWorker(Source, Slow, Gate)
        try:
            s = worker.start()
            self.assertTrue(entered.wait(1))
            s.cancel()
        finally:
            allow.set()
            worker.close()
        self.assertEqual(
            [s.events.get(timeout=0.1)[0] for _ in range(2)], ["listening", "decoding"]
        )
        self.assertTrue(s.events.empty())

    def test_no_recording_on_failure(self):
        def fail():
            raise VoiceError("麦克风暂时不可用")

        worker = VoiceWorker(fail, lambda: self.fail(), Gate)
        try:
            s = worker.start()
            self.assertEqual(s.events.get(timeout=1), ("error", "麦克风暂时不可用"))
            self.assertTrue(s.events.empty())
        finally:
            worker.close()


if __name__ == "__main__":
    unittest.main()
