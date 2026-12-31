"""Optional Windows tray icon for a Tk application running on the GUI thread."""

import ctypes as C
from ctypes import wintypes as W
from time import monotonic


class _NotifyData(C.Structure):
    _fields_ = [
        ("cbSize", W.DWORD),
        ("hWnd", W.HWND),
        ("uID", W.UINT),
        ("uFlags", W.UINT),
        ("uCallbackMessage", W.UINT),
        ("hIcon", W.HICON),
        ("szTip", W.WCHAR * 128),
        ("dwState", W.DWORD),
        ("dwStateMask", W.DWORD),
        ("szInfo", W.WCHAR * 256),
        ("uVersion", W.UINT),
        ("szInfoTitle", W.WCHAR * 64),
        ("dwInfoFlags", W.DWORD),
        ("guidItem", W.DWORD * 4),
        ("hBalloonIcon", W.HICON),
    ]


_proc = C.WINFUNCTYPE(C.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM)


class _Class(C.Structure):
    _fields_ = [
        ("style", W.UINT),
        ("proc", _proc),
        ("class_extra", C.c_int),
        ("window_extra", C.c_int),
        ("instance", W.HINSTANCE),
        ("icon", W.HICON),
        ("cursor", W.HANDLE),
        ("brush", W.HBRUSH),
        ("menu", W.LPCWSTR),
        ("name", W.LPCWSTR),
    ]


def _bind(lib, name, result, *args):
    function = getattr(lib, name)
    function.restype, function.argtypes = result, args
    return function


_user = C.WinDLL("user32", use_last_error=True)
_module = _bind(C.WinDLL("kernel32"), "GetModuleHandleW", W.HMODULE, W.LPCWSTR)
_notify = _bind(C.WinDLL("shell32"), "Shell_NotifyIconW", W.BOOL, W.DWORD, C.POINTER(_NotifyData))
_register = _bind(_user, "RegisterClassW", W.ATOM, C.POINTER(_Class))
_unregister = _bind(_user, "UnregisterClassW", W.BOOL, W.LPCWSTR, W.HINSTANCE)
_create = _bind(
    _user,
    "CreateWindowExW",
    W.HWND,
    W.DWORD,
    W.LPCWSTR,
    W.LPCWSTR,
    W.DWORD,
    C.c_int,
    C.c_int,
    C.c_int,
    C.c_int,
    W.HWND,
    W.HMENU,
    W.HINSTANCE,
    W.LPVOID,
)
_destroy = _bind(_user, "DestroyWindow", W.BOOL, W.HWND)
_defproc = _bind(_user, "DefWindowProcW", C.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
_post = _bind(_user, "PostMessageW", W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
_broadcast = _bind(_user, "RegisterWindowMessageW", W.UINT, W.LPCWSTR)
_load = _bind(
    _user, "LoadImageW", W.HICON, W.HINSTANCE, W.LPCWSTR, W.UINT, C.c_int, C.c_int, W.UINT
)
_default_icon = _bind(_user, "LoadIconW", W.HICON, W.HINSTANCE, W.LPVOID)
_destroy_icon = _bind(_user, "DestroyIcon", W.BOOL, W.HICON)
_foreground = _bind(_user, "SetForegroundWindow", W.BOOL, W.HWND)
_position = _bind(_user, "GetCursorPos", W.BOOL, W.LPPOINT)
_metric = _bind(_user, "GetSystemMetrics", C.c_int, C.c_int)

_CLICK = 0x8000 + 93
_ADD, _MODIFY, _DELETE = 0, 1, 2


class Tray:
    """callback('show' or 'menu', x, y); call close() before destroying root."""

    def __init__(self, root, icon_path, tooltip, callback):
        self.root, self.callback = root, callback
        self.hwnd = self._timer = self._icon = self._pending = self._restore = None
        self._closed = self._registered = self._added = False
        self._restart = _broadcast("TaskbarCreated")
        self._instance = _module(None)
        self._name = f"Heyu.Tray.{id(self):x}"
        self._wndproc = _proc(self._handle)  # Keep the C callback alive.
        self._owned = bool(icon_path)
        try:
            if self._owned:
                self._icon = _load(None, str(icon_path), 1, _metric(49), _metric(50), 0x10)
            else:
                self._icon = _default_icon(None, 32512)
            if not self._icon or not self._restart:
                raise C.WinError(C.get_last_error())
            wc = _Class(proc=self._wndproc, instance=self._instance, name=self._name)
            self._registered = _register(C.byref(wc))
            if not self._registered:
                raise C.WinError(C.get_last_error())
            # Hidden top-level WS_POPUP. An HWND_MESSAGE cannot receive broadcasts.
            self.hwnd = _create(
                0x80, self._name, "", 0x80000000, 0, 0, 0, 0, None, None, self._instance, None
            )
            if not self.hwnd:
                raise C.WinError(C.get_last_error())
            tip = tooltip.encode("utf-16-le")[:254].decode("utf-16-le", "ignore")
            self._data = _NotifyData(
                cbSize=C.sizeof(_NotifyData),
                hWnd=self.hwnd,
                uID=1,
                uFlags=7,
                uCallbackMessage=_CLICK,
                hIcon=self._icon,
                szTip=tip,
            )
            self._added = _notify(_ADD, C.byref(self._data))
            if not self._added:
                raise OSError("Windows 未能添加托盘图标")
            self._timer = root.after(40, self._drain)
        except Exception:
            self.close()
            raise

    def _handle(self, hwnd, msg, wp, lp):
        # Never call Tcl/Tk from the Windows message handler.
        if msg == self._restart:
            self._restore = 0
            return 0
        if msg == _CLICK:
            if wp == 1 and lp in (0x202, 0x205):
                p = W.POINT()
                if _position(C.byref(p)):
                    self._pending = ("menu" if lp == 0x205 else "show", p.x, p.y)
            return 0
        return _defproc(hwnd, msg, wp, lp)

    def _drain(self):
        self._timer = None
        try:
            if self._restore is not None and monotonic() >= self._restore:
                ok = _notify(_ADD, C.byref(self._data)) or _notify(_MODIFY, C.byref(self._data))
                self._restore = None if ok else monotonic() + 2
            if self._pending:
                args, self._pending = self._pending, None
                if args[0] == "menu":
                    _foreground(self.hwnd)
                self.callback(*args)
                if args[0] == "menu" and not self._closed:
                    _post(self.hwnd, 0, 0, 0)  # Let the popup dismiss on loss of focus.
        finally:
            if not self._closed:
                self._timer = self.root.after(40, self._drain)

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self._timer is not None:
            self.root.after_cancel(self._timer)
        if self._added:
            _notify(_DELETE, C.byref(self._data))
        if self.hwnd:
            _destroy(self.hwnd)
            self.hwnd = None
        if self._registered:
            _unregister(self._name, self._instance)
        if self._owned and self._icon:
            _destroy_icon(self._icon)
        self._wndproc = None
