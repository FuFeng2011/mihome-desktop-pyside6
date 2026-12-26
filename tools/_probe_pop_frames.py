# -*- coding: utf-8 -*-
"""探针：复现「返回时弹出的小东西」。

离屏跑主窗口 → 打开 d170（廊灯）→ go_back 返回。
动画期间每隔 40ms：
  1. grab 一帧存 PNG；
  2. 枚举主窗口内所有可见 widget，映射到窗口坐标，
     打印与可疑区域（x158-460, y140-260）相交的控件类名 + 几何。
只用于定位，不参与打包。
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QTimer                       # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget        # noqa: E402

import main as M                                        # noqa: E402
from app.pages.device_base import open_device_page      # noqa: E402

OUT = os.path.join(os.environ.get("TEMP", "/tmp"), "mihome_pop2")
os.makedirs(OUT, exist_ok=True)

app = QApplication.instance() or QApplication(sys.argv)
win = M.MainWindow()
win.resize(1280, 850)
win.show()

ROI = (150, 470, 130, 270)   # x0, x1, y0, y1 关注区域

_frame = [0]


def dump_widgets(tag):
    lines = []
    for w in win.findChildren(QWidget):
        try:
            if w is win or not w.isVisible():
                continue
            pos = w.mapTo(win, w.rect().topLeft())
            x, y = pos.x(), pos.y()
            x2, x1, y2, y1 = ROI
            if x + w.width() < x1 or x > x2 or y + w.height() < y1 or y > y2:
                continue
            if w.width() < 2 or w.height() < 2:
                continue
            eff = w.graphicsEffect()
            lines.append(f"  {type(w).__name__:<22} geo=({x},{y} "
                         f"{w.width()}x{w.height()}) "
                         f"obj={w.objectName()!r} "
                         f"opacity_eff={'Y' if eff else '-'} "
                         f"eff_op={getattr(eff, 'opacity', None) if eff else ''}")
        except RuntimeError:
            continue
    print(f"[{tag}] widgets in ROI ({len(lines)}):", flush=True)
    for ln in lines:
        print(ln, flush=True)


def grab(tag):
    _frame[0] += 1
    pix = win.grab()
    path = os.path.join(OUT, f"f{_frame[0]:03d}_{tag}.png")
    pix.save(path)
    print(f"[grab] {path}", flush=True)


def tick():
    grab("t")
    dump_widgets("tick")


def step_open():
    print("== open device page d170 ==", flush=True)
    open_device_page(win, "d170")


def step_back():
    print("== go_back ==", flush=True)
    dump_widgets("before_pop")
    win.go_back()
    # 动画期间 40ms 采样
    for i in range(12):
        QTimer.singleShot(40 * (i + 1), tick)
    QTimer.singleShot(600, finish)


def finish():
    dump_widgets("after")
    grab("final")
    print("DONE", flush=True)
    app.quit()


QTimer.singleShot(800, step_open)
QTimer.singleShot(2200, step_back)
app.exec()
