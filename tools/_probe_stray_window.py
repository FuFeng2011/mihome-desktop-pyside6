# -*- coding: utf-8 -*-
"""探针：进入设备页再返回，看有没有残留的顶层窗口（可疑的「小东西」）。

只用于定位，不参与打包。
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QTimer                       # noqa: E402
from PySide6.QtWidgets import QApplication              # noqa: E402

import main as M                                        # noqa: E402
from app.pages.device_base import open_device_page      # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
win = M.MainWindow()
win.resize(1280, 800)
win.show()

seen = {}
_samples = [0]


def scan(tag):
    for w in app.topLevelWidgets():
        if w is win or w is None:
            continue
        if not w.isVisible():
            continue
        key = id(w)
        if key in seen:
            continue
        seen[key] = True
        print(f"[{tag}] STRAY {type(w).__name__} "
              f"name={w.objectName()!r} geo={w.geometry().getRect()} "
              f"flags={int(w.windowFlags())} parent={type(w.parent()).__name__}", flush=True)


def tick():
    _samples[0] += 1
    scan(f"t{_samples[0]}")
    if _samples[0] > 400:
        timer.stop()
        print("DONE samples", _samples[0], flush=True)
        app.quit()


timer = QTimer()
timer.setInterval(10)
timer.timeout.connect(tick)


def step_open():
    print("== open device page d170 ==", flush=True)
    open_device_page(win, "d170")


def step_back():
    print("== go_back ==", flush=True)
    win.go_back()


def step_start():
    scan("boot")
    timer.start()
    QTimer.singleShot(1200, step_open)
    QTimer.singleShot(3600, step_back)


QTimer.singleShot(600, step_start)
app.exec()
