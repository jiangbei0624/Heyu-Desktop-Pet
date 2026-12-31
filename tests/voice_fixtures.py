"""Offline test input. synthesize sample00..39 with tests/sample_speech.ps1."""

import wave
from pathlib import Path

from voice_asr import RATE
from voice_session import BLOCK

base = Path(__file__).resolve().parents[1]
fixtures = base / "qa" / "speech318" / "phrases"


class Sample:
    def __init__(self, index, delay=0.0):
        self.index = index
        self.delay = delay
        self.i = 0

    def __enter__(self):
        if self.index < 0:
            self.pcm = bytes(8 * RATE * 2)
        else:
            path = fixtures / f"sample{self.index:02d}.wav"
            with wave.open(str(path), "rb") as w:
                assert (w.getframerate(), w.getsampwidth(), w.getnchannels()) == (RATE, 2, 1)
                self.pcm = bytes(6 * BLOCK) + w.readframes(w.getnframes()) + bytes(4 * RATE)
        return self

    def __exit__(self, *args):
        self.pcm = b""

    def read(self, stop, cancel):
        if self.delay and cancel.wait(self.delay):
            return None
        if stop.is_set() or cancel.is_set():
            return None
        out = self.pcm[self.i : self.i + BLOCK]
        self.i += BLOCK
        return out.ljust(BLOCK, b"\0") if out else None
