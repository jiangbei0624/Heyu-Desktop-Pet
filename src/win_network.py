"""Small WinHTTP client for the two public Open-Meteo endpoints only.

TLS verification stays with Windows. Process proxy settings take precedence
when provided, otherwise use Windows' automatic/current-user proxy selection.
Never copy proxy settings to disk or modify the computer's network settings.
"""

import ctypes as c
from contextlib import ExitStack
from ctypes import wintypes as wt
from functools import lru_cache
from urllib.parse import urlsplit
from urllib.request import getproxies_environment, proxy_bypass_environment

FORECAST = "https://api.open-meteo.com/v1/forecast"
GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"
SECURE = 0x00800000
DISABLE_FEATURE = 63
DISABLE_COOKIES_AND_REDIRECTS = 0x03
STATUS_AS_NUMBER = 19 | 0x20000000
DIRECT, NAMED, AUTOMATIC = 1, 3, 4
SECURE_ERRORS = {12037, 12038, 12045, 12057, 12157, 12169, 12170, 12175, 12188}


def route(host):
    proxies = getproxies_environment()
    if proxy_bypass_environment(host, proxies):
        return DIRECT, None
    proxy = proxies.get("https") or proxies.get("all")
    if proxy:
        p = urlsplit(proxy if "://" in proxy else "http://" + proxy)
        if p.scheme == "http" and p.hostname and not p.username and not p.password:
            name = "[" + p.hostname + "]" if ":" in p.hostname else p.hostname
            return NAMED, name + ":" + str(p.port or 80)
    return AUTOMATIC, None


@lru_cache(maxsize=1)
def api():
    http = c.WinDLL("winhttp.dll", use_last_error=True)
    h, s, d, b, p = wt.HANDLE, wt.LPCWSTR, wt.DWORD, wt.BOOL, c.c_void_p

    def sig(name, result, *args):
        f = getattr(http, "WinHttp" + name)
        f.restype = result
        f.argtypes = args

    sig("Open", h, s, d, s, s, d)
    sig("SetTimeouts", b, h, c.c_int, c.c_int, c.c_int, c.c_int)
    sig("Connect", h, h, s, wt.WORD, d)
    sig("OpenRequest", h, h, s, s, s, s, c.POINTER(s), d)
    sig("SetOption", b, h, d, p, d)
    sig("SendRequest", b, h, s, d, p, d, d, c.c_size_t)
    sig("ReceiveResponse", b, h, p)
    sig("QueryHeaders", b, h, d, s, p, c.POINTER(d), c.POINTER(d))
    sig("ReadData", b, h, p, d, c.POINTER(d))
    sig("CloseHandle", b, h)
    return http


def get(endpoint, encoded, limit):
    """Return HTTP status and bounded bytes. Never accept caller-provided hosts."""
    if (
        endpoint not in (FORECAST, GEOCODE)
        or not encoded.isascii()
        or any(ch in encoded for ch in "\r\n#")
    ):
        raise ValueError
    parsed = urlsplit(endpoint)
    mode, proxy = route(parsed.hostname)
    win = api()

    def ok(value):
        if not value:
            code = c.get_last_error()
            if code == 12002:
                raise TimeoutError("Weather request timeout")
            if code in SECURE_ERRORS:
                raise ConnectionAbortedError("HTTPS certificate or connection error")
            raise c.WinError(code)
        return value

    with ExitStack() as owns:

        def handle(h):
            h = ok(h)
            owns.callback(win.WinHttpCloseHandle, h)
            return h

        session = handle(win.WinHttpOpen("HeyuSnowCourt/3.1.10", mode, proxy, None, 0))
        ok(win.WinHttpSetTimeouts(session, 4500, 5000, 5000, 7000))
        connection = handle(win.WinHttpConnect(session, parsed.hostname, 443, 0))
        req = handle(
            win.WinHttpOpenRequest(
                connection, "GET", parsed.path + "?" + encoded, None, None, None, SECURE
            )
        )
        off = wt.DWORD(DISABLE_COOKIES_AND_REDIRECTS)
        ok(win.WinHttpSetOption(req, DISABLE_FEATURE, c.byref(off), c.sizeof(off)))
        headers = "Accept: application/json\r\nAccept-Encoding: identity\r\n"
        ok(win.WinHttpSendRequest(req, headers, len(headers), None, 0, 0, 0))
        ok(win.WinHttpReceiveResponse(req, None))
        status = wt.DWORD()
        count = wt.DWORD(c.sizeof(status))
        ok(
            win.WinHttpQueryHeaders(
                req, STATUS_AS_NUMBER, None, c.byref(status), c.byref(count), None
            )
        )
        if status.value != 200:
            return status.value, b""
        buf = c.create_string_buffer(16384)
        result = bytearray()
        while len(result) <= limit:
            ok(
                win.WinHttpReadData(
                    req, buf, min(len(buf), limit - len(result) + 1), c.byref(count)
                )
            )
            if not count.value:
                break
            result.extend(buf.raw[: count.value])
        return status.value, bytes(result)
