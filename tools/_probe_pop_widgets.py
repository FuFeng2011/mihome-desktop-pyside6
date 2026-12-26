# -*- coding: utf-8 -*-
"""真实窗口 pop 期间「小浮层」控件枚举探针。

每帧枚举主窗口内所有可见 QWidget，找出
  - 尺寸偏小 (w<420 and h<260)
  - 落在屏幕左上半区 (全局 x<640, y<340)
  - 是顶层窗口(windowType) 或带 graphicsEffect / 不在 PageStack 正常层级里
的控件，打印其类名、几何、objectName、parent 类名。
用于判断「返回时弹出的小东西」到底是哪个 Qt 控件。
"""
import os
import sys

os.environ.setdefault(
    "MIHOME_DATA_DIR",
    os.path.join(os.path.expanduser("~"), ".mihome_desktop"),
)
sys.path.insert(0, r"D:\米家桌面版")

from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import QTimer, QPoint, Qt

import main as M
from app.cloud.bridge import CloudBridge


def fake_init_cloud(self):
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

OUT = os.path.join(os.environ["TEMP"], "mihome_pop_widgets")
os.makedirs(OUT, exist_ok=True)
LOG = open(os.path.join(OUT, "log.txt"), "w", encoding="utf-8")


def L(*a):
    print(*a, file=LOG, flush=True)


def interesting(w):
    try:
        if not w.isVisible():
            return False
        g = w.mapToGlobal(QPoint(0, 0))
        if g.x() > 700 or g.y() > 360:
            return False
        if w.width() > 460 or w.height() > 280:
            return False
        if w.width() < 8 or w.height() < 8:
            return False
        return True
    except RuntimeError:
        return False


def snap(tag):
    rows = []
    for w in win.findChildren(QWidget):
        if not interesting(w):
            continue
        try:
            g = w.mapToGlobal(QPoint(0, 0))
            wt = w.windowType()
            eff = "EFF" if w.graphicsEffect() is not None else ""
            tt = w.toolTip()[:24] if w.toolTip() else ""
            rows.append(
                f"{type(w).__name__:22s} ({g.x():4d},{g.y():4d} "
                f"{w.width():3d}x{w.height():3d}) wt={int(wt):2d} {eff} "
                f"parent={type(w.parent()).__name__ if w.parent() else '-':18s} "
                f"name={w.objectName()[:16]:16s} tip={tt}"
            )
        except RuntimeError:
            pass
    L(f"--- {tag}: {len(rows)} small widgets in topleft ---")
    for r in rows[:60]:
        L("   ", r)


# 顶层窗口（含 Qt.Tool / ToolTip / Popup）单独列
def snap_toplevels(tag):
    L(f"--- {tag} TOPLEVELS ---")
    for w in QApplication.topLevelWidgets():
        try:
            if not w.isVisible():
                continue
            L("   ", f"{type(w).__name__:22s} ({w.x():4d},{w.y():4d} "
              f"{w.width():4d}x{w.height():4d}) wt={int(w.windowType()):2d} "
              f"flags={int(w.windowFlags())} vis={w.isVisible()} "
              f"name={w.objectName()[:20]}")
        except RuntimeError:
            pass


L("devices", len(win.store.devices))
snap("BEFORE_PUSH")
snap_toplevels("BEFORE_PUSH")

frame = [0]
N = 16


def tick():
    i = frame[0]
    frame[0] += 1
    snap(f"POP_{i:02d}")
    snap_toplevels(f"POP_{i:02d}")
    if i + 1 < N:
        QTimer.singleShot(28, tick)
    else:
        L("DONE")
        app.quit()


def start_pop():
    L("=== go_back ===")
    snap("JUST_BEFORE_POP")
    win.go_back()
    QTimer.singleShot(0, tick)


win.push_device("d170")
QTimer.singleShot(1500, start_pop)
QTimer.singleShot(7000, app.quit)
app.exec()
L("EXIT")
LOG.close()
