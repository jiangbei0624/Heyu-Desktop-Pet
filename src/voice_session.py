"""One microphone owner and an independent ASR worker. No Tk, files, or network."""

import queue
import threading
from dataclasses import dataclass, field
from time import monotonic, time

from voice_asr import RATE, Recognizer, SpeechGate, VoiceError
from win_microphone import BLOCK, Microphone

WAIT_SPEECH = 7
MAX_CAPTURE = 20
UNLOAD_AFTER = 120


@dataclass
class Session:
    finished: threading.Event = field(default_factory=threading.Event)
    cancelled: threading.Event = field(default_factory=threading.Event)
    events: queue.SimpleQueue = field(default_factory=queue.SimpleQueue)
    level: float = 0.0
    heard: bool = False
    seconds: float = 0.0
    cut: bool = False
    ended: float = 0.0

    def cancel(self):
        self.cancelled.set()
        self.finished.set()

    def post(self, kind, text=""):
        if not self.cancelled.is_set():
            self.events.put((kind, text))


def capture(session, source=Microphone, detector=SpeechGate):
    """Stop on actual speech + a pause, second tap, cancel, or timeout."""
    data = bytearray()
    first = None
    complete = False
    with detector() as gate:
        if session.cancelled.is_set() or session.finished.is_set():
            return None
        with source() as mic:
            start = monotonic()
            session.post("listening")
            while not session.finished.is_set() and not session.cancelled.is_set():
                chunk = mic.read(session.finished, session.cancelled)
                if chunk is None:
                    break
                data.extend(chunk)
                session.seconds = max(len(data) / (2 * RATE), monotonic() - start)
                speech, complete, session.level = gate.push(chunk)
                if first is None and (speech or complete):
                    first = max(0, len(data) - BLOCK * 25)
                    session.heard = True
                if complete:
                    break
                if first is None and session.seconds >= WAIT_SPEECH:
                    break
                if session.seconds >= MAX_CAPTURE:
                    session.cut = True
                    break
    session.ended = time()
    if session.cancelled.is_set():
        return None
    if first is None or len(data) < 8 * BLOCK:
        raise VoiceError("没听到完整的话，确认麦克风后再试吧。")
    # Keep a safety margin on both ends. The last second is the detector's pause.
    end = len(data) - int(0.78 * 2 * RATE) if complete else len(data)
    return data[first : max(end, first + 8 * BLOCK)]


class VoiceWorker:
    def __init__(self, source=Microphone, recognizer=Recognizer, detector=SpeechGate):
        self.source = source
        self.recognizer = recognizer
        self.detector = detector
        self.task = queue.Queue()
        self.thread = None
        self.current = None
        self.closing = False

    def start(self):
        if self.closing:
            raise VoiceError("桌宠正在退出。")
        if self.current:
            self.current.cancel()
        if not self.thread or not self.thread.is_alive():
            self.thread = threading.Thread(target=self._run, name="HeyuVoice", daemon=True)
            self.thread.start()
        self.current = Session()
        self.task.put(self.current)
        return self.current

    def _run(self):
        model = None
        try:
            while True:
                try:
                    s = self.task.get(timeout=UNLOAD_AFTER if model else None)
                except queue.Empty:
                    if model:
                        model.close()
                    model = None
                    continue
                if s is None:
                    return
                if s.cancelled.is_set():
                    continue
                audio = None
                try:
                    audio = capture(s, self.source, self.detector)
                    if audio is None:
                        s.post("error", "没有录到语音，请再试一次。")
                        continue
                    s.post("decoding")
                    if model is None:
                        model = self.recognizer()
                    if not s.cancelled.is_set():
                        result = model.transcribe(audio)
                        if result:
                            s.post("result", result)
                        else:
                            s.post("error", "没听清，请靠近麦克风再说一次。")
                except VoiceError as exc:
                    s.post("error", str(exc))
                except Exception:
                    s.post("error", "本地语音识别失败，请再试一次。")
                finally:
                    if audio is not None:
                        audio.clear()
                    audio = None
                    result = None
                    s.level = 0
        finally:
            if model is not None:
                model.close()

    def close(self):
        self.closing = True
        if self.current:
            self.current.cancel()
        self.task.put(None)
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=3.0)
