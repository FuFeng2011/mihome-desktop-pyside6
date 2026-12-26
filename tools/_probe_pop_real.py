# -*- coding: utf-8 -*-
"""真实窗口 pop 抓帧探针。

目的：判定「返回时弹出的小东西」是 Qt 主窗口内的控件，还是外部浮窗
（输入法候选窗 / 系统 tooltip / 拖拽鬼影）。

做法：不设 QT_QPA_PLATFORM=offscreen，起真实可见窗口。pop 动画期间
每一帧同时抓两份并对齐：
  qt_fNNN.png  = win.grab()            —— 只有本程序 Qt 窗口的内容
  scr_fNNN.png = ImageGrab(窗口屏幕矩形) —— 屏幕上该区域的一切（含别的程序浮窗）
若浮层只出现在 scr 而不在 qt，则是外部窗口；两者都有则是本程序控件。
"""
import os
import sys

os.environ.setdefault(
    "MIHOME_DATA_DIR",
    os.path.join(os.path.expanduser("~"), ".mihome_desktop"),
)
# 刻意不设 QT_QPA_PLATFORM=offscreen

sys.path.insert(0, r"D:\米家桌面版")

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer, QPoint
from PIL import ImageGrab

import main as M
from app.cloud.bridge import CloudBridge


def fake_init_cloud(self):
    """只挂本地数据，不 restore、不 start、绝不连网。"""
    self.bridge = CloudBridge(self)
    self.cloud_ok = True
    self.store.control_hook = None


M.MainWindow._init_cloud = fake_init_cloud

app = QApplication.instance() or QApplication(sys.argv)
win = M.MainWindow()
win.resize(1280, 850)
win.move(80, 40)
win.show()
QApplication.processEvents()

OUT = os.path.join(os.environ["TEMP"], "mihome_pop_real")
os.makedirs(OUT, exist_ok=True)
LOG = open(os.path.join(OUT, "log.txt"), "w", encoding="utf-8")


def L(*a):
    print(*a, file=LOG, flush=True)


L("devices", len(win.store.devices))
d = win.store.device("d170")
L("d170", None if d is None else repr(vars(d))[:200])

# 先用真实 grab 存一帧基线，确认真实窗口下 grab 能合成子控件
pm = win.grab()
pm.save(os.path.join(OUT, "qt_base.png"))
L("base saved", pm.width(), pm.height())

g = win.mapToGlobal(QPoint(0, 0))
L("global origin", g.x(), g.y(), "size", win.width(), win.height())
BBOX = (g.x(), g.y(), g.x() + win.width(), g.y() + win.height())
ImageGrab.grab(bbox=BBOX).save(os.path.join(OUT, "scr_base.png"))

frames = [0]
N = 20


def tick():
    i = frames[0]
    frames[0] += 1
    try:
        win.grab().save(os.path.join(OUT, f"qt_f{i:03d}.png"))
    except Exception as e:
        L("qt grab err", i, repr(e))
    try:
        ImageGrab.grab(bbox=BBOX).save(os.path.join(OUT, f"scr_f{i:03d}.png"))
    except Exception as e:
        L("scr grab err", i, repr(e))
    if i + 1 < N:
        QTimer.singleShot(25, tick)
    else:
        L("DONE frames", frames[0])
        app.quit()


def start_pop():
    L("--- go_back ---")
    win.go_back()
    QTimer.singleShot(0, tick)


win.push_device("d170")
QTimer.singleShot(1400, start_pop)
QTimer.singleShot(6000, app.quit)
app.exec()
L("EXIT")
LOG.close()
