"""Offline Mandarin transcription. Only in-memory 16 kHz mono PCM crosses this API."""

import ctypes as C
from array import array
from functools import lru_cache
from pathlib import Path

from voice_bindings import VERSION, OfflineRecognizerConfig, VadModelConfig

ASSETS = Path(__file__).resolve().parent / "speech"
RATE = 16000


class VoiceError(Exception):
    """A short, non-sensitive failure message for the voice card."""


@lru_cache(maxsize=1)
def runtime(libdir):
    try:
        ort = C.CDLL(str((libdir / "onnxruntime.dll").resolve()))
        api = C.CDLL(str((libdir / "sherpa-onnx-c-api.dll").resolve()))
    except OSError:
        raise VoiceError("无法加载本地语音组件，请检查安装文件。") from None

    def bind(name, returns, *args):
        fn = getattr(api, "SherpaOnnx" + name)
        fn.restype = returns
        fn.argtypes = args
        return fn

    if bind("GetVersionStr", C.c_char_p)().decode("ascii") != VERSION:
        raise VoiceError("本地语音组件版本不匹配。")
    return ort, api, bind


class SpeechGate:
    """A fresh Silero detector for one bounded utterance."""

    def __init__(self, assets=ASSETS):
        self.ort, self.api, bind = runtime(assets)
        path = assets / "silero_vad.onnx"
        if not path.is_file():
            raise VoiceError("语音检测组件不完整。")
        cfg = VadModelConfig()
        cfg.sample_rate = RATE
        cfg.num_threads = 1
        cfg.provider = b"cpu"
        cfg.silero_vad.model = str(path.resolve()).encode("utf8")
        cfg.silero_vad.threshold = 0.42
        cfg.silero_vad.min_silence_duration = 1.12
        cfg.silero_vad.min_speech_duration = 0.16
        cfg.silero_vad.window_size = 512
        cfg.silero_vad.max_speech_duration = 21.0
        p = C.c_void_p
        make = bind("CreateVoiceActivityDetector", p, C.POINTER(VadModelConfig), C.c_float)
        self.accept = bind(
            "VoiceActivityDetectorAcceptWaveform", None, p, C.POINTER(C.c_float), C.c_int32
        )
        self.active = bind("VoiceActivityDetectorDetected", C.c_int32, p)
        self.empty = bind("VoiceActivityDetectorEmpty", C.c_int32, p)
        self.free = bind("DestroyVoiceActivityDetector", None, p)
        self.handle = make(C.byref(cfg), 24.0)
        if not self.handle:
            raise VoiceError("无法启动本地语音检测。")

    def push(self, chunk):
        s = array("h", chunk)
        values = (C.c_float * len(s))(*(x / 32768 for x in s))
        self.accept(self.handle, values, len(values))
        level = min(1.0, (sum(v * v for v in s) / max(1, len(s))) ** 0.5 / 3800)
        return bool(self.active(self.handle)), not self.empty(self.handle), round(level, 3)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        if self.handle:
            self.free(self.handle)
            self.handle = None


class Recognizer:
    """One recognizer per serial worker. Native calls release the Python GIL."""

    def __init__(self, assets=ASSETS, *, libdir=None):
        self.handle = None
        libdir = libdir or assets
        model = assets / "model.int8.onnx"
        tokens = assets / "tokens.txt"
        if not model.is_file() or not tokens.is_file():
            raise VoiceError("没找到离线语音模型，请使用完整的桌宠程序。")
        self.ort, self.api, bind = runtime(libdir)
        obj = C.c_void_p
        create = bind("CreateOfflineRecognizer", obj, C.POINTER(OfflineRecognizerConfig))
        self.free = bind("DestroyOfflineRecognizer", None, obj)
        self.stream = bind("CreateOfflineStream", obj, obj)
        self.free_stream = bind("DestroyOfflineStream", None, obj)
        self.accept = bind(
            "AcceptWaveformOffline", None, obj, C.c_int32, C.POINTER(C.c_float), C.c_int32
        )
        self.decode = bind("DecodeOfflineStream", None, obj, obj)
        self.result = bind("GetOfflineStreamResult", obj, obj)
        self.free_result = bind("DestroyOfflineRecognizerResult", None, obj)
        spec = OfflineRecognizerConfig()
        spec.feat_config.sample_rate = RATE
        spec.feat_config.feature_dim = 80
        config = spec.model_config
        config.tokens = str(tokens.resolve()).encode("utf8")
        config.num_threads = 3
        config.provider = b"cpu"
        config.zipformer_ctc.model = str(model.resolve()).encode("utf8")
        spec.decoding_method = b"greedy_search"
        self.handle = create(C.byref(spec))
        if not self.handle:
            raise VoiceError("离线语音模型没有加载成功。")

    def transcribe(self, pcm):
        if not self.handle:
            raise VoiceError("语音引擎还没准备好。")
        if not 1600 <= len(pcm) <= RATE * 2 * 24 or len(pcm) % 2:
            raise VoiceError("请说一句完整的提醒。")
        shorts = array("h")
        shorts.frombytes(pcm)
        # Keep the voice data in process; no audio paths or temporary recordings.
        values = array("f", (v / 32768.0 for v in shorts))
        audio = (C.c_float * len(values)).from_buffer(values)
        stream = self.stream(self.handle)
        if not stream:
            raise VoiceError("暂时无法开始识别，请再试一次。")
        try:
            self.accept(stream, RATE, audio, len(values))
            self.decode(self.handle, stream)
            item = self.result(stream)
            if not item:
                return ""
            try:
                # First field of SherpaOnnxOfflineRecognizerResult is const char *text.
                data = C.cast(item, C.POINTER(C.c_char_p))[0]
                return (data or b"").decode("utf8").strip()
            finally:
                self.free_result(item)
        finally:
            self.free_stream(stream)

    def close(self):
        if self.handle:
            self.free(self.handle)
            self.handle = None
