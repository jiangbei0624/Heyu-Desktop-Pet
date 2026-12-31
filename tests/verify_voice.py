"""Compare 40 fixed synthetic commands against the offline model.
Pass a locally built EXE to repeat the check on verified byte-for-byte embedded assets.
No device capture. The child exits before the temporary DLLs are removed.
"""

import hashlib
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from functools import partial
from pathlib import Path
from unittest.mock import patch

base = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(base / "src"), str(base / "tests")]
from voice_fixtures import Sample, fixtures

from voice_asr import ASSETS, Recognizer, SpeechGate
from voice_parse import parse
from voice_session import VoiceWorker

NOW = datetime(2026, 12, 27, 13, 0).timestamp()
DUE = {
    0: (600, "喝水"),
    1: ("12281530", "去图书馆取书"),
    2: ("12290800", "交作业"),
    3: (1800, "拿快递"),
    4: ("12272145", "给妈妈打电话"),
    5: (5400, "起来走一走"),
    6: ("12280900", "开周会"),
    7: (20, "休息一下"),
    8: ("12271415", "去开会"),
    9: ("12312000", "给朋友发消息"),
    10: ("12281200", "吃饭"),
    11: ("12271800", "去取快递"),
    12: (180, "关火"),
    13: ("12281030", "去医院复查"),
    14: (9000, "出门"),
    15: ("01011615", "提交报告"),
    19: (60, "起来活动活动"),
    20: (10, "喝水"),
    21: (300, "站起来走一走"),
    22: ("12280705", "出发"),
    23: ("12291615", "去图书馆"),
    24: ("01012000", "看电影"),
    25: (1800, "拿外卖"),
    32: (900, "去取快递"),
    33: (4800, "关电脑"),
    34: (1200, "开会"),
    35: (30, "看时间"),
    36: ("12281530", "去图书馆"),
    37: (60, "交作业"),
    38: ("12280930", "去开会"),
    39: (30, "休息一下"),
}


def exercise(assets):
    assert (fixtures / "sample39.wav").is_file(), "Generate fixtures using tests/sample_speech.ps1"
    worker = VoiceWorker(
        lambda: Sample(index), partial(Recognizer, assets), partial(SpeechGate, assets)
    )
    results = []
    try:
        for index in range(40):
            session = worker.start()
            events = []
            while True:
                typ, utterance = session.events.get(timeout=20)
                events.append(typ)
                if typ in ("result", "error"):
                    break
            assert events == ["listening", "decoding", "result"], (index, events, utterance)
            intent = parse(utterance, NOW)
            if index == 17:
                assert intent.cancel and not intent.clear
                results.append("cancel")
            elif index not in DUE:
                assert intent.reason and not intent.clear, (index, intent)
                results.append("review")
            else:
                expected, body = DUE[index]
                ref = (
                    NOW + expected
                    if type(expected) is int
                    else datetime.strptime(
                        ("2027" if expected.startswith("01") else "2026") + expected, "%Y%m%d%H%M"
                    ).timestamp()
                )
                assert intent.clear and intent.text == body and intent.due == ref, (
                    index,
                    intent,
                    ref,
                    body,
                )
                results.append("clear")
    finally:
        worker.close()
    assert not worker.thread.is_alive()
    print(
        len(results),
        "synthetic commands passed.",
        {k: results.count(k) for k in ("clear", "review", "cancel")},
    )


def packaged(path):
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(path.resolve()))
    names = {name.replace("\\", "/"): name for name in archive.toc}
    with tempfile.TemporaryDirectory(prefix="鹤玉 语音自测 ") as test:
        for filename in (
            "sherpa-onnx-c-api.dll",
            "onnxruntime.dll",
            "silero_vad.onnx",
            "model.int8.onnx",
            "tokens.txt",
        ):
            out = Path(test) / filename
            data = archive.extract(names["speech/" + filename])
            assert (
                hashlib.sha256(data).digest()
                == hashlib.sha256((ASSETS / filename).read_bytes()).digest()
            )
            out.write_bytes(data)
            del data
        print("Verified and extracted five packaged speech assets", flush=True)
        subprocess.run(
            [sys.executable, "-B", os.path.abspath(__file__), "--checked", test],
            check=True,
            timeout=110,
        )


if __name__ == "__main__":
    with patch("win_microphone.audio_api", side_effect=AssertionError("No microphone permitted")):
        if len(sys.argv) == 2:
            packaged(Path(sys.argv[1]))
        elif len(sys.argv) == 3 and sys.argv[1] == "--checked":
            exercise(Path(sys.argv[2]))
        elif len(sys.argv) == 1:
            exercise(ASSETS)
        else:
            raise ValueError("unexpected argument")
