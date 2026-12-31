"""Bounded, on-demand capture from the default Windows input. PCM stays in RAM."""

import ctypes as C
from ctypes import wintypes as W
from time import monotonic

from voice_asr import RATE, VoiceError

FRAMES = 512
BLOCK = FRAMES * 2
MAPPER = 0xFFFFFFFF
DONE = 0x1
QUERY = 0x1


class WaveFormat(C.Structure):
    _pack_ = 1
    _fields_ = [
        ("format", W.WORD),
        ("channels", W.WORD),
        ("rate", W.DWORD),
        ("bytes_sec", W.DWORD),
        ("block_align", W.WORD),
        ("bits", W.WORD),
        ("extra", W.WORD),
    ]


class Header(C.Structure):
    _fields_ = [
        ("data", C.c_void_p),
        ("size", W.DWORD),
        ("used", W.DWORD),
        ("user", C.c_size_t),
        ("flags", W.DWORD),
        ("loops", W.DWORD),
        ("next", C.c_void_p),
        ("reserved", C.c_size_t),
    ]


_FORMAT = WaveFormat(1, 1, RATE, RATE * 2, 2, 16, 0)


def audio_api():
    dll = C.WinDLL("winmm.dll")
    h, u = W.HANDLE, W.UINT
    dll.waveInOpen.argtypes = [
        C.POINTER(h),
        u,
        C.POINTER(WaveFormat),
        C.c_size_t,
        C.c_size_t,
        W.DWORD,
    ]
    dll.waveInGetNumDevs.argtypes = []
    for func in [dll.waveInStart, dll.waveInReset, dll.waveInClose]:
        func.argtypes = [h]
    for func in [dll.waveInPrepareHeader, dll.waveInUnprepareHeader, dll.waveInAddBuffer]:
        func.argtypes = [h, C.POINTER(Header), u]
    return dll


def query_format():
    """WAVE_FORMAT_QUERY only checks device capabilities. It never opens the mic."""
    api = audio_api()
    return api.waveInGetNumDevs(), api.waveInOpen(None, MAPPER, C.byref(_FORMAT), 0, 0, QUERY)


class Microphone:
    def __init__(self):
        self.api = audio_api()
        self.handle = W.HANDLE()
        self.buffers = []
        self.cursor = 0

    def __enter__(self):
        a = self.api
        if a.waveInGetNumDevs() <= 0:
            raise VoiceError("没有找到麦克风，请连接后再试。")
        error = a.waveInOpen(C.byref(self.handle), MAPPER, C.byref(_FORMAT), 0, 0, 0)
        if error:
            if error == 4:
                raise VoiceError("麦克风正被占用，稍后再试。")
            raise VoiceError("无法打开默认麦克风，请检查 Windows 麦克风权限。")
        try:
            for _ in range(12):
                buf = C.create_string_buffer(BLOCK)
                header = Header(C.addressof(buf), BLOCK)
                if a.waveInPrepareHeader(self.handle, C.byref(header), C.sizeof(header)):
                    raise VoiceError("麦克风无法准备录音，请重新选择系统输入设备。")
                self.buffers.append((header, buf))
                self.add(header)
            if a.waveInStart(self.handle):
                raise VoiceError("无法开始录音，请检查麦克风权限。")
        except BaseException:
            self.close()
            raise
        return self

    def add(self, header):
        header.used = 0
        if self.api.waveInAddBuffer(self.handle, C.byref(header), C.sizeof(header)):
            raise VoiceError("输入设备已断开，请重新连接麦克风。")

    def read(self, stop, cancel):
        header, buf = self.buffers[self.cursor]
        timeout = monotonic() + 2.0
        while not header.flags & DONE:
            if stop.is_set() or cancel.wait(0.006):
                return None
            if monotonic() > timeout:
                raise VoiceError("没有收到麦克风信号，请检查系统输入设备。")
        if not 0 < header.used <= BLOCK or header.used % 2:
            raise VoiceError("麦克风信号中断，请再试一次。")
        chunk = buf.raw[: header.used].ljust(BLOCK, b"\0")
        self.add(header)
        self.cursor = (self.cursor + 1) % len(self.buffers)
        return chunk

    def close(self):
        if self.handle.value:
            a = self.api
            a.waveInReset(self.handle)
            for header, buf in self.buffers:
                a.waveInUnprepareHeader(self.handle, C.byref(header), C.sizeof(header))
                C.memset(C.addressof(buf), 0, BLOCK)
            a.waveInClose(self.handle)
            self.handle = W.HANDLE()
            self.buffers.clear()

    def __exit__(self, *args):
        self.close()
