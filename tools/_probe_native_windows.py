# -*- coding: utf-8 -*-
"""探针：进入设备页再返回，枚举本进程所有可见原生顶层窗口。

与 _probe_stray_window 的区别：走真实窗口（非 offscreen）+ Win32 EnumWindows，
能抓到 Qt 侧看不见的原生窗口。只用于定位，不参与打包。
"""
import ctypes
import os
import sys
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QTimer                       # noqa: E402
from PySide6.QtWidgets import QApplication              # noqa: E402

import main as M                                        # noqa: E402
from app.pages.device_base import open_device_page      # noqa: E402

u = ctypes.windll.user32
u.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
u.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)

seen = {}


def classname(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    u.GetClassNameW(hwnd, buf, 256)
    return buf.value


def title(hwnd):
    buf = ctypes.create_unicode_buffer(512)
    u.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def scan(tag):
    pid = os.getpid()
    own = int(win.winId()) if win and win.winId() else 0
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        wpid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
        if wpid.value != pid:
            return True
        if not u.IsWindowVisible(hwnd):
            return True
        r = wintypes.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r))
        found.append((hwnd, classname(hwnd), title(hwnd),
                      (r.left, r.top, r.right - r.left, r.bottom - r.top),
                      hwnd == own))
        return True

    u.EnumWindows(cb, 0)
    for hwnd, cls, ttl, rect, is_main in found:
        key = (hwnd, rect)
        if key in seen:
            continue
        seen[key] = True
        mark = "MAIN " if is_main else "STRAY"
        print(f"[{tag}] {mark} cls={cls!r} title={ttl!r} rect={rect}", flush=True)


app = QApplication.instance() or QApplication(sys.argv)
win = M.MainWindow()
win.resize(1280, 800)
win.show()

views = [0]


def tick():
    views[0] += 1
    scan(f"t{views[0]}")
    if views[0] > 260:
        timer.stop()
        print("DONE", views[0], flush=True)
        app.quit()


timer = QTimer()
timer.setInterval(40)
timer.timeout.connect(tick)


def step_start():
    scan("boot")
    timer.start()
    QTimer.singleShot(1500, lambda: (print("== open d170 ==", flush=True),
                                     open_device_page(win, "d170")))
    QTimer.singleShot(4500, lambda: (print("== go_back ==", flush=True), win.go_back()))


QTimer.singleShot(800, step_start)
app.exec()
