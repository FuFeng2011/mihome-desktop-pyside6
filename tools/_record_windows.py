# -*- coding: utf-8 -*-
"""记录屏上所有可见顶层窗口，用来抓「返回时弹出的那个小东西」。

只读、不碰米家进程。用法：
    python tools/_record_windows.py [秒数]
输出每出现一个新窗口就打印一行；窗口消失打印 GONE。
"""
import ctypes
import sys
import time
from ctypes import wintypes

u = ctypes.windll.user32
k = ctypes.windll.kernel32
u.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
u.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def cls_of(hwnd):
    b = ctypes.create_unicode_buffer(256)
    u.GetClassNameW(hwnd, b, 256)
    return b.value


def title_of(hwnd):
    b = ctypes.create_unicode_buffer(512)
    u.GetWindowTextW(hwnd, b, 512)
    return b.value


def exe_of(pid):
    h = k.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return "?"
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wintypes.DWORD(1024)
        if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return buf.value.rsplit("\\", 1)[-1]
        return "?"
    finally:
        k.CloseHandle(h)


def snapshot():
    out = {}
    pid = wintypes.DWORD()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if not u.IsWindowVisible(hwnd):
            return True
        r = wintypes.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r))
        w, h = r.right - r.left, r.bottom - r.top
        if w <= 0 or h <= 0 or w > 4000 or h > 4000:
            return True
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        out[int(hwnd)] = (pid.value, cls_of(hwnd), title_of(hwnd),
                          (r.left, r.top, w, h))
        return True

    u.EnumWindows(cb, 0)
    return out


def main():
    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else 180
    t0 = time.time()
    seen = snapshot()
    print(f"[{time.strftime('%H:%M:%S')}] baseline {len(seen)} windows", flush=True)
    while time.time() - t0 < seconds:
        cur = snapshot()
        for hwnd, info in cur.items():
            if hwnd not in seen:
                pid, cls, ttl, rect = info
                print(f"[{time.strftime('%H:%M:%S')}] NEW hwnd={hwnd} "
                      f"pid={pid} exe={exe_of(pid)} cls={cls!r} "
                      f"title={ttl!r} rect={rect}", flush=True)
        for hwnd in list(seen):
            if hwnd not in cur:
                pid, cls, ttl, rect = seen[hwnd]
                print(f"[{time.strftime('%H:%M:%S')}] GONE hwnd={hwnd} "
                      f"exe={exe_of(pid)} cls={cls!r} title={ttl!r} "
                      f"rect={rect}", flush=True)
        seen = cur
        time.sleep(0.12)
    print("EOF", flush=True)


if __name__ == "__main__":
    main()
