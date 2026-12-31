"""A single configurable mouse-button shortcut. Never reads keyboard data.
A dedicated message loop keeps slow ASR and the GUI out of Windows input handling.
"""

import ctypes as C
import threading
from ctypes import wintypes as W
from time import monotonic

XDOWN, XUP = 0x020B, 0x020C
HOOK = 14
QUIT = 0x0012
HOOKPROC = C.WINFUNCTYPE(C.c_ssize_t, C.c_int, W.WPARAM, W.LPARAM)
u = C.WinDLL("user32", use_last_error=True)
k = C.WinDLL("kernel32", use_last_error=True)


def _bind(lib, name, result, *args):
    f = getattr(lib, name)
    f.argtypes = args
    f.restype = result
    return f


_install = _bind(u, "SetWindowsHookExW", W.HANDLE, C.c_int, HOOKPROC, W.HMODULE, W.DWORD)
_remove = _bind(u, "UnhookWindowsHookEx", W.BOOL, W.HANDLE)
_next = _bind(u, "CallNextHookEx", C.c_ssize_t, W.HANDLE, C.c_int, W.WPARAM, W.LPARAM)
_peek = _bind(u, "PeekMessageW", W.BOOL, C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT, W.UINT)
_get = _bind(u, "GetMessageW", W.BOOL, C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT)
_post = _bind(u, "PostThreadMessageW", W.BOOL, W.DWORD, W.UINT, W.WPARAM, W.LPARAM)
_tid = _bind(k, "GetCurrentThreadId", W.DWORD)
_module = _bind(k, "GetModuleHandleW", W.HMODULE, W.LPCWSTR)


class ButtonFilter:
    def __init__(self, number):
        if number not in (4, 5):
            raise ValueError(number)
        self.button = number - 3
        self.pending = threading.Event()
        self.pressed = False
        self.last = -1.0

    def handle(self, message, key, now):
        # No coordinates, scroll events or unselected button states are retained.
        if message not in (XDOWN, XUP) or key != self.button:
            return False
        if message == XDOWN:
            if (not self.pressed or now - self.last > 1.0) and now - self.last >= 0.22:
                self.last = now
                self.pending.set()
            self.pressed = True
        else:
            if not self.pressed:
                return False
            self.pressed = False
        return True


class SideKey:
    def __init__(self, number):
        self.number = number
        self.filter = ButtonFilter(number)
        self.ready = threading.Event()
        self.closed = False
        self.hook = self.tid = None
        self.thread = threading.Thread(target=self._pump, name="HeyuMouseButton", daemon=True)
        self.thread.start()
        if not self.ready.wait(0.9) or not self.hook:
            self.close()
            raise OSError("无法注册侧键")

    def take(self):
        if self.filter.pending.is_set():
            self.filter.pending.clear()
            return True
        return False

    def _pump(self):
        @HOOKPROC
        def callback(code, msg, lp):
            if code == 0 and msg in (XDOWN, XUP) and lp and not self.closed:
                # MSLLHOOKSTRUCT.mouseData immediately follows its POINT.
                button = W.DWORD.from_address(lp + C.sizeof(W.POINT)).value >> 16
                if self.filter.handle(msg, button, monotonic()):
                    return 1
            return _next(None, code, msg, lp)

        try:
            message = W.MSG()
            self.tid = _tid()
            _peek(C.byref(message), None, 0, 0, 0)
            self.hook = _install(HOOK, callback, _module(None), 0)
            self.ready.set()
            if not self.hook:
                return
            while not self.closed and _get(C.byref(message), None, 0, 0) > 0:
                pass
        finally:
            if self.hook:
                _remove(self.hook)
                self.hook = None
            self.ready.set()

    def close(self):
        self.closed = True
        if self.tid and self.thread.is_alive():
            _post(self.tid, QUIT, 0, 0)
            self.thread.join(0.75)
        self.filter.pending.clear()
