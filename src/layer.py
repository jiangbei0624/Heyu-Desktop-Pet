"""Win32 per-pixel-alpha desktop overlay. Use from the Tk thread only."""

import ctypes as c
from collections import deque
from ctypes import wintypes as w
from time import perf_counter as clock

_user = c.WinDLL("user32", use_last_error=True)
_gdi = c.WinDLL("gdi32", use_last_error=True)
_kernel = c.WinDLL("kernel32", use_last_error=True)
_Proc = c.WINFUNCTYPE(c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class _Class(c.Structure):
    _fields_ = [
        ("style", w.UINT),
        ("proc", _Proc),
        ("clsExtra", c.c_int),
        ("wndExtra", c.c_int),
        ("instance", w.HINSTANCE),
        ("icon", w.HICON),
        ("cursor", w.HANDLE),
        ("background", w.HBRUSH),
        ("menu", w.LPCWSTR),
        ("name", w.LPCWSTR),
    ]


class _Monitor(c.Structure):
    _fields_ = [("size", w.DWORD), ("bounds", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]


class _BitmapHeader(c.Structure):
    _fields_ = [
        ("size", w.DWORD),
        ("width", w.LONG),
        ("height", w.LONG),
        ("planes", w.WORD),
        ("depth", w.WORD),
        ("compression", w.DWORD),
        ("bytes", w.DWORD),
        ("xPpm", w.LONG),
        ("yPpm", w.LONG),
        ("used", w.DWORD),
        ("important", w.DWORD),
    ]


class _Blend(c.Structure):
    _fields_ = [(key, c.c_ubyte) for key in ("op", "flags", "opacity", "format")]


def _declare(lib, name, result, *args):
    f = getattr(lib, name)
    f.argtypes, f.restype = args, result
    return f


_module = _declare(_kernel, "GetModuleHandleW", w.HMODULE, w.LPCWSTR)(None)
_register = _declare(_user, "RegisterClassW", w.ATOM, c.POINTER(_Class))
_cursor = _declare(_user, "LoadCursorW", w.HANDLE, w.HINSTANCE, w.LPVOID)
_create = _declare(
    _user,
    "CreateWindowExW",
    w.HWND,
    w.DWORD,
    w.LPCWSTR,
    w.LPCWSTR,
    w.DWORD,
    w.INT,
    w.INT,
    w.INT,
    w.INT,
    w.HWND,
    w.HMENU,
    w.HINSTANCE,
    w.LPVOID,
)
_destroy = _declare(_user, "DestroyWindow", w.BOOL, w.HWND)
_default = _declare(_user, "DefWindowProcW", c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
_show = _declare(_user, "ShowWindow", w.BOOL, w.HWND, w.INT)
_position = _declare(
    _user, "SetWindowPos", w.BOOL, w.HWND, w.HWND, w.INT, w.INT, w.INT, w.INT, w.UINT
)
_update = _declare(
    _user,
    "UpdateLayeredWindow",
    w.BOOL,
    w.HWND,
    w.HDC,
    w.LPPOINT,
    w.LPSIZE,
    w.HDC,
    w.LPPOINT,
    w.COLORREF,
    c.POINTER(_Blend),
    w.DWORD,
)
_capture = _declare(_user, "SetCapture", w.HWND, w.HWND)
_get_capture = _declare(_user, "GetCapture", w.HWND)
_release = _declare(_user, "ReleaseCapture", w.BOOL)
_to_screen = _declare(_user, "ClientToScreen", w.BOOL, w.HWND, w.LPPOINT)
_mouse = _declare(_user, "GetCursorPos", w.BOOL, w.LPPOINT)
_button_state = _declare(_user, "GetAsyncKeyState", w.SHORT, w.INT)
_metric = _declare(_user, "GetSystemMetrics", w.INT, w.INT)
_nearest = _declare(_user, "MonitorFromPoint", w.HMONITOR, w.POINT, w.DWORD)
_monitor = _declare(_user, "GetMonitorInfoW", w.BOOL, w.HMONITOR, c.POINTER(_Monitor))
_new_dc = _declare(_gdi, "CreateCompatibleDC", w.HDC, w.HDC)
_delete_dc = _declare(_gdi, "DeleteDC", w.BOOL, w.HDC)
_dib = _declare(
    _gdi,
    "CreateDIBSection",
    w.HBITMAP,
    w.HDC,
    c.POINTER(_BitmapHeader),
    w.UINT,
    c.POINTER(w.LPVOID),
    w.HANDLE,
    w.DWORD,
)
_select = _declare(_gdi, "SelectObject", w.HGDIOBJ, w.HDC, w.HGDIOBJ)
_delete = _declare(_gdi, "DeleteObject", w.BOOL, w.HGDIOBJ)

_windows = {}
_class_name = "HeyuSnowCourt.V31.Layer.45289f2a"
_find = _declare(_user, "FindWindowW", w.HWND, w.LPCWSTR, w.LPCWSTR)
_post = _declare(_user, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
_RECALL = 0x8000 + 0x442


def recall(title):
    hwnd = _find(_class_name, title)
    return bool(hwnd and _post(hwnd, _RECALL, 0, 0))


_class_atom = None
_blend = _Blend(0, 0, 255, 1)  # AC_SRC_OVER and AC_SRC_ALPHA
_origin = w.POINT(0, 0)


def _check(result):
    if not result:
        raise c.WinError(c.get_last_error())
    return result


@_Proc
def _dispatch(hwnd, msg, wp, lp):
    # Never enter Tcl or application code from a Win32 callback. Mouse events
    # are translated immediately, before the next frame moves the window.
    obj = _windows.get(hwnd)
    if obj is not None:
        if msg == _RECALL:
            obj._enqueue("recall", w.POINT())
            return 0
        if msg == 0x007E or (msg == 0x001A and wp == 0x002F):
            obj._enqueue("display", w.POINT())
        if msg == 0x0010:  # WM_CLOSE
            point = w.POINT()
            _mouse(c.byref(point))
            obj._enqueue("close", point)
            return 0
        if msg == 0x0215 and obj._down:  # WM_CAPTURECHANGED
            obj._down = False
            point = w.POINT()
            _mouse(c.byref(point))
            obj._enqueue("release", point)
            return 0
        if msg in (0x0200, 0x0201, 0x0202, 0x0205, 0x020A):
            if msg == 0x0200 and not obj._down:
                return 0
            pt = w.POINT(c.c_short(lp).value, c.c_short(lp >> 16).value)
            if msg == 0x020A:  # WM_MOUSEWHEEL already carries screen coords
                obj._enqueue("wheel", pt, c.c_short(wp >> 16).value)
                return 0
            _to_screen(hwnd, c.byref(pt))
            if msg == 0x0201:
                obj._down = True
                button = 2 if _metric(23) else 1  # SM_SWAPBUTTON
                obj._button = button if _button_state(button) < 0 else None
                _capture(hwnd)
                obj._enqueue("press", pt)
            elif msg == 0x0202 and obj._down:
                obj._down = False
                if _get_capture() == hwnd:
                    _release()
                obj._enqueue("release", pt)
            elif msg == 0x0200:
                obj._enqueue("move", pt)
            elif msg == 0x0205:
                obj._enqueue("menu", pt)
            return 0
    return _default(hwnd, msg, wp, lp)


class Layer:
    """A non-activating layered popup owned by a withdrawn Tk root."""

    def __init__(self, root, title, callback):
        global _class_atom
        if not _class_atom:
            cls = _Class(
                proc=_dispatch, instance=_module, name=_class_name, cursor=_cursor(None, 32512)
            )  # IDC_ARROW
            _class_atom = _check(_register(c.byref(cls)))
        self.root, self.callback = root, callback
        self._events = deque()
        self._times = deque()
        self.event_time = 0.0
        self._down = self._visible = False
        self._size = self._bmp = self._dc = self._timer = self._binding = None
        self._bits = w.LPVOID()
        # WS_EX_LAYERED | TOOLWINDOW | TOPMOST | NOACTIVATE, WS_POPUP
        # No WS_EX_TRANSPARENT: only zero-alpha pixels pass through.
        self.handle = _check(
            _create(
                0x08080088, _class_name, title, 0x80000000, 0, 0, 1, 1, None, None, _module, None
            )
        )
        _windows[self.handle] = self
        try:
            self._dc = _check(_new_dc(None))
            self._binding = root.bind("<Destroy>", self._root_destroyed, add="+")
            self._timer = root.after(10, self._drain)
        except Exception:
            self.close()
            raise

    def _root_destroyed(self, event):
        if event.widget is self.root:
            self.close()

    def _enqueue(self, kind, point, delta=0):
        if kind in ("press", "move"):
            self._last = (point.x, point.y)
        if kind == "move" and self._events and self._events[-1][0] == "move":
            self._events.pop()
            self._times.pop()
        self._times.append(clock())
        self._events.append((kind, point.x, point.y, delta))

    def _check_drag(self):
        # NOACTIVATE windows can lose mouse messages outside their bounds.
        # Only sample a physical primary-button drag started on this window.
        if not (self._down and self._button):
            return
        pt = w.POINT(*self._last)
        if _mouse(c.byref(pt)) and (pt.x, pt.y) != self._last:
            self._enqueue("move", pt)
        if _button_state(self._button) >= 0:
            self._down = False
            if _get_capture() == self.handle:
                _release()
            self._enqueue("release", pt)

    def _drain(self):
        self._timer = None
        try:
            self._check_drag()
            while self.handle and self._events:
                self.event_time = self._times.popleft()
                self.callback(*self._events.popleft())
        finally:
            if self.handle:
                self._timer = self.root.after(8 if self._down else 14, self._drain)

    @staticmethod
    def workarea(x, y):
        monitor = _check(_nearest(w.POINT(int(x), int(y)), 2))
        info = _Monitor(c.sizeof(_Monitor))
        _check(_monitor(monitor, c.byref(info)))
        r = info.work
        return r.left, r.top, r.right, r.bottom

    def _resize(self, width, height):
        # A negative height gives a top-down, 32-bit, tightly packed DIB.
        header = _BitmapHeader(c.sizeof(_BitmapHeader), width, -height, 1, 32)
        bits = w.LPVOID()
        bmp = _check(_dib(self._dc, c.byref(header), 0, c.byref(bits), None, 0))
        if not _select(self._dc, bmp):
            error = c.WinError(c.get_last_error())
            _delete(bmp)
            raise error
        if self._bmp:
            _delete(self._bmp)
        self._bmp, self._bits, self._size = bmp, bits, (width, height)

    def show(self, pixels, width, height, x, y):
        if not self.handle:
            return
        if (width, height) != self._size:
            self._resize(width, height)
        if len(pixels) != width * height * 4:
            raise ValueError("BGRA 长度错误")
        c.memmove(self._bits, pixels, len(pixels))
        pos, size = w.POINT(int(x), int(y)), w.SIZE(width, height)
        _check(
            _update(
                self.handle,
                None,
                c.byref(pos),
                c.byref(size),
                self._dc,
                c.byref(_origin),
                0,
                c.byref(_blend),
                2,
            )
        )  # ULW_ALPHA
        if not self._visible:
            _show(self.handle, 4)  # SW_SHOWNOACTIVATE
            self._visible = True

    def hide(self):
        if self.handle and self._visible:
            _show(self.handle, 0)
            self._visible = False

    def move(self, x, y):
        if self.handle:
            _check(_position(self.handle, None, int(x), int(y), 0, 0, 0x0015))

    def close(self):
        hwnd, self.handle = self.handle, 0
        if not hwnd:
            return
        _windows.pop(hwnd, None)
        self._events.clear()
        self._times.clear()
        if _get_capture() == hwnd:
            _release()
        _destroy(hwnd)
        if self._dc:
            _delete_dc(self._dc)
        if self._bmp:
            _delete(self._bmp)
        if self._timer:
            self.root.after_cancel(self._timer)
        if self._binding:
            self.root.unbind("<Destroy>", self._binding)
